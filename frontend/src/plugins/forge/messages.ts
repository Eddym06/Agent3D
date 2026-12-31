import type { Messages } from "../../core/i18n";

const es: Messages = {
  "forge.unfinished": "Conjunto incompleto", "forge.failed": "{n} fallos", "forge.failed.one": "1 fallo", "forge.crossed": "{n} choques", "forge.crossed.one": "1 choque",
  "forge.unfinishedHint": "Lo que salió bien está aquí. Lo que exportes, imprimas o simules ahora no es el diseño entero. Pídele a la IA que arregle esto.",
  "forge.cross": "{a} y {b} se cortan", "forge.waiting": "Falla con el diseño de ahora. Se ve su última forma buena.", "forge.omitted": "Esperan a que se arregle otra cosa", "forge.because": "Por {what}",
  "forge.title": "Diseño", "forge.reading": "Leyendo el diseño…", "forge.pick": "Elige qué pieza quieres ajustar.", "forge.between": "De {a} a {b}",
  "forge.noMeasures": "Este diseño no tiene medidas para mover. Pídele a la IA las que quieras cambiar.", "forge.size": "Tamaño",
  "forge.ok": "Cumple: {v}", "forge.broken": "No cumple: {v}", "forge.kept": "Se queda en la última medida que sí cabe.", "forge.steps": "Pasos", "forge.skipped": "No se usa con estas medidas", "forge.noFaces": "No deja caras propias",
  "forge.text": "Texto del diseño", "forge.copy": "Copiar el texto", "forge.copied": "Texto copiado", "forge.apply": "Aplicar", "forge.cancel": "Cancelar",
  "forge.drift": "Esta pieza se retocó después de su diseño.", "forge.driftHint": "Si vuelves al diseño, ese retoque se pierde. Se puede deshacer. Para conservarlo, pídele a la IA que lo pase al diseño.", "forge.back": "Volver al diseño",
};
const en: Messages = {
  "forge.unfinished": "Unfinished assembly", "forge.failed": "{n} failures", "forge.failed.one": "1 failure", "forge.crossed": "{n} clashes", "forge.crossed.one": "1 clash",
  "forge.unfinishedHint": "What worked is here. Anything you export, print or simulate now is not the whole design. Ask the AI to fix this.",
  "forge.cross": "{a} and {b} cut into each other", "forge.waiting": "It fails with the current design. You see its last good shape.", "forge.omitted": "Waiting for something else to be fixed", "forge.because": "Because of {what}",
  "forge.title": "Design", "forge.reading": "Reading the design…", "forge.pick": "Choose the part you want to adjust.", "forge.between": "From {a} to {b}",
  "forge.noMeasures": "This design has no measures to move. Ask the AI for the ones you want to change.", "forge.size": "Size",
  "forge.ok": "Met: {v}", "forge.broken": "Not met: {v}", "forge.kept": "It stays at the last measure that fits.", "forge.steps": "Steps", "forge.skipped": "Not used with these measures", "forge.noFaces": "Leaves no faces of its own",
  "forge.text": "Design text", "forge.copy": "Copy the text", "forge.copied": "Text copied", "forge.apply": "Apply", "forge.cancel": "Cancel",
  "forge.drift": "This part was retouched after its design.", "forge.driftHint": "Going back to the design loses that retouch. You can undo it. To keep it, ask the AI to move it into the design.", "forge.back": "Back to the design",
};
export const messages = { es, en };
