/** Estado del banco Resistencia. Qué estudio, resultado y campo se ven vive en la sesión (`ext.fea`): lo comparten la persona y la IA. */
import { create } from "zustand";
import { CommandError, run, runJob } from "../../core/api";
import type { Event } from "../../core/contract.gen";
import type { Vec3 } from "../../core/scene";
import { useStore } from "../../core/store";
import { useViewer } from "../viewer/state";
import { autoScale, decodeResult, type FieldKey, type Result } from "./result";

export type FixtureKind = "fixed" | "slide";
export type LoadKind = "force" | "pressure" | "moment";
export type ModelKind = "linear" | "plastic" | "hyperelastic";
export type Quality = "draft" | "normal" | "fine";
export interface Fixture { id: string; name: string; kind: FixtureKind; faces: string[] }
export interface Load { id: string; name: string; kind: LoadKind; faces: string[]; value: number; unit: string; direction: Vec3 | null; world_direction: Vec3 | null; way: string | null }
export interface ResultInfo { result: string; study: string; title: string; created: number; quality: Quality; draft: boolean; model: ModelKind; material_name: string; max_von_mises: number | null; first_mode_hz?: number; factor: number | null; stale: boolean; stale_reason: string | null }
export interface Study {
  id: string; name: string; part: string; part_name: string | null; material: string | null; model: ModelKind; gravity: Vec3 | null;
  fixtures: Fixture[]; loads: Load[]; lost_faces: string[]; missing: string[]; results: ResultInfo[];
}
export interface ToolInfo { path: string; version: string; source: string }
export interface Tools { available: boolean; gmsh: ToolInfo | null; ccx: ToolInfo | null; download: { bytes: number; unpacked: number; gmsh: string; calculix: string } | null }
export interface Shared { study?: string | null; result?: string | null; field?: FieldKey; shape?: number; deform?: number; animate?: boolean; visible?: boolean }

export const useFea = create<{
  studies: Study[];
  loaded: boolean;
  tools: Tools | null;
  /** Fijación o carga abierta para editar. */
  open: string | null;
  result: Result | null;
  loading: boolean;
  busy: boolean;
  /** Resultado que la persona acaba de pedir: al llegar, el panel lo trae a la vista. */
  awaited: string | null;
  quality: Quality;
  converge: boolean;
  /** Las demás piezas se apartan: las caras que se sujetan suelen estar tapadas por ellas. */
  alone: boolean;
  /** Escala mientras se arrastra el deslizador. */
  drag: number | null;
}>(() => ({ studies: [], loaded: false, tools: null, open: null, result: null, loading: false, busy: false, awaited: null, quality: "normal", converge: false, alone: true, drag: null }));

const set = useFea.setState, get = useFea.getState;
export const benchOpen = () => useStore.getState().session?.mode === "strength";
export const sharedOf = (s = useStore.getState()): Shared => (s.session?.ext?.fea ?? {}) as Shared;
export const useShared = (): Shared => useStore((s) => s.session?.ext?.fea as Shared | undefined) ?? EMPTY;
const EMPTY: Shared = {};

export const activeStudy = (studies: Study[], shared: Shared): Study | null => studies.find((s) => s.id === shared.study) ?? studies.at(-1) ?? null;

/** Cambia lo que se ve al instante y después lo comparte. */
export function show(patch: Shared) {
  const session = useStore.getState().session;
  if (!session) return;
  useStore.getState().patchSession({ ext: { ...session.ext, fea: { ...sharedOf(), ...patch } } });
  void run("fea.show", patch);
}

export async function refresh() {
  const r = await run<{ studies: Study[] }>("fea.list_studies", {}, { quiet: true });
  if (r) set({ studies: r.studies, loaded: true });
}

let timer = 0;
export function refreshSoon() {
  clearTimeout(timer);
  timer = window.setTimeout(() => void refresh(), 40);
}

export async function refreshTools() {
  const tools = await run<Tools>("fea.tools", {}, { quiet: true });
  if (tools) set({ tools });
}

/** Ejecuta un cambio del estudio y recarga la lista antes de volver: el panel nunca enseña a medias. */
export async function change<T = unknown>(name: string, params: object): Promise<T | undefined> {
  const r = await run<T>(name, params);
  await refresh();
  return r;
}

export async function install() {
  set({ busy: true });
  try {
    await runJob("fea.install_tools", {}, { confirmed: true });
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  } finally {
    set({ busy: false });
    await refreshTools();
  }
}

export async function solve(study: string) {
  const { quality, converge } = get();
  set({ busy: true });
  try {
    set({ awaited: (await runJob<{ result: string }>("fea.solve", { study, quality, converge })).result });
    if (sharedOf().visible === false) show({ visible: true });
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  } finally {
    set({ busy: false });
  }
}

const cache = new Map<string, Promise<Result | null>>();
export async function load(id: string | null | undefined) {
  if (!id) { set({ result: null, loading: false }); return; }
  if (get().result?.id === id) return;
  let p = cache.get(id);
  if (!p) {
    p = fetch(`/api/x/fea/results/${id}`).then(async (r) => (r.ok ? decodeResult(await r.arrayBuffer()) : null)).catch(() => null);
    cache.set(id, p);
    if (cache.size > 4) cache.delete(cache.keys().next().value!);
  }
  set({ loading: true });
  const result = await p;
  if (!result) cache.delete(id);
  if (sharedOf().result === id) set({ result, loading: false });
}

export const scaleOf = (r: Result, shared: Shared, drag: number | null) => drag ?? shared.deform ?? autoScale(r);

export function onFeaEvent(e: Event) {
  if (e.type === "project.opened") {
    cache.clear();
    set({ studies: [], loaded: false, open: null, result: null, drag: null });
    if (benchOpen()) void refresh();
  } else if ((e.type === "document.patch" || e.type === "fea.finished") && benchOpen()) refreshSoon();
  else if (e.type === "fea.tools") void refreshTools();
}

let before: "part" | "face" = "part";
/** Aquí casi todo se hace señalando caras: el clic elige caras mientras el banco está abierto. */
export function enter() {
  before = useViewer.getState().pick;
  useViewer.setState({ pick: "face" });
  void refresh();
  void refreshTools();
}

export function leave() {
  useViewer.setState({ pick: before });
  set({ open: null, drag: null });
}
