/** Retoque que se prepara: el servidor calcula cómo quedaría sin cambiar nada, se enseña, y solo entonces se aplica. */
import { create } from "zustand";
import { call, CommandError, run } from "../../core/api";
import type { FaceRef } from "../../core/contract.gen";
import { getScene, type SceneApi, type Vec3 } from "../../core/scene";
import { type Store, useStore } from "../../core/store";

export interface Step { face: string; diameter?: number; cone?: [number, number]; depth: number }
export interface Hole { face: string; diameter: number; depth: number; through: boolean; steps: Step[] }
export interface Look { geometry_before: string; geometry_after: string; new_faces: string[]; gone_faces: string[] }
export interface Result extends Look { change: string; size_before: Vec3; size_after: Vec3; volume_before_mm3: number; volume_after_mm3: number; warnings: string[]; equal_parts?: string[] }
export interface Draft { command: string; params: { part: string } & Record<string, unknown> }
export interface Entry { n: number; op: string; text: string; before: string; new_faces?: string[]; gone_faces?: string[] }
interface Note { base: { id: string }; log: Entry[]; pending?: boolean }

export const useRetouch = create<{
  draft: Draft | null; result: Result | null; error: { message: string; hint?: string | null } | null; working: boolean;
  /** Aplicarlo también a las piezas idénticas. */ equal: boolean;
  /** Se mira cómo era: antes del cambio que se prepara o del último hecho. */ before: boolean;
  /** Último cambio de la IA, marcado unos segundos. */ flash: { part: string; entry: Entry } | null;
  /** Corte que se prepara: por qué eje y a qué altura de la pieza (0 a 1). */ cut: { axis: 0 | 1 | 2; at: number } | null;
}>(() => ({ draft: null, result: null, error: null, working: false, equal: false, before: false, flash: null, cut: null }));

/** Lo que se retoca: una sola pieza, con sus caras elegidas. */
export function subject(s: Store): { part: string; faces: FaceRef[] } | null {
  const sel = s.session?.selection, doc = s.document;
  if (!sel || !doc) return null;
  const ids = new Set([...sel.parts, ...sel.faces.map((f) => f.part)]), part = ids.size === 1 ? [...ids][0]! : "";
  return doc.parts[part] ? { part, faces: sel.faces } : null;
}
type Doc = Store["document"];
export const noteOf = (doc: Doc, part: string) => (doc?.ext?.retouch as { parts?: Record<string, Note> } | undefined)?.parts?.[part];
/** Piezas con retoques anotados. */
export const retouched = (doc: Doc) => Object.keys((doc?.ext?.retouch as { parts?: Record<string, Note> } | undefined)?.parts ?? {}).filter((k) => doc!.parts[k]);
/** En la vista sencilla la IA retoca y la persona mira qué cambió: el panel sale solo si hay algo que contar de lo que está elegido. */
export function hasList(s: Store): boolean {
  const it = subject(s);
  return it ? !!noteOf(s.document, it.part) : retouched(s.document).length > 0;
}

let timer = 0, turn = 0, mine = false;
export function drop() {
  clearTimeout(timer);
  turn++;
  useRetouch.setState({ draft: null, result: null, error: null, working: false, before: false, cut: null });
}
/** Calcula cómo quedaría, un instante después de la última cifra. */
export function prepare(draft: Draft) {
  clearTimeout(timer);
  const now = ++turn;
  useRetouch.setState({ draft, error: null, working: true, before: false, cut: null });
  timer = window.setTimeout(async () => {
    try {
      const r = await call<Result>(draft.command, { ...draft.params, preview: true }, { quiet: true });
      if (now === turn) useRetouch.setState({ result: r.result, working: false });
    } catch (e) {
      if (!(e instanceof CommandError)) throw e;
      if (now === turn) useRetouch.setState({ result: null, working: false, error: e.error });
    }
  }, 160);
}
async function commit(name: string, params: object) {
  mine = true;
  useRetouch.setState({ working: true });
  const done = await run(name, params);
  mine = false;
  if (done) drop(); else useRetouch.setState({ working: false });
}
export function apply() {
  const { draft, equal, result } = useRetouch.getState();
  if (draft && result) void commit(draft.command, { ...draft.params, equal: equal && !!result.equal_parts });
}
export const applySplit = (params: object) => commit("shape.split", params);

/** Cambios nuevos en la lista, para marcar en la escena lo que acaba de hacer la IA. */
export function fresh(old: Doc, now: Doc): { part: string; entry: Entry } | null {
  if (!old || !now || old === now) return null;
  for (const part of Object.keys(now.parts)) {
    const a = noteOf(old, part)?.log.length ?? 0, log = noteOf(now, part)?.log;
    if (old.parts[part] && log && log.length === a + 1) return { part, entry: log.at(-1)! };
  }
  return null;
}
export function watch() {
  let off = 0;
  const stop = useStore.subscribe((s, old) => {
    if (s.document === old.document) return;
    const found = mine ? null : fresh(old.document, s.document);
    clearTimeout(off);
    useRetouch.setState({ flash: found, before: false });
    if (found) off = window.setTimeout(() => useRetouch.setState({ flash: null }), 6000);
  });
  return () => { clearTimeout(off); stop(); };
}

/** Último punto pulsado en la escena: ahí se propone el agujero. */
let last: { part: string; face: string | null; point: Vec3 } | null = null;
export function listen(scene: SceneApi) {
  const el = scene.three.canvas, up = (e: PointerEvent) => { const hit = scene.pick(e.clientX, e.clientY); if (hit) last = hit; };
  el.addEventListener("pointerup", up, true);
  return () => el.removeEventListener("pointerup", up, true);
}
export const spot = (part: string, face: string): Vec3 => (last?.part === part && last.face === face ? last.point : getScene()?.anchor(part, face)) ?? [0, 0, 0];
