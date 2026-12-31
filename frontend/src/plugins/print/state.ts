import { create } from "zustand";
import { CommandError, run, runJob } from "../../core/api";
import type { Event, Part, Pose } from "../../core/contract.gen";
import { useStore } from "../../core/store";
import { decodeToolpath, type Toolpath } from "./toolpath";

export interface Warning { code: string; level: "high" | "medium"; message: string; faces: string[]; fix: string | null }
export interface PartCheck { name: string; material: string; material_assumed: boolean; size: number[]; warnings: Warning[] }
export interface PlateInfo { toolpath: string; layers: number; time_s: number | null; filament_g: number | null; filament_m: number; share: Record<string, number> }
export interface Slice {
  id: string; url: string; plates: PlateInfo[]; time_s: number | null; filament_g: number | null; filament_m: number; bed: [number, number, number]; printer: string; plate?: string; bed_temperature?: number | null;
  cooling?: { fan_percent: number; fan_bridges_percent: number; chamber: number | null; warnings: string[] };
  warnings?: (Pointed & Warning)[];
}
export interface Setup { printer: string; process: string; filament: string; bed: string; supports: boolean; infill: number; walls: number; material: string; goal: string; hours: number; fan?: number; chamber?: number }
export interface Recipe { printer?: string; process?: string; filament?: string; plate?: string; supports?: boolean; infill?: number; walls?: number; layer_height?: number; fan?: number; chamber?: number }
export const GOALS = ["balanced", "fast", "light", "strong", "fine"];
interface Pointed { part: string; name: string; faces: string[] }
export interface Option {
  id: string; kind: string; why: string; time_s: number; filament_g: number; support_g: number; strength: number; layer_height: number; walls: number; infill: number; supports: boolean;
  over: string[]; warnings: (Pointed & { code: string; level: string; message: string; count: number })[]; slice: Slice;
}
export interface Found {
  options: Option[]; stale: boolean; within_limits: boolean; strength_basis: string; note: string; other_material: string[]; shape_ideas: (Pointed & { text: string })[];
  tested: { layer_height: number; walls: number; infill: number; time_s: number | null; filament_g: number | null; strength: number | null }[];
}
export interface Program { id: string; name: string; keeps_settings: boolean }
export interface Layout { bed: [number, number, number]; fits: boolean; poses: Record<string, Pose> }

const KEY = "agent3d.print";
const initial: Setup = { printer: "", process: "", filament: "", bed: "", supports: false, infill: 15, walls: 2, material: "", goal: "balanced", hours: 0 };
const saved = (): Setup => { try { return { ...initial, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") }; } catch { return initial; } };

export const usePrint = create<{
  bed: [number, number, number]; layout: Layout | null;
  check: { parts: Record<string, PartCheck>; key: string } | null;
  setup: Setup; slice: Slice | null; plate: number; path: Toolpath | null; layer: number; only: boolean;
  found: Found | null; /** Opción cuyo recorrido se está viendo. */ option: string | null; programs: Program[];
}>(() => ({ bed: [256, 256, 256], layout: null, check: null, setup: saved(), slice: null, plate: 0, path: null, layer: 0, only: false, found: null, option: null, programs: [] }));

export function setSetup(p: Partial<Setup>) {
  usePrint.setState((s) => ({ setup: { ...s.setup, ...p } }));
  try { localStorage.setItem(KEY, JSON.stringify(usePrint.getState().setup)); } catch { /* preferencia de la sesión */ }
}

/** Qué se imprime vive en el proyecto (`ext.print.include`). Sin elegir nada quedan fuera lo comprado, los tornillos y el metal: la misma regla que el servidor. */
const FASTENER = /\b(torn\w*|perno\w*|esp[aá]rrago\w*|tuerca\w*|screw\w*|bolt\w*|nut|nuts|prisionero\w*|M\d+([.,]\d+)?\s*[x×]\s*\d+)/i;
export const PLASTIC = ["pla", "petg", "abs", "asa", "pc", "pc_abs", "pctg", "pp", "nylon", "tpu", "pei", "pla_cf", "petg_cf", "abs_cf", "pa6_cf", "pa6_gf", "pa12_cf", "paht_cf", "pet_cf", "ppa_cf", "pps_cf"];
const ODD = ["steel", "steel_hard", "stainless", "aluminum", "brass", "cast_iron", "pom", "rubber", "silicone", "glass", "acrylic", "leather", "nylon_woven", "cotton", "plywood"];
const family = (p: Part) => p.material?.split("__", 1)[0] ?? "";
export const isOdd = (p: Part) => ODD.includes(family(p));
const loose = (p: Part) => FASTENER.test(p.name) && !PLASTIC.includes(family(p));
export const isPrintable = (p: Part) => (p.supply === "buy" || p.supply === "print" ? p.supply === "print" : !isOdd(p) && !loose(p));
export interface Choice { include?: Record<string, boolean>; quat?: Record<string, number[]>; recipe?: Recipe; option?: string }
export const isIncluded = (p: Part, choice: Choice | undefined) => p.visible !== false && (choice?.include?.[p.id] ?? isPrintable(p));
/** Para probar en plástico un diseño de metal: todo menos los tornillos y lo que se compra. */
export const inPlastic = () => Object.values(useStore.getState().document?.parts ?? {}).filter((p) => p.visible !== false && p.supply !== "buy" && !loose(p)).map((p) => p.id);
export const included = () => {
  const { parts = {}, ext } = useStore.getState().document ?? {};
  return Object.values(parts).filter((p) => isIncluded(p, ext?.print as Choice | undefined)).map((p) => p.id);
};
export const include = (parts: string[], how: "add" | "remove" | "only") => run<{ parts: string[] }>("print.include", { parts, how });
/** Lo que miró la última revisión: si cambia la orientación o lo elegido, caduca. */
export const checkKey = () => { const ids = included(), quat = (useStore.getState().document?.ext?.print as Choice | undefined)?.quat; return JSON.stringify(ids.map((id) => [id, quat?.[id]])); };

/** Las piezas repetidas (cuatro tornillos iguales) comparten un solo aviso. */
export function groupWarnings(parts: Record<string, PartCheck>) {
  const groups = new Map<string, { id: string; p: PartCheck; w: Warning; more: number }>();
  for (const [id, p] of Object.entries(parts)) for (const w of p.warnings) {
    const key = `${w.code}|${w.message}|${p.size}`;
    const seen = groups.get(key);
    if (seen) seen.more++; else groups.set(key, { id, p, w, more: 0 });
  }
  return [...groups.values()];
}

/** El toque al almacén principal hace que la barra inferior aparezca o se vaya. */
export function closePath() {
  usePrint.setState({ slice: null, path: null, option: null });
  useStore.setState({});
}

export async function openSlice(slice: Slice, plate = 0, option = usePrint.getState().option) {
  const r = await fetch(`/api/x/print/toolpath/${slice.plates[plate]!.toolpath}`);
  if (!r.ok) throw new Error(String(r.status));
  const path = decodeToolpath(await r.arrayBuffer());
  usePrint.setState({ slice, plate, path, option, layer: path.layers.length - 1, only: false });
  useStore.setState({});
}

export async function sliceNow() {
  const { setup } = usePrint.getState();
  const { printer, process, filament, bed, supports, infill, walls, fan = -1, chamber = -1 } = setup;
  await openSlice(await runJob<Slice>("print.slice", { printer, process: process || null, filament: filament || null, plate: bed || null, supports, infill, walls, fan, chamber, parts: included() }), 0, null);
}

export function duration(seconds: number): string {
  const m = Math.round(seconds / 60);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`;
}

export const quiet = (p: Promise<unknown>) => p.catch((e) => { if (!(e instanceof CommandError)) throw e; });

/** Con qué se imprime vive en el proyecto (`ext.print.recipe`): así lo ve también la IA. */
export const setRecipe = (p: Recipe) => run("print.setup", p);
const follow = (r: Recipe | undefined) => {
  if (!r) return;
  const { plate, layer_height: _, ...rest } = r, now = usePrint.getState().setup;
  // Al cambiar de impresora, lo que era de la anterior vuelve a su valor de partida.
  setSetup({ fan: undefined, chamber: undefined, ...(r.printer && r.printer !== now.printer ? { process: "", filament: "", bed: "" } : {}), ...rest, ...(plate ? { bed: plate } : {}) });
};
let last: unknown;
useStore.subscribe((s) => {
  const recipe = (s.document?.ext?.print as Choice | undefined)?.recipe;
  if (recipe !== last) { last = recipe; follow(recipe); }
});

export const chosenOption = (s: { document?: { ext?: Record<string, unknown> } | null }) => (s.document?.ext?.print as Choice | undefined)?.option ?? null;

export async function loadOptions(show = false) {
  const [found, programs] = await Promise.all([run<Found & { last?: Recipe }>("print.options", {}, { quiet: true }), run<{ programs: Program[] }>("print.programs", {}, { quiet: true })]);
  usePrint.setState({ found: found ?? null, programs: programs?.programs ?? [] });
  if (!usePrint.getState().setup.printer) follow(found?.last);
  if (show && found?.options[0]) await quiet(openOption(found.options[0]));
}
export async function openOption(o: Option) {
  usePrint.setState({ option: o.id });
  try { await openSlice(o.slice, 0, o.id); } catch { usePrint.setState({ slice: null, path: null }); } // El recorrido se borra de la caché con el tiempo; los datos siguen valiendo.
}
/** Lanza la búsqueda. Las opciones llegan con el evento, venga de la persona o de la IA. */
export function explore() {
  const { setup } = usePrint.getState();
  return runJob("print.explore", { printer: setup.printer, filament: setup.filament || null, plate: setup.bed || null, goal: setup.goal, max_hours: setup.hours || null, parts: included() });
}
export function onPrintEvent(e: Event) {
  if (e.type === "project.opened") usePrint.setState({ found: null, option: null, slice: null, path: null });
  else if (e.type === "print.sliced") {
    // Lo que lamina la IA se ve igual que lo que lamina la persona.
    const { slice } = e.data as unknown as { slice: Slice };
    if (slice.id !== usePrint.getState().slice?.id) void openSlice(slice, 0, null).catch(() => {});
  } else if (e.type === "print.explored") void loadOptions(useStore.getState().session?.mode === "produce");
}
