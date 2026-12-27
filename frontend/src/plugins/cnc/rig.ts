/** La fresadora con la herramienta de verdad: su diámetro, su punta y lo que sobresale del portaherramientas. */
import { CylinderGeometry, Group, type Object3D, Vector3 } from "three";
import { box, fluted, type Kit, laserRig, shade, turned } from "../making/machines";
import { JAW, laserFit, laserModel, loadModel, millFit, millUrl, REST } from "../making/models";
import type { Shape } from "./state";

export interface CncRig {
  root: Group; bed: number; scale: number; span: Vector3;
  /** Lo que la mesa ha movido la pieza, si se mueve. */ offset?: Vector3;
  /** De dónde sale el refrigerante, en el mundo. */ nozzles?: Vector3[];
  /** Desde dónde se ve el cambio de herramienta. */ changing?: { target: [number, number, number]; position: [number, number, number] };
  /** Quita puertas y frente. */ open?(inside: boolean): void;
  move(at: Vector3, number: number, spin: number, on: boolean, swap: { i: number; u: number } | null, done: number): void;
}

/** Con la punta en el origen y el eje hacia arriba. */
export function toolModel(k: Kit, t: Shape): Group {
  const root = new Group(), r = t.diameter / 2, steel = k.paint("#a7adb2", 0.3, 0.9), ground = k.paint("#c2c7ca", 0.22, 0.95), carbide = k.paint("#b59a55", 0.35, 0.8);
  const edge = Math.min(t.cut_length, t.stickout), rod = (radius: number, from: number) => k.mesh(new CylinderGeometry(radius, radius, Math.max(t.stickout - from, 0.1) + 2, 40).rotateX(Math.PI / 2), steel, 0, 0, from + (Math.max(t.stickout - from, 0.1) + 2) / 2);
  if (t.type === "face") {
    root.add(k.mesh(turned([[0, r * 0.06], [r * 0.82, r * 0.06], [r * 0.96, r * 0.1], [r * 0.9, edge], [r * 0.5, edge * 1.4], [0, edge * 1.4]]), steel), rod(r * 0.42, edge));
    for (let i = 0; i < t.flutes; i++) { const a = (i / t.flutes) * Math.PI * 2, tooth = k.mesh(box(r * 0.2, r * 0.1, r * 0.22, r * 0.01), carbide, Math.cos(a) * r * 0.9, Math.sin(a) * r * 0.9, r * 0.11); tooth.rotation.z = a; root.add(tooth); }
    return root;
  }
  const c = t.type === "ball" ? r : t.type === "bull" ? Math.min(t.corner, r) : 0, cone = t.type === "drill" || t.type === "vee" ? r / Math.tan((t.angle * Math.PI) / 360) : 0;
  if (c > 0 || t.type === "vee") {
    const nose: [number, number][] = c > 0 ? [[0, 0], ...Array.from({ length: 13 }, (_, i): [number, number] => { const a = (i / 12) * (Math.PI / 2); return [r - c + Math.sin(a) * c, c - Math.cos(a) * c]; })] : [[0, 0], [r, cone]];
    root.add(k.mesh(turned([...nose, [r, Math.max(edge, nose.at(-1)![1] + 0.1)]]), ground));
  } else {
    const flutes = k.mesh(fluted(edge, t.type === "drill" ? 2 : t.flutes, edge / (r * (t.type === "drill" ? 6 : 7)), t.type === "drill" ? 0.55 : 0.62, cone), ground);
    flutes.scale.set(r, r, 1);
    root.add(flutes);
  }
  root.add(rod(r * 0.995, edge));
  return root;
}

export async function millFor(k: Kit, stock: [number, number, number], grip: number, shapes: Shape[]) {
  const scene = await loadModel(k, millUrl), f = millFit(stock, stock[2]), bed = REST * f, root = new Group(), part = (name: string) => scene.getObjectByName(name) as Object3D;
  const gantry = part("gantry"), saddle = part("saddle"), spindle = part("spindle"), holder = part("holder"), jaw = part("jaw"), other = jaw.clone();
  other.rotation.z = Math.PI;
  scene.add(other);
  scene.scale.setScalar(f);
  const down = REST + Math.min(0, grip / f - JAW), half = stock[1] / 2 / f;
  jaw.position.set(0, half, down); other.position.set(0, -half, down);
  jaw.visible = other.visible = grip > 0;
  const tools = new Map(shapes.map((t) => [t.number, { model: toolModel(k, t), reach: t.stickout }]));
  root.add(scene, shade(k, 860 * f, 740 * f), ...[...tools.values()].map((t) => t.model));
  return {
    root, bed, scale: f, span: new Vector3(840 * f, 740 * f, 640 * f),
    /** Punta en el mundo, herramienta puesta y giro acumulado. */
    move(at: Vector3, number: number, spin: number) {
      const now = tools.get(number), y = at.y / f, up = (at.z + (now?.reach ?? 40)) / f;
      gantry.position.y = saddle.position.y = y;
      saddle.position.x = at.x / f;
      spindle.position.set(at.x / f, y, up); holder.position.copy(spindle.position);
      holder.rotation.z = -spin;
      for (const [n, t] of tools) t.model.visible = n === number;
      if (now) { now.model.position.copy(at); now.model.rotation.z = -spin; }
    },
  };
}

/** El láser, con el haz encendido solo donde lo enciende el programa. */
export async function laserFor(k: Kit, stock: [number, number, number]) {
  const rig = await laserModel(k, ...stock).catch(() => laserRig(k, stock[0], stock[1]));
  return { root: rig.root, bed: rig.bed, scale: laserFit(...stock), span: rig.span, move(at: Vector3, _number: number, _spin: number, on: boolean) { rig.tool(at, 0, 0, on); } };
}
