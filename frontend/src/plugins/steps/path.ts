/** Dónde está una pieza en cada momento de su paso. Mismo cálculo que backend/agent3d/plugins/steps/trajectory.py; parity.json lo comprueba. */
import { Matrix4, Quaternion, Vector3 } from "three";
import type { Pose, Step } from "../../core/contract.gen";
import type { Doc } from "../../core/store";

/** Parte de la fase que dura la aproximación en un atornillado; el resto es rosca. */
export const APPROACH = 0.4;
const ONE_BY_ONE = ["screw", "press", "snap"];
type MiniDoc = { parts: Record<string, Pick<Doc["parts"][string], "geometry" | "home">>; geometries: Record<string, Pick<Doc["geometries"][string], "bbox_min" | "bbox_max" | "center_of_mass">> };
interface Point { p: Vector3; q: Quaternion }

const point = (x: Pose): Point => ({ p: new Vector3(...(x.position ?? [0, 0, 0])), q: new Quaternion(...(x.quat ?? [0, 0, 0, 1])).normalize() });

export function waypoints(step: Step): Point[] {
  const pts = (step.path ?? []).map(point), last = pts.at(-1);
  if (!last || last.p.length() > 1e-9 || Math.abs(last.q.w) < 1 - 1e-12) pts.push({ p: new Vector3(), q: new Quaternion() });
  return pts;
}

const lengths = (pts: Point[]) => pts.slice(1).map((b, i) => Math.max(b.p.distanceTo(pts[i]!.p), (pts[i]!.q.angleTo(b.q) * 180) / Math.PI / 3));

function along(pts: Point[], s: number): Point {
  const n = lengths(pts);
  for (let i = 0; i < n.length; i++) {
    if (s <= n[i]! && n[i]! > 0) return { p: pts[i]!.p.clone().lerp(pts[i + 1]!.p, s / n[i]!), q: pts[i]!.q.clone().slerp(pts[i + 1]!.q, s / n[i]!) };
    s -= n[i]!;
  }
  return pts.at(-1)!;
}

/** Largo del recorrido, mm. */
export const reach = (step: Step) => lengths(waypoints(step)).reduce((a, b) => a + b, 0);

/** Dirección de entrada: la del último tramo con avance. */
export function heading(step: Step): Vector3 {
  const pts = waypoints(step);
  for (let i = pts.length - 1; i > 0; i--) {
    const d = pts[i]!.p.clone().sub(pts[i - 1]!.p);
    if (d.length() > 1e-9) return d.normalize();
  }
  return new Vector3();
}

export interface Placed { pose: Pose; /** Grados que le faltan por girar alrededor de `axis`. */ turn: number; turning: boolean }

export function poseAt(doc: MiniDoc, step: Step, id: string, phase: number): Placed {
  const part = doc.parts[id]!, g = doc.geometries[part.geometry]!, home = point(part.home!);
  const pts = waypoints(step), total = lengths(pts).reduce((a, b) => a + b, 0);
  const u = Math.min(Math.max(phase, 0), 1), spin = new Quaternion();
  let s = u * total, turn = 0, turning = false;
  if (step.turns && step.axis) {
    const d = heading(step), axis = new Vector3(...step.axis).normalize(), m = new Matrix4().makeRotationFromQuaternion(home.q).elements;
    let size = 0;
    if (d.length() > 0) for (let k = 0; k < 3; k++) size += Math.abs(d.x * m[k * 4]! + d.y * m[k * 4 + 1]! + d.z * m[k * 4 + 2]!) * (g.bbox_max[k]! - g.bbox_min[k]!);
    const thread = Math.min(size, total * 0.6);
    if (thread > 0) s = u < APPROACH ? (u / APPROACH) * (total - thread) : total - (thread * (1 - u)) / (1 - APPROACH);
    const done = thread > 0 ? Math.max(0, (u - APPROACH) / (1 - APPROACH)) : u;
    if (axis.dot(d) < -1e-9) axis.negate();
    turn = step.turns * 360 * (1 - done);
    turning = done > 0 && done < 1;
    spin.setFromAxisAngle(axis, (-turn * Math.PI) / 180);
  }
  const at = along(pts, s), q = at.q.clone().multiply(spin);
  const center = new Vector3(...g.center_of_mass).applyQuaternion(home.q).add(home.p);
  const p = home.p.clone().sub(center).applyQuaternion(q).add(center).add(at.p), r = q.multiply(home.q);
  return { pose: { position: p.toArray(), quat: [r.x, r.y, r.z, r.w] }, turn, turning };
}

/** Qué parte de la fase del paso ocupa cada pieza: [pieza, inicio, fin]. */
export function windows(step: Step): [string, number, number][] {
  const n = step.parts.length;
  return step.parts.map((p, i) => (n > 1 && ONE_BY_ONE.includes(step.action ?? "place") ? [p, i / n, (i + 1) / n] : [p, 0, 1]));
}

/** Segundos que dura el paso entero a velocidad normal. */
export const seconds = (step: Step) => (step.duration ?? 1.2) * (new Set(windows(step).map((w) => w[1])).size || 1);
