/** Cuentas de los dedos y de la mesa. Metros, con Y arriba. */
import { Vector3 } from "three";

export interface Spot { x: number; y: number; z: number; yaw: number; scale: number }
type Point = { x: number; y: number };

/** Con qué escala empieza: la real, salvo que no quepa en una habitación. */
export const firstScale = (long: number) => (long > 3 ? 0.8 / long : 1);

/** La pieza mira hacia la persona. */
export const facing = (at: Vector3, eye: Vector3) => Math.atan2(eye.x - at.x, eye.z - at.z);

/** Dos dedos: separarlos agranda y girarlos gira. Cerca del tamaño real se queda en él. */
export function pinch(start: Spot, was: [Point, Point], now: [Point, Point]): Spot {
  const d = ([a, b]: [Point, Point]) => ({ x: b.x - a.x, y: b.y - a.y }), a = d(was), b = d(now);
  let scale = Math.min(Math.max((start.scale * Math.max(Math.hypot(b.x, b.y), 10)) / Math.max(Math.hypot(a.x, a.y), 10), 0.02), 50);
  if (Math.abs(scale - 1) < 0.06) scale = 1;
  return { ...start, scale, yaw: start.yaw - (Math.atan2(b.y, b.x) - Math.atan2(a.y, a.x)) };
}
