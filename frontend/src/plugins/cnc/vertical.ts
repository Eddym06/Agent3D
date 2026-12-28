/** El centro vertical: la mesa lleva la pieza, el cabezal sube y baja, y el carrusel se acerca al husillo para cambiarle la herramienta. Los movimientos del cambio son los de la máquina; sus tiempos, aproximados. */
import { BufferAttribute, CanvasTexture, Group, Matrix4, Mesh, MeshStandardMaterial, type Object3D, RepeatWrapping, Vector3 } from "three";
import { type Kit, shade } from "../making/machines";
import { loadModel } from "../making/models";
import haas from "./models/vertical.glb?url";
import type { Change, Shape } from "./state";

/** Medidas del modelo (modelos/haas/ficha.json), mm. */
export const NOSE = 1510, TABLE = 900, REST = 975, GAUGE = 70, SLOTS = 20;
/** `SWAP`: altura del cono con el carrusel puesto. El cabezal sube de ahí a `NOSE` para soltar la herramienta. */
const JAW = 17.8, SWAP = 1395, PARK = -690, TRAVEL = 400, RING = 290;
export const NOZZLES = [[64, 64, 6], [-64, 64, 6], [64, -64, 6], [-64, -64, 6]] as const;

const ease = (x: number) => { const t = Math.min(Math.max(x, 0), 1); return t * t * (3 - 2 * t); };
const step = (u: number, a: number, b: number) => ease((u - a) / (b - a));

/** Qué hace la máquina en la fracción `u` del cambio: 0 = acaba de parar, 1 = vuelve a cortar.
 *  Secuencia estricta sin solapar ejes (como un paraguas Haas real):
 *  sube a altura de cambio + orienta husillo (M19) → entra carrusel → sube cabezal y suelta → gira carrusel → baja y agarra → sale carrusel → baja a cortar. */
export function choreography(u: number) {
  return {
    /** Va a la altura de cambio. */
    rise: step(u, 0, 0.14) - step(u, 0.86, 1),
    /** El carrusel entra solo cuando Z ya llegó a la altura de cambio y sale antes de que Z vuelva a bajar. */
    shuttle: step(u, 0.15, 0.29) - step(u, 0.71, 0.85),
    /** Sube y suelta el cono. */
    clear: step(u, 0.31, 0.41) - step(u, 0.59, 0.69),
    /** Gira el carrusel con el cabezal arriba. */
    index: step(u, 0.42, 0.58),
  };
}
/** Desde y hasta cuándo no lleva herramienta el husillo. */
export const BARE = [0.31, 0.69] as const;

/** Coordenadas de textura para una malla que no las trae: cada vértice se proyecta por el eje al que más mira. `tile` son los mm de una unidad. */
export function boxUv(mesh: Mesh, tile: number) {
  const g = mesh.geometry, at = g.getAttribute("position"), n = g.getAttribute("normal"), uv = new Float32Array(at.count * 2), scale = mesh.getWorldScale(new Vector3());
  for (let i = 0; i < at.count; i++) {
    const x = (at.getX(i) * scale.x) / tile, y = (at.getY(i) * scale.y) / tile, z = (at.getZ(i) * scale.z) / tile, a = Math.abs(n.getX(i)), b = Math.abs(n.getY(i)), c = Math.abs(n.getZ(i));
    uv[2 * i] = a >= b && a >= c ? y : x;
    uv[2 * i + 1] = c > a && c > b ? y : z;
  }
  g.setAttribute("uv", new BufferAttribute(uv, 2));
}

/** Texturas PBR ligeras en memoria para dar grano de acero cepillado y fundición sin engordar el GLB. */
function enhanceMaterials(k: Kit, root: Object3D) {
  if (typeof document === "undefined") return;
  const makeTex = (draw: (ctx: CanvasRenderingContext2D, s: number) => void, rep = 4) => {
    const s = 128, c = document.createElement("canvas");
    c.width = c.height = s;
    draw(c.getContext("2d")!, s);
    const t = k.keep(new CanvasTexture(c));
    t.wrapS = t.wrapT = RepeatWrapping;
    t.repeat.set(rep, rep);
    return t;
  };
  const brushed = makeTex((ctx, s) => {
    ctx.fillStyle = "#808080"; ctx.fillRect(0, 0, s, s);
    for (let y = 0; y < s; y++) {
      const v = 108 + ((y * 37) % 42);
      ctx.fillStyle = `rgb(${v},${v},${v})`;
      ctx.fillRect(0, y, s, 1);
    }
  }, 6);
  const grain = makeTex((ctx, s) => {
    const img = ctx.createImageData(s, s);
    for (let i = 0; i < img.data.length; i += 4) {
      const v = 112 + (((i * 2654435761) >>> 24) % 32);
      img.data[i] = img.data[i + 1] = img.data[i + 2] = v; img.data[i + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
  }, 8);
  root.traverse((o) => {
    if (!(o instanceof Mesh) || !(o.material instanceof MeshStandardMaterial)) return;
    const n = o.material.name;
    // Casi todo el modelo viene sin coordenadas de textura, y sin ellas el grano no se ve.
    if (["groundSteel", "shellCharcoal", "castIron"].includes(n) && !o.geometry.hasAttribute("uv")) boxUv(o, 400);
    if (n === "groundSteel") { o.material.bumpMap = brushed; o.material.bumpScale = 0.35; o.material.roughness = 0.24; o.material.needsUpdate = true; }
    else if (n === "shellCharcoal" || n === "castIron") { o.material.bumpMap = grain; o.material.bumpScale = 0.45; o.material.needsUpdate = true; }
  });
}

/** Huecos libres que llevan un portaherramientas vacío, con `used` ocupados desde el primero. */
export const spareSlots = (used: number) => [2, 4, 6, 8, 10, 12, 14, 16, 18].filter((s) => s >= used);

/** El mismo giro por el camino corto: entre -π y π. */
export const shortest = (a: number) => Math.atan2(Math.sin(a), Math.cos(a));

/** Giro del carrusel que pone el hueco `i` mirando al husillo. Cada herramienta vuelve siempre a su hueco. */
export const facing = (i: number) => (-i / SLOTS) * Math.PI * 2;

export function verticalFit([x, y, z]: number[]): number { return Math.max(1, x! / 850, y! / 350, z! / 250); }

export async function verticalFor(k: Kit, stock: [number, number, number], grip: number, shapes: Shape[], changes: Change[], model: (k: Kit, t: Shape) => Group) {
  const scene = await loadModel(k, haas), f = verticalFit(stock), root = new Group(), part = (name: string) => scene.getObjectByName(name) as Object3D;
  enhanceMaterials(k, scene);
  const table = part("table"), saddle = part("saddle"), vise = part("vise"), jaw = part("jaw"), head = part("head"), holder = part("holder"), shuttle = part("shuttle"), carousel = part("carousel");
  const other = jaw.clone(), held = grip > 0 && stock[1] / f <= 150 && stock[0] / f <= 400, half = stock[1] / 2 / f, rest = held ? REST : TABLE, down = rest + Math.min(0, grip / f - JAW);
  other.rotation.z = Math.PI;
  scene.add(other);
  vise.visible = jaw.visible = other.visible = held;
  scene.scale.setScalar(f);
  root.add(scene, shade(k, 2600 * f, 2400 * f));

  const reach = new Map(shapes.map((t) => [t.number, t.stickout])), sets = new Map<number, Group>();
  const slots = new Map(shapes.slice(0, SLOTS).map((t, i) => [t.number, i]));
  for (const t of shapes.slice(0, SLOTS)) {
    const set = new Group(), body = holder.clone(), tool = model(k, t);
    body.position.set(0, 0, 0);
    tool.scale.setScalar(1 / f);
    tool.position.z = -GAUGE - t.stickout / f;
    set.add(body, tool);
    set.matrixAutoUpdate = false;
    scene.add(set);
    sets.set(t.number, set);
  }
  // En algunos huecos libres, portaherramientas vacíos: una herramienta que el programa no lleva haría creer que está montada.
  for (const slot of spareSlots(slots.size)) {
    const body = holder.clone(), a = -facing(slot);
    body.position.set(Math.cos(a) * RING, Math.sin(a) * RING, 0);
    carousel.add(body);
  }
  holder.visible = false;

  const near = (a: number, b: number) => a + shortest(b - a);
  const covers = ["front", "door_l", "door_r"].map(part), offset = new Vector3();
  return {
    root, bed: rest * f, scale: f, span: new Vector3(2300 * f, 2100 * f, 2300 * f), /** La pieza se mueve con la mesa: esto se suma a su sitio. */ offset, nozzles: NOZZLES.map(() => new Vector3()),
    /** Dónde mirar mientras cambia de herramienta. */
    changing: { target: [-240 * f, 0, 1400 * f] as [number, number, number], position: [120 * f, -1500 * f, 1640 * f] as [number, number, number] },
    open(inside: boolean) { for (const c of covers) c.visible = !inside; },
    /** `at`: punta sobre la pieza quieta. `swap`: qué cambio está en marcha y cuánto lleva. */
    move(at: Vector3, number: number, spin: number, _on: boolean, swap: { i: number; u: number } | null) {
      const x = -at.x / f, y = -at.y / f;
      offset.set(x * f, y * f, 0);
      saddle.position.y = y;
      table.position.set(x, y, TABLE);
      vise.position.set(x, y, REST);
      jaw.position.set(x, y + half, down); other.position.set(x, y - half, down);
      const c = choreography(swap ? swap.u : 0), change = swap ? changes[swap.i]! : null, u = swap?.u ?? 0;
      const nose = (n: number) => Math.min(at.z / f + (reach.get(n) ?? 40) / f + GAUGE, NOSE), at0 = (n: number) => facing(slots.get(n) ?? 0);
      const low = nose(change ? (u < 0.5 ? change.from : change.to) : number), z = low + (SWAP - low) * c.rise + (NOSE - SWAP) * c.clear;
      const turn = change ? at0(change.from) + (near(at0(change.from), at0(change.to)) - at0(change.from)) * c.index : at0(number);
      const inSpindle = !change ? number : u < BARE[0] ? change.from : u >= BARE[1] ? change.to : null;
      head.position.z = z;
      shuttle.position.x = carousel.position.x = PARK + TRAVEL * c.shuttle;
      carousel.rotation.z = turn;
      // El husillo se orienta (M19) antes de soltar y vuelve a su giro al bajar, sin saltos y por el camino corto.
      const spindleRot = swap ? shortest(-spin) * (1 - step(u, 0, 0.14) + step(u, 0.86, 1)) : -spin;
      for (const [n, set] of sets) {
        if (n === inSpindle) set.matrix.makeTranslation(0, 0, z).multiply(new Matrix4().makeRotationZ(spindleRot));
        else set.matrix.makeTranslation(carousel.position.x, 0, SWAP).multiply(new Matrix4().makeRotationZ(turn - facing(slots.get(n)!))).multiply(new Matrix4().makeTranslation(RING, 0, 0));
      }
      this.nozzles.forEach((v, i) => v.set(NOZZLES[i]![0], NOZZLES[i]![1], z + NOZZLES[i]![2]).multiplyScalar(f));
    },
  };
}
