import { Pause, Play, SkipBack, SkipForward } from "@phosphor-icons/react";
import { num, t } from "../../core/i18n";
import { IconButton, Segmented } from "../../ui";
import { goTo, step, togglePlay, useMaking } from "./state";
import { Transport as StepsTransport } from "../steps/Transport";
import "../steps/steps.css";

/** La misma franja de tiempo que en Armar, con las operaciones de la pieza elegida. */
export function Transport() {
  const assembling = useMaking((s) => s.assembling);
  return assembling ? <StepsTransport /> : <Operations />;
}

function Operations() {
  const ops = useMaking((s) => s.pieces.find((p) => p.part === s.piece)?.operations), { index, phase, playing, speed, seconds, building } = useMaking();
  if (!ops?.length) return null;
  return (
    <div className="steps-bar" aria-busy={building}>
      <IconButton icon={SkipBack} label={t("making.previous")} keys="," size={18} onClick={() => void step(-1)} />
      <IconButton icon={playing ? Pause : Play} label={t(playing ? "making.pause" : "making.play")} keys={t("shell.keySpace")} size={18} onClick={togglePlay} />
      <IconButton icon={SkipForward} label={t("making.next")} keys="." size={18} onClick={() => void step(1)} />
      <div className="steps-track" role="group" aria-label={t("making.track")}>
        {ops.map((o, i) => (
          <button key={o.n} type="button" style={{ flexGrow: seconds[i] ?? 5 }} data-tip={`${o.n}. ${o.title}`} aria-label={`${o.n}. ${o.title}`} aria-current={i === index ? "step" : undefined} tabIndex={i === index ? 0 : -1}
            onKeyDown={(e) => {
              const to = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? ops.length - 1 : -1;
              if (to < 0 || to >= ops.length) return;
              e.preventDefault();
              goTo(to, 0);
              (e.currentTarget.parentElement!.children[to] as HTMLElement).focus();
            }}
            onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); goTo(i, e.detail ? Math.min(Math.max((e.clientX - r.left) / r.width, 0), 1) : 0); }}>
            <i style={{ transform: `scaleX(${i < index ? 1 : i === index ? phase : 0})` }} />
          </button>
        ))}
      </div>
      <span className="steps-where mono">{index + 1} / {ops.length}</span>
      <Segmented label={t("making.speed")} value={String(speed)} options={["0.5", "1", "2"].map((v) => ({ value: v, label: `${num(Number(v))}×` }))} onChange={(v) => useMaking.setState({ speed: Number(v) })} />
    </div>
  );
}
