/** Presencia de la IA: cursor, capturas de la vista, notas y registro de lo que hace. */
import { ChatTeardropText } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { useStore } from "../../core/store";
import { Activity, NoteActions, Notes } from "./panels";
import { Overlay } from "./Overlay";
import { onAgentEvent, startNote, useAgent } from "./state";

export default definePlugin({
  id: "agent",
  messages: {
    es: {
      "agent.name": "Agente", "agent.activity": "Actividad del agente", "agent.notes": "Notas", "agent.addNote": "Añadir nota",
      "agent.noteOn": "Nota sobre {what}", "agent.noteText": "Texto de la nota", "agent.notePlaceholder": "Qué hay que mirar o cambiar aquí",
      "agent.pickFirst": "Selecciona antes la pieza que quieres anotar.", "agent.save": "Guardar nota", "agent.resolve": "Marcar como resuelta",
      "agent.reopen": "Reabrir", "agent.delete": "Borrar nota", "agent.open": "Abrir nota: {text}", "agent.showResolved": "Ver resueltas ({n})",
      "agent.hideResolved": "Ocultar resueltas", "agent.noNotes": "Sin notas", "agent.noNotesHint": "Selecciona una pieza y pulsa N para señalar algo, a otra persona o al agente.",
      "agent.failed": "No se pudo", "agent.looking": "Mirando la escena", "agent.you": "Tú",
    },
    en: {
      "agent.name": "Agent", "agent.activity": "Agent activity", "agent.notes": "Notes", "agent.addNote": "Add note",
      "agent.noteOn": "Note on {what}", "agent.noteText": "Note text", "agent.notePlaceholder": "What to check or change here",
      "agent.pickFirst": "First select the part you want to annotate.", "agent.save": "Save note", "agent.resolve": "Mark as resolved",
      "agent.reopen": "Reopen", "agent.delete": "Delete note", "agent.open": "Open note: {text}", "agent.showResolved": "Show resolved ({n})",
      "agent.hideResolved": "Hide resolved", "agent.noNotes": "No notes", "agent.noNotesHint": "Select a part and press N to point something out, to someone else or to the agent.",
      "agent.failed": "Failed", "agent.looking": "Looking at the scene", "agent.you": "You",
    },
  },
  panels: () => [
    { id: "agent.overlay", slot: "overlay", title: t("agent.name"), order: 90, component: Overlay },
    { id: "agent.activity", slot: "right", title: t("agent.activity"), order: 90, component: Activity, when: (s) => s.revision >= 0 && useAgent.getState().log.length > 0 },
    { id: "agent.notes", slot: "right", title: t("agent.notes"), order: 80, component: Notes, actions: NoteActions,
      when: (s) => Object.keys(s.document?.parts ?? {}).length > 0 },
  ],
  actions: () => [{ id: "agent.addNote", label: t("agent.addNote"), icon: ChatTeardropText, keys: "n", keywords: "comentario anotar",
    when: (s) => Object.keys(s.document?.parts ?? {}).length > 0, run: () => startNote(useStore.getState()) }],
  onEvent: onAgentEvent,
});
