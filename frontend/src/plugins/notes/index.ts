/** Comentarios anclados a piezas y dibujo sobre la vista. La IA los lee como imagen y también puede dibujar. */
import { ChatTeardropText, PencilSimple } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import type { Store } from "../../core/store";
import { messages } from "./messages";
import { Overlay } from "./Overlay";
import { NoteActions, Notes } from "./panels";
import { cancelNote, closeNote, onNotesEvent, startNote, useNotes } from "./state";

const any = (s: Store) => Object.keys(s.document?.parts ?? {}).length > 0;

export default definePlugin({
  id: "notes",
  messages,
  onEvent: onNotesEvent,
  panels: () => [
    { id: "notes.overlay", slot: "overlay", title: t("notes.title"), order: 80, component: Overlay },
    { id: "notes.list", slot: "right", simple: (s) => Object.keys(s.document?.annotations ?? {}).length > 0, title: t("notes.title"), order: 80, component: Notes, actions: NoteActions, when: any },
  ],
  actions: () => [
    { id: "notes.new", label: t("notes.new"), icon: ChatTeardropText, keys: "n", keywords: "comentario anotar", when: any, run: () => startNote() },
    { id: "notes.draw", label: t("notes.drawNew"), icon: PencilSimple, keys: "shift+n", keywords: "lapiz trazo marcar", when: any, run: () => startNote("draw") },
    { id: "notes.close", label: t("ui.close"), keys: "escape", when: () => (useNotes.getState().draft !== null || useNotes.getState().open !== null) && !document.querySelector(":popover-open, dialog[open]"), run: () => (useNotes.getState().draft ? cancelNote() : closeNote()) },
  ],
});
