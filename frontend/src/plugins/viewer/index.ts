/** Visor 3D. La Fase 0 trae lo mínimo para que el resto pueda trabajar; las fases 1 a 3 lo desarrollan. */
import { CornersOut, Cube } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import { getScene } from "../../core/scene";
import { Viewport } from "./Viewport";

export default definePlugin({
  id: "viewer",
  viewport: Viewport,
  messages: {
    es: { "viewer.fit": "Encuadrar todo", "viewer.assemble": "Ensamblar", "viewer.canvas": "Vista 3D del proyecto",
      "viewer.noWebgl": "Este navegador no puede mostrar gráficos 3D.", "viewer.noWebglHint": "Activa la aceleración por hardware o prueba con otro navegador." },
    en: { "viewer.fit": "Fit all", "viewer.assemble": "Assemble", "viewer.canvas": "3D view of the project",
      "viewer.noWebgl": "This browser can't show 3D graphics.", "viewer.noWebglHint": "Turn on hardware acceleration or try another browser." },
  },
  modes: () => [{ id: "assemble", label: t("viewer.assemble"), icon: Cube, order: 10 }],
  actions: () => [{ id: "viewer.fit", label: t("viewer.fit"), icon: CornersOut, keys: "f", run: () => void getScene()?.fit() }],
});
