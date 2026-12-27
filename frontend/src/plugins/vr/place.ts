/** Cuentas de las gafas: dónde queda el modelo y cómo se mueve con las manos. Las gafas miden en metros con Y arriba; la escena, en mm con Z arriba. */
import { Box3, Matrix4, Quaternion, Vector3 } from "three";

export interface Seat { position: Vector3; quaternion: Quaternion; /** mm de la escena por metro de la sala. */ scale: number }
const STAND = new Quaternion().setFromAxisAngle(new Vector3(1, 0, 0), Math.PI / 2), UP = new Vector3(0, 0, 1);

export const seatMatrix = (s: Seat) => new Matrix4().compose(s.position, s.quaternion, new Vector3(s.scale, s.scale, s.scale));

/** El modelo delante de la persona, a tamaño real si cabe en la sala: lo pequeño, sobre una mesa imaginaria; lo grande, en el suelo. `heading`: hacia dónde mira la cámara, en el plano. */
export function seat(box: Box3, heading: Vector3): Seat {
  const size = box.getSize(new Vector3()), long = Math.max(size.x, size.y, size.z, 1), scale = long < 120 ? long / 0.35 : long > 3500 ? long / 2.5 : 1000;
  const tall = long / scale, table = tall < 1.2, away = table ? 0.55 + tall / 2 : 0.9 + tall / 2, yaw = Math.atan2(-heading.x, heading.y);
  const quaternion = new Quaternion().setFromAxisAngle(UP, yaw).multiply(STAND), foot = new Vector3((box.min.x + box.max.x) / 2, (box.min.y + box.max.y) / 2, box.min.z);
  return { scale, quaternion, position: foot.sub(new Vector3(0, table ? 0.85 : 0, -away).multiplyScalar(scale).applyQuaternion(quaternion)) };
}

/** Una o dos manos (en metros, en la sala) agarran el modelo: lo que había bajo cada mano sigue bajo ella. Con dos, además gira sobre la vertical y cambia de tamaño. */
export function drag(from: Seat, was: Vector3[], now: Vector3[]): Seat {
  const world = (s: Seat, p: Vector3) => p.clone().multiplyScalar(s.scale).applyQuaternion(s.quaternion).add(s.position);
  const mid = (p: Vector3[]) => p.reduce((a, b) => a.add(b), new Vector3()).divideScalar(p.length);
  const next: Seat = { scale: from.scale, quaternion: from.quaternion.clone(), position: new Vector3() };
  if (was.length > 1 && now.length > 1) {
    const a = was[1]!.clone().sub(was[0]!), b = now[1]!.clone().sub(now[0]!);
    next.scale = Math.min(Math.max((from.scale * Math.max(a.length(), 0.02)) / Math.max(b.length(), 0.02), 5), 100_000);
    if (Math.hypot(a.x, a.z) > 0.03 && Math.hypot(b.x, b.z) > 0.03) next.quaternion.multiply(new Quaternion().setFromAxisAngle(new Vector3(0, 1, 0), Math.atan2(a.x, a.z) - Math.atan2(b.x, b.z)));
  }
  next.position.copy(world(from, mid(was))).sub(mid(now).multiplyScalar(next.scale).applyQuaternion(next.quaternion));
  return next;
}
