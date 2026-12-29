/** La isla de descargas: pedir permiso, seguir lo que baja y qué hacer si falla. El servidor lleva la cuenta en `job.download`. */
import { create } from "zustand";
import { CommandError, run, runJob } from "./api";
import type { JobInfo } from "./contract.gen";
import { num, t } from "./i18n";
import { useStore } from "./store";

export interface Request {
  command: string; params?: object; title: string; note: string;
  /** Lo que se va a bajar, en MB. */ items: { name: string; mb: number }[];
  /** Cuando ya se puede usar, aunque hiciera falta reintentar. */ done?: () => unknown;
}
export const useIsland = create<{ ask: Request | null; open: boolean; closed: string[]; /** Aceptada, y el servidor aún no ha empezado a bajar. */ starting: JobInfo | null }>(() => ({ ask: null, open: false, closed: [], starting: null }));
const set = useIsland.setState, after = new Map<string, () => unknown>(), OPENED = Date.now() / 1000;

export const ask = (request: Request) => set({ ask: request, open: true });

async function start(command: string, params: object, items: { name: string; size: number | null }[], actor: JobInfo["actor"] = "human") {
  const waiting = items.map((i) => ({ ...i, done: 0, state: "waiting" as const }));
  set({ starting: { id: "starting", command, title: "", status: "queued", actor, created: 0, finished: null, download: { items: waiting, speed: null, params } } as unknown as JobInfo });
  try {
    await runJob(command, params, { confirmed: true, quiet: true });
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
    // Si llegó a ser un trabajo con descarga, el fallo lo cuenta la isla
    if (e.error.code !== "cancelled" && !failed()) useStore.getState().toast({ kind: "error", message: e.error.message, hint: e.error.hint ?? undefined });
    return;
  } finally {
    set({ starting: null });
  }
  const then = after.get(command);
  after.delete(command);
  await then?.();
}

const OFFERED = "agent3d.basics";
/** La primera vez que se abre Agent3D, ofrece de una vez los emuladores y los programas de resistencia. Si se deja para luego, cada banco pide lo suyo. */
export async function offerBasics() {
  try { if (localStorage.getItem(OFFERED)) return; } catch { return; }
  const items = (await run<{ missing: Request["items"] }>("basics.status", {}, { quiet: true }))?.missing;
  if (!items || useIsland.getState().ask) return;
  try { localStorage.setItem(OFFERED, "1"); } catch { return; }
  if (items.length) ask({ command: "basics.install", title: t("down.basicsTitle"), note: t("down.basicsNote"), items });
}

export function accept() {
  const { ask } = useIsland.getState();
  if (!ask) return;
  if (ask.done) after.set(ask.command, ask.done); else after.delete(ask.command);
  set({ ask: null, open: true });
  void start(ask.command, ask.params ?? {}, ask.items.map((i) => ({ name: i.name, size: i.mb * 1e6 })));
}

export const close = (...jobs: JobInfo[]) => set((s) => ({ closed: [...s.closed, ...jobs.map((j) => j.id)], open: false, ask: null }));

export function retry(job: JobInfo, params: object = job.download!.params ?? {}) {
  const other = params === job.download!.params ? null : fallbackOf(job);
  set((s) => ({ closed: [...s.closed, job.id], open: true }));
  void start(job.command, params, job.download!.items.map((i) => ({ name: i.name, size: other && i.state === "failed" ? other.mb * 1e6 : i.size ?? null })), job.actor);
}

/** Las descargas que se enseñan: las que siguen, y las terminadas mientras esta ventana estaba abierta. */
export function shownOf(jobs: Record<string, JobInfo>, closed: string[], starting: JobInfo | null = null): JobInfo[] {
  const shown = Object.values(jobs).filter((j) => j.download && j.status !== "cancelled" && !closed.includes(j.id) && (!j.finished || j.finished > OPENED));
  return starting && !shown.some((j) => j.command === starting.command && !j.finished) ? [...shown.filter((j) => j.command !== starting.command), starting] : shown;
}
const failed = () => shownOf(useStore.getState().jobs, useIsland.getState().closed).find((j) => j.status === "failed");

export const useDownloading = (command: string) => useStore((s) => Object.values(s.jobs).some((j) => j.command === command && !j.finished));

export interface Row { name: string; state: string; size: number | null; done: number }
export interface Sum { rows: Row[]; fraction: number | null; current: Row | null; speed: number | null; state: "working" | "done" | "failed" }
export function sumOf(jobs: JobInfo[]): Sum {
  const rows: Row[] = jobs.flatMap((j) => j.download!.items.map((i) => ({ name: i.name, state: i.state ?? "waiting", size: i.size ?? null, done: i.done ?? 0 })));
  const sized = rows.filter((r) => r.size), total = sized.reduce((a, r) => a + r.size!, 0);
  const got = sized.reduce((a, r) => a + (r.state === "done" || r.state === "installing" ? r.size! : Math.min(r.done, r.size!)), 0);
  const current = rows.find((r) => r.state === "failed") ?? rows.find((r) => r.state === "downloading") ?? rows.find((r) => r.state === "installing") ?? rows.find((r) => r.state === "waiting") ?? rows.at(-1) ?? null;
  const active = jobs.find((j) => j.download!.items.some((i) => i.name === current?.name && i.state === "downloading"));
  return {
    rows, current, speed: active?.download!.speed ?? null, fraction: total ? got / total : null,
    state: jobs.some((j) => j.status === "failed") ? "failed" : jobs.every((j) => j.finished) ? "done" : "working",
  };
}

/** «12 MB/s», «850 KB/s». Entre 1 y 10 MB/s, con un decimal. */
export function speedText(bytes: number | null): string {
  if (bytes === null) return t("down.connecting");
  return bytes >= 1e6 ? `${num(bytes / 1e6, bytes < 1e7 ? 1 : 0)} MB/s` : `${num(bytes / 1e3, 0)} KB/s`;
}
export const mb = (bytes: number) => num(bytes / 1e6, bytes < 1e7 ? 1 : 0);

export interface Fallback { retry_with: object; mb: number; usual_mb: number; disk_mb: number }
/** Otra forma de conseguir lo mismo, si el servidor la da: hoy, el compilador oficial en vez del recortado. */
export const fallbackOf = (job: JobInfo): Fallback | null => {
  const d = job.error?.details as Partial<Fallback> | null | undefined;
  return d && typeof d === "object" && d.retry_with ? (d as Fallback) : null;
};
