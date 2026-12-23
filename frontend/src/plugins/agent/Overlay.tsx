import { useEffect, useRef, useState } from "react";
import { t } from "../../core/i18n";
import { easeInOutCubic, reducedMotion } from "../../core/motion";
import { getScene, type Vec3 } from "../../core/scene";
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

export const Overlay = () => <Cursor />;
