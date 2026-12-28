/** Las herramientas, dibujadas con código a partir de sus medidas. Punta en el origen, +Z hacia fuera de la pieza, mm. Formas propias y genéricas. */
import {
  BoxGeometry, BufferGeometry, CatmullRomCurve3, CylinderGeometry, ExtrudeGeometry, Float32BufferAttribute, Group, LatheGeometry, type Material, Matrix4, Mesh, MeshStandardMaterial, Path, type Object3D,
  Shape, SphereGeometry, TorusGeometry, TubeGeometry, Vector2, Vector3,
} from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Handle, Tool } from "./types";

const finish = (color: string, roughness: number, metalness = 0) => new MeshStandardMaterial({ color, roughness, metalness });
/** Acabados compartidos por todas. El azul y el naranja de la interfaz no se usan: ya significan persona e IA. */
export const FINISH = {
  chrome: finish("#c9ced2", 0.2, 1), steel: finish("#9aa1a6", 0.38, 1), dark: finish("#4a5055", 0.42, 1), black: finish("#26292c", 0.5, 0.75), brass: finish("#b08d4a", 0.35, 1),
  grip: finish("#2b3034", 0.86), soft: finish("#3a4146", 0.78), shell: finish("#5f6b57", 0.52), mustard: finish("#b98f2e", 0.55), red: finish("#8f2f2b", 0.5), rubber: finish("#1f2224", 0.94), pale: finish("#d8d9d2", 0.6), wood: finish("#b58a56", 0.62), ink: finish("#15181a", 0.7),
};
type Finish = keyof typeof FINISH;

/** Sólido de revolución alrededor de Z. `points`: [radio, altura]. Los pares muy juntos dan una arista viva. */
function lathe(points: [number, number][], sides = 48): BufferGeometry {
  return new LatheGeometry(points.map(([r, z]) => new Vector2(Math.max(r, 0), z)), sides).rotateX(Math.PI / 2);
}
/** Perfil suave que pasa por los puntos. */
const curve = (points: [number, number][], n = 28): [number, number][] => new CatmullRomCurve3(points.map(([r, z]) => new Vector3(r, z, 0)), false, "centripetal").getPoints(n).map((p) => [p.x, p.y]);
function rod(r: number, a: number, b: number, bevel = 0.4, sides = 40) { return lathe([[0, a], [r - bevel, a], [r - bevel * 0.05, a + bevel * 0.95], [r, a + bevel], [r, b - bevel], [r - bevel * 0.05, b - bevel * 0.95], [r - bevel, b], [0, b]], sides); }

/** Mango de sección lobulada: seis canales para los dedos, que se apagan en los extremos. */
function fluted(points: [number, number][], deep: number, flutes = 6): BufferGeometry {
  const g = lathe(curve(points, 30), 72), p = g.getAttribute("position"), lo = points[0]![1], hi = points.at(-1)![1];
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i), r = Math.hypot(x, y), u = (p.getZ(i) - lo) / (hi - lo);
    if (r < 1e-3) continue;
    const cut = deep * Math.min(1, Math.max(0, (u - 0.16) * 5)) * Math.min(1, Math.max(0, (0.9 - u) * 6)) * (0.5 + 0.5 * Math.cos(Math.atan2(y, x) * flutes)) ** 1.6, k = (r - cut) / r;
    p.setXY(i, x * k, y * k);
  }
  g.computeVertexNormals();
  return g;
}

/** Pieza plana con cantos redondeados, tumbada en XY y centrada en `z`. */
function plate(shape: Shape, thick: number, z: number, bevel = 0.8): BufferGeometry {
  return new ExtrudeGeometry(shape, { depth: thick - bevel * 2, bevelEnabled: true, bevelThickness: bevel, bevelSize: bevel, bevelOffset: -bevel, bevelSegments: 2, curveSegments: 14 }).translate(0, 0, z - thick / 2 + bevel);
}
/** Marca pequeña (rayas de escala, rejillas): una caja basta. */
const mark = (w: number, h: number, thick: number, x = 0, y = 0) => new BoxGeometry(w, h, thick).translate(x, y, 0);
const polygon = (n: number, across: number, turn = 0) => { const r = across / 2 / Math.cos(Math.PI / n); return Array.from({ length: n }, (_, i) => new Vector2(r * Math.cos(turn + ((i + 0.5) * 2 * Math.PI) / n), r * Math.sin(turn + ((i + 0.5) * 2 * Math.PI) / n))); };
const prism = (n: number, across: number, a: number, b: number, turn = 0, bevel = 0.3) => plate(new Shape(polygon(n, across, turn)), b - a, (a + b) / 2, bevel);
/** Rectángulo de esquinas redondas. */
function slab(w: number, h: number, r: number, cx = 0, cy = 0): Shape {
  const s = new Shape(), x = cx - w / 2, y = cy - h / 2;
  s.moveTo(x + r, y).lineTo(x + w - r, y).absarc(x + w - r, y + r, r, -Math.PI / 2, 0, false).lineTo(x + w, y + h - r).absarc(x + w - r, y + h - r, r, 0, Math.PI / 2, false).lineTo(x + r, y + h).absarc(x + r, y + h - r, r, Math.PI / 2, Math.PI, false).lineTo(x, y + r).absarc(x + r, y + r, r, Math.PI, Math.PI * 1.5, false);
  return s;
}
/** Sección ovalada que recorre una curva: mangos de alicates, empuñaduras. `size` da ancho y alto a lo largo (0–1). */
function sweep(points: Vector3[], size: (u: number) => [number, number], side: Vector3, n = 40, sides = 24, power = 2.6): BufferGeometry {
  const path = new CatmullRomCurve3(points, false, "centripetal"), at: number[] = [], index: number[] = [];
  const ring = (c: Vector3, t: Vector3, w: number, h: number) => {
    const b = side.clone().addScaledVector(t, -side.dot(t)).normalize(), a = b.clone().cross(t);
    for (let j = 0; j < sides; j++) { const f = (j / sides) * Math.PI * 2, cx = Math.cos(f), cy = Math.sin(f), k = (Math.abs(cx) ** power + Math.abs(cy) ** power) ** (-1 / power); at.push(...c.clone().addScaledVector(b, cx * k * w).addScaledVector(a, cy * k * h).toArray()); }
  };
  const caps = 6;
  for (let i = -caps; i <= n + caps; i++) {
    // Los extremos se cierran en media bola.
    const u = Math.min(Math.max(i / n, 0), 1), over = i < 0 ? -i / caps : i > n ? (i - n) / caps : 0, k = Math.cos((over * Math.PI) / 2), [w, h] = size(u), t = path.getTangentAt(u);
    ring(path.getPointAt(u).addScaledVector(t, Math.sign(i - n / 2) * Math.sin((over * Math.PI) / 2) * Math.min(w, h)), t, Math.max(w * k, 0.01), Math.max(h * k, 0.01));
  }
  const rows = n + caps * 2;
  for (let i = 0; i < rows; i++) for (let j = 0; j < sides; j++) { const a = i * sides + j, b = i * sides + ((j + 1) % sides), c = a + sides, d = b + sides; index.push(a, b, c, b, d, c); }
  const g = new BufferGeometry();
  g.setAttribute("position", new Float32BufferAttribute(at, 3));
  g.setIndex(index);
  // Según hacia dónde vaya la curva, las caras pueden salir del revés.
  let volume = 0;
  const v = [new Vector3(), new Vector3(), new Vector3()] as const, p = g.getAttribute("position");
  for (let i = 0; i < index.length; i += 3) { v.forEach((x, k) => x.fromBufferAttribute(p, index[i + k]!)); volume += v[0].dot(v[1].cross(v[2])); }
  if (volume < 0) { for (let i = 0; i < index.length; i += 3) [index[i], index[i + 1]] = [index[i + 1]!, index[i]!]; g.setIndex(index); }
  g.computeVertexNormals();
  return g;
}
const wire = (points: Vector3[], r: number, n = 48, sides = 14) => new TubeGeometry(new CatmullRomCurve3(points, false, "centripetal"), n, r, sides);
const move = (g: BufferGeometry, x: number, y: number, z: number) => g.translate(x, y, z);

export interface ToolModel {
  group: Group;
  handle: Handle | null;
  /** `spin`: radianes de lo que gira sobre Z; `open`: mm entre las puntas de pinzas, alicates o calibre. */
  set(pose: { spin?: number; open?: number }): void;
  dispose(): void;
}

class Build {
  readonly group = new Group();
  private bags = new Map<Object3D, Map<Finish, BufferGeometry[]>>();
  part(parent: Object3D = this.group) { const g = new Group(); parent.add(g); return g; }
  add(f: Finish, g: BufferGeometry, to: Object3D = this.group) {
    const bag = this.bags.get(to) ?? this.bags.set(to, new Map()).get(to)!;
    (bag.get(f) ?? bag.set(f, []).get(f)!).push(g);
  }
  /** Una sola malla por acabado y parte móvil. */
  close() {
    for (const [to, bag] of this.bags) for (const [f, list] of bag) {
      const plain = list.map((g) => { const x = g.index ? g.toNonIndexed() : g; for (const k of Object.keys(x.attributes)) if (k !== "position" && k !== "normal") x.deleteAttribute(k); return x; });
      const mesh = new Mesh(mergeGeometries(plain)!, FINISH[f] as Material);
      mesh.castShadow = mesh.receiveShadow = true;
      to.add(mesh);
      for (const g of [...list, ...plain]) if (g !== mesh.geometry) g.dispose();
    }
    this.bags.clear();
  }
}

// --- Puntas de destornillador ----------------------------------------------------------------

/** Cruz que se afila hacia la punta. */
function cross(b: Build, to: Object3D, r: number, from: number) {
  b.add("dark", lathe([[0, 0], [r * 0.26, 0], [r * 0.5, r * 0.55], [r * 0.62, r * 1.2], [r * 0.62, from]], 24), to);
  for (let i = 0; i < 4; i++) {
    const s = new Shape();
    s.moveTo(0, 0).lineTo(r * 0.3, 0).lineTo(r, r * 1.35).lineTo(r, from - r * 0.5).lineTo(r * 0.55, from).lineTo(0, from);
    const fin = new ExtrudeGeometry(s, { depth: r * 0.34, bevelEnabled: true, bevelSize: 0.08, bevelThickness: 0.08, bevelSegments: 1 }).translate(0, 0, -r * 0.17).rotateX(Math.PI / 2).rotateZ((i * Math.PI) / 2);
    b.add("dark", fin, to);
  }
}
function lobes(across: number, a: number, h: number): BufferGeometry {
  const s = new Shape(), n = 72;
  for (let i = 0; i <= n; i++) { const f = (i / n) * Math.PI * 2, r = (across / 2) * (0.875 + 0.125 * Math.cos(6 * f)); if (i) s.lineTo(r * Math.cos(f), r * Math.sin(f)); else s.moveTo(r, 0); }
  return plate(s, h, a + h / 2, 0.2);
}
const TORX: Record<string, number> = { T6: 1.7, T8: 2.3, T10: 2.7, T15: 3.3, T20: 3.9, T25: 4.4, T30: 5.5, T40: 6.6, T45: 7.8, T50: 8.8, T55: 11.2 }, CROSS: Record<string, number> = { PH0: 1.5, PH1: 2.4, PH2: 3, PH3: 4 };

function bit(b: Build, to: Object3D, size: string, shank: number, up: number) {
  if (size.startsWith("PH")) { cross(b, to, CROSS[size] ?? 3, 9); b.add("steel", rod(shank, 8, up, 0.3), to); }
  else if (size.startsWith("T")) { const w = TORX[size] ?? 3.9; b.add("dark", lobes(w, 0, 9), to); b.add("steel", lathe([[0, 8], [w * 0.45, 8], [shank, 13], [shank, up], [0, up]]), to); }
  else if (size.startsWith("H")) { const w = Number(size.slice(1)); b.add("dark", prism(6, w, 0, 12), to); b.add("steel", rod(shank, 11, up, 0.3), to); }
  else if (size.endsWith("mm")) { // Broca: dos canales en hélice.
    const r = parseFloat(size) / 2, n = 60, s: Vector3[][] = [[], []];
    for (let i = 0; i <= n; i++) for (const k of [0, 1]) { const f = (i / n) * Math.PI * 5 + k * Math.PI, z = r * 0.9 + (i / n) * (up - 16); s[k]!.push(new Vector3(Math.cos(f) * r * 0.5, Math.sin(f) * r * 0.5, z)); }
    for (const x of s) b.add("dark", wire(x, r * 0.5, 120, 8), to);
    b.add("dark", lathe([[0, 0], [r * 0.95, r * 0.9], [r * 0.5, r * 1.1], [r * 0.5, up - 16]], 20), to); b.add("steel", rod(r, up - 18, up, 0.2), to);
  } else { // Hoja plana
    const w = Number(size), s = new Shape();
    s.moveTo(-w / 2, 0).lineTo(w / 2, 0).lineTo(w / 2, 5).lineTo(shank * 0.95, 14).lineTo(-shank * 0.95, 14).lineTo(-w / 2, 5);
    const g = new ExtrudeGeometry(s, { depth: 1, bevelEnabled: false, steps: 1 }).translate(0, 0, -0.5).rotateX(Math.PI / 2), p = g.getAttribute("position");
    for (let i = 0; i < p.count; i++) p.setY(i, p.getY(i) * (0.9 + (p.getZ(i) / 14) * shank * 1.5));
    g.computeVertexNormals();
    b.add("dark", g, to); b.add("steel", rod(shank, 13, up, 0.3), to);
  }
}

function screwdriver(b: Build, size: string) {
  bit(b, b.group, size, size === "PH0" || size === "3" || size === "T8" ? 2 : size === "8" || size === "PH3" ? 4 : 3, 103);
  // Virola, cuello, mango lobulado de dos materiales y tapa giratoria.
  b.add("mustard", lathe([[0, 97], [5.4, 97], [6.6, 98.2], [8.2, 103], [8.6, 108], [0, 108]]));
  b.add("grip", fluted([[8.8, 106], [10.4, 111], [10, 117], [12, 126], [15, 142], [16, 160], [15.4, 178], [13.4, 190]], 2.3));
  b.add("mustard", lathe([[0, 188], [13.2, 188], [13.9, 189.4], [13.9, 192], [12.9, 193]]));
  b.add("soft", lathe([[12.7, 192.6], ...curve([[13, 193], [12.8, 198], [10.4, 202.8], [5.5, 204.8], [0, 205]], 18)]));
}

// --- Llaves ---------------------------------------------------------------------------------

/** Seis lóbulos redondos. */
const lobed = (d: number) => Array.from({ length: 36 }, (_, i) => { const a = (i * Math.PI) / 18, r = (d / 2) * (0.86 + 0.14 * Math.cos(6 * a)); return new Vector2(r * Math.cos(a), r * Math.sin(a)); });
const ALLEN: Record<string, [number, number]> = { "0.9": [33, 11], "1.3": [40, 13], "1.5": [45, 14], "2": [50, 16], "2.5": [56, 18], "3": [63, 20], "4": [70, 25], "5": [80, 28], "6": [90, 32], "8": [100, 36], "10": [112, 40] };
/** Llave en ele, de hexágono o de seis lóbulos. */
function hexKey(b: Build, size: string): Handle {
  const star = TORX[size], w = star ?? Number(size), [long, short] = ALLEN[size] ?? [Math.min(38 + 8 * w, 120), 12 + 3 * w], bend = w * 1.25, z = short - w / 2, pts: Vector3[] = [new Vector3(0, 0, 0), new Vector3(0, 0, z - bend)];
  for (let i = 1; i <= 10; i++) { const f = (i / 10) * (Math.PI / 2); pts.push(new Vector3(0, bend * (1 - Math.cos(f)), z - bend + bend * Math.sin(f))); }
  pts.push(new Vector3(0, long, z));
  // Barra hexagonal que sigue el codo: sección constante, caras planas.
  const ring = star ? lobed(w) : polygon(6, w), sides = ring.length, at: number[] = [], quad = (a: Vector3, c: Vector3, d: Vector3, e: Vector3) => at.push(...[a, c, d, c, e, d].flatMap((v) => v.toArray()));
  const rows = pts.map((p, i) => { const t = (pts[i + 1] ?? p).clone().sub(pts[i - 1] ?? p).normalize(), up = new Vector3(0, t.z, -t.y); return ring.map((r) => p.clone().addScaledVector(new Vector3(1, 0, 0), r.x).addScaledVector(up, r.y)); });
  for (let i = 0; i + 1 < rows.length; i++) for (let j = 0; j < sides; j++) quad(rows[i]![j]!, rows[i]![(j + 1) % sides]!, rows[i + 1]![j]!, rows[i + 1]![(j + 1) % sides]!);
  for (const [row, flip] of [[rows[0]!, true], [rows.at(-1)!, false]] as const) for (let j = 1; j < sides - 1; j++) { const f = [row[0]!, row[j]!, row[j + 1]!]; at.push(...(flip ? [f[0]!, f[2]!, f[1]!] : f).flatMap((v) => v.toArray())); }
  const g = new BufferGeometry();
  g.setAttribute("position", new Float32BufferAttribute(at, 3));
  g.computeVertexNormals();
  b.add("black", g);
  return { from: [0, long * 0.425, z], to: [0, long * 0.975, z], radius: w * 0.58 };
}

const WRENCH: Record<string, number> = { "5.5": 100, "7": 110, "8": 120, "10": 140, "13": 170, "17": 210, "19": 230 };
function combination(b: Build, size: string): Handle {
  const w = Number(size), long = WRENCH[size] ?? Math.max(80, w * 10 + 45), k = w / 13, r = w * 0.79, far = long - r, z = 5 * k + 1.5;
  // Boca de estrella en el origen, inclinada; caña; boca abierta a 15°.
  const ring = new Shape();
  ring.absarc(0, 0, r, 0, Math.PI * 2, false);
  const hole = new Path(), n = 12;
  for (let i = 0; i <= n * 2; i++) { const f = (i / (n * 2)) * Math.PI * 2, q = (i % 2 ? w * 0.52 : w * 0.585); if (i) hole.lineTo(q * Math.cos(f), q * Math.sin(f)); else hole.moveTo(q, 0); }
  ring.holes.push(hole);
  b.add("chrome", plate(ring, 8.6 * k, 0, 1).translate(0, 0, 2 * k));
  const body = new Shape(), a = r * 0.86, c = far - r * 0.9, n1 = 4.6 * k, n2 = 5.6 * k;
  body.moveTo(-n1 - 1.5, a).bezierCurveTo(-n1, a + 14 * k, -n1, a + 20 * k, -n1, (a + c) / 2).bezierCurveTo(-n1, c - 22 * k, -n2, c - 12 * k, -n2 - 3 * k, c + 2).lineTo(n2 + 3 * k, c + 2).bezierCurveTo(n2, c - 12 * k, n1, c - 22 * k, n1, (a + c) / 2).bezierCurveTo(n1, a + 20 * k, n1, a + 14 * k, n1 + 1.5, a);
  b.add("chrome", plate(body, 5.6 * k, z, 1.6 * k));
  const inlay = plate(slab(4.4 * k, (c - a) * 0.52, 2.1 * k, 0, (a + c) / 2), 0.5, z + 2.75 * k, 0.12);
  b.add("dark", inlay);
  const jaw = new Shape(), h = w / 2, m = r * 1.18, tilt = (15 * Math.PI) / 180;
  jaw.moveTo(-h, m * 1.02).lineTo(-h, -h * 0.15).bezierCurveTo(-h, -h * 1.05, h, -h * 1.05, h, -h * 0.15).lineTo(h, m * 1.02).bezierCurveTo(h + 2 * k, m * 1.1, m * 0.94, m * 0.8, m, m * 0.3).bezierCurveTo(m * 1.06, -m * 0.55, m * 0.6, -m, 0, -m).bezierCurveTo(-m * 0.6, -m, -m * 1.06, -m * 0.55, -m, m * 0.3).bezierCurveTo(-m * 0.94, m * 0.8, -h - 2 * k, m * 1.1, -h, m * 1.02);
  b.add("chrome", plate(jaw, 6.8 * k, 0, 1).rotateZ(tilt).translate(0, far, z));
  return { from: [0, long * 0.285, z], to: [0, long * 0.775, z], radius: 6 * k };
}

function adjustable(b: Build, size: string): Handle {
  const w = Number(size) || 19, z = 7;
  const head = new Shape(), h = w / 2;
  head.moveTo(-h, 13).lineTo(-h, -13).bezierCurveTo(-h - 3, -17, -h - 9, -17, -h - 12, -12).bezierCurveTo(-h - 16, 4, -26, 22, -13, 40).lineTo(-9, 52).lineTo(9, 52).lineTo(15, 40).bezierCurveTo(22, 34, 24, 26, 24, 17).lineTo(24, 13);
  b.add("chrome", plate(head, 14, z, 1.6));
  const jaw = new Shape();
  jaw.moveTo(h, 15).lineTo(h, -12).bezierCurveTo(h + 2, -16, h + 8, -15, h + 10, -9).lineTo(h + 12.5, 8).lineTo(h + 12.5, 15);
  b.add("steel", plate(jaw, 11, z, 1.2)); b.add("steel", plate(slab(w * 0.7 + 14, 7, 1.4, h - 1, 16.5), 9, z, 0.7));
  // Tornillo de ajuste moleteado, a la vista en su ventana.
  b.add("dark", plate(slab(15, 14.5, 1.6, 6, 28), 14.3, z, 0.4));
  const worm = lathe(Array.from({ length: 34 }, (_, i): [number, number] => [i === 0 || i === 33 ? 0 : 5.6 + (i % 4 < 2 ? 0.9 : -0.3), (i / 33) * 13 - 6.5]), 28).rotateY(Math.PI / 2);
  b.add("steel", move(worm, 6, 28, z));
  const shaft = new Shape();
  shaft.moveTo(-9.5, 48).bezierCurveTo(-7, 70, -8, 90, -9.5, 140).bezierCurveTo(-11, 178, -12.5, 186, -10, 194).absarc(0, 192, 10.5, Math.PI * 0.95, Math.PI * 0.05, true).bezierCurveTo(12.5, 186, 11, 178, 9.5, 140).bezierCurveTo(8, 90, 7, 70, 9.5, 48);
  const eye = new Path(); eye.absarc(0, 190, 4.4, 0, Math.PI * 2, true); shaft.holes.push(eye);
  b.add("chrome", plate(shaft, 10, z, 2.4));
  b.add("grip", plate(slab(20.5, 96, 9, 0, 128), 13.5, z, 4.2));
  return { from: [0, 82, z], to: [0, 172, z], radius: 8.5 };
}

function socket(b: Build, size: string, to: number) {
  const w = Number(size), r = w * 0.7, wide = Math.max(r, 8.5), s = new Shape(), hole = new Path();
  s.absarc(0, 0, r, 0, Math.PI * 2, false);
  for (let i = 0; i <= 24; i++) { const f = (i / 24) * Math.PI * 2, q = i % 2 ? w * 0.515 : w * 0.585; if (i) hole.lineTo(q * Math.cos(f), q * Math.sin(f)); else hole.moveTo(q, 0); }
  s.holes.push(hole);
  b.add("chrome", plate(s, 11, 4, 0.7)); // Baja un poco: el vaso abraza la cabeza.
  b.add("chrome", lathe([[0, 8], [r, 8], [r, 12.5], [wide, 16], [wide, to - 7.4], [wide - 0.7, to - 7], [wide - 0.7, to - 5.6], [wide, to - 5.2], [wide, to - 0.8], [wide - 0.8, to], [0, to]]));
}
function ratchet(b: Build, size: string): Handle {
  socket(b, size, 27);
  const z = 45;
  b.add("steel", prism(4, 9.5, 24, 36, 0, 0.5));
  b.add("chrome", lathe([[0, 33], [13, 33], [16.4, 35], [17.4, 38], [17.4, 51], [16.4, 54], [13.5, 55.6], [0, 55.6]], 64)); b.add("dark", lathe([[0, 55.4], [11, 55.4], [11, 56.6], [10, 57.4], [0, 57.4]]));
  b.add("black", plate(slab(5, 15, 2.4, 0, 3), 4, 58.6, 1)); // Palanca de cambio de sentido
  b.add("chrome", sweep([new Vector3(0, 10, z), new Vector3(0, 28, z), new Vector3(0, 52, z), new Vector3(0, 86, z)], (u) => [9.5 - 3.4 * Math.min(1, u * 2.4), 8 - 1.8 * Math.min(1, u * 2.4)], new Vector3(1, 0, 0)));
  b.add("grip", sweep([new Vector3(0, 82, z), new Vector3(0, 110, z), new Vector3(0, 145, z), new Vector3(0, 185, z)], (u) => [10.6 + 2.6 * Math.sin(Math.PI * Math.min(1, u * 1.15)) ** 1.2, 9.8 + 2.2 * Math.sin(Math.PI * Math.min(1, u * 1.15)) ** 1.2], new Vector3(1, 0, 0)));
  for (const y of [84, 178]) b.add("mustard", new TorusGeometry(y < 100 ? 10.6 : 11.4, 1.5, 12, 40).rotateX(Math.PI / 2).translate(0, y, z));
  return { from: [0, 88, z], to: [0, 178, z], radius: 12.5 };
}
function torque(b: Build, size: string): Handle {
  socket(b, size, 29);
  const z = 47, along = (g: BufferGeometry) => g.rotateX(-Math.PI / 2).translate(0, 0, z);
  b.add("steel", prism(4, 9.5, 26, 38, 0, 0.5));
  b.add("chrome", lathe([[0, 34], [14, 34], [17.6, 36.4], [18.4, 40], [18.4, 54], [17.4, 57], [14.5, 58.6], [0, 58.6]], 64)); b.add("black", plate(slab(5, 16, 2.4, 0, 3), 4, 60.4, 1));
  b.add("chrome", along(rod(9.6, 12, 236, 1.2)));
  b.add("dark", along(lathe([[9.6, 196], [9.75, 196], [9.75, 232], [9.6, 232]])));
  for (let i = 0; i < 9; i++) b.add("pale", move(mark(i % 2 ? 3.4 : 6, 0.55, 0.3), 0, 200 + i * 3.6, z + 9.8)); // Escala
  b.add("steel", along(lathe([[0, 234], [12.4, 234], [13.2, 235], [13.2, 246], [12.4, 247], [0, 247]], 60)));
  const knurl = along(fluted([[12.6, 246], [14.3, 252], [14.5, 300], [14.4, 340], [13, 352]], 0.9, 24));
  b.add("grip", knurl);
  b.add("mustard", along(lathe([[0, 351], [12.8, 351], [13.4, 353], [13.4, 362], [11.6, 367], [6, 369.6], [0, 370]], 60)));
  return { from: [0, 252, z], to: [0, 346, z], radius: 14.5 };
}

// --- Alicates y pinzas ----------------------------------------------------------------------

/** Dos mitades que giran en el pasador. `pivot`: su altura; `reach`: de la punta al pasador. */
function pliers(b: Build, needle: boolean): [Group, Group, number] {
  const pivot = needle ? 58 : 46, halves = [1, -1].map((s) => {
    const g = b.part();
    g.position.set(0, 0, pivot);
    const local = (y: number, z: number) => [s * y, z - pivot] as const;
    // Mandíbula: perfil visto de lado, con su cara plana por dentro.
    const jaw = new Shape(), pts: [number, number][] = needle ? [[0.15, 0], [1.7, 0], [3.4, 20], [6, 42], [10.5, 52], [12, 60], [9, 68], [2, 72], [-6, 70], [-7, 58], [0.15, 48]] : [[0.2, 0], [7.5, 0], [9.5, 6], [11, 24], [13.5, 36], [14.5, 48], [11, 58], [3, 62], [-7, 60], [-8.5, 46], [0.2, 36]];
    pts.forEach(([y, z], i) => { const [a, c] = local(y, z); if (i) jaw.lineTo(a, c); else jaw.moveTo(a, c); });
    const thick = needle ? 8 : 10.5, blade = new ExtrudeGeometry(jaw, { depth: thick - 2, bevelEnabled: true, bevelSize: 0.9, bevelOffset: -0.9, bevelThickness: 1, bevelSegments: 2 }).translate(0, 0, -(thick - 2) / 2);
    // De (y, z, x) a (x, y, z)
    b.add("dark", blade.applyMatrix4(new Matrix4().makeBasis(new Vector3(0, 1, 0), new Vector3(0, 0, 1), new Vector3(1, 0, 0))), g);
    for (let i = 0; i < (needle ? 9 : 7); i++) b.add("steel", move(new CylinderGeometry(0.42, 0.42, needle ? 3.4 + i * 0.35 : 9, 8).rotateZ(Math.PI / 2), 0, s * 0.35, 2.4 + i * 2 - pivot), g); // Estrías
    // Brazo: sale por el lado contrario al de su mandíbula y se curva bajo la funda.
    const end = needle ? 163 : 178, v = (y: number, z: number) => new Vector3(0, -s * y, z - pivot);
    b.add("dark", sweep([v(-3, pivot + 4), v(6, pivot + 16), v(12, pivot + 28), v(14, pivot + 40)], () => [3.6, 4.6], new Vector3(1, 0, 0), 20), g);
    b.add("red", sweep([v(9.6, pivot + 22), v(14.6, pivot + 38), v(18, pivot + 62), v(17, end - 26), v(13, end)], (u) => [5.2 + 1.5 * Math.sin(Math.PI * u), 4.4 + 1.1 * Math.sin(Math.PI * u) + (u < 0.06 ? 1.8 : 0)], new Vector3(1, 0, 0), 48), g);
    b.add("grip", sweep([v(18.9, pivot + 46), v(21.6, pivot + 64), v(20.8, end - 30), v(17.4, end - 12)], () => [3.6, 2.5], new Vector3(1, 0, 0), 36), g);
    return g;
  });
  const pin = new CylinderGeometry(5.2, 5.2, needle ? 10 : 12.8, 32).rotateZ(Math.PI / 2);
  b.add("steel", move(pin, 0, 0, pivot)); b.add("dark", move(new CylinderGeometry(2.4, 2.4, needle ? 10.4 : 13.2, 20).rotateZ(Math.PI / 2), 0, 0, pivot));
  return [halves[0]!, halves[1]!, pivot];
}
function tweezers(b: Build): [Group, Group, number] {
  const arms = [1, -1].map((s) => {
    const g = b.part();
    g.position.set(0, 0, 120);
    b.add("chrome", sweep([new Vector3(0, s * 0.5, -120), new Vector3(0, s * 1.2, -104), new Vector3(0, s * 4.4, -76), new Vector3(0, s * 5.4, -50), new Vector3(0, s * 3.6, -20), new Vector3(0, s * 0.8, -1)], (u) => [0.55 + 4.4 * Math.sin(Math.PI * Math.min(1, 0.06 + u * 0.86)) ** 0.9, 0.5 + 0.35 * u], new Vector3(1, 0, 0), 56, 20, 4), g);
    for (let i = 0; i < 9; i++) b.add("dark", move(new CylinderGeometry(0.35, 0.35, 7, 8).rotateZ(Math.PI / 2), 0, s * (5.7 + 0.35 * Math.sin((i / 8) * Math.PI)), -72 + i * 3), g);
    return g;
  });
  b.add("chrome", plate(slab(7.5, 9, 1.6), 3.2, 0, 0.6).rotateX(Math.PI / 2).translate(0, 0, 118));
  return [arms[0]!, arms[1]!, 120];
}

// --- Golpear --------------------------------------------------------------------------------

function hammer(b: Build) {
  const z = 36;
  b.add("steel", lathe([[0, 0], [11.4, 0], [12.6, 1.2], [12.6, 11], [11.6, 13], [9, 16], [8.4, 21], [10, 25]], 56));
  b.add("dark", plate(slab(22, 25, 3.5), 25, z, 2.6));
  // Peña: cuña que se afila hacia atrás.
  const s = new Shape(); s.moveTo(-10.5, 46).lineTo(10.5, 46).lineTo(8, 60).lineTo(1.8, 78).absarc(0, 77.6, 1.8, 0.2, Math.PI - 0.2, false).lineTo(-8, 60);
  b.add("steel", new ExtrudeGeometry(s, { depth: 18, bevelEnabled: true, bevelSize: 0.8, bevelThickness: 1.2, bevelSegments: 3 }).translate(0, 0, -9).applyMatrix4(new Matrix4().makeBasis(new Vector3(0, 1, 0), new Vector3(0, 0, 1), new Vector3(1, 0, 0))));
  b.add("wood", sweep([new Vector3(0, -13, z), new Vector3(0, 20, z), new Vector3(0, 90, z), new Vector3(0, 170, z), new Vector3(0, 235, z), new Vector3(0, 287, z)], (u) => { const k = u < 0.12 ? 0 : Math.min(1, (u - 0.12) / 0.1), swell = Math.sin(Math.PI * Math.min(1, Math.max(0, (u - 0.42) / 0.62))) ** 1.3; return [8.2 - 1.6 * k + 4.4 * swell, 10.6 - 1.2 * k + 5 * swell]; }, new Vector3(1, 0, 0), 64, 28, 2.3));
  b.add("dark", move(new CylinderGeometry(3.4, 3.4, 1, 20), 0, -14.4, z));
}
function mallet(b: Build) {
  const z = 46;
  b.add("rubber", lathe([[0, 0], [24, 0], [27, 1.4], [28.6, 5], [29.4, 18], [29.4, 74], [28.6, 87], [27, 90.6], [24, 92], [0, 92]], 72));
  for (const h of [12, 80]) b.add("soft", new TorusGeometry(29.3, 0.9, 10, 72).translate(0, 0, h));
  b.add("wood", sweep([new Vector3(0, -30, z), new Vector3(0, 20, z), new Vector3(0, 110, z), new Vector3(0, 200, z), new Vector3(0, 260, z), new Vector3(0, 290, z)], (u) => { const swell = Math.sin(Math.PI * Math.min(1, Math.max(0, (u - 0.38) / 0.68))) ** 1.2; return [9.6 + 3.2 * swell, 10.4 + 4 * swell]; }, new Vector3(1, 0, 0), 64, 28, 2.3));
}

// --- Eléctricas, corte, soldadura y medida --------------------------------------------------

function inline(b: Build, size: string): Group {
  const spin = b.part();
  bit(b, spin, size, 3.2, 40);
  b.add("chrome", lathe([[0, 38], [6.6, 38], [7.4, 39], [7.4, 58], [6.8, 59.4], [0, 59.4]]), spin);
  for (let i = 0; i < 12; i++) b.add("dark", move(new CylinderGeometry(0.45, 0.45, 14, 6).rotateX(Math.PI / 2), 7.35 * Math.cos((i * Math.PI) / 6), 7.35 * Math.sin((i * Math.PI) / 6), 48), spin);
  b.add("dark", lathe([[0, 58], [9.4, 58], [12, 60], [13.6, 66], [14, 74], [0, 74]]));
  b.add("shell", lathe(curve([[14, 72], [16.4, 80], [18, 96], [18.4, 130], [17.8, 175], [18.4, 212], [16.6, 228], [9, 234.4], [0, 235]], 60), 64));
  b.add("grip", fluted([[18, 103], [19.6, 109], [19.8, 150], [19.7, 200], [18.2, 210]], 0.8, 18));
  b.add("grip", plate(slab(11, 24, 5), 3, 0, 1.2).rotateX(-Math.PI / 2).translate(0, -18.4, 90)); // Pulsador
  b.add("pale", plate(slab(3.4, 9, 1.6), 1.6, 0, 0.4).rotateX(-Math.PI / 2).translate(0, -20, 90));
  return spin;
}
function drill(b: Build, size: string): Group {
  const spin = b.part();
  bit(b, spin, size, 3.2, 44);
  // Portabrocas cónico moleteado.
  b.add("steel", lathe([[0, 42], [5.6, 42], [9, 50], [15.2, 60], [0, 60]], 48), spin);
  b.add("black", fluted([[15.4, 59], [19.4, 66], [20.4, 74], [20.4, 92], [19.6, 98]], 1.1, 20), spin);
  b.add("dark", lathe([[0, 97], [21, 97], [23, 99.5], [23.4, 112], [22.4, 116], [0, 116]], 64)); // Anillo de par
  for (let i = 0; i < 10; i++) b.add("pale", move(mark(0.9, 4, 0.6).rotateX(Math.PI / 2), 0, -23.4, 106).rotateZ(((i - 4.5) * Math.PI) / 11));
  b.add("shell", lathe(curve([[22.4, 115], [27, 124], [28.4, 142], [28.4, 186], [27, 212], [21, 229], [9, 234.6], [0, 235]], 60), 64));
  for (let i = 0; i < 5; i++) for (const s of [1, -1]) b.add("ink", mark(2.2, 13, 1.4).rotateY((s * Math.PI) / 2).translate(s * 26.7, -4, 200 + i * 4.4)); // Rejillas
  const v = (y: number, z: number) => new Vector3(0, y, z);
  b.add("shell", sweep([v(18, 160), v(40, 163), v(82, 169), v(128, 177)], (u) => [15.5 + 1.5 * Math.cos(u * 9) * 0.25, 19 - 2.4 * Math.sin(Math.PI * u)], new Vector3(1, 0, 0), 48, 28, 2.4));
  b.add("grip", sweep([v(34, 171), v(60, 175), v(90, 180), v(120, 186)], () => [15.9, 12.8], new Vector3(1, 0, 0), 40, 28, 2.4));
  b.add("black", sweep([v(33, 142.5), v(44, 143.5), v(56, 146.5)], () => [6.2, 4.6], new Vector3(1, 0, 0), 24)); // Gatillo
  b.add("shell", plate(slab(48, 82, 10, 0, 184), 14, 0, 4).applyMatrix4(new Matrix4().makeBasis(new Vector3(1, 0, 0), new Vector3(0, 0, 1), new Vector3(0, -1, 0))).translate(0, 133, 0));
  b.add("black", plate(slab(50, 86, 9, 0, 184), 24, 0, 3.4).applyMatrix4(new Matrix4().makeBasis(new Vector3(1, 0, 0), new Vector3(0, 0, 1), new Vector3(0, -1, 0))).translate(0, 152, 0)); // Batería
  return spin;
}
function cutter(b: Build) {
  const lie = (g: BufferGeometry) => g.applyMatrix4(new Matrix4().makeBasis(new Vector3(0, 1, 0), new Vector3(0, 0, 1), new Vector3(1, 0, 0)));
  const blade = new Shape(); blade.moveTo(0, 0).lineTo(9, 7.5).lineTo(9, 36).lineTo(0, 36);
  b.add("steel", lie(new ExtrudeGeometry(blade, { depth: 0.5, bevelEnabled: false }).translate(0, 0, -0.25)));
  for (let i = 0; i < 3; i++) { const g = mark(0.35, 10.4, 0.62).rotateZ(-0.87); b.add("dark", lie(g.translate(4.5, 13 + i * 6.5, 0))); }
  const nose = new Shape(); nose.moveTo(-2, 24).lineTo(11, 24).lineTo(15, 42).lineTo(-5, 42);
  b.add("dark", lie(new ExtrudeGeometry(nose, { depth: 3.4, bevelEnabled: true, bevelSize: 0.7, bevelOffset: -0.7, bevelThickness: 0.7, bevelSegments: 2 }).translate(0, 0, -1.7)));
  b.add("mustard", sweep([new Vector3(0, 5, 38), new Vector3(0, 5.4, 70), new Vector3(0, 5, 110), new Vector3(0, 4, 155)], (u) => [5.8 + 0.8 * Math.sin(Math.PI * u), 9.4 + 1.2 * Math.sin(Math.PI * u * 1.6)], new Vector3(1, 0, 0), 48, 28, 3.4));
  b.add("grip", sweep([new Vector3(0, -0.4, 46), new Vector3(0, -1.4, 72), new Vector3(0, -1, 108), new Vector3(0, -0.8, 146)], () => [6.7, 5.6], new Vector3(1, 0, 0), 44, 24, 3));
  b.add("black", plate(slab(8, 17, 2.6), 5, 0, 1.2).rotateX(-Math.PI / 2).rotateZ(Math.PI).translate(0, 15.4, 66));
  for (let i = 0; i < 4; i++) b.add("pale", move(new CylinderGeometry(0.4, 0.4, 6, 8).rotateZ(Math.PI / 2), 0, 17.9, 60.5 + i * 3.6));
}
function iron(b: Build) {
  b.add("steel", lathe([[0, 0], [0.45, 0.3], [2.4, 13], [2.4, 26], [3.4, 27], [3.4, 34], [0, 34]], 32));
  b.add("chrome", lathe([[0, 32], [4.8, 32], [5.2, 33], [5.2, 88], [0, 88]], 40)); b.add("dark", lathe([[0, 86], [8.6, 86], [9.4, 87], [9.4, 91], [8.6, 92], [0, 92]], 40));
  for (let i = 0; i < 6; i++) b.add("ink", move(new SphereGeometry(1.1, 10, 8), 5.1 * Math.cos((i * Math.PI) / 3), 5.1 * Math.sin((i * Math.PI) / 3), 78));
  b.add("grip", lathe(curve([[7.4, 91], [11.6, 95], [12.4, 98.5], [9.4, 104], [8.8, 118], [9.6, 136], [9.4, 170], [8.6, 196], [6.2, 206]], 60), 56));
  for (let i = 0; i < 6; i++) b.add("soft", new TorusGeometry(9.1 + i * 0.06, 0.55, 8, 48).translate(0, 0, 108 + i * 3.6));
  b.add("mustard", lathe([[9.55, 142], [9.95, 142.4], [9.95, 146.6], [9.55, 147]], 56));
  b.add("ink", wire([new Vector3(0, 0, 204), new Vector3(0, 0, 216), new Vector3(0, 6, 236), new Vector3(0, 26, 262), new Vector3(0, 60, 280)], 2.3));
  b.add("grip", lathe([[4.4, 204], [3.4, 214], [2.3, 215]], 24));
}
/** Las puntas de las bocas grandes, en el origen; la regla sale hacia un lado. */
function caliper(b: Build): Group {
  const lie = (g: BufferGeometry) => g.applyMatrix4(new Matrix4().makeBasis(new Vector3(0, 1, 0), new Vector3(0, 0, 1), new Vector3(1, 0, 0))), slide = b.part();
  const jaw = (s: number) => { const x = new Shape(); x.moveTo(0, 0).lineTo(s * 2.4, 0).bezierCurveTo(s * 5, 14, s * 15, 26, s * 17, 41).lineTo(0, 41); return lie(plate(x, 3.4, 0, 0.4)); };
  const ear = (s: number) => { const x = new Shape(); x.moveTo(0, 56).lineTo(s * 9, 56).lineTo(s * 1, 76).lineTo(0, 76); return lie(plate(x, 1.6, s * 0.9, 0.2)); };
  b.add("chrome", jaw(-1)); b.add("chrome", ear(-1));
  b.add("chrome", lie(plate(slab(236, 16, 0.8, 101, 49), 3.4, 0, 0.35)));
  for (let i = 0; i <= 75; i++) b.add("ink", lie(mark(0.3, i % 5 ? 2.6 : i % 10 ? 3.8 : 5, 0.1, i * 2 + 34, 41.9 + (i % 5 ? 1.3 : i % 10 ? 1.9 : 2.5)).translate(0, 0, 1.72)));
  b.add("chrome", jaw(1), slide); b.add("chrome", ear(1), slide);
  b.add("dark", lie(plate(slab(62, 24, 2.2, 31, 50), 8.4, 0, 1)), slide);
  b.add("ink", lie(plate(slab(32, 12, 1.4, 27, 52.5), 0.8, 4.4, 0.25)), slide);
  b.add("steel", move(new CylinderGeometry(5, 5, 6, 28).rotateZ(Math.PI / 2), 0, 45, 39), slide); // Rueda
  b.add("steel", lie(plate(slab(160, 3.2, 0.3, 140, 49), 1.4, -1.9, 0.1)), slide); // Varilla de profundidad
  return slide;
}

/** Construye una herramienta. Los acabados son compartidos: `dispose` libera solo la geometría. */
export function buildTool(tool: Tool, size: string | null = tool.size): ToolModel | null {
  if (tool.id === "none") return null;
  const b = new Build(), s = size ?? tool.size ?? "";
  let handle = tool.handle, spinner: Object3D | null = null, set: (open: number) => void = () => {};
  const jaws = ([a, c, reach]: [Group, Group, number], most: number, rest: number) => { set = (mm) => { const f = Math.asin(Math.min(Math.min(rest + mm, most) / 2 / reach, 0.4)); a.rotation.x = f; c.rotation.x = -f; }; set(0); };
  switch (tool.id) {
    case "screwdriver_phillips": case "screwdriver_slotted": case "screwdriver_torx": screwdriver(b, s); spinner = b.group; break;
    case "hex_key": case "torx_key": handle = hexKey(b, s); break;
    case "combination_wrench": handle = combination(b, s); break;
    case "adjustable_wrench": handle = adjustable(b, s); break;
    case "ratchet": handle = ratchet(b, s); break;
    case "torque_wrench": handle = torque(b, s); break;
    case "pliers": jaws(pliers(b, false), 22, 0); break;
    case "needle_nose": jaws(pliers(b, true), 24, 0); break;
    case "tweezers": jaws(tweezers(b), 14, 0); break;
    case "hammer": hammer(b); break;
    case "mallet": mallet(b); break;
    case "electric_screwdriver": spinner = inline(b, s); break;
    case "drill": spinner = drill(b, s); break;
    case "cutter": cutter(b); break;
    case "soldering_iron": iron(b); break;
    case "caliper": { const slide = caliper(b); set = (mm) => { slide.position.y = Math.min(mm, 60); }; break; }
    default: return null;
  }
  b.close();
  // Lo que gira entero (un destornillador) va dentro de otro grupo, para que quien lo coloca mande sobre el de fuera.
  const group = new Group();
  group.add(b.group);
  group.matrixAutoUpdate = false;
  return {
    group, handle,
    set({ spin, open }) { if (spin !== undefined && spinner) spinner.rotation.z = spin; if (open !== undefined) set(Math.max(open, 0)); },
    dispose() { group.traverse((o) => { if (o instanceof Mesh) o.geometry.dispose(); }); },
  };
}
/** Atenúa la herramienta mientras llega y se va. Copia sus acabados la primera vez. */
export function fade(model: ToolModel, opacity: number, memo: { list?: MeshStandardMaterial[] }) {
  if (!memo.list) { const map = new Map<Material, MeshStandardMaterial>(); model.group.traverse((o) => { if (o instanceof Mesh) { const m = o.material as MeshStandardMaterial, own = map.get(m) ?? m.clone(); own.transparent = true; map.set(m, own); o.material = own; o.renderOrder = 2; } }); memo.list = [...map.values()]; }
  for (const m of memo.list) { m.opacity = opacity; m.depthWrite = opacity > 0.5; }
  model.group.visible = opacity > 0.01;
}
