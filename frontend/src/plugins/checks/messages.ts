import type { Locale, Messages } from "../../core/i18n";

export const messages: Record<Locale, Messages> = {
  es: {
    "checks.title": "Requisitos", "checks.run": "Comprobar requisitos", "checks.again": "Comprobar", "checks.running": "Comprobando", "checks.add": "Añadir requisito", "checks.save": "Añadir", "checks.remove": "Quitar requisito",
    "checks.empty": "Escribe qué tiene que cumplir", "checks.emptyHint": "Decídelo antes de calcular. Se guarda con el proyecto y se vuelve a mirar tras cada cambio.",
    "checks.sum": "{pass} se cumplen, {fail} no y {unknown} por saber", "checks.note": "Solo se mira lo escrito aquí: cumplirlo no demuestra que el diseño sea seguro.",
    "checks.status.pass": "Se cumple", "checks.status.fail": "No se cumple", "checks.status.unknown": "No se sabe",
    "checks.kind": "Qué exigir", "checks.kind.no_clash": "Sin choques al moverse", "checks.kind.clearance": "Holgura entre dos piezas", "checks.kind.wall": "Pared mínima", "checks.kind.mass": "Peso máximo", "checks.kind.size": "Caber en una caja", "checks.kind.strength": "Resistencia", "checks.kind.assembles": "Que monte con errores de fabricación",
    "checks.a": "Pieza", "checks.b": "Y esta otra", "checks.min": "Mínimo", "checks.max": "Máximo", "checks.box": "Caja", "checks.study": "Estudio", "checks.factor": "Factor mínimo", "checks.noStudy": "Antes crea un estudio en el banco Resistencia.",
    "checks.why": "Motivo", "checks.whyPlaceholder": "Quién lo pide o qué evita", "checks.all": "Todo el conjunto", "checks.picked": "Lo elegido ({n})", "checks.of": "De",
    "checks.name.no_clash": "Sin choques al recorrer las juntas", "checks.name.still": "Sin choques donde están", "checks.name.clearance": "{a} y {b}, a {n} mm o más", "checks.name.wall": "{a}, pared de {n} mm o más",
    "checks.name.mass": "{a}, {n} kg como mucho", "checks.name.size": "{a} cabe en {n} mm", "checks.name.strength": "{a}, factor {n} o más", "checks.name.assembles": "{a} monta en {n} de cada 100",
    "checks.assemblesHint": "Suma el error de cada agujero y cada eje. Es una estimación: depende de tu máquina.",
    "checks.parts": "{n} piezas", "checks.there": "Mover hasta el choque", "checks.stale": "Los datos son de antes del último cambio.", "checks.noClashHint": "Lleva cada junta de tope a tope y busca piezas que se metan en otras.",
  },
  en: {
    "checks.title": "Requirements", "checks.run": "Check requirements", "checks.again": "Check", "checks.running": "Checking", "checks.add": "Add requirement", "checks.save": "Add", "checks.remove": "Remove requirement",
    "checks.empty": "Write what it has to meet", "checks.emptyHint": "Decide it before calculating. It is saved with the project and looked at again after every change.",
    "checks.sum": "{pass} met, {fail} not met and {unknown} unknown", "checks.note": "Only what is written here is checked: meeting it does not prove that the design is safe.",
    "checks.status.pass": "Met", "checks.status.fail": "Not met", "checks.status.unknown": "Unknown",
    "checks.kind": "What to require", "checks.kind.no_clash": "No clashes when moving", "checks.kind.clearance": "Gap between two parts", "checks.kind.wall": "Thinnest wall", "checks.kind.mass": "Largest weight", "checks.kind.size": "Fit in a box", "checks.kind.strength": "Strength", "checks.kind.assembles": "Goes together despite making errors",
    "checks.a": "Part", "checks.b": "And this one", "checks.min": "At least", "checks.max": "At most", "checks.box": "Box", "checks.study": "Study", "checks.factor": "Smallest factor", "checks.noStudy": "First create a study in the Strength bench.",
    "checks.why": "Reason", "checks.whyPlaceholder": "Who asks for it or what it avoids", "checks.all": "The whole assembly", "checks.picked": "The selection ({n})", "checks.of": "Of",
    "checks.name.no_clash": "No clashes over the joints' travel", "checks.name.still": "No clashes where they are", "checks.name.clearance": "{a} and {b}, {n} mm or more apart", "checks.name.wall": "{a}, wall of {n} mm or more",
    "checks.name.mass": "{a}, {n} kg at most", "checks.name.size": "{a} fits in {n} mm", "checks.name.strength": "{a}, factor {n} or more", "checks.name.assembles": "{a} goes together in {n} of every 100",
    "checks.assemblesHint": "Adds up the error of every hole and shaft. It is an estimate: it depends on your machine.",
    "checks.parts": "{n} parts", "checks.there": "Move to the clash", "checks.stale": "The data is from before the last change.", "checks.noClashHint": "Moves each joint from end to end and looks for parts that go into others.",
    // Solo en inglés: en español se enseña el texto del servidor, que da más detalle.
    "checks.say.no_clash.pass": "Nothing clashes.", "checks.say.no_clash.fail": "{a} and {b} clash.", "checks.say.clearance.pass": "There are {v} mm per side.", "checks.say.clearance.fail": "There are {v} mm per side.",
    "checks.say.wall.pass": "The thinnest wall is {v} mm.", "checks.say.wall.fail": "The thinnest wall is {v} mm.", "checks.say.mass.pass": "It weighs {v} kg.", "checks.say.mass.fail": "It weighs {v} kg.",
    "checks.say.size.pass": "It measures {v} mm.", "checks.say.size.fail": "It measures {v} mm.", "checks.say.strength.pass": "Factor {v}. It is an estimate, not a test.", "checks.say.strength.fail": "Factor {v}. It is an estimate, not a test.",
    "checks.say.assembles.pass": "{v} of every 100 would go together. It is an estimate.", "checks.say.assembles.fail": "{v} of every 100 would go together. It is an estimate.",
    "checks.say.unknown.run": "Not checked, or the design changed since.", "checks.say.unknown.solve": "Not calculated yet, only a draft, or out of date.", "checks.say.unknown": "It cannot be known: something is missing, such as a part, a material or a limit.",
  },
};
