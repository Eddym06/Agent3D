import { create } from "zustand";
import { run, runJob } from "../../core/api";
import type { Part, Pose } from "../../core/contract.gen";
import { useStore } from "../../core/store";
import { decodeToolpath, type Toolpath } from "./toolpath";

export interface Warning { code: string; level: "high" | "medium"; message: string; faces: string[]; fix: string | null }
export interface PartCheck { name: string; material: string; material_assumed: boolean; size: number[]; warnings: Warning[] }
export interface PlateInfo { toolpath: string; layers: number; time_s: number | null; filament_g: number | null; filament_m: number; share: Record<string, number> }
export interface Slice {
  url: string; plates: PlateInfo[]; time_s: number | null; filament_g: number | null; filament_m: number; bed: [number, number, number]; printer: string; plate?: string; bed_temperature?: number | null;
}
export interface Setup { printer: string; process: string; filament: string; bed: string; supports: boolean; infill: number; material: string }
export interface Layout { bed: [number, number, number]; fits: boolean; poses: Record<string, Pose> }

const KEY = "agent3d.print";
const initial: Setup = { printer: "", process: "", filament: "", bed: "", supports: false, infill: 15, material: "" };
const saved = (): Setup => { try { return { ...initial, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") }; } catch { return initial; } };

export const usePrint = create<{
  bed: [number, number, number]; layout: Layout | null;
  check: { parts: Record<string, PartCheck>; key: string } | null;
  setup: Setup; slice: Slice | null; plate: number; path: Toolpath | null; layer: number; only: boolean;
}>(() => ({ bed: [256, 256, 256], layout: null, check: null, setup: saved(), slice: null, plate: 0, path: null, layer: 0, only: false }));

export function setSetup(p: Partial<Setup>) {
  usePrint.setState((s) => ({ setup: { ...s.setup, ...p } }));
  try { localStorage.setItem(KEY, JSON.stringify(usePrint.getState().setup)); } catch { /* preferencia de la sesión */ }
}

/** Qué se imprime vive en el proyecto (`ext.print.include`). Sin elegir nada va todo menos lo comprado: la misma regla que el servidor. */
export interface Choice { include?: Record<string, boolean>; quat?: Record<string, number[]> }
export const isIncluded = (p: Part, choice: Choice | undefined) => p.visible !== false && (choice?.include?.[p.id] ?? p.supply !== "buy");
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
  usePrint.setState({ slice: null, path: null });
  useStore.setState({});
}

export async function openSlice(slice: Slice, plate = 0) {
  const r = await fetch(`/api/x/print/toolpath/${slice.plates[plate]!.toolpath}`);
  if (!r.ok) throw new Error(String(r.status));
  const path = decodeToolpath(await r.arrayBuffer());
  usePrint.setState({ slice, plate, path, layer: path.layers.length - 1, only: false });
  useStore.setState({});
}

export async function sliceNow() {
  const { setup } = usePrint.getState();
  const { printer, process, filament, bed, supports, infill } = setup;
  await openSlice(await runJob<Slice>("print.slice", { printer, process: process || null, filament: filament || null, plate: bed || null, supports, infill, parts: included() }));
}

export function duration(seconds: number): string {
  const m = Math.round(seconds / 60);
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`;
}
