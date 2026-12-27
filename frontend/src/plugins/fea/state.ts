/** Estado del banco Resistencia. Qué estudio, resultado y campo se ven vive en la sesión (`ext.fea`): lo comparten la persona y la IA. */
import { create } from "zustand";
import { CommandError, run, runJob } from "../../core/api";
import type { Event } from "../../core/contract.gen";
import type { Vec3 } from "../../core/scene";
import { useStore } from "../../core/store";
import { useViewer } from "../viewer/state";
import { decodeResult, type FieldKey, type Result } from "./result";

export type FixtureKind = "fixed" | "slide";
export type LoadKind = "force" | "pressure" | "moment" | "clamp" | "move";
export type ModelKind = "linear" | "plastic" | "hyperelastic" | "large";
export type Quality = "draft" | "normal" | "fine";
export interface Fixture { id: string; name: string; kind: FixtureKind; faces: string[] }
export interface Load { id: string; name: string; kind: LoadKind; faces: string[]; value: number; unit: string; direction: Vec3 | null; world_direction: Vec3 | null; way: string | null }
export type Kind = "stress" | "modes" | "buckling" | "thermal" | "warp";
export const KINDS: Kind[] = ["stress", "modes", "buckling", "thermal", "warp"];
export interface ResultInfo { result: string; study: string | null; part: string; kind: Kind; batch?: string; title: string; created: number; quality: Quality; draft: boolean; model: ModelKind; material_name: string; max_von_mises: number | null; first_mode_hz?: number; load_factor?: number | null; max_temperature?: number; warp_mm?: number; factor: number | null; factor_away?: number; stale: boolean; stale_reason: string | null }
export interface Study {
  id: string; name: string; part: string; part_name: string | null; material: string | null; model: ModelKind; gravity: Vec3 | null;
  /** Otras piezas que la tocan y se calculan con ella. */
  joined: string[]; friction: number; joined_names?: Record<string, string>;
  fixtures: Fixture[]; loads: Load[]; lost_faces: string[]; missing: string[]; results: ResultInfo[];
}
export interface ToolInfo { path: string; version: string; source: string }
export interface Tools { available: boolean; gmsh: ToolInfo | null; ccx: ToolInfo | null; download: { bytes: number; unpacked: number; gmsh: string; calculix: string } | null }
export interface Shared { study?: string | null; result?: string | null; kind?: Kind; all?: boolean; field?: FieldKey; shape?: number; deform?: number; animate?: boolean; visible?: boolean }

export const useFea = create<{
  studies: Study[];
  /** Todos los cálculos guardados, el más reciente primero. */
  results: ResultInfo[];
  loaded: boolean;
  tools: Tools | null;
  /** Fijación o carga abierta para editar. */
  open: string | null;
  result: Result | null;
  /** Las piezas que se ven a la vez; con una sola, solo ella. */
  group: Result[];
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
}>(() => ({ studies: [], results: [], loaded: false, tools: null, open: null, result: null, group: [], loading: false, busy: false, awaited: null, quality: "normal", converge: false, alone: true, drag: null }));

/** Una cara de la pieza principal va sola; la de otra, «pieza:cara». */
export const refOf = (study: Study, f: { part: string; face: string }) => (f.part === study.part ? f.face : `${f.part}:${f.face}`);
export const faceOf = (study: Study, ref: string) => { const i = ref.lastIndexOf(":"); return i < 0 ? { part: study.part, face: ref } : { part: ref.slice(0, i), face: ref.slice(i + 1) }; };
export const partsOf = (study: Study) => [study.part, ...study.joined];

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

/** Otra pieza, todas o otro tipo de cálculo: qué resultado toca lo decide el servidor, igual que cuando lo pide la IA. */
export const look = (what: { part?: string; all?: boolean; kind?: Kind }) => run("fea.show", what);

export const infoOf = (results: ResultInfo[], shared: Shared) => (shared.result === undefined ? results[0] : results.find((r) => r.result === shared.result));
export const kindOf = (results: ResultInfo[], shared: Shared): Kind => infoOf(results, shared)?.kind ?? shared.kind ?? "stress";
/** El factor sin el pico de un borde o una esquina viva, que depende de la malla. */
export const margin = (r: ResultInfo) => r.factor_away ?? r.factor;
/** Los cálculos que se ven juntos: los de todas las piezas de un mismo movimiento. */
export const together = (results: ResultInfo[], shared: Shared): ResultInfo[] => {
  const batch = infoOf(results, shared)?.batch;
  return batch ? results.filter((r) => r.batch === batch).toSorted((a, b) => (margin(a) ?? Infinity) - (margin(b) ?? Infinity)) : [];
};

export async function refresh() {
  const [r, results] = await Promise.all([run<{ studies: Study[] }>("fea.list_studies", {}, { quiet: true }), run<ResultInfo[]>("fea.list_results", {}, { quiet: true })]);
  if (r) set({ studies: r.studies, results: results ?? [], loaded: true });
  useStore.setState({}); // Los paneles aparecen y se van según lo que haya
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

const COMMAND: Record<Exclude<Kind, "thermal" | "warp">, string> = { stress: "fea.solve", modes: "fea.modes", buckling: "fea.buckling" };
export async function solve(study: string, kind: Kind = "stress") {
  const { quality, converge } = get();
  if (kind === "thermal" || kind === "warp") return;
  set({ busy: true });
  try {
    set({ awaited: (await runJob<{ result: string }>(COMMAND[kind], { study, quality, ...(kind === "stress" ? { converge } : {}) })).result });
    if (sharedOf().visible === false) show({ visible: true });
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  } finally {
    set({ busy: false });
  }
}

const cache = new Map<string, Promise<Result | null>>();
let turn = 0;
/** Trae el resultado principal y los que se ven con él. Solo cuenta la última petición. */
export async function load(id: string | null | undefined, others: string[] = []) {
  const mine = ++turn;
  if (!id) { set({ result: null, group: [], loading: false }); return; }
  set({ loading: true });
  const [result, ...rest] = await Promise.all([id, ...others.filter((x) => x !== id)].map(fetched));
  if (mine === turn) set({ result: result ?? null, group: [result, ...rest].filter((r) => !!r), loading: false });
}

async function fetched(id: string): Promise<Result | null> {
  let p = cache.get(id);
  if (!p) {
    p = fetch(`/api/x/fea/results/${id}`).then(async (r) => (r.ok ? decodeResult(await r.arrayBuffer()) : null)).catch(() => null);
    cache.set(id, p);
    if (cache.size > 26) cache.delete(cache.keys().next().value!);
  }
  const result = await p;
  if (!result) cache.delete(id);
  return result;
}

export function onFeaEvent(e: Event) {
  if (e.type === "project.opened") {
    cache.clear();
    set({ studies: [], results: [], loaded: false, open: null, result: null, group: [], drag: null });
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
