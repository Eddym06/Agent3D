import type { Locale, Messages } from "../../core/i18n";

export const messages: Record<Locale, Messages> = {
  es: {
    "verify.title": "Geometría", "verify.run": "Verificar", "verify.again": "Volver a verificar", "verify.running": "Verificando",
    "verify.hint": "Busca piezas que se cruzan, huecos que se cerrarán al fabricar y paredes demasiado finas, con las piezas donde están ahora.",
    "verify.clearance": "Holgura mínima", "verify.clearanceHint": "Por lado. Los huecos menores se avisan; tocarse es normal.",
    "verify.wall": "Pared mínima", "verify.wallHint": "Automática: dos líneas de tu boquilla en piezas impresas (0,8 mm con una de 0,4) y 0,5 mm en las demás", "verify.auto": "Automática", "verify.fixed": "Fija",
    "verify.kind.interference": "Se cruzan", "verify.kind.clearance": "Holgura justa", "verify.kind.thin_wall": "Pared fina",
    "verify.none": "Nada por debajo de los límites", "verify.noneHint": "Es una comprobación de {n} piezas quietas: no prueba que el conjunto funcione.",
    "verify.allAccepted": "Todo lo encontrado está dado por bueno", "verify.stale": "Las piezas cambiaron desde esta comprobación.",
    "verify.more": "y {n} iguales", "verify.more.one": "y 1 igual", "verify.of": "mín. {n} mm", "verify.exact": "Medido sobre las superficies exactas", "verify.about": "Medido sobre la malla, ± {n} mm",
    "verify.accept": "Es a propósito", "verify.reopen": "Volver a mirarlo", "verify.accepted": "Dados por buenos", "verify.skipped": "Sin medir el espesor", "verify.next": "Siguiente hallazgo", "verify.prev": "Hallazgo anterior",
    "verify.found": "{n} por mirar", "verify.found.one": "1 por mirar",
  },
  en: {
    "verify.title": "Geometry", "verify.run": "Verify", "verify.again": "Verify again", "verify.running": "Verifying",
    "verify.hint": "Finds parts that cross, gaps that will close when made and walls that are too thin, with the parts where they are now.",
    "verify.clearance": "Smallest gap", "verify.clearanceHint": "Per side. Smaller gaps are reported; touching is normal.",
    "verify.wall": "Thinnest wall", "verify.wallHint": "Automatic: two lines of your nozzle for printed parts (0.8 mm with a 0.4 one) and 0.5 mm for the rest", "verify.auto": "Automatic", "verify.fixed": "Set",
    "verify.kind.interference": "Crossing", "verify.kind.clearance": "Tight gap", "verify.kind.thin_wall": "Thin wall",
    "verify.none": "Nothing below the limits", "verify.noneHint": "This checks {n} still parts: it does not prove that the assembly works.",
    "verify.allAccepted": "Everything found was accepted", "verify.stale": "The parts changed since this check.",
    "verify.more": "and {n} alike", "verify.more.one": "and 1 alike", "verify.of": "min. {n} mm", "verify.exact": "Measured on the exact surfaces", "verify.about": "Measured on the mesh, ± {n} mm",
    "verify.accept": "It is on purpose", "verify.reopen": "Look at it again", "verify.accepted": "Accepted", "verify.skipped": "Thickness not measured", "verify.next": "Next finding", "verify.prev": "Previous finding",
    // Solo en inglés: en español se enseña el texto del servidor, que da más detalle.
    "verify.say.interference": "They go {mm} mm into each other.", "verify.say.interference.unknown": "They cross; one is not a closed solid, so how much cannot be measured.", "verify.say.clearance": "There are {mm} mm per side between them.", "verify.say.thin_wall": "There is a {mm} mm wall.",
    "verify.fix.interference": "If it is a press fit on purpose, accept it. If not, move them apart or trim one of them.", "verify.fix.clearance": "If it has to move or go in by hand, leave a larger gap. Fits tells you how much for your printer.", "verify.fix.thin_wall": "Thicken it to {mm} mm or more.",
    "verify.found": "{n} to look at", "verify.found.one": "1 to look at",
  },
};
