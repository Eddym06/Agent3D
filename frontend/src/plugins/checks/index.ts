/** Requisitos del diseño en el banco Revisar: qué tiene que cumplir, y si lo cumple. */
import { ListChecks, SealCheck } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { run } from "../../core/api";
import { definePlugin } from "../../core/plugins";
import { useStore } from "../../core/store";
import { FinalPanel } from "./Final";
import { messages } from "./messages";
import { ChecksActions, ChecksPanel } from "./Panel";
import { measure, onChecksEvent, test, useChecks } from "./state";

const modes = ["review"];

export default definePlugin({
  id: "checks",
  messages,
  onEvent: onChecksEvent,
  panels: () => [{ id: "checks.final", slot: "right", title: t("checks.final"), order: 0, component: FinalPanel, modes }, { id: "checks.list", slot: "right", title: t("checks.title"), order: 1, component: ChecksPanel, actions: ChecksActions, modes }],
  actions: () => [
    { id: "checks.final", label: t("checks.final"), icon: SealCheck, keywords: "lista listo fabricar revisar todo comprobar final ready", when: (s) => Object.keys(s.document?.parts ?? {}).length > 0 && !useChecks.getState().testing,
      run: () => { useStore.getState().patchSession({ mode: "review" }); void run("view.set", { mode: "review" }); void test(); } },
    { id: "checks.run", label: t("checks.run"), icon: ListChecks, keywords: "requisitos criterios cumple choques recorrido", when: (s) => s.session?.mode === "review" && useChecks.getState().rows.length > 0 && !useChecks.getState().busy, run: () => void measure(true) },
  ],
});
