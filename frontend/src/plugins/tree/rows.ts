/** Lógica del árbol y de las medidas, sin React. */
import type { Face, Geometry, Material, Part } from "../../core/contract.gen";
import type { Doc } from "../../core/store";
import { rotate } from "../viewer/explode";

export interface Row {
  kind: "group" | "part";
  id: string;
  name: string;
  depth: number;
  visible: boolean;
  /** Solo grupos. */
  open?: boolean;
  count?: number;
}

export const plain = (s: string) => s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();

interface Children { groups: string[]; parts: string[] }
function index(doc: Doc): Map<string | null, Children> {
  const map = new Map<string | null, Children>();
  const at = (parent: string | null | undefined) => {
    const key = parent && doc.groups[parent] ? parent : null;
    let c = map.get(key);
    if (!c) map.set(key, (c = { groups: [], parts: [] }));
    return c;
  };
  for (const g of Object.values(doc.groups)) at(g.parent).groups.push(g.id);
  for (const p of Object.values(doc.parts)) at(p.parent).parts.push(p.id);
  return map;
}

/** Filas visibles. Al buscar se despliega todo y solo quedan las coincidencias con sus conjuntos. */
export function flatten(doc: Doc, closed: ReadonlySet<string>, query = ""): Row[] {
  const children = index(doc);
  const words = plain(query).split(/\s+/).filter(Boolean);
  const hit = (name: string) => { const n = plain(name); return words.every((w) => n.includes(w)); };
  const walk = (parent: string | null, depth: number, all: boolean): { rows: Row[]; count: number; visible: boolean } => {
    const c = children.get(parent) ?? { groups: [], parts: [] };
    const rows: Row[] = [];
    let count = 0, visible = false;
    for (const id of c.groups) {
      const g = doc.groups[id]!;
      const match = all || hit(g.name);
      const inner = walk(id, depth + 1, match);
      count += inner.count;
      visible ||= inner.visible;
      if (words.length && !match && !inner.rows.length) continue;
      const open = words.length > 0 || !closed.has(id);
      rows.push({ kind: "group", id, name: g.name, depth, visible: inner.visible || inner.count === 0, open, count: inner.count });
      if (open) for (const r of inner.rows) rows.push(r);
    }
    for (const id of c.parts) {
      const p = doc.parts[id]!;
      count++;
      visible ||= p.visible;
      if (all || hit(p.name)) rows.push({ kind: "part", id, name: p.name, depth, visible: p.visible });
    }
    return { rows, count, visible };
  };
  return walk(null, 0, words.length === 0).rows;
}

/** Piezas de un grupo a cualquier profundidad. */
export function partsIn(doc: Doc, group: string): string[] {
  const children = index(doc), out: string[] = [];
  const walk = (id: string) => {
    const c = children.get(id);
    c?.groups.forEach(walk);
    if (c) out.push(...c.parts);
  };
  walk(group);
  return out;
}

export const rowParts = (doc: Doc, row: Pick<Row, "kind" | "id">) => (row.kind === "part" ? [row.id] : partsIn(doc, row.id));

/** Grupos que contienen a una pieza, de dentro hacia fuera. */
export function ancestors(doc: Doc, part: string): string[] {
  const out: string[] = [];
  let g = doc.parts[part]?.parent;
  while (g && doc.groups[g] && !out.includes(g)) { out.push(g); g = doc.groups[g]!.parent; }
  return out;
}

export const densityOf = (part: Part, materials: Record<string, Material>) => part.density ?? (part.material ? materials[part.material]?.density : undefined) ?? null;

export interface Totals { mass: number | null; volume: number; area: number; /** Piezas sin material o sin sólido. */ missing: number }
export function totals(doc: Doc, ids: string[]): Totals {
  let mass = 0, volume = 0, area = 0, missing = 0;
  for (const id of ids) {
    const part = doc.parts[id]!, g = doc.geometries[part.geometry]!;
    const density = densityOf(part, doc.materials);
    volume += g.volume;
    area += g.area;
    if (density && g.volume) mass += g.volume * 1e-9 * density; else missing++;
  }
  return { mass: missing === ids.length ? null : mass, volume, area, missing };
}

/** Valor común a varias piezas; undefined si difieren. */
export function common<T>(values: T[]): T | undefined {
  return values.every((v) => v === values[0]) ? values[0] : undefined;
}

type V = [number, number, number];
const dot = (a: V, b: V) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const minus = (a: V, b: V): V => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];

function inWorld(part: Part, face: Face) {
  const q = part.pose.quat, p = part.pose.position;
  const place = (v: V): V => { const r = rotate(q, v); return [r[0] + p[0], r[1] + p[1], r[2] + p[2]]; };
  const dir = face.axis ?? face.normal;
  return { point: place(face.axis_origin ?? face.center), dir: dir ? rotate(q, dir) : null, round: face.axis !== null };
}

export type Relation = { kind: "distance" | "axes" | "axisToPlane"; value: number } | { kind: "angle"; value: number };
/** Medida entre dos caras: distancia si son paralelas, ángulo si no. */
export function between(a: { part: Part; face: Face }, b: { part: Part; face: Face }): Relation | null {
  const x = inWorld(a.part, a.face), y = inWorld(b.part, b.face);
  if (!x.dir || !y.dir) return null;
  const cos = Math.min(Math.abs(dot(x.dir, y.dir)), 1);
  const gap = minus(y.point, x.point);
  if (x.round !== y.round) {
    const flat = x.round ? y : x;
    // El eje es paralelo al plano cuando es perpendicular a su normal.
    return cos < 1e-4 ? { kind: "axisToPlane", value: Math.abs(dot(gap, flat.dir!)) } : { kind: "angle", value: (Math.asin(cos) * 180) / Math.PI };
  }
  if (cos < 1 - 1e-7) return { kind: "angle", value: (Math.acos(cos) * 180) / Math.PI };
  const along = dot(gap, x.dir);
  if (!x.round) return { kind: "distance", value: Math.abs(along) };
  return { kind: "axes", value: Math.sqrt(Math.max(dot(gap, gap) - along * along, 0)) };
}

export const boxSize = (g: Geometry): V => minus(g.bbox_max, g.bbox_min);
