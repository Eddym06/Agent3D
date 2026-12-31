import type { Messages } from "../../core/i18n";

const es: Messages = {
  "forge.title": "Diseño", "forge.reading": "Leyendo el diseño…", "forge.pick": "Elige qué pieza quieres ajustar.", "forge.between": "De {a} a {b}",
  "forge.noMeasures": "Este diseño no tiene medidas para mover. Pídele a la IA las que quieras cambiar.", "forge.size": "Tamaño",
  "forge.ok": "Cumple: {v}", "forge.broken": "No cumple: {v}", "forge.kept": "Se queda en la última medida que sí cabe.", "forge.steps": "Pasos", "forge.skipped": "No se usa con estas medidas", "forge.noFaces": "No deja caras propias",
  "forge.text": "Texto del diseño", "forge.copy": "Copiar el texto", "forge.copied": "Texto copiado", "forge.apply": "Aplicar", "forge.cancel": "Cancelar",
  "forge.drift": "Esta pieza se retocó después de su diseño.", "forge.driftHint": "Si vuelves al diseño, ese retoque se pierde. Se puede deshacer. Para conservarlo, pídele a la IA que lo pase al diseño.", "forge.back": "Volver al diseño",
  "forge.route": "Recorrido", "forge.fixedShape": "Forma fija: no se estira ni se mueve como goma.", "forge.profile": "Perfil", "forge.moreProfiles": "Más perfiles", "forge.lessProfiles": "Menos perfiles", "forge.ownProfile": "Dibujo propio: {name}",
  "forge.kind.round": "Redondo", "forge.kind.tube": "Hueco", "forge.kind.flat": "Cinta", "forge.kind.oval": "Ovalado", "forge.kind.square": "Cuadrado", "forge.kind.rope": "Cuerda", "forge.kind.rect": "Rectángulo", "forge.kind.hex": "Hexágono", "forge.kind.dshape": "En D", "forge.kind.channel": "En U", "forge.kind.angle": "En L",
  "forge.size.d": "Diámetro", "forge.size.wide": "Ancho", "forge.size.thick": "Grosor", "forge.size.high": "Alto", "forge.size.wall": "Pared", "forge.size.r": "Radio de los cantos", "forge.size.strands": "Cabos", "forge.size.pitch": "Avance en una vuelta",
  "forge.spread": "Cambiar a lo largo", "forge.even": "Igual en todo el largo", "forge.first": "al empezar", "forge.last": "al acabar", "forge.nth": "en el punto {i}", "forge.formula": "Sale de una fórmula: cambia las medidas de abajo.",
  "forge.smooth": "Curva suave", "forge.corner": "Radio de las esquinas", "forge.closed": "Cerrado", "forge.edge": "De canto", "forge.setLength": "Largo fijo", "forge.length": "Largo", "forge.realLength": "Largo real", "forge.tightest": "Radio más pequeño", "forge.straight": "recto",
  "forge.point": "Punto {i} de {n}", "forge.addPoint": "Añadir un punto después del {i}", "forge.removePoint": "Quitar el punto", "forge.tiedTo": "Enganchado a {name}", "forge.tieTo": "Enganchar a {name}", "forge.loosen": "Soltar un extremo", "forge.loosenFrom": "Soltar de {name}",
  "forge.pickRoute": "Qué pieza larga", "forge.keptRoute": "Se queda como la última vez que sí cabía.",
  "forge.howTo": "En el visor: arrastra un punto, pulsa + para añadir otro o Supr para quitarlo.", "forge.howToTie": "Arrastra un extremo a la cara de otra pieza para engancharlo.",
  "forge.selectIt": "Elige la pieza en el visor para ver sus puntos.", "forge.lockedAlong": "Sigue el recorrido de otra pieza: para moverla, mueve esa.", "forge.lockedAround": "Rodea poleas: su recorrido cambia al moverlas.", "forge.lockedFormula": "Su recorrido sale de una fórmula: cambia sus medidas o pídeselo a la IA.", "forge.hangs": "Cuelga con una caída aproximada: borrador.",
};
const en: Messages = {
  "forge.title": "Design", "forge.reading": "Reading the design…", "forge.pick": "Choose the part you want to adjust.", "forge.between": "From {a} to {b}",
  "forge.noMeasures": "This design has no measures to move. Ask the AI for the ones you want to change.", "forge.size": "Size",
  "forge.ok": "Met: {v}", "forge.broken": "Not met: {v}", "forge.kept": "It stays at the last measure that fits.", "forge.steps": "Steps", "forge.skipped": "Not used with these measures", "forge.noFaces": "Leaves no faces of its own",
  "forge.text": "Design text", "forge.copy": "Copy the text", "forge.copied": "Text copied", "forge.apply": "Apply", "forge.cancel": "Cancel",
  "forge.drift": "This part was retouched after its design.", "forge.driftHint": "Going back to the design loses that retouch. You can undo it. To keep it, ask the AI to move it into the design.", "forge.back": "Back to the design",
  "forge.route": "Route", "forge.fixedShape": "Fixed shape: it does not stretch or move like rubber.", "forge.profile": "Profile", "forge.moreProfiles": "More profiles", "forge.lessProfiles": "Fewer profiles", "forge.ownProfile": "Own drawing: {name}",
  "forge.kind.round": "Round", "forge.kind.tube": "Hollow", "forge.kind.flat": "Strip", "forge.kind.oval": "Oval", "forge.kind.square": "Square", "forge.kind.rope": "Rope", "forge.kind.rect": "Rectangle", "forge.kind.hex": "Hexagon", "forge.kind.dshape": "D shape", "forge.kind.channel": "U shape", "forge.kind.angle": "L shape",
  "forge.size.d": "Diameter", "forge.size.wide": "Width", "forge.size.thick": "Thickness", "forge.size.high": "Height", "forge.size.wall": "Wall", "forge.size.r": "Edge radius", "forge.size.strands": "Strands", "forge.size.pitch": "Advance per turn",
  "forge.spread": "Vary along the length", "forge.even": "Same all along", "forge.first": "at the start", "forge.last": "at the end", "forge.nth": "at point {i}", "forge.formula": "It comes from a formula: change the measures below.",
  "forge.smooth": "Smooth curve", "forge.corner": "Corner radius", "forge.closed": "Closed", "forge.edge": "On edge", "forge.setLength": "Fixed length", "forge.length": "Length", "forge.realLength": "Actual length", "forge.tightest": "Smallest radius", "forge.straight": "straight",
  "forge.point": "Point {i} of {n}", "forge.addPoint": "Add a point after {i}", "forge.removePoint": "Remove the point", "forge.tiedTo": "Attached to {name}", "forge.tieTo": "Attach to {name}", "forge.loosen": "Release an end", "forge.loosenFrom": "Release from {name}",
  "forge.pickRoute": "Which long part", "forge.keptRoute": "It stays as it was the last time it fit.",
  "forge.howTo": "In the viewer: drag a point, press + to add one or Delete to remove it.", "forge.howToTie": "Drag an end onto a face of another part to attach it.",
  "forge.selectIt": "Choose the part in the viewer to see its points.", "forge.lockedAlong": "It follows the route of another part: move that one to move it.", "forge.lockedAround": "It goes around pulleys: its route changes when you move them.", "forge.lockedFormula": "Its route comes from a formula: change its measures or ask the AI.", "forge.hangs": "It hangs with an approximate sag: draft.",
};
export const messages = { es, en };
