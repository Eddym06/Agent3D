/** Historial de versiones y comparación abierta. La comparación vive en la sesión: la ven igual la persona y la IA. */
import { create } from "zustand";
import { CommandError, call, run } from "../../core/api";
import type { Event, Pose } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { type Store, useStore } from "../../core/store";

export interface Version { id: string; name: string; note: string; author: "human" | "agent" | "system"; auto: boolean; created: string; parts: number; joints: number; steps: number }
export interface Change { what: string; from?: unknown; to?: unknown; mm?: number; deg?: number; volume?: [number, number]; size?: [number[], number[]] }
type Names = { added: string[]; removed: string[]; changed: string[] };
export interface Diff {
  summary: { added: number; removed: number; changed: number; other: number; same: boolean };
  added: { part: string; name: string }[]; removed: { part: string; name: string }[];
  changed: { part: string; name: string; changes: Change[] }[];
  joints?: Names; materials?: Names; steps?: Names; annotations?: Names; cables?: Names;
  steps_reordered: boolean; settings_changed: string[]; mass_kg: [number, number]; parts_without_mass: [number, number];
}
export interface OldPart { geometry: string; pose: Pose; name: string; visible: boolean }
export interface Before { name: string; parts: Record<string, OldPart>; added: string[]; removed: string[]; changed: string[]; altered: string[] }

export const useVersions = create<{
  list: Version[] | null;
  naming: boolean;
  editing: string | null;
  removing: Version | null;
  /** Diferencias entre la versión abierta y lo actual, y sus piezas. */
  diff: Diff | null;
  before: Before | null;
  /** Mezcla mientras se arrastra el deslizador; al soltar pasa a la sesión. */
  live: number | null;
}>(() => ({ list: null, naming: false, editing: null, removing: null, diff: null, before: null, live: null }));
const set = useVersions.setState;

interface Showing { base: string; blend: number }
/** Se usa como selector: devuelve siempre la misma referencia mientras no cambie. */
export const showing = (s: Store) => s.session?.ext?.versions as Showing | undefined;
export const comparing = (s: Store) => s.session?.mode === "assemble" && showing(s) !== undefined;

/** Opacidad de lo de antes y de lo de ahora. En el centro se ven las dos enteras. */
export const mix = (blend: number) => ({ before: Math.min(1, 2 * (1 - blend)), now: Math.min(1, 2 * blend) });

export async function refresh() {
  const list = await run<Version[]>("versions.list", {}, { quiet: true });
  if (list) set({ list });
}

let asked = 0;
/** Vuelve a pedir la comparación; se llama al abrirla y cada vez que el proyecto cambia con ella abierta. */
export async function load(base: string | undefined) {
  const turn = ++asked;
  if (!base) return set({ diff: null, before: null, live: null });
  try {
    const [diff, before] = await Promise.all([
      call<Diff>("versions.compare", { base }, { quiet: true }).then((r) => r.result),
      fetch(`/api/x/versions/${encodeURIComponent(base)}/parts`).then((r) => (r.ok ? (r.json() as Promise<Before>) : null)),
    ]);
    if (turn === asked) set({ diff, before });
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
    if (turn === asked) set({ diff: null, before: null });
  }
}

export const compare = (version: string | null) => run("versions.show", { version, ...(version ? { blend: 0.5 } : {}) });

let waiting = 0;
/** El deslizador se ve al instante y se comparte con la IA al soltarlo. */
export function blendTo(blend: number, commit: boolean) {
  set({ live: blend });
  if (!commit) return;
  const base = showing(useStore.getState())?.base, turn = ++waiting;
  if (base) void run("versions.show", { version: base, blend }).then(() => { if (turn === waiting) set({ live: null }); });
}

export async function save(name: string, note = "") {
  const v = await run<Version>("versions.save", { name, note });
  if (v) {
    set({ naming: false });
    useStore.getState().toast({ kind: "ok", message: t("versions.saved", { name: v.name }), hint: t("versions.savedHint") });
  }
}

export async function restore(v: Version) {
  const r = await run("versions.restore", { version: v.id });
  if (r) useStore.getState().toast({ kind: "ok", message: t("versions.restored", { name: v.name }), hint: t("versions.restoredHint") });
}

export const remove = async (v: Version) => { set({ removing: null }); await run("versions.delete", { version: v.id }); };

export function onVersionsEvent(e: Event) {
  if (e.type === "versions.changed") void refresh();
  if (e.type === "hello" || e.type === "project.opened") { set({ naming: false, editing: null, removing: null, diff: null, before: null, live: null }); void refresh(); }
}

/** «hace 5 min», «ayer»… en el idioma de la interfaz. */
export function ago(iso: string, locale: string, now = Date.now()): string {
  const s = (Date.parse(iso) - now) / 1000, rtf = new Intl.RelativeTimeFormat(locale, { numeric: "auto", style: "short" });
  if (s > -45) return t("versions.now");
  for (const [unit, size, limit] of [["minute", 60, 3600], ["hour", 3600, 86400], ["day", 86400, 604800]] as const) if (-s < limit) return rtf.format(Math.round(s / size), unit);
  return new Date(iso).toLocaleDateString(locale, { day: "numeric", month: "short", year: "numeric" });
}
