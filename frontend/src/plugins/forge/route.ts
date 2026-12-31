/** El recorrido de una pieza larga: lo que manda el servidor, lo que se le pide y las cuentas para dibujarlo mientras se arrastra. */
import type { Vec3 } from "../../core/scene";

export type Kind = "round" | "tube" | "flat" | "oval" | "square" | "rope" | "rect" | "hex" | "dshape" | "channel" | "angle";
export type SizeName = "d" | "wide" | "thick" | "high" | "wall" | "r" | "strands" | "pitch";
export interface Size { value: number | number[]; /** Sale de una fórmula del texto. */ fixed: boolean; /** Medida del diseño que la da. */ param?: string }
export interface Site {
  at: Vec3; kind: "point" | "on" | "around"; fixed: boolean;
  /** Si se nombra otra pieza: cuál y en qué parte. */ text?: string; piece?: string; part?: string; where?: string;
  /** Dónde queda al soltarla. */ loose?: Vec3;
}
export interface Route {
  step: string; kind: Kind | "profile"; drawing: string | null; kinds: Record<Kind, SizeName[]>; sizes: Partial<Record<SizeName, Size>>;
  closed: boolean; edge: boolean; bend: number | null; length: number | null; hang: boolean; points: Site[]; line: Vec3[];
  length_mm: number | null; min_radius_mm: number | null; locked: "along" | "formula" | "around" | null; bend_fixed: boolean; length_fixed: boolean;
}
/** Un sitio que se pide: uno que ya estaba (`keep`), con `at` en otro lado; uno nuevo; o una cara de otra pieza, con el punto donde se soltó en los ejes de esa pieza. */
export interface Spot { keep?: number; at?: Vec3; part?: string; face?: string }
export interface RouteChange {
  step: string; points?: Spot[]; closed?: boolean; kind?: Kind; sizes?: Partial<Record<SizeName, number | number[]>>;
  smooth?: boolean; bend?: number | null; edge?: boolean; length?: number | null;
}

export const kept = (r: Route): Spot[] => r.points.map((_, keep) => ({ keep }));
/** Con menos de estos puntos ya no hay recorrido. */
export const fewest = (r: Route) => (r.closed ? 3 : 2);
export const movable = (r: Route) => r.locked === null && !r.hang;

const gap = (a: Vec3, b: Vec3) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const mix = (a: Vec3, b: Vec3, u: number): Vec3 => [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u];

const lengths = (line: Vec3[]) => { const run = [0]; for (let i = 1; i < line.length; i++) run.push(run[i - 1]! + gap(line[i - 1]!, line[i]!)); return run; };
/** Por qué lugar de la línea pasa cada sitio. Cada uno se busca después del anterior: un recorrido puede pasar dos veces cerca del mismo lugar. */
function stops(line: Vec3[], points: Vec3[], closed: boolean): number[] {
  const where: number[] = [];
  points.forEach((p, i) => {
    let best = i ? where[i - 1]! : 0;
    const end = i === points.length - 1 && !closed ? line.length - 1 : line.length - (points.length - i);
    if (i === points.length - 1 && !closed) best = end;
    else for (let k = best; k <= end; k++) if (gap(line[k]!, p) < gap(line[best]!, p) - 1e-6) best = k;
    where.push(i ? Math.max(best, where[i - 1]!) : closed ? 0 : best);
  });
  return where;
}

/** El punto de la línea a medio camino entre cada dos sitios: ahí va el «+». Con el recorrido cerrado, también entre el último y el primero. */
export function middles(r: Route): Vec3[] {
  const { line, points } = r;
  if (line.length < 2 || points.length < 2) return [];
  const run = lengths(line), where = stops(line, points.map((p) => p.at), r.closed);
  const spots = r.closed ? [...where, line.length - 1] : where;
  return spots.slice(1).map((b, i) => {
    const goal = (run[spots[i]!]! + run[b]!) / 2, k = Math.max(1, run.findIndex((v) => v >= goal)), span = run[k]! - run[k - 1]!;
    return mix(line[k - 1]!, line[k]!, span > 0 ? (goal - run[k - 1]!) / span : 0);
  });
}

/** La línea mientras se arrastra, sin esperar al servidor: la última exacta, llevada adonde van sus puntos. Así sale de cada cara como la pieza de verdad. */
export function follow(r: Pick<Route, "line" | "closed">, from: Vec3[], to: Vec3[]): Vec3[] {
  const { line } = r;
  if (line.length < 2 || from.length < 2 || from.length !== to.length) return line;
  const run = lengths(line), way = from.map((a, i): Vec3 => [to[i]![0] - a[0], to[i]![1] - a[1], to[i]![2] - a[2]]), where = stops(line, from, r.closed);
  if (r.closed) { where.push(line.length - 1); way.push(way[0]!); }
  let k = 0;
  return line.map((p, i) => {
    while (k < where.length - 2 && i > where[k + 1]!) k++;
    const a = run[where[k]!]!, span = run[where[k + 1]!]! - a, d = mix(way[k]!, way[k + 1]!, span > 0 ? Math.min(1, Math.max(0, (run[i]! - a) / span)) : 1);
    return [p[0] + d[0], p[1] + d[1], p[2] + d[2]];
  });
}

/** El plano en que está el recorrido, si está en uno: arrastrar sin salirse de él es lo que se espera. */
export function planeOf(points: Vec3[]): Vec3 | null {
  const a = points[0]!;
  let far: Vec3 | null = null, normal: Vec3 | null = null;
  for (const p of points) {
    const v: Vec3 = [p[0] - a[0], p[1] - a[1], p[2] - a[2]];
    if (Math.hypot(...v) < 1e-3) continue;
    if (!far) { far = v; continue; }
    const c: Vec3 = [far[1] * v[2] - far[2] * v[1], far[2] * v[0] - far[0] * v[2], far[0] * v[1] - far[1] * v[0]], size = Math.hypot(...c);
    if (size < 1e-3 * Math.hypot(...far) * Math.hypot(...v)) continue;
    const n: Vec3 = [c[0] / size, c[1] / size, c[2] / size];
    if (!normal) normal = n;
    if (Math.abs(v[0] * normal[0] + v[1] * normal[1] + v[2] * normal[2]) > 0.05) return null;
  }
  return normal;
}

/** Cambiar a lo largo: cada medida pasa a ser dos, la del principio y la del final; y al revés. */
export const spread = (r: Route, on: boolean): Partial<Record<SizeName, number | number[]>> =>
  Object.fromEntries((r.kind === "profile" ? [] : r.kinds[r.kind]).flatMap((k) => {
    const s = r.sizes[k];
    if (!s || s.fixed) return [];
    const row = Array.isArray(s.value) ? s.value : [s.value];
    return [[k, on ? (row.length > 1 ? row : [row[0]!, row[0]!]) : Math.max(...row)]];
  }));
export const varies = (r: Route) => Object.values(r.sizes).some((s) => Array.isArray(s?.value) && s.value.length > 1);
