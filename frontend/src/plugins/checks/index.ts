/** Requisitos del diseño en el banco Revisar: qué tiene que cumplir, y si lo cumple. */
import { ListChecks } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { messages } from "./messages";
import { ChecksActions, ChecksPanel } from "./Panel";
import { measure, onChecksEvent, useChecks } from "./state";

const modes = ["review"];

export default definePlugin({
  id: "checks",
  messages,
  onEvent: onChecksEvent,
  panels: () => [{ id: "checks.list", slot: "right", title: t("checks.title"), order: 1, component: ChecksPanel, actions: ChecksActions, modes }],
  actions: () => [
    { id: "checks.run", label: t("checks.run"), icon: ListChecks, keywords: "requisitos criterios cumple choques recorrido", when: (s) => s.session?.mode === "review" && useChecks.getState().rows.length > 0 && !useChecks.getState().busy, run: () => void measure(true) },
  ],
});
