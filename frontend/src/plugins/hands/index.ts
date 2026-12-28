/** Manos 3D que acompañan a los pasos de armado cuando la persona las enciende. Animación guiada: enseñan por dónde coger cada pieza, no simulan un agarre. */
import { Hand } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { type Store, useStore } from "../../core/store";
import { HandsPanel, HandsTool } from "./panels";
import { mount, onHandsEvent, setVisible, shown } from "./state";

const modes = ["steps"];
const ready = (s: Store) => s.session?.mode === "steps" && (s.document?.steps.length ?? 0) > 0;

export default definePlugin({
  id: "hands",
  messages: {
    es: {
      "hands.title": "Manos (opcional)", "hands.visible": "Mostrar manos", "hands.show": "Mostrar manos", "hands.hide": "Ocultar manos", "hands.toggle": "Mostrar u ocultar las manos",
      "hands.what": "Animación guiada: enseña por dónde coger cada pieza. No simula el agarre ni calcula fuerza.", "hands.scale": "Conjunto pequeño: la mano se dibuja al {n} % de su tamaño real.",
    },
    en: {
      "hands.title": "Hands (optional)", "hands.visible": "Show hands", "hands.show": "Show hands", "hands.hide": "Hide hands", "hands.toggle": "Show or hide the hands",
      "hands.what": "Guided animation: it shows where to hold each part. It does not simulate grip or work out force.", "hands.scale": "Small assembly: the hand is drawn at {n}% of its real size.",
    },
  },
  onEvent: onHandsEvent,
  onScene: mount,
  tools: () => [{ id: "hands.toggle", order: 50, group: "hands", component: HandsTool, modes }],
  panels: () => [{ id: "hands.panel", slot: "right", simple: () => false, title: t("hands.title"), order: 4, component: HandsPanel, modes, when: ready, folded: true }],
  actions: () => [{ id: "hands.toggle", label: t("hands.toggle"), icon: Hand, keys: "shift+m", keywords: "gesto agarre guia", when: ready, run: () => setVisible(!shown(useStore.getState())) }],
});
