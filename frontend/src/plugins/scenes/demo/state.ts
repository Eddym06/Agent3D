/** Qué demo está abierta y sus órdenes. La demo la prepara y la mueve el servidor (scenes.demo*). */
import { create } from "zustand";
import { CommandError, run, runJob } from "../../../core/api";
import type { Event } from "../../../core/contract.gen";
import { useStore } from "../../../core/store";
import { closeLive, connect, findLive, useLive } from "../../motion/live";
import { getLocale } from "../locale";
import type { DemoItem } from "./types";

export const useDemo = create<{ id: string | null; busy: boolean; failed: boolean; /** Botón que se está pulsando. */ pressing: string | null; /** Ya se ha cogido algo: sobra la pista. */ dragged: boolean; /** Hay algo en la mano. */ holding: boolean }>(() => ({ id: null, busy: false, failed: false, pressing: null, dragged: false, holding: false }));
const set = useDemo.setState, get = useDemo.getState;
export const demoHere = () => useStore.getState().session?.mode === "demo";
export const demoItem = (id: string | null): DemoItem | null => (id ? (useStore.getState().document?.ext?.scenes as { demos?: Record<string, DemoItem> } | undefined)?.demos?.[id] ?? null : null);

let from = "assemble";
useStore.subscribe((s, p) => { const old = p.session?.mode; if (s.session?.mode === "demo" && old && old !== "demo") from = old; });

/** Se salió de la demo, o se abrió otro proyecto, antes de que estuviera lista: la que se preparaba ya no vale. */
let dropped = false;
function dropStarting() {
  if (!get().busy || dropped) return;
  dropped = true;
  void run("motion.live_control", { action: "stop" }, { quiet: true });
}

export async function openDemo(fresh = false, place?: string): Promise<void> {
  if (get().busy) return;
  dropped = false;
  set({ busy: true, failed: false });
  try {
    const r = await runJob<{ id: string }>("scenes.demo", { language: getLocale(), fresh, place });
    if (demoHere()) set({ id: r.id });
    else if (!useLive.getState().id) void run("motion.live_control", { action: "stop" }, { quiet: true }); // Se fue antes de que estuviera lista
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
    if (e.error.code !== "live_replaced" && !dropped) set({ failed: true });
  } finally {
    set({ busy: false });
  }
  if (dropped && demoHere() && !useLive.getState().id) await openDemo(); // Volvió mientras se detenía
}

/** Al entrar: si ya hay una en marcha, por ejemplo la que abrió la IA, se mira esa. */
export async function enterDemo() {
  const live = await run<{ meters?: object }>("motion.live_read", {}, { quiet: true });
  if (!demoHere()) return;
  if (live?.meters) { await findLive(); return; }
  if (!get().busy && !useLive.getState().id) await openDemo();
}

export function leaveDemo() {
  const { id } = useLive.getState();
  dropStarting();
  closeLive();
  if (id) void run("motion.live_control", { action: "stop" }, { quiet: true });
  set({ id: null, pressing: null, failed: false, holding: false });
}

export function exitDemo() {
  const mode = from === "demo" ? "assemble" : from;
  useStore.getState().patchSession({ mode });
  void run("view.set", { mode });
}

export async function press(button: string) {
  if (get().pressing) return;
  set({ pressing: button });
  await run("scenes.demo_press", { button });
  set({ pressing: null });
}
/** Pone el diseño a hacer su movimiento, o lo detiene donde esté. */
export const togglePlay = () => run("scenes.demo_press", { play: !useLive.getState().state?.playing });
export const resetDemo = () => run("motion.live_control", { action: "reset" });

export function onDemoEvent(e: Event) {
  if (e.type === "project.opened") { set({ id: null, pressing: null, dragged: false, failed: false }); dropped = true; if (demoHere()) void enterDemo(); }
  else if (e.type === "motion.live" && demoHere()) {
    const { live, reason } = e.data as { live: string | null; reason?: string };
    if (live) connect();
    else if (reason === "changed") { closeLive(); void openDemo(); } // Cambió el diseño: se rehace con el de ahora.
  }
}
/** El servidor dice qué demo está en marcha. */
useLive.subscribe((s, p) => { if (s.scene && s.scene !== p.scene) set({ id: s.scene }); });
