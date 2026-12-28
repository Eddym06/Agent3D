/** Impresoras con modelo propio. Las demás se dibujan con la genérica de `rig.ts`. Se construyen en `modelos/` y se comprimen con `modelos/empaquetar.mjs`. */
import { type BufferAttribute, CatmullRomCurve3, CubicBezierCurve3, type Group, TubeGeometry, Vector3 } from "three";
import type { Kit } from "../making/machines";
import { loadModel } from "../making/models";
import a1 from "./models/bambu-a1.glb?url";
import a1mini from "./models/bambu-a1-mini.glb?url";
import p1s from "./models/bambu-p1s.glb?url";
import k1 from "./models/creality-k1.glb?url";
import ender from "./models/creality-ender-3-v3.glb?url";
import mk4s from "./models/prusa-mk4s.glb?url";
import { buildPrinter, type Printer, rigged } from "./rig";
import type { Report } from "./sim";

type Point = [number, number, number];
interface Model {
  url: string;
  closed?: boolean;
  /** Tubo de filamento flexible: racor del cabezal, medido desde la boquilla, y punto fijo de la máquina con la dirección en que sale. Sin `length` se desliza por el racor fijo y sube como mucho `rise`: cabe bajo una tapa. */
  tube?: { head: Point; fixed: Point; out: Point; length?: number; rise?: number; /** Filamento al aire, sin tubo: su color. */ bare?: string };
}

const MODELS: Record<string, Model> = {
  "Bambu Lab A1": { url: a1, tube: { head: [5.2, 2.6, 84], fixed: [95, 74, 436], out: [-1, -0.25, 0.35], length: 470 } },
  "Bambu Lab A1 mini": { url: a1mini, tube: { head: [5, 2.4, 83], fixed: [151, 49, 363], out: [-0.2, 0, 1], length: 420 } },
  "Bambu Lab P1S": { url: p1s, closed: true, tube: { head: [0, -2, 73], fixed: [-40, 192, 386], out: [0, -1, 0.15], rise: 45 } },
  "Creality K1": { url: k1, closed: true, tube: { head: [-6.5, -1.5, 86], fixed: [0, 162, 418], out: [0, -1, 0.1], rise: 32 } },
  "Prusa MK4S": { url: mk4s, tube: { head: [-2, 4, 95], fixed: [-70, 109, 484], out: [0, -0.3, -1], rise: 70, bare: "#c94f19" } },
  "Creality Ender-3 V3": { url: ender, tube: { head: [0, 0, 81], fixed: [-112, 79, 485], out: [1, -0.2, 0], length: 480 } },
};

export const hasModel = (name: string) => name in MODELS;

/** Curva de largo fijo entre dos puntos: sale recta de cada racor y se abomba con lo que sobra. */
export function hose(a: Vector3, up: Vector3, b: Vector3, out: Vector3, length = 0, rise = 45): CubicBezierCurve3 {
  const make = (k: number) => new CubicBezierCurve3(a, a.clone().addScaledVector(up, k), b.clone().addScaledVector(out, k), b);
  if (!length) return make(Math.min(rise * 2.2, a.distanceTo(b) * 0.6));
  let lo = 0, hi = length * 1.5;
  for (let i = 0; i < 14; i++) { const k = (lo + hi) / 2; if (make(k).getLength() < length) lo = k; else hi = k; }
  return make(lo);
}

/** El modelo de esa impresora, o la genérica si no hay uno o no se pudo cargar. */
export async function loadPrinter(kit: Kit, machine: Report["machine"]): Promise<Printer> {
  const model = MODELS[machine.name];
  if (!model) return buildPrinter(kit, machine);
  let scene: Group;
  try { scene = await loadModel(kit, model.url); } catch { return buildPrinter(kit, machine); }
  const part = (name: string) => scene.getObjectByName(name) as Group, plate = part("plate"), head = part("head"), beam = part("beam");
  const printer = { ...rigged(machine, scene, plate, head, beam, plate.position.z), closed: model.closed };
  const { tube } = model;
  if (!tube) return printer;
  const thick = tube.bare ? 0.9 : 2, line = kit.mesh(new TubeGeometry(new CatmullRomCurve3([new Vector3(), new Vector3(0, 0, 1)]), 48, thick, 8), kit.paint(tube.bare ?? "#e4e4de", 0.35));
  line.frustumCulled = false;
  scene.add(line);
  const up = new Vector3(0, 0, 1), out = new Vector3(...tube.out).normalize(), end = new Vector3(...tube.fixed);
  const lastHead = new Vector3(NaN, NaN, NaN), curHead = new Vector3();
  return {
    ...printer,
    move(at) {
      const p = printer.move(at);
      curHead.set(tube.head[0], tube.head[1], tube.head[2]).add(head.position);
      // Evita reconstruir TubeGeometry en cada micro-movimiento (< 1.5 mm)
      if (lastHead.distanceToSquared(curHead) >= 2.25 || Number.isNaN(lastHead.x)) {
        lastHead.copy(curHead);
        const shape = new TubeGeometry(hose(curHead, up, end, out, tube.length, tube.rise), 48, thick, 8);
        for (const k of ["position", "normal"]) { const to = line.geometry.getAttribute(k) as BufferAttribute; to.copy(shape.getAttribute(k) as BufferAttribute); to.needsUpdate = true; }
        shape.dispose();
      }
      return p;
    },
  };
}
