/** Paneles a medida que crea la IA. La interfaz solo los dibuja: todo pasa por panels.*. */
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { PanelsPanel } from "./Panel";
import { onPanelsEvent, visible } from "./state";

export default definePlugin({
  id: "panels",
  messages: {
    es: { "panels.title": "Controles a medida", "panels.byAgent": "Lo hizo la IA para este proyecto", "panels.byYou": "Lo hiciste tú", "panels.name": "Nombre del panel", "panels.more": "Opciones de «{name}»", "panels.rename": "Cambiar nombre", "panels.delete": "Quitar", "panels.lost": "sin dato", "panels.choose": "Elige", "panels.yes": "Sí", "panels.no": "No" },
    en: { "panels.title": "Custom controls", "panels.byAgent": "Made by the AI for this project", "panels.byYou": "Made by you", "panels.name": "Panel name", "panels.more": "Options for “{name}”", "panels.rename": "Rename", "panels.delete": "Remove", "panels.lost": "no data", "panels.choose": "Choose", "panels.yes": "Yes", "panels.no": "No" },
  },
  onEvent: onPanelsEvent,
  panels: () => [{ id: "panels.list", slot: "right", title: t("panels.title"), order: 0, component: PanelsPanel, when: visible }],
});
