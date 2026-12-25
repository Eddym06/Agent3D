/** Resultado de una simulación. Formato A3DS, descrito en backend/agent3d/plugins/motion/simulate.py. */
import { Quaternion } from "three";
import type { Pose } from "../../core/contract.gen";

export interface JointResult {
  id: string; name: string; type: string; unit: string; start: number; end: number; min: number; max: number;
  peak_force_N: number; peak_force_at_s: number; peak_torque_Nm: number; peak_torque_at_s: number;
  peak_motor?: number; motor_unit?: string; motor_saturated?: boolean; hit_limit?: "lower" | "upper";
}
export interface Contact { a: string | null; b: string; names: [string, string]; peak_force_N: number; peak_at_s: number; mean_force_N: number }
export interface Summary {
  stable: boolean; draft: boolean; duration_s: number; stopped_by: string | null; total_mass_kg: number;
  joints: JointResult[]; contacts: Contact[]; contacts_total: number; warnings: string[]; parts_moved: number;
}
export interface Channel { joint: string; key: string; unit: string }
export interface Run {
  id: string; title: string; design: string; created: number; parts: string[]; channels: Channel[]; summary: Summary;
  times: Float32Array; poses: Float32Array; series: Float32Array;
}

export function decodeRun(buffer: ArrayBuffer): Run {
  const view = new DataView(buffer);
  const version = buffer.byteLength < 12 ? 0 : view.getUint32(4, true);
  if (new TextDecoder().decode(new Uint8Array(buffer, 0, Math.min(4, buffer.byteLength))) !== "A3DS" || (version !== 1 && version !== 2)) throw new Error("A3DS");
  const size = view.getUint32(8, true);
  const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 12, size))) as Omit<Run, "times" | "poses" | "series"> & { times: number };
  const n = head.times, p = head.parts.length * 7, c = head.channels.length, at = 12 + size;
  const seen = at + 4 * n * (1 + p + c);  // La versión 2 sigue con lo que usa la resistencia; aquí no hace falta
  if (version === 1 ? buffer.byteLength !== seen : buffer.byteLength < seen) throw new Error("A3DS");
  return { ...head, times: new Float32Array(buffer, at, n), poses: new Float32Array(buffer, at + 4 * n, n * p), series: new Float32Array(buffer, at + 4 * n * (1 + p), n * c) };
}

export const lastTime = (r: Run) => r.times[r.times.length - 1] ?? 0;

/** Fotograma anterior a `t` y fracción hacia el siguiente. */
export function locate(times: ArrayLike<number>, t: number): [number, number] {
  let lo = 0, hi = times.length - 1;
  if (t <= times[0]!) return [0, 0];
  if (t >= times[hi]!) return [hi, 0];
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (times[m]! <= t) lo = m; else hi = m; }
  return [lo, (t - times[lo]!) / (times[hi]! - times[lo]!)];
}

const qa = new Quaternion(), qb = new Quaternion();
export function poseAt(r: Run, part: number, [i, f]: [number, number]): Pose {
  const w = r.parts.length * 7, a = i * w + part * 7, b = f ? a + w : a, d = r.poses;
  const mix = (k: number) => d[a + k]! + (d[b + k]! - d[a + k]!) * f;
  qa.set(d[a + 3]!, d[a + 4]!, d[a + 5]!, d[a + 6]!);
  if (f) qa.slerp(qb.set(d[b + 3]!, d[b + 4]!, d[b + 5]!, d[b + 6]!), f);
  return { position: [mix(0), mix(1), mix(2)], quat: [qa.x, qa.y, qa.z, qa.w] };
}

export function seriesOf(r: Run, joint: string, key: string): Float32Array | null {
  const col = r.channels.findIndex((c) => c.joint === joint && c.key === key), w = r.channels.length;
  return col < 0 ? null : Float32Array.from(r.times, (_, i) => r.series[i * w + col]!);
}

export function valueAt(values: ArrayLike<number>, [i, f]: [number, number]): number {
  return f ? values[i]! + (values[i + 1]! - values[i]!) * f : values[i]!;
}
