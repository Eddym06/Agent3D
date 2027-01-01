/** Hacer un video del proyecto: la persona elige qué sale, o lo pide la IA (video.make), y una ventana lo graba. */
import { FilmSlate } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { Videos } from "./Dialog";
import { messages } from "./messages";
import { onVideoEvent } from "./record";
import { any, onJob, openVideo } from "./state";
import "./video.css";

export default definePlugin({
  id: "video",
  messages,
  onEvent: (e) => { onVideoEvent(e); onJob(e); },
  panels: () => [{ id: "video.dialog", slot: "overlay", title: t("video.title"), order: 97, component: Videos }],
  actions: () => [{ id: "video.open", label: t("video.open"), icon: FilmSlate, when: any, run: openVideo, keywords: "video grabar pelicula mp4 animacion montaje corte movimiento movie record film" }],
});
