/** La fresadora siguiendo el archivo: qué programa, qué bloque, qué instante y cuánto material queda. */
import { create } from "zustand";
import { CommandError, runJob, upload } from "../../core/api";
import type { Event } from "../../core/contract.gen";
import { useStore } from "../../core/store";
import type { Cells } from "../making/show";

type Vec = [number, number, number];
export type Zero = "top_center" | "top_corner" | "bottom_center" | "bottom_corner";
export interface Shape { number: number; diameter: number; type: "flat" | "ball" | "bull" | "face" | "drill" | "vee" | "tap"; corner: number; angle: number; flutes: number; cut_length: number; stickout: number; assumed: string[] }
/** Un cambio de herramienta: cuándo empieza y acaba, y cuál sale y entra. */
export interface Change { start: number; end: number; from: number; to: number }
export interface CutWarning { code: string; level: "high" | "medium"; message: string; fix: string; line: number; count: number; time_s: number; at: Vec | null }
export interface Zone { kind: "gouge" | "left"; area_mm2: number; max_mm: number; at: Vec }
export interface Released { smaller_max_mm: number; bigger_max_mm: number; size: [number, number]; released_s: number }
export interface Report {
  /** Solo en el láser. */ kind?: "laser"; kerf: number; cut_mm: number; marked_mm: number; released: Released[]; scraps: number; cut_power: number | null; cut_speed: number | null;
  id: string; file: string; /** Dónde está el programa en el servidor. */ path: string; part: string; name: string; material: string | null; side: string; stock: Vec; zero: Zero; zero_at: Vec; grip: number; assumed: string[];
  time_s: number; cutting_s: number; rapid_s: number; tool_changes: number; removed_mm3: number; removed_percent: number; power_W: number | null; resolution_mm: number;
  match: { gouge_max_mm: number; gouge_mm3: number; left_max_mm: number; left_mm3: number; around_mm3: number; zones: Zone[] };
  tools: { tool: number; time_s: number }[]; shapes: Shape[]; warnings: CutWarning[]; note: string; machine: { name: string; max_s?: number; model?: "vertical" | "gantry" }; /** Texto que graba, si es un grabado. */ engrave?: string;
}

/** El material que queda, celda a celda, y todos los movimientos con su hora. */
export class Cut implements Cells {
  readonly basis = { u: [1, 0, 0] as Vec, v: [0, 1, 0] as Vec, w: [0, 0, 1] as Vec };
  readonly u0: number; readonly v0: number; readonly c: number; readonly nu: number; readonly nv: number;
  readonly floor: Float32Array; readonly start: Float32Array; readonly now: Float32Array;
  readonly moves: number;
  readonly end: Float64Array; readonly points: Float32Array; readonly feed: Float32Array; readonly spin: Float32Array; readonly line: Uint32Array; readonly tool: Uint16Array; readonly kind: Uint8Array;
  readonly changes: Change[] = []; /** mm³ quitados hasta ahora. */ removed = 0;
  private when: Float32Array; private cell: Uint32Array; private to: Float32Array; private done = 0;
  /** Cuánto se mueve cada esquina de la rejilla, en celdas, para que el borde salga suave. Solo dibujo. */ readonly nudge: Float32Array | null = null;
  readonly top: Float32Array; /** 0 bien, 1 sobra material, 2 falta. */ readonly verdict: Uint8Array;
  constructor(buffer: ArrayBuffer, height: number) {
    const view = new DataView(buffer);
    if (buffer.byteLength < 12 || view.getUint32(0, false) !== 0x41334443) throw new Error("Simulación no válida");
    const size = view.getUint32(8, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 12, size))), n: number = head.moves, e: number = head.events;
    let at = 12 + size;
    const next = (bytes: number) => { const from = at; at += bytes; return from; };
    [this.nu, this.nv] = head.shape; [this.u0, this.v0] = head.origin;
    this.c = head.cell; this.moves = n;
    const cells = this.nu * this.nv;
    this.end = new Float64Array(buffer, next(8 * n), n); this.points = new Float32Array(buffer, next(12 * (n + 1)), 3 * (n + 1));
    this.feed = new Float32Array(buffer, next(4 * n), n); this.spin = new Float32Array(buffer, next(4 * n), n); this.line = new Uint32Array(buffer, next(4 * n), n);
    this.when = new Float32Array(buffer, next(4 * e), e); this.cell = new Uint32Array(buffer, next(4 * e), e); this.to = new Float32Array(buffer, next(4 * e), e);
    const start = head.start ? new Float32Array(buffer, next(4 * cells), cells) : null;
    this.top = new Float32Array(buffer, next(4 * cells), cells);
    this.tool = new Uint16Array(buffer, next(2 * n + ((2 * n) % 4)), n); this.kind = new Uint8Array(buffer, next(n), n); this.verdict = new Uint8Array(buffer, next(cells), cells);
    if (head.nudge) { const corners = 2 * (this.nu + 1) * (this.nv + 1); this.nudge = Float32Array.from(new Int8Array(buffer, next(corners), corners), (v) => (v / 127) * 2); }
    this.floor = new Float32Array(cells); this.start = start ?? new Float32Array(cells).fill(height); this.now = this.start.slice();
    for (let i = 1; i < n; i++) if ((this.kind[i]! & 15) === 3) this.changes.push({ start: this.end[i - 1]!, end: this.end[i]!, from: this.tool[i - 1]!, to: this.tool[i]! });
  }
  /** Lleva el material al segundo `t`. */
  seek(t: number): boolean {
    const before = this.done;
    if (this.done && this.when[this.done - 1]! > t) { this.now.set(this.start); this.done = 0; this.removed = 0; }
    while (this.done < this.when.length && this.when[this.done]! <= t) { const i = this.cell[this.done]!, z = this.to[this.done]!; this.removed += (this.now[i]! - z) * this.c * this.c; this.now[i] = z; this.done++; }
    return before !== this.done;
  }
  sample(t: number) {
    let lo = 0, hi = this.moves - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (this.end[mid]! >= t) hi = mid; else lo = mid + 1; }
    const from = lo ? this.end[lo - 1]! : 0, part = Math.min(Math.max((t - from) / Math.max(this.end[lo]! - from, 1e-9), 0), 1);
    const at = [0, 1, 2].map((k) => this.points[3 * lo + k]! + (this.points[3 * lo + 3 + k]! - this.points[3 * lo + k]!) * part) as Vec;
    return { at, line: this.line[lo]!, tool: this.tool[lo]!, feed: this.feed[lo]!, spin: this.spin[lo]!, kind: (["rapid", "cut", "wait", "change"] as const)[this.kind[lo]! & 15]!, coolant: this.kind[lo]! >> 4 };
  }
  /** El cambio en marcha en `t` y cuántos van hechos. */
  changing(t: number) {
    for (const [i, c] of this.changes.entries()) {
      if (t > c.start && t < c.end) return { swap: { i, u: (t - c.start) / (c.end - c.start) } };
    }
    return { swap: null };
  }
  get total() { return this.end[this.moves - 1]!; }
}

export const SPEEDS = [1, 10, 60];
export interface Setup { file: string; fileName: string; part: string; kerf: number | null; power: number | null; pace: number | null; stock: [number | null, number | null, number | null]; zero: Zero | ""; diameters: Record<number, number>; model: "" | "vertical" | "gantry" }
const blank: Setup = { file: "", fileName: "", part: "", kerf: null, power: null, pace: null, stock: [null, null, null], zero: "", diameters: {}, model: "" };
export type Machine = "print" | "mill" | "laser";
export const useCnc = create<{ machine: Machine; setup: Setup; report: Report | null; cut: Cut | null; code: string[]; time: number; playing: boolean; speed: number; compare: boolean; busy: boolean; /** Sin puertas ni frente, para ver dentro. */ inside: boolean; /** La cámara va al cambio de herramienta. */ follow: boolean }>(
  () => ({ machine: "print", setup: blank, report: null, cut: null, code: [], time: 0, playing: false, speed: 10, compare: false, busy: false, inside: true, follow: true }));

/** La fresadora o el láser: los dos siguen un archivo. */
export const isMill = () => useCnc.getState().machine !== "print";
/** Los paneles se deciden con el almacén principal: un toque hace que se vuelvan a mirar. */
const touch = () => useStore.setState({});
export const machineOf = (r: Report): Machine => (r.kind === "laser" ? "laser" : "mill");
export const choose = (machine: Machine) => {
  const { report } = useCnc.getState();
  if (report && machine !== "print" && machineOf(report) !== machine) close();
  useCnc.setState({ machine, playing: false });
  touch();
};
export const setSetup = (p: Partial<Setup>) => useCnc.setState((s) => ({ setup: { ...s.setup, ...p } }));
export const seek = (time: number, playing = false) => useCnc.setState({ time, playing });
export function close() { useCnc.setState({ report: null, cut: null, code: [], playing: false, time: 0, compare: false }); touch(); }
export const chosenPart = (setup: Setup, parts: string[], selected: string | undefined) => (parts.includes(setup.part) ? setup.part : selected && parts.includes(selected) ? selected : parts[0] ?? "");

export async function load(file: File) { setSetup({ file: await upload(file), fileName: file.name, diameters: {} }); }

/** El resultado llega con el evento, lo pida la persona o la IA. */
export async function simulate(part: string) {
  const { setup, machine } = useCnc.getState(), stock = setup.stock.every((v) => v) ? setup.stock : null;
  useCnc.setState({ busy: true });
  try {
    if (machine === "laser") await runJob("cnc.laser", { file: setup.file, part, kerf: setup.kerf, ...(setup.power && setup.pace ? { cut_power: setup.power, cut_speed: setup.pace } : {}) });
    else await runJob("cnc.simulate", { file: setup.file, part, stock, zero: setup.zero || null, machine: setup.model ? { model: setup.model } : null, tools: Object.entries(setup.diameters).map(([number, diameter]) => ({ number: Number(number), diameter })) });
  } catch (e) { if (!(e instanceof CommandError)) throw e; } finally { useCnc.setState({ busy: false }); }
}

async function open(report: Report, then: { time: number; playing: boolean; speed: number }) {
  const now = useCnc.getState();
  if (now.cut && now.report?.id === report.id) { useCnc.setState({ ...then, machine: machineOf(report), compare: false }); touch(); return; }
  const [cut, code] = await Promise.all([fetch(`/api/x/cnc/cut/${report.id}`), fetch(`/api/x/cnc/program/${report.id}`)]);
  if (!cut.ok || !code.ok) throw new Error(String(cut.status));
  // Lo que pidió la IA queda en el panel, para que la persona pueda cambiarlo y repetir.
  const { setup } = now;
  if (setup.file !== report.path) setSetup({ file: report.path, fileName: report.file, part: report.part, diameters: {}, zero: report.assumed.includes("zero") ? "" : report.zero, stock: report.assumed.includes("stock") ? [null, null, null] : report.stock });
  else setSetup({ part: report.part });
  if (report.kind !== "laser" && !report.assumed.includes("machine") && report.machine.model) setSetup({ model: report.machine.model });
  if (report.kind === "laser") setSetup({ kerf: report.assumed.includes("kerf") ? null : report.kerf, power: report.cut_power, pace: report.cut_speed });
  useCnc.setState({ machine: machineOf(report), report, cut: new Cut(await cut.arrayBuffer(), report.stock[2]), code: (await code.text()).split(/\r?\n/), compare: false, ...then });
  touch();
}
export function onCncEvent(e: Event) {
  if (e.type === "project.opened") { useCnc.setState({ setup: blank, machine: "print" }); close(); return; }
  if (useStore.getState().session?.mode !== "produce") return;
  const data = e.data as unknown as { simulation: Report; time_s: number; play: boolean; speed: number };
  if (e.type === "cnc.simulated") void open(data.simulation, { time: 0, playing: !matchMedia("(prefers-reduced-motion: reduce)").matches, speed: 10 });
  else if (e.type === "cnc.machine") void open(data.simulation, { time: data.time_s, playing: data.play, speed: data.speed });
}
