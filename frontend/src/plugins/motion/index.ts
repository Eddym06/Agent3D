/** Banco Mover: juntas, deslizadores inmediatos y simulación con física. */
import { ArrowCounterClockwise, GearFine, HandGrabbing, Play, Plus } from "@phosphor-icons/react";
import { createElement } from "react";
import { run } from "../../core/api";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { type Store, useStore } from "../../core/store";
import { Button } from "../../ui";
import { EditorActions, JointActions, JointEditor, JointsPanel } from "./Joints";
import { controlLive, startLive, useLive } from "./live";
import { messages } from "./messages";
import { ResultActions, ResultPanel, SimulatePanel } from "./Simulate";
import { Stage } from "./Stage";
import { onMotionEvent, simulate, togglePlay, useMotion } from "./state";
import { Timeline } from "./Timeline";

const modes = ["motion"];
const here = (s: Store) => s.session?.mode === "motion" && Object.keys(s.document?.parts ?? {}).length > 0;

// Los paneles de la aplicación se recalculan con el almacén principal: se le avisa cuando cambia qué hay que enseñar.
useMotion.subscribe((s, p) => { if (s.joint !== p.joint || s.run !== p.run) useStore.setState({}); });

useLive.subscribe((s, p) => { if (s.id !== p.id) useStore.setState({}); });
const steady = () => !useLive.getState().id;

/** Junta móvil de la pieza seleccionada. */
const jointOf = (s: Store) => {
  const part = s.session?.selection.parts[0];
  return Object.values(s.document?.joints ?? {}).find((j) => j.type !== "fixed" && j.child === part)?.id ?? null;
};
const QuickMove = () => createElement(Button, { icon: GearFine, onClick: () => {
  const s = useStore.getState(), id = jointOf(s);
  s.patchSession({ mode: "motion" });
  void run("view.set", { mode: "motion" });
  useMotion.setState({ joint: id });
} }, t("motion.quick"));

export default definePlugin({
  id: "motion",
  messages,
  onEvent: onMotionEvent,
  modes: () => [{ id: "motion", label: t("motion.mode"), icon: GearFine, order: 20, when: () => false }],
  panels: () => [
    // Vista sencilla: con una pieza que se mueve seleccionada, un paso para moverla.
    { id: "motion.quick", slot: "right", title: t("motion.joints"), order: 9, component: QuickMove, modes: ["assemble"], when: (s) => !s.ui.advanced && jointOf(s) !== null },
    { id: "motion.stage", slot: "overlay", title: t("motion.mode"), order: 10, component: Stage, modes },
    { id: "motion.joints", slot: "right", title: t("motion.joints"), order: 1, component: JointsPanel, actions: JointActions, modes },
    { id: "motion.editor", slot: "right", simple: "fold", title: t("motion.editor"), order: 2, component: JointEditor, actions: EditorActions, modes,
      when: (s) => { const id = useMotion.getState().joint; return id !== null && s.document?.joints[id] !== undefined; } },
    { id: "motion.simulate", slot: "right", simple: "fold", title: t("motion.simulation"), order: 3, component: SimulatePanel, modes },
    { id: "motion.result", slot: "right", title: t("motion.result"), order: 4, component: ResultPanel, actions: ResultActions, modes, when: () => steady() && useMotion.getState().run !== null },
    { id: "motion.timeline", slot: "bottom", title: t("motion.simulation"), order: 10, component: Timeline, modes, when: () => steady() && useMotion.getState().run !== null },
  ],
  actions: () => [
    { id: "motion.play", label: t("motion.playPause"), icon: Play, keys: "space", when: (s) => here(s) && (useMotion.getState().run !== null || !steady()), run: () => (steady() ? togglePlay() : controlLive(useLive.getState().paused ? "resume" : "pause")) },
    { id: "motion.live", label: t("motion.live.start"), icon: HandGrabbing, keywords: "fisica agarrar tirar vivo", when: (s) => here(s) && steady() && !useMotion.getState().busy, run: () => void startLive() },
    { id: "motion.simulate", label: t("motion.simulate"), icon: Play, keywords: "fisica gravedad", when: (s) => here(s) && !useMotion.getState().busy, run: () => void simulate() },
    { id: "motion.new", label: t("motion.new"), icon: Plus, keywords: "bisagra deslizador eje", when: here, run: () => useMotion.setState({ creating: true, joint: null }) },
    { id: "motion.reset", label: t("motion.reset"), icon: ArrowCounterClockwise, when: here, run: () => void run("joints.reset") },
  ],
});
