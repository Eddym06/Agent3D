/** Piezas comunes a todos los lugares de la demo: azar con semilla, veta de madera y acabados sencillos. */
import { type BufferGeometry, Float32BufferAttribute, MeshStandardMaterial, Vector3 } from "three";

export const random = (seed: number) => () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };

/** Textura de madera sobre una caja: la veta sigue el lado largo y las testas la enseñan apretada. */
export function grain(g: BufferGeometry, size: Vector3, seed: number, scale = 1 / 520): BufferGeometry {
  const flat = g.index ? g.toNonIndexed() : g, p = flat.getAttribute("position"), n = flat.getAttribute("normal"), uv = new Float32Array(p.count * 2), color = new Float32Array(p.count * 3), next = random(seed);
  const long = size.x >= size.y && size.x >= size.z ? 0 : size.y >= size.z ? 1 : 2, [a, b] = [0, 1, 2].filter((i) => i !== long) as [number, number], u0 = next(), v0 = next(), axis = new Vector3();
  // Las tres esquinas de un triángulo comparten cara: si no, la textura se estira en los cantos redondeados.
  for (let i = 0; i < p.count; i += 3) {
    axis.set(0, 0, 0);
    for (let k = 0; k < 3; k++) axis.add(new Vector3(n.getX(i + k), n.getY(i + k), n.getZ(i + k)));
    const w = [Math.abs(axis.x), Math.abs(axis.y), Math.abs(axis.z)], face = w.indexOf(Math.max(...w));
    for (let k = i; k < i + 3; k++) {
      const at = [p.getX(k), p.getY(k), p.getZ(k)], end = face === long;
      uv[k * 2] = u0 + (end ? at[b]! * scale * 0.22 : at[long]! * scale);
      uv[k * 2 + 1] = v0 + face * 0.37 + (end ? at[a]! * scale * 2.4 : at[face === a ? b : a]! * scale);
      color.fill(end ? 0.72 : 1, k * 3, k * 3 + 3);
    }
  }
  flat.setAttribute("uv", new Float32BufferAttribute(uv, 2));
  flat.setAttribute("color", new Float32BufferAttribute(color, 3));
  return flat;
}

export const LOOKS: Record<string, () => MeshStandardMaterial> = {
  steel: () => new MeshStandardMaterial({ color: "#c9ccd0", metalness: 1, roughness: 0.16 }),
  brass: () => new MeshStandardMaterial({ color: "#c99a4b", metalness: 1, roughness: 0.28 }),
  rubber: () => new MeshStandardMaterial({ color: "#26282a", roughness: 0.86 }),
  plastic: () => new MeshStandardMaterial({ color: "#8c3b2e", roughness: 0.42 }),
};
