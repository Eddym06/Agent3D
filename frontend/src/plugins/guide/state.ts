/** Guía de construcción: los datos los calcula el servidor; aquí solo se piden y se enseñan. */
import { create } from "zustand";
import { CommandError, run, runJob } from "../../core/api";
import type { Event } from "../../core/contract.gen";
import { type Store, useStore } from "../../core/store";

export type Supply = "buy" | "print" | "cut" | "make";
export const SUPPLIES: Supply[] = ["buy", "print", "cut", "make"];
export type Done = "none" | "some" | "all" | "changed";
export interface Purchase { spec: string; supplier: string; reference: string; url: string | null }
export interface Row {
  name: string; quantity: number; material: string | null; size_mm: number[]; mass_g: number; total_g: number; assumed: boolean; parts: string[]; supply: Supply | null;
  purchase: Purchase | null; missing: string[]; proposal: { supply: Supply; why: string; reason: string } | null; steps: number[]; issues: string[]; oriented: boolean; done: Done;
}
export interface GuideStep {
  id: string; number: number; title: string; description: string; action: string; turns: number; tool: string | null; parts: { name: string; quantity: number; parts: string[] }[];
  cables: { id: string; name: string }[]; warnings: string[]; missing: string[]; check: "ok" | "collides" | "stale" | "unverified"; collisions: string[];
  image: { url: string | null; stale: boolean }; done: Done;
}
export interface GuideCable { id: string; name: string; kind: string; diameter: number; spec: string; cut_mm: number | null; min_bend_radius: number; warnings: string[]; steps: number[]; done: Done }
export interface Finding { level: string; kind: string; message: string; accepted: boolean; reason: string; count: number }
export interface Change { what: "parts" | "steps" | "cables"; how: "added" | "removed" | "changed" | "reordered"; names: string[]; text: string }
export interface Guide {
  name: string; intro: string; written: string; summary: { pieces: number; kinds: number; steps: number; mass_kg: number; mass_assumed: boolean; undecided: number; proposed: number };
  groups: Record<Supply | "undecided", Row[]>; cables: GuideCable[]; tools: { name: string; steps: number[] }[]; steps: GuideStep[];
  fits: { kind: string; clearance: number; printer: string; material: string; layer_height: number }[]; findings: { stale: boolean; items: Finding[]; note: string } | null;
  notes: { id: string; text: string; part: string | null }[]; missing: { code: string; names: string[]; parts: string[]; text: string }[];
  edition: { code: string; issued: { code: string; when: string } | null; stale: boolean; changes: Change[] };
}

export const useGuide = create<{ data: Guide | null; open: boolean; drawing: boolean }>(() => ({ data: null, open: false, drawing: false }));
const set = useGuide.setState, get = useGuide.getState;

let turn = 0;
export async function refresh() {
  const mine = ++turn;
  const data = Object.keys(useStore.getState().document?.parts ?? {}).length ? await run<Guide>("guide.get", {}, { quiet: true }) : null;
  if (mine === turn) set({ data: data ?? null });
}
let timer = 0;
export const later = () => { clearTimeout(timer); timer = window.setTimeout(() => void refresh(), 60); };

/** Ya hay guía: tiene texto o datos de compra. Que una pieza venga de catálogo no basta. */
export const created = (s: Store) => {
  const own = s.document?.ext?.guide as { intro?: string; done?: object } | undefined;
  return Boolean(own?.intro || Object.keys(own?.done ?? {}).length || Object.values(s.document?.parts ?? {}).some((p) => (p as { purchase?: unknown }).purchase));
};

export const openGuide = () => { set({ open: true }); void refresh(); };
export const closeGuide = () => set({ open: false });

/** Imágenes que faltan o ya no corresponden. */
export const stalePictures = (g: Guide | null) => (g?.steps ?? []).filter((s) => !s.image.url || s.image.stale).length;

export async function illustrate(again = false) {
  if (get().drawing) return;
  set({ drawing: true });
  try {
    await runJob("guide.illustrate", { again });
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  } finally {
    set({ drawing: false });
    later();
  }
}

export const assign = (parts: string[], supply: Supply | null) => run("guide.assign", { parts, supply });

/** Lo elegido: las mismas piezas que en la lista y en el visor. */
export const chosen = (): string[] => {
  const s = useStore.getState(), sel = s.session?.selection;
  return [...new Set([...(sel?.parts ?? []), ...(sel?.faces ?? []).map((f) => f.part)])].filter((id) => s.document?.parts[id]);
};

export function onGuideEvent(e: Event) {
  if (e.type === "project.opened") { set({ data: null, open: false }); return; }
  if (e.type === "guide.show") openGuide();
  // La verificación y la comprobación de pasos no cambian el documento, pero sí lo que dice la guía.
  if (["guide.changed", "steps.verified", "verify.finished"].includes(e.type) && get().data) later();
}
