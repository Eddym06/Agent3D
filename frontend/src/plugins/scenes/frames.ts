/** Escena ya calculada por el servidor. Formato A3SC, descrito en backend/agent3d/plugins/scenes/bake.py. */
import { Quaternion } from "three";
import type { Camera, Pose } from "../../core/contract.gen";
import type { Vec3 } from "../../core/scene";
import type { Grasp } from "../hands/solve";
import { blendCamera } from "../viewer/cameras";

export type Basis = "simulated" | "illustrated";
export type Shape = "box" | "cylinder" | "sphere" | "bar" | "person";
export interface Prop { id: string; name: string; shape: Shape; size: Vec3 | null; position: Vec3; rotation: Vec3; color: string | null; start: number; end: number | null }
export interface Key { t: number; value: number; offset: Vec3; turn: number }
/** Lo que se guarda de una acción. */
export interface RawAction {
  id: string; kind: "joint" | "simulation" | "parts" | "prop" | "hand"; name: string; start: number; end: number; keys: Key[];
  joint: string | null; run: string | null; run_start: number; run_end: number | null; parts: string[]; part: string | null; prop: string | null; gesture: string;
}
/** La misma, con su procedencia y lo que no cuadra. */
export interface Action extends RawAction {
  title: string; basis: Basis; problems: string[];
  source?: { run: string; status: "ok" | "copy" | "missing"; title: string | null; stale: boolean; draft?: boolean; speed?: number };
}
export interface Label { id: string; text: string; start: number; end: number | null; part: string | null; prop: string | null; at: Vec3 | null }
export interface Shot { t: number; camera: Camera | null; toward: Vec3; focus: string[]; zoom: number }
export interface Place { kind: "none" | "table" | "wall" | "floor" | "hand"; size: Vec3 | null; offset: Vec3; side: string; part: string | null }
export interface SceneData {
  title: string; description: string; duration: number; place: Place; props: Prop[]; actions: RawAction[]; labels: Label[]; shots: Shot[]; assumptions: string[];
}
export interface HandTrack { id: string; name: string; start: number; end: number; still: boolean; grasp: Grasp }
export interface Placed { kind: Place["kind"]; center?: Vec3; normal?: Vec3; size?: Vec3 }
export interface Scene {
  id: string; title: string; description: string; duration: number; basis: Basis | "mixed" | "static"; changed: boolean; fps: number; author: string;
  place: Placed; props: (Prop & { size: Vec3; end: number })[]; actions: Action[]; hands: HandTrack[]; warnings: string[]; assumptions: string[];
  labels: { id: string; text: string; start: number; end: number; body: string | null; point: Vec3 | null }[];
  shots: { t: number; camera: Camera }[]; bodies: string[]; times: number; frames: Float32Array;
}

export function decodeScene(buffer: ArrayBuffer): Scene {
  const view = new DataView(buffer);
  if (buffer.byteLength < 12 || new TextDecoder().decode(new Uint8Array(buffer, 0, 4)) !== "A3SC" || view.getUint32(4, true) !== 1) throw new Error("A3SC");
  const size = view.getUint32(8, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 12, size))) as Omit<Scene, "frames">;
  if (buffer.byteLength !== 12 + size + 4 * head.times * head.bodies.length * 7) throw new Error("A3SC");
  return { ...head, frames: new Float32Array(buffer, 12 + size) };
}

const qa = new Quaternion(), qb = new Quaternion();
/** Dónde está un cuerpo en un instante, interpolado entre fotogramas. */
export function poseAt(s: Pick<Scene, "frames" | "bodies" | "times" | "fps">, body: number, t: number): Pose {
  const x = Math.min(Math.max(t * s.fps, 0), s.times - 1), i = Math.floor(x), f = x - i, w = s.bodies.length * 7, a = i * w + body * 7, b = f > 0 ? a + w : a, d = s.frames;
  const mix = (k: number) => d[a + k]! + (d[b + k]! - d[a + k]!) * f;
  qa.set(d[a + 3]!, d[a + 4]!, d[a + 5]!, d[a + 6]!);
  if (f > 0) qa.slerp(qb.set(d[b + 3]!, d[b + 4]!, d[b + 5]!, d[b + 6]!), f);
  return { position: [mix(0), mix(1), mix(2)], quat: [qa.x, qa.y, qa.z, qa.w] };
}

/** Cuerpos que cambian de sitio en algún momento. Los demás se colocan una sola vez. */
export function moving(s: Pick<Scene, "frames" | "bodies" | "times">): Set<number> {
  const out = new Set<number>(), w = s.bodies.length * 7;
  for (let b = 0; b < s.bodies.length; b++) for (let f = 1; f < s.times && !out.has(b); f++)
    for (let k = 0; k < 7; k++) if (Math.abs(s.frames[f * w + b * 7 + k]! - s.frames[b * 7 + k]!) > 1e-5) { out.add(b); break; }
  return out;
}

const ease = (x: number) => x * x * (3 - 2 * x);
/** Cámara en un instante. Con `cut` no se desplaza: salta de plano en plano. */
export function cameraAt(shots: Scene["shots"], t: number, aspect: number, cut = false): Camera | null {
  if (!shots.length) return null;
  const i = Math.max(shots.findLastIndex((s) => s.t <= t + 1e-6), 0), a = shots[i]!, b = shots[i + 1];
  const c = cut || !b || t <= a.t ? a.camera : blendCamera(a.camera, b.camera, ease((t - a.t) / (b.t - a.t)));
  // Los planos se piensan para una ventana apaisada: en una más estrecha hay que alejarse para que quepa lo mismo.
  const back = Math.max(1, 1.3 / Math.max(aspect, 0.2)), at = c.target as Vec3;
  return back === 1 ? c : { ...c, position: (c.position as Vec3).map((v, k) => at[k]! + (v - at[k]!) * back) as Vec3 };
}

/** Fase de una mano (0–1): llega antes de `start`, sujeta hasta `end` y después se retira. */
export const REACH_S = 0.55, LEAVE_S = 0.6;
export function handPhase(h: Pick<HandTrack, "start" | "end" | "still">, t: number, reach: number, leave: number): number | null {
  if (h.still) return (reach + leave) / 2;
  if (t < h.start - REACH_S || t > h.end + LEAVE_S) return null;
  if (t < h.start) return (reach * (t - h.start + REACH_S)) / REACH_S;
  if (t > h.end) return leave + ((1 - leave) * (t - h.end)) / LEAVE_S;
  return reach + ((leave - reach) * (t - h.start)) / Math.max(h.end - h.start, 1e-6);
}

/** Reparte las acciones en las menos filas posibles sin que se pisen. */
export function lanes<T extends { start: number; end: number }>(items: T[]): T[][] {
  const rows: T[][] = [];
  for (const x of items.toSorted((a, b) => a.start - b.start || b.end - a.end)) {
    const row = rows.find((r) => r.at(-1)!.end <= x.start + 1e-6);
    if (row) row.push(x); else rows.push([x]);
  }
  return rows;
}

/** Cambia el tramo de una acción conservando el reparto de sus puntos. */
export function retime(a: RawAction, start: number, end: number): RawAction {
  const k = (end - start) / Math.max(a.end - a.start, 1e-6);
  return { ...a, start, end, keys: a.keys.map((x) => ({ ...x, t: Math.min(Math.max(start + (x.t - a.start) * k, start), end) })) };
}
