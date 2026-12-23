/** Franja inferior de una escena: transporte y qué pasa en cada momento. Relleno = simulado; discontinuo = ilustrado. */
import { Camera as CameraIcon, Pause, Play, Repeat, VideoCamera, X } from "@phosphor-icons/react";
import { useEffect, useMemo, useRef } from "react";
import { num, t } from "../../core/i18n";
import { IconButton, Segmented, Slider } from "../../ui";
import { Badge } from "./Badge";
import { lanes } from "./frames";
import { closeScene, pause, seek, SPEEDS, togglePlay, useScenes } from "./state";
import "./scenes.css";

const clock = (s: number) => new Intl.NumberFormat(document.documentElement.lang || "es", { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(s);

export function Player() {
  const { open, time, playing, speed, loop, follow, picked } = useScenes();
  const track = useRef<HTMLDivElement>(null);
  const rows = useMemo(() => (open ? lanes(open.actions) : []), [open]);
  // El banco Mover también usa la barra espaciadora: con una escena abierta, manda la escena.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (e.key !== " " || e.ctrlKey || e.metaKey || e.altKey || el.matches?.("button, a, [role=button], input:not([type=range]), textarea, select, [contenteditable]") || document.querySelector("dialog[open]")) return;
      e.preventDefault();
      e.stopPropagation();
      togglePlay();
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, []);
  if (!open) return null;
  const end = open.duration, at = (s: number) => `${(Math.min(s, end) / end) * 100}%`;
  const scrub = (e: React.PointerEvent) => { const r = track.current!.getBoundingClientRect(); pause(); seek(((e.clientX - r.left) / r.width) * end, true); };
  const kinds = [...new Set(open.actions.map((a) => a.basis))].sort();
  return (
    <div className="scenes-player" onKeyDown={(e) => { if (e.key === "Home") seek(0); else if (e.key === "End") seek(end); }}>
      <IconButton icon={playing ? Pause : Play} label={t(playing ? "scenes.pause" : "scenes.play")} keys={t("scenes.playKey")} size={18} onClick={togglePlay} />
      <Slider label={t("scenes.time")} min={0} max={end} step={end / 600} value={time} onChange={(v) => { pause(); seek(v, true); }} format={() => `${clock(time)} / ${clock(end)} s`} />
      <div className="scenes-controls">
        <Segmented label={t("scenes.speed")} value={String(speed)} options={SPEEDS.map((v) => ({ value: v, label: `${num(Number(v))}×` }))} onChange={(v) => useScenes.setState({ speed: Number(v) })} />
        <IconButton icon={Repeat} label={t("scenes.loop")} pressed={loop} onClick={() => useScenes.setState({ loop: !loop })} />
        <IconButton icon={VideoCamera} label={t("scenes.follow")} pressed={follow} onClick={() => useScenes.setState({ follow: !follow })} />
        <IconButton icon={X} label={t("scenes.close")} onClick={() => closeScene()} />
      </div>
      {kinds.length > 0 && <div className="scenes-legend">{kinds.map((k) => <Badge key={k} basis={k} />)}</div>}
      {(rows.length > 0 || open.shots.length > 1) && <div className="scenes-lanes" ref={track} onPointerDown={(e) => { if (e.button) return; e.currentTarget.setPointerCapture(e.pointerId); scrub(e); }} onPointerMove={(e) => { if (e.buttons & 1) scrub(e); }}>
        {open.shots.length > 1 && <div className="scenes-shots" aria-hidden>{open.shots.map((s) => <i key={s.t} style={{ left: at(s.t) }}><CameraIcon size={11} weight="fill" /></i>)}</div>}
        {rows.map((row, i) => (
          <div key={i} className="scenes-lane">
            {row.map((a) => (
              <button key={a.id} type="button" data-basis={a.basis} data-on={(time >= a.start && time <= a.end) || undefined} data-picked={picked === a.id || undefined}
                title={a.title} style={{ left: at(a.start), width: `${((Math.min(a.end, end) - a.start) / end) * 100}%` }}
                aria-label={`${a.title}. ${t(`scenes.${a.basis}`)}. ${t("scenes.span", { a: clock(a.start), b: clock(a.end) })}`}
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); pause(); seek(a.start, true); useScenes.setState({ picked: a.id }); } }}
                onDoubleClick={() => useScenes.setState({ picked: a.id })}><span>{a.title}</span></button>
            ))}
          </div>
        ))}
        <b className="scenes-head" style={{ left: at(time) }} aria-hidden />
      </div>}
    </div>
  );
}
