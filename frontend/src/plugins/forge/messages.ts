import type { Messages } from "../../core/i18n";

const es: Messages = {
  "forge.title": "Diseño", "forge.reading": "Leyendo el diseño…", "forge.pick": "Elige qué pieza quieres ajustar.", "forge.between": "De {a} a {b}",
  "forge.noMeasures": "Este diseño no tiene medidas para mover. Pídele a la IA las que quieras cambiar.", "forge.size": "Tamaño",
  "forge.ok": "Cumple: {v}", "forge.broken": "No cumple: {v}", "forge.kept": "Se queda en la última medida que sí cabe.", "forge.steps": "Pasos", "forge.skipped": "No se usa con estas medidas", "forge.noFaces": "No deja caras propias",
  "forge.text": "Texto del diseño", "forge.copy": "Copiar el texto", "forge.copied": "Texto copiado", "forge.apply": "Aplicar", "forge.cancel": "Cancelar",
  "forge.drift": "Esta pieza se retocó después de su diseño.", "forge.driftHint": "Si vuelves al diseño, ese retoque se pierde. Se puede deshacer. Para conservarlo, pídele a la IA que lo pase al diseño.", "forge.back": "Volver al diseño",
};
const en: Messages = {
  "forge.title": "Design", "forge.reading": "Reading the design…", "forge.pick": "Choose the part you want to adjust.", "forge.between": "From {a} to {b}",
  "forge.noMeasures": "This design has no measures to move. Ask the AI for the ones you want to change.", "forge.size": "Size",
  "forge.ok": "Met: {v}", "forge.broken": "Not met: {v}", "forge.kept": "It stays at the last measure that fits.", "forge.steps": "Steps", "forge.skipped": "Not used with these measures", "forge.noFaces": "Leaves no faces of its own",
  "forge.text": "Design text", "forge.copy": "Copy the text", "forge.copied": "Text copied", "forge.apply": "Apply", "forge.cancel": "Cancel",
  "forge.drift": "This part was retouched after its design.", "forge.driftHint": "Going back to the design loses that retouch. You can undo it. To keep it, ask the AI to move it into the design.", "forge.back": "Back to the design",
};
export const messages = { es, en };
