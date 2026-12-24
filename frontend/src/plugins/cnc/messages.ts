import type { Locale, Messages } from "../../core/i18n";

export const messages: Record<Locale, Messages> = {
  es: {
    "cnc.machine": "Máquina", "cnc.print": "Impresora", "cnc.mill": "Fresadora", "cnc.program": "Programa", "cnc.result": "Comprobación", "cnc.track": "Recorrido de la fresadora", "cnc.tools": "Herramientas",
    "cnc.hint": "Elige el archivo G-code que hizo tu programa CAM. Una fresadora lo sigue entero, quita el material y avisa de choques y de cortes de más.", "cnc.pick": "Elegir archivo", "cnc.change": "Cambiar", "cnc.part": "Pieza que tiene que salir",
    "cnc.stock": "Bloque de partida, mm", "cnc.auto": "auto", "cnc.axis": "Bloque, medida {a}", "cnc.zero": "Cero del programa", "cnc.zeroAuto": "Deducirlo del archivo",
    "cnc.z.top_center": "Arriba, en el centro", "cnc.z.top_corner": "Arriba, esquina de delante a la izquierda", "cnc.z.bottom_center": "Abajo, en el centro", "cnc.z.bottom_corner": "Abajo, esquina de delante a la izquierda",
    "cnc.run": "Simular la fresadora", "cnc.again": "Simular de nuevo", "cnc.clean": "Sin choques y sin cortar de más.", "cnc.where": "Línea {n}, a las {time}",
    "cnc.time": "Tiempo simulado", "cnc.cutting": "Cortando", "cnc.removed": "Material quitado", "cnc.gouge": "Cortado de más, máximo", "cnc.left": "Sobra en la pieza, máximo", "cnc.none": "nada",
    "cnc.compare": "Comparar con la pieza", "cnc.legend": "Rojo: falta material. Ámbar: sobra.", "cnc.legendLeft": "Lo que sobra es normal si falta otro programa.",
    "cnc.assumed": "Se ha supuesto: {what}. Compruébalo antes de fiarte.", "cnc.a.stock": "el bloque", "cnc.a.axes": "cómo orientó la pieza el CAM", "cnc.a.zero": "el cero del programa", "cnc.a.grip": "lo que muerde la mordaza", "cnc.a.machine": "la máquina", "cnc.a.tools": "datos de las herramientas",
    "cnc.note": "Qué no mira", "cnc.diameter": "Diámetro de T{n}", "cnc.guessed": "supuesto", "cnc.toolHint": "El archivo no dice el diámetro de alguna. Ponlo y vuelve a simular.",
    "cnc.t.flat": "Recta", "cnc.t.ball": "Bola", "cnc.t.bull": "Tórica", "cnc.t.face": "Planear", "cnc.t.drill": "Broca", "cnc.t.vee": "Punta", "cnc.t.tap": "Macho",
    "cnc.play": "Reproducir", "cnc.pause": "Pausar", "cnc.speed": "Velocidad de la simulación", "cnc.close": "Cerrar la simulación", "cnc.line": "Línea",
    "cnc.rapid": "En vacío", "cnc.wait": "Espera", "cnc.cut": "{v} mm/min",
  },
  en: {
    "cnc.machine": "Machine", "cnc.print": "Printer", "cnc.mill": "Mill", "cnc.program": "Program", "cnc.result": "Check", "cnc.track": "Mill toolpath", "cnc.tools": "Tools",
    "cnc.hint": "Pick the G-code file your CAM program made. A mill follows all of it, removes the material and warns about collisions and overcuts.", "cnc.pick": "Choose file", "cnc.change": "Change", "cnc.part": "Part it should make",
    "cnc.stock": "Starting block, mm", "cnc.auto": "auto", "cnc.axis": "Block, {a} size", "cnc.zero": "Program zero", "cnc.zeroAuto": "Work it out from the file",
    "cnc.z.top_center": "Top, centre", "cnc.z.top_corner": "Top, front left corner", "cnc.z.bottom_center": "Bottom, centre", "cnc.z.bottom_corner": "Bottom, front left corner",
    "cnc.run": "Simulate the mill", "cnc.again": "Simulate again", "cnc.clean": "No collisions and no overcuts.", "cnc.where": "Line {n}, at {time}",
    "cnc.time": "Simulated time", "cnc.cutting": "Cutting", "cnc.removed": "Material removed", "cnc.gouge": "Largest overcut", "cnc.left": "Most left on the part", "cnc.none": "none",
    "cnc.compare": "Compare with the part", "cnc.legend": "Red: material missing. Amber: material left.", "cnc.legendLeft": "Material left is normal if another program follows.",
    "cnc.assumed": "Assumed: {what}. Check it before trusting this.", "cnc.a.stock": "the block", "cnc.a.axes": "how the CAM oriented the part", "cnc.a.zero": "the program zero", "cnc.a.grip": "the vise grip", "cnc.a.machine": "the machine", "cnc.a.tools": "tool details",
    "cnc.note": "What it doesn't check", "cnc.diameter": "Diameter of T{n}", "cnc.guessed": "assumed", "cnc.toolHint": "The file doesn't give every diameter. Enter it and simulate again.",
    "cnc.t.flat": "Flat", "cnc.t.ball": "Ball", "cnc.t.bull": "Bull nose", "cnc.t.face": "Face mill", "cnc.t.drill": "Drill", "cnc.t.vee": "V-bit", "cnc.t.tap": "Tap",
    "cnc.play": "Play", "cnc.pause": "Pause", "cnc.speed": "Simulation speed", "cnc.close": "Close the simulation", "cnc.line": "Line",
    "cnc.rapid": "Rapid", "cnc.wait": "Dwell", "cnc.cut": "{v} mm/min",
  },
};
