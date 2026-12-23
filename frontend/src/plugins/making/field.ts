/**
 * Material que quita cada operación, como un campo de columnas: en cada celda, de `floor` (donde empieza la pieza) a `start` (lo que hay al empezar).
 * En pantalla, lo que queda = la pieza real + los campos de las operaciones que faltan. Así la pieza terminada siempre es la malla exacta.
 * Todo va en las coordenadas del campo: w es la dirección por la que entra la herramienta.
 */
import type { Vec3 } from "../../core/scene";

export type Way = "+x" | "-x" | "+y" | "-y" | "+z" | "-z";
export interface Hole { diameter: number; depth: number; at: Vec3; through: boolean }
/** Filas: u, v, w del campo en ejes del marco. */
export interface Basis { u: Vec3; v: Vec3; w: Vec3 }
/** ¿Queda material en este punto del marco, después de lo ya hecho? */
export type Solid = (x: number, y: number, z: number) => boolean;
/** Un tramo del recorrido: punta de la herramienta y su radio. `cut` falso = en vacío. */
export interface Move { t: number; u: number; v: number; w: number; r: number; cut: boolean }

const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (a: Vec3, b: Vec3): Vec3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const wayVector = (w: Way): Vec3 => { const v: Vec3 = [0, 0, 0]; v["xyz".indexOf(w[1]!)] = w[0] === "+" ? 1 : -1; return v; };

/** Ejes para trabajar desde un lado, con lo más largo de la pieza a lo ancho de la máquina. */
export function basisFor(way: Way, size: Vec3): Basis {
  const w = wayVector(way), k = "xyz".indexOf(way[1]!), [a, b] = [0, 1, 2].filter((i) => i !== k) as [number, number];
  const u: Vec3 = [0, 0, 0];
  u[size[a]! >= size[b]! ? a : b] = 1;
  return { u, v: cross(w, u), w };
}
export const toField = (b: Basis, p: Vec3): Vec3 => [dot(b.u, p), dot(b.v, p), dot(b.w, p)];
export const toFrame = (b: Basis, u: number, v: number, w: number): Vec3 => [0, 1, 2].map((i) => b.u[i]! * u + b.v[i]! * v + b.w[i]! * w) as Vec3;

export function box(b: Basis, low: Vec3, high: Vec3): { low: Vec3; high: Vec3 } {
  const p = toField(b, low), q = toField(b, high);
  return { low: p.map((x, i) => Math.min(x, q[i]!)) as Vec3, high: p.map((x, i) => Math.max(x, q[i]!)) as Vec3 };
}

/** Altura de la pieza en cada celda, vista desde arriba. −∞ donde no hay pieza. `tri` son triángulos sueltos en ejes del marco. */
export function heights(tri: Float32Array, b: Basis, u0: number, v0: number, c: number, nu: number, nv: number): Float32Array {
  const out = new Float32Array(nu * nv).fill(-Infinity);
  for (let i = 0; i < tri.length; i += 9) {
    const p = [0, 3, 6].map((k) => toField(b, [tri[i + k]!, tri[i + k + 1]!, tri[i + k + 2]!]));
    const [ax, ay, az] = p[0]!, [bx, by, bz] = p[1]!, [cx, cy, cz] = p[2]!;
    const area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay);
    if (Math.abs(area) < 1e-9) continue;
    const i0 = Math.max(0, Math.ceil((Math.min(ax, bx, cx) - u0) / c - 0.5)), i1 = Math.min(nu - 1, Math.floor((Math.max(ax, bx, cx) - u0) / c - 0.5));
    const j0 = Math.max(0, Math.ceil((Math.min(ay, by, cy) - v0) / c - 0.5)), j1 = Math.min(nv - 1, Math.floor((Math.max(ay, by, cy) - v0) / c - 0.5));
    for (let j = j0; j <= j1; j++) for (let k = i0; k <= i1; k++) {
      const x = u0 + (k + 0.5) * c, y = v0 + (j + 0.5) * c;
      const s = ((bx - x) * (cy - y) - (cx - x) * (by - y)) / area, q = ((cx - x) * (ay - y) - (ax - x) * (cy - y)) / area, r = 1 - s - q;
      if (s < -1e-6 || q < -1e-6 || r < -1e-6) continue;
      const h = s * az + q * bz + r * cz, at = j * nu + k;
      if (h > out[at]!) out[at] = h;
    }
  }
  return out;
}

/** Mínimo o máximo en una ventana cuadrada de ±n celdas. */
export function spread(a: Float32Array, nu: number, nv: number, n: number, min: boolean): Float32Array {
  const pick = min ? Math.min : Math.max, tmp = new Float32Array(a.length), out = new Float32Array(a.length);
  for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) {
    let v = a[j * nu + i]!;
    for (let k = Math.max(0, i - n); k <= Math.min(nu - 1, i + n); k++) v = pick(v, a[j * nu + k]!);
    tmp[j * nu + i] = v;
  }
  for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) {
    let v = tmp[j * nu + i]!;
    for (let k = Math.max(0, j - n); k <= Math.min(nv - 1, j + n); k++) v = pick(v, tmp[k * nu + i]!);
    out[j * nu + i] = v;
  }
  return out;
}

export class Field {
  /** Altura actual por celda; igual a `floor` cuando ya no queda nada. */
  readonly now: Float32Array;
  /** Sucesos en orden: en el instante `when`, la celda `cell` baja a `to`. */
  when = new Float32Array(0); cell = new Uint32Array(0); to = new Float32Array(0);
  moves: Move[] = [];
  seconds = 1;
  private done = 0;
  constructor(readonly basis: Basis, readonly u0: number, readonly v0: number, readonly c: number, readonly nu: number, readonly nv: number,
    readonly floor: Float32Array, readonly start: Float32Array, /** Altura real de la pieza, sin el margen que evita rendijas. */ readonly top: Float32Array) {
    this.now = start.slice();
  }
  get empty() { return this.start.every((s, i) => s <= this.floor[i]! + 1e-4); }
  /** Lleva el campo al instante u (0..1). Devuelve si cambió algo. */
  seek(u: number): boolean {
    const t = u * this.seconds, before = this.done;
    if (this.done && this.when[this.done - 1]! > t) { this.now.set(this.start); this.done = 0; }
    while (this.done < this.when.length && this.when[this.done]! <= t) { this.now[this.cell[this.done]!] = this.to[this.done]!; this.done++; }
    return before !== this.done;
  }
  at(u: number): Move {
    const t = u * this.seconds, m = this.moves;
    if (!m.length) return { t: 0, u: 0, v: 0, w: 0, r: 1, cut: false };
    let lo = 0, hi = m.length - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (m[mid]!.t < t) lo = mid + 1; else hi = mid; }
    const b = m[lo]!, a = m[Math.max(0, lo - 1)]!, k = b.t > a.t ? Math.min(1, Math.max(0, (t - a.t) / (b.t - a.t))) : 1;
    const mix = (p: number, q: number) => p + (q - p) * k;
    return { t, u: mix(a.u, b.u), v: mix(a.v, b.v), w: mix(a.w, b.w), r: b.r, cut: b.cut && t <= b.t && k > 0 };
  }
  save(events: { when: number[]; cell: number[]; to: number[] }, moves: Move[]) {
    const order = Uint32Array.from(events.when.keys()).sort((a, b) => events.when[a]! - events.when[b]!);
    this.when = Float32Array.from(order, (i) => events.when[i]!);
    this.cell = Uint32Array.from(order, (i) => events.cell[i]!);
    this.to = Float32Array.from(order, (i) => events.to[i]!);
    this.moves = moves;
    this.seconds = Math.max(moves.at(-1)?.t ?? 0, 0.01);
  }
}

/** Baja por cada columna hasta tocar material. */
function surface(b: Basis, u: number, v: number, high: number, low: number, step: number, solid: Solid): number {
  const [x, y, z] = toFrame(b, u, v, 0), [a, e, f] = b.w;
  for (let w = high - step * 0.02; w > low; w -= step) {
    if (!solid(x + a * w, y + e * w, z + f * w)) continue;
    // Afina la frontera entre este paso y el anterior.
    let out = Math.min(w + step, high), inside = w;
    for (let k = 0; k < 7; k++) { const m = (out + inside) / 2; if (solid(x + a * m, y + e * m, z + f * m)) inside = m; else out = m; }
    return high - inside < step * 0.05 ? high : inside;
  }
  return low;
}

/** Donde acaba el material de la columna por abajo: lo que ya se quitó desde el otro lado no se vuelve a llenar. */
function bed(b: Basis, u: number, v: number, low: number, high: number, step: number, solid: Solid): number {
  const at = (w: number) => solid(...toFrame(b, u, v, w));
  if (at(low + step * 0.02)) return low;
  for (let w = low + step; w < high; w += step) {
    if (!at(w)) continue;
    let out = w - step, inside = w;
    for (let k = 0; k < 7; k++) { const m = (out + inside) / 2; if (at(m)) inside = m; else out = m; }
    return inside;
  }
  return high;
}

/** Radio de la fresa recta y de la de planear, respecto al tamaño del bloque. */
const FINE = 0.07, FACE = 0.17;

export interface Cut {
  field: Field;
  /** Lo que queda después de esta operación. */
  after: Solid;
}

/** Fresado desde un lado. `holes` son los agujeros que hará luego una broca: aquí se dejan llenos. */
export function mill(tri: Float32Array, way: Way, low: Vec3, high: Vec3, part: { low: Vec3; high: Vec3 }, before: Solid, holes: { hole: Hole; way: Way }[], first: boolean, cells = 20_000): Cut {
  const size = high.map((h, i) => h - low[i]!) as Vec3, b = basisFor(way, size), all = box(b, low, high), mine = box(b, part.low, part.high);
  const [w, h] = [all.high[0] - all.low[0], all.high[1] - all.low[1]], c = Math.sqrt((w * h) / cells);
  // Un margen de aire alrededor, para que la fresa pueda rodear la pieza por fuera.
  const air = Math.ceil((Math.max(...size) * FINE) / c) + 2, nu = Math.max(8, Math.round(w / c)) + 2 * air, nv = Math.max(8, Math.round(h / c)) + 2 * air;
  const u0 = all.low[0] - air * c, v0 = all.low[1] - air * c, top = heights(tri, b, u0, v0, c, nu, nv);
  for (const { hole, way: from } of holes) {
    if (from[1] !== way[1]) continue;
    const a = toField(b, hole.at), d = wayVector(from), z = toField(b, hole.at.map((x, i) => x - d[i]! * hole.depth) as Vec3), mouth = Math.max(a[2], z[2]), r = hole.diameter / 2 + c * 0.75;
    for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) {
      if (Math.hypot(u0 + (i + 0.5) * c - a[0], v0 + (j + 0.5) * c - a[1]) < r) top[j * nu + i] = Math.max(top[j * nu + i]!, mouth);
    }
  }
  // Fuera de la pieza se corta hasta abajo; en la primera cara, solo hasta donde agarra la mordaza.
  const bottom = first ? mine.low[2] : all.low[2];
  for (let i = 0; i < top.length; i++) if (top[i]! < bottom) top[i] = bottom;
  const floor = spread(top, nu, nv, 1, true), start = new Float32Array(top.length), step = Math.max(c, (all.high[2] - all.low[2]) / 110), hair = c * 0.12;
  for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) {
    const k = j * nu + i, u = u0 + (i + 0.5) * c, v = v0 + (j + 0.5) * c;
    if (i < air || j < air || i >= nu - air || j >= nv - air) { start[k] = floor[k]!; continue; }
    const s = surface(b, u, v, all.high[2], floor[k]!, step, before);
    if (s > floor[k]!) floor[k] = bed(b, u, v, floor[k]!, s, step, before);
    // Donde la pieza ya asoma, el margen queda un pelo por debajo de ella para que no compitan por el mismo píxel.
    start[k] = s <= top[k]! + step * 0.1 ? Math.max(floor[k]!, Math.min(s, top[k]! - hair)) : s;
  }
  const field = new Field(b, u0, v0, c, nu, nv, floor, start, top);
  route(field, Math.max(...size));
  const after: Solid = (x, y, z) => {
    if (!before(x, y, z)) return false;
    const [u, v, q] = toField(b, [x, y, z]), i = Math.floor((u - u0) / c), j = Math.floor((v - v0) / c);
    return i >= 0 && j >= 0 && i < nu && j < nv && q <= top[j * nu + i]! + 1e-3;
  };
  return { field, after };
}

/** Recorrido por capas: planear, vaciar en zigzag y rematar los rincones con una fresa más fina. */
function route(f: Field, size: number) {
  const { nu, nv, c, floor, start, top } = f, n = floor.length, live = (i: number) => start[i]! > floor[i]! + 1e-3;
  const ev = { when: [] as number[], cell: [] as number[], to: [] as number[] }, moves: Move[] = [];
  let hi = -Infinity, lo = Infinity, crest = -Infinity;
  for (let i = 0; i < n; i++) if (live(i)) { hi = Math.max(hi, start[i]!); lo = Math.min(lo, Math.max(floor[i]!, top[i]! === floor[i]! ? floor[i]! : top[i]!)); crest = Math.max(crest, top[i]!); }
  if (!(hi > lo)) return;
  crest = Math.min(crest, hi);
  const levels: { z: number; r: number }[] = [];
  if (hi - crest > 1e-3) levels.push({ z: crest, r: size * FACE });
  const rest = crest - lo, k = Math.min(4, Math.max(1, Math.ceil(rest / (size * 0.13))));
  if (rest > 1e-3) for (let i = 1; i <= k; i++) levels.push({ z: crest - (rest * i) / k, r: size * FINE });
  const now = start.slice(), clear = hi + size * 0.09, speed = size * 1.7;
  let t = 0, at: [number, number, number] = [f.u0 - size * 0.25, f.v0 + (nv * c) / 2, clear];
  const go = (u: number, v: number, w: number, r: number, cut: boolean) => {
    t += Math.hypot(u - at[0], v - at[1], w - at[2]) / (cut ? speed : speed * 4);
    at = [u, v, w];
    moves.push({ t, u, v, w, r, cut });
  };
  const travel = (u: number, v: number, w: number, r: number) => {
    if (Math.hypot(u - at[0], v - at[1]) > c * 2.5 || w > at[2]) { go(at[0], at[1], clear, r, false); go(u, v, clear, r, false); }
    go(u, v, w, r, false);
  };
  for (const level of levels) {
    const { z, r } = level, last = level === levels.at(-1), goal = (i: number) => (last ? floor[i]! : Math.max(z, floor[i]!)), todo = new Uint8Array(n);
    let left = 0, j0 = nv, j1 = 0;
    for (let i = 0; i < n; i++) if (now[i]! > goal(i) + 1e-3) { todo[i] = 1; left++; const j = (i / nu) | 0; j0 = Math.min(j0, j); j1 = Math.max(j1, j); }
    if (!left) continue;
    const when = new Float32Array(n).fill(-1), rc = Math.max(1, Math.round(r / c)), blocked = spread(top, nu, nv, Math.max(1, Math.round(rc * 0.8)), false);
    const reach = (rc + 1.5) ** 2, take = (i: number, j: number) => {
      for (let q = Math.max(0, j - rc - 1); q <= Math.min(nv - 1, j + rc + 1); q++) for (let p = Math.max(0, i - rc - 1); p <= Math.min(nu - 1, i + rc + 1); p++) {
        const m = q * nu + p;
        if (todo[m] && (p - i) ** 2 + (q - j) ** 2 <= reach) { todo[m] = 0; left--; when[m] = t; }
      }
    };
    const gap = Math.max(1, Math.round(rc * 1.45)), rows: number[] = [];
    for (let j = Math.min(j1, j0 + Math.round(rc * 0.55)); j < j1 + gap * 0.6; j += gap) rows.push(Math.min(j, j1));
    // Primero el contorno, pegado a la pieza; luego, en zigzag, lo que quede.
    for (const loop of outline(blocked, todo, nu, nv, z + 1e-3, rc)) {
      const u = (m: number) => f.u0 + ((m % nu) + 0.5) * c, v = (m: number) => f.v0 + (((m / nu) | 0) + 0.5) * c, hop = Math.max(1, Math.round(rc / 4));
      travel(u(loop[0]!), v(loop[0]!), z, r);
      for (let i = 0; i < loop.length; i += hop) { const m = loop[i]!; go(u(m), v(m), z, r, true); take(m % nu, (m / nu) | 0); }
      const m = loop.at(-1)!;
      go(u(m), v(m), z, r, true); take(m % nu, (m / nu) | 0);
    }
    let flip = false;
    for (const j of rows) {
      // Tramos de la fila donde cabe la fresa y hay algo que quitar cerca.
      const spans: [number, number][] = [];
      let open = -1;
      for (let i = 0; i <= nu; i++) {
        let work = false;
        if (i < nu && blocked[j * nu + i]! <= z + 1e-3) for (let q = Math.max(0, j - rc); q <= Math.min(nv - 1, j + rc) && !work; q += 2) work = !!todo[q * nu + i];
        if (work && open < 0) open = i;
        if (!work && open >= 0) { spans.push([open, i - 1]); open = -1; }
      }
      if (flip) spans.reverse();
      for (const [a, b] of spans) {
        const [p, q] = flip ? [b, a] : [a, b], u = (i: number) => f.u0 + (i + 0.5) * c, v = f.v0 + (j + 0.5) * c;
        travel(u(p), v, z, r);
        const s = Math.sign(q - p) || 1, hop = Math.max(1, Math.round(rc / 3));
        for (let i = p; ; i += s * hop) { const e = (q - i) * s <= 0 ? q : i; go(u(e), v, z, r, true); take(e, j); if (e === q) break; }
      }
      flip = !flip;
    }
    // Lo que la fresa grande rozó de lado se va con ella; lo aislado necesita una más fina.
    let front: number[] = [];
    for (let i = 0; i < n; i++) if (when[i]! >= 0) front.push(i);
    const grow = () => {
      while (front.length) {
        const next: number[] = [];
        for (const m of front) for (const d of [1, -1, nu, -nu]) {
          const q = m + d;
          if (q < 0 || q >= n || (Math.abs(d) === 1 && ((q / nu) | 0) !== ((m / nu) | 0)) || !todo[q]) continue;
          todo[q] = 0; left--; when[q] = when[m]! + 0.0015; next.push(q);
        }
        front = next;
      }
    };
    if (front.length) grow();
    for (let i = 0; i < n && left; i++) {
      if (!todo[i]) continue;
      const group = [i], seen = new Set([i]);
      for (let g = 0; g < group.length; g++) for (const d of [1, -1, nu, -nu]) { const q = group[g]! + d; if (q >= 0 && q < n && todo[q] && !seen.has(q)) { seen.add(q); group.push(q); } }
      let su = 0, sv = 0;
      for (const m of group) { su += m % nu; sv += (m / nu) | 0; }
      // El centro de un hueco en forma de anillo cae fuera de él: se baja en la celda del grupo más cercana.
      const near = group.reduce((a, m) => { const d = (m % nu - su / group.length) ** 2 + (((m / nu) | 0) - sv / group.length) ** 2; return d < a.d && top[m]! <= z + 1e-3 ? { m, d } : a; }, { m: -1, d: Infinity });
      const u = f.u0 + ((near.m % nu) + 0.5) * c, v = f.v0 + (((near.m / nu) | 0) + 0.5) * c, fine = Math.min(r, Math.max(c, Math.sqrt(group.length / Math.PI) * c * 0.7));
      if (group.length > 3 && near.m >= 0) { travel(u, v, z + size * 0.03, fine); go(u, v, z, fine, true); }
      for (const m of group) { todo[m] = 0; left--; when[m] = t; }
    }
    for (let i = 0; i < n; i++) if (when[i]! >= 0) { const g = goal(i); ev.when.push(when[i]!); ev.cell.push(i); ev.to.push(g); now[i] = g; }
  }
  go(at[0], at[1], clear + size * 0.12, levels.at(-1)!.r, false);
  f.save(ev, moves);
}

/** Taladrado: un campo pequeño por agujero, con su propia resolución. */
export function drill(hole: Hole, way: Way, low: Vec3, high: Vec3, before: Solid): Cut {
  const size = high.map((h, i) => h - low[i]!) as Vec3, b = basisFor(way, size), all = box(b, low, high), at = toField(b, hole.at), r = hole.diameter / 2;
  const n = 30, c = (2 * r) / (n - 4), u0 = at[0] - (n / 2) * c, v0 = at[1] - (n / 2) * c, end = at[2] - hole.depth;
  const floor = new Float32Array(n * n), start = new Float32Array(n * n), top = new Float32Array(n * n), step = Math.max((all.high[2] - all.low[2]) / 160, 0.05);
  const ev = { when: [] as number[], cell: [] as number[], to: [] as number[] };
  let mouth = -Infinity;
  for (let k = 0; k < n * n; k++) {
    const u = u0 + ((k % n) + 0.5) * c, v = v0 + (((k / n) | 0) + 0.5) * c, d = Math.hypot(u - at[0], v - at[1]);
    floor[k] = top[k] = end;
    if (d > r + c * 1.2) { start[k] = end; continue; }
    const s = surface(b, u, v, all.high[2], end, step, before);
    if (d <= r) mouth = Math.max(mouth, s);
    // El borde se mete en la pieza: un pelo más bajo para que no asome.
    start[k] = d > r - c * 0.5 ? Math.max(end, s - Math.max(0.03, c * 0.15)) : s;
  }
  const f = new Field(b, u0, v0, c, n, n, floor, start, top);
  if (mouth === -Infinity) mouth = at[2];
  const deep = Math.max(mouth - end, 0.01), reach = Math.max(...size), clear = all.high[2] + reach * 0.07, down = 0.95, steps = 26, tip = r * 0.55;
  const moves: Move[] = [{ t: 0, u: at[0], v: at[1], w: clear, r, cut: false }, { t: 0.25, u: at[0], v: at[1], w: mouth + tip * 0.2, r, cut: false },
    { t: 0.25 + down, u: at[0], v: at[1], w: end - (hole.through ? tip * 1.2 : 0), r, cut: true }, { t: 0.5 + down, u: at[0], v: at[1], w: clear, r, cut: false }];
  for (let k = 0; k < n * n; k++) if (start[k]! > end + 1e-4) {
    const d = Math.min(1, Math.hypot(u0 + ((k % n) + 0.5) * c - at[0], v0 + (((k / n) | 0) + 0.5) * c - at[1]) / r) * tip;
    for (let i = 1; i <= steps; i++) {
      const w = i === steps ? end : Math.min(mouth - (deep * i) / steps + d, mouth);
      if (w < start[k]!) { ev.when.push(0.25 + (down * i) / steps); ev.cell.push(k); ev.to.push(Math.max(w, end)); }
    }
  }
  f.save(ev, moves);
  const after: Solid = (x, y, z) => { const [u, v, w] = toField(b, [x, y, z]); return !(w > end && Math.hypot(u - at[0], v - at[1]) < r) && before(x, y, z); };
  return { field: f, after };
}

/** Une celdas de un borde en vueltas, siempre a la vecina más cercana. */
function chain(rim: Set<number>, nu: number): number[][] {
  const loops: number[][] = [];
  while (rim.size) {
    const loop = [rim.values().next().value as number];
    rim.delete(loop[0]!);
    for (;;) {
      const m = loop.at(-1)!, i = m % nu, j = (m / nu) | 0;
      let best = -1, near = 99;
      for (let q = -2; q <= 2; q++) for (let p = -2; p <= 2; p++) { const x = i + p, y = j + q, k = y * nu + x, d = p * p + q * q; if (x >= 0 && x < nu && d < near && rim.has(k)) { near = d; best = k; } }
      if (best < 0) break;
      rim.delete(best); loop.push(best);
    }
    if (loop.length > 5) loops.push(loop);
  }
  return loops;
}

/** Vueltas por las que la fresa roza la pieza a esta altura, solo donde queda algo que quitar. */
function outline(blocked: Float32Array, todo: Uint8Array, nu: number, nv: number, z: number, rc: number): number[][] {
  const near = spread(Float32Array.from(todo), nu, nv, rc, false), rim = new Set<number>(), shut = (i: number, j: number) => i >= 0 && j >= 0 && i < nu && j < nv && blocked[j * nu + i]! > z;
  for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) if (near[j * nu + i] && !shut(i, j) && (shut(i + 1, j) || shut(i - 1, j) || shut(i, j + 1) || shut(i, j - 1))) rim.add(j * nu + i);
  return chain(rim, nu);
}

/** Corte de plancha: la herramienta sigue el contorno y lo que sobra cae. */
export function trace(tri: Float32Array, low: Vec3, high: Vec3): Field {
  const b: Basis = { u: [1, 0, 0], v: [0, 1, 0], w: [0, 0, 1] }, w = high[0] - low[0], h = high[1] - low[1], c = Math.sqrt((w * h) / 36_000), nu = Math.round(w / c), nv = Math.round(h / c);
  const top = heights(tri, b, low[0], low[1], c, nu, nv), inside = (i: number, j: number) => i >= 0 && j >= 0 && i < nu && j < nv && top[j * nu + i]! > -Infinity;
  const floor = new Float32Array(nu * nv), start = new Float32Array(nu * nv);
  for (let k = 0; k < start.length; k++) { floor[k] = low[2]; start[k] = top[k]! > -Infinity ? low[2] : high[2]; }
  const f = new Field(b, low[0], low[1], c, nu, nv, floor, start, top), rim = new Set<number>();
  for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) if (!inside(i, j) && (inside(i + 1, j) || inside(i - 1, j) || inside(i, j + 1) || inside(i, j - 1) || inside(i + 1, j + 1) || inside(i - 1, j - 1) || inside(i + 1, j - 1) || inside(i - 1, j + 1))) rim.add(j * nu + i);
  const loops = chain(rim, nu);
  loops.sort((p, q) => p.length - q.length); // Primero los huecos; el contorno, al final
  const total = loops.reduce((s, l) => s + l.length, 0), speed = total / 6, ev = { when: [] as number[], cell: [] as number[], to: [] as number[] }, moves: Move[] = [];
  let t = 0.2;
  const u = (m: number) => low[0] + ((m % nu) + 0.5) * c, v = (m: number) => low[1] + (((m / nu) | 0) + 0.5) * c;
  for (const loop of loops) {
    t += 0.15;
    moves.push({ t, u: u(loop[0]!), v: v(loop[0]!), w: high[2], r: c, cut: false });
    for (const m of loop) { t += 1 / speed; ev.when.push(t); ev.cell.push(m); ev.to.push(low[2]); moves.push({ t, u: u(m), v: v(m), w: high[2], r: c, cut: true }); }
  }
  moves.push({ t: t + 1.1, u: high[0], v: high[1], w: high[2], r: c, cut: false });
  f.save(ev, moves);
  return f;
}

/** Torno: el mismo truco, con radios a lo largo del eje Z del marco. */
export class Profile {
  readonly now: Float32Array;
  private events: { t: number; from: number; to: number; r: number }[] = [];
  moves: { t: number; z: number; r: number; cut: boolean }[] = [];
  seconds = 1;
  constructor(readonly z0: number, readonly dz: number, readonly n: number, readonly final: Float32Array, readonly radius: number, /** Donde se tronza. */ readonly end: number, readonly far: number) {
    this.now = new Float32Array(n).fill(radius);
    this.plan();
  }
  private plan() {
    const { n, final, radius, dz, z0 } = this, len = n * dz, speed = len / 1.15, z = (i: number) => z0 + (i + 0.5) * dz, live = (i: number) => z(i) > this.end;
    let small = radius;
    for (let i = 0; i < n; i++) if (live(i) && z(i) < this.far) small = Math.min(small, final[i]!);
    const passes = Math.min(5, Math.max(1, Math.ceil((radius - small) / (radius * 0.16)))), clear = radius * 1.25, skin = radius * 0.006;
    let t = 0, cur = new Float32Array(n).fill(radius);
    const go = (zz: number, r: number, cut: boolean) => {
      const a = this.moves.at(-1);
      t += a ? Math.max(Math.abs(zz - a.z), Math.abs(r - a.r)) / (cut ? speed : speed * 3.5) : 0;
      this.moves.push({ t, z: zz, r, cut });
    };
    go(z0 + len + radius * 0.6, clear, false);
    // Refrentar la punta.
    const tail = z0 + len - this.far;
    if (tail > 1e-3) {
      go(this.far, clear, false);
      const t0 = t;
      go(this.far, 0, true);
      for (let k = 1; k <= 14; k++) this.events.push({ t: t0 + ((t - t0) * k) / 14, from: Math.floor((this.far - z0) / dz), to: n - 1, r: radius * (1 - k / 14) });
      cur = cur.map((r, i) => (z(i) >= this.far ? 0 : r));
      go(this.far + radius * 0.3, clear, false);
    }
    for (let p = 1; p <= passes + 1; p++) {
      const depth = p > passes ? 0 : radius - ((radius - small) * p) / passes, fine = p > passes;
      let open = false;
      for (let i = n - 1; i >= -1; i--) {
        const goal = i >= 0 ? Math.max(depth, final[i]!) : 0, work = i >= 0 && live(i) && z(i) < this.far && (fine ? radius - small > 1e-3 || cur[i]! > final[i]! + 1e-3 : cur[i]! > goal + 1e-3);
        if (work) {
          if (!open) { go(z(i) + dz, Math.max(clear, cur[i]!), false); open = true; }
          go(z(i), goal, true);
          if (cur[i]! > goal) { this.events.push({ t, from: i, to: i, r: fine ? 0 : goal + skin }); cur[i] = fine ? final[i]! : goal; } else if (fine) this.events.push({ t, from: i, to: i, r: 0 });
        } else if (open) { go(z(Math.max(i, 0)), clear, false); open = false; }
      }
    }
    // Tronzar.
    go(this.end, clear, false);
    go(this.end, 0, true);
    go(this.end, clear, false);
    t += 0.35;
    this.moves.push({ t, z: this.end, r: clear * 1.2, cut: false });
    this.seconds = t;
  }
  private done = 0;
  /** Momento en que se separa de la barra. */
  get parted() { return (this.moves.at(-3)?.t ?? this.seconds) / this.seconds; }
  seek(u: number): boolean {
    const t = u * this.seconds, before = this.done;
    if (this.done && this.events[this.done - 1]!.t > t) { this.now.fill(this.radius); this.done = 0; }
    while (this.done < this.events.length && this.events[this.done]!.t <= t) { const e = this.events[this.done++]!; for (let i = Math.max(0, e.from); i <= e.to; i++) this.now[i] = Math.min(this.now[i]!, e.r); }
    return before !== this.done;
  }
  at(u: number) {
    const t = u * this.seconds, m = this.moves;
    let i = m.findIndex((x) => x.t >= t);
    if (i < 0) i = m.length - 1;
    const b = m[i]!, a = m[Math.max(0, i - 1)]!, k = b.t > a.t ? (t - a.t) / (b.t - a.t) : 1;
    return { z: a.z + (b.z - a.z) * k, r: a.r + (b.r - a.r) * k, cut: b.cut };
  }
}

/** Radio de la pieza a lo largo del eje, medido alrededor de (cx, cy). */
export function silhouette(tri: Float32Array, cx: number, cy: number, z0: number, dz: number, n: number): Float32Array {
  const out = new Float32Array(n);
  for (let i = 0; i < tri.length; i += 9) for (let e = 0; e < 3; e++) {
    const a = i + e * 3, b = i + ((e + 1) % 3) * 3, za = tri[a + 2]!, zb = tri[b + 2]!, lo = Math.max(0, Math.ceil((Math.min(za, zb) - z0) / dz - 0.5)), hi = Math.min(n - 1, Math.floor((Math.max(za, zb) - z0) / dz - 0.5));
    for (let k = lo; k <= hi; k++) {
      const s = Math.abs(zb - za) < 1e-9 ? 0 : (z0 + (k + 0.5) * dz - za) / (zb - za);
      const r = Math.hypot(tri[a]! + (tri[b]! - tri[a]!) * s - cx, tri[a + 1]! + (tri[b + 1]! - tri[a + 1]!) * s - cy);
      if (r > out[k]!) out[k] = r;
    }
  }
  return out;
}
