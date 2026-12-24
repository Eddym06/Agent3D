/** Descargar las piezas para el taller: imprimir, cortar o abrir en otro CAD. Los archivos los escribe el servidor (export.*, shape.export). */
import { DownloadSimple } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { Download, openDownload } from "./Dialog";
import "./exports.css";
import { messages } from "./messages";
import { any } from "./state";

export default definePlugin({
  id: "exports",
  messages,
  panels: () => [{ id: "exports.dialog", slot: "overlay", title: t("exports.title"), order: 96, component: Download }],
  actions: () => [{ id: "exports.open", label: t("exports.open"), icon: DownloadSimple, when: any, run: openDownload,
    keywords: "exportar descargar bajar stl 3mf step dxf svg imprimir laser cortar export download print cut" }],
});
