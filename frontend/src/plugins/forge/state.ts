/** Editor de una pieza diseñada en ForgeDown. Mientras se mueve una medida, el servidor calcula la forma y no guarda nada; al soltar se cambia el diseño. */
import { create } from "zustand";
import { call, CommandError } from "../../core/api";
import { t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { type Store, useStore } from "../../core/store";
import { decodeMesh, type PartMesh } from "../viewer/mesh";

export type Value = number | string;
export type Values = Record<string, Value>;
export interface Param { name: string; label: string; value: Value; unit: string; min?: number; max?: number; options?: Value[]; formula?: boolean }
export interface Step { name: string; op: string; line: number; text: string }
export interface Check { line: number; rule: string; ok: boolean; value: string; why?: string }
interface Facts { size: number[]; volume_mm3: number; params: Param[]; checks?: Check[]; skipped?: string[]; warnings: string[] }
export interface Design extends Facts { part: string; name: string; source: string; in_sync: boolean; steps: Step[]; face_ids?: Record<string, string[]> }
export interface Live extends Facts { mesh: PartMesh }
type Trouble = { message: string; hint?: string | null };

export const useForge = create<{
  design: Design | null; /** De qué versión de la pieza es `design`. */ key: string;
  /** Medidas que se están moviendo y aún no son del diseño. */ moving: Values;
  live: Live | null; error: Trouble | null; saving: boolean; /** Paso iluminado. */ lit: string | null;
}>(() => ({ design: null, key: "", moving: {}, live: null, error: null, saving: false, lit: null }));

interface Kept { source: string; geometry: string }
const kept = (s: Store) => (s.document?.ext?.forge as { parts?: Record<string, Kept> } | undefined)?.parts ?? {};
export const designed = (s: Store) => Object.keys(kept(s)).filter((id) => s.document!.parts[id]);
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
export const versionOf = (s: Store, part: string) => JSON.stringify([part, kept(s)[part]?.source, s.document?.parts[part]?.geometry]);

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

let turn = 0, busy: Promise<void> | null = null, wanted: Values | null = null, good: Values = {};
/** Olvida lo que se estaba moviendo. */
export function rest(error: Trouble | null = null) {
  turn++;
  wanted = null;
  good = {};
  const { live } = useForge.getState();
  useForge.setState({ moving: {}, live: null, error, saving: false });
  drop(live);
}

export async function load(part: string, key: string) {
  let r: Design;
  try {
    r = (await call<Design>("forge.read", { part, faces: true }, { quiet: true })).result;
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
    const values = wanted, now = turn, d = useForge.getState().design;
    wanted = null;
    if (!d) return;
    try {
      const { result: r } = await call<Omit<Live, "mesh"> & { mesh: string }>("forge.glimpse", { part: d.part, params: values }, { quiet: true });
      if (now !== turn) return;
      const old = useForge.getState().live;
      good = values;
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
  wanted = next;
  busy ??= pump().finally(() => { busy = null; });
}

/** Lo que tarda el visor en tener la forma nueva: hasta entonces se queda la de prueba. */
const arrived = (part: string, was: unknown) => new Promise<void>((done) => {
  const end = performance.now() + 3000;
  const look = () => (getScene()?.partObject(part) !== was || performance.now() > end ? done() : setTimeout(look, 16));
  look();
});
/** Al soltar. Si la última medida no se puede, se queda la última que sí. */
export async function settle() {
  while (busy) await busy;
  const { design, moving, error, saving } = useForge.getState();
  if (!design || saving || !Object.keys(moving).length) return;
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
