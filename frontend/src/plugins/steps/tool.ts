/** Con qué se hace un paso que no tiene un gesto grabado: la herramienta sale de su texto y, si no dice nada, de lo que se enrosca. */
import type { Step } from "../../core/contract.gen";

export interface AutoTool { id: string; size: string | null }
const NUT = /\b(tuerca|nut)/i;
/** Inserto metálico para plástico: se mete en caliente. */
export const INSERT = /\binsertos?\b|\bheat[- ]?set\b/i;
/** La M de un nombre: «Tornillo M2,5x10» es 2.5. */
export const metric = (name: string) => Number(/\bM(\d+(?:[.,]\d+)?)/i.exec(name)?.[1]?.replace(",", ".")) || null;
/** La llave de cada rosca: Allen con cabeza alta, Allen con cabeza baja, prisionero, Torx y la de la tuerca. */
const KEYS: Record<string, [string, string, string, string, string]> = {
  2: ["1.5", "1.3", "0.9", "T6", "4"], 2.5: ["2", "1.5", "1.3", "T8", "5"], 3: ["2.5", "2", "1.5", "T10", "5.5"], 4: ["3", "2.5", "2", "T20", "7"], 5: ["4", "3", "2.5", "T25", "8"],
  6: ["5", "4", "3", "T30", "10"], 8: ["6", "5", "4", "T45", "13"], 10: ["8", "6", "5", "T50", "16"], 12: ["10", "8", "6", "T55", "18"],
};
const column = (name: string) => (NUT.test(name) ? 4 : /torx/i.test(name) ? 3 : /prisionero|grub|set\s*screw/i.test(name) ? 2 : /avellanad|abombad|countersunk|flat|button/i.test(name) ? 1 : 0);
/** La llave que le toca a un tornillo o tuerca por su nombre. */
export const keyFor = (name = "", as?: number) => KEYS[String(metric(name) ?? "")]?.[as ?? column(name)] ?? null;
const mm = (text: string) => /(\d+(?:[.,]\d+)?)\s*mm/i.exec(text)?.[1]?.replace(",", ".");
/** Lo que gira un tornillo o una tuerca sin ser un destornillador. */
const TURN: [RegExp, string][] = [
  [/dinamom[eé]trica|torque\s+wrench/i, "torque_wrench"], [/carraca|llave\s+de\s+vaso|ratchet|socket/i, "ratchet"], [/llave\s+(inglesa|ajustable)|adjustable/i, "adjustable_wrench"],
 [/llave\s+(fija|combinada|de\s+boca)|wrench|spanner/i, "combination_wrench"],
];
/** Lo que se hace sin enroscar nada. */
const OTHER: [RegExp, string][] = [
  [/mazo|martillo\s+de\s+goma|mallet/i, "mallet"], [/martillo|hammer/i, "hammer"], [/alicates?\s+de\s+punta|needle/i, "needle_nose"], [/alicate|pliers/i, "pliers"], [/pinzas|tweezers/i, "tweezers"],
  [/\bsoldador|soldering/i, "soldering_iron"], [/c[uú]ter|cutter|knife/i, "cutter"], [/calibre|caliper/i, "caliper"],
];
const find = (list: [RegExp, string][], text: string) => list.find(([r]) => r.test(text))?.[1];

export function autoTool(step: Pick<Step, "turns" | "axis" | "tool"> | undefined, names: readonly string[]): AutoTool | null {
  if (!step || !names.length) return null;
  const text = step.tool ?? "", size = mm(text), bit = /\b(PH[0-3]|T\d{1,2})\b/i.exec(text)?.[1]?.toUpperCase();
  if (/insert/i.test(text) || (!text && names.every((n) => INSERT.test(n)))) return { id: "soldering_iron", size: null };
  if (!step.turns || !step.axis) { const id = find(OTHER, text); return id ? { id, size: null } : null; }
  const turner = find(TURN, text);
  if (turner) return { id: turner, size: size ?? keyFor(names[0], 4) ?? "5.5" };
  if (!text && names.every((n) => NUT.test(n))) return { id: "combination_wrench", size: keyFor(names[0]) ?? "5.5" };
  if (/el[eé]ctric|electric|taladro|drill/i.test(text)) return { id: /taladro|drill/i.test(text) ? "drill" : "electric_screwdriver", size: bit ?? `H${size ?? "2.5"}` };
  // Allen y Torx se aprietan con su llave en ele, aunque el texto hable de destornillador.
  if (bit?.startsWith("T") || /torx/i.test(text) || (!text && names.some((n) => /torx/i.test(n)))) return { id: "torx_key", size: bit ?? keyFor(names[0], 3) ?? "T10" };
  if (bit || /phillips|estrella|cruz/i.test(text)) return { id: "screwdriver_phillips", size: bit ?? "PH1" };
  if (/plan[oa]|ranura|slotted|flat/i.test(text)) return { id: "screwdriver_slotted", size: size ?? "3" };
  return { id: "hex_key", size: size ?? keyFor(names[0]) ?? "2.5" };
}
