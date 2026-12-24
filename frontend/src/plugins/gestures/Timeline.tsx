/** Línea de tiempo de la toma: curva, fases de colores, marcas que se arrastran y los dos bordes del recorte. */
import { num, t } from "../../core/i18n";
import { autoPhases, readyOf, setPhases, setTrim, useStudio } from "./studio";
import { Button, Draft as Sketch } from "../../ui";
import type { Phases, Take } from "./types";

const NAMES = ["approach", "grasp", "act", "release", "return"] as const;
const MARKS = [["grasp", "gestures.phase.grasp"], ["act", "gestures.phase.act"], ["release", "gestures.phase.release"], ["back", "gestures.phase.return"]] as const;

function Handle({ value, max, label, kind, onMove }: { value: number; max: number; label: string; kind: "trim" | "mark"; onMove: (v: number) => void }) {
  const at = (e: React.PointerEvent) => { const r = e.currentTarget.parentElement!.getBoundingClientRect(); return Math.min(Math.max((e.clientX - r.left) / r.width, 0), 1) * max; };
  return (
    <button type="button" role="slider" className="gst-handle" data-kind={kind} style={{ left: `${(value / max) * 100}%` }} aria-label={label} data-tip={`${label} · ${num(value, 2)} s`}
      aria-valuemin={0} aria-valuemax={Number(max.toFixed(2))} aria-valuenow={Number(value.toFixed(2))} aria-valuetext={`${num(value, 2)} s`}
      onPointerDown={(e) => { e.stopPropagation(); e.currentTarget.setPointerCapture(e.pointerId); }}
      onPointerMove={(e) => { if (e.currentTarget.hasPointerCapture(e.pointerId)) onMove(at(e)); }}
      onKeyDown={(e) => { const d = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0; if (!d) return; e.preventDefault(); e.stopPropagation(); onMove(value + d * (e.shiftKey ? 0.25 : 0.05)); }} />
  );
}

function Curve({ take }: { take: Take }) {
  const draft = useStudio((s) => s.draft), tools = useStudio((s) => s.tools), r = readyOf(take, draft, tools);
  if (!r) return null;
  const twist = r.signals.twist, turns = Math.max(...twist) - Math.min(...twist) > 25, v = turns ? twist : r.signals.speed;
  const lo = Math.min(...v), span = Math.max(...v) - lo || 1;
  const points = v.map((y, i) => `${((r.signals.t[i]! / take.duration) * 1000).toFixed(1)},${(38 - ((y - lo) / span) * 36).toFixed(1)}`).join(" ");
  return (
    <>
      <svg viewBox="0 0 1000 40" preserveAspectRatio="none" aria-hidden><polyline points={points} /></svg>
      <span className="gst-curve">{t(turns ? "gestures.curveTwist" : "gestures.curveSpeed")}</span>
    </>
  );
}

export function Timeline({ take }: { take: Take }) {
  const at = useStudio((s) => s.at), p: Phases = take.phases, d = take.duration, [a, b] = take.trim, pc = (x: number) => `${(x / d) * 100}%`;
  const edges = [a, p.grasp, p.act, p.release, p.back, b], s = take.stats;
  const seek = (e: React.PointerEvent<HTMLDivElement>) => { const r = e.currentTarget.getBoundingClientRect(); useStudio.setState({ at: Math.min(Math.max(((e.clientX - r.left) / r.width) * d, a), b), playing: false }); };
  return (
    <div className="gst-time" role="group" aria-label={t("gestures.timeline")}>
      <div className="gst-track" onPointerDown={seek}>
        {NAMES.map((name, i) => (
          <div key={name} className="gst-phase" data-phase={name} style={{ left: pc(edges[i]!), width: pc(Math.max(edges[i + 1]! - edges[i]!, 0)) }}><span>{t(`gestures.phase.${name}`)}</span></div>
        ))}
        <Curve take={take} />
        <i className="gst-head" style={{ left: pc(at) }} />
        <Handle kind="trim" value={a} max={d} label={t("gestures.trimStart")} onMove={(v) => setTrim(take.id, [v, b])} />
        <Handle kind="trim" value={b} max={d} label={t("gestures.trimEnd")} onMove={(v) => setTrim(take.id, [a, v])} />
        {MARKS.map(([key, label]) => <Handle key={key} kind="mark" value={p[key]} max={d} label={t(label)} onMove={(v) => setPhases(take.id, { [key]: v })} />)}
      </div>
      <div className="gst-time-foot">
        <span data-by={p.source}>{t(p.source === "auto" ? "gestures.proposed" : p.source === "agent" ? "gestures.byAgent" : "gestures.byHuman")}</span>
        {p.source !== "auto" && <Button variant="ghost" onClick={() => autoPhases(take.id)}>{t("gestures.auto")}</Button>}
        <span className="muted gst-stats"><Sketch /> {t("gestures.stats", { cycles: s.cycles, deg: num(s.drive_deg, 0), s: num(s.cycle_s, 2), lost: Math.round(s.lost * 100), guessed: Math.round(s.guessed * 100) })}</span>
      </div>
    </div>
  );
}
