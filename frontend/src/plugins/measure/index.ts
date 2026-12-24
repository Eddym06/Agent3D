/** Medir entre caras, aristas, esquinas, ejes y centros, con cotas en la escena que siguen a las piezas. */
import { Ruler } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import type { Store } from "../../core/store";
import { messages } from "./messages";
import { MeasurePanel, MeasureTool, PanelActions } from "./panels";
import { Stage } from "./Stage";
import { back, BENCHES, later, save, setActive, useMeasure } from "./state";

const here = (s: Store) => BENCHES.includes(s.session?.mode ?? "") && Object.keys(s.document?.parts ?? {}).length > 0;
const active = () => useMeasure.getState().active;

export default definePlugin({
  id: "measure",
  messages,
  onEvent: (e) => { if (e.type === "hello" || e.type === "project.opened") later(); },
  tools: () => [{ id: "measure.tool", order: 42, group: "inspect", component: MeasureTool, modes: BENCHES }],
  panels: () => [
    { id: "measure.stage", slot: "overlay", title: t("measure.title"), order: 30, component: Stage },
    { id: "measure.list", slot: "right", simple: (s) => Object.keys((s.document?.ext?.measure as { items?: object } | undefined)?.items ?? {}).length > 0, title: t("measure.list"), order: 16, component: MeasurePanel, actions: PanelActions, modes: BENCHES,
      when: (s) => Object.keys((s.document?.ext?.measure as { items?: object } | undefined)?.items ?? {}).length > 0 },
  ],
  actions: () => [
    { id: "measure.toggle", label: t("measure.title"), icon: Ruler, keys: "d", keywords: "distancia angulo radio diametro cota regla", when: here, run: () => setActive(!active()) },
    { id: "measure.back", label: t("measure.drop"), keys: "escape", when: () => active() && !document.querySelector(":popover-open"), run: back },
    { id: "measure.save", label: t("measure.save"), keys: "enter", when: () => active() && useMeasure.getState().reading !== null, run: () => void save() },
  ],
});
