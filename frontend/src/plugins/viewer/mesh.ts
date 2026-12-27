/** Lector del formato A3DM (ver backend/agent3d/core/geometry.py). */
import { BufferAttribute, BufferGeometry } from "three";

export type FaceRange = [id: string, start: number, count: number];
export interface PartMesh { surface: BufferGeometry; edges: BufferGeometry; faces: FaceRange[] }

export function decodeMesh(buffer: ArrayBuffer): PartMesh {
  const view = new DataView(buffer);
  if (buffer.byteLength < 12 || view.getUint32(0, false) !== 0x4133444d) throw new Error("Malla no válida");
  const size = view.getUint32(8, true);
  const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 12, size))) as { vertices: number; indices: number; edges: number; faces: FaceRange[] };
  let at = 12 + size;
  const floats = (n: number) => { const a = new Float32Array(buffer, at, n); at += n * 4; return a; };
  const positions = floats(head.vertices * 3);
  const normals = floats(head.vertices * 3);
  const indices = new Uint32Array(buffer, at, head.indices);
  at += head.indices * 4;
  const segments = floats(head.edges * 6);
  const surface = new BufferGeometry();
  surface.setAttribute("position", new BufferAttribute(positions, 3));
  surface.setAttribute("normal", new BufferAttribute(normals, 3));
  surface.setIndex(new BufferAttribute(indices, 1));
  const edges = new BufferGeometry();
  edges.setAttribute("position", new BufferAttribute(segments, 3));
  return { surface, edges, faces: head.faces };
}

/** Mallas que se pueden soltar: ni están en el documento ni las enseña ninguna pieza. La forma vieja sigue en pantalla hasta que llega la nueva. */
export function unusedMeshes(ready: Iterable<string>, geometries: Record<string, unknown>, shown: Iterable<{ geometry: string }>): string[] {
  const used = new Set([...shown].map((n) => n.geometry));
  return [...ready].filter((id) => !(id in geometries) && !used.has(id));
}

/** Cara a la que pertenece un triángulo (búsqueda binaria sobre los rangos). */
export function faceAt(faces: FaceRange[], triangle: number): string | null {
  const i = triangle * 3;
  let lo = 0, hi = faces.length - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    const [id, start, count] = faces[mid]!;
    if (i < start) hi = mid - 1;
    else if (i >= start + count) lo = mid + 1;
    else return id;
  }
  return null;
}
