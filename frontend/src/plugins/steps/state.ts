/** Reproductor de pasos y acciones del banco Armar. */
import { create } from "zustand";
import { Matrix4, Quaternion, Vector3 } from "three";
import { CommandError, run, runJob } from "../../core/api";
import type { Event, Step } from "../../core/contract.gen";
import { DUR, easeInOutCubic, reducedMotion } from "../../core/motion";
import { getScene, type Vec3 } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { momentOf, paceOf, seconds, shownTurns, travel } from "./pace";
import { heading, poseAt, windows } from "./path";
import { idle, type MovingPart, stepProgress } from "./progress";
import { halfHeight } from "../viewer/cameras";

export interface Collision {
  part: string; part_name: string; other: string; other_name: string; depth_mm: number; volume_mm3: number; at: Vec3; phase: number; distance_to_go_mm: number;
}
export interface StepStatus { status: "ok" | "collides" | "stale" | "unverified"; why?: string[]; collisions?: Collision[] }
export interface BomRow { item: number; name: string; quantity: number; material: string | null; mass_g: number; total_g: number; assumed: boolean; parts: string[]; size_mm: number[] }
export interface Bom { items: BomRow[]; kinds: number; pieces: number; total_kg: number; warning?: string; url?: string }

/** Descanso entre pasos al reproducir seguido: da tiempo a ver el resultado. */
const REST = 0.45;

export const useSteps = create<{
  index: number;
  phase: number;
  playing: "all" | "one" | null;
  rest: number;
  speed: number;
  pending: "ghost" | "hidden";
  follow: boolean;
  status: Record<string, StepStatus>;
  loose: { id: string; name: string }[];
  bom: Bom | null;
  busy: "propose" | "verify" | null;
  /** El ensamblado se está viendo dentro de Fabricación, al acabar de hacer las piezas. */
  hosted: boolean;
}>(() => ({ index: 0, phase: 1, playing: null, rest: 0, speed: 1, pending: "ghost", follow: true, status: {}, loose: [], bom: null, busy: null, hosted: false }));

const set = useSteps.setState, get = useSteps.getState;
const doc = () => useStore.getState().document as Doc;
export const steps = (): Step[] => (useStore.getState().document?.steps as Step[] | undefined) ?? [];
export const benchOpen = () => { const mode = useStore.getState().session?.mode; return mode === "steps" || (mode === "making" && get().hosted); };
export const currentStep = () => steps()[get().index];

/** Coloca todo como corresponde al paso y la fase actuales, y publica el progreso. */
export function draw() {
  const scene = getScene(), d = doc(), list = steps(), s = get();
  if (!scene || !d || !benchOpen()) return;
  const step = list[s.index];
  if (!step) {
    scene.clearTransientPoses();
    scene.clearTransientVisibility();
    stepProgress.setState(idle);
    return;
  }
  const later = new Set(list.slice(s.index + 1).flatMap((x) => x.parts));
  for (const x of list.slice(0, s.index + 1)) for (const p of x.parts) later.delete(p);
  const moving: MovingPart[] = [], waiting = new Set<string>();
  const names = step.parts.map((id) => d.parts[id]?.name ?? ""), pace = paceOf(step, names), turns = pace && step.turns ? shownTurns(pace.work, step.turns) : step.turns ?? 0, shown = { ...step, turns };
  const live = new Map(windows(step).map(([id, from, to]) => [id, (s.phase - from) / (to - from)]));
  for (const part of Object.values(d.parts)) {
    const own = live.get(part.id);
    if (own === undefined || !d.geometries[part.geometry]) { scene.setTransientPose(part.id, part.home!); continue; }
    const u = Math.min(Math.max(own, 0), 1);
    // Al enroscar el ritmo lo marca la rosca; lo demás arranca y frena con suavidad.
    const phase = pace ? travel(pace, u) : u, at = poseAt(d, shown, part.id, pace || step.turns ? phase : easeInOutCubic(u));
    scene.setTransientPose(part.id, at.pose);
    if (own < 0) waiting.add(part.id);
    else if (own <= 1) moving.push({ part: part.id, phase, time: u, pose: at.pose, home: part.home!, turnLeft: at.turn, turning: at.turning });
  }
  for (const id of Object.keys(d.parts)) scene.setTransientVisibility(id, !later.has(id) && !waiting.has(id) ? null : s.pending === "ghost" ? "pending" : "hidden");
  stepProgress.setState({
    active: true, playing: s.playing !== null && s.rest <= 0, step: step.id, index: s.index, count: list.length, phase: s.phase, duration: seconds(step), speed: s.speed,
    action: step.action ?? "place", gesture: step.gesture ?? "none", parts: step.parts, moving, turns, heading: heading(step).toArray(),
  });
}

/** Encuadra el paso desde donde ya mira el usuario: la pieza, su recorrido y lo bastante de alrededor para situarse. */
function follow(step: Step) {
  const scene = getScene(), d = doc();
  if (!scene || !get().follow) return;
  const lo = new Vector3(Infinity, Infinity, Infinity), hi = lo.clone().negate(), all = [lo.clone(), hi.clone()] as const;
  const grow = (id: string, position: readonly number[], quat: readonly number[], a: Vector3, b: Vector3) => {
    const g = d.geometries[d.parts[id]?.geometry ?? ""];
    if (!g) return;
    const m = new Matrix4().compose(new Vector3(...(position as Vec3)), new Quaternion(...(quat as [number, number, number, number])), new Vector3(1, 1, 1));
    for (let i = 0; i < 8; i++) {
      const v = new Vector3(i & 1 ? g.bbox_max[0] : g.bbox_min[0], i & 2 ? g.bbox_max[1] : g.bbox_min[1], i & 4 ? g.bbox_max[2] : g.bbox_min[2]).applyMatrix4(m);
      a.min(v); b.max(v);
    }
  };
  for (const id of step.parts) for (const u of [0, 1]) {
    if (!d.parts[id]) continue;
    const { pose } = poseAt(d, step, id, u);
    grow(id, pose.position!, pose.quat!, lo, hi);
  }
  for (const p of Object.values(d.parts)) grow(p.id, p.home!.position!, p.home!.quat!, all[0], all[1]);
  if (!Number.isFinite(lo.x)) return;
  const radius = Math.max(lo.distanceTo(hi) / 2, all[0].distanceTo(all[1]) * 0.27), now = scene.camera();
  const target = lo.clone().add(hi).multiplyScalar(0.5), dir = new Vector3(...(now.position as Vec3)).sub(new Vector3(...(now.target as Vec3))).normalize();
  // Lo que entra por detrás o por debajo no se vería: la vista pasa a ese lado.
  const from = step.path?.[0]?.position as Vec3 | undefined;
  if (from) {
    const k = from.reduce((best, v, i) => (Math.abs(v) > Math.abs(from[best]!) ? i : best), 0), side = dir.getComponent(k);
    if (Math.abs(from[k]!) > 1e-6 && side * from[k]! < 0.2 * Math.abs(from[k]!)) dir.setComponent(k, Math.sign(from[k]!) * Math.max(Math.abs(side), 0.5)).normalize();
  }
  // La tarjeta tapa la esquina de arriba a la izquierda: el centro se corre un poco hacia el lado libre.
  const { clientWidth: w, clientHeight: h } = scene.three.canvas, card = w > 560 ? 150 : 0, half = Math.atan(halfHeight(now.fov ?? 35, w / Math.max(h, 1)));
  const distance = (radius * 1.12) / Math.sin(Math.min(half, Math.atan(Math.tan(half) * Math.max((w - card) / Math.max(h, 1), 0.1))));
  const right = dir.clone().cross(new Vector3(0, 0, 1)).normalize().negate();
  target.addScaledVector(right, (-card * distance * Math.tan(half)) / Math.max(h, 1));
  void scene.flyTo({ target: target.toArray(), position: target.addScaledVector(dir, distance).toArray() }, DUR.camera * 1.35);
}

/** Momento del reproductor en el que una pieza está donde se midió algo, por ejemplo un choque. `u`: 0–1 de su recorrido. */
export function momentFor(step: Step, u: number): number {
  const d = doc(), pace = paceOf(step, step.parts.map((id) => d?.parts[id]?.name ?? ""));
  if (pace) return momentOf(pace, u);
  return step.turns ? u : u < 0.5 ? Math.cbrt(u / 4) : 1 - Math.cbrt((1 - u) * 2) / 2;
}

/** Va a un paso. Sin fase, lo enseña desde el principio. */
export function goTo(index: number, phase = 0, playing: "all" | "one" | null = null) {
  const list = steps();
  if (!list.length) return;
  // Con «reducir movimiento», cambiar de paso lo enseña ya colocado; solo se anima si se pulsa Reproducir.
  if (playing === "one" && reducedMotion()) { phase = 1; playing = null; }
  const at = Math.min(Math.max(index, 0), list.length - 1), moved = at !== get().index || !stepProgress.getState().active;
  set({ index: at, phase, playing, rest: 0 });
  draw();
  if (moved || playing) follow(list[at]!);
}

export const pause = () => { set({ playing: null, rest: 0 }); draw(); };

export function togglePlay() {
  const s = get(), last = steps().length - 1;
  if (s.playing) pause();
  else if (s.phase < 1) { set({ playing: "all" }); draw(); }
  else goTo(s.index >= last ? 0 : s.index + 1, 0, "all");
}

export const next = () => { const s = get(); if (s.phase < 1 && !s.playing) goTo(s.index, s.phase, "one"); else if (s.index < steps().length - 1) goTo(s.index + 1, 0, "one"); else goTo(s.index, 1); };
/** Como en un reproductor: primero vuelve al inicio del paso; si ya está ahí, al anterior. */
export const previous = () => { const s = get(); if (s.phase > 0.15 || s.index === 0) goTo(s.index, 0); else goTo(s.index - 1, 0); };

export function tick(dt: number) {
  const s = get(), list = steps(), step = list[s.index];
  if (!s.playing || !step) return;
  if (s.phase >= 1) {
    if (s.playing === "one" || s.index >= list.length - 1) { pause(); return; }
    if (s.rest < REST) { set({ rest: s.rest + dt * s.speed }); return; }
    goTo(s.index + 1, 0, "all");
    return;
  }
  set({ phase: Math.min(1, s.phase + (dt * s.speed) / seconds(step)) });
  draw();
}

// --- Datos del servidor -------------------------------------------------------------------------

export async function refresh() {
  const r = await run<{ steps: ({ id: string } & StepStatus)[]; parts_without_step: { id: string; name: string }[] }>("steps.list", {}, { quiet: true });
  if (r) set({ status: Object.fromEntries(r.steps.map((s) => [s.id, s])), loose: r.parts_without_step });
}

export async function refreshBom() {
  const bom = Object.keys(doc()?.parts ?? {}).length ? await run<Bom>("steps.bom", {}, { quiet: true }) : undefined;
  set({ bom: bom ?? null });
}

export async function verify() {
  set({ busy: "verify" });
  try {
    const r = await runJob<{ checked: number; ok: number; colliding: { index: number; title: string; collisions: Collision[] }[] }>("steps.verify");
    await refresh();
    return r;
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  } finally {
    set({ busy: null });
  }
  return undefined;
}

export async function propose() {
  set({ busy: "propose", playing: null });
  try {
    await runJob("steps.propose");
    if (benchOpen()) goTo(0, 0);
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
    return;
  } finally {
    set({ busy: null });
  }
  await verify();
}

export function onStepsEvent(e: Event) {
  if (e.type === "project.opened") {
    set({ index: 0, phase: 1, playing: null, rest: 0, status: {}, loose: [], bom: null });
    if (benchOpen()) requestAnimationFrame(() => { goTo(0, steps().length ? 0 : 1); void refresh(); void refreshBom(); });
  } else if (e.type === "steps.verified") {
    if (benchOpen()) void refresh();
  } else if (e.type === "steps.show") {
    const { step, play, all } = e.data as { step: string; play: boolean; all: boolean };
    setTimeout(() => {
      const i = steps().findIndex((s) => s.id === step);
      if (i >= 0) goTo(i, play ? 0 : 1, play ? (all ? "all" : "one") : null);
    }, 60);
  }
}

export function leave() {
  set({ playing: null, rest: 0 });
  stepProgress.setState(idle);
  const scene = getScene();
  scene?.clearTransientPoses();
  scene?.clearTransientVisibility();
}
