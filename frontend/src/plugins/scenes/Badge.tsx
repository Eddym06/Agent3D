import { PencilLine, WaveSine } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import type { Basis } from "./frames";

/** Procedencia de un movimiento. Siempre icono, palabra y trazo: relleno si se calculó, discontinuo si se dibujó. */
export function Badge({ basis, short }: { basis: Basis | "mixed" | "static"; short?: boolean }) {
  if (basis === "static") return null;
  if (basis === "mixed") return <><Badge basis="simulated" short={short} /><Badge basis="illustrated" short={short} /></>;
  const Icon = basis === "simulated" ? WaveSine : PencilLine;
  return <span className="scenes-badge" data-basis={basis} data-tip={t(`scenes.${basis}Tip`)}><Icon size={12} aria-hidden /><span className={short ? "sr-only" : undefined}>{t(`scenes.${basis}`)}</span></span>;
}
