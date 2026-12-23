/** Informe de verificación y qué hallazgo se está mirando. */
import { create } from "zustand";
import { CommandError, run, runJob } from "../../core/api";
import type { Event, FaceRef } from "../../core/contract.gen";
import { getScene, type Vec3 } from "../../core/scene";
import { useStore } from "../../core/store";
import { select } from "../viewer/state";

export type Kind = "interference" | "clearance" | "thin_wall";
export interface Finding {
  id: string; kind: Kind; level: "high" | "medium" | "low"; parts: string[]; faces: FaceRef[]; point: Vec3; value: number | null; limit: number; accuracy: number;
  message: string; fix: string; like: string; accepted: boolean; reason: string;
}
export interface Report {
  created: number; checked: string[]; findings: Finding[]; counts: Record<Kind, number>; skipped: { part: string; name: string; reason: string }[]; open: number; stale: boolean; note: string;
  limits: { min_clearance: number; min_wall: number | null };
}

const KEY = "agent3d.verify";
const saved = () => { try { return { clearance: 0.2, wall: null, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") } as Limits; } catch { return { clearance: 0.2, wall: null }; } };
interface Limits { clearance: number; wall: number | null }

export const useVerify = create<{ report: Report | null; loaded: boolean; busy: boolean; focus: string | null; limits: Limits }>(() => ({ report: null, loaded: false, busy: false, focus: null, limits: saved() }));
const set = useVerify.setState, get = useVerify.getState;

export function setLimits(p: Partial<Limits>) {
  set((s) => ({ limits: { ...s.limits, ...p } }));
  try { localStorage.setItem(KEY, JSON.stringify(get().limits)); } catch { /* preferencia de la sesión */ }
}

export interface Row { finding: Finding; same: Finding[] }
/** Los hallazgos iguales (cuatro tornillos en cuatro agujeros) ocupan una fila. Se conserva el orden de gravedad del servidor. */
export function rows(findings: Finding[]): Row[] {
  const out = new Map<string, Row>();
  for (const f of findings) {
    const key = `${f.like}|${f.accepted}`, seen = out.get(key);
    if (seen) seen.same.push(f); else out.set(key, { finding: f, same: [f] });
  }
  return [...out.values()];
}

export async function refresh() {
  const r = await run<{ report: Report | null }>("verify.get_report", {}, { quiet: true });
  if (r) set((s) => ({ report: r.report, loaded: true, focus: r.report?.findings.some((f) => f.id === s.focus) ? s.focus : null }));
}

export async function verify() {
  const { limits } = get();
  set({ busy: true });
  try {
    await runJob("verify.run", { min_clearance: limits.clearance, min_wall: limits.wall });
    await refresh();
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  } finally {
    set({ busy: false });
  }
}

/** Enseña un hallazgo: caras elegidas, el resto atenuado (lo hace Marker) y la cámara encima. */
export function look(f: Finding | null) {
  set({ focus: f?.id ?? null });
  if (!f) return;
  select(f.faces.length ? [] : f.parts, f.faces);
  const scene = getScene(), doc = useStore.getState().document;
  if (!scene || !doc) return;
  // Lo bastante cerca para ver el hueco y lo bastante lejos para reconocer las piezas.
  const size = Math.min(...f.parts.map((p) => { const g = doc.geometries[doc.parts[p]?.geometry ?? ""]; return g ? Math.hypot(...g.bbox_max.map((v, i) => v - g.bbox_min[i]!)) : 100; }));
  const cam = scene.camera(), way = cam.position!.map((v, i) => v - cam.target![i]!), length = Math.hypot(...way) || 1, distance = Math.max(size * 1.9, 25);
  void scene.flyTo({ target: f.point, position: f.point.map((v, i) => v + (way[i]! / length) * distance) as Vec3 });
}

export function step(by: 1 | -1) {
  const { report, focus } = get(), list = report?.findings.filter((f) => !f.accepted) ?? [];
  if (!list.length) return;
  const at = list.findIndex((f) => f.id === focus);
  look(list[(at + by + list.length) % list.length] ?? list[0]!);
}

export async function accept(row: Row, accepted: boolean) {
  for (const f of row.same) await run("verify.accept", { finding: f.id, accepted });
  await refresh();
}

const open = () => useStore.getState().session?.mode === "review";
let timer = 0;
export function onVerifyEvent(e: Event) {
  if (e.type === "project.opened") { set({ report: null, loaded: false, focus: null }); if (open()) void refresh(); }
  else if (e.type === "verify.finished" && !get().busy) void refresh();
  else if (e.type === "document.patch" && open() && get().report) { clearTimeout(timer); timer = window.setTimeout(() => void refresh(), 120); }
}
