/** Banco Armar: pasos animados, comprobación de choques y lista de materiales. El progreso público está en progress.ts. */
import { ListNumbers, MagicWand, Play, Plus, ShieldCheck, SkipBack, SkipForward } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import type { Store } from "../../core/store";
import { messages } from "./messages";
import { addStep, BomPanel, EditorActions, EditorPanel, ListActions, ListPanel } from "./panels";
import { Stage } from "./Stage";
import { benchOpen, next, onStepsEvent, previous, propose, togglePlay, verify } from "./state";
import { Transport } from "./Transport";

const modes = ["steps"];
const here = (s: Store) => s.session?.mode === "steps" && Object.keys(s.document?.parts ?? {}).length > 0;
const ready = (s: Store) => here(s) && (s.document?.steps.length ?? 0) > 0;
const playable = (s: Store) => benchOpen() && (s.document?.steps.length ?? 0) > 0;

export default definePlugin({
  id: "steps",
  messages,
  onEvent: onStepsEvent,
  modes: () => [{ id: "steps", label: t("steps.mode"), icon: ListNumbers, order: 30 }],
  panels: () => [
    { id: "steps.stage", slot: "overlay", title: t("steps.mode"), order: 20, component: Stage, modes },
    { id: "steps.list", slot: "right", title: t("steps.list"), order: 1, component: ListPanel, actions: ListActions, modes },
    { id: "steps.editor", slot: "right", simple: () => false, title: t("steps.editor"), order: 2, component: EditorPanel, actions: EditorActions, modes, when: ready },
    { id: "steps.bom", slot: "right", simple: () => false, title: t("steps.bom"), order: 3, component: BomPanel, modes, when: here },
    { id: "steps.transport", slot: "bottom", title: t("steps.track"), order: 10, component: Transport, modes, when: ready },
  ],
  actions: () => [
    { id: "steps.play", label: t("steps.playPause"), icon: Play, keys: "space", when: playable, run: togglePlay },
    { id: "steps.previous", label: t("steps.previous"), icon: SkipBack, keys: ",", when: playable, run: previous },
    { id: "steps.next", label: t("steps.next"), icon: SkipForward, keys: ".", when: playable, run: next },
    { id: "steps.verify", label: t("steps.verify"), icon: ShieldCheck, keywords: "choques colision comprobar", when: ready, run: () => void verify() },
    { id: "steps.propose", label: t("steps.propose"), icon: MagicWand, keywords: "automatico orden", when: (s) => here(s) && !ready(s), run: () => void propose() },
    { id: "steps.add", label: t("steps.add"), icon: Plus, when: here, run: () => void addStep() },
  ],
});
