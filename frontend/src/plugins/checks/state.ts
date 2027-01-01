/** Requisitos del proyecto y su estado, tal como los cuenta el servidor. */
import { create } from "zustand";
import { CommandError, run, runJob } from "../../core/api";
import type { Event } from "../../core/contract.gen";
import { getScene, type Vec3 } from "../../core/scene";
import { useStore } from "../../core/store";
import { select } from "../viewer/state";
import type { Result } from "./expect";

export type Kind = "no_clash" | "clearance" | "wall" | "mass" | "size" | "strength" | "assembles" | "function";
export type Rule = { kind: Kind } & Record<string, unknown>;
export type Status = "pass" | "fail" | "unknown";
export interface Row {
  id: string; name: string; why: string; author: "human" | "agent"; rule: Rule; status: Status; text: string;
  value?: number | number[]; limit?: number | number[]; unit?: string; needs?: string; before?: Status; study?: string;
  parts?: string[]; point?: Vec3; joint?: string; at?: number; notes?: string[]; estimate?: boolean;
  /** De una prueba de función: lo medido en cada condición y, si falla, la simulación guardada; entonces `at` son segundos. */
  expect?: Result[]; run?: string; crossed?: { a: string; b: string; at: number };
}

export type Outcome = Status | "skip";
export interface Part { id: string; name: string; status: Outcome; text: string; notes: string[]; parts?: string[]; needs?: string; waived?: boolean }
export interface Final { answer: "yes" | "no" | "unknown"; text: string; sections: Part[]; stale: boolean; note: string }

export const useChecks = create<{ final: Final | null; testing: boolean; section: string | null;  rows: Row[]; counts: Record<Status, number>; loaded: boolean; busy: boolean; focus: string | null; adding: boolean }>(() => ({
  final: null, testing: false, section: null, rows: [], counts: { pass: 0, fail: 0, unknown: 0 }, loaded: false, busy: false, focus: null, adding: false,
}));
const set = useChecks.setState, get = useChecks.getState;

export async function refresh() {
  const r = await run<{ checks: Row[]; final: Final | null; counts: Record<Status, number> }>("checks.list", {}, { quiet: true });
  if (r) set({ rows: r.checks, final: r.final, counts: r.counts, loaded: true });
}

export async function measure(force = false) {
  if (get().busy) return;
  set({ busy: true });
  try {
    await runJob("checks.run", { force });
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  } finally {
    set({ busy: false });
    await refresh();
  }
}

/** La prueba final entera. Puede tardar minutos: calcula la resistencia que falte. */
export async function test() {
  if (get().testing) return;
  set({ testing: true, section: null });
  try {
    await runJob("checks.final", {});
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  } finally {
    set({ testing: false });
    await refresh();
  }
}

export const waive = (section: string, why: string | null) => run("checks.not_needed", { section, why }).then(refresh);

export function openSection(part: Part) {
  set((s) => ({ section: s.section === part.id ? null : part.id }));
  if (get().section === part.id && part.parts?.length) select(part.parts.filter((p) => useStore.getState().document?.parts[p]), []);
}

/** Añade el requisito y lo mide enseguida: así se ve si el diseño de ahora ya lo cumple. */
export async function add(rule: Rule, why: string) {
  if (!(await run("checks.add", { rule, why }))) return;
  set({ adding: false });
  await refresh();
  if (get().rows.some((r) => r.needs === "checks.run")) await measure();
}

export const remove = (id: string) => run("checks.remove", { check: id }).then(refresh);

/** Lleva la junta hasta donde chocan, para verlo. Es un movimiento normal: se deshace. */
export async function show(row: Row) {
  set((s) => ({ focus: s.focus === row.id ? null : row.id }));
  if (get().focus !== row.id || !row.parts?.length) return;
  select(row.parts, []);
  const scene = getScene();
  if (!scene || !row.point || row.joint) return;
  const cam = scene.camera(), way = cam.position!.map((v, i) => v - cam.target![i]!), length = Math.hypot(...way) || 1, p = row.point;
  void scene.flyTo({ target: p, position: p.map((v, i) => v + (way[i]! / length) * 140) as Vec3 });
}

/** Abre la simulación en el instante en que falla, parada. El servidor cambia al banco Mover. */
export const watch = (row: Row) => run("motion.playback", { run: row.run, action: "seek", time: row.at });

export const moveThere = (row: Row) => run("joints.set_value", { joint: row.joint, value: row.at });

const open = () => useStore.getState().session?.mode === "review";
let timer = 0;
export function onChecksEvent(e: Event) {
  if (e.type === "project.opened") { set({ rows: [], final: null, section: null, loaded: false, focus: null, adding: false }); if (open()) void refresh(); }
  else if ((e.type === "checks.finished" && !get().busy && !get().testing) || ((e.type === "document.patch" || e.type === "fea.finished") && open())) { clearTimeout(timer); timer = window.setTimeout(() => void refresh(), 150); }
}
