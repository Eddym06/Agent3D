/** Separar las piezas y armarlas paso a paso. Las cuentas son las mismas que usa Agent3D en el ordenador. */
import type { Cable, Step } from "../core/contract.gen";
import { easeInOutCubic } from "../core/motion";
import type { JointInfo } from "./move";
import type { Doc } from "../core/store";
import { poseAt, seconds, windows } from "../plugins/steps/path";
import { shownShare } from "../plugins/cables/share";
import type { Catalog, Circuit } from "../plugins/electronics/types";
import { explodeOffsets, homeBox, type Offset, stagger } from "../plugins/viewer/explode";

type V3 = [number, number, number];
type Q4 = [number, number, number, number];
export interface PartInfo { id: string; name: string; geometry: string; home: { position: V3; quat: Q4 }; material: string | null; mass_g: number | null; supply: string | null }
export interface Plan { parts: Record<string, PartInfo>; steps: Step[]; joints: Record<string, JointInfo>; cables: Cable[]; circuit: Circuit | null; catalog: Catalog; doc: Doc; offsets: Map<string, Offset>; /** Punto más bajo de cada pieza montada, mm. */ low: Map<string, number>; floor: number }
export interface Shown { at: Map<string, { position: V3; quat: Q4 }>; hidden: Set<string>; /** m que sube todo para no hundirse en la mesa. */ lift: number; /** Cuánto se ve de cada cable; sin él, enteros. */ cables?: Map<string, number> }

export function makePlan(raw: { parts: Record<string, PartInfo>; steps: Step[]; joints?: Record<string, JointInfo>; cables?: Cable[]; circuit?: Circuit; catalog?: Catalog }): Plan {
  const doc = raw as unknown as Doc, low = new Map(Object.keys(raw.parts).map((id) => [id, homeBox(doc, id).min[2]]));
  return { parts: raw.parts, joints: raw.joints ?? {}, cables: raw.cables ?? [], circuit: raw.circuit ?? null, catalog: raw.catalog ?? {}, steps: raw.steps.filter((s) => s.parts.length || s.cables?.length), doc, offsets: explodeOffsets(doc), low, floor: Math.min(...low.values()) };
}

/** `amount`: 0 = montado, 1 = separado del todo. */
export function apart(plan: Plan, amount: number): Shown {
  const at: Shown["at"] = new Map();
  let low = plan.floor;
  for (const p of Object.values(plan.parts)) {
    const o = plan.offsets.get(p.id), k = o ? stagger(amount, o.turn) : 0, d = o?.offset ?? [0, 0, 0];
    at.set(p.id, { position: p.home.position.map((x, i) => x + d[i]! * k) as V3, quat: p.home.quat });
    low = Math.min(low, plan.low.get(p.id)! + d[2] * k);
  }
  return { at, hidden: new Set(), lift: (plan.floor - low) / 1000 };
}

/** El paso `index` a medio hacer (`phase` de 0 a 1): lo que aún no toca no se ve. */
export function during(plan: Plan, index: number, phase: number): Shown {
  const step = plan.steps[index]!, at: Shown["at"] = new Map(), hidden = new Set(plan.steps.slice(index + 1).flatMap((s) => s.parts));
  for (const s of plan.steps.slice(0, index + 1)) for (const id of s.parts) hidden.delete(id);
  for (const p of Object.values(plan.parts)) at.set(p.id, p.home);
  for (const [id, from, to] of windows(step)) {
    const u = (phase - from) / (to - from);
    if (u < 0) hidden.add(id);
    else at.set(id, poseAt(plan.doc, step, id, step.turns ? Math.min(u, 1) : easeInOutCubic(Math.min(u, 1))).pose as { position: V3; quat: Q4 });
  }
  const doc = { parts: plan.doc.parts, steps: plan.steps };
  return { at, hidden, lift: 0, cables: new Map(plan.cables.map((c) => [c.id, shownShare(c, doc, "assemble", { index, phase })])) };
}
export { seconds };
