import { useEffect, useRef, useState } from "react";
import { t } from "../../core/i18n";
import { easeInOutCubic, reducedMotion } from "../../core/motion";
import { getScene, type Vec3 } from "../../core/scene";
import { useStore } from "../../core/store";
import { colorOf, partsOf, planOf, tint, useTeam } from "../team/state";
import { arrived, useAgent } from "./state";
import "./agent.css";

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
type Point = { x: number; y: number };

/** El centro de unas piezas, en el mundo. */
function middle(parts: string[]): Vec3 | null {
  const scene = getScene();
  const points = parts.slice(0, 12).map((p) => scene?.anchor(p)).filter((p): p is Vec3 => !!p);
  return points.length ? points.reduce((a, p) => [a[0] + p[0], a[1] + p[1], a[2] + p[2]] as Vec3, [0, 0, 0] as Vec3).map((v) => v / points.length) as Vec3 : null;
}

function onScreen(at: Vec3 | null, box: HTMLElement, lane: number): Point {
  const scene = getScene();
  const { clientWidth: w, clientHeight: h } = box;
  if (!scene || !at) return { x: clamp(w / 2 + lane, 16, w - 40), y: h - 96 };
  const p = scene.project(at);
  return { x: clamp(p.x, 16, w - 40), y: clamp(p.y, 16, h - 40) };
}

/** Un cursor por IA. En equipo se queda junto a lo último que tocó, con su nombre, y sigue a la pieza si giras la vista. */
function Cursor({ who }: { who: string }) {
  const intent = useAgent((s) => s.intents[who]);
  const box = useRef<HTMLDivElement>(null);
  const el = useRef<HTMLDivElement>(null);
  const at = useRef<Point | null>(null);
  const [state, setState] = useState<"off" | "moving" | "on" | "there" | "rest">("off");
  const color = useTeam((s) => (who ? s.team.members.find((m) => m.name === who)?.color ?? 0 : 0));
  useEffect(() => {
    if (!intent || !box.current) return;
    const area = box.current;
    // Lo que no señala ninguna pieza ocurre junto a su módulo y, si aún está vacío, en un sitio propio abajo.
    const place = middle(intent.targets) ?? (who ? middle(partsOf(planOf(useStore.getState()), who)) : null);
    const lane = who ? [0, -170, 170, -340, 340][colorOf(who)] ?? 0 : 0;
    const to = onScreen(place, area, lane);
    const from = at.current ?? { x: area.clientWidth + 20, y: area.clientHeight * (0.7 - 0.12 * color) };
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
    const put = (p: Point) => {
      at.current = p;
      if (el.current) el.current.style.transform = `translate(${p.x}px, ${p.y}px)`;
    };
    const follow = () => {
      put(onScreen(place, area, lane));
      raf = requestAnimationFrame(follow);
    };
    const arrive = () => {
      put(to);
      setState(place ? "there" : "on");
      if (intent.wait) arrived(intent.id);
      hide = window.setTimeout(() => setState(who ? "rest" : "off"), 3500);
      if (who && place) raf = requestAnimationFrame(follow);
    };
    const step = (now: number) => {
      const k = ms ? clamp((now - start) / ms, 0, 1) : 1;
      const e = easeInOutCubic(k), b = Math.sin(Math.PI * e) * bend;
      put({ x: from.x + (to.x - from.x) * e + nx * b, y: from.y + (to.y - from.y) * e + ny * b });
      if (k < 1) raf = requestAnimationFrame(step); else arrive();
    };
    if (ms) raf = requestAnimationFrame(step); else step(start);
    return () => { cancelAnimationFrame(raf); clearTimeout(hide); };
  }, [intent, who, color]);
  const doing = intent?.command === "agent.look" ? t("agent.looking") : intent?.title;
  return (
    <div ref={box} className="agent-area" aria-hidden>
      <div ref={el} className="agent-cursor" data-state={state} data-named={who || undefined} style={who ? tint(who) : undefined}>
        <span className="agent-ring" key={intent?.id} />
        <svg width="20" height="22" viewBox="0 0 20 22"><path d="M2 1.5v16.2l4.4-4.1 2.900 6.600 3-1.300-2.900-6.500h6.100z" /></svg>
        <span className="agent-label">{who && <b>{who}</b>}{state !== "rest" && <span>{doing}</span>}</span>
      </div>
    </div>
  );
}

export function Overlay() {
  const seen = useAgent((s) => Object.keys(s.intents).join("|"));
  const team = useTeam((s) => s.team);
  useEffect(() => {
    useAgent.setState({ present: true });
    return () => useAgent.setState({ present: false });
  }, []);
  // Quien ya se fue del equipo no deja su cursor atrás.
  const names = seen.split("|").filter((n) => !n || team.members.some((m) => m.name === n));
  return <>{names.map((n) => <Cursor key={n || "ia"} who={n} />)}</>;
}
