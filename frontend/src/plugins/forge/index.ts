/** Diseños en ForgeDown: mover sus medidas viendo la pieza cambiar, qué cumple y qué hizo cada paso. El lenguaje está en el servidor (forge.*). */
import { Ruler } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { type Store, useStore } from "../../core/store";
import "./forge.css";
import { messages } from "./messages";
import { ForgePanel } from "./Panel";
import { Handles } from "./Handles";
import { ForgeStage } from "./Stage";
import { offered } from "./state";
import { UnfinishedNotice } from "./Unfinished";

const modes = ["assemble"];
const here = (s: Store) => s.session?.mode === "assemble" && offered(s);

export default definePlugin({
  id: "forge",
  messages,
  panels: () => [
    { id: "forge.panel", slot: "right", simpleOrder: -1, title: t("forge.title"), order: 9, component: ForgePanel, modes, when: here },
    { id: "forge.stage", slot: "overlay", title: t("forge.title"), order: 32, component: ForgeStage, modes, when: here },
    { id: "forge.handles", slot: "overlay", title: t("forge.route"), order: 33, component: Handles, modes, when: here },
    { id: "forge.unfinished", slot: "overlay", title: t("forge.unfinished"), order: 34, component: UnfinishedNotice },
  ],
  actions: () => [{ id: "forge.open", label: t("forge.title"), icon: Ruler, keywords: "medidas ancho alto grosor deslizador parametro forgedown design slider", when: here, run: () => {
    const s = useStore.getState();
    if (!s.ui.right) s.setUi({ right: true });
    requestAnimationFrame(() => document.querySelector(".forge")?.scrollIntoView({ block: "center", behavior: "smooth" }));
  } }],
});
