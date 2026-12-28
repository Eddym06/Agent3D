/** Con qué se aprieta un paso que atornilla y no tiene un gesto grabado: nadie enrosca un tornillo con los dedos. */
import type { Step } from "../../core/contract.gen";

export interface AutoTool { id: string; size: string }
const NUT = /\b(tuerca|nut)/i, WRENCH = /llave\s+(fija|combinada|de\s+boca|de\s+vaso|inglesa)|wrench|spanner/i;
const mm = (text: string) => /(\d+(?:[.,]\d+)?)\s*mm/i.exec(text)?.[1]?.replace(",", ".");

/** La herramienta sale del texto del paso; si no lo dice, de lo que se enrosca. null si no hay nada que enroscar. */
export function autoTool(step: Pick<Step, "turns" | "axis" | "tool"> | undefined, names: readonly string[]): AutoTool | null {
  if (!step?.turns || !step.axis || !names.length) return null;
  const text = step.tool ?? "", size = mm(text), bit = /\b(PH[0-3]|T\d{1,2})\b/i.exec(text)?.[1]?.toUpperCase();
  if (WRENCH.test(text) || (!text && names.every((n) => NUT.test(n)))) return { id: "combination_wrench", size: size ?? "5.5" };
  if (bit?.startsWith("T") || /torx/i.test(text)) return { id: "screwdriver_torx", size: bit ?? "T10" };
  if (bit || /phillips|estrella|cruz/i.test(text)) return { id: "screwdriver_phillips", size: bit ?? "PH1" };
  if (/plan[oa]|ranura|slotted|flat/i.test(text)) return { id: "screwdriver_slotted", size: size ?? "3" };
  // Los tornillos de Agent3D llevan hexágono interior: un destornillador con punta Allen.
  return { id: "screwdriver_phillips", size: `H${size ?? "2.5"}` };
}
