/** La impresora siguiendo el archivo: recorrido con su hora, estado de la simulación y qué se ve en cada instante. */
import { create } from "zustand";
import { runJob } from "../../core/api";
import type { Event } from "../../core/contract.gen";
import { useStore } from "../../core/store";
import { openSlice, type Slice, usePrint } from "./state";
import type { Toolpath } from "./toolpath";

export interface Motion {
  moves: number; layers: [z: number, start: number, end: number][]; types: string[];
  end: Float64Array; points: Float32Array; speed: Float32Array; drawn: Uint32Array; kinds: Uint8Array;
}
export interface SimWarning { code: string; level: "high" | "medium"; message: string; fix: string; count: number; layer: number; time_s: number; at: [number, number, number] }
export interface Report {
  slice: string; plate: number; motion: string; time_s: number; slicer_time_s: number | null; time_by: Record<string, number>; layers: number;
  print_speed_mm_s: { typical: number; max: number } | null; warnings: SimWarning[]; note: string;
  machine: { name: string; structure: "i3" | "corexy"; bed: [number, number, number]; origin: [number, number]; radius: number; nozzle: number; rod: number; assumed: string[] };
}

export function decodeMotion(buffer: ArrayBuffer): Motion {
  const view = new DataView(buffer);
  if (buffer.byteLength < 12 || view.getUint32(0, false) !== 0x4133444d) throw new Error("Simulación no válida");
  const size = view.getUint32(8, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 12, size))), n: number = head.moves;
  let at = 12 + size;
  const next = (bytes: number) => { const from = at; at += bytes; return from; };
  return {
    moves: n, layers: head.layers, types: head.types, end: new Float64Array(buffer, next(8 * n), n), points: new Float32Array(buffer, next(12 * (n + 1)), 3 * (n + 1)),
    speed: new Float32Array(buffer, next(4 * n), n), drawn: new Uint32Array(buffer, next(4 * n), n), kinds: new Uint8Array(buffer, next(n), n),
  };
}

/** Qué pasa en el segundo `t`: dónde está la boquilla, cuántos cordones hay hechos y qué parte lleva del que está haciendo. */
export function sample(m: Motion, t: number) {
  let lo = 0, hi = m.moves - 1;
  while (lo < hi) { const mid = (lo + hi) >> 1; if (m.end[mid]! > t) hi = mid; else lo = mid + 1; }
  const from = lo ? m.end[lo - 1]! : 0, part = Math.min(Math.max((t - from) / Math.max(m.end[lo]! - from, 1e-9), 0), 1);
  const at = [0, 1, 2].map((k) => m.points[3 * lo + k]! + (m.points[3 * lo + 3 + k]! - m.points[3 * lo + k]!) * part) as [number, number, number];
  const kind = m.types[m.kinds[lo]!]!, printing = kind !== "travel";
  let layer = 0, top = m.layers.length - 1;
  while (layer < top) { const mid = (layer + top + 1) >> 1; if (m.layers[mid]![1] <= t + 1e-6) layer = mid; else top = mid - 1; }
  return { at, part: printing ? part : 0, done: m.drawn[lo]! - (printing ? 1 : 0), kind, speed: m.speed[lo]!, layer };
}
/** Cordones de la purga, anteriores a la primera capa: no se dibujan. */
export const purged = (m: Motion) => m.drawn[0]! - (m.types[m.kinds[0]!] === "travel" ? 0 : 1);

export const SPEEDS = [1, 30, 300];
export const useSim = create<{ report: Report | null; motion: Motion | null; path: Toolpath | null; time: number; playing: boolean; speed: number }>(() => ({ report: null, motion: null, path: null, time: 0, playing: false, speed: 30 }));

export function closeSim() {
  if (!useSim.getState().motion) return;
  useSim.setState({ report: null, motion: null, path: null, playing: false, time: 0 });
  useStore.setState({});
}
export const seek = (time: number, playing = false) => useSim.setState({ time, playing });

/** El resultado llega con el evento, lo pida la persona o la IA. */
export const simulate = () => { const { slice, plate } = usePrint.getState(); return runJob("print.simulate", { slice: slice!.id, plate: plate + 1 }); };

async function open(report: Report, slice: Slice | null, then: { time: number; playing: boolean; speed: number }) {
  const now = useSim.getState();
  if (now.motion && now.report?.motion === report.motion) { useSim.setState(then); return; }
  const shown = usePrint.getState(), found = shown.found?.options.find((o) => o.id === report.slice);
  if (shown.slice?.id !== report.slice || shown.plate !== report.plate - 1) {
    const other = found?.slice ?? slice;
    if (!other) return;
    await openSlice(other, report.plate - 1, found?.id ?? null);
  }
  const r = await fetch(`/api/x/print/motion/${report.motion}`);
  if (!r.ok) throw new Error(String(r.status));
  useSim.setState({ report, motion: decodeMotion(await r.arrayBuffer()), path: usePrint.getState().path, ...then });
  useStore.setState({});
}
export function onSimEvent(e: Event) {
  if (useStore.getState().session?.mode !== "produce") return;
  const data = e.data as unknown as { simulation: Report; slice: Slice | null; time_s: number; play: boolean; speed: number };
  if (e.type === "print.simulated") void open(data.simulation, data.slice, { time: 0, playing: !matchMedia("(prefers-reduced-motion: reduce)").matches, speed: 30 });
  else if (e.type === "print.machine") void open(data.simulation, data.slice, { time: data.time_s, playing: data.play, speed: data.speed });
}
// Si se abre otro recorrido, la simulación del anterior ya no vale.
usePrint.subscribe((s) => { const { path } = useSim.getState(); if (path && s.path !== path) closeSim(); });
