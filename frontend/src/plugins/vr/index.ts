/** Realidad virtual: el modelo delante de ti, a tamaño real, con unas gafas conectadas a este equipo. */
import { VirtualReality } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { messages } from "./messages";
import { enter, look, useVr } from "./session";

void look();
(navigator as { xr?: XRSystem }).xr?.addEventListener?.("devicechange", () => void look());

export default definePlugin({
  id: "vr",
  messages,
  actions: () => [{ id: "vr.enter", label: t("vr.enter"), icon: VirtualReality, keywords: "vr realidad virtual gafas headset quest webxr", when: () => useVr.getState().ready && !useVr.getState().on, run: () => void enter() }],
});
