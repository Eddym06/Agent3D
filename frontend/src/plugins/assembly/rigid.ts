/** Cuentas de colocación: movimientos rígidos, pasos de ajuste y arrastre sobre un eje, un plano o un giro. */
import { Quaternion, type Ray, Vector3 } from "three";
import type { Joint, Pose } from "../../core/contract.gen";
import type { Vec3 } from "../../core/scene";
import type { Doc } from "../../core/store";

export interface Rigid { turn: Quaternion; pivot: Vector3; shift: Vector3 }

export const still = (pivot: Vector3): Rigid => ({ turn: new Quaternion(), pivot, shift: new Vector3() });

/** Gira alrededor del pivote y después desplaza, igual que parts.move. */
export function applyRigid(m: Rigid, p: Pose): Pose {
  const at = new Vector3(...p.position).sub(m.pivot).applyQuaternion(m.turn).add(m.pivot).add(m.shift);
  return { position: at.toArray(), quat: m.turn.clone().multiply(new Quaternion(...p.quat)).normalize().toArray() as Pose["quat"] };
}

/** Redondea al paso; 0 = sin paso. */
export const snapTo = (v: number, step: number) => (step > 0 ? Math.round(v / step) * step : v);

/** Centro de lo elegido. Con una pieza es un punto fijo de ella, así que no baila al girarla. */
export function centerOf(doc: Doc, ids: string[]): Vector3 {
  const low = new Vector3(Infinity, Infinity, Infinity), high = low.clone().negate(), v = new Vector3();
  for (const id of ids) {
    const part = doc.parts[id]!, g = doc.geometries[part.geometry]!, q = new Quaternion(...part.pose.quat), t = new Vector3(...part.pose.position);
    const a = new Vector3(...g.bbox_min), b = new Vector3(...g.bbox_max);
    if (ids.length === 1) return a.add(b).multiplyScalar(0.5).applyQuaternion(q).add(t);
    for (let i = 0; i < 8; i++) {
      v.set(i & 1 ? b.x : a.x, i & 2 ? b.y : a.y, i & 4 ? b.z : a.z).applyQuaternion(q).add(t);
      low.min(v); high.max(v);
    }
  }
  return low.add(high).multiplyScalar(0.5);
}

/** Cuánto se ha apartado una pieza de su montaje: mm entre centros y grados. */
export function awayFromHome(doc: Doc, id: string): { mm: number; deg: number } {
  const part = doc.parts[id]!, g = doc.geometries[part.geometry]!;
  const c = new Vector3(...g.bbox_min).add(new Vector3(...g.bbox_max)).multiplyScalar(0.5);
  const at = (p: Pose) => c.clone().applyQuaternion(new Quaternion(...p.quat)).add(new Vector3(...p.position));
  const deg = (new Quaternion(...part.pose.quat).angleTo(new Quaternion(...part.home.quat)) * 180) / Math.PI;
  const mm = at(part.pose).distanceTo(at(part.home));
  return { mm: mm < 1e-4 ? 0 : mm, deg: deg < 1e-3 ? 0 : deg };
}

/** Punto de la recta más cercano al rayo, como distancia desde `origin`. null si van casi en paralelo. */
export function alongAxis(ray: Ray, origin: Vector3, dir: Vector3): number | null {
  const w = origin.clone().sub(ray.origin), b = dir.dot(ray.direction), den = 1 - b * b;
  if (den < 1e-4) return null;
  return (b * ray.direction.dot(w) - dir.dot(w)) / den;
}

/** Ángulo del puntero alrededor del eje, en radianes. null si el plano de giro se ve de canto. */
export function aroundAxis(ray: Ray, origin: Vector3, dir: Vector3, zero: Vector3): number | null {
  const slope = ray.direction.dot(dir);
  if (Math.abs(slope) < 0.08) return null;
  const v = ray.origin.clone().addScaledVector(ray.direction, origin.clone().sub(ray.origin).dot(dir) / slope).sub(origin);
  return Math.atan2(v.dot(dir.clone().cross(zero)), v.dot(zero));
}

/** Suma el tramo corto: permite dar más de una vuelta. */
export function unwrap(total: number, angle: number): number {
  return total + Math.atan2(Math.sin(angle - total), Math.cos(angle - total));
}

/** Dos direcciones perpendiculares a d. */
export function across(d: Vector3): [Vector3, Vector3] {
  const a = new Vector3(...(Math.abs(d.z) < 0.9 ? [0, 0, 1] : [1, 0, 0]) as Vec3).cross(d).normalize();
  return [a, d.clone().cross(a)];
}

export type Drive = "slide" | "spin";
export interface JointHandle { joint: Joint; drive: Drive; origin: Vector3; axis: Vector3 }

/** Junta que gobierna una pieza. Sube por las uniones fijas: la placa atornillada a la mandíbula se mueve con la junta de la mandíbula. */
export function drivingJoint(doc: Doc, id: string): Joint | null {
  const seen = new Set<string>();
  for (let part: string | null | undefined = id; part && !seen.has(part);) {
    seen.add(part);
    const own: Joint[] = Object.values(doc.joints).filter((j) => j.child === part);
    const free = own.find((j) => j.type === "revolute" || j.type === "slider" || j.type === "cylindrical");
    if (free) return free;
    part = own.find((j) => j.type === "fixed")?.parent;
  }
  return null;
}

/** Eje actual de la junta: el del montaje, llevado con la pieza base. */
export function jointHandle(doc: Doc, joint: Joint): JointHandle {
  const origin = new Vector3(...joint.origin), axis = new Vector3(...(joint.axis ?? [0, 0, 1]));
  const base = joint.parent ? doc.parts[joint.parent] : null;
  if (base?.pose && base.home) {
    const home = new Quaternion(...base.home.quat).invert(), now = new Quaternion(...base.pose.quat);
    origin.sub(new Vector3(...base.home.position)).applyQuaternion(home).applyQuaternion(now).add(new Vector3(...base.pose.position));
    axis.applyQuaternion(home).applyQuaternion(now);
  }
  return { joint, drive: joint.type === "slider" ? "slide" : "spin", origin, axis: axis.normalize() };
}
