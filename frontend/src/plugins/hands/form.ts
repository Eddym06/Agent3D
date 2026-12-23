/** Malla de la mano, generada con código: volúmenes redondeados unidos con suavidad y convertidos en superficie una sola vez.
 *
 * Sin modelos de terceros. Se calcula la primera vez que hace falta (unas décimas de segundo) y se comparte entre las dos manos.
 */
import { BufferAttribute, BufferGeometry, Matrix4, Vector3 } from "three";
import { boneOf, BONES, CHAINS, DIGITS, type Digit, FINGERS, pose, REST } from "./anatomy";

type V = [number, number, number];
/** Cono de extremos redondos entre a y b. */
interface Cone { a: V; b: V; ra: number; rb: number; ba: V; l2: number; rr: number; a2: number; il2: number; /** Esfera que lo contiene: descarta los que quedan lejos. */ mid: V; reach: number }

const cone = (a: V, b: V, ra: number, rb: number): Cone => {
  const ba: V = [b[0] - a[0], b[1] - a[1], b[2] - a[2]], l2 = ba[0] ** 2 + ba[1] ** 2 + ba[2] ** 2, rr = ra - rb;
  return { a, b, ra, rb, ba, l2, rr, a2: l2 - rr * rr, il2: 1 / Math.max(l2, 1e-9), mid: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2], reach: Math.sqrt(l2) / 2 + Math.max(ra, rb) };
};

/** Distancia con signo a un cono redondeado. */
function distance(c: Cone, x: number, y: number, z: number): number {
  const px = x - c.a[0], py = y - c.a[1], pz = z - c.a[2], [bx, by, bz] = c.ba;
  const t = px * bx + py * by + pz * bz, w = t - c.l2;
  const ex = px * c.l2 - bx * t, ey = py * c.l2 - by * t, ez = pz * c.l2 - bz * t, x2 = ex * ex + ey * ey + ez * ez;
  const y2 = t * t * c.l2, z2 = w * w * c.l2, k = Math.sign(c.rr) * c.rr * c.rr * x2;
  if (Math.sign(w) * c.a2 * z2 > k) return Math.sqrt(x2 + z2) * c.il2 - c.rb;
  if (Math.sign(t) * c.a2 * y2 < k) return Math.sqrt(x2 + y2) * c.il2 - c.ra;
  return (Math.sqrt(x2 * c.a2 * c.il2) + t * c.rr) * c.il2 - c.ra;
}

const blend = (a: number, b: number, k: number) => { const h = Math.max(k - Math.abs(a - b), 0) / k; return Math.min(a, b) - h * h * k * 0.25; };

const rest = pose(REST);
const at = (m: Matrix4, x: number, y: number, z: number) => new Vector3(x, y, z).applyMatrix4(m).toArray() as V;

/** Falanges, con la yema algo más llena por debajo. */
const digits = Object.fromEntries(DIGITS.map((d) => {
  const c = CHAINS[d], out: Cone[] = [];
  for (const i of [0, 1, 2] as const) {
    const m = rest[boneOf(d, i)]!, L = c.bones[i], tip = i === 2, r = c.radii[i]!, q = c.radii[i + 1]!;
    out.push(cone(at(m, 0, 0, 0), at(m, 0, tip ? L - q * 0.7 : L, tip ? 0.2 : 0), r * 0.97, q * (tip ? 0.98 : 0.97)));
    // Vientre de cada falange: entre pliegue y pliegue, el dedo se llena por la palma y por los lados.
    if (i || d !== "thumb") out.push(cone(at(m, 0, L * 0.3, -r * 0.2), at(m, 0, L * (tip ? 0.6 : 0.72), -q * (tip ? 0.26 : 0.2)), r * 0.93, q * (tip ? 1.03 : 0.95)));
  }
  return [d, out];
})) as Record<Digit, Cone[]>;

const palm: Cone[] = [
  // Metacarpianos.
  cone([-9, 14, 0], [-25, 88, -1.5], 13, 11.4), cone([-3, 14, 1], [-5, 91, -0.5], 13.6, 11.8),
  cone([5, 14, 0.5], [14, 86, -1.5], 13.4, 11.2), cone([11, 14, -1], [31, 75, -4], 12.6, 10.2),
  // Borde de la mano, bajo el meñique, y almohadilla bajo los dedos.
  cone([19, 16, -5.5], [31.5, 56, -7], 12, 11), cone([-22, 79, -6], [27, 71, -8], 9.5, 8.6),
];
const knuckles: Cone[] = FINGERS.map((f) => { const [x, y, z] = CHAINS[f].base; return cone([x, y - 8, z + 1.6], [x, y + 1, z + 1.4], 7.6, 8.4); });
/** Músculo del pulgar. */
const thenar = cone([-13, 20, -9], [-32, 48, -22], 15, 12.6);
const wrist: Cone[] = [cone([-11, -2, -2], [-13, -58, 0], 14, 17), cone([11, -2, -2], [13, -58, 0], 13.5, 17), cone([0, -2, -1.5], [0, -58, 0], 14, 17.5)];

const union = (list: Cone[], k: number, x: number, y: number, z: number) => {
  let d = 1e9;
  for (const c of list) {
    const far = d + k + c.reach, dx = x - c.mid[0], dy = y - c.mid[1], dz = z - c.mid[2];
    if (dx * dx + dy * dy + dz * dz < far * far) d = blend(d, distance(c, x, y, z), k);
  }
  return d;
};
const palmAt = (x: number, y: number, z: number) => {
  let d = union(palm, 9, x, y, z);
  d = blend(d, union(knuckles, 2, x, y, z), 6);
  return blend(d, union(wrist, 10, x, y, z), 14);
};

/** Distancia con signo a la mano entera en la postura de modelado. */
export function solid(x: number, y: number, z: number): number {
  let fingers = 1e9;
  for (const f of FINGERS) fingers = blend(fingers, union(digits[f], 5, x, y, z), 2.4);
  let d = blend(palmAt(x, y, z), fingers, 8);
  d = blend(d, distance(thenar, x, y, z), 13);
  return blend(d, union(digits.thumb, 5.5, x, y, z), 9);
}

const smooth = (lo: number, hi: number, x: number) => { const t = Math.min(Math.max((x - lo) / (hi - lo), 0), 1); return t * t * (3 - 2 * t); };

const axes = Object.fromEntries(DIGITS.map((d) => [d, [0, 1, 2].map((i) => {
  const m = rest[boneOf(d, i as 0 | 1 | 2)]!, joint = new Vector3().setFromMatrixPosition(m), along = new Vector3(0, 1, 0).transformDirection(m);
  const before = i ? new Vector3(0, 1, 0).transformDirection(rest[boneOf(d, (i - 1) as 0 | 1)]!) : d === "thumb" ? along : new Vector3(0, 1, 0);
  return { joint, normal: along.add(before).normalize() };
})])) as Record<Digit, { joint: Vector3; normal: Vector3 }[]>;
/** Cuánto se reparte la piel a cada lado de una articulación, mm. */
const SPREAD: [number, number][] = [[-9, 13], [-7, 7], [-5.5, 5.5]];

const p = new Vector3();
/** Cuánto sigue cada punto de la piel a cada hueso. */
function weights(x: number, y: number, z: number, out: Float64Array) {
  out.fill(0);
  p.set(x, y, z);
  const base = palmAt(x, y, z), near = DIGITS.map((d) => union(digits[d], 1, x, y, z));
  near[0] = Math.min(near[0]!, distance(thenar, x, y, z) + 1.5);
  const chain = (d: Digit, share: number) => {
    const a = axes[d];
    // En el pulgar la base se mueve entera: el reparto con la palma lo da la cercanía, no un plano.
    const s = a.map((j, i) => (d === "thumb" && i === 0 ? 1 : smooth(...SPREAD[i]!, p.clone().sub(j.joint).dot(j.normal))));
    out[0]! += share * (1 - s[0]!);
    out[boneOf(d, 0)]! += share * s[0]! * (1 - s[1]!);
    out[boneOf(d, 1)]! += share * s[0]! * s[1]! * (1 - s[2]!);
    out[boneOf(d, 2)]! += share * s[0]! * s[1]! * s[2]!;
  };
  const thumb = smooth(-9, 9, Math.min(base, ...near.slice(1)) - near[0]!);
  const pull = near.slice(1).map((d) => Math.exp(-d / 1.6)), sum = pull.reduce((a, b) => a + b, 0);
  if (thumb > 0) chain("thumb", thumb);
  FINGERS.forEach((f, i) => { if (thumb < 1 && sum > 0 && pull[i]! / sum > 0.004) chain(f, ((1 - thumb) * pull[i]!) / sum); });
  if (sum === 0) out[0]! += 1 - thumb;
}

/** Tamaño de la celda de muestreo, mm. */
const CELL = 1.5, BLOCK = 4;

export function buildHand(cell = CELL): BufferGeometry {
  const lo: V = [-88, -82, -82], size: V = [152, 274, 128];
  const n = size.map((s) => Math.ceil(s / cell / BLOCK) * BLOCK) as V, [nx, ny, nz] = [n[0] + 1, n[1] + 1, n[2] + 1];
  const field = new Float32Array(nx * ny * nz).fill(1e3), id = (i: number, j: number, k: number) => i + nx * (j + ny * k);
  const reach = (BLOCK * cell * Math.sqrt(3)) / 2 + 3, active: V[] = [];
  for (let k = 0; k < n[2]; k += BLOCK) for (let j = 0; j < n[1]; j += BLOCK) for (let i = 0; i < n[0]; i += BLOCK) {
    const c = BLOCK / 2;
    if (Math.abs(solid(lo[0] + (i + c) * cell, lo[1] + (j + c) * cell, lo[2] + (k + c) * cell)) < reach) active.push([i, j, k]);
  }
  for (const [i0, j0, k0] of active) for (let k = k0; k <= k0 + BLOCK; k++) for (let j = j0; j <= j0 + BLOCK; j++) for (let i = i0; i <= i0 + BLOCK; i++) {
    const q = id(i, j, k);
    if (field[q] === 1e3) field[q] = solid(lo[0] + i * cell, lo[1] + j * cell, lo[2] + k * cell);
  }
  // Redes de superficie: un vértice por celda cortada, y una cara por arista de la rejilla que cambia de signo.
  const vertex = new Map<number, number>(), points: number[] = [], index: number[] = [], corner = new Float64Array(8);
  for (const [i0, j0, k0] of active) for (let k = k0; k < k0 + BLOCK; k++) for (let j = j0; j < j0 + BLOCK; j++) for (let i = i0; i < i0 + BLOCK; i++) {
    let mask = 0;
    for (let c = 0; c < 8; c++) { corner[c] = field[id(i + (c & 1), j + ((c >> 1) & 1), k + (c >> 2))]!; if (corner[c]! < 0) mask |= 1 << c; }
    if (mask === 0 || mask === 255) continue;
    let x = 0, y = 0, z = 0, m = 0;
    for (let c = 0; c < 8; c++) for (const b of [1, 2, 4]) {
      if (c & b) continue;
      const u = corner[c]!, v = corner[c | b]!;
      if (u < 0 === v < 0) continue;
      const t = u / (u - v);
      x += (c & 1) + (b === 1 ? t : 0); y += ((c >> 1) & 1) + (b === 2 ? t : 0); z += (c >> 2) + (b === 4 ? t : 0); m++;
    }
    vertex.set(id(i, j, k), points.length / 3);
    points.push(lo[0] + (i + x / m) * cell, lo[1] + (j + y / m) * cell, lo[2] + (k + z / m) * cell);
  }
  const steps = [1, nx, nx * ny];
  for (const q of vertex.keys()) for (let a = 0; a < 3; a++) {
    const u = field[q]!, v = field[q + steps[a]!]!;
    if (u < 0 === v < 0) continue;
    const b = steps[(a + 1) % 3]!, c = steps[(a + 2) % 3]!;
    const quad = [vertex.get(q), vertex.get(q - b), vertex.get(q - b - c), vertex.get(q - c)];
    if (quad.some((w) => w === undefined)) continue;
    const [w0, w1, w2, w3] = quad as number[];
    if (u < 0) index.push(w0!, w1!, w2!, w0!, w2!, w3!); else index.push(w0!, w2!, w1!, w0!, w3!, w2!);
  }
  const count = points.length / 3, position = new Float32Array(points), normal = new Float32Array(points.length);
  const joints = new Uint8Array(count * 4), share = new Float32Array(count * 4), nail = new Float32Array(count * 4), fold = new Float32Array(count * 4), w = new Float64Array(BONES);
  const tips = DIGITS.map((d) => rest[boneOf(d, 2)]!.clone().invert()), local = rest.map((m) => m.clone().invert()), e = 0.6;
  for (let i = 0; i < count; i++) {
    let [x, y, z] = [position[i * 3]!, position[i * 3 + 1]!, position[i * 3 + 2]!];
    const a = solid(x + e, y - e, z - e), b = solid(x - e, y - e, z + e), c = solid(x - e, y + e, z - e), d = solid(x + e, y + e, z + e);
    let gx = a - b - c + d, gy = c + d - a - b, gz = b + d - a - c;
    const l = Math.hypot(gx, gy, gz) || 1, off = solid(x, y, z);
    gx /= l; gy /= l; gz /= l;
    // Un paso hasta la superficie quita el escalonado de la rejilla.
    x -= gx * off; y -= gy * off; z -= gz * off;
    position.set([x, y, z], i * 3);
    normal.set([gx, gy, gz], i * 3);
    weights(x, y, z, w);
    const order = [...w.keys()].sort((a, b) => w[b]! - w[a]!).slice(0, 4), total = order.reduce((s, b) => s + w[b]!, 0) || 1;
    order.forEach((b, j) => { joints[i * 4 + j] = b; share[i * 4 + j] = w[b]! / total; });
    // Dónde cae cada punto del dedo respecto a sus dos articulaciones y a su contorno: de ahí salen los pliegues de la piel.
    const bone = order[0]!, digit = bone > 0 ? DIGITS[Math.floor((bone - 1) / 3)]! : null, segment = (bone - 1) % 3, v = new Vector3(x, y, z);
    if (digit) {
      const [, near, far] = axes[digit] as [unknown, (typeof axes)["index"][0], (typeof axes)["index"][0]], r = CHAINS[digit].radii[segment]!, q = v.clone().applyMatrix4(local[bone]!);
      fold.set([v.clone().sub(near!.joint).dot(near!.normal), v.clone().sub(far!.joint).dot(far!.normal), q.z / r, q.x / r], i * 4);
    } else fold.set([-99, -99, 0, 0], i * 4); // Muy atrás: al interpolar hacia el dedo no se cruza ninguna articulación.
    // Coordenadas dentro de la última falange: con ellas el material dibuja la uña con el borde nítido.
    const who = DIGITS.findIndex((d) => boneOf(d, 2) === order[0]);
    if (who >= 0) {
      const { bones, radii } = CHAINS[DIGITS[who]!];
      v.applyMatrix4(tips[who]!);
      nail.set([v.x / radii[3], (v.y - bones[2] * 0.73) / radii[3], v.z / radii[3], 1], i * 4);
    }
  }
  const g = new BufferGeometry();
  g.setAttribute("position", new BufferAttribute(position, 3));
  g.setAttribute("normal", new BufferAttribute(normal, 3));
  g.setAttribute("skinIndex", new BufferAttribute(joints, 4));
  g.setAttribute("skinWeight", new BufferAttribute(share, 4));
  g.setAttribute("nail", new BufferAttribute(nail, 4));
  g.setAttribute("fold", new BufferAttribute(fold, 4));
  g.setIndex(new BufferAttribute(new Uint32Array(index), 1));
  return g;
}

let shared: BufferGeometry | null = null;
export const handGeometry = () => (shared ??= buildHand());
