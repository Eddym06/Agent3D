/** El centro vertical: la mesa lleva la pieza, el cabezal sube y baja, y un brazo cambia la herramienta con el carrusel. Los movimientos del cambio son los de la máquina; sus tiempos, aproximados. */
import { Group, Matrix4, type Object3D, Vector3 } from "three";
import { type Kit, shade } from "../making/machines";
import { loadModel } from "../making/models";
import haas from "./models/vertical.glb?url";
import type { Change, Shape } from "./state";

/** Medidas del modelo (modelos/haas/ficha.json), mm. */
export const NOSE = 1510, TABLE = 900, REST = 975, GAUGE = 70, SLOTS = 20;
const JAW = 17.8, HALF = 280, DROP = 115, PIVOT = new Vector3(-HALF, 0, NOSE - 20), DISC = new Vector3(-560, 0, 1860), RING = 260, HINGE = 90;
export const NOZZLES = [[64, 64, 6], [-64, 64, 6], [64, -64, 6], [-64, -64, 6]] as const;

const ease = (x: number) => { const t = Math.min(Math.max(x, 0), 1); return t * t * (3 - 2 * t); };
const step = (u: number, a: number, b: number) => ease((u - a) / (b - a));

/** Qué hace la máquina en la fracción `u` del cambio: 0 = acaba de parar, 1 = vuelve a cortar. */
export function choreography(u: number) {
  return {
    lift: step(u, 0, 0.16) - step(u, 0.84, 1), index: step(u, 0, 0.18), pocket: step(u, 0.08, 0.2) - step(u, 0.8, 0.92),
    reach: step(u, 0.2, 0.3) - step(u, 0.7, 0.8), drop: step(u, 0.3, 0.4) - step(u, 0.58, 0.7), swap: step(u, 0.4, 0.58),
  };
}

/** En qué hueco está cada herramienta antes de cada cambio: el brazo deja la que sale donde estaba la que entra. */
export function pockets(numbers: number[], first: number, changes: Change[]) {
  let held = first;
  const at = new Map<number, number>(), out: { slots: Map<number, number>; held: number }[] = [];
  numbers.filter((n) => n !== first).forEach((n, i) => at.set(n, (i + 1) % SLOTS));
  for (const c of changes) {
    out.push({ slots: new Map(at), held });
    const from = at.get(c.to) ?? 0;
    at.delete(c.to); at.set(held, from); held = c.to;
  }
  out.push({ slots: new Map(at), held });
  return out;
}

export function verticalFit([x, y, z]: number[]): number { return Math.max(1, x! / 850, y! / 350, z! / 350); }

export async function verticalFor(k: Kit, stock: [number, number, number], grip: number, shapes: Shape[], changes: Change[], first: number, model: (k: Kit, t: Shape) => Group) {
  const scene = await loadModel(k, haas), f = verticalFit(stock), root = new Group(), part = (name: string) => scene.getObjectByName(name) as Object3D;
  const table = part("table"), saddle = part("saddle"), vise = part("vise"), jaw = part("jaw"), head = part("head"), holder = part("holder"), arm = part("arm"), carousel = part("carousel"), pocket = part("pocket");
  const other = jaw.clone(), held = grip > 0 && stock[1] / f <= 150 && stock[0] / f <= 400, half = stock[1] / 2 / f, rest = held ? REST : TABLE, down = rest + Math.min(0, grip / f - JAW);
  other.rotation.z = Math.PI;
  scene.add(other);
  vise.visible = jaw.visible = other.visible = held;
  scene.scale.setScalar(f);
  root.add(scene, shade(k, 2600 * f, 2400 * f));

  const spare = Array.from({ length: SLOTS }, (_, i) => { const p = i ? pocket.clone() : pocket; if (i) scene.add(p); p.matrixAutoUpdate = false; return p; });
  const reach = new Map(shapes.map((t) => [t.number, t.stickout])), sets = new Map<number, Group>();
  const numbers = shapes.map((t) => t.number), plan = pockets(numbers.slice(0, SLOTS), first, changes);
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

  const slot = (i: number, turn: number, swing: number) => new Matrix4().makeTranslation(DISC).multiply(new Matrix4().makeRotationX((i / SLOTS) * Math.PI * 2 + turn))
    .multiply(new Matrix4().makeTranslation(0, 0, -RING)).multiply(new Matrix4().makeRotationY(((1 - swing) * Math.PI) / 2));
  const facing = (i: number) => (-i / SLOTS) * Math.PI * 2;
  const near = (a: number, b: number) => a + Math.atan2(Math.sin(b - a), Math.cos(b - a));

  const covers = ["front", "door_l", "door_r"].map(part), offset = new Vector3();
  return {
    root, bed: rest * f, scale: f, span: new Vector3(2300 * f, 2100 * f, 2300 * f), /** La pieza se mueve con la mesa: esto se suma a su sitio. */ offset, nozzles: NOZZLES.map(() => new Vector3()),
    /** Dónde mirar mientras cambia de herramienta. */
    changing: { target: [-250 * f, 0, 1510 * f] as [number, number, number], position: [330 * f, -1250 * f, 1830 * f] as [number, number, number] },
    open(inside: boolean) { for (const c of covers) c.visible = !inside; },
    /** `at`: punta sobre la pieza quieta. `swap`: qué cambio está en marcha y cuánto lleva. `done`: cuántos cambios ya se han hecho. */
    move(at: Vector3, number: number, spin: number, _on: boolean, swap: { i: number; u: number } | null, done: number) {
      const x = -at.x / f, y = -at.y / f;
      offset.set(x * f, y * f, 0);
      saddle.position.y = y;
      table.position.set(x, y, TABLE);
      vise.position.set(x, y, REST);
      jaw.position.set(x, y + half, down); other.position.set(x, y - half, down);
      const c = choreography(swap ? swap.u : 0), change = swap ? changes[swap.i]! : null, before = plan[swap ? swap.i : done]!, after = plan[(swap ? swap.i : done) + 1] ?? before;
      const nose = (n: number) => Math.min(at.z / f + (reach.get(n) ?? 40) / f + GAUGE, NOSE);
      const low = nose(change ? (swap!.u < 0.5 ? change.from : change.to) : number), z = low + (NOSE - low) * (swap ? c.lift : 0);
      head.position.z = z;
      const was = (i: number) => (i > 0 ? facing(plan[i - 1]!.slots.get(changes[i - 1]!.to) ?? 0) : 0), here = change ? facing(before.slots.get(change.to) ?? 0) : was(done);
      const turn = change ? was(swap!.i) + (near(was(swap!.i), here) - was(swap!.i)) * c.index : here;
      carousel.rotation.x = turn;
      const angle = Math.PI / 2 - (Math.PI / 2) * c.reach + (swap && swap.u > 0.4 && swap.u < 0.7 ? Math.PI * c.swap : swap && swap.u >= 0.7 ? Math.PI * c.reach : 0);
      arm.position.set(PIVOT.x, PIVOT.y, PIVOT.z - DROP * c.drop);
      arm.rotation.z = angle;
      const busy = change ? before.slots.get(change.to) ?? 0 : -1, swapped = !!swap && swap.u >= 0.7, slots = swapped ? after.slots : before.slots, inSpindle = change ? (swapped ? change.to : change.from) : number;
      spare.forEach((p, i) => { p.matrix.copy(slot(i, turn, i === busy ? c.pocket : 0)); });
      for (const [n, set] of sets) {
        const carried = change && swap!.u >= 0.3 && swap!.u < 0.7 && (n === change.from || n === change.to);
        if (carried) {
          const a = angle + (n === change.from ? 0 : Math.PI);
          set.matrix.makeTranslation(PIVOT.x + Math.cos(a) * HALF, PIVOT.y + Math.sin(a) * HALF, NOSE - DROP * c.drop);
        } else if (n === inSpindle) set.matrix.makeTranslation(0, 0, z).multiply(new Matrix4().makeRotationZ(swap ? 0 : -spin));
        else { const i = slots.get(n); set.visible = i !== undefined; if (i !== undefined) set.matrix.copy(slot(i, turn, i === busy ? c.pocket : 0)).multiply(new Matrix4().makeTranslation(0, 0, -HINGE)); continue; }
        set.visible = true;
      }
      this.nozzles.forEach((v, i) => v.set(NOZZLES[i]![0], NOZZLES[i]![1], z + NOZZLES[i]![2]).multiplyScalar(f));
    },
  };
}
