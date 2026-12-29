/** La impresora de Fabricación: los mismos modelos del banco Fabricar. Una abierta, para que se vea crecer la pieza. */
import { Group, Vector3 } from "three";
import { loadPrinter } from "../print/catalog";
import type { Report } from "../print/sim";
import { type Kit, type Rig, shade } from "./machines";

/** Prusa MK4S: la cama va y viene, y el cabezal sube. */
export const MACHINE: Report["machine"] = { name: "Prusa MK4S", structure: "i3", bed: [250, 210, 220], origin: [0, 0], radius: 50, nozzle: 5, rod: 30, assumed: [] };

/** A qué escala: casi siempre la de verdad; si la pieza no cabe, se agranda la máquina. */
export const printerFit = (w: number, d: number, tall: number): number => Math.max(1, ...[w, d, tall].map((x, i) => x / (MACHINE.bed[i]! * 0.92)));

export async function printerModel(k: Kit, w: number, d: number, tall: number): Promise<Rig> {
  const f = printerFit(w, d, tall), printer = await loadPrinter(k, MACHINE), root = new Group(), bed = printer.zero * f, [x, y, z] = MACHINE.bed;
  printer.root.scale.setScalar(f);
  root.add(printer.root, shade(k, x * 2.1 * f, y * 2.1 * f));
  const carried = new Vector3();
  return {
    root, bed, carried, span: new Vector3(x * 1.7 * f, y * 1.7 * f, bed + z * 1.5 * f),
    tool(at) {
      printer.move([at.x / f + x / 2, at.y / f + y / 2, Math.max(0, (at.z - bed) / f)]);
      carried.set(printer.plate.position.x * f, printer.plate.position.y * f, 0);
    },
  };
}
