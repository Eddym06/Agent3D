/** Banco Mover: juntas, deslizadores inmediatos y simulación con física. */
import { ArrowCounterClockwise, GearFine, Play, Plus } from "@phosphor-icons/react";
import { run } from "../../core/api";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { type Store, useStore } from "../../core/store";
import { EditorActions, JointActions, JointEditor, JointsPanel } from "./Joints";
import { messages } from "./messages";
import { ResultActions, ResultPanel, SimulatePanel } from "./Simulate";
import { Stage } from "./Stage";
import { onMotionEvent, simulate, togglePlay, useMotion } from "./state";
import { Timeline } from "./Timeline";

const modes = ["motion"];
const here = (s: Store) => s.session?.mode === "motion" && Object.keys(s.document?.parts ?? {}).length > 0;

// Los paneles de la aplicación se recalculan con el almacén principal: se le avisa cuando cambia qué hay que enseñar.
useMotion.subscribe((s, p) => { if (s.joint !== p.joint || s.run !== p.run) useStore.setState({}); });

export default definePlugin({
  id: "motion",
  messages,
  onEvent: onMotionEvent,
  modes: () => [{ id: "motion", label: t("motion.mode"), icon: GearFine, order: 20 }],
  panels: () => [
    { id: "motion.stage", slot: "overlay", title: t("motion.mode"), order: 10, component: Stage, modes },
    { id: "motion.joints", slot: "right", title: t("motion.joints"), order: 1, component: JointsPanel, actions: JointActions, modes },
    { id: "motion.editor", slot: "right", title: t("motion.editor"), order: 2, component: JointEditor, actions: EditorActions, modes,
      when: (s) => { const id = useMotion.getState().joint; return id !== null && s.document?.joints[id] !== undefined; } },
    { id: "motion.simulate", slot: "right", title: t("motion.simulation"), order: 3, component: SimulatePanel, modes },
    { id: "motion.result", slot: "right", title: t("motion.result"), order: 4, component: ResultPanel, actions: ResultActions, modes, when: () => useMotion.getState().run !== null },
    { id: "motion.timeline", slot: "bottom", title: t("motion.simulation"), order: 10, component: Timeline, modes, when: () => useMotion.getState().run !== null },
  ],
  actions: () => [
    { id: "motion.play", label: t("motion.playPause"), icon: Play, keys: "space", when: (s) => here(s) && useMotion.getState().run !== null, run: togglePlay },
    { id: "motion.simulate", label: t("motion.simulate"), icon: Play, keywords: "fisica gravedad", when: (s) => here(s) && !useMotion.getState().busy, run: () => void simulate() },
    { id: "motion.new", label: t("motion.new"), icon: Plus, keywords: "bisagra deslizador eje", when: here, run: () => useMotion.setState({ creating: true, joint: null }) },
    { id: "motion.reset", label: t("motion.reset"), icon: ArrowCounterClockwise, when: here, run: () => void run("joints.reset") },
  ],
});
