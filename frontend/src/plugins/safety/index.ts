/** Banco Revisar: lo que se comprueba antes de fabricar. Aquí, los riesgos para las personas. */
import { ShieldWarning } from "@phosphor-icons/react";
import { run } from "../../core/api";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { useStore } from "../../core/store";
import { messages } from "./messages";
import { ContextPanel, RisksPanel } from "./Panel";
import { onSafetyEvent, review } from "./state";

const modes = ["review"];

export default definePlugin({
  id: "safety",
  messages,
  onEvent: onSafetyEvent,
  modes: () => [{ id: "review", label: t("safety.mode"), icon: ShieldWarning, order: 45, when: (s) => Boolean(s.document?.ext?.safety || s.document?.ext?.checks || s.document?.ext?.verify) }],
  panels: () => [
    { id: "safety.risks", slot: "right", title: t("safety.title"), order: 4, component: RisksPanel, modes },
    { id: "safety.context", slot: "right", title: t("safety.context"), order: 6, component: ContextPanel, modes },
  ],
  actions: () => [{ id: "safety.run", label: t("safety.run"), icon: ShieldWarning, keywords: "seguridad peligro atrapamiento niños filos vuelco", when: (s) => Object.keys(s.document?.parts ?? {}).length > 0,
    run: () => { useStore.getState().patchSession({ mode: "review" }); void run("view.set", { mode: "review" }); void review(); } }],
});
