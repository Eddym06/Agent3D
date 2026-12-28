/** Qué parte de un cable se ve. Aparte del visor: también lo usa la página del celular. */
import type { Cable, Step } from "../../core/contract.gen";
import type { Doc } from "../../core/store";

/** Cuánto se ve de un cable, de 0 a 1, según el banco y el paso. */
export function shownShare(cable: Pick<Cable, "id" | "points">, doc: Pick<Doc, "parts" | "steps">, mode: string, now: { index: number; phase: number } | null): number {
  const own = cable.points.map((p) => p.anchor?.part).filter((p): p is string => !!p && !!doc.parts[p]);
  // En la cama de impresión y en Resistencia las piezas no están montadas.
  if (mode === "produce" || mode === "strength" || (own.length > 0 && own.every((p) => !doc.parts[p]!.visible))) return 0;
  if (!now) return 1;
  const steps = doc.steps as Step[], mine = steps.findIndex((s) => s.cables?.includes(cable.id));
  if (mine >= 0) return mine < now.index ? 1 : mine > now.index ? 0 : now.phase;
  const placed = new Set(steps.slice(0, now.index + 1).flatMap((s) => s.parts)), pending = new Set(steps.flatMap((s) => s.parts));
  return own.every((p) => placed.has(p) || !pending.has(p)) ? 1 : 0;
}
