import { Eye, Ghost, Pause, Play, SkipBack, SkipForward, VideoCamera } from "@phosphor-icons/react";
import type { Step } from "../../core/contract.gen";
import { num, t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { IconButton, Segmented } from "../../ui";
import { seconds } from "./path";
import { goTo, next, previous, togglePlay, useSteps } from "./state";
import "./steps.css";

export function Transport() {
  const list = (useStore((s) => s.document?.steps) as Step[] | undefined) ?? [];
  const { index, phase, playing, speed, pending, follow, status } = useSteps();
  if (!list.length) return null;
  return (
    <div className="steps-bar">
      <IconButton icon={SkipBack} label={t("steps.previous")} keys="," size={18} disabled={index === 0 && phase === 0} onClick={previous} />
      <IconButton icon={playing ? Pause : Play} label={t(playing ? "steps.pause" : "steps.play")} keys={t("shell.keySpace")} size={18} onClick={togglePlay} />
      <IconButton icon={SkipForward} label={t("steps.next")} keys="." size={18} disabled={index === list.length - 1 && phase === 1} onClick={next} />
      <div className="steps-track" role="group" aria-label={t("steps.track")}>
        {list.map((s, i) => (
          <button key={s.id} type="button" style={{ flexGrow: seconds(s) }} data-tip={`${i + 1}. ${s.title}`} aria-label={`${i + 1}. ${s.title}`} aria-current={i === index ? "step" : undefined}
            data-status={status[s.id]?.status} tabIndex={i === index ? 0 : -1}
            onKeyDown={(e) => {
              const to = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? list.length - 1 : -1;
              if (to < 0 || to >= list.length) return;
              e.preventDefault();
              goTo(to, 0);
              (e.currentTarget.parentElement!.children[to] as HTMLElement).focus();
            }}
            onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); goTo(i, e.detail ? Math.min(Math.max((e.clientX - r.left) / r.width, 0), 1) : 0); }}>
            <i style={{ transform: `scaleX(${i < index ? 1 : i === index ? phase : 0})` }} />
          </button>
        ))}
      </div>
      <span className="steps-where mono">{index + 1} / {list.length}</span>
      <Segmented label={t("steps.speed")} value={String(speed)} options={["0.5", "1", "2"].map((v) => ({ value: v, label: `${num(Number(v))}×` }))} onChange={(v) => useSteps.setState({ speed: Number(v) })} />
      <span className="steps-toggles">
        <IconButton icon={pending === "ghost" ? Ghost : Eye} label={t(pending === "ghost" ? "steps.hidePending" : "steps.ghostPending")} pressed={pending === "ghost"} onClick={() => useSteps.setState({ pending: pending === "ghost" ? "hidden" : "ghost" })} />
        <IconButton icon={VideoCamera} label={t("steps.follow")} pressed={follow} onClick={() => useSteps.setState({ follow: !follow })} />
      </span>
    </div>
  );
}
