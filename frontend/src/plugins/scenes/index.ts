/** Escenas de uso: el objeto en su sitio y usándose, con una línea de tiempo corta. Va en el banco Mover. */
import { FilmSlate, HandGrabbing, X } from "@phosphor-icons/react";
import { run } from "../../core/api";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { type Store, useStore } from "../../core/store";
import { Demo } from "./demo/Demo";
import { demoHere, onDemoEvent, openDemo } from "./demo/state";
import { messages } from "./messages";
import { Panel, PanelActions } from "./Panel";
import { Player } from "./Player";
import { Stage } from "./Stage";
import { closeScene, createExample, onScenesEvent, togglePlay, useScenes } from "./state";

const modes = ["motion"];
const here = (s: Store) => s.session?.mode === "motion" && Object.keys(s.document?.parts ?? {}).length > 0;
const opened = () => useScenes.getState().open !== null;

export default definePlugin({
  id: "scenes",
  messages,
  onEvent: (e) => { onScenesEvent(e); onDemoEvent(e); },
  modes: () => [{ id: "demo", label: t("demo.mode"), icon: HandGrabbing, order: 90, simpleOrder: 15 }],
  panels: () => [
    { id: "scenes.demo", slot: "overlay", title: t("demo.title"), order: 16, component: Demo, modes: ["demo"] },
    { id: "scenes.stage", slot: "overlay", title: t("scenes.title"), order: 15, component: Stage, modes },
    { id: "scenes.list", slot: "right", title: t("scenes.title"), order: 8, component: Panel, actions: PanelActions, modes, when: here, folded: true },
    // Va antes que la línea de tiempo de la simulación: mientras hay una escena abierta, la franja es suya.
    { id: "scenes.player", slot: "bottom", title: t("scenes.title"), order: 5, component: Player, modes, when: opened },
  ],
  actions: () => [
    { id: "scenes.demo", label: t("demo.open"), icon: HandGrabbing, keywords: "fisica taller mano probar workshop", when: (s) => Object.keys(s.document?.parts ?? {}).length > 0 && !demoHere(), run: () => { useStore.getState().patchSession({ mode: "demo" }); void run("view.set", { mode: "demo" }); } },
    { id: "scenes.demoFresh", label: t("demo.fresh"), icon: HandGrabbing, when: demoHere, run: () => void openDemo(true) },
    { id: "scenes.example", label: t("scenes.example"), icon: FilmSlate, keywords: "escena uso animacion demo scene", when: (s) => here(s) && !useScenes.getState().busy, run: () => void createExample("auto") },
    { id: "scenes.play", label: t("scenes.playPause"), icon: FilmSlate, when: opened, run: togglePlay },
    { id: "scenes.close", label: t("scenes.close"), icon: X, when: opened, run: () => closeScene() },
  ],
});
