import type { Messages } from "../../core/i18n";

const es: Messages = {
  "safety.mode": "Revisar", "safety.context": "Cómo se usará", "safety.title": "Riesgos", "safety.use": "Para qué es", "safety.usePlaceholder": "Para qué es y quién lo usa",
  "safety.ask.carries_load": "¿Aguanta peso o fuerza?", "safety.ask.holds_people": "¿Sostiene a alguien o hay gente debajo?", "safety.ask.children": "¿Habrá niños cerca?", "safety.ask.fixed": "¿Va atornillado o fijado?", "safety.ask.food": "¿Toca alimentos?", "safety.ask.outdoors": "¿Estará a la intemperie?",
  "safety.yes": "Sí", "safety.no": "No", "safety.load": "Carga prevista", "safety.loadHint": "10 N son aproximadamente 1 kg colgado", "safety.age": "Edad mínima", "safety.years": "años", "safety.temp": "Temperatura máxima", "safety.tempHint": "Un coche al sol pasa de 60 °C",
  "safety.missing": "Quedan {n} preguntas sin responder en «Cómo se usará». Cambian el resultado.", "safety.missing.one": "Queda una pregunta sin responder en «Cómo se usará». Cambia el resultado.",
  "safety.run": "Revisar riesgos", "safety.again": "Revisar otra vez", "safety.running": "Revisando…", "safety.hint": "Busca dedos atrapados, vuelcos, filos, piezas que un niño puede tragar y materiales que no aguantan.",
  "safety.stale": "El diseño o el uso cambiaron después de esta revisión.", "safety.none": "Estas reglas no ven riesgos", "safety.allDone": "Todo anotado", "safety.noneHint": "No significa que no los haya: mira abajo lo que no se pudo comprobar.",
  "safety.found": "{n} riesgos", "safety.found.one": "{n} riesgo", "safety.level.high": "Grave", "safety.level.medium": "Importante", "safety.level.low": "Menor",
  "safety.action": "Qué hacer", "safety.test": "Prueba física que lo aclara", "safety.unknown": "Qué falta por saber", "safety.basis": "En qué se basa",
  "safety.handle": "Anotar qué hice", "safety.reopen": "Volver a pendiente", "safety.what": "Qué hiciste con este riesgo", "safety.whatPlaceholder": "Por ejemplo: probado con 300 N sin deformarse", "safety.save": "Guardar",
  "safety.done": "Anotados", "safety.blind": "Lo que no se ha mirado", "safety.note": "Lista de riesgos posibles, no un certificado. Si alguien puede hacerse daño, haz pruebas físicas y consulta a un profesional.",
};
const en: Messages = {
  "safety.mode": "Review", "safety.context": "How it will be used", "safety.title": "Risks", "safety.use": "What it's for", "safety.usePlaceholder": "What it's for and who uses it",
  "safety.ask.carries_load": "Does it carry weight or force?", "safety.ask.holds_people": "Does it hold someone, or is anyone below?", "safety.ask.children": "Will children be around?", "safety.ask.fixed": "Is it bolted or fixed?", "safety.ask.food": "Does it touch food?", "safety.ask.outdoors": "Will it be outdoors?",
  "safety.yes": "Yes", "safety.no": "No", "safety.load": "Expected load", "safety.loadHint": "10 N is about 1 kg hanging", "safety.age": "Minimum age", "safety.years": "yr", "safety.temp": "Highest temperature", "safety.tempHint": "A car in the sun goes above 60 °C",
  "safety.missing": "{n} questions unanswered in “How it will be used”. They change the result.", "safety.missing.one": "One question unanswered in “How it will be used”. It changes the result.",
  "safety.run": "Review risks", "safety.again": "Review again", "safety.running": "Reviewing…", "safety.hint": "Looks for trapped fingers, tipping, sharp edges, parts a child could swallow and materials that won't hold.",
  "safety.stale": "The design or its use changed after this review.", "safety.none": "These rules see no risks", "safety.allDone": "All noted", "safety.noneHint": "That doesn't mean there are none: see below what couldn't be checked.",
  "safety.found": "{n} risks", "safety.found.one": "{n} risk", "safety.level.high": "Serious", "safety.level.medium": "Important", "safety.level.low": "Minor",
  "safety.action": "What to do", "safety.test": "Physical test that settles it", "safety.unknown": "What we don't know yet", "safety.basis": "Based on",
  "safety.handle": "Note what I did", "safety.reopen": "Back to pending", "safety.what": "What you did about this risk", "safety.whatPlaceholder": "For example: tested at 300 N without bending", "safety.save": "Save",
  "safety.done": "Noted", "safety.blind": "What wasn't checked", "safety.note": "A list of possible risks, not a certificate. If someone could get hurt, run physical tests and ask a professional.",
};
export const messages = { es, en };
