/** Versiones con nombre: guardar, comparar en 3D y restaurar. Los datos y las reglas están en el servidor (versions.*). */
import { BookmarkSimple } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import type { Store } from "../../core/store";
import { useStore } from "../../core/store";
import { CompareBar, CompareStage } from "./Compare";
import { messages } from "./messages";
import { DiffPanel, VersionActions, VersionsPanel } from "./Panel";
import { compare, comparing, onVersionsEvent, useVersions } from "./state";

const modes = ["assemble"];
const hasParts = (s: Store) => Object.keys(s.document?.parts ?? {}).length > 0;

export default definePlugin({
  id: "versions",
  messages,
  onEvent: onVersionsEvent,
  panels: () => [
    { id: "versions.list", slot: "left", title: t("versions.title"), order: 60, folded: true, component: VersionsPanel, actions: VersionActions, when: hasParts },
    { id: "versions.stage", slot: "overlay", title: t("versions.diff"), order: 30, component: CompareStage, modes, when: comparing },
    { id: "versions.diff", slot: "right", title: t("versions.diff"), order: 1, component: DiffPanel, modes, when: comparing },
    { id: "versions.bar", slot: "bottom", title: t("versions.title"), order: 1, component: CompareBar, modes, when: comparing },
  ],
  actions: () => [
    { id: "versions.save", label: t("versions.save"), icon: BookmarkSimple, keys: "mod+shift+s", keywords: "historial copia guardar punto", when: hasParts, run: () => {
      const s = useStore.getState();
      if (!s.ui.left) s.setUi({ left: true });
      if (!s.ui.closedSections.includes("versions.list")) s.toggleSection("versions.list");
      useVersions.setState({ naming: true });
    } },
    { id: "versions.close", label: t("versions.close"), keys: "escape", when: (s) => comparing(s) && !document.querySelector(":popover-open, dialog[open]") && !(s.session?.selection.parts.length ?? 0), run: () => void compare(null) },
  ],
});
