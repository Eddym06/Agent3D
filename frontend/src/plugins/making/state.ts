/** Banco Fabricación: qué pieza se enseña, por qué operación va y el reloj de la animación. */
import { create } from "zustand";
import { run } from "../../core/api";
import type { Event } from "../../core/contract.gen";
import { DUR, reducedMotion } from "../../core/motion";
import { getScene } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { useSteps } from "../steps/state";
import { type Piece, Show } from "./show";
import { verticalFov } from "../viewer/cameras";

const REST = 0.7;

export const useMaking = create<{
  pieces: Piece[]; note: string; piece: string | null; index: number; phase: number; playing: "all" | "one" | null; rest: number; speed: number; seconds: number[]; building: boolean; failed: boolean;
  /** La lista de piezas: aún no ha llegado, no se pudo leer, o ya está. */ list: "loading" | "failed" | "ready";
  /** Con las piezas hechas, se ensamblan aquí mismo. `run` = seguido, desde el primer paso. */ assembling: false | "run" | "still";
}>(() => ({ pieces: [], note: "", piece: null, index: 0, phase: 0, playing: null, rest: 0, speed: 1, seconds: [], building: false, failed: false, list: "loading", assembling: false }));
const set = useMaking.setState, get = useMaking.getState;

export const benchOpen = () => useStore.getState().session?.mode === "making";
export const current = () => get().pieces.find((p) => p.part === get().piece) ?? null;
export const made = (pieces: Piece[]) => pieces.filter((p) => p.operations.length > 0);

let show: Show | null = null, ticket = 0, shown = "";
/** Lo que obliga a volver a montar la escena. */
const signature = (p: Piece) => JSON.stringify([p.part, p.process, p.operations.map((o) => [o.op, o.from]), p.stock]);

let latest: Promise<void> = Promise.resolve(), asked = 0;
/** Si se vuelve a pedir mientras tanto, manda la última petición y no la que llega más tarde. */
export const refresh = () => (latest = read(++asked));
async function read(mine: number): Promise<void> {
  const n = Object.keys((useStore.getState().document as Doc | null)?.parts ?? {}).length;
  if (get().list === "failed") set({ list: "loading" });
  const r = n ? await run<{ pieces: Piece[]; note: string }>("making.get", {}, { quiet: true }) : { pieces: [], note: "" };
  if (mine !== asked) return latest;
  if (!r) { if (!get().pieces.length) set({ list: "failed" }); return; }
  const known = r.pieces.find((p) => p.part === get().piece || p.parts.includes(get().piece ?? ""));
  set({ list: "ready", pieces: r.pieces, note: r.note, piece: known?.operations.length ? known.part : (made(r.pieces)[0]?.part ?? null) });
  if (benchOpen()) void mount();
}

/** Monta la pieza elegida. Si ya está, solo cambia los textos. */
export async function mount(force = false): Promise<void> {
  const piece = current(), scene = getScene(), doc = useStore.getState().document as Doc | null;
  if (get().assembling) return;
  if (!piece || !scene || !doc) { drop(); return; }
  if (!force && show && shown === signature(piece)) return;
  const mine = ++ticket;
  set({ building: true, failed: false });
  await new Promise((r) => requestAnimationFrame(r));
  if (mine !== ticket) return;
  release();
  try {
    const built = await Show.build(scene, doc, piece, () => mine === ticket && benchOpen());
    if (mine !== ticket) { built?.dispose(); return; }
    show = built;
    if (!built) { set({ building: false }); return; } // La malla llega después: mount vuelve a llamarse con ella.
    shown = signature(piece);
    set({ building: false, seconds: built.operations.map((o) => o.seconds), index: Math.min(get().index, built.operations.length - 1) });
    draw(0);
    follow(0);
  } catch (e) {
    console.error("No se pudo preparar la animación", e);
    release();
    if (mine === ticket) set({ building: false, failed: true, playing: null });
  }
}

function release() { show?.dispose(); show = null; shown = ""; }
export function drop() { ticket++; release(); set({ playing: null, building: false, rest: 0 }); }

let tail = false;
export function draw(dt: number) { const s = get(); tail = show?.draw(s.index, s.phase, dt, s.playing !== null && s.rest <= 0) ?? false; }

function follow(ms: number = DUR.camera * 1.2) {
  const scene = getScene();
  if (!scene || !show) return;
  const { clientWidth: w, clientHeight: h } = scene.three.canvas, aspect = w / Math.max(h, 1), to = show.look(get().index, verticalFov(scene.camera().fov ?? 35, aspect), aspect);
  if (to) void scene.flyTo(to, ms);
}

const canAssemble = () => ((useStore.getState().document as Doc | null)?.steps.length ?? 0) > 0;
/** Pasa de hacer las piezas a montarlas, sin salir de Fabricación. */
export function assemble(play = true) {
  if (!canAssemble()) return;
  drop();
  useSteps.setState({ hosted: true, index: 0, phase: 0, playing: null });
  set({ assembling: play ? "run" : "still" });
}
export function endAssembly() { useSteps.setState({ hosted: false, playing: null }); set({ assembling: false }); }

/** El proceso entero: cada pieza desde el material en bruto y, al acabar, el ensamblado. */
export async function whole() {
  const first = made(get().pieces)[0];
  if (!first) { assemble(); return; }
  await choose(first.part, false);
  goTo(0, 0, "all");
}

export async function choose(part: string, play = true) {
  if (get().assembling) { endAssembly(); set({ piece: null }); }
  if (get().piece !== part) { set({ piece: part, index: 0, phase: 0, playing: null, rest: 0 }); await mount(); }
  goTo(0, 0, play ? "one" : null);
}

export function goTo(index: number, phase = 0, playing: "all" | "one" | null = null) {
  const n = current()?.operations.length ?? 0;
  if (!n) return;
  const at = Math.min(Math.max(index, 0), n - 1), moved = at !== get().index;
  set({ index: at, phase, playing, rest: 0 });
  draw(0);
  if (moved || phase === 0) follow();
}
export const pause = () => { set({ playing: null, rest: 0 }); draw(0); };
export function togglePlay() {
  const s = get(), n = current()?.operations.length ?? 0;
  if (s.playing) pause();
  else if (s.phase < 1) set({ playing: "all" });
  else if (s.index < n - 1) goTo(s.index + 1, 0, "all");
  else goTo(0, 0, "all");
}
/** Siguiente y anterior pasan también de una pieza a otra. */
export async function step(by: 1 | -1) {
  const s = get(), n = current()?.operations.length ?? 0;
  if (by < 0 && s.phase > 0.12) { goTo(s.index, 0); return; }
  if (s.index + by >= 0 && s.index + by < n) { goTo(s.index + by, 0, by > 0 && !reducedMotion() ? "one" : null); return; }
  const list = made(s.pieces), at = list.findIndex((p) => p.part === s.piece) + by;
  if (at < 0 || at >= list.length) { goTo(s.index, by > 0 ? 1 : 0); return; }
  set({ piece: list[at]!.part, index: by < 0 ? list[at]!.operations.length - 1 : 0, phase: 0, playing: null });
  await mount();
}

export function tick(dt: number) {
  const s = get();
  if (!show || s.building) return;
  if (!s.playing) { if (tail) draw(dt); return; }
  if (s.phase >= 1) {
    const last = s.index >= (current()?.operations.length ?? 1) - 1;
    if (s.rest < REST) { set({ rest: s.rest + dt }); draw(dt); return; }
    if (s.playing === "one" && last) { pause(); return; }
    if (!last) { goTo(s.index + 1, 0, s.playing); return; }
    const list = made(s.pieces), at = list.findIndex((p) => p.part === s.piece) + 1;
    if (at >= list.length) { pause(); assemble(); return; }
    set({ piece: list[at]!.part, index: 0, phase: 0, rest: 0 });
    void mount();
    return;
  }
  set({ phase: Math.min(1, s.phase + (Math.min(dt, 0.1) * s.speed) / ((s.seconds[s.index] ?? 5) + 0.85)) });
  draw(Math.min(dt, 0.1) * s.speed);
}

export function onMakingEvent(e: Event) {
  if (e.type === "project.opened") { drop(); endAssembly(); set({ pieces: [], piece: null, index: 0, phase: 0, list: "loading" }); if (benchOpen()) void refresh(); }
  else if (e.type === "making.show") {
    const { part, operation, play, all } = e.data as { part: string | null; operation: number; play: boolean; all?: boolean };
    // El cambio de banco llega aparte: se espera a que el panel esté montado.
    setTimeout(async () => {
      await refresh();
      if (all) { await whole(); return; }
      if (get().assembling) endAssembly();
      const target = part ? get().pieces.find((p) => p.parts.includes(part)) : made(get().pieces)[0];
      if (!target) return;
      if (get().piece !== target.part) set({ piece: target.part, index: 0, phase: 0 });
      await mount();
      goTo(operation - 1, 0, play ? "one" : null);
    }, 80);
  }
}
