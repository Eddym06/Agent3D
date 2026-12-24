/** Banco Ensamblar: mover y girar, encajar por caras, choques y vuelta al montaje. */
import { ArrowsOutCardinal, HandGrabbing, House, Intersect, Magnet } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import type { Store } from "../../core/store";
import { visibleSelection } from "../viewer/state";
import "./assembly.css";
import { en, es } from "./messages";
import { CollisionsPanel, PlacePanel, Readout, ToolButtons } from "./panels";
import { mountAssembly } from "./session";
import { assembleAll, checkCollisions, clearFocus, loadCommands, resetPose, setTool, toggleTool, useAssembly } from "./state";

const modes = ["assemble"];
const here = (s: Store) => s.session?.mode === "assemble" && Object.keys(s.document?.parts ?? {}).length > 0;
const active = () => useAssembly.getState().tool !== "none" || useAssembly.getState().focus !== null;

export default definePlugin({
  id: "assembly",
  messages: { es, en },
  onScene: mountAssembly,
  onEvent: (e) => { if (e.type === "hello") void loadCommands(); },
  tools: () => [{ id: "assembly.tools", order: 15, group: "assembly", component: ToolButtons, modes }],
  panels: () => [
    { id: "assembly.place", slot: "right", simple: () => false, title: t("assembly.place"), order: 12, component: PlacePanel, modes, when: here },
    { id: "assembly.collisions", slot: "right", simple: () => false, title: t("assembly.collisions"), order: 14, component: CollisionsPanel, modes, when: here },
    { id: "assembly.readout", slot: "overlay", title: t("assembly.move"), order: 20, component: Readout, modes },
  ],
  actions: () => [
    { id: "assembly.move", label: t("assembly.move"), icon: HandGrabbing, keys: "m", keywords: "gizmo desplazar rotar", when: here, run: () => toggleTool("move") },
    { id: "assembly.fit", label: t("assembly.fit"), icon: Magnet, keys: "e", keywords: "alinear iman cara eje snap", when: here, run: () => toggleTool("fit") },
    { id: "assembly.check", label: t("assembly.check"), icon: Intersect, keywords: "colision interferencia", when: here, run: () => void checkCollisions([]) },
    { id: "assembly.reset", label: t("assembly.reset"), icon: House, keywords: "montaje posicion inicial", when: (s) => here(s) && visibleSelection().length > 0, run: () => resetPose(visibleSelection()) },
    { id: "assembly.assemble", label: t("assembly.assemble"), icon: ArrowsOutCardinal, keywords: "montaje juntar", when: here, run: assembleAll },
    { id: "assembly.cancel", label: t("assembly.cancel"), keys: "escape", when: (s) => here(s) && active() && !document.querySelector(":popover-open"), run: () => { clearFocus(); setTool("none"); } },
  ],
});
