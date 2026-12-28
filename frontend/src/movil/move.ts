/** Mover una pieza con el dedo en el celular: gira o corre por su junta y arrastra lo que cuelga de ella. Solo se ve aquí; el proyecto no cambia. */
import { Matrix4, Quaternion, Vector3 } from "three";
import type { Shown } from "./build";

type V3 = [number, number, number];
type Q4 = [number, number, number, number];
export type Pose = { position: V3; quat: Q4 };
export interface JointInfo { parent: string | null; child: string; type: string; axis: V3; origin: V3; limits: { lower: number; upper: number } | null; value: number; name: string }
type Joints = Record<string, JointInfo>;

const TURNS = new Set(["revolute", "cylindrical"]);
const FREE = new Set([...TURNS, "slider"]);

/** La junta que mueve esa pieza: la suya o, si va fija a otra, la de esa otra. */
export function jointOf(joints: Joints, part: string): string | null {
  const seen = new Set<string>();
  for (let p: string | null = part; p && !seen.has(p);) {
    seen.add(p);
    const own = Object.entries(joints).filter(([, j]) => j.child === p), free = own.find(([, j]) => FREE.has(j.type));
    if (free) return free[0];
    p = own.find(([, j]) => j.type === "fixed")?.[1].parent ?? null;
  }
  return null;
}

/** Hasta dónde llega: sus topes o, sin ellos, media vuelta a cada lado o 50 mm. */
export function rangeOf(j: JointInfo): { min: number; max: number; unit: string } {
  const most = TURNS.has(j.type) ? 180 : 50;
  return { min: j.limits?.lower ?? j.value - most, max: j.limits?.upper ?? j.value + most, unit: TURNS.has(j.type) ? "°" : "mm" };
}

/** Todo lo que va detrás de una pieza. */
export function carriedBy(joints: Joints, part: string): Set<string> {
  const out = new Set([part]), queue = [part];
  while (queue.length) { const p = queue.pop()!; for (const j of Object.values(joints)) if (j.parent === p && !out.has(j.child)) { out.add(j.child); queue.push(j.child); } }
  return out;
}

const matrix = (p: Pose) => new Matrix4().compose(new Vector3(...p.position), new Quaternion(...p.quat), new Vector3(1, 1, 1));

/** Las piezas con esas juntas en otro valor, desde donde estén ahora. */
export function moved(joints: Joints, homes: Record<string, { home: Pose }>, now: ReadonlyMap<string, Pose>, to: ReadonlyMap<string, number>): Shown {
  const at = new Map([...now].map(([id, p]) => [id, matrix(p)]));
  // De la base hacia fuera: el giro de una se suma al de la que la lleva.
  const order = [...to].filter(([id]) => joints[id]).sort(([a], [b]) => carriedBy(joints, joints[b]!.child).size - carriedBy(joints, joints[a]!.child).size);
  for (const [id, value] of order) {
    const j = joints[id]!, d = value - j.value, home = j.parent ? homes[j.parent]?.home : undefined, base = j.parent ? at.get(j.parent) : undefined;
    const set = carriedBy(joints, j.child);
    if (!d || (j.parent && set.has(j.parent))) continue;
    const seat = home && base ? base.clone().multiply(matrix(home).invert()) : new Matrix4(), axis = new Vector3(...j.axis), o = new Vector3(...j.origin);
    const own = TURNS.has(j.type) ? new Matrix4().makeTranslation(o).multiply(new Matrix4().makeRotationAxis(axis, (d * Math.PI) / 180)).multiply(new Matrix4().makeTranslation(o.clone().negate())) : new Matrix4().makeTranslation(axis.multiplyScalar(d));
    const m = seat.clone().multiply(own).multiply(seat.invert());
    for (const p of set) at.get(p)?.premultiply(m);
  }
  const p = new Vector3(), q = new Quaternion(), s = new Vector3();
  return { at: new Map([...at].map(([id, m]) => { m.decompose(p, q, s); return [id, { position: p.toArray() as V3, quat: [q.x, q.y, q.z, q.w] as Q4 }]; })), hidden: new Set(), lift: 0 };
}
