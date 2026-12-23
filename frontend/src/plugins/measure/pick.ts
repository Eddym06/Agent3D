/** Qué hay bajo el puntero: un vértice, una arista o una cara, en ese orden de cercanía. */
import { Vector3 } from "three";
import type { PickHit, SceneApi, Vec3 } from "../../core/scene";
import type { Doc } from "../../core/store";

export interface EdgeShape { id: string; kind: string; line: number[]; center: Vec3 | null; closed: boolean }
export type Use = "surface" | "axis" | "center";
/** Igual que EntityRef de core/models.py; no sale en contract.gen porque ningún mensaje lo usa. */
export interface EntityRef { part: string; face?: string | null; edge?: string | null; point?: Vec3 | null; use?: Use }
/** `kind`: plane, cylinder…, line, circle, curve o point. */
export interface Target { ref: EntityRef; kind: string }

/** Alcance del imán, en píxeles. */
export const NEAR = { vertex: 9, edge: 7 };

const cache = new Map<string, EdgeShape[] | null>();
/** Aristas de una geometría; null mientras llegan. */
export function edgesOf(gid: string, ready?: () => void): EdgeShape[] | null {
  const known = cache.get(gid);
  if (known !== undefined) return known;
  cache.set(gid, null);
  fetch(`/api/x/measure/edges/${gid}`).then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
    .then((list: EdgeShape[]) => { cache.set(gid, list); ready?.(); }).catch(() => cache.delete(gid));
  return null;
}
export const forgetEdges = () => cache.clear();

/** Lo más cercano a un punto de la superficie, en coordenadas de la pieza y con alcances en mm. */
export function closest(edges: EdgeShape[], p: Vec3, vertex: number, edge: number): { edge: EdgeShape; point: Vec3 | null } | null {
  let best: EdgeShape | null = null, reach = edge, corner: Vec3 | null = null, tip = vertex, owner: EdgeShape | null = null;
  for (const e of edges) {
    const l = e.line, n = l.length;
    // En detalles muy pequeños las esquinas taparían a las aristas: solo cuentan las de aristas que se ven largas.
    if (!e.closed && Math.hypot(l[n - 3]! - l[0]!, l[n - 2]! - l[1]!, l[n - 1]! - l[2]!) > vertex * 3) for (const i of [0, n - 3]) {
      const d = Math.hypot(l[i]! - p[0], l[i + 1]! - p[1], l[i + 2]! - p[2]);
      if (d < tip) { tip = d; corner = [l[i]!, l[i + 1]!, l[i + 2]!]; owner = e; }
    }
    for (let i = 0; i + 5 < n; i += 3) {
      const ax = l[i]!, ay = l[i + 1]!, az = l[i + 2]!, dx = l[i + 3]! - ax, dy = l[i + 4]! - ay, dz = l[i + 5]! - az;
      const k = Math.min(Math.max(((p[0] - ax) * dx + (p[1] - ay) * dy + (p[2] - az) * dz) / (dx * dx + dy * dy + dz * dz || 1), 0), 1);
      const d = Math.hypot(ax + dx * k - p[0], ay + dy * k - p[1], az + dz * k - p[2]);
      if (d < reach) { reach = d; best = e; }
    }
  }
  if (corner) return { edge: owner!, point: corner };
  return best && { edge: best, point: null };
}

/** mm que ocupa un píxel a la distancia de un punto. */
export function millimetres(scene: SceneApi, at: Vec3): number {
  const c = scene.camera(), h = scene.three.canvas.clientHeight || 1, eye = new Vector3(...(c.position as Vec3)), way = new Vector3(...(c.target as Vec3)).sub(eye);
  const deep = c.projection === "orthographic" ? way.length() : Math.max(new Vector3(...at).sub(eye).dot(way.normalize()), 1e-3);
  return (2 * deep * Math.tan(((c.fov ?? 35) * Math.PI) / 360)) / h;
}

/** Con Alt solo se miran caras. */
export function targetAt(scene: SceneApi, doc: Doc, x: number, y: number, facesOnly: boolean, ready: () => void): Target | null {
  let hit: PickHit | null = scene.pick(x, y);
  // Un poco fuera del contorno todavía cuenta como la arista del borde.
  for (const [dx, dy] of hit || facesOnly ? [] : [[5, 0], [-5, 0], [0, 5], [0, -5]] as const) if ((hit = scene.pick(x + dx, y + dy))) break;
  if (!hit) return null;
  const part = doc.parts[hit.part], object = scene.partObject(hit.part), geo = part && doc.geometries[part.geometry];
  if (!part || !object || !geo) return null;
  if (!facesOnly) {
    const list = edgesOf(part.geometry, ready);
    if (list) {
      const px = millimetres(scene, hit.point), local = object.worldToLocal(new Vector3(...hit.point)).toArray();
      const near = closest(list, local, NEAR.vertex * px, NEAR.edge * px);
      if (near?.point) return { ref: { part: hit.part, face: null, edge: null, point: near.point, use: "surface" }, kind: "point" };
      if (near) return { ref: { part: hit.part, face: null, edge: near.edge.id, point: null, use: "surface" }, kind: near.edge.kind };
    }
  }
  const face = hit.face && geo.faces.find((f) => f.id === hit.face);
  return face ? { ref: { part: hit.part, face: face.id, edge: null, point: null, use: "surface" }, kind: face.kind } : null;
}

/** Qué se puede tomar de cada cosa. */
export function usesOf(kind: string): Use[] {
  if (["cylinder", "cone", "torus", "circle"].includes(kind)) return ["surface", "axis", "center"];
  if (["plane", "sphere", "ellipse", "line"].includes(kind)) return ["surface", "center"];
  return ["surface"];
}

/** Lo que casi siempre se quiere entre dos cosas: de un agujero, su eje; de un círculo, su centro. */
export const usual = (kind: string): Use => (kind === "cylinder" || kind === "cone" ? "axis" : kind === "circle" || kind === "sphere" ? "center" : "surface");
