/** Qué piezas son componentes de la biblioteca, y ponerles su modelo. Aparte del visor: también lo usa la página del celular. */
import type { Group, Object3D } from "three";
import type { Pose } from "../../core/contract.gen";
import type { Doc } from "../../core/store";
import { hasModel, libraryModel } from "./library";
import type { Model } from "./models";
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

const plain = (type: string): Component => ({ type, name: "", part: null, pose: null as Pose | null, props: {}, drives: null });
/** Lo que se mueve lo lleva su junta: aquí solo se dejan encendidas las luces. */
const STILL = new Set(["servo", "motor"]);

/** Pide el modelo de cada uno y lo entrega con `put` cuando llega. */
export function dressAll(list: Dressed[], circuit: Circuit, catalog: Catalog, stateOf: (id: string) => unknown, put: (part: string, look: Object3D) => void) {
  const models: { model: Model; id: string | null; still: boolean }[] = [];
  const byPart = new Map(Object.entries(circuit.components).filter(([, c]) => c.part && !c.pose).map(([id, c]) => [c.part!, id]));
  for (const x of list) {
    const spec = catalog[x.type], id = byPart.get(x.body) ?? null, c = id && circuit.components[id]!.type === x.type ? circuit.components[id]! : plain(x.type);
    if (!spec) continue;
    const wired = new Set(Object.values(circuit.wires).flatMap((w) => [w.from, w.to]).filter((e) => id && e.startsWith(`${id}.`)).map((e) => e.slice(id!.length + 1)));
    const still = STILL.has(spec.kind);
    const model: Model = libraryModel(x.type, spec, c, wired, () => {
      if (!still) model.update(id && stateOf(id));
      const arm = x.turning ? split(model.group, spec.kind === "servo") : null;
      put(x.body, model.group);
      if (arm && x.turning) put(x.turning, arm);
    });
    models.push({ model, id, still });
  }
  return models;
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
