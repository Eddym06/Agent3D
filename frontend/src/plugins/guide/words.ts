/** Textos que comparten el panel y la hoja. */
import { t } from "../../core/i18n";
import type { Change, Guide, Supply } from "./state";

export const supplyName = (s: Supply | null) => t(s === null ? "guide.undecided" : s === "print" ? "guide.printPart" : `guide.${s}`);
/** «A», «B» y 3 más. */
export function names(list: string[], limit = 4): string {
  const shown = list.slice(0, limit).join(", ");
  return list.length > limit ? t("guide.more", { names: shown, n: String(list.length - limit) }) : shown;
}
export const changeText = (c: Change) => t(`guide.change.${c.what}.${c.how}`, { names: names(c.names) });
export const missingText = (m: Guide["missing"][number], limit?: number) => t(`guide.missing.${m.code}`, { names: names(m.names, limit) });
export const day = (iso: string) => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString(document.documentElement.lang || "es", { day: "numeric", month: "long", year: "numeric" }); };
