/** Ajustes entre piezas impresas, en el banco Producir: holgura recomendada, probeta y comparación con las piezas reales. */
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { messages } from "./messages";
import { FitsPanel } from "./Panel";
import { onFitsEvent } from "./state";

export default definePlugin({
  id: "fits",
  messages,
  onEvent: onFitsEvent,
  panels: () => [{ id: "fits.panel", slot: "right", simple: "fold", title: t("fits.title"), order: 6, component: FitsPanel, modes: ["produce"], folded: true }],
});
