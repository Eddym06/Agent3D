/** Presencia de la IA: cursor, capturas de la vista y registro de lo que hace. Las notas están en el plugin notes. */
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { Activity } from "./panels";
import { Following, Writer } from "./Writer";
import { Overlay } from "./Overlay";
import { onAgentEvent, useAgent } from "./state";

export default definePlugin({
  id: "agent",
  messages: {
    es: { "agent.name": "Agente", "agent.activity": "Actividad del agente", "agent.failed": "No se pudo", "agent.looking": "Mirando la escena", "agent.writing": "La IA está escribiendo", "agent.follow": "Seguir a la IA", "agent.unfollow": "Dejar de seguir" },
    en: { "agent.name": "Agent", "agent.activity": "Agent activity", "agent.failed": "Failed", "agent.looking": "Looking at the scene", "agent.writing": "The AI is writing", "agent.follow": "Follow the AI", "agent.unfollow": "Stop following" },
  },
  panels: () => [
    { id: "agent.overlay", slot: "overlay", title: t("agent.name"), order: 90, component: Overlay },
    { id: "agent.writer", slot: "corner", title: t("agent.writing"), order: 10, component: Writer },
    { id: "agent.following", slot: "corner", title: t("agent.follow"), order: 20, component: Following },
    { id: "agent.activity", slot: "right", simple: "fold", title: t("agent.activity"), order: 90, component: Activity, when: (s) => s.revision >= 0 && useAgent.getState().log.length > 0 },
  ],
  onEvent: onAgentEvent,
});
