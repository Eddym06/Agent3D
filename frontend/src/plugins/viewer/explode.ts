/**
 * Explosión con sentido: cada pieza sale por donde entra.
 * Dirección: la trayectoria de su paso de armado; si no hay, el eje de su junta; si no, radial por grupos.
 * Distancia: la justa para librar lo que ya estaba montado en su camino, más una holgura.
 * Las posiciones son relativas al armado, así que no dependen de la cámara ni del orden de los clics.
 */
import type { Doc } from "../../core/store";

type V = [number, number, number];
export interface Offset { offset: V; /** 0 = sale la primera; 1 = la última. */ turn: number }
interface Box { min: V; max: V }

const add = (a: V, b: V, k = 1): V => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k];
const sub = (a: V, b: V): V => add(a, b, -1);
const dot = (a: V, b: V) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const length = (a: V) => Math.hypot(...a);
const unit = (a: V): V | null => { const n = length(a); return n > 1e-6 ? [a[0] / n, a[1] / n, a[2] / n] : null; };
const middle = (b: Box): V => [(b.min[0] + b.max[0]) / 2, (b.min[1] + b.max[1]) / 2, (b.min[2] + b.max[2]) / 2];

export function rotate(q: readonly number[], v: V): V {
  const [x, y, z, w] = q as [number, number, number, number];
  const tx = 2 * (y * v[2] - z * v[1]), ty = 2 * (z * v[0] - x * v[2]), tz = 2 * (x * v[1] - y * v[0]);
  return [v[0] + w * tx + y * tz - z * ty, v[1] + w * ty + z * tx - x * tz, v[2] + w * tz + x * ty - y * tx];
}

/** Caja en el mundo de una pieza en su pose de montaje. */
export function homeBox(doc: Doc, id: string): Box {
  const part = doc.parts[id]!;
  const g = doc.geometries[part.geometry]!;
  const min: V = [Infinity, Infinity, Infinity], max: V = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < 8; i++) {
    const p = add(rotate(part.home.quat, [(i & 1 ? g.bbox_max : g.bbox_min)[0], (i & 2 ? g.bbox_max : g.bbox_min)[1], (i & 4 ? g.bbox_max : g.bbox_min)[2]]), part.home.position);
    for (let k = 0; k < 3; k++) { min[k] = Math.min(min[k]!, p[k]!); max[k] = Math.max(max[k]!, p[k]!); }
  }
  return { min, max };
}

const grow = (boxes: Box[]): Box => boxes.reduce((a, b) => ({
  min: a.min.map((v, k) => Math.min(v, b.min[k]!)) as V, max: a.max.map((v, k) => Math.max(v, b.max[k]!)) as V,
}));

/** Tramo que ocupa una caja a lo largo de una dirección. */
const span = (b: Box, d: V): [number, number] => {
  const c = middle(b), h = sub(b.max, c), r = Math.abs(d[0]) * h[0] + Math.abs(d[1]) * h[1] + Math.abs(d[2]) * h[2];
  return [dot(c, d) - r, dot(c, d) + r];
};

/** Dos direcciones perpendiculares a d. */
function across(d: V): [V, V] {
  const h: V = Math.abs(d[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0];
  const a = unit([d[1] * h[2] - d[2] * h[1], d[2] * h[0] - d[0] * h[2], d[0] * h[1] - d[1] * h[0]])!;
  return [a, [d[1] * a[2] - d[2] * a[1], d[2] * a[0] - d[0] * a[2], d[0] * a[1] - d[1] * a[0]]];
}

export function explodeOffsets(doc: Doc): Map<string, Offset> {
  const ids = Object.keys(doc.parts);
  const out = new Map<string, Offset>();
  if (ids.length < 2) return out;
  const boxes = new Map(ids.map((id) => [id, homeBox(doc, id)]));
  const size = length(sub(grow([...boxes.values()]).max, grow([...boxes.values()]).min));
  const volume = (id: string) => { const b = boxes.get(id)!; const s = sub(b.max, b.min); return s[0] * s[1] * s[2]; };
  const directed = doc.steps.length > 0 || Object.keys(doc.joints).length > 0;
  if (!directed) return radial(doc, ids, boxes, size);

  const joints = Object.values(doc.joints);
  const carrier = new Map<string, string>();
  for (const j of joints) if (j.parent && !carrier.has(j.child)) carrier.set(j.child, j.parent);

  // Orden de armado: el de los pasos y después, lo que no tenga paso, de dentro hacia fuera por las juntas.
  const order: string[] = [];
  const direction = new Map<string, V>();
  for (const step of doc.steps) {
    const start = step.path[0]?.position as V | undefined;
    for (const id of step.parts) {
      if (!doc.parts[id] || order.includes(id)) continue;
      order.push(id);
      const d = start && unit(start);
      if (d) direction.set(id, d);
    }
  }
  const depth = (id: string, seen = new Set<string>()): number => {
    const up = carrier.get(id);
    if (!up || seen.has(id)) return 0;
    seen.add(id);
    return 1 + depth(up, seen);
  };
  const known = new Set(order);
  const loose = ids.filter((id) => !known.has(id));
  const depths = new Map(loose.map((id) => [id, depth(id)]));
  loose.sort((a, b) => depths.get(a)! - depths.get(b)! || volume(b) - volume(a));
  order.push(...loose);

  const placed: { id: string; box: Box }[] = [];
  const gap = size * 0.045;
  const total = Math.max(order.length - 1, 1);
  order.forEach((id, index) => {
    const box = boxes.get(id)!;
    const up = carrier.get(id);
    const base: V = (up && out.get(up)?.offset) || [0, 0, 0];
    const d = direction.get(id) ?? (placed.length ? guess(id, up) : null);
    let offset = base;
    if (d && placed.length) {
      const [u, v] = across(d);
      const moved = { min: add(box.min, base), max: add(box.max, base) };
      const mine = [span(moved, u), span(moved, v)] as const;
      const from = span(moved, d)[0];
      let clear = from + gap * 0.6;
      for (const other of placed) {
        const theirs = [span(other.box, u), span(other.box, v)] as const;
        const hits = mine.every((m, k) => m[0] < theirs[k]![1] - size * 1e-3 && m[1] > theirs[k]![0] + size * 1e-3);
        if (hits) clear = Math.max(clear, span(other.box, d)[1] + gap);
      }
      offset = add(base, d, clear - from);
    }
    out.set(id, { offset, turn: 1 - index / total });
    placed.push({ id, box: { min: add(box.min, offset), max: add(box.max, offset) } });
  });
  return out;

  function guess(id: string, up: string | undefined): V {
    const c = middle(boxes.get(id)!);
    const anchor = middle(boxes.get(up ?? placed[0]!.id)!);
    const away = sub(c, anchor);
    const joint = joints.find((j) => j.child === id && j.type !== "fixed" && j.type !== "ball") ?? joints.find((j) => j.child === id && j.type === "ball");
    if (joint) {
      const d = joint.axis as V;
      return dot(away, d) < 0 ? [-d[0], -d[1], -d[2]] : d;
    }
    // Sin eje: por la cara del soporte más cercana a la pieza.
    const host = boxes.get(up ?? placed[0]!.id)!;
    const half = sub(host.max, anchor);
    const rel = away.map((x, k) => x / Math.max(half[k]!, 1e-6)) as V;
    const k = rel.reduce((best, x, i) => (Math.abs(x) > Math.abs(rel[best]!) + 1e-3 ? i : best), 2);
    const d: V = [0, 0, 0];
    d[k] = rel[k]! < 0 ? -1 : 1;
    return d;
  }
}

/** Sin información de montaje: los grupos se separan del centro y, dentro de cada uno, sus piezas. */
function radial(doc: Doc, ids: string[], boxes: Map<string, Box>, size: number): Map<string, Offset> {
  const center = middle(grow([...boxes.values()]));
  const groups = new Map<string, string[]>();
  for (const id of ids) {
    let g = doc.parts[id]!.parent;
    while (g && doc.groups[g]?.parent) g = doc.groups[g]!.parent;
    const key = g ?? id;
    groups.set(key, [...(groups.get(key) ?? []), id]);
  }
  const out = new Map<string, Offset>();
  let far = 0;
  const reach = new Map<string, number>();
  let k = 0;
  for (const members of groups.values()) {
    const heart = middle(grow(members.map((id) => boxes.get(id)!)));
    const own = sub(heart, center);
    // Conjuntos concéntricos: se apilan en vertical en vez de quedarse encajados.
    const push = length(own) > size * 0.02 ? own : ([0, 0, size * 0.12 * k++] as V);
    for (const id of members) {
      const inner = members.length > 1 ? sub(middle(boxes.get(id)!), heart) : ([0, 0, 0] as V);
      const offset = add([push[0] * 0.85, push[1] * 0.85, push[2] * 0.85], inner, 0.75);
      out.set(id, { offset, turn: 0 });
      reach.set(id, length(sub(middle(boxes.get(id)!), center)));
      far = Math.max(far, reach.get(id)!);
    }
  }
  for (const [id, o] of out) o.turn = far ? 1 - reach.get(id)! / far : 0;
  return out;
}

/** Avance de una pieza para un valor global de explosión: primero sale lo de fuera, con solape entre niveles. */
export function stagger(value: number, turn: number, overlap = 0.55): number {
  const x = Math.min(Math.max((value - turn * overlap) / (1 - overlap), 0), 1);
  return x * x * (3 - 2 * x);
}
