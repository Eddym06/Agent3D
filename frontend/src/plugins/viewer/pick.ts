/** Selección con el puntero: BVH por geometría, construido cuando hace falta o en ratos libres. */
import { type BufferGeometry, DoubleSide, FrontSide, type Intersection, Matrix4, type Mesh, type Plane, Ray, Vector3 } from "three";
import { MeshBVH } from "three-mesh-bvh";

const trees = new WeakMap<BufferGeometry, MeshBVH>();

/** `indirect` deja intacto el orden de los índices, del que dependen los rangos de cada cara. */
export function treeOf(geometry: BufferGeometry): MeshBVH {
  let tree = trees.get(geometry);
  if (!tree) trees.set(geometry, (tree = new MeshBVH(geometry, { indirect: true })));
  return tree;
}

/** Construye los árboles en huecos libres para que el primer clic no espere. */
export function warm(geometries: Iterable<BufferGeometry>): () => void {
  const queue = [...geometries].filter((g) => !trees.has(g));
  const idle = globalThis.requestIdleCallback ?? ((fn: (d: { timeRemaining(): number }) => void) => window.setTimeout(() => fn({ timeRemaining: () => 8 }), 30));
  let stopped = false;
  const step = (d: { timeRemaining(): number }) => {
    while (!stopped && queue.length && d.timeRemaining() > 3) treeOf(queue.pop()!);
    if (!stopped && queue.length) idle(step);
  };
  if (queue.length) idle(step);
  return () => { stopped = true; };
}

/** Primer impacto visible. Con sección, el rayo ignora la mitad oculta y puede dar en el interior de un sólido cortado. */
export function firstHit(meshes: Iterable<Mesh>, ray: Ray, section: Plane | null): { mesh: Mesh; hit: Intersection } | null {
  let near = 0, far = Infinity;
  if (section) {
    // section conserva el lado donde n·p + d >= 0
    const start = section.distanceToPoint(ray.origin), slope = section.normal.dot(ray.direction);
    const cross = Math.abs(slope) < 1e-9 ? Infinity : -start / slope;
    if (start < 0) { if (cross <= 0 || cross === Infinity) return null; near = cross; }
    else if (cross > 0) far = cross;
  }
  let best: { mesh: Mesh; hit: Intersection } | null = null;
  const local = new Ray(), inverse = new Matrix4(), point = new Vector3();
  for (const mesh of meshes) {
    local.copy(ray).applyMatrix4(inverse.copy(mesh.matrixWorld).invert());
    const geometry = mesh.geometry;
    if (!geometry.boundingBox) geometry.computeBoundingBox();
    if (!local.intersectBox(geometry.boundingBox!, point) || (point.distanceTo(local.origin) > far && !geometry.boundingBox!.containsPoint(local.origin))) continue;
    const hit = treeOf(geometry).raycastFirst(local, section ? DoubleSide : (mesh.userData.open ? DoubleSide : FrontSide), near, far);
    if (hit && hit.distance < far) { far = hit.distance; best = { mesh, hit }; }
  }
  if (best) best.hit.point.applyMatrix4(best.mesh.matrixWorld);
  return best;
}
