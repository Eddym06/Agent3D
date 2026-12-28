/** Estado del banco Ensamblar en esta ventana y las acciones que lanzan sus comandos. */
import { create } from "zustand";
import { call, CommandError, run, runJob } from "../../core/api";
import type { FaceRef, Pose } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { getScene, type Vec3 } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { select, useViewer, visibleSelection } from "../viewer/state";

export type ToolId = "none" | "move" | "fit";
export interface Pair {
  a: string; b: string; a_name: string; b_name: string; kind: "overlap" | "contact" | "touching_surface";
  volume: number | null; depth: number | null; gap: number; joined: boolean; point: Vec3; accuracy: number;
}
export interface Report { pairs: Pair[]; overlaps: number; contacts: number; touching_surfaces: number; checked_parts: number }
export interface FitPreview { kind: "plane" | "axis"; poses: Record<string, Pose>; rotated_deg: number; shifted_mm: number; diameters?: { moving: number; target: number; difference: number } }
export interface FitOptions { swap: boolean; flip: boolean; center: boolean; offset: number }
interface Prefs { space: "world" | "local"; step: number; turn: number; byJoint: boolean }

const KEY = "agent3d.assembly";
const defaults: Prefs = { space: "world", step: 1, turn: 5, byJoint: true };
const saved = (): Prefs => { try { return { ...defaults, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") }; } catch { return defaults; } };
const plain: FitOptions = { swap: false, flip: false, center: false, offset: 0 };

export const useAssembly = create<Prefs & {
  tool: ToolId;
  /** Lectura junto al puntero mientras se arrastra. */
  readout: { text: string; x: number; y: number } | null;
  fit: FitOptions; preview: FitPreview | null; fitError: string | null;
  tolerance: number; report: Report | null; /** Piezas sobre las que se calculó: si cambian, el resultado ya no vale. */ checked: Doc["parts"] | null; focus: Pair | null;
  commands: ReadonlySet<string>;
}>(() => ({ ...saved(), tool: "none", readout: null, fit: plain, preview: null, fitError: null, tolerance: 0.05, report: null, checked: null, focus: null, commands: new Set() }));

export function setPrefs(p: Partial<Prefs>) {
  useAssembly.setState(p);
  const { space, step, turn, byJoint } = useAssembly.getState();
  try { localStorage.setItem(KEY, JSON.stringify({ space, step, turn, byJoint })); } catch { /* Dura lo que la ventana. */ }
}

/** El movimiento por juntas lo aporta otro plugin: se usa solo si está. */
export async function loadCommands() {
  try {
    const r = await fetch("/api/commands");
    const list = (await r.json()) as { name: string }[] | { commands: { name: string }[] };
    useAssembly.setState({ commands: new Set((Array.isArray(list) ? list : list.commands).map((c) => c.name)) });
  } catch { /* Sin lista se mueve libre. */ }
}

const chosen = () => useStore.getState().session?.selection.faces ?? [];
/** Si ya había caras elegidas sirven como punto de partida. */
const keepFaces = () => chosen().length > 0;

/** Primera cara: lo que se mueve. Después, cualquier cara de otra pieza es el destino, y pulsar otra lo cambia. */
export function nextFaces(faces: FaceRef[], f: FaceRef): FaceRef[] {
  const first = faces[0];
  return !first || first.part === f.part ? [f, ...faces.filter((x) => x.part !== f.part).slice(-1)] : [first, f];
}
const pickFitFace = (f: FaceRef) => select([], nextFaces(chosen(), f));

let pickBefore: "part" | "face" = "part";

export function setTool(tool: ToolId) {
  const old = useAssembly.getState().tool;
  if (tool === old) return;
  if (tool !== "none") clearFocus();
  if (tool === "fit") {
    pickBefore = useViewer.getState().pick;
    useViewer.setState({ pick: "face", onFace: pickFitFace });
    if (!keepFaces()) select([]);
  } else if (old === "fit") useViewer.setState({ pick: pickBefore, onFace: null });
  useViewer.setState({ solid: tool !== "none" });
  useAssembly.setState({ tool, fit: plain, preview: null, fitError: null, readout: null });
}

export const toggleTool = (tool: ToolId) => setTool(useAssembly.getState().tool === tool ? "none" : tool);

/** Espera a que el visor tenga ya la versión que devolvió el servidor, para soltar una pose temporal sin parpadeo. */
export function reached(revision: number): Promise<void> {
  if (useStore.getState().revision >= revision) return Promise.resolve();
  return new Promise((resolve) => {
    const done = () => { off(); clearTimeout(timer); resolve(); };
    const off = useStore.subscribe((s) => { if (s.revision >= revision) done(); });
    const timer = setTimeout(done, 1500);
  });
}

/** Ejecuta un cambio cuyo resultado ya se está viendo como pose temporal. */
export async function commitTransient(name: string, params: object, ids: string[]): Promise<boolean> {
  let ok = true;
  try {
    await reached((await call(name, params)).revision);
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
    ok = false;
  }
  for (const id of ids) getScene()?.setTransientPose(id, null);
  return ok;
}

// --- Encajar ----------------------------------------------------------------------------------

/** La primera cara elegida se mueve; la segunda, de otra pieza, se queda quieta. */
export function fitFaces(faces: FaceRef[], swap: boolean): { moving: FaceRef; target: FaceRef } | null {
  const first = faces[0], second = faces.findLast((f) => f.part !== first?.part);
  if (!first || !second) return null;
  return swap ? { moving: second, target: first } : { moving: first, target: second };
}

export const fitParams = () => {
  const { fit } = useAssembly.getState();
  const pair = fitFaces(useStore.getState().session?.selection.faces ?? [], fit.swap);
  return pair && { ...pair, flip: fit.flip, center: fit.center, offset: fit.offset };
};

export async function applyFit() {
  const params = fitParams(), preview = useAssembly.getState().preview;
  if (!params || !preview) return;
  if (await commitTransient("parts.snap", params, Object.keys(preview.poses))) {
    setTool("none");
    select([params.moving.part]);
  }
}

// --- Choques ----------------------------------------------------------------------------------

export async function checkCollisions(only = visibleSelection()) {
  clearFocus();
  const { tolerance } = useAssembly.getState(), checked = useStore.getState().document?.parts ?? null;
  try {
    const report = await runJob<Report>("parts.check_collisions", { parts: only, tolerance });
    useAssembly.setState({ report, checked });
    if (report.pairs[0] && report.pairs[0].kind !== "contact") focusPair(report.pairs[0]);
  } catch (e) { if (!(e instanceof CommandError)) throw e; }
}

export function focusPair(pair: Pair) {
  setTool("none");
  useAssembly.setState({ focus: pair });
  void getScene()?.fit([pair.a, pair.b]);
}
export const clearFocus = () => { if (useAssembly.getState().focus) useAssembly.setState({ focus: null }); };

// --- Montaje ----------------------------------------------------------------------------------

export const resetPose = (parts: string[] = []) => void run("parts.reset_pose", { parts });
export const setHome = async (parts: string[] = []) => {
  if (await run("parts.set_home", { parts })) useStore.getState().toast({ kind: "ok", message: t("assembly.homeSet") });
};
/** Arma del todo: cierra la explosión y devuelve cada pieza a su sitio. */
export function assembleAll() {
  setTool("none");
  if ((useStore.getState().session?.explode ?? 0) > 0) { useStore.getState().patchSession({ explode: 0 }); void run("view.set", { explode: 0 }); }
  resetPose();
}
export const disassembleAll = () => { setTool("none"); useStore.getState().patchSession({ explode: 1 }); void run("view.set", { explode: 1 }); void getScene()?.fit(undefined, 900); };
