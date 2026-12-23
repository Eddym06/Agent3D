/** Curva suave de un cable. Mismo cálculo que backend/agent3d/plugins/cables/path.py; parity.json lo comprueba. */
import type { Vec3 } from "../../core/scene";

const sub = (a: Vec3, b: Vec3): Vec3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const len = (a: Vec3) => Math.hypot(a[0], a[1], a[2]);
const GAUSS: [number, number][] = [[0.1834346424956498, 0.362683783378362], [0.525532409916329, 0.3137066458778873], [0.7966664774136267, 0.2223810344533745], [0.9602898564975363, 0.1012285362903763]];
const PIECES = 4, SAMPLES = 48;

export interface Curve { points: Vec3[]; /** A qué punto del cable corresponde cada uno. */ source: number[]; h: number[]; m: Vec3[] }

/** Los puntos perdidos y los repetidos se saltan. null si no quedan dos. */
export function curve(given: (Vec3 | null)[]): Curve | null {
  const points: Vec3[] = [], source: number[] = [];
  given.forEach((p, i) => { if (p && !(points.length && len(sub(p, points.at(-1)!)) < 1e-6)) { points.push(p); source.push(i); } });
  if (points.length < 2) return null;
  const h = points.slice(1).map((p, i) => len(sub(p, points[i]!)));
  return { points, source, h, m: bend(points, h) };
}

/** Segunda derivada en cada punto. En los extremos, la de su vecino: así un arco lo sigue siendo hasta el final. */
function bend(p: Vec3[], h: number[]): Vec3[] {
  const n = p.length, k = n - 2;
  if (n < 3) return p.map(() => [0, 0, 0]);
  const diag: number[] = [], rhs: Vec3[] = [];
  for (let i = 0; i < k; i++) {
    diag.push(2 * (h[i]! + h[i + 1]!) + (i === 0 ? h[0]! : 0) + (i === k - 1 ? h[n - 2]! : 0));
    rhs.push([0, 1, 2].map((c) => 6 * ((p[i + 2]![c]! - p[i + 1]![c]!) / h[i + 1]! - (p[i + 1]![c]! - p[i]![c]!) / h[i]!)) as Vec3);
  }
  for (let i = 1; i < k; i++) { // Matriz de tres diagonales: se elimina de arriba abajo y se despeja de abajo arriba.
    const w = h[i]! / diag[i - 1]!;
    diag[i]! -= w * h[i]!;
    for (let c = 0; c < 3; c++) rhs[i]![c]! -= w * rhs[i - 1]![c]!;
  }
  const inner: Vec3[] = new Array(k);
  for (let i = k - 1; i >= 0; i--) inner[i] = [0, 1, 2].map((c) => (rhs[i]![c]! - (i < k - 1 ? h[i + 1]! * inner[i + 1]![c]! : 0)) / diag[i]!) as Vec3;
  return [inner[0]!, ...inner, inner[k - 1]!];
}

/** Posición y derivadas en el tramo k, con u de 0 a 1. */
export function at(c: Curve, k: number, u: number): { p: Vec3; d: Vec3; dd: Vec3 } {
  const h = c.h[k]!, a = c.points[k]!, b = c.points[k + 1]!, ma = c.m[k]!, mb = c.m[k + 1]!, r = 1 - u;
  const p: Vec3 = [0, 0, 0], d: Vec3 = [0, 0, 0], dd: Vec3 = [0, 0, 0];
  for (let i = 0; i < 3; i++) {
    p[i] = r * a[i]! + u * b[i]! + (((r ** 3 - r) * ma[i]! + (u ** 3 - u) * mb[i]!) * h * h) / 6;
    d[i] = (b[i]! - a[i]!) / h + (((1 - 3 * r * r) * ma[i]! + (3 * u * u - 1) * mb[i]!) * h) / 6;
    dd[i] = r * ma[i]! + u * mb[i]!;
  }
  return { p, d, dd };
}

/** Longitud de cada tramo, mm. */
export const lengths = (c: Curve): number[] => c.h.map((h, k) => {
  let sum = 0;
  for (let i = 0; i < PIECES; i++) for (const [x, w] of GAUSS) for (const s of [-1, 1]) sum += w * len(at(c, k, (i + (1 + s * x) / 2) / PIECES).d);
  return (sum * h) / (2 * PIECES);
});
export const total = (c: Curve | null) => (c ? lengths(c).reduce((a, b) => a + b, 0) : 0);

/** Radio de curvatura menor, mm, y dónde está; null si es recto. */
export function tightest(c: Curve): { radius: number; at: Vec3 } | null {
  let best = 1e-7, where: Vec3 | null = null;
  for (let k = 0; k < c.h.length; k++) for (let i = 0; i <= SAMPLES; i++) {
    const { p, d, dd } = at(c, k, i / SAMPLES), x: Vec3 = [d[1] * dd[2] - d[2] * dd[1], d[2] * dd[0] - d[0] * dd[2], d[0] * dd[1] - d[1] * dd[0]];
    const bent = len(x) / Math.max(len(d), 1e-9) ** 3;
    if (bent > best + 1e-12) { best = bent; where = p; }
  }
  return where && { radius: 1 / best, at: where };
}

/** Longitud entre sujeciones, por «inicio-fin»: por una sujeción el cable no corre. */
export function sections(c: Curve, clamps: boolean[]): Record<string, number> {
  const each = lengths(c), out: Record<string, number> = {};
  let from = 0, sum = 0;
  for (let k = 0; k < each.length; k++) {
    sum += each[k]!;
    if (k === each.length - 1 || clamps[c.source[k + 1]!]) { out[`${c.source[from]}-${c.source[k + 1]}`] = sum; from = k + 1; sum = 0; }
  }
  return out;
}
