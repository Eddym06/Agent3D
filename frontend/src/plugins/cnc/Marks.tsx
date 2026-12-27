/** Sin interfaz: los nombres grabados con láser, pegados a su pieza. */
import { useEffect } from "react";
import { DoubleSide, Matrix4, Mesh, MeshStandardMaterial, Path, Shape, ShapeGeometry, Vector3 } from "three";
import { getScene } from "../../core/scene";
import { useStore } from "../../core/store";

export interface Mark { id: string; part: string; geometry: string; text: string; right: [number, number, number]; up: [number, number, number]; origin: [number, number, number]; shapes: [number, number][][][] }
const area = (p: [number, number][]) => p.reduce((s, [x, y], i) => { const [u, v] = p[(i + 1) % p.length]!; return s + x * v - u * y; }, 0) / 2;

export function markMesh(m: Mark): Mesh {
  const faces = m.shapes.map((loops) => {
    const [outer, ...holes] = [...loops].sort((a, b) => Math.abs(area(b)) - Math.abs(area(a))), draw = <T extends Path>(to: T, q: [number, number][]) => { to.setFromPoints(q.map(([x, y]) => new Vector3(x, y, 0) as never)); return to; };
    const s = draw(new Shape(), outer!);
    s.holes.push(...holes.map((h) => draw(new Path(), h)));
    return s;
  });
  const mesh = new Mesh(new ShapeGeometry(faces), new MeshStandardMaterial({ color: "#1f2226", roughness: 0.85, metalness: 0.1, side: DoubleSide, polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -3 }));
  const x = new Vector3(...m.right), y = new Vector3(...m.up), z = new Vector3().crossVectors(x, y);
  mesh.applyMatrix4(new Matrix4().makeBasis(x, y, z).setPosition(new Vector3(...m.origin).addScaledVector(z, 0.02)));
  mesh.raycast = () => {}; // Se elige la pieza, no la letra
  mesh.name = `cnc.mark.${m.id}`;
  return mesh;
}

export function Marks() {
  const marks = useStore((s) => (s.document?.ext.cnc as { marks?: Mark[] } | undefined)?.marks), parts = useStore((s) => s.document?.parts);
  useEffect(() => {
    if (!marks?.length) return;
    const put = new Map<string, Mesh>(), drop = (m: Mesh) => { m.removeFromParent(); m.geometry.dispose(); (m.material as MeshStandardMaterial).dispose(); };
    // Una pieza puede tardar en cargarse o volver a crearse: se mira de nuevo hasta que todas estén.
    const place = () => {
      const scene = getScene();
      let missing = 0;
      for (const m of marks) {
        if (parts?.[m.part]?.geometry !== m.geometry) continue; // La pieza cambió de forma: ese grabado ya no vale
        const host = scene?.partObject(m.part), old = put.get(m.id);
        if (!host) { missing++; continue; }
        if (old?.parent === host) continue;
        if (old) drop(old);
        const mesh = markMesh(m);
        host.add(mesh); put.set(m.id, mesh); scene!.invalidate();
      }
      return missing;
    };
    place();
    let left = 40;
    const timer = setInterval(() => { place(); if (--left <= 0) clearInterval(timer); }, 500);
    return () => { clearInterval(timer); put.forEach(drop); getScene()?.invalidate(); };
  }, [marks, parts]);
  return null;
}
