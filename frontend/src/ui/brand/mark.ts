/** El logo de Agent3D: siete cubos vistos a 30°, y sus dos movimientos. Todo sale de aquí: icono, glifo de carga y pantalla de entrada. */
export type P3 = [number, number, number];
interface Faces { x: string; y: string; z: string }

const BASE: Faces = { x: "#1b5798", y: "#2f7ccb", z: "#4a94de" };
const PILLAR: Faces = { x: "#1d5fa8", y: "#2f7ccb", z: "#5aa2e8" };
const AGENT: Faces = { x: "#c44710", y: "#eb6b2f", z: "#ff9159" };
/** Barro: lo que hay antes de que el barrido le dé color. */
const CLAY: [Faces, Faces, Faces] = [{ x: "#2b3238", y: "#3a434a", z: "#465058" }, { x: "#333c43", y: "#3a434a", z: "#4f5a63" }, { x: "#2f373e", y: "#3f4951", z: "#55616b" }];
const COLOR: [Faces, Faces, Faces] = [BASE, PILLAR, AGENT];

const clamp = (v: number) => Math.max(0, Math.min(1, v));
export const easeOut = (t: number) => 1 - (1 - clamp(t)) ** 3.2;
export const easeInOut = (t: number) => { const x = clamp(t); return x < 0.5 ? 4 * x ** 3 : 1 - (2 - 2 * x) ** 3 / 2; };
const mix = (a: number, b: number, t: number) => a + (b - a) * t;
const mix3 = (a: P3, b: P3, t: number): P3 => [mix(a[0], b[0], t), mix(a[1], b[1], t), mix(a[2], b[2], t)];
const blend = (a: string, b: string, t: number) => "#" + [1, 3, 5].map((i) => Math.round(mix(parseInt(a.slice(i, i + 2), 16), parseInt(b.slice(i, i + 2), 16), t)).toString(16).padStart(2, "0")).join("");

/** Del espacio al dibujo; el centro del logo cae en 0,0 y el cubo mide 1. */
export const project = ([x, y, z]: P3): [number, number] => [(x - y) * Math.sqrt(3) / 2, (x + y - 2) / 2 - (z - 1)];
const poly = (points: P3[], fill: string, extra = "") => `<polygon points="${points.map((p) => project(p).map((v) => +v.toFixed(3)).join(",")).join(" ")}" fill="${fill}"${extra}/>`;

function box([x, y, z]: P3, [w, d, h]: P3, f: Faces): string {
  const X = x + w, Y = y + d, Z = z + h;
  return poly([[x, Y, z], [X, Y, z], [X, Y, Z], [x, Y, Z]], f.y) + poly([[X, Y, z], [X, y, z], [X, y, Z], [X, Y, Z]], f.x) + poly([[x, Y, Z], [X, Y, Z], [X, y, Z], [x, y, Z]], f.z);
}

/** La barra naranja, girada `turn` radianes sobre el cubo del fondo. */
function bar(turn: number, z: number, f: Faces): string {
  const c = Math.cos(turn), s = Math.sin(turn);
  const at = (lx: number, ly: number, h: number): P3 => [0.5 + lx * c - ly * s, 0.5 + lx * s + ly * c, h];
  const corners: [number, number][] = [[-0.5, -0.5], [1.5, -0.5], [1.5, 0.5], [-0.5, 0.5]], normals: [number, number][] = [[0, -1], [1, 0], [0, 1], [-1, 0]];
  const sides = normals.flatMap(([nx, ny], i) => {
    const wx = nx * c - ny * s, wy = nx * s + ny * c;
    if (wx + wy <= 1e-4) return [];
    const [a, b] = [corners[i]!, corners[(i + 1) % 4]!], p = at(...a, z), q = at(...b, z);
    return [{ depth: p[0] + p[1] + q[0] + q[1], draw: poly([p, q, at(...b, z + 1), at(...a, z + 1)], blend(f.y, f.x, clamp((wx - wy + 1) / 2))) }];
  });
  return sides.sort((a, b) => a.depth - b.depth).map((x) => x.draw).join("") + poly(corners.map((k) => at(...k, z + 1)), f.z);
}

interface Pose { pillar: [number, number]; turn: number; lift: number }
const REST: Pose = { pillar: [0, 1], turn: 0, lift: 0 };

/** El logo armado, o en un momento del intercambio. */
export function mark(pose: Pose = REST, [base, pillar, agent] = COLOR): string {
  const under = box([0, 0, 0], [2, 2, 1], base), post = box([...pose.pillar, 1], [1, 1, 1], pillar), top = bar(pose.turn, 1 + pose.lift, agent);
  return under + (pose.lift > 1.02 ? post + top : top + post);
}

const LIFT = 1.32;
/** Glifo de carga, `u` de 0 a 1: sube la naranja, gira 90° mientras la azul pasa por debajo, encaja, y vuelta. */
export function swap(u: number): Pose {
  const back = u >= 0.5, v = (back ? u - 0.5 : u) * 2;
  const k = easeInOut((v - 0.24) / 0.4), turned = back ? 1 - k : k;
  const lift = LIFT * (v < 0.64 ? easeOut((v - 0.04) / 0.2) : 1 - easeOut((v - 0.64) / 0.22));
  return { pillar: [turned, 1 - turned], turn: turned * Math.PI / 2, lift };
}

// --- La entrada: los siete cubos sueltos sobre el plano ------------------------------------------
interface Block { home: P3; away: P3; /** En la vista explotada. */ apart: P3; faces: Faces; /** Cuánto salta al volar. */ hop: number; leaves: number; lands: number }
const block = (home: P3, away: P3, apart: P3, faces: Faces, hop: number, leaves: number, lands: number): Block => ({ home, away, apart, faces, hop, leaves, lands });
export const BLOCKS: Block[] = [
  block([0, 0, 0], [-1.1, -1.1, 0], [-1.1, -1.1, 0], BASE, 0.42, 320, 3), block([1, 0, 0], [2.1, -1.1, 0], [2.1, -1.1, 0], BASE, 0.42, 270, 2),
  block([0, 1, 0], [-1.1, 2.1, 0], [-1.1, 2.1, 0], BASE, 0.42, 220, 1), block([1, 1, 0], [2.1, 2.1, 0], [2.1, 2.1, 0], BASE, 0.42, 170, 0),
  block([0, 1, 1], [-2.3, 0.5, 0], [-2.3, 0.5, 1.75], PILLAR, 0.85, 110, 4), block([0, 0, 1], [0.5, -2.1, 0], [0.5, -2.1, 1.85], AGENT, 1.05, 55, 5),
  block([1, 0, 1], [3, 0.5, 0], [3, 0.5, 1.8], AGENT, 1, 0, 6),
];
const FLY = 640;
/** Lo que tardan en repartirse por el plano, en ms. */
export const SCATTER = 1300;
export const LOOP = 6600;

const hop = (from: P3, to: P3, t: number, high: number): P3 => { const p = mix3(from, to, easeOut(t)); return [p[0], p[1], p[2] + Math.sin(Math.PI * clamp(t)) * high]; };

export interface Moment { cubes: P3[]; /** El barrido que da color, de 0 a 1; null si no lo hay. */ sweep: number | null }

/** Dónde está cada cubo `ms` después de soltarse: se reparten, y luego se arman, toman color y se separan en bucle. */
export function moment(ms: number): Moment {
  if (ms < SCATTER) return { cubes: BLOCKS.map((b) => hop(b.home, b.away, (ms - b.leaves) / FLY, b.hop)), sweep: null };
  const u = ((ms - SCATTER) % LOOP) / LOOP;
  if (u < 0.5) return { cubes: BLOCKS.map((b) => hop(b.away, b.home, (u - b.lands * 0.062) / 0.125, b.hop)), sweep: null };
  if (u < 0.71) return { cubes: BLOCKS.map((b) => b.home), sweep: easeOut((u - 0.52) / 0.13) };
  if (u < 0.82) return { cubes: BLOCKS.map((b) => mix3(b.home, b.apart, easeOut((u - 0.71) / 0.11))), sweep: null };
  return { cubes: BLOCKS.map((b) => mix3(b.apart, b.away, easeOut((u - 0.82) / 0.11))), sweep: null };
}

/** De atrás adelante: uno va detrás si acaba antes de que el otro empiece en algún eje, y no al revés. */
export function order(cubes: P3[]): number[] {
  const behind = (a: P3, b: P3) => a.some((v, i) => v + 1 <= b[i]! + 1e-3);
  const left = cubes.map((_, i) => i), out: number[] = [], depth = (i: number) => cubes[i]![0] + cubes[i]![1] + cubes[i]![2];
  while (left.length) {
    const free = left.filter((i) => !left.some((j) => j !== i && behind(cubes[j]!, cubes[i]!) && !behind(cubes[i]!, cubes[j]!)));
    const next = (free.length ? free : left).reduce((a, b) => (depth(b) < depth(a) ? b : a));
    out.push(next); left.splice(left.indexOf(next), 1);
  }
  return out;
}

const TOP = project([0, 0, 2])[1], FOOT = project([2, 2, 0])[1];
/** Los cubos de un momento. Usa los recortes `entry-sweep` y `entry-shape` del dibujo que lo contiene. */
export function scene({ cubes, sweep }: Moment): string {
  if (sweep === null) return order(cubes).map((i) => box(cubes[i]!, [1, 1, 1], BLOCKS[i]!.faces)).join("");
  if (sweep >= 0.999) return mark();
  const y = mix(FOOT + 0.05, TOP - 0.05, sweep);
  return `<clipPath id="entry-sweep"><rect x="-3" y="${y.toFixed(3)}" width="6" height="6"/></clipPath>${mark(REST, CLAY)}<g clip-path="url(#entry-sweep)">${mark()}</g>`
    + `<g clip-path="url(#entry-shape)" opacity="${Math.sin(Math.PI * sweep).toFixed(2)}"><rect x="-3" y="${(y - 0.05).toFixed(3)}" width="6" height="0.1" fill="#b9d8f7"/></g>`;
}
export const SHAPE = ([[0, 0, 2], [2, 0, 2], [2, 0, 0], [2, 2, 0], [0, 2, 0], [0, 2, 2]] as P3[]).map((p) => project(p).join(",")).join(" ");

export const shadows = (cubes: P3[]) => cubes.map(([x, y, z]) => poly([[x, y, 0], [x + 1, y, 0], [x + 1, y + 1, 0], [x, y + 1, 0]], "#080a0b", ` opacity="${Math.max(0.1, 0.45 - z * 0.18).toFixed(2)}"`)).join("");

/** Líneas del plano, de `from` a `to` cuadros. */
export function grid(from: number, to: number): string {
  let d = "";
  const line = (a: P3, b: P3) => { const [p, q] = [project(a), project(b)]; d += `M${p.map((v) => v.toFixed(3)).join(" ")}L${q.map((v) => v.toFixed(3)).join(" ")}`; };
  for (let i = from; i <= to; i++) { line([from, i, 0], [to, i, 0]); line([i, from, 0], [i, to, 0]); }
  return d;
}
