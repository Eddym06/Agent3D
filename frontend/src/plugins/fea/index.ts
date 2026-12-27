/** Banco Resistencia: sujetar, cargar y calcular una pieza; ver tensiones y deformación sobre ella. */
import { Barbell, Eye, Play } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import type { Store } from "../../core/store";
import { messages } from "./messages";
import { ConditionsPanel, ResultActions, ResultPanel, SolvePanel, StudyActions, StudyPanel, ViewPanel } from "./panels";
import { Stage } from "./Stage";
import { activeStudy, benchOpen, kindOf, onFeaEvent, sharedOf, show, solve, useFea } from "./state";

const modes = ["strength"];
const hasStudy = (s: Store) => ((s.document?.ext?.fea?.studies as unknown[] | undefined)?.length ?? 0) > 0;
/** Una pieza suelta se calcula sin estudio: su resultado también abre el banco. */
const hasWork = (s: Store) => hasStudy(s) || !!sharedOf(s).result || useFea.getState().results.length > 0;
const current = () => activeStudy(useFea.getState().studies, sharedOf());

export default definePlugin({
  id: "fea",
  messages,
  onEvent: onFeaEvent,
  modes: () => [{ id: "strength", label: t("fea.mode"), icon: Barbell, order: 40, when: hasWork }],
  panels: () => [
    { id: "fea.stage", slot: "overlay", title: t("fea.mode"), order: 10, component: Stage, modes },
    { id: "fea.view", slot: "right", simpleOrder: -1, title: t("fea.view"), order: 0, component: ViewPanel, modes, when: hasWork },
    { id: "fea.study", slot: "right", simple: "fold", unfold: (s) => !hasStudy(s), title: t("fea.study"), order: 1, component: StudyPanel, actions: StudyActions, modes },
    { id: "fea.conditions", slot: "right", title: t("fea.conditions"), order: 2, component: ConditionsPanel, modes, when: hasStudy },
    { id: "fea.solve", slot: "right", title: t("fea.solvePanel"), order: 3, component: SolvePanel, modes, when: hasStudy },
    { id: "fea.result", slot: "right", simpleOrder: 0, title: t("fea.result"), order: 4, component: ResultPanel, actions: ResultActions, modes, when: () => useFea.getState().result !== null },
  ],
  actions: () => [
    { id: "fea.solve", label: t("fea.solve"), icon: Play, keywords: "resistencia tension fem elementos finitos", when: () => benchOpen() && !useFea.getState().busy && current()?.missing.length === 0, run: () => void solve(current()!.id, kindOf(useFea.getState().results, sharedOf())) },
    { id: "fea.animate", label: t("fea.play"), icon: Play, keys: "space", when: () => benchOpen() && useFea.getState().result !== null, run: () => show({ animate: !sharedOf().animate }) },
    { id: "fea.map", label: t("fea.showMap"), icon: Eye, when: () => benchOpen() && useFea.getState().result !== null, run: () => show({ visible: sharedOf().visible === false }) },
  ],
});
