import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import type { Annotation } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { easeInOutCubic, reducedMotion } from "../../core/motion";
import { run } from "../../core/api";
import { getScene, type Vec3 } from "../../core/scene";
import { useStore } from "../../core/store";
import { Button, Dialog } from "../../ui";
import { arrived, type Intent, useAgent } from "./state";
import "./agent.css";

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

/** Dónde debe ir el cursor: el centro de los objetivos o, si la acción no tiene, el centro bajo de la vista. */
function destination(intent: Intent, box: HTMLElement): { x: number; y: number; on: boolean } {
  const scene = getScene();
  const { clientWidth: w, clientHeight: h } = box;
  const points = intent.targets.slice(0, 12).map((p) => scene?.anchor(p)).filter((p): p is Vec3 => !!p);
  if (!scene || !points.length) return { x: w / 2, y: h - 96, on: false };
  const c = points.reduce((a, p) => [a[0] + p[0], a[1] + p[1], a[2] + p[2]] as Vec3, [0, 0, 0] as Vec3).map((v) => v / points.length) as Vec3;
  const p = scene.project(c);
  return { x: clamp(p.x, 16, w - 40), y: clamp(p.y, 16, h - 40), on: true };
}

function Cursor() {
  const intent = useAgent((s) => s.intent);
  const box = useRef<HTMLDivElement>(null);
  const el = useRef<HTMLDivElement>(null);
  const at = useRef<{ x: number; y: number } | null>(null);
  const [state, setState] = useState<"off" | "moving" | "on" | "there">("off");
  useEffect(() => {
    useAgent.setState({ present: true });
    return () => useAgent.setState({ present: false });
  }, []);
  useEffect(() => {
    if (!intent || !box.current) return;
    const area = box.current;
    const to = destination(intent, area);
    const from = at.current ?? { x: area.clientWidth + 20, y: area.clientHeight * 0.7 };
    const distance = Math.hypot(to.x - from.x, to.y - from.y);
    const ms = reducedMotion() || document.hidden ? 0 : clamp(220 + distance * 0.45, 260, 650);
    // Un arco suave, como una mano: el desvío es perpendicular al trayecto y se anula en los extremos.
    const bend = Math.min(distance * 0.12, 60);
    const nx = distance ? -(to.y - from.y) / distance : 0, ny = distance ? (to.x - from.x) / distance : 0;
    setState("moving");
    let raf = 0;
    let hide = 0;
    // Al montarse no se repite una acción que ya pasó.
    if (Date.now() - intent.at > 2000) { setState("off"); return; }
    const start = performance.now();
    const arrive = () => {
      at.current = to;
      setState(to.on ? "there" : "on");
      if (intent.wait) arrived(intent.id);
      hide = window.setTimeout(() => setState("off"), 3500);
    };
    const step = (now: number) => {
      const k = ms ? clamp((now - start) / ms, 0, 1) : 1;
      const e = easeInOutCubic(k), b = Math.sin(Math.PI * e) * bend;
      at.current = { x: from.x + (to.x - from.x) * e + nx * b, y: from.y + (to.y - from.y) * e + ny * b };
      if (el.current) el.current.style.transform = `translate(${at.current.x}px, ${at.current.y}px)`;
      if (k < 1) raf = requestAnimationFrame(step); else arrive();
    };
    if (ms) raf = requestAnimationFrame(step); else step(start);
    return () => { cancelAnimationFrame(raf); clearTimeout(hide); };
  }, [intent]);
  return (
    <div ref={box} className="agent-area" aria-hidden>
      <div ref={el} className="agent-cursor" data-state={state}>
        <span className="agent-ring" key={intent?.id} />
        <svg width="20" height="22" viewBox="0 0 20 22"><path d="M2 1.5v16.2l4.4-4.1 2.900 6.600 3-1.300-2.900-6.500h6.100z" /></svg>
        <span className="agent-label">{intent?.command === "agent.look" ? t("agent.looking") : intent?.title}</span>
      </div>
    </div>
  );
}

/** Recoloca los marcadores solo cuando la cámara o las piezas se mueven, sin forzar que la escena se dibuje. */
function Pins() {
  const notes = useStore((s) => s.document?.annotations);
  const show = useAgent((s) => s.showResolved);
  const open = useAgent((s) => s.openNote);
  const refs = useRef(new Map<string, HTMLElement>());
  const visible = Object.values(notes ?? {}).filter((n) => show || !n.resolved);
  const key = visible.map((n) => n.id).join();
  useEffect(() => {
    if (!key) return;
    let raf = 0;
    const loop = () => {
      const scene = getScene();
      if (scene) {
        for (const n of Object.values(useStore.getState().document?.annotations ?? {})) {
          const el = refs.current.get(n.id);
          if (!el) continue;
          const p = pinPoint(n);
          const s = p && scene.project(p);
          const next = s?.visible ? `translate(${s.x.toFixed(1)}px, ${s.y.toFixed(1)}px)` : "";
          if (el.dataset.at !== next) { el.dataset.at = next; el.style.transform = next; el.style.visibility = next ? "visible" : "hidden"; }
        }
      }
      raf = requestAnimationFrame(loop);
    };
    loop();
    return () => cancelAnimationFrame(raf);
  }, [key]);
  return (
    <div className="agent-area">
      <AnimatePresence>
        {visible.map((n, i) => (
          <div key={n.id} className="agent-pin" ref={(el) => { if (el) refs.current.set(n.id, el); else refs.current.delete(n.id); }}>
            <motion.button type="button" initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: "spring", stiffness: 500, damping: 28 }}
              data-author={n.author} data-resolved={n.resolved || undefined} aria-expanded={open === n.id} aria-label={t("agent.open", { text: n.text })}
              onClick={() => useAgent.setState({ openNote: open === n.id ? null : n.id })}>{i + 1}</motion.button>
            {open === n.id && <p className="agent-bubble">{n.text}</p>}
          </div>
        ))}
      </AnimatePresence>
    </div>
  );
}

function pinPoint(n: Annotation): Vec3 | null {
  const scene = getScene();
  if (!n.anchor.part) return n.anchor.point as Vec3 | null;
  const object = scene?.partObject(n.anchor.part);
  if (!object?.visible) return null;
  if (!n.anchor.point) return scene!.anchor(n.anchor.part, n.anchor.face);
  const v = object.position.clone().fromArray(n.anchor.point);
  return object.localToWorld(v).toArray();
}

function Editor() {
  const draft = useAgent((s) => s.draft);
  const name = useStore((s) => (draft?.part ? s.document?.parts[draft.part]?.name : undefined));
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const close = () => { useAgent.setState({ draft: null }); setText(""); };
  const save = async () => {
    if (!text.trim() || !draft || busy) return;
    setBusy(true);
    const note = await run<Annotation>("annotations.add", { text, anchor: draft });
    setBusy(false);
    if (note) { close(); useAgent.setState({ openNote: note.id }); }
  };
  return (
    <Dialog open={draft !== null} onClose={close} title={t("agent.noteOn", { what: name ?? "" })} actions={<>
      <Button onClick={close}>{t("ui.cancel")}</Button>
      <Button variant="primary" busy={busy} disabled={!text.trim()} onClick={() => void save()}>{t("agent.save")}</Button>
    </>}>
      <textarea className="ui-input" rows={4} maxLength={2000} autoFocus aria-label={t("agent.noteText")} placeholder={t("agent.notePlaceholder")}
        value={text} onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) void save(); }} />
    </Dialog>
  );
}

export const Overlay = () => <><Pins /><Cursor /><Editor /></>;
