/** Estado del taller: el gesto que se tiene entre manos, sus tomas, la grabación y lo que se está viendo. */
import { create } from "zustand";
import { call, run } from "../../core/api";
import { num, t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { currentStream, delayNow, onSeen, useCamera, video } from "./camera";
import { decodeFrames, encodeFrames } from "./codec";
import { type Motion, prepare, workSignals } from "./play";
import { measure, proposeLabel, proposePhases, type Signals } from "./signals";
import { buildTool } from "./tools";
import { type Bench, bake, calibrate, type Live, type RawFrame, START, Tracker } from "./track";
import { type Fit, type Frames, type GestureFile, type GestureRow, type Handle, type Label, newId, type Phases, type Side, type Take, type Tool } from "./types";

export type Phase = "idle" | "count" | "recording" | "baking" | "calibrating";
export interface Draft extends Omit<GestureFile, "takes" | "best" | "setup"> { best: string | null; takes: Take[]; setup: GestureFile["setup"] | null }
/** Lo que propone el programa y la persona aún no ha aceptado ni cambiado. */
export interface Guess { label: Label; confidence: number }

export const LONGEST = 60;
const blank = (): Draft => ({
  format: "agent3d.gesture", version: 1, id: newId("g"), name: "", label: "other", description: "", tool: "none", tool_size: null, fastener: "", hand: "right", direction: "cw",
  fit: { position: [0, 0, 0], rotation: [0, 0, 0] }, setup: null, created: "", updated: "", best: null, takes: [],
});
const KEPT = "agent3d.gestures.bench";
function bench(): Bench {
  try { return { ...START, ...JSON.parse(localStorage.getItem(KEPT) ?? "{}"), width: 0, height: 0 }; } catch { return START; }
}

export const useStudio = create<{
  open: boolean; tools: Tool[]; rows: GestureRow[]; loaded: boolean;
  draft: Draft; dirty: boolean; saved: boolean; labelled: boolean; guess: Guess | null; saving: boolean;
  phase: Phase; count: number; since: number; problem: string | null;
  /** Vídeo para entrenar en el futuro: apagado cada vez que se abre el taller. */ keepVideo: boolean;
  bench: Bench;
  /** Toma en pantalla; null = en directo. */ take: string | null; at: number; playing: boolean; speed: number;
}>(() => ({
  open: false, tools: [], rows: [], loaded: false, draft: blank(), dirty: false, saved: false, labelled: false, guess: null, saving: false, phase: "idle", count: 0, since: 0, problem: null, keepVideo: false, bench: bench(),
  take: null, at: 0, playing: false, speed: 1,
}));
const set = useStudio.setState, get = useStudio.getState;

export const tracker = new Tracker();
export const toolOf = (id: string, tools = get().tools) => tools.find((x) => x.id === id);
const videos = new Map<string, { blob: Blob; offset: number; width: number; height: number }>();

const handles = new Map<string, Handle | null>();
/** Por dónde se coge esa talla: lo sabe quien la dibuja. */
export function handleOf(tool: Tool | undefined, size: string | null): Handle | null {
  if (!tool || tool.id === "none") return null;
  const key = `${tool.id}|${size}`;
  if (!handles.has(key)) { const m = buildTool(tool, size); handles.set(key, m?.handle ?? null); m?.dispose(); }
  return handles.get(key)!;
}

// --- Tomas ----------------------------------------------------------------------------------

const decoded = new WeakMap<object, Frames>();
export const framesOf = (take: Take): Frames => { let f = decoded.get(take.hands); if (!f) decoded.set(take.hands, (f = decodeFrames(take))); return f; };
interface Ready { key: string; motion: Motion; signals: Signals }
const readied = new Map<string, Ready>();
export function readyOf(take: Take, d: Draft = get().draft, tools = get().tools): Ready | null {
  const tool = toolOf(d.tool, tools);
  if (!tool || !d.setup || !framesOf(take).hands[d.hand]) return null;
  const key = JSON.stringify([d.tool, d.tool_size, d.fit, d.hand, d.direction, take.phases, take.trim, d.setup.hand_mm]), old = readied.get(take.id);
  if (old?.key === key) return old;
  const motion = prepare({ hand: d.hand, fit: d.fit, setup: d.setup, direction: d.direction }, take, framesOf(take), tool, handleOf(tool, d.tool_size)), out = { key, motion, signals: workSignals(motion, framesOf(take), d.direction) };
  readied.set(take.id, out);
  return out;
}

export const currentTake = (s = get()) => s.draft.takes.find((x) => x.id === s.take) ?? null;

function edit(p: Partial<Draft>, extra: object = {}) { set((s) => ({ draft: { ...s.draft, ...p }, dirty: true, ...extra })); }
export function editTake(id: string, p: Partial<Take>) { edit({ takes: get().draft.takes.map((x) => (x.id === id ? { ...x, ...p } : x)) }); }

/** Fases y medidas de nuevo cuando cambia algo que las altera (herramienta, mano o sentido). Las corregidas a mano no se tocan. */
function remeasure() {
  const d = get().draft, tool = toolOf(d.tool);
  edit({
    takes: d.takes.map((take) => {
      const r = readyOf(take);
      if (!r) return take;
      const phases = take.phases.source === "auto" ? proposePhases(r.signals, take.trim, tool) : take.phases;
      return { ...take, phases, stats: measure(r.signals, phases, framesOf(take).hands[d.hand]!, take.stats.delay_ms ?? null) };
    }),
  });
  suggest();
}
function suggest() {
  const s = get(), take = currentTake(s) ?? s.draft.takes.at(-1), r = take && readyOf(take);
  set({ guess: r && !s.labelled ? proposeLabel(r.signals, take.phases, toolOf(s.draft.tool)) : null });
}

export function setMeta(p: Partial<Pick<Draft, "name" | "description" | "fastener">>) { edit(p); }
export function setLabel(label: Label) { edit({ label }, { labelled: true, guess: null }); }
export function setTool(id: string, size?: string | null) {
  const tool = toolOf(id), d = get().draft;
  edit({ tool: id, tool_size: size !== undefined ? size : tool?.size ?? null, fit: id === d.tool ? d.fit : { position: [0, 0, 0], rotation: [0, 0, 0] }, ...(tool?.labels.length === 1 && !get().labelled ? { label: tool.labels[0]! } : {}) }, get().draft.takes.length ? {} : { dirty: get().dirty });
  remeasure();
}
export function setFit(fit: Fit) { edit({ fit }); }
export function setHand(hand: Side) { edit({ hand }, get().draft.takes.length ? {} : { dirty: get().dirty }); remeasure(); }
export function setDirection(direction: "cw" | "ccw") { edit({ direction }); remeasure(); }
export function setPhases(id: string, p: Partial<Phases>) {
  const take = get().draft.takes.find((x) => x.id === id);
  if (!take) return;
  const [a, b] = take.trim, q = { ...take.phases, ...p, source: "human" as const, confidence: 1 }, least = 0.05;
  // Mover un borde empuja a los demás: nunca se cruzan.
  q.act = Math.min(Math.max(q.act, a), b - least); q.release = Math.max(Math.min(q.release, b), q.act + least);
  q.grasp = Math.min(Math.max(q.grasp, a), q.act); q.back = Math.max(Math.min(q.back, b), q.release);
  editTake(id, { phases: q });
  const r = readyOf(currentTake() ?? take);
  if (r) editTake(id, { stats: measure(r.signals, q, framesOf(take).hands[get().draft.hand]!, take.stats.delay_ms ?? null) });
}
export function setTrim(id: string, trim: [number, number]) {
  const take = get().draft.takes.find((x) => x.id === id);
  if (!take) return;
  const a = Math.min(Math.max(trim[0], 0), take.duration - 0.3), b = Math.max(Math.min(trim[1], take.duration), a + 0.3), q = take.phases;
  const act = Math.min(Math.max(q.act, a), b - 0.05), release = Math.max(Math.min(q.release, b), act + 0.05);
  editTake(id, { trim: [a, b], phases: { ...q, act, release, grasp: Math.min(Math.max(q.grasp, a), act), back: Math.max(Math.min(q.back, b), release) } });
}
export function autoPhases(id: string) {
  const take = get().draft.takes.find((x) => x.id === id), r = take && readyOf(take);
  if (take && r) { editTake(id, { phases: proposePhases(r.signals, take.trim, toolOf(get().draft.tool)) }); remeasure(); }
}
export function chooseBest(id: string) { edit({ best: id }); }
export function removeTake(id: string) {
  const takes = get().draft.takes.filter((x) => x.id !== id), last = takes.at(-1)?.id ?? null;
  videos.delete(id);
  edit({ takes, best: get().draft.best === id ? last : get().draft.best }, { take: get().take === id ? last : get().take, playing: takes.length > 0, ...(takes.length ? {} : { dirty: get().saved }) });
}
export function show(take: string | null) { const x = get().draft.takes.find((k) => k.id === take); set({ take: x ? take : null, at: x?.trim[0] ?? 0, playing: Boolean(x) }); }

// --- Grabar ---------------------------------------------------------------------------------

let raw: RawFrame[] = [], timer = 0, film: { recorder: MediaRecorder; parts: Blob[]; start: number } | null = null, delays: number[] = [];

/** Fotogramas con las manos ya nombradas, para que la toma use las mismas identidades que se ven en directo. */
export function collect(f: RawFrame) {
  const p = get().phase;
  if (p !== "recording" && p !== "calibrating") return;
  raw.push(f);
  if (delayNow()) delays.push(delayNow());
}
const watching = () => useCamera.getState().state === "on" && useCamera.getState().finder === "ready";

export function startCount() {
  if (get().phase !== "idle" || !watching()) return;
  set({ phase: "count", count: 3, take: null, playing: false, problem: null });
  const step = () => { const n = get().count - 1; if (get().phase !== "count") return; if (n > 0) { set({ count: n }); timer = window.setTimeout(step, 1000); } else begin(); };
  timer = window.setTimeout(step, 1000);
}
function begin() {
  raw = []; delays = [];
  set({ phase: "recording", count: 0, since: performance.now() });
  const stream = currentStream();
  if (get().keepVideo && stream) {
    const type = ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm"].find((x) => MediaRecorder.isTypeSupported(x));
    const recorder = new MediaRecorder(stream, { ...(type ? { mimeType: type } : {}), videoBitsPerSecond: 6_000_000 }), mine = { recorder, parts: [] as Blob[], start: performance.now() };
    recorder.onstart = () => { mine.start = performance.now(); };
    recorder.ondataavailable = (e) => { if (e.data.size) mine.parts.push(e.data); };
    recorder.start(1000);
    film = mine;
  }
  timer = window.setTimeout(() => void stop(), LONGEST * 1000);
}
export function cancel() {
  clearTimeout(timer);
  film?.recorder.stop();
  film = null; raw = [];
  if (get().phase !== "baking") set({ phase: "idle", count: 0 });
}
export async function stop() {
  if (get().phase === "count") { cancel(); return; }
  if (get().phase !== "recording") return;
  clearTimeout(timer);
  set({ phase: "baking" });
  const reel = film, frames = raw, late = delays;
  film = null; raw = [];
  if (reel) await new Promise<void>((done) => { reel.recorder.onstop = () => done(); reel.recorder.stop(); });
  await new Promise((r) => setTimeout(r, 30)); // Deja pintar «Preparando la toma»
  const b = get().bench, d = get().draft, baked = bake(frames, b, d.hand) ?? null;
  let hand = d.hand, out = baked;
  // Si la persona trabajó con la otra mano, se usa esa y se dice, en vez de tirar la toma.
  if (!out) { hand = d.hand === "right" ? "left" : "right"; out = bake(frames, b, hand); }
  if (!out || (d.takes.length && hand !== d.hand)) { set({ phase: "idle", problem: t("gestures.takeEmpty") }); return; }
  const duration = out.t.at(-1)!, id = newId("t"), setup = { hand_mm: b.hand_mm, hand_measured: b.hand_measured, table: b.table, opened: b.opened, fov_deg: b.fov_deg, mirrored: b.mirrored, width: b.width, height: b.height };
  const take: Take = {
    id, created: new Date().toISOString().slice(0, 19), fps: (out.t.length - 1) / duration, frames: out.t.length, duration, trim: [0, duration], frame_tool: "none", ...encodeFrames(out),
    phases: { grasp: 0, act: duration * 0.3, release: duration * 0.7, back: duration, source: "auto", confidence: 0 }, stats: { twist_deg: 0, drive_deg: 0, cycles: 0, cycle_s: 0, lost: 0, guessed: 0, delay_ms: late.length ? late.reduce((x, y) => x + y, 0) / late.length : null },
  };
  decoded.set(take.hands, out);
  if (reel?.parts.length) videos.set(id, { blob: new Blob(reel.parts, { type: "video/webm" }), offset: reel.start - frames[0]!.t * 1000, width: video.videoWidth, height: video.videoHeight });
  edit({ takes: [...d.takes, take], best: d.best ?? id, setup: d.setup ?? setup, hand }, { phase: "idle", problem: hand !== d.hand ? t("gestures.otherHand", { hand: t(`gestures.hand.${hand}`) }) : null, take: id, at: 0, playing: true });
  remeasure();
}

// --- Puesto de trabajo ----------------------------------------------------------------------

export function setBench(p: Partial<Bench>) {
  const b = { ...get().bench, ...p };
  set({ bench: b });
  tracker.reset();
  const { width: _w, height: _h, ...kept } = b;
  try { localStorage.setItem(KEPT, JSON.stringify(kept)); } catch { /* Dura lo que la ventana. */ }
}
/** Mano abierta y plana sobre la mesa, dos segundos quieta. */
export function measureTable() {
  if (get().phase !== "idle" || !watching()) return;
  raw = [];
  set({ phase: "calibrating", problem: null, take: null, count: 2, since: performance.now() });
  timer = window.setTimeout(() => {
    const got = calibrate(raw, get().bench);
    raw = [];
    set({ phase: "idle", problem: got ? null : t("gestures.tableFailed") });
    if (got) { setBench({ ...got, table: true, opened: true }); useStore.getState().toast({ kind: "ok", message: t("gestures.tableDone") }); }
  }, 2200);
}

// --- Biblioteca -----------------------------------------------------------------------------

export async function refresh() {
  const [list, tools] = await Promise.all([run<{ gestures: GestureRow[] }>("gestures.list", {}, { quiet: true }), get().tools.length ? null : run<{ tools: Tool[] }>("gestures.tools", {}, { quiet: true })]);
  set((s) => ({ rows: list?.gestures ?? s.rows, tools: tools?.tools ?? s.tools, loaded: true }));
}
export function fresh(p: Partial<Draft> = {}) { readied.clear(); videos.clear(); set({ draft: { ...blank(), ...p }, dirty: false, saved: false, labelled: Boolean(p.label), guess: null, take: null, playing: false, problem: null }); }
export async function load(id: string) {
  const r = await run<{ file: GestureFile }>("gestures.get", { gesture: id, data: true });
  if (!r) return;
  readied.clear(); videos.clear();
  const g = r.file, best = g.takes.find((x) => x.id === g.best)!;
  set({ draft: { ...g, description: g.description ?? "", fastener: g.fastener ?? "", tool_size: g.tool_size ?? null }, dirty: false, saved: true, labelled: true, guess: null, take: best.id, at: best.trim[0], playing: true, problem: null });
}

/** Nombre que se propone si la persona no escribe ninguno: «Atornillar, destornillador Phillips». */
export function suggestedName(d = get().draft): string {
  const tool = toolOf(d.tool), lang = useStore.getState().ui.locale;
  return [t(`gestures.label.${d.label}`), ...(tool && tool.id !== "none" ? [`${tool.name[lang].toLowerCase()}${d.tool_size ? ` ${d.tool_size}` : ""}`] : [])].join(", ");
}

export async function save(): Promise<boolean> {
  const d = get().draft;
  if (!d.takes.length || !d.setup || get().saving) return false;
  set({ saving: true });
  try {
    const takes = d.takes.map((x) => reframe(x, d));
    await call("gestures.save", { gesture: { ...d, name: d.name.trim() || suggestedName(d), best: d.best ?? d.takes[0]!.id, takes } });
    for (const x of takes) {
      const v = videos.get(x.id);
      if (!v) continue;
      const r = await fetch(`/api/x/gestures/video/${d.id}/${x.id}?offset_ms=${v.offset.toFixed(1)}&width=${v.width}&height=${v.height}`, { method: "PUT", body: v.blob, headers: { "Content-Type": "video/webm" } });
      if (r.ok) videos.delete(x.id); else useStore.getState().toast({ kind: "error", message: t("gestures.videoFailed") });
    }
    await load(d.id);
    await refresh();
    useStore.getState().toast({ kind: "ok", message: t("gestures.saved") });
    return true;
  } catch { return false; } finally { set({ saving: false }); }
}

/** Antes de guardar, la muñeca pasa a los ejes de trabajo (punta al actuar y eje de la herramienta): el archivo no depende de la cámara. */
function reframe(take: Take, d: Draft): Take {
  const r = readyOf(take, d);
  if (!r) return take;
  const f = framesOf(take), moved = r.motion.toWork(f);
  return { ...take, ...encodeFrames(moved), up: r.motion.upInWork(take.up ?? [0, 0, 1]), frame_tool: d.tool };
}
export const describe = (n: number, unit: string, digits = 0) => `${num(n, digits)} ${unit}`;

/** Manos de ahora mismo, ya en la mesa. */
export let live: { hands: Live[]; at: number; t: number } = { hands: [], at: 0, t: 0 };
const eyes = new Set<() => void>();
export const onLive = (fn: () => void) => { eyes.add(fn); return () => void eyes.delete(fn); };
onSeen((s) => {
  const c = useCamera.getState(), b = get().bench;
  if (c.width && (c.width !== b.width || c.height !== b.height)) set({ bench: { ...b, width: c.width, height: c.height } });
  const hands = tracker.name(s.hands, s.t);
  collect({ t: s.t, hands });
  live = { hands: tracker.follow(hands, s.t, get().bench), at: s.at, t: s.t };
  for (const fn of eyes) fn();
});
useCamera.subscribe((c, old) => { if (c.state !== old.state && c.state !== "on") { live = { hands: [], at: 0, t: 0 }; tracker.reset(); if (get().phase === "recording") void stop(); else if (get().phase !== "idle" && get().phase !== "baking") cancel(); for (const fn of eyes) fn(); } });
