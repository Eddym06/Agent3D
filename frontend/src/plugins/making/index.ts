/** Banco Fabricación: cómo se hace cada pieza, desde el material en bruto. */
import { Factory, Play, SkipBack, SkipForward } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import type { Store } from "../../core/store";
import { messages } from "./messages";
import { BuyPanel, ListPanel, PiecePanel } from "./panels";
import { Stage } from "./Stage";
import { made, onMakingEvent, step, togglePlay, useMaking, whole } from "./state";
import { Transport } from "./Transport";

const modes = ["making"];
const here = (s: Store) => s.session?.mode === "making" && Object.keys(s.document?.parts ?? {}).length > 0;
const ready = (s: Store) => here(s) && !useMaking.getState().assembling && made(useMaking.getState().pieces).length > 0;

export default definePlugin({
  id: "making",
  messages,
  onEvent: onMakingEvent,
  modes: () => [{ id: "making", label: t("making.mode"), icon: Factory, order: 28 }],
  panels: () => [
    { id: "making.stage", slot: "overlay", title: t("making.mode"), order: 20, component: Stage, modes, when: here },
    { id: "making.list", slot: "right", title: t("making.list"), order: 1, component: ListPanel, modes, when: here },
    { id: "making.piece", slot: "right", simple: "fold", title: t("making.piece"), order: 2, component: PiecePanel, modes, when: here },
    { id: "making.buy", slot: "right", simple: () => false, title: t("making.buy"), order: 3, component: BuyPanel, modes, when: (s) => here(s) && Object.keys(s.document!.parts).length > 1 },
    { id: "making.transport", slot: "bottom", title: t("making.track"), order: 10, component: Transport, modes, when: here },
  ],
  actions: () => [
    { id: "making.whole", label: t("making.whole"), icon: Factory, keywords: "proceso entero pelicula ensamblar armar", when: here, run: () => void whole() },
    { id: "making.play", label: t("making.playPause"), icon: Play, keys: "space", when: ready, run: togglePlay },
    { id: "making.previous", label: t("making.previous"), icon: SkipBack, keys: ",", when: ready, run: () => void step(-1) },
    { id: "making.next", label: t("making.next"), icon: SkipForward, keys: ".", when: ready, run: () => void step(1) },
  ],
});
