/** Paneles creados por la IA: qué hay en cada uno, sus cifras al día y cómo se mueve un mando. */
import { create } from "zustand";
import { run } from "../../core/api";
import type { Event } from "../../core/contract.gen";
import { useStore } from "../../core/store";

export type Value = number | boolean | string;
export interface Item {
  kind: "slider" | "number" | "switch" | "choice" | "button" | "reading" | "text";
  label: string; text: string; unit: string; digits: number; command: string | null; slot: string | null;
  min: number | null; max: number | null; step: number | null; options: { label: string; value: Value }[]; source: object | null; live?: boolean;
}
export interface Panel { id: string; title: string; note: string; author: "human" | "agent" | "system"; benches: string[]; items: Item[] }
interface Reading { item: number; value: Value | null; error?: string }

export const usePanels = create<{ panels: Panel[]; readings: Record<string, Record<number, Reading>>; /** Lo que marca un mando mientras nadie diga otra cosa. */ touched: Record<string, Value>; renaming: string | null }>(
  () => ({ panels: [], readings: {}, touched: {}, renaming: null }));
const set = usePanels.setState, get = usePanels.getState;

export const saved = () => ((useStore.getState().document?.ext as Record<string, { items?: unknown[] }> | undefined)?.panels?.items?.length ?? 0) > 0;

/** Los del banco que se está usando. */
export const shown = (panels: { benches?: string[] }[], bench?: string) => panels.some((p) => !p.benches?.length || p.benches.includes(bench ?? "assemble"));
const here = () => ((useStore.getState().document?.ext as Record<string, { items?: { benches?: string[] }[] }> | undefined)?.panels?.items ?? []);
export const visible = () => shown(here(), useStore.getState().session?.mode);

async function refresh() {
  if (!saved()) return set({ panels: [], readings: {}, touched: {} });
  const panels = (await run<Panel[]>("panels.list", {}, { quiet: true })) ?? [];
  set({ panels });
  await read();
}

async function read() {
  const rows = await Promise.all(get().panels.filter((p) => p.items.some((i) => i.source)).map(async (p) =>
    [p.id, Object.fromEntries(((await run<Reading[]>("panels.read", { panel: p.id }, { quiet: true })) ?? []).map((r) => [r.item, r]))] as const));
  set({ readings: Object.fromEntries(rows) });
}

let timer = 0;
let list = false;
/** Junta los avisos seguidos: durante un arrastre llegan decenas por segundo. */
function soon(all: boolean) {
  list ||= all;
  if (timer) return;
  timer = window.setTimeout(() => { const full = list; timer = 0; list = false; void (full ? refresh() : read()); }, 90);
}

export function onPanelsEvent(e: Event) {
  if (e.type === "hello" || e.type === "project.opened") soon(true);
  else if (e.type === "document.patch") soon("ext" in ((e.data as { patch?: object }).patch ?? {}));
  else if ((e.type === "session.patch" || e.type === "job.updated") && get().panels.length) soon(false);
}

const key = (panel: string, item: number) => `${panel}/${item}`;
const queue = new Map<string, Value>();
let busy = false;
/** Un valor cada vez y siempre el último: arrastrar rápido no amontona peticiones. */
async function flush() {
  if (busy) return;
  busy = true;
  while (queue.size) {
    const [k, value] = queue.entries().next().value!;
    queue.delete(k);
    const [panel, item] = k.split("/");
    await run("panels.set", { panel, item: Number(item), value });
  }
  busy = false;
}

export function use(panel: string, item: number, value?: Value) {
  if (value === undefined) return void run("panels.set", { panel, item });
  set((s) => ({ touched: { ...s.touched, [key(panel, item)]: value } }));
  queue.set(key(panel, item), value);
  void flush();
}

export function valueOf(s: ReturnType<typeof get>, panel: string, i: number, item: Item): Value | null {
  const now = s.readings[panel]?.[i];
  return now?.value ?? s.touched[key(panel, i)] ?? item.min ?? null;
}
