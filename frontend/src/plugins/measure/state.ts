/** Estado de la herramienta Medir en esta ventana y las medidas guardadas, ya calculadas por el servidor. */
import { create } from "zustand";
import { call, CommandError, run } from "../../core/api";
import { getScene, type Vec3 } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { clearFocus, setTool } from "../assembly/state";
import { setHover, useViewer } from "../viewer/state";
import { edgesOf, type EntityRef, forgetEdges, type Target, targetAt, type Use, usual } from "./pick";

export type Kind = "distance" | "angle" | "radius" | "area" | "length" | "position";
export interface Reading {
  kind: Kind; value: number | null; unit: "mm" | "mm2" | "deg"; of: string[]; points: Vec3[]; exact: boolean; note?: string;
  delta_mm?: Vec3; parallel_mm?: number; angle_deg?: number; diameter_mm?: number; supplement_deg?: number; center?: Vec3; at?: Vec3;
}
export type Saved = { id: string; name: string; visible: boolean; author: "human" | "agent"; refs: EntityRef[] } & (
  ({ status: "ok" } & Reading) | { status: "lost"; kind: Kind; why: string; of: string[]; last: { value: number | null; unit: Reading["unit"] } });
export interface Pick extends Target { /** Lo eligió la persona: no se cambia solo. */ fixed?: boolean }

export const useMeasure = create<{
  active: boolean; hover: Target | null; picks: Pick[]; angle: boolean; reading: Reading | null; error: string | null; busy: boolean;
  list: Saved[]; open: string | null;
}>(() => ({ active: false, hover: null, picks: [], angle: false, reading: null, error: null, busy: false, list: [], open: null }));

const set = useMeasure.setState, get = useMeasure.getState;
const doc = () => useStore.getState().document as Doc | null;
export const BENCHES = ["assemble", "motion", "strength", "review"];
export const refsOf = (picks: Pick[]) => picks.map((p) => p.ref);

let asked = 0;
async function read() {
  const { picks, angle } = get(), mine = ++asked;
  if (!picks.length) { set({ reading: null, error: null, busy: false }); return; }
  set({ busy: true });
  try {
    const { result } = await call<Reading>("measure.take", { refs: refsOf(picks), kind: picks.length === 2 && angle ? "angle" : "auto" }, { quiet: true });
    if (mine === asked) set({ reading: result, error: null, busy: false });
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
    if (mine === asked) set({ reading: null, error: e.error.message, busy: false });
  }
}

export function setPicks(picks: Pick[]) {
  // Con dos cosas, de los agujeros interesa el eje; con una sola, la superficie.
  const next = picks.map((p) => (p.fixed ? p : { ...p, ref: { ...p.ref, use: picks.length === 2 ? usual(p.kind) : ("surface" as Use) } }));
  set({ picks: next });
  void read();
}
export const setUse = (i: number, use: Use) => setPicks(get().picks.map((p, k) => (k === i ? { ...p, fixed: true, ref: { ...p.ref, use } } : p)));
export const drop = (i: number) => setPicks(get().picks.filter((_, k) => k !== i));
export const setAngle = (angle: boolean) => { set({ angle }); void read(); };

const same = (a: Target | null, b: Target | null) => JSON.stringify(a) === JSON.stringify(b);
const probe = {
  move(x: number, y: number, alt: boolean) {
    const scene = getScene(), d = doc();
    const hover = scene && d ? targetAt(scene, d, x, y, alt, () => undefined) : null;
    if (!same(hover, get().hover)) set({ hover });
    setHover(hover?.ref.face ? { part: hover.ref.part, face: hover.ref.face } : null);
    return hover !== null;
  },
  leave() { set({ hover: null }); },
  full: () => get().picks.length === 2,
  click(x: number, y: number, alt: boolean) {
    const scene = getScene(), d = doc(), t = scene && d ? targetAt(scene, d, x, y, alt, () => undefined) : null;
    if (!t) return;
    const { picks } = get(), again = picks.findIndex((p) => same({ ref: { ...p.ref, use: "surface" }, kind: p.kind }, t));
    if (again >= 0) drop(again);
    else setPicks(picks.length === 1 ? [picks[0]!, t] : [t]);
  },
};

export function setActive(active: boolean) {
  if (active === get().active) return;
  if (active) {
    setTool("none");
    clearFocus();
    const d = doc(), faces = useStore.getState().session?.selection.faces ?? [];
    // Las caras ya seleccionadas sirven de punto de partida, también con el teclado.
    const start = faces.slice(0, 2).flatMap((f) => { const face = d?.geometries[d.parts[f.part]?.geometry ?? ""]?.faces.find((x) => x.id === f.face); return face ? [{ ref: { part: f.part, face: f.face, edge: null, point: null, use: "surface" as Use }, kind: face.kind }] : []; });
    for (const p of Object.values(d?.parts ?? {})) edgesOf(p.geometry);
    useViewer.setState({ probe });
    set({ active: true, hover: null });
    setPicks(start);
  } else {
    asked++;
    useViewer.setState({ probe: null });
    setHover(null);
    set({ active: false, hover: null, picks: [], reading: null, error: null, busy: false });
  }
}

/** Escape: primero suelta lo elegido y después cierra. */
export const back = () => { if (get().picks.length) setPicks([]); else setActive(false); };

export async function save() {
  const { picks, reading } = get();
  if (!reading) return;
  const r = await run<{ id: string }>("measure.add", { refs: refsOf(picks), kind: reading.kind });
  if (r) { set({ open: r.id }); setPicks([]); }
}

export async function refresh() {
  if (!Object.keys((doc()?.ext?.measure as { items?: object } | undefined)?.items ?? {}).length) { if (get().list.length) set({ list: [] }); return; }
  const r = await run<{ measures: Saved[] }>("measure.list", {}, { quiet: true });
  if (r) set({ list: r.measures });
}

let timer = 0;
/** Las medidas dependen de dónde están las piezas y de su forma. */
export const later = () => { clearTimeout(timer); timer = window.setTimeout(() => { void refresh(); if (get().picks.length) void read(); }, 60); };

useStore.subscribe((s, p) => {
  const a = s.document, b = p.document;
  if (a?.id !== b?.id) { forgetEdges(); setActive(false); set({ list: [], open: null }); later(); return; }
  if (a?.parts !== b?.parts || a?.geometries !== b?.geometries || a?.ext?.measure !== b?.ext?.measure) later();
  if (s.session?.mode !== p.session?.mode && !BENCHES.includes(s.session?.mode ?? "")) setActive(false);
});
