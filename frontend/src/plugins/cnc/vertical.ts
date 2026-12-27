/** El centro vertical: la mesa lleva la pieza, el cabezal sube y baja, y el carrusel se acerca al husillo para cambiarle la herramienta. Los movimientos del cambio son los de la máquina; sus tiempos, aproximados. */
import { Group, Matrix4, type Object3D, Vector3 } from "three";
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

/** Qué hace la máquina en la fracción `u` del cambio: 0 = acaba de parar, 1 = vuelve a cortar. */
export function choreography(u: number) {
  return { /** Va a la altura de cambio. */ rise: step(u, 0, 0.14) - step(u, 0.86, 1), shuttle: step(u, 0.12, 0.28) - step(u, 0.72, 0.88), /** Sube y suelta. */ clear: step(u, 0.3, 0.4) - step(u, 0.6, 0.7), index: step(u, 0.4, 0.6) };
}
/** Desde y hasta cuándo no lleva herramienta el husillo. */
export const BARE = [0.3, 0.7] as const;

/** Giro del carrusel que pone el hueco `i` mirando al husillo. Cada herramienta vuelve siempre a su hueco. */
export const facing = (i: number) => (-i / SLOTS) * Math.PI * 2;

export function verticalFit([x, y, z]: number[]): number { return Math.max(1, x! / 850, y! / 350, z! / 250); }

export async function verticalFor(k: Kit, stock: [number, number, number], grip: number, shapes: Shape[], changes: Change[], model: (k: Kit, t: Shape) => Group) {
  const scene = await loadModel(k, haas), f = verticalFit(stock), root = new Group(), part = (name: string) => scene.getObjectByName(name) as Object3D;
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
  holder.visible = false;

  const near = (a: number, b: number) => a + Math.atan2(Math.sin(b - a), Math.cos(b - a));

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
      for (const [n, set] of sets) {
        if (n === inSpindle) set.matrix.makeTranslation(0, 0, z).multiply(new Matrix4().makeRotationZ(swap ? 0 : -spin));
        else set.matrix.makeTranslation(carousel.position.x, 0, SWAP).multiply(new Matrix4().makeRotationZ(turn - facing(slots.get(n)!))).multiply(new Matrix4().makeTranslation(RING, 0, 0));
      }
      this.nozzles.forEach((v, i) => v.set(NOZZLES[i]![0], NOZZLES[i]![1], z + NOZZLES[i]![2]).multiplyScalar(f));
    },
  };
}
