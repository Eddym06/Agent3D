/** La entrada: logo, espera mientras la IA piensa, y paso al plano del editor. Aquí se decide cuándo; `Entry.tsx` lo dibuja. */
import { create } from "zustand";
import { onEvent } from "../core/api";
import type { Event } from "../core/contract.gen";
import { type Store, useStore } from "../core/store";

/** logo → (wait → grow | fade) → off */
export type Phase = "logo" | "wait" | "grow" | "fade" | "off";
interface Entry {
  phase: Phase;
  /** La IA ya diseña, o la persona quiso entrar: un proyecto vacío enseña el plano y no la bienvenida. */
  inside: boolean;
  /** Lo que la IA dice que prepara. */
  text: string;
  /** Lleva un rato: se ofrece entrar sin esperar. */
  late: boolean;
}
export const useEntry = create<Entry>(() => ({ phase: "logo", inside: false, text: "", late: false }));
const get = useEntry.getState, set = useEntry.setState;

export const LOGO = 1500, GROW = 1000, FADE = 350, LATE = 12_000, GONE = 600_000;
const QUIET = "agent3d.quiet";

export const hasContent = (s: Pick<Store, "document" | "session">) => Object.keys(s.document?.parts ?? {}).length > 0 || s.session?.mode === "electronics";
/** Una orden que cambia el diseño. Mirar, consultar, abrir o crear un proyecto todavía no lo es. */
export const designs = (d: { kind?: string; command?: string }) => d.kind === "edit" && !/^(project|team|versions)\./.test(d.command ?? "");

let timers: number[] = [], gone = 0, shown = false, working = false;
const later = (ms: number, fn: () => void) => void timers.push(window.setTimeout(fn, ms));
const clear = () => { timers.forEach(clearTimeout); timers = []; };

function leave(phase: "grow" | "fade") {
  clear();
  set({ phase, late: false });
  later(phase === "grow" ? GROW : FADE, () => set({ phase: "off", text: "" }));
}
function wait() {
  clear();
  set({ phase: "wait", inside: false, late: false });
  later(LATE, () => set({ late: true }));
  alive();
}
/** Diez minutos sin una sola orden: la IA se fue. */
function alive() { clearTimeout(gone); gone = window.setTimeout(() => { if (get().phase === "wait") leave("fade"); }, GONE); }

/** El logo ya se vio: ¿qué toca? */
function decide() {
  if (get().phase !== "logo" || !shown) return;
  const s = useStore.getState();
  if (!s.document && s.status !== "offline") return;
  if (s.document && !hasContent(s) && !get().inside && working) wait();
  else leave("fade");
}
export const enter = () => { set({ inside: true }); leave("grow"); };

export function onEntryEvent(e: Event) {
  const { phase, inside } = get();
  if (e.type === "agent.say") set({ text: (e.data as { text: string }).text });
  if (e.type === "agent.intent" || e.type === "agent.say") {
    working = true;
    alive();
    if (e.type === "agent.intent" && designs(e.data as { kind: string; command: string })) {
      if (phase === "wait") enter(); else set({ inside: true });
    } else if (phase === "off" && !inside && useStore.getState().document && !hasContent(useStore.getState())) wait();
  } else if (e.type === "project.opened") {
    set({ inside: false, text: "" });
    if (phase === "off" && e.actor === "agent" && !hasContent(useStore.getState())) wait();
  }
}

/** Para recargas de la propia interfaz (idioma, vista): sin logo. */
export function reload() {
  try { sessionStorage.setItem(QUIET, "1"); } catch { /* Sin almacenamiento, se ve el logo otra vez. */ }
  location.reload();
}

export function startEntry() {
  let quiet = false;
  try { quiet = sessionStorage.getItem(QUIET) === "1"; sessionStorage.removeItem(QUIET); } catch { /* Igual que arriba. */ }
  onEvent(onEntryEvent);
  useStore.subscribe((s) => {
    if (get().phase === "wait" && hasContent(s)) enter();
    decide();
  });
  const asked = fetch("/api/x/agent/presence").then((r) => r.json()).then((p: { working: boolean; text: string }) => { working ||= p.working; if (p.text && !get().text) set({ text: p.text }); }).catch(() => undefined);
  void Promise.all([asked, new Promise((r) => setTimeout(r, quiet ? 0 : LOGO))]).then(() => { shown = true; decide(); });
}
