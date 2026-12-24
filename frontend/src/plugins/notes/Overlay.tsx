/** Sobre el visor: chinchetas, dibujo de la nota abierta y tarjeta para escribir. */
import { ArrowCounterClockwise, ArrowUUpLeft, CursorClick, PencilSimple, X } from "@phosphor-icons/react";
import { AnimatePresence, motion } from "motion/react";
import { type PointerEvent as ReactPointerEvent, useEffect, useRef, useState } from "react";
import type { Annotation, Stroke } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { getScene, type Vec3 } from "../../core/scene";
import { useStore } from "../../core/store";
import { Button, Dialog, IconButton, Segmented } from "../../ui";
import { curves, type Point, simplify, toView } from "./ink";
import { atView, canSave, cancelNote, closeNote, INK, openNote, patchDraft, pointAt, saveNote, useNotes } from "./state";
import "./notes.css";

function pinPoint(n: Pick<Annotation, "anchor">): Vec3 | null {
  const scene = getScene(), a = n.anchor!;
  if (!a.part) return (a.point as Vec3 | null | undefined) ?? null;
  const object = scene?.partObject(a.part);
  if (!object?.visible) return null;
  if (!a.point) return scene!.anchor(a.part, a.face);
  return object.localToWorld(object.position.clone().fromArray(a.point)).toArray();
}

/** Llama en cada fotograma mientras haya algo que seguir, sin obligar a la escena a dibujarse. */
function useFrame(on: boolean, fn: () => void) {
  const last = useRef(fn);
  last.current = fn;
  useEffect(() => {
    if (!on) return;
    let raf = 0;
    const loop = () => { last.current(); raf = requestAnimationFrame(loop); };
    loop();
    return () => cancelAnimationFrame(raf);
  }, [on]);
}

function put(el: HTMLElement | undefined | null, at: Vec3 | null) {
  if (!el) return;
  const p = at && getScene()?.project(at), next = p?.visible ? `translate(${p.x.toFixed(1)}px, ${p.y.toFixed(1)}px)` : "";
  if (p) el.dataset.side = p.x > el.parentElement!.clientWidth - 290 ? "left" : "right";
  if (el.dataset.at !== next) { el.dataset.at = next; el.style.transform = next; el.style.visibility = next ? "visible" : "hidden"; }
}

function Pins() {
  const notes = useStore((s) => s.document?.annotations) as Record<string, Annotation> | undefined;
  const { showResolved, open, draft } = useNotes();
  const refs = useRef(new Map<string, HTMLElement>()), ghost = useRef<HTMLDivElement>(null);
  const all = Object.values(notes ?? {}), visible = all.filter((n) => showResolved || !n.resolved);
  useFrame(visible.length > 0 || !!draft?.anchor, () => {
    for (const n of visible) put(refs.current.get(n.id), pinPoint(n));
    put(ghost.current, draft?.anchor ? pinPoint({ anchor: draft.anchor }) : null);
  });
  return (
    <div className="notes-area">
      <AnimatePresence>
        {visible.map((n, i) => (n.anchor?.part || n.anchor?.point) && (
          <div key={n.id} className="notes-pin" ref={(el) => { if (el) refs.current.set(n.id, el); else refs.current.delete(n.id); }}>
            <motion.button type="button" initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: "spring", stiffness: 500, damping: 28 }}
              data-author={n.author} data-resolved={n.resolved || undefined} aria-expanded={open === n.id} aria-label={t("notes.open", { text: n.text || t("notes.drawing") })}
              onClick={() => (open === n.id ? closeNote() : useNotes.setState({ open: n.id }))}>{i + 1}</motion.button>
            {open === n.id && n.text && !n.strokes?.length && !draft && <p className="notes-bubble">{n.text}</p>}
          </div>
        ))}
      </AnimatePresence>
      {draft?.anchor && <div className="notes-pin" ref={ghost}><span className="notes-ghost" /></div>}
    </div>
  );
}

const Lines = ({ strokes, aspect, w, h }: { strokes: Stroke[]; aspect: number; w: number; h: number }) => (
  <>{curves(strokes, aspect, w, h).map((c, i) => <g key={i} fill="none" strokeLinecap="round" strokeLinejoin="round">
    <path d={c.d} stroke="#fff" strokeOpacity={0.9} strokeWidth={c.width + 2.6} /><path d={c.d} stroke={c.color} strokeWidth={c.width} /></g>)}</>
);

function useSize() {
  const ref = useRef<HTMLDivElement>(null), [size, set] = useState<[number, number]>([1, 1]);
  useEffect(() => {
    const el = ref.current!, o = new ResizeObserver(() => set([el.clientWidth, el.clientHeight]));
    o.observe(el);
    return () => o.disconnect();
  }, []);
  return [ref, size] as const;
}

/** El dibujo solo se enseña desde la vista en la que se hizo: desde otra señalaría mal. */
function Drawing() {
  const { open, draft } = useNotes();
  const note = useStore((s) => (open ? s.document?.annotations[open] : undefined)) as Annotation | undefined;
  const [area, [w, h]] = useSize(), [here, setHere] = useState(false);
  const drawn = !!note?.strokes?.length && !!note.view;
  useFrame(!!note?.view, () => { const v = atView(note, getScene()?.camera()); if (v !== here) setHere(v); });
  return (
    <div ref={area} className="notes-area" data-draw={!!draft && (draft.mode !== "point" || draft.strokes.length > 0) || undefined}>
      {drawn && <svg className="notes-ink" data-on={here || undefined} width={w} height={h} role="img" aria-label={t("notes.drawing")}><Lines strokes={note.strokes!} aspect={note.view!.aspect ?? 1.6} w={w} h={h} /></svg>}
      {draft && (draft.mode !== "point" || draft.strokes.length > 0) && <Pad w={w} h={h} />}
      {note?.view && !draft && (drawn || !here) && (
        <div className="notes-top">
          {drawn && note.text && <p>{note.text}</p>}
          {!here && <Button icon={ArrowUUpLeft} onClick={() => void openNote(note.id)}>{t("notes.return")}</Button>}
        </div>
      )}
    </div>
  );
}

/** Hoja transparente sobre la escena: mientras hay trazos, la cámara no se mueve. */
function Pad({ w, h }: { w: number; h: number }) {
  const draft = useNotes((s) => s.draft)!, note = useStore((s) => (draft.note ? s.document?.annotations[draft.note] : undefined)) as Annotation | undefined;
  const live = useRef<Point[]>([]), line = useRef<SVGPathElement>(null), aspect = note?.view?.aspect ?? w / Math.max(h, 1);
  const at = (e: ReactPointerEvent): Point => { const r = e.currentTarget.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const end = (e: ReactPointerEvent) => {
    if (!live.current.length) return;
    // En «Cambiar» un toque señala y un arrastre rodea; lo rodeado también dice qué pieza es, por su centro.
    if (draft.mode === "auto") {
      const xs = live.current.map((p) => p[0]), ys = live.current.map((p) => p[1]), r = e.currentTarget.getBoundingClientRect();
      const wide = Math.max(...xs) - Math.min(...xs), tall = Math.max(...ys) - Math.min(...ys), tap = wide < 6 && tall < 6;
      if (tap || !useNotes.getState().draft?.anchor) pointAt(r.left + Math.min(...xs) + wide / 2, r.top + Math.min(...ys) + tall / 2);
      if (tap) { live.current = []; line.current?.setAttribute("d", ""); return; }
    }
    // Con otra proporción de ventana, las fracciones se refieren a la vista guardada y no al visor.
    const wide = aspect * h, points = simplify(live.current, 0.8).map(([x, y]): Point => [x - (w - wide) / 2, y]).slice(0, 2000);
    patchDraft({ strokes: [...(useNotes.getState().draft?.strokes ?? []), { points: toView(points, wide, h) as Stroke["points"], color: INK, width: 4 }] });
    live.current = [];
    line.current?.setAttribute("d", "");
  };
  return (
    <svg className="notes-pad" width={w} height={h} data-mode={draft.mode} role="application" aria-label={t("notes.pad")}
      onPointerDown={(e) => {
        if (e.button) return;
        if (draft.mode === "point") { pointAt(e.clientX, e.clientY); return; }
        e.currentTarget.setPointerCapture(e.pointerId);
        live.current = [at(e)];
      }}
      onPointerMove={(e) => {
        if (!live.current.length) return;
        const between = e.nativeEvent.getCoalescedEvents?.() ?? [], r = e.currentTarget.getBoundingClientRect();
        for (const x of between.length ? between : [e.nativeEvent]) {
          const p: Point = [x.clientX - r.left, x.clientY - r.top], q = live.current.at(-1)!;
          if (Math.hypot(p[0] - q[0], p[1] - q[1]) > 1.5) live.current.push(p);
        }
        line.current?.setAttribute("d", `M${live.current.map((p) => p.map((v) => v.toFixed(1)).join(" ")).join("L")}`);
      }}
      onPointerUp={end} onPointerCancel={end}>
      <Lines strokes={draft.strokes} aspect={aspect} w={w} h={h} />
      <path ref={line} fill="none" stroke={INK} strokeWidth={(4 * aspect * h) / 1000} strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Composer() {
  const { draft, saving } = useNotes(), parts = useStore((s) => s.document?.parts);
  if (!draft) return null;
  const about = draft.anchor?.part ? parts?.[draft.anchor.part]?.name : undefined;
  // «Otra cosa…»: un pedido que no parte de señalar nada.
  const free = draft.request && draft.mode === "point";
  const title = t(free ? "notes.other" : draft.request ? "notes.change" : draft.note ? "notes.reply" : "notes.new");
  const hint = free ? (about ? t("notes.aboutChange", { what: about }) : t("notes.otherPoint"))
    : draft.request ? (about ? t("notes.aboutChange", { what: about }) : t("notes.changeHint"))
    : draft.mode === "draw" ? t(draft.strokes.length ? "notes.drawLocked" : "notes.drawHint") : about ? t("notes.about", { what: about }) : t("notes.pointHint");
  return (
    <section className="notes-card" aria-label={title} onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); cancelNote(); } }}>
      <header><h2>{title}</h2><IconButton icon={X} label={t("ui.cancel")} keys="Esc" onClick={cancelNote} /></header>
      {!draft.note && <textarea name="note" className="ui-input" rows={3} maxLength={2000} autoFocus aria-label={t("notes.text")} placeholder={t(free ? "notes.otherPlaceholder" : draft.request ? "notes.changePlaceholder" : "notes.placeholder")} value={draft.text}
        onChange={(e) => patchDraft({ text: e.target.value })} onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey || (draft.request && !e.shiftKey))) { e.preventDefault(); void saveNote(); } }} />}
      <div className="notes-tools">
        {!draft.note && !draft.request && <Segmented label={t("notes.how")} value={draft.mode} onChange={(mode) => patchDraft({ mode })} options={[{ value: "point", label: t("notes.point"), icon: CursorClick }, { value: "draw", label: t("notes.draw"), icon: PencilSimple }]} />}
        {draft.strokes.length > 0 && <IconButton icon={ArrowCounterClockwise} label={t("notes.undoStroke")} onClick={() => patchDraft({ strokes: draft.strokes.slice(0, -1) })} />}
      </div>
      <p className="muted" role="status">{hint}</p>
      <Button variant="primary" busy={saving} disabled={!canSave(draft)} onClick={() => void saveNote()}>{t(draft.request ? "notes.send" : "notes.save")}</Button>
    </section>
  );
}

function Picture() {
  const id = useNotes((s) => s.picture), note = useStore((s) => (id ? s.document?.annotations[id] : undefined)) as Annotation | undefined;
  const close = () => useNotes.setState({ picture: null });
  return <Dialog open={!!note} onClose={close} title={t("notes.then")} actions={<Button onClick={close}>{t("ui.close")}</Button>}>
    {note && <figure className="notes-picture"><img src={imageOf(note)} alt={t("notes.imageAlt", { text: note.text || t("notes.drawing") })} />{note.text && <figcaption>{note.text}</figcaption>}</figure>}
  </Dialog>;
}
export const imageOf = (n: Annotation) => `/api/x/notes/${n.id}.png?v=${encodeURIComponent(n.view?.capture ?? "")}`;

export const Overlay = () => <><Drawing /><Pins /><Composer /><Picture /></>;
