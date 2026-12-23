/** Banco Imprimir: orientar, revisar, laminar y recorrer el resultado capa a capa. */
import { Printer } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { LayerBar } from "./LayerBar";
import { messages } from "./messages";
import { CheckPanel, PartsPanel, SlicePanel } from "./panels";
import { Plate } from "./Plate";
import { usePrint } from "./state";

const modes = ["print"];

export default definePlugin({
  id: "print",
  messages,
  modes: () => [{ id: "print", label: t("print.mode"), icon: Printer, order: 50 }],
  panels: () => [
    { id: "print.plate", slot: "overlay", title: t("print.mode"), order: 10, component: Plate, modes },
    { id: "print.parts", slot: "right", title: t("print.parts"), order: 10, component: PartsPanel, modes },
    { id: "print.check", slot: "right", title: t("print.check"), order: 20, component: CheckPanel, modes },
    { id: "print.slice", slot: "right", title: t("print.slice"), order: 30, component: SlicePanel, modes },
    { id: "print.layers", slot: "bottom", title: t("print.layers"), order: 10, component: LayerBar, modes, when: () => usePrint.getState().path !== null },
  ],
});
