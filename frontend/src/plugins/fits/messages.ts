import type { Locale, Messages } from "../../core/i18n";

export const messages: Record<Locale, Messages> = {
  es: {
    "fits.title": "Ajustes", "fits.kind": "Tipo de ajuste", "fits.press": "Presión", "fits.snap": "Clic", "fits.turn": "Giro", "fits.slide": "Desliza",
    "fits.does.press": "Entra a la fuerza y no se suelta.", "fits.does.snap": "Una lengüeta se dobla, entra y queda sujeta.", "fits.does.turn": "Un eje que gira en su agujero.", "fits.does.slide": "Una pieza que corre por una guía.",
    "fits.printer": "Impresora", "fits.printerHint": "La misma con la que imprimirás las piezas", "fits.printerNone": "Modelo y boquilla", "fits.material": "Material", "fits.layer": "Altura de capa",
    "fits.perSide": "mm por lado", "fits.total": "{n} mm en diámetro", "fits.measured": "Medido", "fits.measured_other_layer": "Medido a otra capa", "fits.suggested": "Sugerencia", "fits.source": "Ver la fuente", "fits.forget": "Olvidar esta medida",
    "fits.size": "Medida de la probeta", "fits.sizeHint": "Diámetro del eje o ancho de la barra. Mejor parecida a la de tus piezas", "fits.create": "Crear probeta", "fits.another": "Crear otra probeta",
    "fits.which": "¿Qué hueco funcionó?", "fits.dots": "Los puntos grabados son su número.", "fits.hole": "Hueco {n}: {v} mm por lado", "fits.only": "Dejar solo la probeta en la cama", "fits.show": "Ver la probeta", "fits.remove": "Quitar la probeta del proyecto",
    "fits.needPrinter": "Escribe la impresora para poder anotarlo.", "fits.saved": "Anotado: {v} mm por lado",
    "fits.pairs": "En tus piezas", "fits.pairsHint": "Elige dos piezas que encajen, o compara todas las que unen las juntas.", "fits.compare": "Comparar las dos elegidas", "fits.compareAll": "Comparar todas las juntas", "fits.none": "No se han encontrado ajustes",
    "fits.verdict.tight": "Más justo de lo recomendado", "fits.verdict.matches": "Como se recomienda", "fits.verdict.loose": "Más suelto de lo recomendado",
    "fits.today": "hoy", "fits.want": "conviene", "fits.change": "Agujero a Ø{h} o eje a Ø{s}", "fits.changeFlat": "Sepáralas {n} mm más", "fits.changeFlatLess": "Acércalas {n} mm", "fits.notPrinted": "Una de las dos no se imprime: esta recomendación no le sirve.",
    "fits.old": "Calculado con otras condiciones: vuelve a comparar.",
  },
  en: {
    "fits.title": "Fits", "fits.kind": "Kind of fit", "fits.press": "Press", "fits.snap": "Snap", "fits.turn": "Turn", "fits.slide": "Slide",
    "fits.does.press": "Goes in by force and stays.", "fits.does.snap": "A tongue bends, enters and stays held.", "fits.does.turn": "A shaft that turns in its hole.", "fits.does.slide": "A part that runs along a guide.",
    "fits.printer": "Printer", "fits.printerHint": "The same one that will print the parts", "fits.printerNone": "Model and nozzle", "fits.material": "Material", "fits.layer": "Layer height",
    "fits.perSide": "mm per side", "fits.total": "{n} mm in diameter", "fits.measured": "Measured", "fits.measured_other_layer": "Measured, other layer", "fits.suggested": "Suggestion", "fits.source": "See the source", "fits.forget": "Forget this measurement",
    "fits.size": "Coupon size", "fits.sizeHint": "Shaft diameter or bar width. Best close to that of your parts", "fits.create": "Create coupon", "fits.another": "Create another coupon",
    "fits.which": "Which hole worked?", "fits.dots": "The engraved dots are its number.", "fits.hole": "Hole {n}: {v} mm per side", "fits.only": "Leave only the coupon on the bed", "fits.show": "Look at the coupon", "fits.remove": "Remove the coupon from the project",
    "fits.needPrinter": "Type the printer to be able to record it.", "fits.saved": "Recorded: {v} mm per side",
    "fits.pairs": "In your parts", "fits.pairsHint": "Pick two parts that fit together, or compare all those linked by joints.", "fits.compare": "Compare the two picked", "fits.compareAll": "Compare all joints", "fits.none": "No fits were found",
    "fits.verdict.tight": "Tighter than recommended", "fits.verdict.matches": "As recommended", "fits.verdict.loose": "Looser than recommended",
    "fits.today": "today", "fits.want": "better", "fits.change": "Hole to Ø{h} or shaft to Ø{s}", "fits.changeFlat": "Move them {n} mm further apart", "fits.changeFlatLess": "Move them {n} mm closer", "fits.notPrinted": "One of the two is not printed: this advice does not apply to it.",
    "fits.old": "Computed with other conditions: compare again.",
    // Solo en inglés: en español se enseña el texto del servidor.
    "fits.src.press": "Agent3D starting point, with no published source: printed holes tend to come out smaller than drawn. Print a coupon: every printer is different.",
    "fits.src.slide": "University of Florida makerspace, for the Prusa MK4 and XL: 0.20 to 0.25 mm for sliding fits. It does not say if that is per side; taken per side. Print a coupon: every printer is different.",
    "fits.src.turn": "Prusa: at least 0.3 mm for moving parts. It does not say if that is per side; taken per side. Print a coupon: every printer is different.",
    "fits.src.snap": "Hubs: 0.5 mm for snap fits in FDM. It does not say if that is per side; taken as the total, 0.25 per side. Print a coupon: every printer is different.",
    "fits.src.measured": "Measured with your coupon.", "fits.src.measured_other_layer": "Measured with your coupon, but at another layer height: repeat the coupon at this one.",
    "fits.test.press": "Push the shaft in by hand or with a light tap. Pick the first hole it fully enters without coming out when pulled.", "fits.test.turn": "Put the shaft in and turn it. Pick the smallest hole where it turns smoothly with two fingers, with no wobble.",
    "fits.test.slide": "Put the bar in and let go. Pick the smallest hole where it drops by its weight or with one finger, with no wobble.", "fits.test.snap": "Push the tongue until it clicks and pull it. Pick the smallest one it enters without forcing and stays held.",
  },
};
