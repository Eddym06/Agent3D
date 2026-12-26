/** Máquinas, herramientas y virutas. Dibujadas aquí, a la medida del bloque: son ilustración, no un modelo de ninguna máquina real. */
import {
  BoxGeometry, type BufferGeometry, BufferAttribute, CanvasTexture, Color, CylinderGeometry, DoubleSide, DynamicDrawUsage, ExtrudeGeometry, Group, InstancedMesh, LatheGeometry, Matrix4, Mesh, MeshBasicMaterial,
  MeshStandardMaterial, type Object3D, Path, PlaneGeometry, Quaternion, Shape, TorusGeometry, Vector2, Vector3,
} from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { CASTER_LAYER } from "../viewer/ground";

export type Kind = "mill" | "lathe" | "laser" | "print" | "saw" | "bench";

export class Kit {
  private trash: { dispose(): void }[] = [];
  keep<T extends { dispose(): void }>(x: T): T { this.trash.push(x); return x; }
  paint(color: string, roughness: number, metalness = 0): MeshStandardMaterial { return this.keep(new MeshStandardMaterial({ color, roughness, metalness })); }
  mesh(g: BufferGeometry, m: MeshStandardMaterial | MeshBasicMaterial, x = 0, y = 0, z = 0, cast = true): Mesh {
    const mesh = new Mesh(this.keep(g), m);
    mesh.position.set(x, y, z);
    mesh.castShadow = cast;
    mesh.receiveShadow = true;
    if (cast) mesh.layers.enable(CASTER_LAYER);
    return mesh;
  }
  dispose() { this.trash.forEach((x) => x.dispose()); }
}

const upright = (g: BufferGeometry) => g.rotateX(Math.PI / 2);
export const box = (x: number, y: number, z: number, r = 0.02) => new RoundedBoxGeometry(x, y, z, 3, Math.min(r, x / 2, y / 2, z / 2) * 0.98);
const rod = (r: number, h: number, seg = 40, top = r) => upright(new CylinderGeometry(top, r, h, seg));
export const turned = (points: [number, number][], seg = 64) => upright(new LatheGeometry(points.map(([r, z]) => new Vector2(r, z)), seg));

function paints(k: Kit) {
  return {
    body: k.paint("#aeb2ae", 0.55, 0.05), green: k.paint("#2f4139", 0.5, 0.15), cast: k.paint("#474c50", 0.58, 0.5), steel: k.paint("#a7adb2", 0.3, 0.9), ground: k.paint("#c2c7ca", 0.22, 0.95),
    dark: k.paint("#26292b", 0.6, 0.3), carbide: k.paint("#b59a55", 0.35, 0.8), rubber: k.paint("#1c1e1f", 0.85),
  };
}

/** Mesa con ranuras en T, a lo largo de X. Su cara de arriba queda en z = 0. */
function table(x: number, y: number, z: number, slots: number): BufferGeometry {
  const s = new Shape(), w = y / 2, a = y * 0.028, b = y * 0.05, d1 = z * 0.3, d2 = z * 0.58;
  s.moveTo(-w, -z);
  s.lineTo(w, -z); s.lineTo(w, 0);
  for (let i = slots - 1; i >= 0; i--) {
    const c = -w + (y * (i + 0.5)) / slots;
    for (const [p, q] of [[c + a, 0], [c + a, -d1], [c + b, -d1], [c + b, -d2], [c - b, -d2], [c - b, -d1], [c - a, -d1], [c - a, 0]] as const) s.lineTo(p, q);
  }
  s.lineTo(-w, 0);
  return new ExtrudeGeometry(s, { depth: x, bevelEnabled: true, bevelSize: z * 0.02, bevelThickness: z * 0.02, bevelSegments: 1 }).applyMatrix4(new Matrix4().makeBasis(new Vector3(0, 1, 0), new Vector3(0, 0, 1), new Vector3(1, 0, 0))).translate(-x / 2, 0, 0);
}

/** Hélice de una broca o una fresa: sección con canales, girada a lo largo. Radio 1, de z = 0 (punta) a z = h. */
export function fluted(h: number, flutes: number, turns: number, core: number, point: number): BufferGeometry {
  const around = flutes * 14, up = 40, pos: number[] = [], index: number[] = [];
  for (let j = 0; j <= up; j++) for (let i = 0; i <= around; i++) {
    const a = (i / around) * Math.PI * 2, f = ((a * flutes) / (Math.PI * 2)) % 1, dip = Math.sin(Math.min(1, f / 0.62) * Math.PI) ** 0.8, z = (h * j) / up;
    const tip = Math.min(1, j / 3), r = (1 - (1 - core) * (f < 0.62 ? dip : 0)) * (point > 0 ? tip : 1), spin = a + (z / h) * turns * Math.PI * 2;
    pos.push(Math.cos(spin) * r, Math.sin(spin) * r, point > 0 && j < 3 ? (point * j) / 3 : z);
  }
  for (let j = 0; j < up; j++) for (let i = 0; i < around; i++) { const p = j * (around + 1) + i, q = p + around + 1; index.push(p, p + 1, q, p + 1, q + 1, q); }
  if (!point) { const c = pos.length / 3; pos.push(0, 0, h * 0.01); for (let i = 0; i < around; i++) index.push(c, i + 1, i); }
  const g = new CylinderGeometry();
  g.deleteAttribute("normal"); g.deleteAttribute("uv"); g.clearGroups();
  g.setAttribute("position", new BufferAttribute(new Float32Array(pos), 3));
  g.setIndex(index);
  g.computeVertexNormals();
  return g;
}

/** Sombra blanda bajo la máquina, para que no flote. */
export function shade(k: Kit, x: number, y: number): Mesh {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const p = c.getContext("2d")!, g = p.createRadialGradient(64, 64, 18, 64, 64, 64);
  g.addColorStop(0, "rgba(0,0,0,.42)"); g.addColorStop(0.55, "rgba(0,0,0,.17)"); g.addColorStop(1, "rgba(0,0,0,0)");
  p.fillStyle = g; p.fillRect(0, 0, 128, 128);
  const m = k.keep(new MeshBasicMaterial({ map: k.keep(new CanvasTexture(c)), transparent: true, depthWrite: false, toneMapped: false }));
  const mesh = new Mesh(k.keep(new PlaneGeometry(x * 1.5, y * 1.7)), m);
  mesh.renderOrder = -1;
  return mesh;
}

export interface Rig {
  root: Group;
  /** Altura a la que se apoya el bloque. */
  bed: number;
  /** Mueve la herramienta: punta en el mundo, radio, giro acumulado y si está cortando. */
  tool(at: Vector3, r: number, spin: number, cut: boolean): void;
  /** Ajusta la sujeción al bloque: medio ancho en Y, medio largo en X. */
  hold?(half: number, long: number): void;
  /** Parte que gira con la pieza (plato del torno). */
  spin?: Object3D;
  /** Cara del plato del torno, en X. */
  front?: number;
  /** Todo lo que hay que encuadrar, de lado a lado. */
  span: Vector3;
}

/** Broca, fresa y plato de planear, con la punta en el origen y `len` de largo. `size` elige y ajusta la que toca a su radio. */
export function cutters(k: Kit, s: number, len: number, drilling: boolean): { root: Group; size(r: number): void } {
  const p = paints(k), root = new Group(), big = s * 0.12;
  const end = new Group(), face = new Group(), bit = new Group();
  const reach = len + s * 0.02, arbor = k.mesh(rod(s * 0.05, len, 32), p.steel, 0, 0, len / 2 + s * 0.05);
  if (drilling) {
    const twist = k.mesh(fluted(reach, 2, reach / (s * 0.16), 0.55, 0.62), p.steel);
    bit.add(twist);
  } else {
    end.add(k.mesh(fluted(reach, 3, reach / (s * 0.42), 0.62, 0), p.ground));
    face.add(k.mesh(turned([[0, s * 0.014], [0.82, s * 0.014], [1, s * 0.03], [0.96, s * 0.07], [0.6, s * 0.1], [0.5, s * 0.16], [0, s * 0.16]]), p.steel));
    for (let i = 0; i < 6; i++) { const a = (i / 6) * Math.PI * 2, tooth = k.mesh(box(0.2, 0.09, s * 0.045, 0.01), p.carbide, Math.cos(a) * 0.9, Math.sin(a) * 0.9, s * 0.022); tooth.rotation.z = a; face.add(tooth); }
  }
  root.add(end, face, bit, arbor);
  return {
    root,
    size(r) {
      const wide = r > big;
      bit.scale.set(r, r, 1); face.scale.set(r, r, 1); end.scale.set(r, r, 1);
      face.visible = arbor.visible = wide; end.visible = !wide;
    },
  };
}

/** Fresadora y taladro: mesa, mordaza y cabezal. `s` es el tamaño del bloque. */
export function millRig(k: Kit, s: number, grip: number, drilling: boolean, height: number): Rig {
  const p = paints(k), root = new Group(), tz = s * 0.16, vise = s * 0.2, bed = tz + vise;
  root.add(k.mesh(table(s * 2.7, s * 1.75, tz, 5), p.cast, 0, 0, tz), shade(k, s * 2.7, s * 1.75));
  const base = k.mesh(box(s * 1.02, s * 1.5, vise * 0.72, s * 0.02), p.green, 0, 0, tz + vise * 0.36), rails = k.mesh(box(s * 0.5, s * 1.46, vise * 0.2, s * 0.008), p.cast, 0, 0, tz + vise * 0.8);
  root.add(base, rails);
  for (const x of [-1, 1]) for (const y of [-1, 1]) root.add(k.mesh(rod(s * 0.035, vise * 0.35, 6), p.dark, x * s * 0.6, y * s * 0.32, tz + vise * 0.16), k.mesh(box(s * 0.24, s * 0.13, vise * 0.16, s * 0.012), p.steel, x * s * 0.56, y * s * 0.32, tz + vise * 0.08));
  const tall = vise * 0.28 + grip, jaws = [-1, 1].map((side) => {
    const g = new Group();
    g.add(k.mesh(box(s * 1.02, s * 0.2, tall, s * 0.015), p.green, 0, side * s * 0.13, tall / 2), k.mesh(box(s * 1, s * 0.03, tall * 0.96, s * 0.004), p.ground, 0, side * s * 0.015, tall / 2 + tall * 0.03));
    g.position.z = tz + vise * 0.72;
    root.add(g);
    return g;
  });
  const screw = k.mesh(upright(new CylinderGeometry(s * 0.035, s * 0.035, s * 0.5, 24)).rotateX(Math.PI / 2), p.steel, 0, -s * 0.8, tz + vise * 0.45);
  root.add(screw, k.mesh(new CylinderGeometry(s * 0.055, s * 0.055, s * 0.07, 6), p.dark, 0, -s * 1.05, tz + vise * 0.45));

  // Cabezal. El origen es la punta de la herramienta.
  const head = new Group(), turning = new Group(), len = Math.max(height * 1.08, s * 0.3) + s * 0.05;
  const cone = turned([[0, 0], [s * 0.075, 0], [s * 0.09, s * 0.02], [s * 0.09, s * 0.085], [s * 0.125, s * 0.1], [s * 0.125, s * 0.135], [s * 0.108, s * 0.143], [s * 0.108, s * 0.157], [s * 0.125, s * 0.165], [s * 0.125, s * 0.19], [s * 0.1, s * 0.2], [0, s * 0.2]]);
  const holder = k.mesh(cone, p.steel, 0, 0, len);
  turning.add(holder);
  const nose = k.mesh(turned([[0, 0], [s * 0.15, 0], [s * 0.16, s * 0.015], [s * 0.16, s * 0.1], [s * 0.19, s * 0.12], [s * 0.19, s * 0.24], [0, s * 0.24]]), p.ground, 0, 0, len + s * 0.195);
  const housing = k.mesh(box(s * 0.62, s * 0.7, s * 1.3, s * 0.05), p.body, 0, s * 0.08, len + s * 1.08), panel = k.mesh(box(s * 0.4, s * 0.012, s * 0.6, s * 0.012), p.dark, 0, -s * 0.272, len + s * 1.1);
  head.add(turning, nose, housing, panel);
  // Refrigerante: una manguera articulada a cada lado.
  for (const side of [-1, 1]) for (let i = 0; i < 9; i++) {
    const u = i / 8, x = side * (s * 0.2 + Math.sin(u * Math.PI) * s * 0.09 - u * s * 0.09), z = len + s * 0.26 - u * s * 0.42;
    head.add(i < 8 ? k.mesh(new CylinderGeometry(s * 0.022, s * 0.026, s * 0.055, 16).rotateX(Math.PI / 2), p.rubber, x, -s * 0.05 * u, z) : k.mesh(rod(s * 0.008, s * 0.07, 16, s * 0.022).rotateY(side * 0.5), p.carbide, x, -s * 0.05, z));
  }
  const cutter = cutters(k, s, len, drilling);
  turning.add(cutter.root);
  root.add(head);
  return {
    root, bed, span: new Vector3(s * 1.5, s * 1.2, bed + height + s * 0.75),
    tool(at, r, spin) {
      head.position.copy(at);
      turning.rotation.z = -spin;
      cutter.size(r);
    },
    hold(half) { jaws.forEach((j, i) => { j.position.y = (i ? 1 : -1) * half; }); },
  };
}

/** Torno: el eje va en X, con el plato a la izquierda. `r` radio de la barra, `len` lo que sobresale. */
export function latheRig(k: Kit, r: number, len: number, support: boolean): Rig {
  const p = paints(k), root = new Group(), s = Math.max(len, r * 5), big = Math.max(r * 2.1, s * 0.16), axis = big * 1.75, along = (g: BufferGeometry) => g.rotateY(Math.PI / 2);
  const headX = -s * 0.42, wide = big * 2.5;
  root.add(shade(k, s * 2.4, wide * 1.6));
  root.add(k.mesh(box(s * 0.62, wide * 1.05, axis * 1.75, s * 0.03), p.body, headX - s * 0.28, 0, axis * 0.88), k.mesh(box(s * 2.1, wide * 0.82, axis * 0.3, s * 0.015), p.green, s * 0.42, 0, axis * 0.15));
  for (const y of [-1, 1]) root.add(k.mesh(box(s * 2, wide * 0.09, axis * 0.13, s * 0.006), p.ground, s * 0.46, y * wide * 0.28, axis * 0.36));
  for (let i = 0; i < 3; i++) root.add(k.mesh(new CylinderGeometry(big * 0.13, big * 0.13, big * 0.12, 32), i === 2 ? p.dark : p.steel, headX - s * 0.42 + i * s * 0.14, -wide * 0.54, axis * 1.35));
  // Plato de tres garras.
  const chuck = new Group();
  chuck.add(k.mesh(along(turned([[0, 0], [big * 0.92, 0], [big, big * 0.07], [big, big * 0.62], [big * 0.9, big * 0.7], [r * 1.15, big * 0.7], [0, big * 0.7]])), p.steel));
  for (let i = 0; i < 3; i++) {
    const g = new Group();
    g.add(k.mesh(box(big * 0.36, big * 0.3, big - r - big * 0.08, big * 0.02), p.cast, big * 0.86, 0, r + (big - r - big * 0.08) / 2), k.mesh(box(big * 0.3, big * 0.24, big * 0.3, big * 0.02), p.ground, big * 1.1, 0, r + big * 0.15));
    g.rotation.x = (i / 3) * Math.PI * 2;
    chuck.add(g);
  }
  chuck.position.set(headX, 0, axis);
  root.add(chuck);
  // Contrapunto.
  const tail = new Group(), tip = headX + big * 0.7 + len;
  tail.add(k.mesh(along(turned([[0, 0], [big * 0.2, big * 0.42], [big * 0.2, big * 1.1], [big * 0.42, big * 1.12], [big * 0.42, big * 2.3], [0, big * 2.3]])), p.steel), k.mesh(box(big * 1.2, big * 0.95, axis * 1.05, big * 0.08), p.body, big * 1.9, 0, axis * 0.5 - axis));
  tail.position.set(tip, 0, axis);
  tail.visible = support;
  if (support) root.add(tail);
  // Torreta con la cuchilla: la punta es el origen.
  const post = new Group(), shank = big * 0.17;
  const insert = new Shape([new Vector2(0, 0), new Vector2(shank * 1.1, -shank * 0.5), new Vector2(shank * 0.75, -shank * 1.5), new Vector2(-shank * 0.2, -shank)]);
  const plate = k.mesh(new ExtrudeGeometry(insert, { depth: shank * 0.3, bevelEnabled: false }).translate(0, 0, -shank * 0.3), p.carbide);
  post.add(plate, k.mesh(box(shank * 1.15, big * 1.5, shank, shank * 0.06), p.dark, shank * 0.55, -shank * 0.75 - big * 0.75, -shank * 0.65), k.mesh(box(big * 0.75, big * 0.75, shank * 2.6, big * 0.03), p.cast, shank * 0.55, -big * 1.35, -shank * 0.6),
    k.mesh(rod(big * 0.12, shank * 1.3, 24), p.steel, shank * 0.55, -big * 1.35, shank * 1.2), k.mesh(box(big * 1.1, big * 1.7, axis * 0.24, big * 0.03), p.green, shank * 0.55, -big * 1.2, -axis * 0.36));
  const slide = k.mesh(box(big * 1.5, wide * 1.1, axis * 0.14, big * 0.03), p.cast, 0, 0, axis * 0.49);
  root.add(post, slide);
  return {
    root, bed: axis, spin: chuck, front: headX + big * 0.7, span: new Vector3(s * 1.25, wide, axis + big * 1.2),
    tool(at) {
      post.position.copy(at);
      slide.position.x = at.x;
      // El contrapunto se aparta cuando la cuchilla llega a la punta.
      const near = Math.min(1, Math.max(0, (at.x - (tip - big * 1.1)) / (big * 0.7)));
      tail.position.x = tip + near * near * (3 - 2 * near) * big * 1.4;
    },
  };
}

/** Láser: parrilla, puente y cabezal con su haz. */
export function laserRig(k: Kit, w: number, h: number): Rig {
  const p = paints(k), s = Math.max(w, h), root = new Group(), bed = s * 0.12, bars: BufferGeometry[] = [];
  root.add(shade(k, w * 1.5, h * 1.6));
  for (const [x, y, a, b] of [[0, 1, w * 1.3, 0.05], [0, -1, w * 1.3, 0.05], [1, 0, 0.05, h * 1.3], [-1, 0, 0.05, h * 1.3]] as const) root.add(k.mesh(box(a === 0.05 ? s * 0.05 : a, b === 0.05 ? s * 0.05 : b, bed, s * 0.01), p.body, x * w * 0.65, y * h * 0.65, bed / 2));
  for (let i = 0; i < 17; i++) bars.push(new BoxGeometry(s * 0.006, h * 1.28, bed * 0.6).translate(((i - 8) * w * 1.26) / 17, 0, bed * 0.66));
  root.add(k.mesh(mergeGeometries(bars), p.dark));
  const bridge = new Group(), head = new Group();
  bridge.add(k.mesh(box(w * 1.42, s * 0.09, s * 0.08, s * 0.012), p.steel, 0, s * 0.1, s * 0.3));
  for (const x of [-1, 1]) bridge.add(k.mesh(box(s * 0.07, s * 0.12, s * 0.3, s * 0.012), p.body, x * w * 0.71, s * 0.1, s * 0.15));
  head.add(k.mesh(box(s * 0.13, s * 0.11, s * 0.26, s * 0.015), p.body, 0, 0, s * 0.3), k.mesh(turned([[s * 0.004, s * 0.03], [s * 0.012, s * 0.03], [s * 0.035, s * 0.11], [s * 0.035, s * 0.18], [0, s * 0.18]]), p.ground));
  const beam = new Mesh(k.keep(rod(s * 0.0035, s * 0.035, 10)), k.keep(new MeshBasicMaterial({ color: new Color(3, 1.1, 0.8), toneMapped: false }))), glow = glowing(k, s * 0.09);
  beam.position.z = s * 0.016;
  head.add(beam, glow);
  root.add(bridge, head);
  return { root, bed: bed * 0.96, span: new Vector3(w * 1.3, h * 1.2, bed + s * 0.35), tool(at, _r, _s, cut) { head.position.copy(at); bridge.position.y = at.y; bridge.position.z = at.z - 0.001; beam.visible = glow.visible = cut; } };
}

export function glowing(k: Kit, size: number): Mesh {
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const p = c.getContext("2d")!, g = p.createRadialGradient(32, 32, 0, 32, 32, 32);
  g.addColorStop(0, "rgba(255,240,215,1)"); g.addColorStop(0.18, "rgba(255,170,90,.75)"); g.addColorStop(1, "rgba(255,120,40,0)");
  p.fillStyle = g; p.fillRect(0, 0, 64, 64);
  const mesh = new Mesh(k.keep(new PlaneGeometry(size, size)), k.keep(new MeshBasicMaterial({ map: k.keep(new CanvasTexture(c)), transparent: true, depthWrite: false, toneMapped: false })));
  mesh.position.z = size * 0.01;
  mesh.renderOrder = 7;
  return mesh;
}

/** Impresora de filamento: cama, pórtico y boquilla. */
export function printRig(k: Kit, w: number, h: number, height: number): Rig {
  const p = paints(k), s = Math.max(w, h, height * 0.8, 40), root = new Group(), bed = s * 0.14, x = Math.max(w, s) * 0.85, y = Math.max(h, s) * 0.75;
  root.add(shade(k, x * 2.2, y * 2.4), k.mesh(box(x * 2, y * 2, bed * 0.6, s * 0.02), p.body, 0, 0, bed * 0.32), k.mesh(box(x * 1.75, y * 1.75, bed * 0.22, s * 0.012), p.dark, 0, 0, bed * 0.88));
  const tall = height + s * 0.75;
  for (const a of [-1, 1]) root.add(k.mesh(box(s * 0.09, s * 0.11, tall, s * 0.012), p.body, a * x * 1.12, y * 0.35, tall / 2));
  root.add(k.mesh(box(x * 2.33, s * 0.1, s * 0.09, s * 0.012), p.body, 0, y * 0.35, tall));
  const beam = k.mesh(box(x * 2.24, s * 0.07, s * 0.07, s * 0.008), p.steel, 0, y * 0.35, 0), head = new Group();
  head.add(k.mesh(turned([[s * 0.006, 0], [s * 0.012, 0], [s * 0.03, s * 0.03], [s * 0.03, s * 0.05], [0, s * 0.05]]), p.carbide), k.mesh(box(s * 0.09, s * 0.09, s * 0.05, s * 0.006), p.ground, 0, 0, s * 0.075), k.mesh(box(s * 0.17, s * 0.15, s * 0.17, s * 0.02), p.dark, 0, 0, s * 0.19));
  root.add(beam, head);
  return { root, bed, span: new Vector3(x * 1.7, y * 1.4, bed + height + s * 0.35), tool(at) { head.position.copy(at); beam.position.z = at.z + s * 0.2; } };
}

/** Sierra: bancada con el material tumbado en X y un disco que baja. */
export function sawRig(k: Kit, w: number, long: number, height: number): Rig {
  const p = paints(k), s = Math.max(long * 0.5, w * 2, height * 2), root = new Group(), bed = s * 0.16, r = Math.max(height * 1.5, s * 0.34);
  root.add(shade(k, long * 1.4, s * 1.2), k.mesh(box(long * 1.25, s * 0.8, bed, s * 0.02), p.green, 0, 0, bed / 2), k.mesh(box(long * 1.2, s * 0.05, height * 0.8 + bed * 0.4, s * 0.008), p.steel, 0, w / 2 + s * 0.026, bed + height * 0.4));
  const teeth = 48, shape = new Shape();
  for (let i = 0; i < teeth; i++) { const a = (i / teeth) * Math.PI * 2, b = ((i + 0.72) / teeth) * Math.PI * 2; shape[i ? "lineTo" : "moveTo"](Math.cos(a) * r, Math.sin(a) * r); shape.lineTo(Math.cos(b) * r * 0.955, Math.sin(b) * r * 0.955); }
  const hole = new Path(); hole.absarc(0, 0, r * 0.12, 0, Math.PI * 2); shape.holes.push(hole);
  const blade = new Group(), disc = k.mesh(new ExtrudeGeometry(shape, { depth: s * 0.012, bevelEnabled: false }).translate(0, 0, -s * 0.006).rotateY(Math.PI / 2), p.ground);
  const cover = new Shape(); cover.absarc(0, 0, r * 1.1, 0.12, Math.PI - 0.12); cover.lineTo(-r * 0.5, 0); cover.lineTo(r * 0.5, 0);
  blade.add(disc, k.mesh(new ExtrudeGeometry(cover, { depth: s * 0.07, bevelEnabled: true, bevelSize: s * 0.008, bevelThickness: s * 0.008 }).translate(0, 0, -s * 0.035).rotateX(Math.PI / 2).rotateZ(Math.PI / 2), p.body, 0, 0, 0), k.mesh(new CylinderGeometry(r * 0.3, r * 0.3, s * 0.34, 40).rotateZ(Math.PI / 2), p.dark, s * 0.2, 0, r * 0.12));
  root.add(blade);
  return { root, bed, span: new Vector3(long * 1.1, s * 0.9, bed + height + r), tool(at, _r, spin) { blade.position.set(at.x, at.y, at.z + r); disc.rotation.x = spin; } };
}

export function benchRig(k: Kit, s: number): Rig {
  const p = paints(k), root = new Group(), bed = s * 0.07;
  root.add(shade(k, s * 2.4, s * 1.8), k.mesh(box(s * 2.2, s * 1.6, bed, s * 0.03), k.paint("#a98d68", 0.75), 0, 0, bed / 2), k.mesh(box(s * 1.5, s * 1.1, bed * 0.16, s * 0.01), p.rubber, 0, 0, bed * 1.06));
  return { root, bed: bed * 1.14, span: new Vector3(s * 1.5, s * 1.2, s), tool() { /* A mano: no hay máquina */ } };
}

// --- Virutas ------------------------------------------------------------------------------------

const N = 150, LIFE = 0.85;
/** Salen despedidas de donde corta la herramienta. Usan tiempo real: al pausar, terminan de caer y desaparecen. */
export class Chips {
  readonly mesh: InstancedMesh;
  private at = Array.from({ length: N }, () => new Vector3()); private v = Array.from({ length: N }, () => new Vector3());
  private born = new Float32Array(N).fill(-9); private q = Array.from({ length: N }, () => new Quaternion().random());
  private next = 0; private debt = 0; private time = 0; private live = false;
  constructor(k: Kit, private s: number, color: string, metal: boolean, sparks: boolean) {
    const g = sparks ? new BoxGeometry(s * 0.004, s * 0.004, s * 0.03) : metal ? new TorusGeometry(s * 0.016, s * 0.0045, 5, 10, 4.2) : new BoxGeometry(s * 0.026, s * 0.014, s * 0.005);
    const m = sparks ? new MeshBasicMaterial({ color: new Color(3.2, 1.7, 0.6), toneMapped: false }) : new MeshStandardMaterial({ color, roughness: metal ? 0.3 : 0.8, metalness: metal ? 0.9 : 0, side: DoubleSide });
    this.mesh = new InstancedMesh(k.keep(g), k.keep(m), N);
    k.keep(this.mesh);
    this.mesh.instanceMatrix.setUsage(DynamicDrawUsage);
    this.mesh.frustumCulled = false;
    this.mesh.visible = false;
  }
  update(dt: number, from: Vector3 | null, r: number, rate = 1) {
    this.time += dt;
    if (from) {
      this.debt += dt * (N / LIFE) * 0.7 * rate;
      while (this.debt > 1) {
        this.debt--;
        const i = this.next, a = Math.random() * Math.PI * 2, out = this.s * (0.35 + Math.random() * 0.75);
        this.next = (i + 1) % N;
        this.born[i] = this.time;
        this.at[i]!.set(from.x + Math.cos(a) * r, from.y + Math.sin(a) * r, from.z + this.s * 0.01);
        this.v[i]!.set(Math.cos(a) * out, Math.sin(a) * out, this.s * (0.45 + Math.random() * 0.95));
      }
    }
    const m = new Matrix4(), p = new Vector3(), one = new Vector3(), spin = new Quaternion();
    let any = false;
    for (let i = 0; i < N; i++) {
      const age = this.time - this.born[i]!, on = age < LIFE;
      any ||= on;
      p.copy(this.at[i]!).addScaledVector(this.v[i]!, age);
      p.z -= this.s * 2.6 * age * age;
      m.compose(p, on ? spin.copy(this.q[i]!).multiply(this.q[(i + 7) % N]!.clone().slerp(this.q[i]!, Math.cos(age * 9) * 0.5 + 0.5)) : this.q[i]!, one.setScalar(on ? Math.min(1, (LIFE - age) * 5) : 0));
      this.mesh.setMatrixAt(i, m);
    }
    this.mesh.visible = any;
    if (any || this.live) this.mesh.instanceMatrix.needsUpdate = true;
    this.live = any;
    return any;
  }
}
