/** Impresora genérica con las medidas del perfil: cama, alto, tamaño del cabezal y distancia a la barra. No es el modelo de ninguna marca. */
import { Group, type MeshStandardMaterial, Vector3 } from "three";
import { box, type Kit, turned } from "../making/machines";
import type { Report } from "./sim";

/** Altura de la cama sobre el suelo, en mm. */
const FLOOR = 62;

export interface Printer { root: Group; /** Va con la cama: aquí se cuelga lo impreso, con el origen en el centro de la cama. */ plate: Group; /** Altura de la cama con Z = 0. */ zero: number; /** Cerrada: se mira por la puerta. */ closed?: boolean; move(at: [number, number, number]): Vector3 }

export function buildPrinter(k: Kit, { structure, bed: [w, d, h], origin, radius, nozzle, rod }: Report["machine"]): Printer {
  const body = k.paint("#8b918f", 0.6, 0.05), dark = k.paint("#26292b", 0.6, 0.3), steel = k.paint("#a7adb2", 0.3, 0.9), sheet = k.paint("#4b4740", 0.85, 0.15), brass = k.paint("#b59a55", 0.35, 0.8), rubber = k.paint("#1c1e1f", 0.85);
  const root = new Group(), plate = new Group(), head = new Group(), beam = new Group();
  const add = (to: Group, x: number, y: number, z: number, m: MeshStandardMaterial, at: [number, number, number], r = 3) => to.add(k.mesh(box(x, y, z, r), m, ...at));
  const back = Math.min(Math.max(radius * 0.75, 38), 60), wide = Math.min(Math.max(radius * 0.8, 36), 48), side = w / 2 + 64;

  // Cama: su cara de arriba es z = 0 del recorrido.
  add(plate, w + 8, d + 8, 1.6, sheet, [0, 0, -0.85], 0.7);
  add(plate, w + 4, d + 4, 5, dark, [0, 0, -4.2], 1.5);
  add(plate, w * 0.55, d * 0.55, 10, steel, [0, 0, -11.5], 2);

  // Cabezal, con la punta de la boquilla en el origen.
  const tip = Math.max(nozzle, 3);
  head.add(k.mesh(turned([[0, 0], [0.45, 0], [2.6, tip * 0.6], [3.6, tip * 0.6], [3.6, tip], [0, tip]], 32), brass));
  add(head, 18, 14, 9, steel, [0, 3, tip + 4.5], 1.5);
  add(head, 11, 11, 10, steel, [0, 3, tip + 13], 1);
  add(head, wide, 36, 46, dark, [0, 14, tip + 41], 5);
  add(head, wide * 0.7, 3, 26, body, [0, -4, tip + 43], 1.4);
  for (const x of [-1, 1]) head.add(k.mesh(box(7, 16, 22, 2).rotateY(x * 0.45), dark, x * 17, 12, tip + 11));
  add(head, wide * 0.8, back, 26, steel, [0, back / 2 + 16, rod + 16], 3);
  add(beam, 2 * side, 20, 24, steel, [0, back + 14, rod + 15], 3);
  root.add(plate, head, beam);

  if (structure === "corexy") {
    const tall = FLOOR + h + rod + 70, deep = d / 2 + 74;
    add(root, 2 * side + 40, 2 * deep + 40, 26, body, [0, 0, 13], 6);
    for (const x of [-1, 1]) {
      for (const y of [-1, 1]) add(root, 24, 24, tall, body, [x * (side + 8), y * (deep + 8), tall / 2], 4);
      add(root, 24, 2 * deep, 24, body, [x * (side + 8), 0, tall - 12], 4);
      add(root, 12, 2 * deep, 12, steel, [x * side, 0, FLOOR + h + rod + 15], 2);
      root.add(k.mesh(turned([[0, 26], [5, 26], [5, tall - 24], [0, tall - 24]], 24), steel, x * w * 0.3, d / 2 + 30, 0));
      add(plate, 22, 60, 14, dark, [x * w * 0.3, d / 2 + 6, -13], 3);
    }
    add(root, 2 * side, 24, 24, body, [0, deep + 8, tall - 12], 4); // Solo detrás: delante taparía la boquilla.
  } else {
    const tall = FLOOR + h + rod + 60;
    add(root, 2 * side + 44, 150, 30, body, [0, back + 10, 21], 6);
    add(root, w * 0.62, d + 40, 22, body, [0, 0, 20], 6);
    for (const x of [-1, 1]) {
      add(root, 34, 42, tall, body, [x * (side + 4), back + 14, tall / 2 + 6], 5);
      add(root, 10, d + 24, 8, steel, [x * w * 0.2, 0, 36], 2);
      for (const y of [-1, 1]) add(root, 26, 26, 9, rubber, [x * w * 0.24, y * (d / 2 - 4), 5], 3);
    }
    add(root, 2 * side + 42, 34, 30, body, [0, back + 14, tall], 5);
  }

  return rigged({ structure, bed: [w, d, h], origin }, root, plate, head, beam, structure === "corexy" ? FLOOR + h : FLOOR);
}

/** Mueve las partes. `zero` es la altura de la cama sobre el suelo con Z = 0. */
export function rigged({ structure, bed: [w, d], origin }: Pick<Report["machine"], "structure" | "bed" | "origin">, root: Group, plate: Group, head: Group, beam: Group, zero: number): Printer {
  const at3 = new Vector3(), core = structure === "corexy";
  return {
    root, plate, zero,
    move([x, y, z]) {
      const px = x - origin[0] - w / 2, py = y - origin[1] - d / 2;
      if (core) { plate.position.set(0, 0, zero - z); at3.set(px, py, zero); }
      else { plate.position.set(0, -py, zero); at3.set(px, 0, zero + z); }
      head.position.copy(at3);
      beam.position.set(0, core ? at3.y : 0, at3.z);
      return at3;
    },
  };
}
