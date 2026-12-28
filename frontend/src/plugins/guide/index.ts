/** Guía de construcción: decidir cómo se consigue cada pieza, y un documento vivo para fabricar y montar, en pantalla y en papel. */
import { BookOpen } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import type { Store } from "../../core/store";
import { answer } from "./capture";
import { messages } from "./messages";
import { GuidePanel } from "./Panel";
import { Reader } from "./Reader";
import { created, onGuideEvent, openGuide } from "./state";

const any = (s: Store) => Object.keys(s.document?.parts ?? {}).length > 0;

export default definePlugin({
  id: "guide",
  messages,
  onEvent: (e) => { if (e.type === "guide.capture") void answer(e.data as unknown as Parameters<typeof answer>[0]); else onGuideEvent(e); },
  panels: () => [
    { id: "guide.reader", slot: "overlay", title: t("guide.title"), order: 95, component: Reader },
    { id: "guide.panel", slot: "right", title: t("guide.title"), order: 4, component: GuidePanel, modes: ["steps"], when: any, folded: true },
  ],
  extras: () => [{ id: "guide.tab", label: t("guide.tab"), icon: BookOpen, order: 10, when: created, run: openGuide }],
  actions: () => [{ id: "guide.open", label: t("guide.open"), icon: BookOpen, keywords: "construccion imprimir comprar cortar papel pdf lista", when: any, run: openGuide }],
});
