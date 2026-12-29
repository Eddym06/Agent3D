/** Lo que el banco Electrónica recuerda en esta ventana, y sus órdenes. El circuito y el programa viven en el documento. */
import { create } from "zustand";
import { CommandError, run, runJob, upload } from "../../core/api";
import type { Event } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { ask } from "../../core/downloads";
import { useStore } from "../../core/store";
import { findLive, onLiveEvent, useLive } from "../motion/live";
import { useMotion } from "../motion/state";
import type { BenchState, Build, Catalog, Circuit, Warn } from "./types";

const EMPTY: Circuit = { components: {}, wires: {}, programs: {} };
export const circuitOf = (s = useStore.getState()): Circuit => (s.document?.ext?.electronics as unknown as Circuit | undefined) ?? EMPTY;
/** Uniones que son pistas de una placa de KiCad: ni se dibujan como cables ni se sueltan a mano. */
export const TRACK = "kicad";
export const useCircuit = () => useStore(circuitOf);
export const benchOf = (s = useLive.getState()): BenchState | null => (s.state?.links?.electronics as BenchState | undefined) ?? null;
export const useBench = () => useLive(benchOf);
export const here = () => useStore.getState().session?.mode === "electronics";

/** La cámara térmica es parte de la vista compartida: la encienden igual la persona y la IA. */
export const useThermal = () => useStore((s) => Boolean((s.session?.ext?.electronics as { thermal?: boolean } | undefined)?.thermal));
export const setThermal = (on: boolean) => void run("electronics.thermal", { on }, { quiet: true });

export interface Draft { board: string; file: string; base: string; text: string }
/** Lo que el servidor dice que se bajaría, dentro del propio fallo: preguntarlo aparte cuesta segundos. */
interface Missing { download?: { params?: object; version?: string; mb?: number; disk_mb: number; packages?: { name: string; mb: number }[] } }

export const useElectronics = create<{
  catalog: Catalog | null; warnings: Warn[]; /** Última compilación de cada placa. */ builds: Record<string, Build>; /** Placas cuya compilación es la del programa actual. */ current: Record<string, boolean>;
  board: string | null; file: string | null; tab: "errors" | "serial"; draft: Draft | null; compiling: boolean; starting: boolean;
}>(() => ({ catalog: null, warnings: [], builds: {}, current: {}, board: null, file: null, tab: "errors", draft: null, compiling: false, starting: false, }));
const set = useElectronics.setState, get = useElectronics.getState;

export const boardsOf = (c: Circuit, catalog: Catalog | null) => Object.keys(c.components).filter((id) => catalog?.[c.components[id]!.type]?.kind === "board");
/** La placa que se enseña: la elegida o la primera. */
export function activeBoard(): string | null {
  const c = circuitOf(), all = boardsOf(c, get().catalog), chosen = get().board;
  return chosen && all.includes(chosen) ? chosen : all[0] ?? null;
}
export function activeFile(board: string | null): string | null {
  const names = Object.keys((board && circuitOf().programs[board]?.files) || {});
  const chosen = get().file;
  return chosen && names.includes(chosen) ? chosen : names.find((n) => n === "main.ino") ?? names.find((n) => n.endsWith(".ino")) ?? names[0] ?? null;
}

export async function loadCatalog() {
  const r = await run<{ types: Catalog }>("electronics.catalog", { types: ["*"] }, { quiet: true });
  if (r) { set({ catalog: r.types }); useStore.setState({}); }
}

export async function refresh() {
  const r = await run<{ warnings: Warn[]; builds: Record<string, Build | null> }>("electronics.get", {}, { quiet: true });
  if (!r) return;
  const fresh = Object.fromEntries(Object.entries(r.builds).filter(([, b]) => b)) as Record<string, Build>;
  set((s) => ({ warnings: r.warnings, builds: { ...s.builds, ...fresh }, current: Object.fromEntries(Object.entries(r.builds).map(([id, b]) => [id, b !== null])) }));
}

export async function enterBench() {
  await Promise.all([loadCatalog(), refresh(), findLive()]);
}

// --- Programa ---------------------------------------------------------------------------------

let timer = 0;
let saving: Promise<unknown> = Promise.resolve();
let sent: string | null = null;
/** Lo que se escribe se guarda solo al dejar de teclear; compilar y encender lo guardan antes. */
export function edit(board: string, file: string, text: string) {
  const base = circuitOf().programs[board]?.files[file] ?? "";
  set({ draft: { board, file, base, text } });
  clearTimeout(timer);
  timer = window.setTimeout(() => void saveDraft(), 700);
}
export function saveDraft(): Promise<unknown> {
  clearTimeout(timer);
  const d = get().draft;
  if (!d || d.text === (circuitOf().programs[d.board]?.files[d.file] ?? "")) return saving;
  sent = d.text;
  saving = saving.then(() => run("firmware.set_program", { component: d.board, files: { [d.file]: d.text } }));
  return saving;
}

/** Lanza un trabajo del banco. Si falta el compilador, ofrece descargarlo en vez de dar un error. */
async function job(name: string, params: object): Promise<boolean> {
  try {
    await runJob(name, params, { quiet: true });
    return true;
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
    if (e.error.code === "compiler_missing") {
      offer("uno", (e.error.details as Missing | null)?.download);
    } else if (e.error.code === "esp32_emulator_missing" || e.error.code === "esp32_missing") {
      offer("esp32", (e.error.details as Missing | null)?.download);
    } else if (e.error.code === "stm32_missing") {
      offer("stm32", (e.error.details as Missing | null)?.download);
    } else if (e.error.code === "pico_missing") {
      offer("pico", (e.error.details as Missing | null)?.download);
    } else if (e.error.code === "compile_failed") {
      set({ tab: "errors" });
    }
    if (!["compiler_missing", "esp32_missing", "esp32_emulator_missing", "stm32_missing", "pico_missing", "cancelled"].includes(e.error.code)) useStore.getState().toast({ kind: "error", message: e.error.message, hint: e.error.hint ?? undefined });
    return false;
  }
}

export async function compile() {
  const component = activeBoard();
  if (!component || get().compiling) return;
  set({ compiling: true });
  await saveDraft();
  if (await job("firmware.compile", { component })) set({ tab: "errors" });
  await refresh();
  set({ compiling: false });
}

export async function start() {
  if (get().starting) return;
  set({ starting: true });
  await saveDraft();
  const { setup } = useMotion.getState(), parts = useStore.getState().document?.parts ?? {};
  const ok = await job("electronics.start", { gravity: setup.gravity, floor: setup.floor, motors: setup.motors, draft: setup.draft, anchors: setup.anchor && parts[setup.anchor] ? [setup.anchor] : [] });
  if (ok) set({ tab: "serial" });
  await refresh();
  set({ starting: false });
}

/** Pide permiso en la isla para bajar lo que falta. Al terminar, compila. */
function offer(what: "uno" | "esp32" | "stm32" | "pico", d: Missing["download"]) {
  const base = { command: "firmware.install_tools", done: compile };
  if (what === "stm32") ask({ ...base, params: { stm32: true }, title: t("elec.stmTitle"), note: t("elec.stmBody", { disk: d?.disk_mb ?? 0 }), items: d?.packages ?? [] });
  else if (what === "pico") ask({ ...base, params: { pico: true }, title: t("elec.picoTitle"), note: t("elec.stmBody", { disk: d?.disk_mb ?? 0 }), items: d?.packages ?? [] });
  else if (what === "esp32") ask({ ...base, params: d?.params ?? { esp32: true }, title: t("elec.espTitle"), note: t("elec.espBody", { disk: d?.disk_mb ?? 0 }), items: d?.packages ?? [] });
  else ask({ ...base, title: t("elec.installTitle"), note: t("elec.installBody", { v: d?.version ?? "", disk: d?.disk_mb ?? 0 }), items: [{ name: t("elec.installName"), mb: d?.mb ?? 0 }] });
}

// --- Circuito ---------------------------------------------------------------------------------

export const apply = (params: object) => run("electronics.apply", params);
/** El primer identificador libre: servo, servo2… */
export function freeId(base: string, taken: Record<string, unknown>): string {
  let id = base;
  for (let n = 2; id in taken; n++) id = `${base}${n}`;
  return id;
}
const NAMES: Record<string, string> = { board: "uno", servo: "servo", lcd: "lcd" };
export const TEMPLATE = "void setup() {\n  \n}\n\nvoid loop() {\n  \n}\n";
export function addComponent(type: string) {
  const kind = get().catalog![type]!.kind, id = freeId(NAMES[kind] ?? type, circuitOf().components);
  return apply({ components: { [id]: { type } }, ...(kind === "board" ? { programs: { [id]: { files: { "main.ino": TEMPLATE } } } } : {}) });
}

// --- Avisos del servidor ----------------------------------------------------------------------

let seen: unknown = null, types = "{}";
useStore.subscribe((s) => {
  const now = s.document?.ext?.electronics;
  if (now === seen) return;
  const own = JSON.stringify((now as Circuit | undefined)?.types ?? {});
  if (own !== types) { types = own; if (here()) void loadCatalog(); } // La IA creó o cambió un tipo de este proyecto
  seen = now;
  const d = get().draft, saved = d && circuitOf(s).programs[d.board]?.files[d.file];
  // Lo que guarda la IA u otra ventana manda sobre lo que quedó a medio escribir aquí.
  if (d && saved !== d.base) set({ draft: typeof saved === "string" && saved === sent && saved !== d.text ? { ...d, base: saved } : null });
  if (here()) void refresh();
});

export function onElectronicsEvent(e: Event) {
  if (e.type === "project.opened") {
    set({ builds: {}, current: {}, warnings: [], draft: null, board: null, file: null, tab: "errors" });
    if (here()) void enterBench();
  } else if (e.type === "electronics.changed") {
    if (here()) void refresh();
  } else if (e.type === "motion.live" && here()) onLiveEvent(e.data as { live: string | null; reason?: string });
}

export async function importBoard(path: string, schematic?: string) {
  if (!(await run("electronics.import_board", { path, ...(schematic ? { schematic } : {}) }))) return;
  useStore.getState().patchSession({ mode: "electronics" });
  await run("view.set", { mode: "electronics" });
}

/** La placa manda; el esquema, si viene, aporta los valores. */
export async function openBoard(files: File[]) {
  const find = (end: string) => files.find((f) => f.name.toLowerCase().endsWith(end)), board = find(".kicad_pcb"), scheme = find(".kicad_sch");
  if (!board) return void useStore.getState().toast({ kind: "error", message: t("elec.boardOnly"), hint: t("elec.boardOnlyHint") });
  const [path, schematic] = await Promise.all([upload(board), scheme ? upload(scheme) : undefined]);
  await importBoard(path, schematic);
}
