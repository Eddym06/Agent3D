/** Visor 3D: escena, cámaras, entornos, explosión, sección y selección. */
import { ArrowsOutCardinal, CircleHalf, CornersOut, Cube as CubeIcon, Gauge, GridNine, Knife, Perspective, Polygon, Sun } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { type Action, definePlugin } from "../../core/plugins";
import { type Store, useStore } from "../../core/store";
import { measure } from "./bench";
import { Cube } from "./Cube";
import { ENVIRONMENTS } from "./environments";
import { en, es } from "./messages";
import { clearSelection, mounted, setView, useViewer, visibleSelection } from "./state";
import {
  CameraTools, ExplodeTool, FinishTool, LookTool, PickTool, SectionTool, toggleExplode, toggleFinish, toggleProjection, toggleSection, VIEW_KEYS,
} from "./tools";
import { Viewport } from "./Viewport";

const hasParts = (s: Store) => Object.keys(s.document?.parts ?? {}).length > 0;

export default definePlugin({
  id: "viewer",
  viewport: Viewport,
  messages: { es, en },
  modes: () => [{ id: "assemble", label: t("viewer.assemble"), icon: CubeIcon, order: 10 }],
  panels: () => [{ id: "viewer.cube", slot: "overlay", title: t("viewer.views"), order: 10, component: Cube }],
  tools: () => [
    { id: "viewer.pick", order: 10, group: "pick", component: PickTool },
    { id: "viewer.camera", order: 20, group: "camera", component: CameraTools },
    { id: "viewer.look", order: 30, group: "look", component: LookTool },
    { id: "viewer.finish", order: 31, group: "look", component: FinishTool },
    { id: "viewer.explode", order: 40, group: "inspect", component: ExplodeTool },
    { id: "viewer.section", order: 41, group: "inspect", component: SectionTool },
  ],
  actions: () => {
    const list: Action[] = [
      { id: "viewer.fit", label: t("viewer.fit"), icon: CornersOut, keys: "f", keywords: "zoom centrar", run: () => void mounted.stage?.fit(visibleSelection()) },
      { id: "viewer.fitAll", label: t("viewer.fitAll"), icon: CornersOut, keys: "shift+f", keywords: "zoom centrar", run: () => void mounted.stage?.fit() },
      ...VIEW_KEYS.map(([v, key]) => ({ id: `viewer.view.${v}`, label: `${t("viewer.viewFrom")}: ${t(`viewer.view.${v}`)}`, icon: CubeIcon, keys: key, keywords: "camara", run: () => void mounted.stage?.view(v) })),
      { id: "viewer.projection", label: t("viewer.projection"), icon: Perspective, keys: "p", keywords: "ortografica perspectiva camara", run: toggleProjection },
      { id: "viewer.pickFaces", label: t("viewer.togglePick"), icon: Polygon, keys: "q", keywords: "cara pieza seleccionar", run: () => useViewer.setState((s) => ({ pick: s.pick === "face" ? "part" : "face" })) },
      { id: "viewer.explode", label: t("viewer.toggleExplode"), icon: ArrowsOutCardinal, keys: "x", keywords: "explosion separar armar", run: () => toggleExplode() },
      { id: "viewer.section", label: t("viewer.toggleSection"), icon: Knife, keys: "c", keywords: "seccion cortar interior", run: toggleSection },
      { id: "viewer.finish", label: t("viewer.toggleFinish"), icon: CircleHalf, keys: "v", keywords: "solido gris color acabado", run: toggleFinish },
      { id: "viewer.grid", label: t("viewer.toggleGrid"), icon: GridNine, keys: "g", keywords: "plano suelo", run: () => setView({ grid: !useStore.getState().session?.grid }) },
      ...ENVIRONMENTS.map((id) => ({ id: `viewer.env.${id}`, label: `${t("viewer.environment")}: ${t(`viewer.env.${id}`)}`, icon: Sun, keywords: "fondo luz aspecto", run: () => setView({ environment: id }) })),
      { id: "viewer.deselect", label: t("viewer.deselect"), keys: "escape", run: clearSelection, when: (s) => (s.session?.selection.parts.length ?? 0) + (s.session?.selection.faces.length ?? 0) > 0 && !document.querySelector(":popover-open") },
    ];
    if (import.meta.env.DEV) list.push({ id: "viewer.bench", label: t("viewer.bench"), icon: Gauge, keywords: "fps rendimiento", run: () => void measure() });
    return list.map((a) => ({ ...a, when: a.when ?? hasParts }));
  },
});
