import type { Locale, Messages } from "../../core/i18n";

export const messages: Record<Locale, Messages> = {
  es: {
    "team.title": "Equipo de IA", "team.open": "Ver el equipo", "team.close": "Plegar", "team.goal": "Se construye: {goal}",
    "team.count": "{n} IA en el equipo", "team.count.one": "1 IA en el equipo", "team.ready": "{n} de {all} módulos aceptados",
    "team.stopAll": "Parar a todas", "team.resumeAll": "Que sigan", "team.stopped": "Todas paradas",
    "team.pause": "Pausar a {name}", "team.resume": "Que siga {name}", "team.tell": "Dar una indicación a {name}", "team.undo": "Deshacer lo último de {name}: {what}", "team.undoNone": "{name} no tiene nada que deshacer",
    "team.dismiss": "Quitar a {name} del equipo", "team.goTo": "Ver lo que hace {name}", "team.director": "directora",
    "team.tellField": "Qué quieres que haga {name}", "team.tellPlaceholder": "Por ejemplo: hazla más baja", "team.send": "Enviar", "team.sent": "{name} lo leerá en su próxima llamada.",
    "team.isWorking": "Trabajando", "team.isWaiting": "Espera noticias", "team.isReady": "Espera el diseño", "team.role.workshop": "entorno y fabricación", "team.role.parts": "componentes", "team.isPaused": "En pausa", "team.isSilent": "Sin señales desde hace {n} min",
    "team.agoS": "hace {n} s", "team.agoMin": "hace {n} min", "team.noChange": "Aún no ha cambiado nada",
    "team.todo": "Sin empezar", "team.working": "En marcha", "team.delivered": "Entregado, falta aceptarlo", "team.returned": "Devuelto", "team.accepted": "Aceptado", "team.draft": "Borrador: la revisión no certifica nada.",
    "team.asks": "{name} te pregunta", "team.answer": "Contestar", "team.answerField": "Tu respuesta a {name}", "team.free": "Sin nadie: {names}", "team.questions": "{n} preguntas para ti", "team.questions.one": "1 pregunta para ti",
    "team.bench": "Ver lo que prueba {name}, en otra pestaña",
    "team.accept": "Aceptar", "team.return": "Devolver", "team.returnField": "Qué hay que cambiar en {name}", "team.reasons": "{n} motivos más", "team.reasons.one": "1 motivo más",
  },
  en: {
    "team.title": "AI team", "team.open": "Show the team", "team.close": "Collapse", "team.goal": "Building: {goal}",
    "team.count": "{n} AIs on the team", "team.count.one": "1 AI on the team", "team.ready": "{n} of {all} modules accepted",
    "team.stopAll": "Stop them all", "team.resumeAll": "Let them go on", "team.stopped": "All stopped",
    "team.pause": "Pause {name}", "team.resume": "Resume {name}", "team.tell": "Give {name} an instruction", "team.undo": "Undo {name}'s last change: {what}", "team.undoNone": "{name} has nothing to undo",
    "team.dismiss": "Remove {name} from the team", "team.goTo": "See what {name} is doing", "team.director": "director",
    "team.tellField": "What you want {name} to do", "team.tellPlaceholder": "For example: make it lower", "team.send": "Send", "team.sent": "{name} will read it on its next call.",
    "team.isWorking": "Working", "team.isWaiting": "Waiting for news", "team.isReady": "Awaits design", "team.role.workshop": "scene and making", "team.role.parts": "components", "team.isPaused": "Paused", "team.isSilent": "Silent for {n} min",
    "team.agoS": "{n} s ago", "team.agoMin": "{n} min ago", "team.noChange": "Nothing changed yet",
    "team.todo": "Not started", "team.working": "In progress", "team.delivered": "Delivered, awaiting acceptance", "team.returned": "Returned", "team.accepted": "Accepted", "team.draft": "Draft: the review certifies nothing.",
    "team.asks": "{name} asks you", "team.answer": "Answer", "team.answerField": "Your answer to {name}", "team.free": "Nobody on: {names}", "team.questions": "{n} questions for you", "team.questions.one": "1 question for you",
    "team.bench": "See what {name} is testing, in another tab",
    "team.accept": "Accept", "team.return": "Return", "team.returnField": "What to change in {name}", "team.reasons": "{n} more reasons", "team.reasons.one": "1 more reason",
  },
};
