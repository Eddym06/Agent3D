/** Escena abierta, su reproducción y lo que se edita. La escena se calcula en el servidor; aquí solo se reproduce. */
import { create } from "zustand";
import { CommandError, run as command, runJob } from "../../core/api";
import type { Camera, Event } from "../../core/contract.gen";
import { getLocale } from "./locale";
import { t } from "../../core/i18n";
import { reducedMotion } from "../../core/motion";
import { getScene } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { stopLive, useMotion } from "../motion/state";
import { shareCamera } from "../viewer/state";
import { type Action, type Basis, decodeScene, type Label, type Prop, type RawAction, type Scene, type SceneData, type Shot } from "./frames";

export interface Row {
  id: string; title: string; duration: number; basis: Basis | "mixed" | "static"; author: string; changed: boolean; warnings: string[];
  actions: Pick<Action, "id" | "title" | "basis" | "source">[];
}
export type Template = "auto" | "clamp" | "running" | "show";
export const SPEEDS = ["0.25", "0.5", "1"] as const;

export const useScenes = create<{
  list: Row[];
  /** Escena abierta en el visor. */
  open: Scene | null;
  time: number;
  playing: boolean;
  speed: number;
  loop: boolean;
  /** La cámara sigue el recorrido de la escena; girar la vista a mano la suelta. */
  follow: boolean;
  /** Elemento desplegado en el editor. */
  picked: string | null;
  busy: boolean;
}>(() => ({ list: [], open: null, time: 0, playing: false, speed: 1, loop: false, follow: true, picked: null, busy: false }));

const set = useScenes.setState, get = useScenes.getState;
const doc = () => useStore.getState().document as Doc | null;
export const benchOpen = () => useStore.getState().session?.mode === "motion";
/** El almacén principal decide qué paneles hay: este toque hace que lo recalcule. */
const poke = () => useStore.setState({});
export const dataOf = (id: string | undefined): SceneData | null =>
  (id ? (doc()?.ext?.scenes as { items?: Record<string, { data: SceneData }> } | undefined)?.items?.[id]?.data ?? null : null);

// --- Datos ------------------------------------------------------------------------------------

let asked = 0;
export async function refresh() {
  const n = ++asked;
  const r = await command<{ scenes: Row[] }>("scenes.list", {}, { quiet: true });
  if (r && n === asked) set({ list: r.scenes });
}

async function fetchScene(id: string): Promise<Scene | null> {
  try {
    const r = await fetch(`/api/x/scenes/${id}/frames`);
    return r.ok && !r.headers.get("content-type")?.includes("json") ? decodeScene(await r.arrayBuffer()) : null;
  } catch {
    return null;
  }
}

/** Dónde estaba la cámara antes de abrir la escena, para devolverla al cerrar. */
let before: Camera | null = null;
let opening = 0;

export async function openScene(id: string, then: "play" | "pause" | "keep" = "play", time = 0) {
  const n = ++opening, scene = await fetchScene(id);
  if (n !== opening) return;
  if (!scene) {
    useStore.getState().toast({ kind: "error", message: t("scenes.lost"), hint: t("scenes.lostHint") });
    return;
  }
  stopLive();
  if (!get().open) before = getScene()?.camera() ?? null;
  const same = get().open?.id === id;
  set({ open: scene, time: Math.min(time, scene.duration), playing: then === "play" ? true : then === "pause" ? false : get().playing, follow: same ? get().follow : true, ...(same ? {} : { picked: null }) });
  poke();
}

/** Para la persona: abrir enseña la escena en marcha, salvo que pida menos movimiento. */
export function show(id: string) {
  void openScene(id, reducedMotion() ? "pause" : "play");
  void command("scenes.play", { scene: id, action: "seek", time: 0 }, { quiet: true });
}

export function closeScene(tell = true) {
  opening++;
  if (!get().open) return;
  set({ open: null, playing: false, time: 0, picked: null });
  poke();
  if (before && benchOpen()) { void getScene()?.flyTo(before); shareCamera(before); }
  before = null;
  if (tell) void command("scenes.play", { action: "close" }, { quiet: true });
}

// --- Reproducir ---------------------------------------------------------------------------------

export function seek(time: number, follow = get().follow) {
  const { open } = get();
  if (open) set({ time: Math.min(Math.max(time, 0), open.duration), follow });
}

export function play() {
  const { open, time } = get();
  if (open) set({ playing: true, follow: true, time: time >= open.duration - 1e-3 ? 0 : time });
}
export const pause = () => set({ playing: false });
export const togglePlay = () => (get().playing ? pause() : play());

export function tick(dt: number) {
  const { open, playing, time, speed, loop } = get();
  if (!open || !playing) return;
  const next = time + dt * speed;
  if (next < open.duration) set({ time: next });
  else set(loop ? { time: 0 } : { time: open.duration, playing: false });
}

// --- Crear y editar -------------------------------------------------------------------------------

export async function createExample(kind: Template) {
  set({ busy: true });
  try {
    const r = await runJob<{ id: string }>("scenes.example", { kind, language: getLocale() });
    await refresh();
    if (benchOpen()) show(r.id);
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  } finally {
    set({ busy: false });
  }
}

export async function createEmpty() {
  const r = await command<{ id: string }>("scenes.create", { title: t("scenes.newTitle"), duration: 5 });
  if (r) { await refresh(); void openScene(r.id, "pause"); }
}

/** Cambia la escena abierta. El documento nuevo hace que se vuelva a calcular (ver Stage). */
export const update = (patch: Partial<SceneData>) => command("scenes.update", { scene: get().open?.id, ...patch });
export const put = (patch: { props?: Partial<Prop>[]; actions?: Partial<RawAction>[]; labels?: Partial<Label>[]; shots?: Partial<Shot>[] }) =>
  command<{ id: string }>("scenes.put", { scene: get().open?.id, ...patch });
export const removeItem = (id: string) => command("scenes.remove", { scene: get().open?.id, ids: [id] });

// --- Eventos --------------------------------------------------------------------------------------

/** Al terminar una simulación, el banco la reproduce solo: con una escena abierta manda la escena. */
let simulated = 0;
export const justSimulated = () => performance.now() - simulated < 4000;

export function onScenesEvent(e: Event) {
  if (e.type === "project.opened") {
    opening++;
    before = null;
    set({ list: [], open: null, playing: false, time: 0, picked: null });
    if (benchOpen()) void refresh();
  } else if (e.type === "motion.finished") {
    simulated = performance.now();
    if (benchOpen()) void refresh().then(() => { const s = get().open; if (s?.actions.some((a) => a.kind === "simulation")) void openScene(s.id, "keep", get().time); });
  } else if (e.type === "scenes.playback" && e.actor !== "human") {
    const { scene, action, time, speed } = e.data as { scene: string | null; action: string; time?: number | null; speed?: number };
    if (action === "close" || !scene) { closeScene(false); return; }
    if (speed) set({ speed });
    // El banco puede estar abriéndose: se espera a que la escena sea suya.
    setTimeout(() => {
      const s = get().open, at = time ?? (action === "pause" && s?.id === scene ? get().time : 0);
      void openScene(scene, action === "play" ? "play" : "pause", at).then(() => set({ follow: true }));
    }, 60);
  }
}

/** Si alguien mueve una junta o abre una simulación, la escena se aparta. */
useMotion.subscribe((s, p) => {
  if (!get().open) return;
  if (s.drag && !p.drag) closeScene();
  else if (s.live && !p.live) { if (justSimulated()) queueMicrotask(stopLive); else closeScene(); }
});
