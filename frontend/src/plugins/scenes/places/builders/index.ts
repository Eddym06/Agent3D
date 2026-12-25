/** Lo que un lugar construye con código en vez de con modelos. Uno nuevo se añade aquí y en `BUILDERS` de places.py; en la hoja se pide por su nombre con `build`.
 * Todos trabajan en mm desde el centro del diseño, con Z = 0 en el suelo (o en la superficie, si no hay suelo). */
import { CanvasTexture, DoubleSide, Group, Mesh, MeshBasicMaterial, MeshStandardMaterial, PlaneGeometry, RepeatWrapping, SRGBColorSpace, Vector3 } from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { seed } from "../../library/seed";
import { grain } from "../../library/wood";
import { planting } from "./planting";

export interface Site {
  group: Group;
  /** Largo y fondo de la superficie, y Y de su borde del fondo. */ width: number; depth: number; back: number;
  /** Altura de la superficie. */ top: number;
  /** Y de la cara de la pared. */ wall: number; /** Cuánto se abre el decorado con un diseño grande. */ spread: number;
  /** Hacia dónde está la luz principal. */ sun: Vector3; dark: boolean;
  /** Espacio libre a cada lado y hacia el fondo, si hay suelo. */ room: { half: number; back: number };
  material(id: string): MeshStandardMaterial;
  own<T extends { dispose(): void }>(x: T): T;
  trash: { dispose(): void }[];
}
type Params = Record<string, unknown>;
const number = (p: Params, key: string, or: number) => (typeof p[key] === "number" ? (p[key] as number) : or);
const text = (p: Params, key: string, or: string) => (typeof p[key] === "string" ? (p[key] as string) : or);

export function slab(site: Site, x: number, y: number, bottom: number, a: number, b: number, h: number, m: MeshStandardMaterial) {
  const box = new RoundedBoxGeometry(a, b, h, 1, Math.min(5, b / 4));
  // La madera lleva su tono en los vértices: sin él saldría negra.
  const mesh: Mesh = new Mesh(site.own(m.vertexColors ? grain(box, new Vector3(a, b, h), 5) : box), m);
  mesh.position.set(x, y, bottom + h / 2);
  mesh.castShadow = mesh.receiveShadow = true;
  site.group.add(mesh);
  return mesh;
}

/** Color con manchas, para piedra y tierra. */
function mottled(site: Site, tint: string, scale: number, strength: number, start: number) {
  const canvas = document.createElement("canvas"), random = seed(start);
  canvas.width = canvas.height = 512;
  const c = canvas.getContext("2d")!;
  c.fillStyle = "#f9f9f9";
  c.fillRect(0, 0, 512, 512);
  for (let i = 0; i < 18000; i++) {
    const r = 0.45 + random() ** 6 * 14;
    c.fillStyle = "rgba(30,26,10," + (0.32 * random() / Math.sqrt(r)) + ")";
    c.beginPath();
    c.arc(random() * 512, random() * 512, r, 0, Math.PI * 2);
    c.fill();
  }
  const map = site.own(new CanvasTexture(canvas));
  map.wrapS = map.wrapT = RepeatWrapping;
  map.repeat.set(scale, scale);
  map.colorSpace = SRGBColorSpace;
  return site.own(new MeshStandardMaterial({ color: tint, map, bumpMap: map, bumpScale: strength, roughnessMap: map }));
}

export const builders: Record<string, (site: Site, params: Params) => void> = {
  /** Ventana fuera de la vista: solo se ve la sombra de sus travesaños. `panes` [a lo ancho, a lo alto]; `pane`, mm de cada cristal; `bar`; `turn`, giro en grados; `shift` [ancho, alto]. De noche no entra sol. */
  window(site, p) {
    if (site.dark) return;
    const [across, high] = (p.panes as [number, number] | undefined) ?? [3, 2], [w, h] = (p.pane as [number, number] | undefined) ?? [380, 480], bar = number(p, "bar", 40), [sx, sy] = (p.shift as [number, number] | undefined) ?? [0, 0];
    const frame = new Group(), hidden = site.own(new MeshBasicMaterial({ colorWrite: false, depthWrite: false })), W = across * w, H = high * h;
    const strip = (x: number, y: number, a: number, b: number) => {
      const o = new Mesh(site.own(new PlaneGeometry(a, b)), hidden);
      o.position.set(x, y, 0);
      o.castShadow = true;
      frame.add(o);
    };
    hidden.side = DoubleSide;
    for (let i = 0; i <= across; i++) strip(i * w - W / 2, 0, bar, H);
    for (let i = 0; i <= high; i++) strip(0, i * h - H / 2, W, bar);
    // La pared de alrededor: por ahí no entra sol.
    for (const s of [-1, 1]) { strip(s * (W / 2 + 1000), 0, 2000, H + 4000); strip(0, s * (H / 2 + 1000), W, 2000); }
    frame.position.copy(site.sun).multiplyScalar(number(p, "distance", 1500));
    frame.position.z += site.top;
    frame.lookAt(frame.position.clone().add(site.sun));
    frame.rotateZ(number(p, "turn", 0) * Math.PI / 180);
    frame.translateX(sx); frame.translateY(sy);
    site.group.add(frame);
  },
  /** Lo que se ve por una ventana: un plano desenfocado pegado a la pared. `at` [x, altura del centro desde el suelo], `size`. De noche, luces lejanas. */
  outdoors(site, p) {
    const [x, h] = (p.at as [number, number] | undefined) ?? [0, 1500], [w, t] = (p.size as [number, number] | undefined) ?? [1300, 1400];
    const canvas = document.createElement("canvas"), random = seed(77), c = (canvas.width = 256, canvas.height = 256, canvas.getContext("2d")!);
    const sky = c.createLinearGradient(0, 0, 0, 256);
    for (const [at, tint] of site.dark ? [[0, "#0c1426"], [0.6, "#1b2740"], [1, "#0d1219"]] as const : [[0, "#cfe3f3"], [0.55, "#f1f3ea"], [1, "#a9bd8e"]] as const) sky.addColorStop(at, tint);
    c.fillStyle = sky;
    c.fillRect(0, 0, 256, 256);
    c.filter = "blur(7px)";
    for (let i = 0; i < (site.dark ? 26 : 60); i++) {
      c.fillStyle = site.dark ? `rgba(255,${180 + random() * 50},${100 + random() * 60},${0.35 + random() * 0.5})` : `rgba(${135 + random() * 50},${155 + random() * 40},${115 + random() * 35},0.45)`;
      c.beginPath();
      c.arc(random() * 256, 140 + random() * 116, site.dark ? 3 + random() * 5 : 10 + random() * 26, 0, Math.PI * 2);
      c.fill();
    }
    const map = site.own(new CanvasTexture(canvas));
    map.colorSpace = SRGBColorSpace;
    const o = new Mesh(site.own(new PlaneGeometry(w, t)), site.own(new MeshBasicMaterial({ map })));
    o.rotation.x = Math.PI / 2;
    o.position.set(x * site.spread, site.wall - 6, h);
    site.group.add(o);
  },
  /** Muebles bajos bajo la superficie: puertas de `width` mm, con zócalo. `front`, material; `handle`, color del tirador. */
  cabinets(site, p) {
    const front = site.back - site.depth, thick = number(p, "thick", 40), foot = 110, h = site.top - thick - foot, face = site.material(text(p, "front", "sage"));
    const many = Math.max(1, Math.round(site.width / number(p, "width", 600))), each = site.width / many, bar = site.own(new MeshStandardMaterial({ color: text(p, "handle", "#b08d57"), metalness: 1, roughness: 0.35 }));
    const dark = site.own(new MeshStandardMaterial({ color: "#2b2d2b", roughness: 0.9 }));
    // Un fondo oscuro tras las puertas, bajo y sin tapa: arriba tiene que caber un fregadero.
    slab(site, 0, front + 60, 0, site.width - 8, 30, site.top - thick - 2, dark);
    for (const s of [-1, 1]) slab(site, s * (site.width / 2 - 12), front + site.depth / 2 + 30, 0, 20, site.depth - 60, site.top - thick - 2, face);
    for (let i = 0; i < many; i++) {
      const x = (i + 0.5) * each - site.width / 2;
      slab(site, x, front + 34, foot, each - 4, 20, h - 6, face);
      slab(site, x + (i % 2 ? -1 : 1) * (each / 2 - 45), front + 8, foot + h - 230, 10, 10, 170, bar);
    }
  },
  /** Listones en la pared. `rows`: [altura del centro, alto]; `tint`; `shift` en X. */
  rails(site, p) {
    const wood = site.own(site.material("teak").clone()), width = Math.min(site.width * 0.8, 1500);
    wood.color.set(text(p, "tint", "#8f7a68"));
    (p.rows as [number, number][] | undefined ?? [[352, 74]]).forEach(([h, tall], i) => {
      const size = new Vector3(width, 20, tall), o = new Mesh(site.own(grain(new RoundedBoxGeometry(size.x, size.y, size.z, 2, 2), size, 90 + i, 1 / 1000)), wood);
      o.position.set(number(p, "shift", 0), site.wall - 11, site.top + h);
      o.receiveShadow = true;
      site.group.add(o);
    });
  },
  /** Terreno hasta el horizonte, un poco más bajo que las losas. `tint`. */
  lawn(site, p) { slab(site, 0, 0, -120, 34000, 34000, 106, mottled(site, text(p, "tint", "#7d9246"), 17, 9, 654)); },
  /** Losas de lado a lado del espacio libre. `tint`; `row`, su fondo. */
  paving(site, p) {
    const stone = mottled(site, text(p, "tint", "#bbb5a5"), 0.85, 2, 655), random = seed(656), row = number(p, "row", 545), width = site.room.half / 4;
    for (let i = -4; i < 4; i++) {
      for (let j = 0; j < 7; j++) slab(site, (i + 0.5) * width, site.room.back - (j + 0.5) * row, -90, width - 2, row - 2, 90, stone).rotation.z = random() < 0.5 ? Math.PI : 0;
    }
  },
  /** Valla de tablas. `behind`, distancia tras el espacio libre; `half`, medio largo; `height`; `material` y `rail`. */
  fence(site, p) {
    const boards = site.material(text(p, "material", "weathered_teak")), rail = site.material(text(p, "rail", "dark_cedar")), random = seed(657), y = site.room.back + number(p, "behind", 3100), half = number(p, "half", 6500), height = number(p, "height", 997);
    for (let x = -half; x <= half; x += 145) {
      const h = height + random() * 30, plank = slab(site, x, y, -14, 139, 40, h, boards);
      plank.geometry = site.own(grain(plank.geometry, new Vector3(139, 40, h), Math.floor(random() * 5000)));
      plank.rotation.y = (random() - 0.5) * 0.006;
    }
    for (const h of [0.226, 0.833]) slab(site, 0, y - 40, h * height, half * 2 + 200, 60, 80, rail);
  },
  /** Árbol, arbustos, hiedra, flores y hierba entre el espacio libre y la valla. `behind`, como en fence; `bark`. */
  planting(site, p) {
    planting(site.group, site.room.back, site.room.back + number(p, "behind", 3100), site.own(new MeshStandardMaterial({ color: text(p, "bark", "#64503c") })), site.trash);
  },
};
