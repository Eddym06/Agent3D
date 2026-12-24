/** De los 21 puntos de la cámara a la mano 3D de plugins/hands: ángulos dentro de sus topes, muñeca y qué dedos se ven de verdad.
 *
 * Ejes de cámara aquí: X a la derecha de la imagen, Y arriba, Z hacia quien mira; mm. Puntos en el orden del detector:
 * 0 muñeca, 1–4 pulgar, 5–8 índice, 9–12 corazón, 13–16 anular, 17–20 meñique (de dentro afuera).
 */
import { Matrix3, Matrix4, Quaternion, Vector3 } from "three";
import { boneOf, CHAINS, type Digit, DIGITS, type FingerName, FINGERS, LIMITS, pose, type Posture, REST } from "../hands/anatomy";
import type { Side } from "./types";

export const HAND_MM = 185;
const DEG = 180 / Math.PI;
export const first = (d: Digit) => 1 + DIGITS.indexOf(d) * 4;
const FOLLOW = 0.62;
const clamp = (v: number, [lo, hi]: readonly [number, number]) => Math.min(Math.max(v, lo), hi);

export const flat = (p: Posture): number[] => DIGITS.flatMap((d) => [...p[d]]);
export const unflat = (v: readonly number[]): Posture => ({ thumb: v.slice(0, 5), index: v.slice(5, 8), middle: v.slice(8, 11), ring: v.slice(11, 14), pinky: v.slice(14, 17) }) as unknown as Posture;
export const JOINT_LIMITS = DIGITS.flatMap((d) => LIMITS[d]);

/** Puntos [x, y, z, …] que daría una mano con esa postura. Sirve para probar y para dibujar. */
export function pointsOf(p: Posture, world: Matrix4): Vector3[] {
  const bones = pose(p), out = [new Vector3()];
  for (const d of DIGITS) {
    for (const s of [0, 1, 2] as const) out.push(new Vector3().setFromMatrixPosition(bones[boneOf(d, s)]!));
    out.push(new Vector3(0, CHAINS[d].bones[2], 0).applyMatrix4(bones[boneOf(d, 2)]!));
  }
  return out.map((v) => v.applyMatrix4(world));
}

export const toVectors = (v: readonly number[], k = 1): Vector3[] => Array.from({ length: v.length / 3 }, (_, i) => new Vector3(v[i * 3]! * k, v[i * 3 + 1]! * k, v[i * 3 + 2]! * k));
/** Del detector (metros, Y abajo, Z hacia el fondo) a los ejes de aquí. */
export const fromWorld = (v: readonly number[]): Vector3[] => Array.from({ length: 21 }, (_, i) => new Vector3(v[i * 3]! * 1000, -v[i * 3 + 1]! * 1000, -v[i * 3 + 2]! * 1000));

const PALM = [0, 5, 9, 13, 17];
const MODEL = [new Vector3(), ...FINGERS.map((f) => new Vector3(...CHAINS[f].base))];
const mean = (v: Vector3[]) => v.reduce((a, b) => a.add(b), new Vector3()).divideScalar(v.length);

/** Giro, tamaño y sitio de la palma por mínimos cuadrados sobre la muñeca y los cuatro nudillos. */
export function fitPalm(points: Vector3[], side: Side): { quat: Quaternion; scale: number; origin: Vector3 } {
  const model = MODEL.map((v) => (side === "left" ? new Vector3(-v.x, v.y, v.z) : v.clone())), seen = PALM.map((i) => points[i]!.clone());
  const cm = mean(model), cs = mean(seen);
  const a = model.map((v) => v.clone().sub(cm)), b = seen.map((v) => v.clone().sub(cs));
  const size = (v: Vector3[]) => Math.sqrt(v.reduce((s, x) => s + x.lengthSq(), 0)), scale = size(b) / size(a);
  const frame = (v: Vector3[]) => {
    const y = v[1]!.clone().add(v[2]!).add(v[3]!).add(v[4]!).divideScalar(4).sub(v[0]!).normalize(), x = v[4]!.clone().sub(v[1]!);
    x.addScaledVector(y, -x.dot(y)).normalize();
    return new Matrix4().makeBasis(x, y, x.clone().cross(y));
  };
  const quat = new Quaternion().setFromRotationMatrix(frame(b).multiply(frame(a).transpose()));
  for (let pass = 0; pass < 4; pass++) {
    // Paso de Gauss-Newton sobre el giro: Σ (|p|²I − ppᵀ) δ = Σ p × (q − p)
    const A = new Matrix3().set(1e-6, 0, 0, 0, 1e-6, 0, 0, 0, 1e-6), e = A.elements, g = new Vector3();
    a.forEach((m, i) => {
      const p = m.clone().applyQuaternion(quat).multiplyScalar(scale), n = p.lengthSq(), v = p.toArray();
      for (let r = 0; r < 3; r++) for (let c = 0; c < 3; c++) e[c * 3 + r]! += (r === c ? n : 0) - v[r]! * v[c]!;
      g.add(p.clone().cross(b[i]!.clone().sub(p)));
    });
    const step = g.applyMatrix3(A.invert()), angle = step.length();
    if (angle < 1e-7) break;
    quat.premultiply(new Quaternion().setFromAxisAngle(step.divideScalar(angle), Math.min(angle, 0.5))).normalize();
  }
  return { quat, scale, origin: cs.sub(cm.applyQuaternion(quat).multiplyScalar(scale)) };
}

/** Ecuaciones pequeñas A·x = b por eliminación, con pivote. */
function linear(a: number[][], b: number[]): number[] {
  const n = b.length;
  for (let i = 0; i < n; i++) {
    let p = i;
    for (let r = i + 1; r < n; r++) if (Math.abs(a[r]![i]!) > Math.abs(a[p]![i]!)) p = r;
    [a[i], a[p]] = [a[p]!, a[i]!]; [b[i], b[p]] = [b[p]!, b[i]!];
    const pivot = a[i]![i]! || 1e-12;
    for (let r = i + 1; r < n; r++) { const f = a[r]![i]! / pivot; if (f) { for (let c = i; c < n; c++) a[r]![c]! -= f * a[i]![c]!; b[r]! -= f * b[i]!; } }
  }
  for (let i = n - 1; i >= 0; i--) { for (let c = i + 1; c < n; c++) b[i]! -= a[i]![c]! * b[c]!; b[i]! /= a[i]![i]! || 1e-12; }
  return b;
}

const scratch = pose(REST);
/** Hacia dónde van los tres huesos del pulgar con esos ángulos, en el espacio de la mano. */
function thumbWays(q: readonly number[]): Vector3[] {
  pose({ ...REST, thumb: q as unknown as Posture["thumb"] }, scratch);
  return [0, 1, 2].map((s) => new Vector3(0, 1, 0).transformDirection(scratch[boneOf("thumb", s as 0 | 1 | 2)]!));
}

/** El pulgar tiene cinco giros y tres direcciones no bastan para fijarlos: se busca lo más parecido sin forzar la articulación. */
function thumb(ways: Vector3[], from: readonly number[]): number[] {
  const x = [...from], rest = REST.thumb, lim = LIMITS.thumb;
  const residual = (q: readonly number[]) => [
    ...thumbWays(q).flatMap((w, i) => [(w.x - ways[i]!.x) * 60, (w.y - ways[i]!.y) * 60, (w.z - ways[i]!.z) * 60]),
    ...q.map((v, i) => (v - rest[i]!) / (i === 2 ? 60 : 160)), ...q.map((v, i) => (v - clamp(v, lim[i] as [number, number])) * 0.8),
  ];
  let r = residual(x), cost = r.reduce((s, e) => s + e * e, 0), damp = 1e-2;
  for (let pass = 0; pass < 8; pass++) {
    const J = x.map((old, i) => { x[i] = old + 0.3; const s = residual(x); x[i] = old; return s.map((e, k) => (e - r[k]!) / 0.3); });
    const A = J.map((a, i) => J.map((b, j) => a.reduce((s, e, k) => s + e * b[k]!, 0) * (i === j ? 1 + damp : 1))), g = J.map((a) => -a.reduce((s, e, k) => s + e * r[k]!, 0));
    const next = linear(A, g).map((d, i) => x[i]! + Math.min(Math.max(d, -25), 25)), s = residual(next), total = s.reduce((t, e) => t + e * e, 0);
    if (total < cost) { const small = cost - total < 1e-4 * cost; next.forEach((v, i) => { x[i] = v; }); r = s; cost = total; damp = Math.max(damp / 5, 1e-6); if (small) break; } else damp *= 8;
  }
  return x.map((v, i) => clamp(v, lim[i] as [number, number]));
}

export interface Solved { posture: Posture; quat: Quaternion; /** Tamaño frente a la mano modelo. */ scale: number; origin: Vector3 }

/** Ángulos de la mano a partir de sus 21 puntos. `last` da continuidad al pulgar. */
export function solveHand(points: Vector3[], side: Side, last?: Posture): Solved {
  const { quat, scale, origin } = fitPalm(points, side), back = quat.clone().invert(), left = side === "left";
  // En el espacio de la mano derecha: la izquierda se resuelve reflejada.
  const local = points.map((p) => { const v = p.clone().sub(origin).applyQuaternion(back); if (left) v.x = -v.x; return v; });
  const way = (i: number) => { const d = local[i + 1]!.clone().sub(local[i]!); return d.lengthSq() > 1e-9 ? d.normalize() : new Vector3(0, 1, 0); };
  const out = { ...REST } as Posture;
  for (const f of FINGERS) {
    const i = first(f), a = way(i), b = way(i + 1), c = way(i + 2), lim = LIMITS[f] as [number, number][];
    // Con el nudillo muy doblado la separación no se distingue: se arrima a la postura de reposo.
    const flex = Math.atan2(-a.z, Math.hypot(a.x, a.y) * (a.y < -0.05 ? -1 : 1)) * DEG, sure = Math.min(1, Math.hypot(a.x, a.y) / 0.2);
    const wide = clamp((a.y < -0.05 ? 0 : Math.atan2(-a.x, Math.max(a.y, 1e-3)) * DEG) * sure + REST[f][0] * (1 - sure), lim[0]!), knuckle = clamp(flex, lim[1]!);
    const turned = new Matrix4().makeRotationZ(wide / DEG).multiply(new Matrix4().makeRotationX(-knuckle / DEG)).transpose();
    const bend = (v: Vector3) => { const w = v.clone().transformDirection(turned), x = Math.atan2(-w.z, w.y) * DEG; return x < -90 ? x + 360 : x; };
    // La falange media y la última van unidas: la media pesa más porque se ve mejor.
    const g1 = bend(b), g2 = bend(c) - g1;
    out[f as FingerName] = [wide, knuckle, clamp((g1 + 0.35 * FOLLOW * g2) / (1 + 0.35 * FOLLOW * FOLLOW), lim[2]!)];
  }
  out.thumb = thumb([way(1), way(2), way(3)], last?.thumb ?? REST.thumb) as unknown as Posture["thumb"];
  return { posture: out, quat, scale, origin };
}

/** El canto de la mano también tapa: la palma no acaba en la línea de los puntos. */
const EDGE = [[0, 5, 0.75], [1, 5, 0.75], [5, 9, 0.75], [9, 13, 0.75], [13, 17, 0.75], [0, 17, 1.4]] as const;
/** Qué parte de cada dedo tiene delante la palma u otro dedo, visto desde la cámara: 1 = se ve entero, 0 = tapado. */
export function visibility(p: Vector3[], scale = 1): number[] {
  const size = 9 * scale;
  const inPalm = (q: Vector3) => {
    const ring = [0, 1, 5, 9, 13, 17].map((i) => p[i]!);
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const a = ring[i]!, b = ring[j]!;
      if (a.y > q.y !== b.y > q.y && q.x < ((b.x - a.x) * (q.y - a.y)) / (b.y - a.y) + a.x) inside = !inside;
    }
    if (!inside) return false;
    const n = ring[2]!.clone().sub(ring[0]!).cross(ring[5]!.clone().sub(ring[0]!));
    if (Math.abs(n.z) < 1e-6) return false;
    // Profundidad de la palma justo delante o detrás de ese punto.
    const z = ring[0]!.z - (n.x * (q.x - ring[0]!.x) + n.y * (q.y - ring[0]!.y)) / n.z;
    return z > q.z + size * 1.3;
  };
  const bones = DIGITS.flatMap((o) => [0, 1, 2].map((s) => [first(o) + s, first(o) + s + 1, 0.75] as const));
  return DIGITS.map((d) => {
    const i = first(d);
    return 1 - ([[i + 1, 0.2], [i + 2, 0.25], [i + 3, 0.55]] as const).reduce((sum, [k, w]) => {
      const q = p[k]!;
      const hidden = inPalm(q) || [...EDGE, ...bones.filter(([o]) => o < i || o > i + 3)].some(([from, to, wide]) => {
        const a = p[from]!, b = p[to]!, ex = b.x - a.x, ey = b.y - a.y;
        const u = Math.min(Math.max(((q.x - a.x) * ex + (q.y - a.y) * ey) / (ex * ex + ey * ey || 1), 0), 1);
        return Math.hypot(a.x + u * ex - q.x, a.y + u * ey - q.y) < size * wide && a.z + u * (b.z - a.z) > q.z + size * 1.2;
      });
      return sum + (hidden ? w : 0);
    }, 0);
  });
}

/** Dónde está la mano delante de la cámara, sabiendo su tamaño: la posición que mejor explica los puntos de la imagen. mm. */
export function locate(rel: Vector3[], image: readonly number[], fovDeg: number, aspect: number): Vector3 {
  const k = 2 * Math.tan(fovDeg / 2 / DEG), A = [[1e-9, 0, 0], [0, 1e-9, 0], [0, 0, 1e-9]], b = [0, 0, 0];
  const add = (row: number[], y: number) => { for (let r = 0; r < 3; r++) { for (let c = 0; c < 3; c++) A[r]![c]! += row[r]! * row[c]!; b[r]! += row[r]! * y; } };
  rel.forEach((p, i) => {
    const u = (image[i * 3]! - 0.5) * k, v = ((0.5 - image[i * 3 + 1]!) * k) / aspect;
    add([1, 0, u], -p.x - u * p.z);
    add([0, 1, v], -p.y - v * p.z);
  });
  return new Vector3(...(linear(A, b) as [number, number, number]));
}

