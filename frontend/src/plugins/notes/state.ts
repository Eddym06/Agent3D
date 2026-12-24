/** Notas: borrador en curso, nota abierta y qué se ha movido desde que se escribieron. */
import { create } from "zustand";
import { run } from "../../core/api";
import type { Anchor, Annotation, Camera, Event, SavedView, Stroke } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { setTool } from "../assembly/state";
import { setActive } from "../measure/state";
import { sameCamera } from "../viewer/cameras";
import { useViewer } from "../viewer/state";

export interface Draft { /** Nota a la que se añade dibujo; null = nota nueva. */ note: string | null; anchor: Anchor | null; strokes: Stroke[]; mode: "point" | "draw" | "auto"; text: string; /** Pedido a la IA, no una nota. */ request?: boolean }
export interface Since { known: boolean; moved: { part: string; name: string }[]; gone: { part: string; name: string }[] }
type Look = Pick<SavedView, "section" | "explode">;

export const useNotes = create<{
  draft: Draft | null; saving: boolean; open: string | null; showResolved: boolean; since: Record<string, Since>;
  /** Corte y separación que había antes de volver a la vista de una nota. */
  before: Look | null; /** Imagen ampliada. */ picture: string | null;
}>(() => ({ draft: null, saving: false, open: null, showResolved: false, since: {}, before: null, picture: null }));

const set = useNotes.setState, get = useNotes.getState;
const doc = () => useStore.getState().document as Doc | null;
export const noteOf = (id: string | null) => (id ? (doc()?.annotations[id] as Annotation | undefined) : undefined);
export const INK = "#2f78d4";

/** ¿Se mira desde donde se escribió la nota? Entonces el dibujo encaja con la escena. */
export const atView = (n: Annotation | undefined, camera?: Camera) => !!n?.view?.camera && !!camera && sameCamera({ ...n.view.camera, up: [0, 0, 1] } as Camera, camera);

// --- Escribir -----------------------------------------------------------------------------------

const probe = {
  move: (x: number, y: number) => getScene()?.pick(x, y) != null,
  leave: () => undefined,
  click: (x: number, y: number) => pointAt(x, y),
};

export function pointAt(x: number, y: number) {
  const scene = getScene(), hit = scene?.pick(x, y), { draft } = get();
  if (!scene || !hit || !draft) return;
  const local = scene.partObject(hit.part)!.worldToLocal(scene.partObject(hit.part)!.position.clone().fromArray(hit.point));
  set({ draft: { ...draft, anchor: { part: hit.part, face: hit.face, point: local.toArray().map((v) => Math.round(v * 1e3) / 1e3) as [number, number, number] } } });
}

export function startNote(mode: Draft["mode"] = "point", request = false) {
  if (get().draft) return;
  const s = useStore.getState().session, face = s?.selection.faces[0], part = face?.part ?? s?.selection.parts[0];
  setTool("none");
  setActive(false);
  closeNote();
  useViewer.setState({ probe });
  set({ draft: { note: null, anchor: part ? { part, face: face?.face ?? null, point: null } : null, strokes: [], mode, text: "", request } });
}

/** Contestar dibujando sobre la misma vista. */
export async function drawOn(id: string) {
  await openNote(id);
  setTool("none");
  setActive(false);
  useViewer.setState({ probe });
  set({ draft: { note: id, anchor: null, strokes: [], mode: "draw", text: "", request: false } });
}

export const patchDraft = (p: Partial<Draft>) => set((s) => ({ draft: s.draft && { ...s.draft, ...p } }));
export function cancelNote() {
  if (useViewer.getState().probe === probe) useViewer.setState({ probe: null });
  set({ draft: null, saving: false });
}
export const canSave = (d: Draft | null) => !!d && (d.strokes.length > 0 || (!d.note && d.text.trim().length > 0));

async function capture(aspect: number): Promise<string | null> {
  const scene = getScene();
  if (!scene) return null;
  try {
    const blob = await scene.capture({ height: 900, width: Math.min(Math.max(Math.round(900 * aspect), 320), 2400) });
    const r = await fetch("/api/x/notes/captures", { method: "POST", body: blob });
    return r.ok ? ((await r.json()) as { id: string }).id : null;
  } catch (e) {
    console.error("No se pudo guardar la imagen de la nota", e);
    return null;
  }
}

export async function saveNote() {
  const { draft, saving } = get(), scene = getScene(), s = useStore.getState().session, d = doc();
  if (!draft || saving || !canSave(draft) || !scene || !s || !d) return;
  set({ saving: true });
  let id = draft.note;
  if (id) {
    if (!await run("annotations.draw", { note: id, strokes: draft.strokes })) id = null;
  } else {
    const { clientWidth: w, clientHeight: h } = scene.three.canvas, aspect = w / Math.max(h, 1);
    const view: SavedView = { camera: scene.camera(), aspect, section: s.section, explode: s.explode, hidden: Object.values(d.parts).filter((p) => !p.visible).map((p) => p.id), capture: null };
    const image = draft.strokes.length ? await capture(aspect) : null;
    id = (await run<Annotation>("annotations.add", { text: draft.text, ...(draft.anchor && { anchor: draft.anchor }), view, strokes: draft.strokes, request: draft.request, ...(image && { capture: image }) }))?.id ?? null;
  }
  set({ saving: false });
  if (!id) return;
  cancelNote();
  if (draft.request) useStore.getState().toast({ kind: "info", message: t("notes.sent") });
  else set({ open: id });
}

export interface Suggestion { title: string; why: string; ask: string }
/** Lo que la IA propone probar y aún no se ha pedido. */
export function suggestions(): Suggestion[] {
  const d = doc(), all = (d?.ext?.notes as { suggestions?: Suggestion[] } | undefined)?.suggestions ?? [];
  const asked = new Set(Object.values(d?.annotations ?? {}).filter((n) => (n as Annotation).request && !(n as Annotation).resolved).map((n) => (n as Annotation).text));
  return all.filter((s) => !asked.has(s.ask));
}

export async function ask(text: string) {
  if (await run("annotations.add", { text, request: true })) useStore.getState().toast({ kind: "info", message: t("notes.sent") });
}

// --- Leer ---------------------------------------------------------------------------------------

function veil(hidden: string[]) {
  const scene = getScene();
  if (!scene || useStore.getState().session?.mode === "steps") return;
  scene.clearTransientVisibility();
  for (const p of hidden) if (doc()?.parts[p]) scene.setTransientVisibility(p, "hidden");
}

/** Abre una nota y vuelve a la vista desde la que se escribió. */
export async function openNote(id: string) {
  const n = noteOf(id), s = useStore.getState().session;
  if (!n || !s) return;
  if (n.view) {
    if (!get().before) set({ before: { section: s.section, explode: s.explode } });
    await run("annotations.show", { note: id });
  } else {
    set({ open: id });
    if (n.anchor?.part) void getScene()?.fit([n.anchor.part]);
  }
}

export function closeNote() {
  const { open, before } = get(), n = noteOf(open), s = useStore.getState().session;
  if (!open) return;
  if (n?.view?.hidden?.length) veil([]);
  // Se deja la vista como estaba, salvo que la persona la haya cambiado mientras tanto.
  if (before && n?.view && s && JSON.stringify([s.section, s.explode]) === JSON.stringify([n.view.section, n.view.explode])) {
    useStore.getState().patchSession(before);
    void run("view.set", before);
  }
  set({ open: null, before: null });
}

export async function refresh() {
  if (!Object.keys(doc()?.annotations ?? {}).length) { set({ since: {} }); return; }
  const r = await run<{ notes: { id: string; since: Since }[] }>("annotations.list", {}, { quiet: true });
  if (r) set({ since: Object.fromEntries(r.notes.map((n) => [n.id, n.since])) });
}

let timer = 0;
const later = () => { clearTimeout(timer); timer = window.setTimeout(() => void refresh(), 80); };

export function onNotesEvent(e: Event) {
  if (e.type === "hello") later();
  else if (e.type === "project.opened") { cancelNote(); set({ open: null, before: null, picture: null, since: {} }); later(); }
  else if (e.type === "notes.show") {
    const id = (e.data as { note: string }).note;
    const view = noteOf(id)?.view;
    set({ open: id });
    veil(view?.hidden ?? []);
    // La vista puede ser la última que envió esta ventana, y el visor no obedece a su propio eco: se vuela aquí.
    if (view?.camera) void getScene()?.flyTo(view.camera);
  }
}

/** La respuesta a un pedido se dice en voz alta: al cerrarse, deja de estar a la vista. */
function answers(now: Record<string, Annotation>, then: Record<string, Annotation>) {
  for (const n of Object.values(now)) {
    if (n.request && n.resolved && n.reply && then[n.id] && !then[n.id]!.resolved) useStore.getState().toast({ kind: "info", message: t("notes.answer", { what: n.reply }) });
  }
}

useStore.subscribe((s, p) => {
  if (s.document?.id !== p.document?.id) return;
  if (s.document && p.document && s.document.annotations !== p.document.annotations) answers(s.document.annotations as Record<string, Annotation>, p.document.annotations as Record<string, Annotation>);
  if (s.document?.parts !== p.document?.parts || s.document?.annotations !== p.document?.annotations) {
    later();
    const { open } = get();
    if (open && !s.document?.annotations[open]) set({ open: null });
  }
});

/** «Se movió «Base» desde esta nota», o null si todo sigue igual. */
export function sinceText(x: Since | undefined): string | null {
  if (!x?.known || (!x.moved.length && !x.gone.length)) return null;
  const say = (key: string, list: { name: string }[]) => (list.length ? t(key, { n: list.length, name: list[0]!.name, more: list.length - 1 }) : "");
  return [say("notes.moved", x.moved), say("notes.gone", x.gone)].filter(Boolean).join(" ");
}
