/** Ajustes: condiciones de impresión, recomendaciones, probetas y comparación con las piezas reales. */
import { create } from "zustand";
import { CommandError, run, runJob } from "../../core/api";
import type { Event, FaceRef } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { getScene, type Vec3 } from "../../core/scene";
import { useStore } from "../../core/store";
import { include, included, usePrint } from "../print/state";

export const KINDS = ["press", "snap", "turn", "slide"] as const;
export type Kind = (typeof KINDS)[number];
export type Basis = "measured" | "measured_other_layer" | "suggested";
export interface Advice { kind: Kind; clearance: number; basis: Basis; source: string; url: string | null; measure: string | null }
export interface Coupon { id: string; kind: Kind; size: number; values: number[]; parts: string[]; printer: string; material: string; layer_height: number; worked: number | null; how_to_test: string; lost: boolean }
export interface Fit {
  a: string; b: string; a_name: string; b_name: string; kind: Kind; shape: "round" | "flat"; diameter: number | null; hole: number | null; today: number; recommended: number; basis: Basis;
  verdict: "tight" | "matches" | "loose"; change: { hole?: number; shaft?: number; move_apart?: number } | null; point: Vec3; faces: FaceRef[]; not_printed: string[];
}
export interface Conditions { printer: string; material: string; layer_height: number }

const KEY = "agent3d.fits";
const base = { printer: "", material: "pla", layer_height: 0.2 };
const saved = (): Conditions => { try { return { ...base, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") }; } catch { return base; } };

export const useFits = create<{ kind: Kind; conditions: Conditions; size: number; advice: Advice[]; coupons: Coupon[]; checked: { rows: Fit[]; empty: { reason: string }[]; key: string } | null; busy: boolean }>(() => ({
  kind: "turn", conditions: saved(), size: 8, advice: [], coupons: [], checked: null, busy: false,
}));
const set = useFits.setState, get = useFits.getState;
export const keyOf = (c: Conditions) => `${c.printer}|${c.material}|${c.layer_height}`;

/** Si ya se eligió impresora para laminar, es la misma: no se pregunta dos veces. */
export const conditionsNow = (): Conditions => { const c = get().conditions; return { ...c, printer: c.printer || usePrint.getState().setup.printer }; };

export function setConditions(p: Partial<Conditions>) {
  set((s) => ({ conditions: { ...s.conditions, ...p } }));
  try { localStorage.setItem(KEY, JSON.stringify(get().conditions)); } catch { /* preferencia de la sesión */ }
  void refresh();
}

let last = 0;
export async function refresh() {
  const turn = ++last;
  const [r, l] = await Promise.all([run<{ fits: Advice[] }>("fits.recommend", conditionsNow(), { quiet: true }), run<{ coupons: Coupon[] }>("fits.list", {}, { quiet: true })]);
  if (turn === last && r && l) set({ advice: r.fits, coupons: l.coupons });
}

/** Encuadra la probeta cuando ya está colocada en la cama; antes solo existe en su sitio del proyecto. */
export function focusOnBed(parts: string[], { after = null as unknown, above = true } = {}) {
  const placed = () => { const l = usePrint.getState().layout; return l !== null && l !== after && parts.every((id) => l.poses[id]); };
  const go = () => requestAnimationFrame(() => requestAnimationFrame(async () => {
    const scene = getScene();
    if (!above || !scene) return void scene?.fit(parts);
    // Casi desde arriba: las piezas vecinas no la tapan y se leen los puntos.
    await scene.fit(parts, 0);
    const { target, position } = scene.camera(), far = Math.hypot(...target.map((v, i) => v - position[i]!));
    await scene.flyTo({ target, position: [target[0], target[1] - far * 0.35, target[2] + far * 0.94] });
  }));
  if (placed()) return go();
  const stop = usePrint.subscribe(() => { if (placed()) { done(); go(); } });
  const timeout = window.setTimeout(() => done(), 8000);
  const done = () => { stop(); clearTimeout(timeout); };
}

export async function onlyCoupon(parts: string[]) {
  const before = usePrint.getState().layout, same = included().join() === parts.join();
  if (!(await include(parts, "only"))) return;
  // Hay que esperar al reparto nuevo, salvo que ya estuvieran solas.
  focusOnBed(parts, { after: same ? null : before });
}

/** Enseña el par en la cama y devuelve a ella las piezas que se hubieran apartado. */
export async function showPair(parts: string[]) {
  const { layout } = usePrint.getState(), now = included(), back = parts.some((id) => !now.includes(id));
  if (back && !(await include(parts, "add"))) return;
  focusOnBed(parts, { after: back ? layout : null, above: false });
}

export async function createCoupon() {
  const { kind, size } = get();
  const c = await run<Coupon>("fits.create_coupon", { kind, size, ...conditionsNow() });
  if (c) focusOnBed(c.parts);
  await refresh();
}

export async function record(coupon: Coupon, hole: number) {
  const { printer } = conditionsNow();
  const r = await run<{ clearance: number; warning: string | null }>("fits.record", { coupon: coupon.id, hole, printer: coupon.printer || printer });
  if (r) useStore.getState().toast({ kind: r.warning ? "info" : "ok", message: t("fits.saved", { v: String(r.clearance).replace(".", ",") }), hint: r.warning ?? undefined });
  await refresh();
}

export async function compare(parts: string[]) {
  const conditions = conditionsNow();
  set({ busy: true });
  try {
    const r = await runJob<{ fits: Fit[]; without_fit: { reason: string }[] }>("fits.check", { parts, kind: parts.length ? get().kind : null, ...conditions });
    set({ checked: { rows: r.fits, empty: r.without_fit, key: keyOf(conditions) } });
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  } finally {
    set({ busy: false });
  }
}

let timer = 0;
export function onFitsEvent(e: Event) {
  if (e.type === "project.opened") set({ coupons: [], checked: null });
  if ((e.type === "document.patch" || e.type === "project.opened") && useStore.getState().session?.mode === "produce") { clearTimeout(timer); timer = window.setTimeout(() => void refresh(), 60); }
}
