/** Traer un ensamble del SolidWorks de este PC. La IA usa los mismos comandos: cad.find y cad.convert. */
import { Cube } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { CadDialog, openCad } from "./Dialog";
import { messages } from "./messages";

export default definePlugin({
  id: "cad",
  messages,
  panels: () => [{ id: "cad.dialog", slot: "overlay", title: t("cad.title"), order: 90, component: CadDialog }],
  actions: () => [{ id: "cad.open", label: t("cad.title"), icon: Cube, keywords: "solidworks sldasm ensamble cad importar", run: openCad }],
});
