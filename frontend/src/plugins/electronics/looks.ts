/** Los componentes que un diseño toma de la biblioteca (`use mega = biblioteca.arduino_mega`) se ven con su modelo, no con la forma sencilla que usan los cálculos. */
import { useEffect } from "react";
import { getScene, type SceneApi, withScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { useLive } from "../motion/live";
import { dressAll, dressed, type Dressed } from "./dressed";
import { benchOf, circuitOf, loadCatalog, useElectronics } from "./state";
import type { Catalog, Circuit } from "./types";

export { dressed };

/** Espera, sin pasarse, a que los modelos hayan llegado: una imagen de la guía no debe salir con la forma sencilla. */
export async function looksReady(limit = 6000) {
  for (const end = performance.now() + limit; performance.now() < end;) {
    const list = dressed(useStore.getState().document ?? { parts: {}, ext: {} }), scene = getScene();
    if (!list.length || list.every((x) => (scene?.partObject(x.body)?.children.length ?? 0) > 2)) return;
    await new Promise((ok) => setTimeout(ok, 80));
  }
}

function dress(scene: SceneApi, list: Dressed[], circuit: Circuit, catalog: Catalog) {
  const put: string[] = [];
  const models = dressAll(list, circuit, catalog, (id) => benchOf()?.components[id] ?? null, (part, look) => { scene.setPartLook(part, look); put.push(part); });
  return {
    show: () => { let lit = false; for (const m of models) if (!m.still && m.id) lit = m.model.update(benchOf()?.components[m.id] ?? null) || lit; if (lit) scene.invalidate(); },
    dispose: () => { put.forEach((id) => scene.setPartLook(id, null)); models.forEach((m) => m.model.dispose()); },
  };
}

/** Vigila el diseño mientras la ventana esté abierta, en cualquier vista. */
function watchLooks(): () => void {
  let key = "", off = () => {}, asked = false;
  const refresh = () => {
    const doc = useStore.getState().document, list = doc ? dressed(doc) : [], catalog = useElectronics.getState().catalog;
    if (list.length && !catalog && !asked) { asked = true; void loadCatalog().finally(() => { asked = false; }); }
    const circuit = circuitOf(), mine = new Set(list.map((x) => x.body));
    const now = !catalog || !list.length ? "" : JSON.stringify([doc!.id, list, Object.entries(circuit.components).filter(([, c]) => c.part && mine.has(c.part)), Object.values(circuit.wires).map((w) => [w.from, w.to])]);
    if (now === key) return;
    key = now;
    off();
    off = now ? withScene((scene) => { const view = dress(scene, list, circuit, catalog!), quiet = useLive.subscribe(view.show); return () => { quiet(); view.dispose(); }; }) : () => {};
  };
  let last = useStore.getState().document;
  const offs = [useStore.subscribe((s) => { if (s.document !== last) { last = s.document; refresh(); } }), useElectronics.subscribe((s, p) => { if (s.catalog !== p.catalog) refresh(); })];
  refresh();
  return () => { offs.forEach((f) => f()); off(); key = ""; };
}

/** No pinta nada en la interfaz: solo mantiene vestidas las piezas. */
export function Looks() {
  useEffect(watchLooks, []);
  return null;
}
