import type { Messages } from "../../core/i18n";

export const es: Messages = {
  "assembly.place": "Colocar", "assembly.move": "Mover y girar", "assembly.fit": "Encajar caras", "assembly.stop": "Dejar de mover",
  "assembly.nothing": "Selecciona una pieza para moverla o encajarla.", "assembly.exploded": "Con las piezas separadas no se pueden colocar.",
  "assembly.position": "Posición del centro", "assembly.rotate": "Girar", "assembly.rotateBy": "Ángulo de giro", "assembly.rotateLeft": "Girar en sentido contrario", "assembly.rotateRight": "Girar",
  "assembly.axis": "Eje {a}", "assembly.rotAxis": "Eje de giro", "assembly.space": "Ejes", "assembly.world": "Mundo", "assembly.local": "Pieza",
  "assembly.step": "Paso", "assembly.stepMm": "Paso al desplazar", "assembly.stepDeg": "Paso al girar", "assembly.stepHint": "0 = libre. Con Mayús pulsada no se aplica.",
  "assembly.byJoint": "Seguir la junta", "assembly.byJointHint": "La pieza solo se mueve como permite «{name}».",
  "assembly.away": "Fuera de su sitio", "assembly.reset": "Volver a su sitio", "assembly.setHome": "Fijar aquí", "assembly.setHomeHint": "Esta pasa a ser su posición de montaje", "assembly.homeSet": "Nueva posición de montaje guardada",
  "assembly.lock": "Bloquear para que no se mueva", "assembly.unlock": "Desbloquear", "assembly.locked": "Bloqueada: no se puede mover.",
  "assembly.assemble": "Armar todo", "assembly.disassemble": "Separar todo", "assembly.moved": "{n} piezas fuera de su sitio", "assembly.moved.one": "1 pieza fuera de su sitio",
  "assembly.fit1": "Elige una cara de la pieza que se mueve.", "assembly.fit2": "Ahora, con Ctrl, una cara de la pieza de destino.", "assembly.fitKinds": "Plana con plana, o cilindro con cilindro.",
  "assembly.moves": "Se mueve", "assembly.stays": "Se queda", "assembly.swap": "Intercambiar", "assembly.flip": "Dar la vuelta", "assembly.center": "Centrar", "assembly.offset": "Separación",
  "assembly.clearance": "Holgura en diámetro", "assembly.interference": "Apriete en diámetro", "assembly.apply": "Encajar", "assembly.cancel": "Cancelar",
  "assembly.collisions": "Choques", "assembly.check": "Buscar choques", "assembly.checkSelection": "Buscar en la selección", "assembly.tolerance": "Tolerancia", "assembly.toleranceHint": "Hasta esta profundidad se considera contacto",
  "assembly.free": "Sin choques", "assembly.freeHint": "{n} piezas revisadas, {c} contactos.", "assembly.overlaps": "{n} choques", "assembly.overlaps.one": "1 choque",
  "assembly.stale": "Algo ha cambiado desde esta revisión.", "assembly.contacts": "{n} contactos", "assembly.contacts.one": "1 contacto", "assembly.contact": "contacto", "assembly.crossing": "se cruzan", "assembly.joined": "Las une una junta: puede ser un ajuste a propósito.",
  "assembly.focus": "Ver el choque entre {a} y {b}", "assembly.closeFocus": "Ver todo otra vez", "assembly.volume": "Volumen común", "assembly.gap": "Separación", "assembly.error": "Error posible",
};

export const en: Messages = {
  "assembly.place": "Place", "assembly.move": "Move and rotate", "assembly.fit": "Mate faces", "assembly.stop": "Stop moving",
  "assembly.nothing": "Select a part to move or mate it.", "assembly.exploded": "Parts can't be placed while they are separated.",
  "assembly.position": "Center position", "assembly.rotate": "Rotate", "assembly.rotateBy": "Rotation angle", "assembly.rotateLeft": "Rotate the other way", "assembly.rotateRight": "Rotate",
  "assembly.axis": "{a} axis", "assembly.rotAxis": "Rotation axis", "assembly.space": "Axes", "assembly.world": "World", "assembly.local": "Part",
  "assembly.step": "Step", "assembly.stepMm": "Move step", "assembly.stepDeg": "Rotate step", "assembly.stepHint": "0 = free. Hold Shift to ignore it.",
  "assembly.byJoint": "Follow the joint", "assembly.byJointHint": "The part only moves the way “{name}” allows.",
  "assembly.away": "Out of place", "assembly.reset": "Put back", "assembly.setHome": "Keep here", "assembly.setHomeHint": "This becomes its assembled position", "assembly.homeSet": "New assembled position saved",
  "assembly.lock": "Lock so it can't move", "assembly.unlock": "Unlock", "assembly.locked": "Locked: it can't be moved.",
  "assembly.assemble": "Assemble all", "assembly.disassemble": "Separate all", "assembly.moved": "{n} parts out of place", "assembly.moved.one": "1 part out of place",
  "assembly.fit1": "Pick a face of the part that moves.", "assembly.fit2": "Now Ctrl-click a face of the target part.", "assembly.fitKinds": "Flat to flat, or cylinder to cylinder.",
  "assembly.moves": "Moves", "assembly.stays": "Stays", "assembly.swap": "Swap", "assembly.flip": "Flip", "assembly.center": "Center", "assembly.offset": "Offset",
  "assembly.clearance": "Diameter clearance", "assembly.interference": "Diameter interference", "assembly.apply": "Mate", "assembly.cancel": "Cancel",
  "assembly.collisions": "Collisions", "assembly.check": "Find collisions", "assembly.checkSelection": "Check selection", "assembly.tolerance": "Tolerance", "assembly.toleranceHint": "Up to this depth it counts as contact",
  "assembly.free": "No collisions", "assembly.freeHint": "{n} parts checked, {c} contacts.", "assembly.overlaps": "{n} collisions", "assembly.overlaps.one": "1 collision",
  "assembly.stale": "Something changed since this check.", "assembly.contacts": "{n} contacts", "assembly.contacts.one": "1 contact", "assembly.contact": "contact", "assembly.crossing": "crossing", "assembly.joined": "A joint links them: it may be an intended fit.",
  "assembly.focus": "Show the collision between {a} and {b}", "assembly.closeFocus": "Show everything again", "assembly.volume": "Shared volume", "assembly.gap": "Gap", "assembly.error": "Possible error",
};
