/** Revisión de riesgos: contexto declarado, informe y a qué riesgo se está mirando. Las reglas están en el servidor (safety.*). */
import { create } from "zustand";
import { CommandError, run, runJob } from "../../core/api";
import type { Event } from "../../core/contract.gen";
import { getScene, type Vec3 } from "../../core/scene";
import { useStore } from "../../core/store";

export interface Context { use: string; carries_load: boolean | null; load_n: number | null; holds_people: boolean | null; children: boolean | null; min_age: number | null; fixed: boolean | null; food: boolean | null; outdoors: boolean | null; max_temp: number | null }
export interface Risk {
  id: string; kind: string; level: "high" | "medium" | "low"; title: string; why: string; basis: string; unknown: string; test: string; action: string;
  parts: string[]; point: Vec3 | null; handled: boolean; note: string; by: string | null;
}
export interface Report { created: number; risks: Risk[]; open: number; not_checked: string[]; stale: boolean; note: string }

export const useSafety = create<{ context: Context | null; report: Report | null; loaded: boolean; busy: boolean; focus: string | null; noting: string | null }>(
  () => ({ context: null, report: null, loaded: false, busy: false, focus: null, noting: null }));
const set = useSafety.setState;

export async function refresh() {
  const r = await run<{ report: Report | null; context: Context }>("safety.get_report", {}, { quiet: true });
  if (r) set({ ...r, loaded: true });
}

export async function review() {
  set({ busy: true });
  try {
    await runJob("safety.review");
    await refresh();
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  } finally {
    set({ busy: false });
  }
}

export const tell = (patch: Partial<Context>) => run("safety.set_context", patch).then(refresh);

export function look(r: Risk) {
  const open = useSafety.getState().focus !== r.id;
  set({ focus: open ? r.id : null, noting: null });
  const parts = r.parts.filter((p) => useStore.getState().document?.parts[p]);
  if (open && parts.length) { void run("view.select", { parts }); void getScene()?.fit(parts); }
}

let timer = 0;
export function onSafetyEvent(e: Event) {
  if (e.type === "hello" || e.type === "project.opened") set({ report: null, context: null, loaded: false, focus: null, noting: null });
  const matters = e.type === "safety.finished" || e.type === "hello" || e.type === "project.opened" || (e.type === "document.patch" && useStore.getState().session?.mode === "review");
  if (!matters) return;
  clearTimeout(timer);
  timer = window.setTimeout(() => void refresh(), 120);
}
