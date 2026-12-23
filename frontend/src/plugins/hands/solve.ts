/** De un agarre (dónde toca cada yema) a una postura: mínimos cuadrados sobre todas las articulaciones y la muñeca a la vez. */
import { Matrix4, Quaternion, Vector3 } from "three";
import type { Vec3 } from "../../core/scene";
import { boneOf, CHAINS, type Digit, DIGITS, FINGERS, LIMITS, pad, pose, type Posture } from "./anatomy";

export type Style = "pinch" | "grip" | "twist" | "press" | "push" | "uncap" | "hold" | "pick";
export interface Contact { digit: Digit; point: Vec3; /** Hacia fuera de la pieza. */ normal: Vec3 }
export interface Grasp {
  side: "right" | "left";
  style: Style;
  /** Todo en mm del mundo, con la pieza en su sitio. */
  point: Vec3;
  /** De la muñeca a las yemas. */
  approach: Vec3;
  /** Del pulgar a los dedos. */
  close: Vec3;
  /** Tamaño de la mano respecto a una real. */
  scale: number;
  contacts: Contact[];
}
export interface Solved { posture: Posture; /** Del espacio de la mano al mundo. */ wrist: Matrix4; /** Mayor distancia entre una yema y su punto, en mm de mano real. */ error: number }

type Prior = { posture: Posture; /** Cuánto se acerca el contacto a la punta del dedo, 0–1. */ edge: number; /** Rigidez con que se conserva la orientación pedida. */ aim: number };
const relaxed = { middle: [0, 46, 58], ring: [-3, 55, 66], pinky: [-9, 58, 66] } as const;
export const PRIORS: Record<Style, Prior> = {
  pinch: { edge: 0.15, aim: 1, posture: { thumb: [20, -12, 18, 10, 14], index: [2, 44, 36], middle: [...relaxed.middle], ring: [...relaxed.ring], pinky: [...relaxed.pinky] } },
  twist: { edge: 0.12, aim: 1.3, posture: { thumb: [18, -12, 16, 10, 12], index: [4, 44, 34], middle: [-1, 46, 38], ring: [-4, 58, 66], pinky: [-10, 60, 66] } },
  grip: { edge: 0, aim: 1, posture: { thumb: [14, -14, 16, 10, 12], index: [3, 42, 32], middle: [0, 42, 36], ring: [-3, 42, 36], pinky: [-8, 42, 32] } },
  uncap: { edge: 0.2, aim: 1.2, posture: { thumb: [4, -8, 10, 8, 12], index: [8, 34, 40], middle: [0, 34, 42], ring: [-8, 36, 42], pinky: [-18, 38, 42] } },
  /** Recoger de una mesa: la muñeca, alta, y los dedos hacia abajo. */
  pick: { edge: 0.25, aim: 1.4, posture: { thumb: [13, -20, 14, 8, 8], index: [3, 38, 50], middle: [0, 38, 52], ring: [-3, 46, 62], pinky: [-9, 48, 66] } },
  press: { edge: 0.45, aim: 1.2, posture: { thumb: [30, 8, -6, 24, 34], index: [1, 26, 22], middle: [0, 74, 88], ring: [-1, 80, 92], pinky: [-4, 82, 90] } },
  push: { edge: 0.3, aim: 1.2, posture: { thumb: [-4, 4, -14, 8, 12], index: [4, 38, 14], middle: [0, 38, 15], ring: [-4, 38, 15], pinky: [-10, 40, 16] } },
  hold: { edge: 0.1, aim: 1.6, posture: { thumb: [10, 4, 0, 10, 14], index: [6, 14, 16], middle: [1, 14, 16], ring: [-5, 15, 16], pinky: [-12, 16, 16] } },
};

/** Eje pulgar → dedos, sentido de avance y lado del índice, medidos en la postura de partida de cada estilo. */
function frame(style: Style): { origin: Vector3; basis: Matrix4 } {
  const { posture, edge } = PRIORS[style], bones = pose(posture);
  const lead: Digit[] = style === "pinch" ? ["index"] : style === "twist" || style === "pick" ? ["index", "middle"] : style === "press" ? ["index"] : [...FINGERS];
  const tips = lead.map((d) => pad(bones, d, edge)), mean = (v: Vector3[]) => v.reduce((a, b) => a.add(b), new Vector3()).divideScalar(v.length);
  const at = mean(tips.map((t) => t.center.clone().addScaledVector(t.push, t.radius)));
  let close: Vector3, approach: Vector3;
  if (style === "press" || style === "push" || style === "hold") {
    // Empujan con las yemas: avanzan hacia donde aprietan (o a lo largo de los dedos, si sujetan de lado).
    const push = mean(tips.map((t) => t.push.clone())).normalize(), along = mean(tips.map((t) => t.along.clone())).normalize();
    // Al empujar, la muñeca queda detrás y por encima: se avanza a medio camino entre la yema y el dedo.
    approach = style === "hold" ? along.clone().addScaledVector(push, 0.25).normalize() : push.clone().addScaledVector(along, style === "push" ? 0.9 : 0.4).normalize();
    close = style === "hold" ? push.negate() : along;
    close.addScaledVector(approach, -close.dot(approach)).normalize();
  } else {
    const thumb = pad(bones, "thumb", edge).center;
    close = at.clone().sub(thumb).normalize();
    at.add(thumb).multiplyScalar(0.5);
    const side = new Vector3(-1, 0, 0).addScaledVector(close, close.x).normalize();
    approach = side.cross(close);
  }
  return { origin: at, basis: new Matrix4().makeBasis(approach, close, approach.clone().cross(close)) };
}
/** Bolas que ocupa la mano al agarrar, en los ejes [avance, pulgar → dedos, lado del índice] desde el punto de agarre: [x, y, z, radio]. */
export function volume(g: Grasp, s = solve(g)): number[][] {
  const a = new Vector3(...g.approach).normalize(), c = new Vector3(...g.close).normalize(), u = c.clone().cross(a), bones = pose(s.posture), rows: number[][] = [];
  const put = (m: Matrix4, x: number, y: number, z: number, r: number) => {
    const v = new Vector3(x, y, z).applyMatrix4(m).applyMatrix4(s.wrist).sub(new Vector3(...g.point)).divideScalar(g.scale);
    rows.push([v.dot(a), v.dot(c), v.dot(u), r].map(Math.round));
  };
  for (const d of DIGITS) for (const [i, k] of [[0, 0.6], [1, 0], [1, 0.6], [2, 0], [2, 0.7]] as const) put(bones[boneOf(d, i)]!, 0, CHAINS[d].bones[i] * k, 0, CHAINS[d].radii[i]! * 0.9);
  for (const [x, y, z, r] of [[-15, 78, -2, 12], [12, 74, -2, 12], [-14, 42, -2, 14], [13, 42, -2, 14], [0, 8, 0, 17], [0, -26, 0, 17]] as const) put(new Matrix4(), x, y, z, r);
  return rows;
}

const frames = Object.fromEntries((Object.keys(PRIORS) as Style[]).map((s) => [s, frame(s)])) as Record<Style, ReturnType<typeof frame>>;

/** Hacia dónde sale el antebrazo y hacia dónde mira el dorso de una mano derecha con ese agarre, antes de resolverlo. */
export function lie(style: Style, approach: Vector3, close: Vector3): { arm: Vector3; back: Vector3 } {
  const turn = new Matrix4().makeBasis(approach, close, approach.clone().cross(close)).multiply(frames[style].basis.clone().transpose());
  return { arm: new Vector3(0, -1, 0).transformDirection(turn), back: new Vector3(0, 0, 1).transformDirection(turn) };
}

const flat = (p: Posture) => DIGITS.flatMap((d) => p[d]);
const limits = DIGITS.flatMap((d) => LIMITS[d]);
function unflat(v: ArrayLike<number>): Posture {
  let i = 0;
  const take = (n: number) => Array.from({ length: n }, () => v[i++]!);
  return { thumb: take(5), index: take(3), middle: take(3), ring: take(3), pinky: take(3) } as unknown as Posture;
}
const JOINTS = limits.length;

/** Resuelve A·x = b, con A simétrica definida positiva (Cholesky). */
function cholesky(a: Float64Array, b: Float64Array, n: number): Float64Array {
  const l = new Float64Array(n * n), x = new Float64Array(n);
  for (let i = 0; i < n; i++) for (let j = 0; j <= i; j++) {
    let s = a[i * n + j]!;
    for (let k = 0; k < j; k++) s -= l[i * n + k]! * l[j * n + k]!;
    l[i * n + j] = i === j ? Math.sqrt(Math.max(s, 1e-12)) : s / l[j * n + j]!;
  }
  for (let i = 0; i < n; i++) { let s = b[i]!; for (let k = 0; k < i; k++) s -= l[i * n + k]! * x[k]!; x[i] = s / l[i * n + i]!; }
  for (let i = n - 1; i >= 0; i--) { let s = x[i]!; for (let k = i + 1; k < n; k++) s -= l[k * n + i]! * x[k]!; x[i] = s / l[i * n + i]!; }
  return x;
}

const MIRROR = new Matrix4().makeScale(-1, 1, 1);

export function solve(g: Grasp): Solved {
  const { posture, edge, aim } = PRIORS[g.style], left = g.side === "left";
  // La mano izquierda se resuelve como derecha en un mundo reflejado.
  const flip = (v: Vec3) => new Vector3(left ? -v[0] : v[0], v[1], v[2]);
  const center = flip(g.point), a = flip(g.approach).normalize(), c = flip(g.close);
  c.addScaledVector(a, -c.dot(a)).normalize();
  const f = frames[g.style], start = new Quaternion().setFromRotationMatrix(new Matrix4().makeBasis(a, c, a.clone().cross(c)).multiply(f.basis.clone().transpose()));
  const goals = g.contacts.map((k) => ({ digit: k.digit, point: flip(k.point).sub(center).divideScalar(g.scale), push: flip(k.normal).normalize().negate() }));
  const prior = flat(posture), n = JOINTS + 6, x = new Float64Array(n), used = new Set(goals.map((k) => k.digit));
  prior.forEach((v, i) => { x[i] = v; });
  const bones = pose(posture), wrist = new Matrix4(), q = new Quaternion(), spin = new Quaternion(), v = new Vector3(), shift = new Vector3(), one = new Vector3(1, 1, 1);
  const owner = DIGITS.flatMap((d) => LIMITS[d].map(() => d));
  const place = (u: ArrayLike<number>) => {
    v.set(u[JOINTS]!, u[JOINTS + 1]!, u[JOINTS + 2]!);
    const angle = v.length();
    spin.setFromAxisAngle(angle > 1e-9 ? v.divideScalar(angle) : v.set(1, 0, 0), angle);
    q.copy(spin).multiply(start);
    shift.copy(f.origin).applyQuaternion(q).negate().add(v.set(u[JOINTS + 3]!, u[JOINTS + 4]!, u[JOINTS + 5]!));
    return wrist.compose(shift, q, one);
  };
  const residual = (u: Float64Array): number[] => {
    pose(unflat(u), bones);
    place(u);
    const r: number[] = [];
    for (const k of goals) {
      // La yema es una bola: toca donde la superficie le sale al paso, aunque el dedo llegue algo de lado.
      const t = pad(bones, k.digit, edge), p = t.center.applyMatrix4(wrist).addScaledVector(k.push, t.radius).sub(k.point), d = t.push.transformDirection(wrist).sub(k.push);
      const face = k.digit === "thumb" ? 2.2 : 3.4;
      r.push(p.x, p.y, p.z, d.x * face, d.y * face, d.z * face);
    }
    // Comodidad: cada articulación tira hacia su postura de partida; las que no tocan nada, con más fuerza.
    for (let i = 0; i < JOINTS; i++) {
      r.push((u[i]! - prior[i]!) / (used.has(owner[i]!) ? 26 : 9));
      const [lo, hi] = limits[i]!;
      r.push(Math.max(lo - u[i]!, 0, u[i]! - hi) * 0.8);
    }
    // Los dedos vecinos se doblan parecido.
    for (let k = 1; k < 4; k++) { const i = 5 + k * 3; r.push((u[i + 1]! - u[i - 2]!) / 22, (u[i + 2]! - u[i - 1]!) / 26); }
    for (let i = 0; i < 3; i++) r.push(u[JOINTS + i]! * 5 * aim, u[JOINTS + 3 + i]! / 30);
    return r;
  };
  let r = residual(x), cost = r.reduce((s, e) => s + e * e, 0), damp = 1e-2;
  for (let pass = 0; pass < 40; pass++) {
    const m = r.length, J: number[][] = [];
    for (let i = 0; i < n; i++) {
      const h = i < JOINTS ? 0.2 : i < JOINTS + 3 ? 1e-3 : 0.05, old = x[i]!;
      x[i] = old + h;
      const s = residual(x);
      x[i] = old;
      J.push(s.map((e, j) => (e - r[j]!) / h));
    }
    const A = new Float64Array(n * n), b = new Float64Array(n);
    for (let i = 0; i < n; i++) {
      for (let j = 0; j <= i; j++) { let s = 0; for (let k = 0; k < m; k++) s += J[i]![k]! * J[j]![k]!; A[i * n + j] = A[j * n + i] = s; }
      for (let k = 0; k < m; k++) b[i]! -= J[i]![k]! * r[k]!;
    }
    let better = false;
    for (let tries = 0; tries < 6 && !better; tries++) {
      const D = A.slice();
      for (let i = 0; i < n; i++) D[i * n + i]! += damp * (A[i * n + i]! + 1e-6);
      const next = cholesky(D, b, n).map((e, i) => e + x[i]!), s = residual(next), total = s.reduce((t, e) => t + e * e, 0);
      if (total < cost) {
        better = cost - total > cost * 1e-5;
        x.set(next); r = s; cost = total; damp = Math.max(damp / 4, 1e-6);
        if (!better) pass = 99;
        break;
      }
      damp *= 5;
    }
    if (!better) break;
  }
  for (let i = 0; i < JOINTS; i++) x[i] = Math.min(Math.max(x[i]!, limits[i]![0]), limits[i]![1]);
  const final = unflat(x);
  pose(final, bones);
  place(x);
  const miss = goals.map((k) => { const t = pad(bones, k.digit, edge); return t.center.applyMatrix4(wrist).addScaledVector(k.push, t.radius).distanceTo(k.point); });
  const error = Math.max(0, ...miss);
  const world = new Matrix4().makeTranslation(center).scale(new Vector3(g.scale, g.scale, g.scale)).multiply(wrist);
  if (left) world.premultiply(MIRROR);
  return { posture: final, wrist: world, error };
}

/** Postura abierta de la que parte y a la que vuelve la mano: los dedos se separan de la pieza sin perder la forma. */
export function open(p: Posture, amount = 1): Posture {
  const wide = (q: readonly number[], i: number, k: number) => q[i]! - k * amount;
  return {
    thumb: [wide(p.thumb, 0, 14), p.thumb[1] + 8 * amount, wide(p.thumb, 2, 4), wide(p.thumb, 3, 8), wide(p.thumb, 4, 12)],
    index: [p.index[0], wide(p.index, 1, 13), Math.max(wide(p.index, 2, 16), 4)], middle: [p.middle[0], wide(p.middle, 1, 13), Math.max(wide(p.middle, 2, 16), 4)],
    ring: [p.ring[0], wide(p.ring, 1, 12), Math.max(wide(p.ring, 2, 15), 4)], pinky: [p.pinky[0], wide(p.pinky, 1, 12), Math.max(wide(p.pinky, 2, 15), 4)],
  };
}

export const mix = (a: Posture, b: Posture, k: number): Posture => {
  const x = flat(a), y = flat(b);
  return unflat(x.map((v, i) => v + (y[i]! - v) * k));
};
