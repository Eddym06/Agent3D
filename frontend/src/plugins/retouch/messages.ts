import type { Messages } from "../../core/i18n";

const es: Messages = {
  "retouch.title": "Retocar", "retouch.pick": "Elige una pieza, o pulsa una de sus caras.", "retouch.mesh": "Esta pieza viene de una malla (STL o 3MF). A mano solo se retocan las de STEP; pídele el cambio a la IA.",
  "retouch.what": "Pulsa una cara plana para moverla, agujerearla o redondear su borde.", "retouch.other": "Esta cara no se puede retocar aquí. Prueba con una plana o con la pared de un agujero.",
  "retouch.holes": "Agujeros", "retouch.diameter": "Diámetro", "retouch.fill": "Tapar", "retouch.move": "Mover", "retouch.deep": "{d} de hondo", "retouch.through": "pasante",
  "retouch.face": "Sacar o meter", "retouch.faceHint": "Positivo añade material; negativo lo quita", "retouch.addHole": "Agujero aquí", "retouch.for": "Para", "retouch.free": "Diámetro libre", "retouch.head": "Cabeza", "retouch.none": "Sin alojar", "retouch.counterbore": "Cilíndrica", "retouch.countersink": "Avellanada",
  "retouch.depth": "Hondura", "retouch.all": "Atraviesa", "retouch.click": "Pulsa en la cara para llevarlo a otro sitio.",
  "retouch.edge": "Borde de la cara", "retouch.shared": "Arista entre las caras", "retouch.round": "Redondeo", "retouch.chamfer": "Chaflán", "retouch.size": "Medida",
  "retouch.split": "Cortar en dos", "retouch.axis": "Perpendicular a", "retouch.place": "Altura del corte", "retouch.pins": "Pasadores", "retouch.doSplit": "Cortar",
  "retouch.before": "Antes", "retouch.after": "Después", "retouch.now": "Ahora", "retouch.compare": "Comparar", "retouch.apply": "Aplicar", "retouch.cancel": "Cancelar", "retouch.working": "Calculando…", "retouch.measures": "Mide", "retouch.equal": "También en las {n} iguales", "retouch.equal.one": "También en la otra igual",
  "retouch.list": "Retoques hechos", "retouch.count": "{n} retoques", "retouch.count.one": "1 retoque", "retouch.copy": "Copiar la lista", "retouch.copied": "Lista copiada", "retouch.export": "Exportar STEP", "retouch.note": "El archivo del CAD no cambia: pasa la lista a quien lo lleve.",
  "retouch.pending": "Llegó otra versión de esta pieza. Sus retoques no están puestos.", "retouch.repeat": "Repetir retoques", "retouch.skipped": "No se pudo repetir: {list}", "retouch.repeated": "Retoques repetidos", "retouch.old": "La forma anterior ya no está en memoria.",
};
const en: Messages = {
  "retouch.title": "Retouch", "retouch.pick": "Choose a part, or click one of its faces.", "retouch.mesh": "This part comes from a mesh (STL or 3MF). Only STEP parts can be retouched by hand; ask the AI for the change.",
  "retouch.what": "Click a flat face to move it, drill it or round its edge.", "retouch.other": "This face can't be retouched here. Try a flat one or the wall of a hole.",
  "retouch.holes": "Holes", "retouch.diameter": "Diameter", "retouch.fill": "Fill", "retouch.move": "Move", "retouch.deep": "{d} deep", "retouch.through": "through",
  "retouch.face": "Push or pull", "retouch.faceHint": "Positive adds material; negative removes it", "retouch.addHole": "Hole here", "retouch.for": "For", "retouch.free": "Free diameter", "retouch.head": "Head", "retouch.none": "No seat", "retouch.counterbore": "Counterbore", "retouch.countersink": "Countersink",
  "retouch.depth": "Depth", "retouch.all": "Through", "retouch.click": "Click the face to place it elsewhere.",
  "retouch.edge": "Edge of the face", "retouch.shared": "Edge between the faces", "retouch.round": "Fillet", "retouch.chamfer": "Chamfer", "retouch.size": "Size",
  "retouch.split": "Split in two", "retouch.axis": "Perpendicular to", "retouch.place": "Cut position", "retouch.pins": "Pins", "retouch.doSplit": "Split",
  "retouch.before": "Before", "retouch.after": "After", "retouch.now": "Now", "retouch.compare": "Compare", "retouch.apply": "Apply", "retouch.cancel": "Cancel", "retouch.working": "Working…", "retouch.measures": "Size", "retouch.equal": "Also on the {n} identical ones", "retouch.equal.one": "Also on the identical one",
  "retouch.list": "Retouches made", "retouch.count": "{n} retouches", "retouch.count.one": "1 retouch", "retouch.copy": "Copy the list", "retouch.copied": "List copied", "retouch.export": "Export STEP", "retouch.note": "The CAD file does not change: pass the list to whoever keeps it.",
  "retouch.pending": "Another version of this part arrived. Its retouches are not applied.", "retouch.repeat": "Repeat retouches", "retouch.skipped": "Could not repeat: {list}", "retouch.repeated": "Retouches repeated", "retouch.old": "The previous shape is no longer in memory.",
};
export const messages = { es, en };
