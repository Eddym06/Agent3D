/** Árbol de piezas, propiedades de la selección y avisos de importación. */
import { ArrowLineDown, Eye, EyeSlash, FolderSimplePlus, PencilSimple, Selection, Trash } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { definePlugin } from "../../core/plugins";
import type { Store } from "../../core/store";
import { visibleSelection } from "../viewer/state";
import { MeshImport, inspectMeshes, openMeshes } from "./MeshImport";
import { Focus } from "./Focus";
import { en, es } from "./messages";
import { Properties } from "./Properties";
import { deleteParts, drop, groupParts, hideParts, isolateParts, onImport, showAll, useTree } from "./state";
import { NoticeActions, Notices, renameSelected, Tree, TreeActions } from "./Tree";

const hasParts = (s: Store) => Object.keys(s.document?.parts ?? {}).length > 0;
const chosen = (s: Store) => (s.session?.selection.parts.length ?? 0) + (s.session?.selection.faces.length ?? 0) > 0;

export default definePlugin({
  id: "tree",
  messages: { es, en },
  onEvent: onImport,
  files: () => [{ extensions: [".stl", ".3mf"], open: openMeshes, openPath: (path) => inspectMeshes([path]) }],
  panels: () => [
    { id: "tree.mesh", slot: "overlay", title: t("tree.mesh.go"), order: 95, component: MeshImport },
    { id: "tree.focus", slot: "overlay", title: t("tree.seeAll"), order: 30, component: Focus },
    { id: "tree.notices", slot: "left", title: t("tree.notices"), order: 5, component: Notices, actions: NoticeActions, when: () => useTree.getState().notices.length > 0 },
    { id: "tree.parts", slot: "left", title: t("tree.title"), order: 10, component: Tree, actions: TreeActions },
    { id: "tree.properties", slot: "right", simple: (s) => s.session?.mode === "assemble" && (s.session?.selection.parts.length ?? 0) + (s.session?.selection.faces.length ?? 0) > 0, title: t("tree.properties"), order: 10, component: Properties, when: hasParts },
  ],
  actions: () => [
    { id: "tree.hide", label: t("tree.hide"), icon: EyeSlash, keys: "h", when: chosen, run: () => hideParts(visibleSelection()) },
    { id: "tree.showAll", label: t("tree.showAll"), icon: Eye, keys: "shift+h", when: hasParts, run: showAll },
    { id: "tree.isolate", label: t("tree.isolate"), icon: Selection, keys: "i", keywords: "aislar", when: chosen, run: () => isolateParts(visibleSelection()) },
    { id: "tree.rename", label: t("tree.rename"), icon: PencilSimple, keys: "F2", when: chosen, run: renameSelected },
    { id: "tree.group", label: t("tree.group"), icon: FolderSimplePlus, keywords: "conjunto", when: chosen, run: () => void groupParts() },
    { id: "tree.drop", label: t("tree.drop"), icon: ArrowLineDown, keywords: "suelo mesa apoyar", when: (s) => s.session?.mode === "assemble" && hasParts(s), run: () => drop(visibleSelection()) },
    { id: "tree.delete", label: t("tree.delete"), icon: Trash, keys: "delete", keywords: "borrar quitar", when: chosen, run: () => void deleteParts() },
  ],
});
