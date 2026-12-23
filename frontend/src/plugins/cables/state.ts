/** Cables: lo que se está trazando, el cable abierto y los avisos que calcula el servidor. */
import { Quaternion, Vector3 } from "three";
import { create } from "zustand";
import { run } from "../../core/api";
import type { Cable, CablePoint, Event } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { getScene, type Vec3 } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { clearFocus, setTool } from "../assembly/state";
import { setActive as setMeasuring } from "../measure/state";
import { setHover, useViewer } from "../viewer/state";
import { type Curve, curve } from "./path";

export type Kind = NonNullable<Cable["kind"]>;
export interface Warning {
  kind: "lost" | "bend" | "crosses" | "stretch" | "slack" | "bend_moving"; level: "high" | "medium" | "low"; message: string; fix: string; at: Vec3 | null;
  value?: number; unit?: string; limit?: number; points?: number[]; span?: [number, number]; part_name?: string; from_mm?: number; to_mm?: number; joint_name?: string; missing_mm?: number; spare_mm?: number; radius_mm?: number;
}
export interface Report { id: string; length_mm: number | null; cut_mm: number | null; radius_mm: number | null; lost_points: number[]; warnings: Warning[]; slack_needed: number | null; skipped_joints: { joint: string; name: string }[] }
/** Un sitio pulsado. Con `normal`, el cable descansa sobre la superficie y se levanta medio diámetro. */
export interface Spot { part: string; face: string | null; point: Vec3; normal: Vec3 | null }
export interface Trace { points: Spot[]; hover: Spot | null; kind: Kind; diameter: number; radius: number | null; busy: boolean }
/** Esperando un clic para llevar un punto a otro sitio o añadir uno. */
export type Placing = { index: number | null; hover: Spot | null };

export const useCables = create<{ open: string | null; point: number | null; trace: Trace | null; placing: Placing | null; reports: Record<string, Report> }>(() => ({ open: null, point: null, trace: null, placing: null, reports: {} }));
const set = useCables.setState, get = useCables.getState;
const doc = () => useStore.getState().document as Doc | null;
export const cableOf = (id: string | null) => (id ? (doc()?.cables[id] as Required<Cable> | undefined) : undefined);
export const BENCH = "assemble";
/** Radio mínimo que se supone si no se da: el mismo que usa el servidor. */
export const usual = (kind: Kind, diameter: number) => (kind === "cable" ? 4 : 6) * diameter;

// --- Puntos en la escena --------------------------------------------------------------------------

function spotAt(x: number, y: number, alt: boolean): Spot | null {
  const scene = getScene(), hit = scene?.pick(x, y), d = doc(), object = hit && scene!.partObject(hit.part);
  if (!hit || !object || !d) return null;
  object.updateWorldMatrix(true, false);
  const face = hit.face && alt ? d.geometries[d.parts[hit.part]!.geometry]?.faces.find((f) => f.id === hit.face) : undefined;
  if (face) {
    // Con Alt, el centro de la cara; en un agujero, el centro de su eje: el cable pasa por dentro.
    if (face.axis && face.axis_origin) {
      const o = new Vector3(...face.axis_origin), a = new Vector3(...face.axis).normalize(), c = new Vector3(...face.center);
      return { part: hit.part, face: hit.face, point: round(o.addScaledVector(a, c.sub(o).dot(a)).toArray()), normal: null };
    }
    return { part: hit.part, face: hit.face, point: round(face.center), normal: hit.normal };
  }
  return { part: hit.part, face: hit.face, point: round(object.worldToLocal(new Vector3(...hit.point)).toArray()), normal: hit.normal };
}
const round = (v: Vec3) => v.map((x) => Math.round(x * 1e3) / 1e3) as Vec3;

/** Un sitio en el mundo; levantado si el cable descansa ahí. */
export function spotWorld(s: Spot, lift: number): Vec3 | null {
  const object = getScene()?.partObject(s.part);
  if (!object) return null;
  const p = new Vector3(...s.point).applyQuaternion(object.quaternion).add(object.position);
  if (s.normal && lift) p.addScaledVector(new Vector3(...s.normal), lift);
  return p.toArray();
}

/** Lo pulsado, convertido en puntos: en medio descansa sobre la superficie, y en los extremos sale recto de la cara antes de doblar. */
export function route(tr: Trace, spots = tr.points): (Spot & { lift: number })[] {
  const min = tr.radius ?? usual(tr.kind, tr.diameter), lead = Math.max(min * 0.75, tr.diameter * 2), out: (Spot & { lift: number })[] = [];
  spots.forEach((s, i) => {
    const end = i === 0 || i === spots.length - 1, stub = { ...s, face: null, lift: lead };
    if (end && s.normal && spots.length > 1) out.push(...(i === 0 ? [{ ...s, lift: 0 }, stub] : [stub, { ...s, lift: 0 }]));
    else out.push({ ...s, lift: end ? 0 : tr.diameter / 2 });
  });
  return out;
}
/** El recorrido en curso, con el puntero como último punto. */
export const traceCurve = (tr: Trace): Curve | null => curve(route(tr, tr.hover ? [...tr.points, tr.hover] : tr.points).map((s) => spotWorld(s, s.lift)));

export const pointWorld = (p: CablePoint, d: Doc, where?: "home"): Vec3 | null => {
  const a = p.anchor ?? {}, local = new Vector3(...((a.point ?? [0, 0, 0]) as Vec3));
  if (!a.part) return local.toArray();
  const part = d.parts[a.part], object = where ? undefined : getScene()?.partObject(a.part);
  if (!part) return null;
  if (object) return local.applyQuaternion(object.quaternion).add(object.position).toArray();
  const pose = (where ? part.home : part.pose)!;
  return local.applyQuaternion(new Quaternion(...(pose.quat as [number, number, number, number]))).add(new Vector3(...(pose.position as Vec3))).toArray();
};

/** El mismo sitio, ya levantado, en los ejes de su pieza. */
function spotLocal(s: Spot & { lift: number }): Vec3 {
  const at = spotWorld(s, s.lift), object = getScene()?.partObject(s.part);
  return at && object ? round(object.worldToLocal(new Vector3(...at)).toArray()) : s.point;
}

// --- Trazar ---------------------------------------------------------------------------------------

const probe = {
  move(x: number, y: number, alt: boolean) {
    const hover = spotAt(x, y, alt), s = get();
    setHover(hover ? { part: hover.part, face: hover.face } : null);
    if (s.trace) set({ trace: { ...s.trace, hover } });
    else if (s.placing) set({ placing: { ...s.placing, hover } });
    return hover !== null;
  },
  leave() { const s = get(); if (s.trace?.hover) set({ trace: { ...s.trace, hover: null } }); else if (s.placing?.hover) set({ placing: { ...s.placing, hover: null } }); },
  click(x: number, y: number, alt: boolean) {
    const hit = spotAt(x, y, alt), s = get();
    if (!hit) return;
    if (s.trace) set({ trace: { ...s.trace, points: [...s.trace.points, hit], hover: null } });
    else if (s.placing) void put(hit);
  },
};

function grab() {
  setTool("none");
  clearFocus();
  setMeasuring(false);
  useViewer.setState({ probe });
}
function release() {
  if (useViewer.getState().probe === probe) useViewer.setState({ probe: null });
  setHover(null);
}

let last: Pick<Trace, "kind" | "diameter" | "radius"> = { kind: "cable", diameter: 5, radius: null };
export function startTrace() {
  if (get().trace) return;
  if (useStore.getState().session?.mode !== BENCH) void run("view.set", { mode: BENCH });
  grab();
  set({ trace: { points: [], hover: null, busy: false, ...last }, placing: null, open: null, point: null });
}
export function patchTrace(p: Partial<Trace>) {
  const { trace } = get();
  if (!trace) return;
  const next = { ...trace, ...p };
  last = { kind: next.kind, diameter: next.diameter, radius: next.radius };
  set({ trace: next });
}
export const undoPoint = () => { const { trace } = get(); if (trace) set({ trace: { ...trace, points: trace.points.slice(0, -1) } }); };
export function stop() { release(); set({ trace: null, placing: null }); }

export async function finish() {
  const { trace } = get();
  if (!trace || trace.points.length < 2 || trace.busy) return;
  patchTrace({ busy: true });
  const made = await run<{ id: string }>("cables.create", {
    kind: trace.kind, diameter: trace.diameter, ...(trace.radius && { min_bend_radius: trace.radius }),
    points: route(trace).map((s) => ({ part: s.part, face: s.face, point: s.lift ? spotLocal(s) : s.point })),
  });
  if (!made) { patchTrace({ busy: false }); return; }
  stop();
  set({ open: made.id, point: null });
}

// --- Editar ---------------------------------------------------------------------------------------

/** index = punto que se lleva a otro sitio; null = añadir uno nuevo. */
export function placePoint(index: number | null) { grab(); set({ placing: { index, hover: null }, point: index }); }
async function put(hit: Spot) {
  const { open, placing } = get(), c = cableOf(open);
  if (!c || !placing) return;
  const end = placing.index === 0 || placing.index === c.points.length - 1, where = { part: hit.part, face: hit.face, point: hit.point, rest: hit.normal !== null && !end };
  stop();
  if (placing.index === null) await run("cables.add_point", { cable: c.id, ...where });
  else await run("cables.set_point", { cable: c.id, index: placing.index, ...where });
}

export const openCable = (id: string | null) => { if (get().placing) stop(); set({ open: id, point: null }); };
export const update = (cable: string, p: object) => run("cables.update", { cable, ...p });

/** Encuadra un cable por sus piezas. */
export function frame(c: Cable) {
  const d = doc(), ids = [...new Set(c.points.map((p) => p.anchor?.part).filter((p): p is string => !!p && !!d?.parts[p]))];
  if (ids.length) void getScene()?.fit(ids);
}
/** Vuela al sitio de un aviso sin cambiar desde dónde se mira. */
export function lookAt(at: Vec3 | null, near: number) {
  const scene = getScene();
  if (!scene || !at) return;
  const { position, target } = scene.camera(), way = new Vector3(...(position as Vec3)).sub(new Vector3(...(target as Vec3))).normalize();
  void scene.flyTo({ target: at, position: new Vector3(...at).addScaledVector(way, near).toArray() });
}

// --- Avisos ---------------------------------------------------------------------------------------

let timer = 0, turn = 0;
function later() {
  clearTimeout(timer);
  if (!Object.keys(doc()?.cables ?? {}).length) { if (Object.keys(get().reports).length) set({ reports: {} }); return; }
  timer = window.setTimeout(async () => {
    const mine = ++turn, r = await run<{ cables: Report[] }>("cables.check", {}, { quiet: true });
    if (r && mine === turn) set({ reports: Object.fromEntries(r.cables.map((c) => [c.id, c])) });
  }, 250);
}

useStore.subscribe((s, p) => {
  if (s.document?.id !== p.document?.id) { stop(); set({ open: null, point: null, reports: {} }); later(); return; }
  const a = s.document, b = p.document;
  if (a?.cables !== b?.cables || a?.parts !== b?.parts || a?.joints !== b?.joints || a?.geometries !== b?.geometries) {
    later();
    const { open, point } = get(), c = cableOf(open);
    if (open && !c) { stop(); set({ open: null, point: null }); } else if (c && point !== null && point >= c.points.length) set({ point: null });
  }
  if (s.session?.mode !== p.session?.mode && s.session?.mode !== BENCH && (get().trace || get().placing)) stop();
});
// Otra herramienta pidió el puntero: se deja de trazar en vez de quedar a medias.
useViewer.subscribe((s, p) => { if (p.probe === probe && s.probe !== probe && (get().trace || get().placing)) set({ trace: null, placing: null }); });

export function onCablesEvent(e: Event) {
  if (e.type === "hello") later();
  if (e.type === "cables.show") {
    const { cable } = e.data as { cable: string };
    openCable(cable);
    const c = cableOf(cable);
    if (c) setTimeout(() => frame(c), 60);
  }
}

export function warningText(w: Warning): string {
  const n = (v: number | undefined) => String(Math.round((v ?? 0) * 10) / 10).replace(".", document.documentElement.lang === "en" ? "." : ",");
  return t(`cables.w.${w.kind}`, { n: w.points?.length ?? 2, i: (w.points?.[0] ?? w.span?.[0] ?? 0) + 1, j: (w.span?.[1] ?? 0) + 1, r: n(w.kind === "bend" ? w.value : w.radius_mm), min: n(w.limit), part: w.part_name ?? "",
    from: n(w.from_mm), joint: w.joint_name ?? "", at: `${n(w.value)}${w.unit === "°" ? "°" : `\u00a0${w.unit ?? ""}`}`, mm: n(w.missing_mm ?? w.spare_mm) });
}
