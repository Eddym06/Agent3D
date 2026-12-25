/** Geometría de madera: cajas con veta y superficies de tablones. */
import { BufferGeometry, Float32BufferAttribute, Vector3 } from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

/** Azar que se repite siempre igual. */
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

/** Tablones con los cantos matados y cada uno con su trozo de veta. */
export function planks(length: number, depth: number, thick: number): BufferGeometry {
  const next = random(41), rows: BufferGeometry[] = [], wide = 132, count = Math.round(depth / wide), w = depth / count, r = 1.3;
  for (let i = 0; i < count; i++) {
    const y0 = -depth / 2 + i * w + 0.35, y1 = y0 + w - 0.7, at: number[] = [], nor: number[] = [], uv: number[] = [], color: number[] = [], u = next(), v = next(), tone = 0.86 + next() * 0.2, warm = next() * 0.07;
    const quad = (a: [number, number], b: [number, number], n: [number, number]) => {
      for (const [x, [y, z]] of [[-1, a], [1, a], [1, b], [-1, a], [1, b], [-1, b]] as [number, [number, number]][]) {
        at.push((x * length) / 2, y, z); nor.push(0, ...n); uv.push(u + (x * length) / 2000, v + (y - y0 - z) / 1000);
        const k = tone * (z < -r * 0.9 && y > -depth / 2 + 2 ? 0.3 : 1);
        color.push(k, k * (1 - warm * 0.5), k * (1 - warm));
      }
    };
    const s = Math.SQRT1_2;
    quad([y0, -thick], [y0, -r], [-1, 0]); quad([y0, -r], [y0 + r, 0], [-s, s]); quad([y0 + r, 0], [y1 - r, 0], [0, 1]); quad([y1 - r, 0], [y1, -r], [s, s]);
    const g = new BufferGeometry();
    g.setAttribute("position", new Float32BufferAttribute(at, 3)); g.setAttribute("normal", new Float32BufferAttribute(nor, 3));
    g.setAttribute("uv", new Float32BufferAttribute(uv, 2)); g.setAttribute("color", new Float32BufferAttribute(color, 3));
    rows.push(g);
  }
  const all = mergeGeometries(rows);
  rows.forEach((g) => g.dispose());
  return all;
}
