/** Banco Producir: preparar los archivos para la máquina. Aquí, impresión 3D (la fresadora está en `cnc`): buscar la mejor, orientar, revisar, laminar y recorrer el resultado capa a capa. */
import { Printer } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { isMill } from "../cnc/state";
import { BestPanel } from "./Best";
import { LayerBar } from "./LayerBar";
import { SimPanel } from "./Machine";
import { messages } from "./messages";
import { CheckPanel, PartsPanel, SlicePanel } from "./panels";
import { Plate } from "./Plate";
import { closeSim, onSimEvent } from "./sim";
import { onPrintEvent, usePrint } from "./state";

const modes = ["produce"], when = () => !isMill();

export default definePlugin({
  id: "print",
  messages,
  onEvent: (e) => { if (e.type === "project.opened") closeSim(); onPrintEvent(e); onSimEvent(e); },
  modes: () => [{ id: "produce", label: t("print.mode"), icon: Printer, order: 50 }],
  panels: () => [
    { id: "print.plate", slot: "overlay", title: t("print.mode"), order: 10, component: Plate, modes, when },
    { id: "print.best", slot: "right", title: t("print.best"), order: 1, component: BestPanel, modes, when },
    { id: "print.sim", slot: "right", title: t("print.simTitle"), order: 2, component: SimPanel, modes, when },
    { id: "print.parts", slot: "right", simple: "fold", title: t("print.parts"), order: 3, component: PartsPanel, modes, when },
    { id: "print.check", slot: "right", simple: "fold", title: t("print.check"), order: 4, component: CheckPanel, modes, when, folded: true },
    { id: "print.slice", slot: "right", simple: "fold", title: t("print.slice"), order: 5, component: SlicePanel, modes, when, folded: true },
    { id: "print.layers", slot: "bottom", title: t("print.layers"), order: 10, component: LayerBar, modes, when: () => !isMill() && usePrint.getState().path !== null },
  ],
});
