/** La rosca de tornillos y tuercas. La pieza sigue siendo lisa para medir, chocar y exportar: esto es cómo se ve. */
import { BufferAttribute, BufferGeometry, Vector3 } from "three";
import type { Face } from "../../core/contract.gen";
import type { FaceRange, PartMesh } from "./mesh";

const SCREW = /\b(torn\w*|perno\w*|esp[aá]rrago\w*|varilla roscada|prisionero\w*|screw\w*|bolt\w*|stud\w*)/i, NUT = /\b(tuerca\w*|nuts?)\b/i;
/** Paso grueso de cada rosca métrica, mm. */
const PITCH: Record<string, number> = { "1.6": 0.35, "2": 0.4, "2.5": 0.45, "3": 0.5, "4": 0.7, "5": 0.8, "6": 1, "8": 1.25, "10": 1.5, "12": 1.75, "14": 2, "16": 2, "20": 2.5, "24": 3 };
const SIZES = Object.keys(PITCH).map(Number);
const AROUND = 28;

export interface Thread { face: string; size: number; pitch: number; inside: boolean }

/** Qué cara lleva la rosca y de qué medida es. null si no es un tornillo ni una tuerca. */
export function threadOf(name: string, faces: readonly Pick<Face, "id" | "kind" | "radius" | "area">[]): Thread | null {
  const inside = NUT.test(name) && !/^\s*torn/i.test(name);
  if (!inside && !SCREW.test(name)) return null;
  const said = Number(/\bM(\d+(?:[.,]\d+)?)/i.exec(name)?.[1]?.replace(",", "."));
  const round = faces.filter((f) => f.kind === "cylinder" && f.radius).map((f) => ({ id: f.id, r: f.radius!, long: f.area / (2 * Math.PI * f.radius!) }));
  // Sin medida en el nombre, la dice la caña: la cara redonda que coincide con una rosca métrica.
  const near = (r: number) => SIZES.find((s) => Math.abs(s / 2 - r) <= 0.04 * s);
  const fits = round.flatMap((f) => {
    const size = said || near(f.r);
    return size && PITCH[size] && f.r > 0.36 * size && f.r < 0.56 * size ? [{ ...f, size }] : [];
  }).sort((a, b) => b.long - a.long)[0];
  return fits ? { face: fits.id, size: fits.size, pitch: PITCH[fits.size]!, inside } : null;
}

/** Cambia la cara lisa por su hélice a derechas y deja el resto de la malla igual. */
export function threaded(mesh: PartMesh, thread: Thread, face: Pick<Face, "axis" | "axis_origin" | "radius">): BufferGeometry | null {
  const range = mesh.faces.find((f: FaceRange) => f[0] === thread.face), old = mesh.surface.getAttribute("position"), index = mesh.surface.getIndex();
  if (!range || !index || !face.axis || !face.axis_origin || !face.radius) return null;
  const axis = new Vector3(...face.axis).normalize(), origin = new Vector3(...face.axis_origin), v = new Vector3();
  let low = Infinity, high = -Infinity;
  for (let i = range[1]; i < range[1] + range[2]; i++) {
    const z = v.fromBufferAttribute(old, index.getX(i)).sub(origin).dot(axis);
    low = Math.min(low, z); high = Math.max(high, z);
  }
  const p = thread.pitch, long = high - low;
  if (!(long > p * 0.5)) return null;
  const side = Math.abs(axis.z) < 0.9 ? new Vector3(0, 0, 1) : new Vector3(1, 0, 0), x = side.cross(axis).normalize(), y = axis.clone().cross(x);
  const crest = thread.inside ? thread.size / 2 - 0.54 * p : thread.size / 2, root = thread.inside ? thread.size / 2 : thread.size / 2 - 0.61 * p, smooth = face.radius;
  // Perfil de una vuelta: cresta, flanco, fondo y flanco.
  const knots = [[0, crest], [0.125, crest], [0.44, root], [0.685, root], [1, crest]] as const;
  const radiusAt = (u: number) => { for (let i = 0; i < 4; i++) { const [a, ra] = knots[i]!, [b, rb] = knots[i + 1]!; if (u <= b) return ra + ((rb - ra) * (u - a)) / (b - a); } return crest; };
  const spots: number[] = [], tri: number[] = [], turns = Math.ceil(long / p) + 1;
  const put = (turn: number, u: number, k: number) => {
    const a = (k / AROUND) * Math.PI * 2, z = Math.min(Math.max((turn + u + k / AROUND) * p, 0), long);
    const phase = z / p - k / AROUND, end = Math.min(1, Math.min(z, long - z) / (p * 0.6));
    const r = smooth + (radiusAt(phase - Math.floor(phase)) - smooth) * end;
    v.copy(origin).addScaledVector(axis, low + z).addScaledVector(x, r * Math.cos(a)).addScaledVector(y, r * Math.sin(a));
    spots.push(v.x, v.y, v.z);
  };
  for (let turn = -1; turn < turns; turn++) for (let i = 0; i < 4; i++) {
    const at = spots.length / 3;
    if ((turn + knots[i + 1]![0] + 1) * p <= 0 || (turn + knots[i]![0]) * p >= long) continue;
    for (let k = 0; k <= AROUND; k++) { put(turn, knots[i]![0], k); put(turn, knots[i + 1]![0], k); }
    for (let k = 0; k < AROUND; k++) {
      const a = at + k * 2, b = a + 1, c = a + 2, d = a + 3;
      if (thread.inside) tri.push(a, b, c, b, d, c); else tri.push(a, c, b, b, c, d);
    }
  }
  const skin = new BufferGeometry();
  skin.setAttribute("position", new BufferAttribute(new Float32Array(spots), 3));
  skin.setIndex(tri);
  skin.computeVertexNormals();
  const n = old.count, out = new BufferGeometry(), keep: number[] = [];
  for (let i = 0; i < index.count; i++) if (i < range[1] || i >= range[1] + range[2]) keep.push(index.getX(i));
  const join = (a: ArrayLike<number>, b: ArrayLike<number>) => { const all = new Float32Array(a.length + b.length); all.set(a); all.set(b, a.length); return new BufferAttribute(all, 3); };
  out.setAttribute("position", join(old.array, skin.getAttribute("position").array));
  out.setAttribute("normal", join(mesh.surface.getAttribute("normal").array, skin.getAttribute("normal").array));
  out.setIndex([...keep, ...tri.map((i) => i + n)]);
  skin.dispose();
  return out;
}
