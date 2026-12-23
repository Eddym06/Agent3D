import { ArrowCounterClockwise, Pause, Play, Warning, X } from "@phosphor-icons/react";
import { run } from "../../core/api";
import { num, t } from "../../core/i18n";
import { Button, Field, IconButton, NumberInput } from "../../ui";
import { controlLive, useLive } from "./live";

/** Cifra de lo que cuesta tirar, pegada al punto agarrado. La coloca el bucle de la escena. */
export const LiveReadout = () => <output className="motion-pull" />;

export function LivePanel() {
  const { state, paused, rate, strength, notes } = useLive();
  const warnings = [...(state?.broken ? [state.broken] : []), ...(state?.passed_through ?? []).map((x) => t("motion.live.passes", { a: x.names[0], b: x.names[1] })), ...notes];
  const contacts = state?.contacts ?? [];
  return (
    <>
      <div className="motion-live" data-paused={paused || undefined}>
        <i aria-hidden /><strong role="status">{t(paused ? "motion.live.paused" : "motion.live.on")}</strong><time>{num(state?.time_s ?? 0, 1)} s</time>
        <IconButton icon={paused ? Play : Pause} label={t(paused ? "motion.live.resume" : "motion.live.pause")} keys={t("shell.keySpace")} onClick={() => void controlLive(paused ? "resume" : "pause")} />
        <IconButton icon={ArrowCounterClockwise} label={t("motion.live.reset")} onClick={() => void controlLive("reset")} />
      </div>
      <p className="muted">{t("motion.live.hint")}</p>
      {!paused && rate < 0.9 && <p className="motion-warn">{t("motion.live.slow", { n: num(rate * 100, 0) })}</p>}
      <Field label={t("motion.live.strength")} hint={t("motion.live.strengthHint")}>{(id) => <NumberInput id={id} value={strength} min={1} max={20000} step={10} digits={0} unit="N" onCommit={(v) => useLive.setState({ strength: v })} />}</Field>
      {contacts.length > 0 && (
        <table className="motion-table">
          <thead><tr><th scope="col">{t("motion.contacts")}</th><th scope="col">{t("motion.peak")}</th></tr></thead>
          <tbody>{contacts.slice(0, 5).map((c) => (
            <tr key={c.names.join()}><th scope="row"><button type="button" title={c.names.join(" – ")} onClick={() => void run("view.select", { parts: [c.a, c.b].filter(Boolean) })}>{c.names.join(" – ")}</button></th><td>{num(c.peak_force_N, c.peak_force_N < 10 ? 1 : 0)} N</td></tr>
          ))}</tbody>
        </table>
      )}
      {warnings.length > 0 && <ul className="motion-warnings">{warnings.map((w) => <li key={w}><Warning size={14} aria-hidden /><span>{w}</span></li>)}</ul>}
      <p className="muted">{t("motion.live.estimate")}</p>
      <div className="motion-buttons">
        <Button onClick={() => void run("motion.live_apply")}>{t("motion.apply")}</Button>
        <Button icon={X} onClick={() => void controlLive("stop")}>{t("motion.live.stop")}</Button>
      </div>
    </>
  );
}
