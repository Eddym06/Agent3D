/** Ajusta la mano entera a lo que se ve en la imagen: 17 ángulos y la muñeca a la vez, por mínimos cuadrados.
 *
 * El detector acierta bien dónde cae cada punto en la imagen y mal a qué profundidad está. Como los huesos no se estiran, la profundidad
 * sale de cuánto se acortan en la imagen; la que da el detector solo sirve de pista para no confundir delante con detrás.
 */
import { Quaternion, Vector3 } from "three";
import { boneOf, CHAINS, DIGITS, FINGERS, pose, type Posture, REST } from "../hands/anatomy";
import { fitPalm, flat, fromWorld, HAND_MM, JOINT_LIMITS, solveHand, unflat } from "./landmarks";
import type { Side } from "./types";

const RAD = Math.PI / 180, FOLLOW = 0.62, N = 23, M = 17;
/** Ejes de la base del pulgar en la mano, tal como los usa hands/anatomy: X, Y y Z seguidos. */
const THUMB = (() => { const e = pose({ ...REST, thumb: [0, 0, 0, 0, 0] })[boneOf("thumb", 0)]!.elements; return [e[0]!, e[1]!, e[2]!, e[4]!, e[5]!, e[6]!, e[8]!, e[9]!, e[10]!]; })();
const BASES = DIGITS.map((d) => CHAINS[d].base), BONES = DIGITS.map((d) => CHAINS[d].bones);

/** Proporciones de la mano de la persona frente a la modelo: nudillos (5 × x, y, z) y huesos (5 × 3). null = las de la modelo. */
export interface Shape { bases: number[][]; bones: number[][] }

/** Los 21 puntos de la mano modelo derecha, 63 números en `out`. Lo mismo que `pointsOf`, sin matrices: se llama miles de veces por segundo. */
export function joints(q: ArrayLike<number>, shape: Shape | null, out: Float64Array): Float64Array {
  out[0] = out[1] = out[2] = 0;
  const bases = shape?.bases ?? BASES, bones = shape?.bones ?? BONES;
  for (let d = 0; d < 5; d++) {
    const at = 3 + d * 12, base = bases[d]!, len = bones[d]!, j = d ? 5 + (d - 1) * 3 : 0;
    let x = base[0]!, y = base[1]!, z = base[2]!, f1: number, f2: number, f3: number, cz: number, sz: number, cy = 1, sy = 0;
    if (d) { const a = q[j]! * RAD; cz = Math.cos(a); sz = Math.sin(a); f1 = q[j + 1]!; f2 = f1 + q[j + 2]!; f3 = f2 + q[j + 2]! * FOLLOW; }
    else { const a = -q[1]! * RAD, b = -q[2]! * RAD; cz = Math.cos(a); sz = Math.sin(a); cy = Math.cos(b); sy = Math.sin(b); f1 = q[0]!; f2 = f1 + q[3]!; f3 = f2 + q[4]!; }
    out[at] = x; out[at + 1] = y; out[at + 2] = z;
    for (let s = 0; s < 3; s++) {
      const f = (s === 0 ? f1 : s === 1 ? f2 : f3) * RAD, c = Math.cos(f), w = -Math.sin(f), l = len[s]!;
      // Ry sobre (0, c, w) y luego Rz
      const ax = sy * w, az = cy * w, bx = cz * ax - sz * c, by = sz * ax + cz * c;
      if (d) { x += bx * l; y += by * l; z += az * l; }
      else { x += (THUMB[0]! * bx + THUMB[3]! * by + THUMB[6]! * az) * l; y += (THUMB[1]! * bx + THUMB[4]! * by + THUMB[7]! * az) * l; z += (THUMB[2]! * bx + THUMB[5]! * by + THUMB[8]! * az) * l; }
      const o = at + 3 + s * 3;
      out[o] = x; out[o + 1] = y; out[o + 2] = z;
    }
  }
  return out;
}

export interface View { fov_deg: number; width: number; height: number; hand_mm: number; shape: Shape | null }
export interface Fitted { posture: Posture; quat: Quaternion; /** Muñeca en ejes de cámara, mm. */ pos: Vector3; /** Error medio en la imagen, en tanto por uno del tamaño de la mano. */ miss: number }

const LO = Float64Array.from(JOINT_LIMITS, (l) => l[0]), HI = Float64Array.from(JOINT_LIMITS, (l) => l[1]), HOME = Float64Array.from(flat(REST));
/** Cuánto pesa la postura de reposo: el giro propio del pulgar casi no se ve; la separación de los dedos se ve bien. */
const EASE = Float64Array.from([70, 70, 45, 70, 70, ...FINGERS.flatMap(() => [30, 95, 110])]);
/** Lo que se fía de cada punto: los nudillos y la muñeca son más firmes que las yemas. */
const TRUST = Float64Array.from({ length: 21 }, (_, i) => (i === 0 ? 0.8 : i === 1 ? 0.45 : [5, 9, 13, 17].includes(i) ? 1.1 : 1));
export const TUNE = { z: 26, robustZ: 0, ease: 1, last: 40 };
const ROWS = 21 * 3 + M * 3 + 6;

/** `before`: el fotograma anterior, para arrancar cerca y no temblar. */
export function fitHand(image: readonly number[], world: readonly number[], side: Side, v: View, before?: Fitted | null, steps = 7): Fitted {
  const mirror = side === "left" ? -1 : 1, k = v.hand_mm / HAND_MM, tan = Math.tan((v.fov_deg / 2) * RAD), aspect = v.width / v.height, obs = new Float64Array(42), deep = new Float64Array(21), w3 = fromWorld(world);
  let lx = Infinity, hx = -Infinity, ly = Infinity, hy = -Infinity;
  for (let i = 0; i < 21; i++) {
    // Coordenadas de la imagen a distancia 1.
    const x = (image[i * 3]! - 0.5) * 2 * tan, y = ((0.5 - image[i * 3 + 1]!) * 2 * tan) / aspect;
    obs[i * 2] = x; obs[i * 2 + 1] = y;
    lx = Math.min(lx, x); hx = Math.max(hx, x); ly = Math.min(ly, y); hy = Math.max(hy, y);
  }
  const palm = fitPalm(w3, side), mm = k / palm.scale;
  for (let i = 0; i < 21; i++) deep[i] = (w3[i]!.z - w3[0]!.z) * mm;
  const first = solveHand(w3, side, before?.posture), pts = new Float64Array(63), q = new Quaternion(), p = new Vector3();
  // Distancia de partida: el tamaño de la palma en la imagen frente al real.
  const start = (posture: Posture, quat: Quaternion, pos?: Vector3) => {
    const x = new Float64Array(N);
    x.set(flat(posture)); x[M + 3] = 0;
    if (pos) { x[M + 3] = pos.x; x[M + 4] = pos.y; x[M + 5] = pos.z; }
    else {
      joints(x, v.shape, pts);
      let a = 0, b = 0;
      const seen: [number, number][] = [];
      for (const i of [0, 5, 9, 13, 17]) { p.set(pts[i * 3]! * mirror, pts[i * 3 + 1]!, pts[i * 3 + 2]!).multiplyScalar(k).applyQuaternion(quat); seen.push([p.x, p.y]); }
      for (let i = 0; i < 5; i++) for (let j = 0; j < i; j++) { const s = [0, 5, 9, 13, 17], ox = obs[s[i]! * 2]! - obs[s[j]! * 2]!, oy = obs[s[i]! * 2 + 1]! - obs[s[j]! * 2 + 1]!; a += (seen[i]![0] - seen[j]![0]) ** 2 + (seen[i]![1] - seen[j]![1]) ** 2; b += ox * ox + oy * oy; }
      const far = Math.min(Math.max(Math.sqrt(a / Math.max(b, 1e-9)), 120), 3000);
      x[M + 3] = obs[0]! * far; x[M + 4] = obs[1]! * far; x[M + 5] = -far;
    }
    return { x, quat: quat.clone() };
  };
  const size = Math.max(hx - lx, hy - ly, 0.02), sharp = 1 / (size * 0.028), last = before ? Float64Array.from(flat(before.posture)) : null;

  const residual = (x: Float64Array, base: Quaternion, r: Float64Array) => {
    joints(x, v.shape, pts);
    const ax = x[M]!, ay = x[M + 1]!, az = x[M + 2]!, angle = Math.hypot(ax, ay, az), s = angle > 1e-9 ? Math.sin(angle / 2) / angle : 0.5;
    q.set(ax * s, ay * s, az * s, Math.cos(angle / 2)).multiply(base);
    const { x: qx, y: qy, z: qz, w: qw } = q;
    let n = 0;
    for (let i = 0; i < 21; i++) {
      const X = pts[i * 3]! * mirror * k, Y = pts[i * 3 + 1]! * k, Z = pts[i * 3 + 2]! * k;
      const tx = 2 * (qy * Z - qz * Y), ty = 2 * (qz * X - qx * Z), tz = 2 * (qx * Y - qy * X);
      const rx = X + qw * tx + qy * tz - qz * ty, ry = Y + qw * ty + qz * tx - qx * tz, rz = Z + qw * tz + qx * ty - qy * tx;
      const depth = Math.max(-(rz + x[M + 5]!), 20), ex = ((rx + x[M + 3]!) / depth - obs[i * 2]!) * sharp, ey = ((ry + x[M + 4]!) / depth - obs[i * 2 + 1]!) * sharp;
      // Un punto muy desviado (tapado o confundido) deja de tirar.
      const w = TRUST[i]! / Math.sqrt(1 + (ex * ex + ey * ey) / 9);
      r[n++] = ex * w; r[n++] = ey * w;
      const ez = ((rz - deep[i]!) / (k * TUNE.z)) * (i ? 1 : 0);
      r[n++] = TUNE.robustZ ? ez / Math.sqrt(1 + (ez * ez) / TUNE.robustZ) : ez;
    }
    for (let i = 0; i < M; i++) {
      const a = x[i]!;
      r[n++] = (a - HOME[i]!) / (EASE[i]! * TUNE.ease);
      r[n++] = (Math.max(LO[i]! - a, 0) + Math.max(a - HI[i]!, 0)) * 0.35;
      r[n++] = last ? (a - last[i]!) / TUNE.last : 0;
    }
    for (let f = 1; f < 4; f++) { const i = 5 + f * 3; r[n++] = (x[i + 1]! - x[i - 2]!) / 60; r[n++] = (x[i + 2]! - x[i - 1]!) / 70; }
    return r;
  };
  const cost = (r: Float64Array) => { let s = 0; for (let i = 0; i < ROWS; i++) s += r[i]! * r[i]!; return s; };

  const refine = (seed: { x: Float64Array; quat: Quaternion }, passes: number) => {
    const { x } = seed, r = residual(x, seed.quat, new Float64Array(ROWS)), J = Array.from({ length: N }, () => new Float64Array(ROWS)), A = new Float64Array(N * N), b = new Float64Array(N), trial = new Float64Array(N), s = new Float64Array(ROWS);
    let c = cost(r), damp = 1e-3;
    for (let pass = 0; pass < passes; pass++) {
      for (let i = 0; i < N; i++) {
        const h = i < M ? 0.25 : i < M + 3 ? 1e-3 : 0.1, old = x[i]!;
        x[i] = old + h; residual(x, seed.quat, J[i]!); x[i] = old;
        const row = J[i]!;
        for (let m = 0; m < ROWS; m++) row[m] = (row[m]! - r[m]!) / h;
      }
      for (let i = 0; i < N; i++) {
        const a = J[i]!;
        for (let j = 0; j <= i; j++) { const o = J[j]!; let sum = 0; for (let m = 0; m < ROWS; m++) sum += a[m]! * o[m]!; A[i * N + j] = sum; }
        let g = 0;
        for (let m = 0; m < ROWS; m++) g -= a[m]! * r[m]!;
        b[i] = g;
      }
      let better = false, done = false;
      for (let tries = 0; tries < 5; tries++) {
        const d = cholesky(A, b, damp);
        for (let i = 0; i < N; i++) trial[i] = x[i]! + d[i]!;
        residual(trial, seed.quat, s);
        const e = cost(s);
        if (e < c) { done = c - e < c * 1e-3; x.set(trial); r.set(s); c = e; damp = Math.max(damp / 6, 1e-7); better = true; break; }
        damp *= 8;
      }
      if (!better || done) break;
    }
    return { x, quat: seed.quat, cost: c };
  };

  // Sin memoria, se prueba también con la palma reflejada en profundidad: vista casi de frente, las dos encajan parecido.
  let best = before ? refine(start(before.posture, before.quat, before.pos), steps) : refine(start(first.posture, first.quat), steps + 8);
  if (!before || best.cost > 40) { const again = refine(start(first.posture, first.quat), steps + 8); if (again.cost < best.cost * 0.85) best = again; }
  const { x } = best, a = new Vector3(x[M], x[M + 1], x[M + 2]), angle = a.length();
  const quat = (angle > 1e-9 ? new Quaternion().setFromAxisAngle(a.divideScalar(angle), angle) : new Quaternion()).multiply(best.quat).normalize();
  const end = residual(x, best.quat, new Float64Array(ROWS));
  let off = 0;
  for (let i = 0; i < 21; i++) off += Math.hypot(end[i * 3]!, end[i * 3 + 1]!) / TRUST[i]!;
  for (let i = 0; i < M; i++) x[i] = Math.min(Math.max(x[i]!, LO[i]!), HI[i]!);
  return { posture: unflat(Array.from(x.subarray(0, M))), quat, pos: new Vector3(x[M + 3], x[M + 4], x[M + 5]), miss: (off / 21) * 0.028 };
}

const L = new Float64Array(N * N), D = new Float64Array(N);
/** A·x = b con A simétrica (solo su mitad inferior), amortiguada. */
function cholesky(A: Float64Array, b: Float64Array, damp: number): Float64Array {
  for (let i = 0; i < N; i++) for (let j = 0; j <= i; j++) {
    let s = A[i * N + j]!;
    if (i === j) s += damp * (s + 1e-6);
    for (let m = 0; m < j; m++) s -= L[i * N + m]! * L[j * N + m]!;
    L[i * N + j] = i === j ? Math.sqrt(Math.max(s, 1e-12)) : s / L[j * N + j]!;
  }
  for (let i = 0; i < N; i++) { let s = b[i]!; for (let m = 0; m < i; m++) s -= L[i * N + m]! * D[m]!; D[i] = s / L[i * N + i]!; }
  for (let i = N - 1; i >= 0; i--) { let s = D[i]!; for (let m = i + 1; m < N; m++) s -= L[m * N + i]! * D[m]!; D[i] = s / L[i * N + i]!; }
  return D;
}

/** Los 21 puntos en el espacio, en ejes de cámara y mm: para saber qué dedo tapa a cuál. */
export function placed(f: Pick<Fitted, "posture" | "quat" | "pos">, side: Side, v: Pick<View, "hand_mm" | "shape">): Vector3[] {
  const p = joints(flat(f.posture), v.shape, new Float64Array(63)), k = v.hand_mm / HAND_MM, m = side === "left" ? -k : k;
  return Array.from({ length: 21 }, (_, i) => new Vector3(p[i * 3]! * m, p[i * 3 + 1]! * k, p[i * 3 + 2]! * k).applyQuaternion(f.quat).add(f.pos));
}

/** Proporciones de esa mano, de una imagen con la mano abierta y de frente a la cámara: cada hueso frente al de la modelo. */
export function shapeOf(image: readonly number[], v: Pick<View, "width" | "height">): Shape {
  const at = (i: number) => new Vector3(image[i * 3]! * v.width, -image[i * 3 + 1]! * v.height, 0), rest = joints(HOME, null, new Float64Array(63));
  const far = (i: number, j: number) => at(i).distanceTo(at(j)), model = (i: number, j: number) => Math.hypot(rest[i * 3]! - rest[j * 3]!, rest[i * 3 + 1]! - rest[j * 3 + 1]!, rest[i * 3 + 2]! - rest[j * 3 + 2]!);
  const palm = [[0, 5], [0, 9], [0, 13], [0, 17], [5, 17]] as const, unit = palm.reduce((s, [i, j]) => s + far(i, j), 0) / palm.reduce((s, [i, j]) => s + model(i, j), 0);
  const near = (v2: number) => Math.min(Math.max(v2, 0.78), 1.25);
  return {
    // El pulgar apunta hacia la cámara y se ve corto: no se puede medir así, se queda con el de la modelo.
    bases: BASES.map((b, d) => (d ? b.map((x) => x * near(far(0, 1 + d * 4) / unit / model(0, 1 + d * 4))) : [...b])),
    bones: BONES.map((b, d) => (d ? b.map((x, s) => x * near(far(1 + d * 4 + s, 2 + d * 4 + s) / unit / x)) : [...b])),
  };
}
