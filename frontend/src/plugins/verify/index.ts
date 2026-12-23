/** Verificación geométrica en el banco Revisar: qué se cruza, qué queda justo y qué es demasiado fino. */
import { ArrowDown, ArrowUp, Ruler } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import type { Store } from "../../core/store";
import { messages } from "./messages";
import { Marker, VerifyActions, VerifyPanel } from "./Panel";
import { onVerifyEvent, step, useVerify, verify } from "./state";

const modes = ["review"];
const here = (s: Store) => s.session?.mode === "review" && (useVerify.getState().report?.open ?? 0) > 0;

export default definePlugin({
  id: "verify",
  messages,
  onEvent: onVerifyEvent,
  panels: () => [
    { id: "verify.marker", slot: "overlay", title: t("verify.title"), order: 20, component: Marker, modes },
    { id: "verify.report", slot: "right", title: t("verify.title"), order: 8, component: VerifyPanel, actions: VerifyActions, modes },
  ],
  actions: () => [
    { id: "verify.run", label: t("verify.run"), icon: Ruler, keywords: "interferencias holguras paredes geometria choques", when: (s) => s.session?.mode === "review" && !useVerify.getState().busy, run: () => void verify() },
    { id: "verify.next", label: t("verify.next"), icon: ArrowDown, keys: "alt+arrowdown", when: here, run: () => step(1) },
    { id: "verify.prev", label: t("verify.prev"), icon: ArrowUp, keys: "alt+arrowup", when: here, run: () => step(-1) },
  ],
});
