/** Cables y mangueras como recorrido físico: trazarlos sobre las piezas, medirlos y ver si caben. Sin conexiones eléctricas. */
import { Path } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import type { Store } from "../../core/store";
import { messages } from "./messages";
import { CablesPanel, PanelActions } from "./Panel";
import { Stage } from "./Stage";
import { finish, onCablesEvent, startTrace, stop, undoPoint, useCables } from "./state";

const any = (s: Store) => Object.keys(s.document?.parts ?? {}).length > 0;
const tracing = () => useCables.getState().trace !== null;

export default definePlugin({
  id: "cables",
  messages,
  onEvent: onCablesEvent,
  panels: () => [
    { id: "cables.stage", slot: "overlay", title: t("cables.title"), order: 32, component: Stage },
    { id: "cables.panel", slot: "right", simple: () => false, title: t("cables.title"), order: 60, component: CablesPanel, actions: PanelActions, modes: ["assemble"], when: any, folded: true },
  ],
  actions: () => [
    { id: "cables.trace", label: t("cables.trace"), icon: Path, keywords: "cable manguera tubo hose tube wire recorrido", when: any, run: startTrace },
    { id: "cables.finish", label: t("cables.finish"), keys: "enter", when: () => (useCables.getState().trace?.points.length ?? 0) > 1, run: () => void finish() },
    { id: "cables.undo", label: t("cables.undoPoint"), keys: "backspace", when: () => (useCables.getState().trace?.points.length ?? 0) > 0, run: undoPoint },
    { id: "cables.cancel", label: t("ui.cancel"), keys: "escape", when: () => tracing() || useCables.getState().placing !== null, run: stop },
  ],
});
