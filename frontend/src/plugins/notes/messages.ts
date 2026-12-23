import type { Locale, Messages } from "../../core/i18n";

export const messages: Record<Locale, Messages> = {
  es: {
    "notes.title": "Notas", "notes.new": "Nueva nota", "notes.drawNew": "Dibujar sobre la vista", "notes.reply": "Dibujar encima", "notes.text": "Texto de la nota", "notes.placeholder": "Qué hay que mirar o cambiar aquí",
    "notes.how": "Cómo señalar", "notes.point": "Señalar", "notes.draw": "Dibujar", "notes.undoStroke": "Quitar el último trazo", "notes.pad": "Hoja de dibujo sobre la vista",
    "notes.pointHint": "Pulsa una pieza para clavar la nota ahí. También se guarda desde dónde miras.", "notes.about": "Sobre «{what}». Pulsa otro punto para cambiarlo.",
    "notes.drawHint": "Dibuja sobre la escena.", "notes.drawLocked": "La vista queda fija mientras haya trazos.",
    "notes.save": "Guardar nota", "notes.resolve": "Marcar como resuelta", "notes.reopen": "Reabrir", "notes.delete": "Borrar nota", "notes.open": "Abrir nota: {text}", "notes.drawing": "Dibujo", "notes.return": "Volver a su vista",
    "notes.showResolved": "Ver resueltas ({n})", "notes.hideResolved": "Ocultar resueltas", "notes.none": "Sin notas", "notes.noneHint": "Pulsa N para señalar algo, o ⇧ N para dibujar sobre la vista. Las lee cualquiera, también el agente.",
    "notes.agent": "Agente", "notes.you": "Tú", "notes.then": "Cómo se veía", "notes.enlarge": "Ampliar la imagen de la nota", "notes.imageAlt": "Imagen de la nota: {text}",
    "notes.moved": "«{name}» y {more} más se movieron desde esta nota.", "notes.moved.one": "«{name}» se movió desde esta nota.", "notes.gone": "«{name}» y {more} más ya no están.", "notes.gone.one": "«{name}» ya no está.",
  },
  en: {
    "notes.title": "Notes", "notes.new": "New note", "notes.drawNew": "Draw on the view", "notes.reply": "Draw on top", "notes.text": "Note text", "notes.placeholder": "What to check or change here",
    "notes.how": "How to point", "notes.point": "Point", "notes.draw": "Draw", "notes.undoStroke": "Remove last stroke", "notes.pad": "Drawing sheet over the view",
    "notes.pointHint": "Click a part to pin the note there. Your current view is saved too.", "notes.about": "About “{what}”. Click another point to change it.",
    "notes.drawHint": "Draw on the scene.", "notes.drawLocked": "The view stays put while there are strokes.",
    "notes.save": "Save note", "notes.resolve": "Mark as resolved", "notes.reopen": "Reopen", "notes.delete": "Delete note", "notes.open": "Open note: {text}", "notes.drawing": "Drawing", "notes.return": "Back to its view",
    "notes.showResolved": "Show resolved ({n})", "notes.hideResolved": "Hide resolved", "notes.none": "No notes", "notes.noneHint": "Press N to point something out, or ⇧ N to draw on the view. Anyone can read them, the agent too.",
    "notes.agent": "Agent", "notes.you": "You", "notes.then": "What it looked like", "notes.enlarge": "Enlarge the note's picture", "notes.imageAlt": "Picture of the note: {text}",
    "notes.moved": "“{name}” and {more} more have moved since this note.", "notes.moved.one": "“{name}” has moved since this note.", "notes.gone": "“{name}” and {more} more are gone.", "notes.gone.one": "“{name}” is gone.",
  },
};
