/** Banco Producir: preparar los archivos para la máquina. Hoy, impresión 3D: buscar la mejor, orientar, revisar, laminar y recorrer el resultado capa a capa. */
import { Printer } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { BestPanel } from "./Best";
import { LayerBar } from "./LayerBar";
import { messages } from "./messages";
import { CheckPanel, PartsPanel, SlicePanel } from "./panels";
import { Plate } from "./Plate";
import { onPrintEvent, usePrint } from "./state";

const modes = ["produce"];

export default definePlugin({
  id: "print",
  messages,
  onEvent: onPrintEvent,
  modes: () => [{ id: "produce", label: t("print.mode"), icon: Printer, order: 50 }],
  panels: () => [
    { id: "print.plate", slot: "overlay", title: t("print.mode"), order: 10, component: Plate, modes },
    { id: "print.best", slot: "right", title: t("print.best"), order: 1, component: BestPanel, modes },
    { id: "print.parts", slot: "right", title: t("print.parts"), order: 2, component: PartsPanel, modes },
    { id: "print.check", slot: "right", title: t("print.check"), order: 3, component: CheckPanel, modes, folded: true },
    { id: "print.slice", slot: "right", title: t("print.slice"), order: 4, component: SlicePanel, modes, folded: true },
    { id: "print.layers", slot: "bottom", title: t("print.layers"), order: 10, component: LayerBar, modes, when: () => usePrint.getState().path !== null },
  ],
});
