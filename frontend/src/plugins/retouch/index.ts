/** Retoques de piezas STEP, en Ensamblar: agujeros, bordes, caras y cortes, con el antes a la vista. Las reglas están en el servidor (shape.*). */
import { Wrench } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { type Store, useStore } from "../../core/store";
import { messages } from "./messages";
import { RetouchPanel } from "./Panel";
import "./retouch.css";
import { RetouchStage } from "./Stage";
import { drop, hasList, listen, useRetouch, watch } from "./state";

const modes = ["assemble"];
const here = (s: Store) => s.session?.mode === "assemble" && Object.keys(s.document?.parts ?? {}).length > 0;

export default definePlugin({
  id: "retouch",
  messages,
  onScene: (scene) => { const a = watch(), b = listen(scene); return () => { a(); b(); }; },
  panels: () => [
    { id: "retouch.panel", slot: "right", simple: hasList, simpleOrder: 9.5, title: t("retouch.title"), order: 13, component: RetouchPanel, modes, when: here },
    { id: "retouch.stage", slot: "overlay", title: t("retouch.title"), order: 31, component: RetouchStage, modes, when: here },
  ],
  actions: () => [
    { id: "retouch.open", label: t("retouch.title"), icon: Wrench, keywords: "agujero taladro redondeo chaflan cortar editar step hole fillet split", when: here, run: () => {
      const s = useStore.getState();
      if (!s.ui.right) s.setUi({ right: true });
      requestAnimationFrame(() => document.querySelector(".retouch")?.scrollIntoView({ block: "center", behavior: "smooth" }));
    } },
    { id: "retouch.cancel", label: t("retouch.cancel"), keys: "escape", when: () => !!(useRetouch.getState().draft || useRetouch.getState().cut) && !document.querySelector(":popover-open, dialog[open]"), run: drop },
  ],
});
