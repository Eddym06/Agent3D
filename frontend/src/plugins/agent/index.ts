/** Presencia de la IA: cursor, capturas de la vista y registro de lo que hace. Las notas están en el plugin notes. */
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { Activity } from "./panels";
import { Overlay } from "./Overlay";
import { onAgentEvent, useAgent } from "./state";

export default definePlugin({
  id: "agent",
  messages: {
    es: { "agent.name": "Agente", "agent.activity": "Actividad del agente", "agent.failed": "No se pudo", "agent.looking": "Mirando la escena" },
    en: { "agent.name": "Agent", "agent.activity": "Agent activity", "agent.failed": "Failed", "agent.looking": "Looking at the scene" },
  },
  panels: () => [
    { id: "agent.overlay", slot: "overlay", title: t("agent.name"), order: 90, component: Overlay },
    { id: "agent.activity", slot: "right", simple: "fold", title: t("agent.activity"), order: 90, component: Activity, when: (s) => s.revision >= 0 && useAgent.getState().log.length > 0 },
  ],
  onEvent: onAgentEvent,
});
