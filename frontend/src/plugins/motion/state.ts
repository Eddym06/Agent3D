/** Estado del banco Mover: qué junta se edita, el arrastre en curso y la simulación cargada. */
import { create } from "zustand";
import { call, CommandError, run as command, runJob, upload } from "../../core/api";
import type { Event, Joint, Pose } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { Mechanism, type Values } from "./kinematics";
import { closeLive, driveLive, findLive, onLiveEvent, useLive } from "./live";
import { decodeRun, lastTime, locate, poseAt, type Run } from "./result";

export type Vec3 = [number, number, number];
export interface Setup { duration: number; gravity: boolean; floor: boolean; motors: boolean; draft: boolean; anchor: string }
export interface RunInfo { run: string; title: string; created: number; duration_s: number; stable: boolean; draft: boolean; stale: boolean }
export interface Preview { type: Joint["type"]; origin: Vec3; axis: Vec3 }

export const SPEEDS = ["0.25", "0.5", "1", "2"] as const;
const SETUP: Setup = { duration: 3, gravity: true, floor: true, motors: true, draft: false, anchor: "" };

export const useMotion = create<{
  joint: string | null;
  creating: boolean;
  preview: Preview | null;
  /** Junta que se está arrastrando, con los valores de todo su mecanismo. Hasta que el documento lo confirme. */
  drag: { joint: string; q: Values; blocked: boolean } | null;
  setup: Setup;
  busy: boolean;
  runs: RunInfo[];
  run: Run | null;
  /** La escena enseña la simulación; si no, el documento. */
  live: boolean;
  playing: boolean;
  time: number;
  speed: number;
  /** Instante bajo el puntero en las gráficas. */
  hover: number | null;
  charts: boolean;
}>(() => ({
  joint: null, creating: false, preview: null, drag: null, setup: SETUP, busy: false, runs: [], run: null, live: false,
  playing: false, time: 0, speed: 1, hover: null, charts: true,
}));

const set = useMotion.setState, get = useMotion.getState;
const doc = () => useStore.getState().document as Doc;
export const setSetup = (p: Partial<Setup>) => set((s) => ({ setup: { ...s.setup, ...p } }));
const benchOpen = () => useStore.getState().session?.mode === "motion";

// --- Mover una junta a mano -------------------------------------------------------------------

let mech: { mechanism: Mechanism; doc: Doc; joint: string } | null = null;

/** Coloca las piezas al instante. El servidor solo se entera al soltar. */
export function dragJoint(joint: Joint, values: number[]) {
  if (useLive.getState().id) { driveLive(joint.id, values[0]!); return; }
  const d = doc(), scene = getScene();
  stopLive();
  if (mech?.doc !== d || mech.joint !== joint.id) mech = { mechanism: new Mechanism(d, joint.id), doc: d, joint: joint.id };
  const old = get().drag;
  const from = old?.joint === joint.id ? old.q : undefined;
  const out = mech.mechanism.solve(joint, values, from);
  if (!out) { set({ drag: old && { ...old, blocked: true } }); return; }
  for (const [id, pose] of Object.entries(out.poses)) scene?.setTransientPose(id, pose);
  set({ drag: { joint: joint.id, q: out.q, blocked: false } });
}

export async function commitJoint(joint: Joint) {
  if (useLive.getState().id) return;
  const drag = get().drag;
  if (drag?.joint !== joint.id) return;
  const [value, ...others] = drag.q[joint.id]!;
  const before = doc();
  const ok = await command("joints.set_value", { joint: joint.id, value, others });
  // Si salió bien, el documento nuevo quita las poses temporales (ver Stage); así no hay parpadeo.
  if (ok === undefined || doc() !== before) endDrag();
  else setTimeout(() => { if (doc() === before) endDrag(); }, 250);
}

/** Un valor escrito va directo al servidor: si no se puede, su aviso dice por qué. */
export function typeJoint(joint: Joint, [value, ...others]: number[]) {
  if (useLive.getState().id) { driveLive(joint.id, value!); return; }
  stopLive();
  endDrag();
  void command("joints.set_value", { joint: joint.id, value, others });
}

export function endDrag() {
  if (!get().drag) return;
  set({ drag: null });
  if (!get().live) getScene()?.clearTransientPoses();
}

// --- Reproducir -------------------------------------------------------------------------------

let current: Record<string, Pose> = {};
/** Pose que la escena enseña ahora mismo de una pieza; undefined si es la del documento. */
export const shownPose = (id: string): Pose | undefined => (get().live ? current[id] : undefined);

function draw(run: Run, time: number) {
  const scene = getScene(), at = locate(run.times, time), known = doc().parts;
  current = {};
  run.parts.forEach((id, i) => {
    if (!known[id]) return;
    current[id] = poseAt(run, i, at);
    scene?.setTransientPose(id, current[id]!);
  });
}

export function seek(time: number) {
  const { run } = get();
  if (!run || useLive.getState().id) return;
  const clamped = Math.min(Math.max(time, 0), lastTime(run));
  if (get().drag) set({ drag: null });
  draw(run, clamped);
  set({ time: clamped, live: true });
}

/** Vuelve a enseñar el documento sin cerrar la simulación. */
export function stopLive() {
  if (!get().live && !get().playing) return;
  current = {};
  set({ live: false, playing: false });
  getScene()?.clearTransientPoses();
}

export function play(from?: number) {
  if (useLive.getState().id) return;
  const { run, time, live } = get();
  if (!run) return;
  seek(from ?? (!live || time >= lastTime(run) - 1e-3 ? 0 : time));
  set({ playing: true });
}

export const pause = () => set({ playing: false });
export const togglePlay = () => (get().playing ? pause() : play());

/** Avanza el tiempo simulado; lo llama el bucle de la escena. */
export function tick(dt: number) {
  const { run, time, speed, playing } = get();
  if (!run || !playing) return;
  const next = time + dt * speed, end = lastTime(run);
  seek(next);
  if (next >= end) pause();
}

export function closeRun() {
  stopLive();
  set({ run: null, time: 0, hover: null });
  useStore.setState({});
}

// --- Simular ----------------------------------------------------------------------------------

export async function refreshRuns() {
  const runs = await command<RunInfo[]>("motion.list_runs", {}, { quiet: true });
  if (runs) set({ runs });
  return runs ?? [];
}

const loading = new Map<string, Promise<Run | null>>();
function fetchRun(id: string): Promise<Run | null> {
  let p = loading.get(id);
  if (!p) {
    p = fetch(`/api/x/motion/runs/${id}`).then(async (r) => (r.ok ? decodeRun(await r.arrayBuffer()) : null)).catch(() => null);
    loading.set(id, p);
    if (loading.size > 4) loading.delete(loading.keys().next().value!);
  }
  return p;
}

export async function openRun(id: string, then: "play" | "show" | "keep" = "play", time?: number) {
  const run = get().run?.id === id ? get().run : await fetchRun(id);
  if (!run) {
    loading.delete(id);
    useStore.getState().toast({ kind: "error", message: t("motion.runLost"), hint: t("motion.runLostHint") });
    return;
  }
  if (then === "keep" && get().run) return;  // Mientras bajaba la última, alguien pidió otra
  if (get().run !== run) { stopLive(); set({ run, time: 0, hover: null }); }
  // El almacén principal decide si aparece la franja inferior: este toque hace que lo recalcule.
  useStore.setState({});
  if (then === "play") play(time ?? 0);
  else if (then === "show") { pause(); seek(time ?? get().time); }
}

export async function simulate() {
  const { setup } = get();
  set({ busy: true });
  endDrag();
  stopLive();
  try {
    const r = await runJob<{ run: string }>("motion.simulate", {
      duration: setup.duration, gravity: setup.gravity ? [0, 0, -9.81] : [0, 0, 0], floor: setup.floor, motors: setup.motors, draft: setup.draft,
      anchors: setup.anchor && doc().parts[setup.anchor] ? [setup.anchor] : [],
    });
    await refreshRuns();
    if (benchOpen()) await openRun(r.run);
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  } finally {
    set({ busy: false });
  }
}

export async function importJoints(file: File) {
  try {
    const path = await upload(file);
    const r = (await call<{ imported: number; skipped: { reason: string }[]; warnings: string[] }>("joints.import", { path })).result;
    useStore.getState().toast({
      kind: r.skipped.length ? "info" : "ok", message: t("motion.imported", { n: r.imported }),
      hint: r.skipped.length ? t("motion.importSkipped", { n: r.skipped.length, why: r.skipped[0]!.reason }) : r.warnings[0],
    });
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  }
}

export function onMotionEvent(e: Event) {
  if (e.type === "project.opened") {
    closeLive();
    current = {};
    mech = null;
    loading.clear();
    set({ run: null, runs: [], live: false, playing: false, time: 0, drag: null, joint: null, creating: false, preview: null, setup: { ...get().setup, anchor: "" } });
    if (benchOpen()) void enter();
  } else if (e.type === "motion.finished") {
    const { run } = e.data as { run: string | null };
    void refreshRuns().then((runs) => {
      // Una simulación lanzada por la IA se enseña si no hay otra cosa en marcha.
      if (run && benchOpen() && !get().busy && !get().playing && !get().drag) void openRun(run);
      else if (get().run && !runs.some((r) => r.run === get().run!.id)) closeRun();
    });
  } else if (e.type === "motion.live") {
    stopLive();
    if (benchOpen()) onLiveEvent(e.data as { live: string | null; reason?: string });
  } else if (e.type === "motion.playback") {
    const { run, action, time, speed } = e.data as { run: string; action: string; time: number | null; speed: number };
    set({ speed });
    // El banco puede estar abriéndose: se espera a que la escena sea suya.
    setTimeout(() => void openRun(run, action === "play" ? "play" : "show", time ?? undefined), 60);
  }
}

/** Al entrar en el banco se recupera la última simulación, sin mover nada todavía. */
export async function enter() {
  void findLive();
  const runs = await refreshRuns();
  if (runs[0] && !get().run && benchOpen()) await openRun(runs[0].run, "keep");
}

export function leave() {
  closeLive();
  set({ playing: false, live: false, drag: null, creating: false, preview: null, hover: null });
  current = {};
  getScene()?.clearTransientPoses();
}
