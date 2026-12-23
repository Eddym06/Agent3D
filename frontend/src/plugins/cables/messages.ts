import type { Locale, Messages } from "../../core/i18n";

export const messages: Record<Locale, Messages> = {
  es: {
    "cables.title": "Cables y mangueras", "cables.trace": "Trazar cable", "cables.none": "Sin cables ni mangueras", "cables.noneHint": "Marca por dónde pasan. Agent3D calcula la longitud y avisa si se doblan de más, atraviesan una pieza o una junta los estira.",
    "cables.first": "Pulsa donde empieza. Con Alt se toma el centro de la cara o del agujero.", "cables.second": "Pulsa por dónde pasa o dónde acaba.", "cables.more": "Sigue marcando puntos, o termina con Intro.",
    "cables.kind": "Tipo", "cables.kind.cable": "Cable", "cables.kind.hose": "Manguera", "cables.kind.tube": "Tubo", "cables.name": "Nombre del cable",
    "cables.diameter": "Diámetro", "cables.minRadius": "Radio mínimo", "cables.assumedHint": "Si no lo cambias, se supone a partir del diámetro", "cables.assumed": "El radio mínimo es supuesto. Míralo en la hoja del fabricante.", "cables.confirm": "Es correcto",
    "cables.length": "Longitud", "cables.cut": "Cortar a", "cables.radius": "Radio menor", "cables.straight": "Recto", "cables.slack": "Holgura", "cables.slackHint": "Se suma a la longitud para cortar",
    "cables.giveSlack": "Dar un {n} % de holgura", "cables.spec": "Qué comprar", "cables.specHint": "Tipo o referencia", "cables.color": "Color", "cables.step": "Se tiende en", "cables.noStep": "Ningún paso", "cables.ownStep": "Un paso nuevo para él",
    "cables.points": "Puntos", "cables.lost": "Pieza borrada", "cables.world": "Fijo en el espacio", "cables.clamp": "Sujeción en el punto {i}", "cables.move": "Llevar el punto {i} a otro sitio", "cables.removePoint": "Quitar el punto {i}", "cables.addPoint": "Añadir punto", "cables.position": "Posición",
    "cables.movePoint": "Mover punto", "cables.placeOld": "Pulsa el nuevo sitio del punto {i}.", "cables.placeNew": "Pulsa por dónde debe pasar también.", "cables.frame": "Encuadrar", "cables.delete": "Borrar cable",
    "cables.finish": "Terminar", "cables.undoPoint": "Quitar el último punto", "cables.warnings": "{n} avisos", "cables.warnings.one": "1 aviso", "cables.skipped": "Sin comprobar, no tienen límites: {names}.",
    "cables.w.lost": "Suelto: se borraron las piezas de {n} puntos", "cables.w.lost.one": "Suelto: se borró la pieza del punto {i}", "cables.w.bend": "Se dobla a {r} mm de radio entre los puntos {i} y {j}; su mínimo es {min} mm", "cables.w.crosses": "Atraviesa «{part}» a {from} mm del origen",
    "cables.w.stretch": "«{joint}» lo estira: a {at} le faltan {mm} mm", "cables.w.slack": "«{joint}» lo afloja: a {at} sobran {mm} mm", "cables.w.bend_moving": "Con «{joint}» a {at} se dobla a {r} mm de radio; su mínimo es {min} mm",
  },
  en: {
    "cables.title": "Cables and hoses", "cables.trace": "Route a cable", "cables.none": "No cables or hoses", "cables.noneHint": "Mark where they run. Agent3D works out the length and warns if they bend too tightly, go through a part or get stretched by a joint.",
    "cables.first": "Click where it starts. Hold Alt to take the centre of the face or hole.", "cables.second": "Click where it passes or where it ends.", "cables.more": "Keep adding points, or finish with Enter.",
    "cables.kind": "Type", "cables.kind.cable": "Cable", "cables.kind.hose": "Hose", "cables.kind.tube": "Tube", "cables.name": "Cable name",
    "cables.diameter": "Diameter", "cables.minRadius": "Minimum radius", "cables.assumedHint": "Unless you change it, it is assumed from the diameter", "cables.assumed": "The minimum radius is assumed. Check the manufacturer's data sheet.", "cables.confirm": "It is right",
    "cables.length": "Length", "cables.cut": "Cut to", "cables.radius": "Tightest radius", "cables.straight": "Straight", "cables.slack": "Slack", "cables.slackHint": "Added to the length when cutting",
    "cables.giveSlack": "Give it {n}% slack", "cables.spec": "What to buy", "cables.specHint": "Type or reference", "cables.color": "Color", "cables.step": "Laid in", "cables.noStep": "No step", "cables.ownStep": "A new step of its own",
    "cables.points": "Points", "cables.lost": "Deleted part", "cables.world": "Fixed in space", "cables.clamp": "Clamp at point {i}", "cables.move": "Take point {i} elsewhere", "cables.removePoint": "Remove point {i}", "cables.addPoint": "Add point", "cables.position": "Position",
    "cables.movePoint": "Move point", "cables.placeOld": "Click the new place for point {i}.", "cables.placeNew": "Click where it should also pass.", "cables.frame": "Zoom to fit", "cables.delete": "Delete cable",
    "cables.finish": "Finish", "cables.undoPoint": "Remove last point", "cables.warnings": "{n} warnings", "cables.warnings.one": "1 warning", "cables.skipped": "Not checked, they have no limits: {names}.",
    "cables.w.lost": "Loose: the parts of {n} points were deleted", "cables.w.lost.one": "Loose: the part of point {i} was deleted", "cables.w.bend": "Bends to a {r} mm radius between points {i} and {j}; its minimum is {min} mm", "cables.w.crosses": "Goes through “{part}” {from} mm from the start",
    "cables.w.stretch": "“{joint}” stretches it: at {at} it is {mm} mm short", "cables.w.slack": "“{joint}” loosens it: at {at} there are {mm} mm to spare", "cables.w.bend_moving": "With “{joint}” at {at} it bends to a {r} mm radius; its minimum is {min} mm",
  },
};
