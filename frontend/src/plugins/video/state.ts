/** El diálogo, el avance y el último video hecho. */
import { create } from "zustand";
import { CommandError, run, runJob } from "../../core/api";
import type { Event, JobInfo } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { type Store, useStore } from "../../core/store";
import { useMotion } from "../motion/state";
import type { Kind } from "./script";

export interface Made { url: string; file: string; seconds: number; bytes: number; width: number; height: number; note?: string }
export type Shape = "wide" | "tall" | "square";

export const useVideo = create<{
  open: boolean;
  /** Lo que esta ventana está grabando. */
  filming: { scene: Kind; index: number; count: number; share: number } | null;
  /** Esta ventana lo pidió: es la que graba y la que enseña el resultado. */
  asked: boolean;
  error: { message: string; hint?: string | null } | null;
  last: Made | null;
}>(() => ({ open: false, filming: null, asked: false, error: null, last: null }));
const set = useVideo.setState;

export const any = (s: Store) => Object.keys(s.document?.parts ?? {}).length > 0;
export const openVideo = () => set({ open: true, error: null });

/** Qué se puede grabar de este proyecto, en el orden en que sale. */
export function offered(s: Pick<Store, "document">, runs: { stale: boolean }[]): { kind: Kind; ready: boolean }[] {
  const parts = Object.values(s.document?.parts ?? {}).filter((p) => p.visible).length;
  return [
    { kind: "tour", ready: parts > 0 }, { kind: "explode", ready: parts > 1 }, { kind: "build", ready: (s.document?.steps?.length ?? 0) > 0 },
    { kind: "cut", ready: parts > 0 }, { kind: "run", ready: runs.some((r) => !r.stale) },
  ];
}

export const fresh = () => useMotion.getState().runs.filter((r) => !r.stale);

export async function make(params: { scenes: Kind[]; runs: string[]; title: string; shape: Shape; captions: boolean }) {
  set({ open: false, asked: true, error: null });
  try {
    const last = await runJob<Made>("video.make", params, { quiet: true });
    set({ last, open: true });
  } catch (e) {
    const error = e instanceof CommandError ? e.error : { code: "", message: t("core.offline") };
    // Cancelar no es un fallo: se vuelve a la pantalla sin más.
    if (error.message !== t("core.cancelled")) set({ open: true, error });
  } finally {
    set({ asked: false });
  }
}

const working = () => Object.values(useStore.getState().jobs).find((j) => j.command === "video.make" && !j.finished);
export const cancel = () => { const job = working(); if (job) void run("jobs.cancel", { job: job.id }); };

/** Un video hecho por la IA se ofrece sin abrir nada encima de lo que la persona esté haciendo. */
export function onJob(e: Event) {
  if (e.type !== "job.updated") return;
  const job = (e.data as { job: JobInfo }).job;
  if (job.command !== "video.make" || job.status !== "done" || useVideo.getState().asked) return;
  const last = job.result as unknown as Made;
  if (useVideo.getState().last?.file === last.file) return;
  set({ last });
  useStore.getState().toast({ kind: "ok", message: t("video.ready"), hint: t("video.readyHint") });
}
