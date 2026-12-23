/** Cómo se coge cada herramienta: su sitio en la mano y los dedos cerrándose sobre el mango. Geometría de dibujo, no cálculo de agarre. */
import { Euler, Matrix4, Quaternion, Vector3 } from "three";
import { boneOf, CHAINS, type Digit, DIGITS, LIMITS, pad, pose, type Posture } from "../hands/anatomy";
import type { Fit, GripKind, Handle, Side, Tool } from "./types";

const MIRROR = new Matrix4().makeScale(-1, 1, 1);
/** Al mango le toca la palma: distancia de su eje al plano de los nudillos, sin contar su radio. */
const PALM = 12.5;
/** Dedos relajados alrededor de cada agarre: de aquí parten antes de cerrarse. */
export const OPEN: Record<GripKind, Posture> = {
  none: { thumb: [6, -6, 8, 10, 14], index: [4, 24, 28], middle: [0, 26, 30], ring: [-4, 28, 32], pinky: [-10, 30, 32] },
  driver: { thumb: [10, -8, 14, 8, 10], index: [2, 30, 24], middle: [0, 40, 40], ring: [-3, 46, 48], pinky: [-8, 50, 50] },
  fist: { thumb: [14, -6, 18, 14, 16], index: [2, 40, 50], middle: [0, 42, 52], ring: [-3, 44, 54], pinky: [-8, 46, 54] },
  pistol: { thumb: [10, 2, 14, 10, 12], index: [4, 20, 40], middle: [0, 42, 52], ring: [-3, 44, 54], pinky: [-8, 46, 54] },
  precision: { thumb: [18, -12, 18, 10, 14], index: [2, 42, 34], middle: [0, 50, 44], ring: [-3, 58, 60], pinky: [-9, 60, 62] },
};

/** De la herramienta (mm reales) a la mano modelo derecha, también en mm reales. `size` = tamaño de la mano frente a la modelo. */
export function seat(kind: GripKind, h: Handle, motion: Tool["motion"], posture: Posture, size: number): Matrix4 {
  const from = new Vector3(...h.from), to = new Vector3(...h.to), along = from.clone().sub(to).normalize(); // Hacia la punta
  let center: Vector3, dir: Vector3, hold: Vector3, up: Vector3, toolUp: Vector3;
  if (kind === "precision") {
    const bones = pose(posture), pinch = pad(bones, "thumb").center.add(pad(bones, "index").center).multiplyScalar(0.5), web = new Vector3(-20, 74, 7);
    dir = pinch.clone().sub(web).normalize();
    center = pinch; hold = from.clone().lerp(to, 0.12); up = new Vector3(-1, 0, 0); toolUp = new Vector3(1, 0, 0);
  } else {
    dir = (kind === "driver" ? new Vector3(-0.72, 0.62, -0.3) : new Vector3(-0.96, kind === "pistol" ? 0.2 : 0.28, 0)).normalize();
    center = new Vector3(kind === "driver" ? -2 : 3, kind === "driver" ? 66 : 74, -(PALM + h.radius / size));
    hold = from.clone().lerp(to, kind === "driver" ? 0.55 : kind === "pistol" ? 0.6 : 0.5);
    // Las llaves se cogen con el dorso hacia fuera; martillo y taladro trabajan hacia donde apuntan los nudillos.
    const knuckles = motion === "strike" || kind === "pistol";
    toolUp = Math.abs(along.z) > 0.9 ? new Vector3(0, 1, 0) : new Vector3(0, 0, 1);
    up = knuckles ? new Vector3(0, -1, 0) : new Vector3(0, 0, 1);
  }
  const basis = (d: Vector3, u: Vector3) => { const y = u.clone().addScaledVector(d, -u.dot(d)).normalize(); return new Matrix4().makeBasis(d, y, d.clone().cross(y)); };
  return new Matrix4().makeTranslation(center.multiplyScalar(size)).multiply(basis(dir, up)).multiply(basis(along, toolUp).transpose()).multiply(new Matrix4().makeTranslation(hold.negate()));
}

/** Aplica el ajuste de la persona girando alrededor del centro del mango y, en la izquierda, refleja el agarre. */
export function seatWith(kind: GripKind, h: Handle, motion: Tool["motion"], posture: Posture, size: number, fit: Fit, side: Side): Matrix4 {
  const m = seat(kind, h, motion, posture, size), c = new Vector3(...h.from).add(new Vector3(...h.to)).multiplyScalar(0.5).applyMatrix4(m), r = fit.rotation.map((x) => (x * Math.PI) / 180) as [number, number, number];
  m.premultiply(new Matrix4().makeTranslation(c.clone().negate())).premultiply(new Matrix4().makeRotationFromEuler(new Euler(...r))).premultiply(new Matrix4().makeTranslation(c.add(new Vector3(...fit.position))));
  return side === "left" ? MIRROR.clone().multiply(m).multiply(MIRROR) : m;
}

/** Distancia entre dos segmentos. */
function gap(p: Vector3, q: Vector3, a: Vector3, b: Vector3): number {
  let best = Infinity;
  const e = b.clone().sub(a), n = e.lengthSq() || 1;
  for (let i = 0; i <= 4; i++) {
    const x = p.clone().lerp(q, i / 4), u = Math.min(Math.max(x.clone().sub(a).dot(e) / n, 0), 1);
    best = Math.min(best, x.distanceTo(a.clone().addScaledVector(e, u)));
  }
  return best;
}

const CLOSED: Posture = { thumb: [44, -2, 24, 40, 50], index: [2, 88, 100], middle: [0, 90, 104], ring: [-3, 92, 104], pinky: [-8, 92, 102] };
const between = (d: Digit, a: Posture, b: Posture, k: number) => a[d].map((v, i) => Math.min(Math.max(v + (b[d][i]! - v) * k, LIMITS[d][i]![0]), LIMITS[d][i]![1]));

/** Cierra cada dedo hasta que toca el mango. `m`: de la herramienta a la mano. Devuelve la postura y a cuánto se queda cada dedo, mm. */
export function wrap(start: Posture, h: Handle, m: Matrix4, size: number, digits: readonly Digit[] = DIGITS): { posture: Posture; miss: Partial<Record<Digit, number>> } {
  const k = 1 / size, a = new Vector3(...h.from).applyMatrix4(m).multiplyScalar(k), b = new Vector3(...h.to).applyMatrix4(m).multiplyScalar(k), r = h.radius * k;
  const out = { ...start } as Posture, miss: Partial<Record<Digit, number>> = {};
  for (const d of digits) {
    const c = CHAINS[d];
    const room = (q: number[]) => {
      const bones = pose({ ...start, [d]: q } as Posture);
      return Math.min(...([1, 2] as const).map((s) => {
        const bone = bones[boneOf(d, s)]!;
        return gap(new Vector3().applyMatrix4(bone), new Vector3(0, c.bones[s] * 0.8, 0).applyMatrix4(bone), a, b) - r - (c.radii[s]! + c.radii[s + 1]!) * 0.44;
      }));
    };
    let best = 0, near = Infinity;
    for (let i = 0; i <= 40; i++) {
      const x = i / 40, free = room(between(d, start, CLOSED, x));
      if (free <= 0) { best = Math.max(0, x - 1 / 80); near = 0; break; }
      if (free < near - 1e-6) { near = free; best = x; }
    }
    // Un dedo que ya empieza dentro del mango se abre en vez de cerrarse.
    if (best === 0 && room(between(d, start, CLOSED, 0)) < 0) for (let i = 1; i <= 30; i++) { best = -i / 20; if (room(between(d, start, CLOSED, best)) >= 0) break; }
    miss[d] = near;
    (out as Record<Digit, number[]>)[d] = near < 16 ? between(d, start, CLOSED, best) : [...start[d]];
  }
  return { posture: out, miss };
}

/** Dedos que tocan el mango en cada agarre; los demás se quedan como los tenía la persona. */
export const HOLDS: Record<GripKind, readonly Digit[]> = { none: [], driver: DIGITS, fist: DIGITS, pistol: DIGITS, precision: ["thumb", "index", "middle"] };

export const lerpPosture = (a: Posture, b: Posture, k: number): Posture => Object.fromEntries(DIGITS.map((d) => [d, a[d].map((v, i) => v + (b[d][i]! - v) * k)])) as unknown as Posture;

/** Separación entre las yemas de pulgar e índice, mm de mano modelo. */
export function aperture(p: Posture): number {
  const bones = pose(p), a = pad(bones, "thumb"), b = pad(bones, "index");
  return Math.max(0, a.center.distanceTo(b.center) - a.radius - b.radius);
}
/** Punto entre las yemas: la «punta» de una mano sin herramienta. */
export function pinchPoint(p: Posture): Vector3 { const bones = pose(p); return pad(bones, "thumb").center.add(pad(bones, "index").center).multiplyScalar(0.5); }

/** Separa un giro en vuelta alrededor de Z e inclinación. */
export function twistOf(q: Quaternion): { twist: number; tilt: Quaternion } {
  const n = Math.hypot(q.z, q.w), twist = n < 1e-9 ? 0 : 2 * Math.atan2(q.z, q.w);
  return { twist, tilt: q.clone().multiply(new Quaternion().setFromAxisAngle(new Vector3(0, 0, 1), -twist)) };
}
