/** Banco Electrónica: el circuito, su programa y el montaje encendido, con el programa real de la placa moviendo el conjunto. */
import { Circuitry, Hammer, Lightning, Play, Thermometer } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { useStore } from "../../core/store";
import { controlLive, useLive } from "../motion/live";
import { Code } from "./Code";
import { messages } from "./messages";
import { CircuitActions, CircuitPanel, RunPanel } from "./Panels";
import { Looks } from "./looks";
import { Stage } from "./Stage";
import { activeBoard, benchOf, circuitOf, compile, here, importBoard, onElectronicsEvent, openBoard, setThermal, start, useElectronics } from "./state";

const modes = ["electronics"];
const on = () => benchOf() !== null;
const some = () => here() && Object.keys(circuitOf().components).length > 0;

export default definePlugin({
  id: "electronics",
  messages,
  onEvent: onElectronicsEvent,
  files: () => [{ extensions: [".kicad_pcb", ".kicad_sch"], open: openBoard, openPath: (path) => importBoard(path) }],
  modes: () => [{ id: "electronics", label: t("elec.mode"), icon: Circuitry, order: 25, when: (s) => Object.keys((s.document?.ext?.electronics as { components?: object } | undefined)?.components ?? {}).length > 0 }],
  panels: () => [
    { id: "electronics.looks", slot: "overlay", title: t("elec.mode"), order: 9, component: Looks },
    { id: "electronics.stage", slot: "overlay", title: t("elec.mode"), order: 10, component: Stage, modes },
    { id: "electronics.run", slot: "right", title: t("elec.run"), order: 1, component: RunPanel, modes },
    { id: "electronics.circuit", slot: "right", title: t("elec.circuit"), order: 2, component: CircuitPanel, actions: CircuitActions, modes, when: () => Object.keys(circuitOf().components).length > 0 },
    { id: "electronics.code", slot: "bottom", title: t("elec.program"), order: 5, component: Code, modes, when: () => activeBoard() !== null },
  ],
  actions: () => [
    { id: "electronics.start", label: t("elec.start"), icon: Lightning, keywords: "arduino emulador simular", when: () => some() && !on() && !useElectronics.getState().starting, run: () => void start() },
    { id: "electronics.compile", label: t("elec.compile"), icon: Hammer, keywords: "arduino programa codigo", when: () => some() && activeBoard() !== null && !useElectronics.getState().compiling, run: () => void compile() },
    { id: "electronics.thermal", label: t("elec.thermal"), icon: Thermometer, keywords: "calor temperatura grados infrarrojo", when: some, run: () => setThermal(!(useStore.getState().session?.ext?.electronics as { thermal?: boolean } | undefined)?.thermal) },
    { id: "electronics.pause", label: t("motion.playPause"), icon: Play, keys: "space", when: () => here() && on(), run: () => void controlLive(useLive.getState().paused ? "resume" : "pause") },
  ],
});

// Los paneles de la aplicación se recalculan con el almacén principal: se le avisa al encender y al apagar.
useLive.subscribe((s, p) => { if (here() && benchOf(s) === null !== (benchOf(p) === null)) useStore.setState({}); });
