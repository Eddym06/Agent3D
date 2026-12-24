/** Taller de gestos: la persona graba sus manos con la cámara y los pasos de armado las repiten. La cámara nunca se enciende desde aquí:
 * solo con el botón del taller. */
import { HandPalm } from "@phosphor-icons/react";
import { createElement } from "react";
import { run } from "../../core/api";
import type { Event } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { useStore } from "../../core/store";
import { IconButton } from "../../ui";
import { messages } from "./messages";
import { forget, mount } from "./stage";
import { StepPanel, useLibrary } from "./StepPanel";
import { Workshop } from "./Workshop";
import { fresh, load, refresh, setTool, useStudio } from "./studio";
import type { Label } from "./types";

const open = () => void run("gestures.open", {});

async function opened(p: { gesture?: string | null; tool?: string | null; label?: Label | null }) {
  useStudio.setState({ open: true });
  await refresh();
  if (!p.gesture && !p.tool && !p.label) return;
  const s = useStudio.getState();
  // Lo que la persona tiene sin guardar no se pisa.
  if (s.dirty && s.draft.takes.length) { useStore.getState().toast({ kind: "info", message: t("gestures.busyOpen") }); return; }
  if (p.gesture) { await load(p.gesture); return; }
  fresh(p.label ? { label: p.label } : {});
  if (p.tool) setTool(p.tool);
}

function onEvent(e: Event) {
  if (e.type === "gestures.open") void opened(e.data as Parameters<typeof opened>[0]);
  else if (e.type === "gestures.changed") { useLibrary.setState((s) => ({ version: s.version + 1 })); if (useStudio.getState().open) void refresh(); }
  else if (e.type === "project.opened") forget();
}

export default definePlugin({
  id: "gestures",
  messages,
  onEvent,
  onScene: mount,
  over: Workshop,
  top: () => createElement(IconButton, { icon: HandPalm, label: t("gestures.open"), onClick: open }),
  panels: () => [{ id: "gestures.step", slot: "right", simple: () => false, title: t("gestures.step"), order: 4.5, component: StepPanel, modes: ["steps"], when: (s) => s.session?.mode === "steps" && (s.document?.steps.length ?? 0) > 0, folded: true }],
  actions: () => [{ id: "gestures.open", label: t("gestures.open"), icon: HandPalm, keywords: "gesto camara mano grabar", run: open }],
});
