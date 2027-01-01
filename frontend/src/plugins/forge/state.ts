/** Editor de una pieza diseñada en ForgeDown. Mientras se mueve una medida, el servidor calcula la forma y no guarda nada; al soltar se cambia el diseño. */
import { create } from "zustand";
import { call, CommandError } from "../../core/api";
import { designsOf, designText } from "../../core/designs";
import { t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { type Store, useStore } from "../../core/store";
import { decodeMesh, type PartMesh } from "../viewer/mesh";
import type { Route, RouteChange } from "./route";

export type Value = number | string;
export type Values = Record<string, Value>;
export interface Param { name: string; label: string; value: Value; unit: string; min?: number; max?: number; options?: Value[]; formula?: boolean }
export interface Step { name: string; op: string; line: number; text: string; route?: object }
export interface Check { line: number; rule: string; ok: boolean; value: string; why?: string }
interface Facts { size: number[]; volume_mm3: number; params: Param[]; checks?: Check[]; skipped?: string[]; warnings: string[] }
export interface Design extends Facts { part: string; name: string; source: string; in_sync: boolean; steps: Step[]; face_ids?: Record<string, string[]>; /** Sus piezas largas, para editarlas en el visor. */ routes: Route[] }
export interface Live extends Facts { mesh: PartMesh; routes?: Route[]; /** Lo que hay que darle a forge.edit para guardar este recorrido. */ change?: object }
type Trouble = { message: string; hint?: string | null };

export const useForge = create<{
  design: Design | null; /** De qué versión de la pieza es `design`. */ key: string;
  /** Medidas que se están moviendo y aún no son del diseño. */ moving: Values; /** Cambio que se está probando en un recorrido. */ bending: RouteChange | null;
  live: Live | null; error: Trouble | null; saving: boolean; /** Paso iluminado. */ lit: string | null;
  /** Pieza larga que se edita, si hay varias, y su punto elegido. */ step: string | null; point: number | null;
}>(() => ({ design: null, key: "", moving: {}, bending: null, live: null, error: null, saving: false, lit: null, step: null, point: null }));

export const designed = (s: Store) => Object.keys(designsOf(s.document?.ext)).filter((id) => s.document!.parts[id]);
/** La pieza elegida, si tiene diseño; sin nada elegido, la única que lo tenga. */
export function subject(s: Store): string | null {
  const all = designed(s), sel = s.session?.selection, ids = new Set([...(sel?.parts ?? []), ...(sel?.faces ?? []).map((f) => f.part)]);
  if (ids.size) return ids.size === 1 && all.includes([...ids][0]!) ? [...ids][0]! : null;
  return all.length === 1 ? all[0]! : null;
}
export const offered = (s: Store) => {
  const sel = s.session?.selection;
  return subject(s) !== null || (designed(s).length > 0 && !sel?.parts.length && !sel?.faces.length);
};
/** Cambia cuando cambia el diseño o la pieza por cualquier camino. */
export const versionOf = (s: Store, part: string) => JSON.stringify([part, designText(s.document?.ext, part), s.document?.parts[part]?.geometry]);

/** Salto cómodo para una barra: unos cien pasos con números redondos. Las cantidades van de una en una. */
export function stride(p: Param): number {
  if (!p.unit && [p.value, p.min, p.max].every((v) => Number.isInteger(v))) return 1;
  const raw = ((p.max ?? 100) - (p.min ?? 0)) / 100;
  if (!(raw > 0)) return 0.1;
  const ten = 10 ** Math.floor(Math.log10(raw)), k = raw / ten;
  return Number((ten * (k < 1.5 ? 1 : k < 3.5 ? 2 : k < 7.5 ? 5 : 10)).toPrecision(1));
}
/** Caras de un paso, con todo lo que lleva dentro si es un componente. */
export const facesOf = (d: Design, step: string) =>
  [...new Set(Object.entries(d.face_ids ?? {}).filter(([name]) => name === step || name.startsWith(`${step}.`) || name.startsWith(`${step}[`)).flatMap(([, ids]) => ids))];
/** Paso al que pertenece una cara: el último que la nombra. */
export const ownerOf = (d: Design, face: string) => d.steps.findLast((s) => facesOf(d, s.name).includes(face))?.name ?? null;
/** Solo lo que de verdad cambia. */
export const changed = (d: Design, moving: Values): Values => Object.fromEntries(Object.entries(moving).filter(([k, v]) => d.params.find((p) => p.name === k)?.value !== v));

const unpack = (text: string) => decodeMesh(Uint8Array.from(atob(text), (c) => c.charCodeAt(0)).buffer);
const drop = (live: Live | null) => { live?.mesh.surface.dispose(); live?.mesh.edges.dispose(); };

type Ask = { params: Values } | { route: RouteChange };
let turn = 0, busy: Promise<void> | null = null, wanted: Ask | null = null, good: Values = {}, goodRoute: object | null = null;
/** Olvida lo que se estaba moviendo. */
export function rest(error: Trouble | null = null) {
  turn++;
  wanted = null;
  good = {};
  goodRoute = null;
  const { live } = useForge.getState();
  useForge.setState({ moving: {}, bending: null, live: null, error, saving: false });
  drop(live);
}

export async function load(part: string, key: string) {
  let r: Design;
  try {
    const read = (await call<Omit<Design, "routes">>("forge.read", { part, faces: true, whole: true }, { quiet: true })).result;
    const long = read.in_sync && read.steps.some((s) => s.route);
    r = { ...read, routes: long ? (await call<{ routes: Route[] }>("forge.routes", { part }, { quiet: true })).result.routes : [] };
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
    if (key === versionOf(useStore.getState(), part)) useForge.setState({ error: e.error });
    return;
  }
  if (key !== versionOf(useStore.getState(), part)) return;
  useForge.setState((s) => ({ design: r, key, lit: s.design?.part === part && r.steps.some((x) => x.name === s.lit) ? s.lit : null }));
}

/** Una petición a la vez, y siempre la última medida: arrastrar no hace cola. */
async function pump() {
  while (wanted) {
    const ask = wanted, now = turn, d = useForge.getState().design;
    wanted = null;
    if (!d) return;
    try {
      const { result: r } = await call<Omit<Live, "mesh"> & { mesh: string }>("forge.glimpse", { part: d.part, ...ask }, { quiet: true });
      if (now !== turn) return;
      const old = useForge.getState().live;
      if ("route" in ask) goodRoute = r.change ?? null;
      else good = ask.params;
      useForge.setState({ live: { ...r, mesh: unpack(r.mesh) }, error: null });
      requestAnimationFrame(() => drop(old));
    } catch (e) {
      if (!(e instanceof CommandError)) throw e;
      if (now === turn) useForge.setState({ error: e.error });
    }
  }
}
export function move(name: string, value: Value) {
  const { design, moving, saving } = useForge.getState();
  if (!design?.in_sync || saving) return;
  const next = { ...moving, [name]: value };
  useForge.setState({ moving: next });
  wanted = { params: next };
  busy ??= pump().finally(() => { busy = null; });
}

/** Prueba un cambio en un recorrido. Siempre entero, contado desde lo guardado. */
export function reroute(route: RouteChange) {
  const { design, saving } = useForge.getState();
  if (!design?.in_sync || saving) return;
  useForge.setState({ bending: route });
  wanted = { route };
  busy ??= pump().finally(() => { busy = null; });
}

/** Lo que tarda el visor en tener la forma nueva: hasta entonces se queda la de prueba. */
const arrived = (part: string, was: unknown) => new Promise<void>((done) => {
  const end = performance.now() + 3000;
  const look = () => (getScene()?.partObject(part) !== was || performance.now() > end ? done() : setTimeout(look, 16));
  look();
});
/** Al soltar. Si la última medida no se puede, se queda la última que sí. `tie`: se soltó sobre una cara; si esa no vale, no se engancha a otra por la que se pasó. */
export async function settle(tie = false) {
  while (busy) await busy;
  const { design, moving, bending, error, saving } = useForge.getState();
  if (!design || saving) return;
  if (bending) {
    if (!goodRoute || !Object.keys(goodRoute).length || (tie && error)) return rest(error);
    await change(goodRoute, error && { message: error.message, hint: [error.hint, t("forge.keptRoute")].filter(Boolean).join(" ") });
    return;
  }
  if (!Object.keys(moving).length) return;
  const params = changed(design, error ? good : moving);
  if (!Object.keys(params).length) return rest(error);
  useForge.setState({ saving: true });
  await change({ params }, error && { message: error.message, hint: t("forge.kept") });
}
/** Cambia el diseño de verdad: un paso que se puede deshacer. */
export async function change(what: object, error: Trouble | null = null): Promise<boolean> {
  const { design } = useForge.getState();
  if (!design) return false;
  const part = design.part, was = getScene()?.partObject(part), before = useStore.getState().document?.parts[part]?.geometry;
  useForge.setState({ saving: true });
  try {
    await call("forge.edit", { part, ...what }, { quiet: true });
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
    rest(e.error);
    return false;
  }
  // El cambio llega por los eventos, que pueden venir un instante después de la respuesta.
  await new Promise((r) => setTimeout(r, 30));
  if (useStore.getState().document?.parts[part]?.geometry !== before) await arrived(part, was);
  await load(part, versionOf(useStore.getState(), part));
  rest(error);
  return true;
}
