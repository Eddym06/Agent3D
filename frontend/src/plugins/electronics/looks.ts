/** Los componentes que un diseño toma de la biblioteca (`use mega = biblioteca.arduino_mega`) se ven con su modelo, no con la forma sencilla que usan los cálculos. */
import { useEffect } from "react";
import type { Group, Object3D } from "three";
import type { Pose } from "../../core/contract.gen";
import { getScene, type SceneApi, withScene } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { useLive } from "../motion/live";
import { hasModel, libraryModel } from "./library";
import type { Model } from "./models";
import { benchOf, circuitOf, loadCatalog, useElectronics } from "./state";
import type { Catalog, Circuit, Component } from "./types";

interface Design { source?: string; geometry?: string; set?: string; piece?: string }
/** Un componente dibujado: su cuerpo, y la pieza aparte que gira con él, si la hay. */
export interface Dressed { type: string; body: string; turning: string | null }

const uses = new Map<string, Map<string, string>>();
/** Qué pide cada diseño a la biblioteca: nombre de la copia → tipo. */
function usesOf(source: string): Map<string, string> {
  let out = uses.get(source);
  if (!out) {
    out = new Map([...source.matchAll(/^[ \t]*use[ \t]+(\p{L}[\p{L}\p{N}_]*)[ \t]*=[ \t]*biblioteca\.([\w]+)/gmu)].map((m) => [m[1]!, m[2]!]));
    if (uses.size > 40) uses.clear();
    uses.set(source, out);
  }
  return out;
}

/** Los componentes de la biblioteca que siguen tal cual: uno retocado a mano enseña su forma de verdad. */
export function dressed(doc: Pick<Doc, "parts" | "ext">, known: (type: string) => boolean = hasModel): Dressed[] {
  const designs = (doc.ext?.forge as { parts?: Record<string, Design> } | undefined)?.parts ?? {}, found = new Map<string, Dressed>();
  for (const [id, d] of Object.entries(designs)) {
    const at = d.piece?.lastIndexOf(".") ?? -1;
    if (at < 1 || !d.source || doc.parts[id]?.geometry !== d.geometry) continue;
    const copy = d.piece!.slice(0, at), type = usesOf(d.source).get(copy.replace(/\[\d+\]$/, "")), key = `${d.set}/${copy}`;
    if (!type || !known(type)) continue;
    const one = found.get(key) ?? { type, body: "", turning: null };
    if (/^(brazo|eje|cabeza)$/.test(d.piece!.slice(at + 1))) one.turning = id; else one.body = id;
    found.set(key, one);
  }
  return [...found.values()].filter((x) => x.body);
}

/** Espera, sin pasarse, a que los modelos hayan llegado: una imagen de la guía no debe salir con la forma sencilla. */
export async function looksReady(limit = 6000) {
  for (const end = performance.now() + limit; performance.now() < end;) {
    const list = dressed(useStore.getState().document ?? { parts: {}, ext: {} }), scene = getScene();
    if (!list.length || list.every((x) => (scene?.partObject(x.body)?.children.length ?? 0) > 2)) return;
    await new Promise((ok) => setTimeout(ok, 80));
  }
}

const plain = (type: string): Component => ({ type, name: "", part: null, pose: null as Pose | null, props: {}, drives: null });
/** Lo que se mueve lo lleva su junta: aquí solo se dejan encendidas las luces. */
const STILL = new Set(["servo", "motor"]);

function dress(scene: SceneApi, list: Dressed[], circuit: Circuit, catalog: Catalog) {
  const models: { model: Model; id: string | null; still: boolean }[] = [], put: string[] = [];
  const byPart = new Map(Object.entries(circuit.components).filter(([, c]) => c.part && !c.pose).map(([id, c]) => [c.part!, id]));
  for (const x of list) {
    const spec = catalog[x.type], id = byPart.get(x.body) ?? null, c = id && circuit.components[id]!.type === x.type ? circuit.components[id]! : plain(x.type);
    if (!spec) continue;
    const wired = new Set(Object.values(circuit.wires).flatMap((w) => [w.from, w.to]).filter((e) => id && e.startsWith(`${id}.`)).map((e) => e.slice(id!.length + 1)));
    const model: Model = libraryModel(x.type, spec, c, wired, () => {
      const still = STILL.has(spec.kind);
      if (!still) model.update((id && benchOf()?.components[id]) || null);
      const arm = x.turning ? split(model.group, spec.kind === "servo") : null;
      scene.setPartLook(x.body, model.group);
      put.push(x.body);
      if (arm && x.turning) { scene.setPartLook(x.turning, arm); put.push(x.turning); }
    });
    models.push({ model, id, still: STILL.has(spec.kind) });
  }
  return {
    show: () => { let lit = false; for (const m of models) if (!m.still && m.id) lit = m.model.update(benchOf()?.components[m.id] ?? null) || lit; if (lit) scene.invalidate(); },
    dispose: () => { put.forEach((id) => scene.setPartLook(id, null)); models.forEach((m) => m.model.dispose()); },
  };
}

/** Aparta lo que gira, para que vaya con su pieza. El brazo de la biblioteca sale hacia +X con el servo a 90 grados. */
function split(group: Group, servo: boolean): Object3D | null {
  const moving = ["eje", "brazo", "cabeza"].flatMap((n) => { const o = group.getObjectByName(n); return o ? [o] : []; });
  if (!moving.length) return null;
  const arm = group.clone(false);
  arm.clear();
  for (const o of moving) { if (servo) o.rotation.z = Math.PI / 2; arm.add(o); }
  return arm;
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
