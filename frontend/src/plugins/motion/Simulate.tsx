import { CheckCircle, HandGrabbing, Play, Trash, Warning, WarningOctagon } from "@phosphor-icons/react";
import { run as command } from "../../core/api";
import { num, t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button, Draft, Field, IconButton, NumberInput, Switch } from "../../ui";
import { LivePanel } from "./LivePanel";
import { startLive, useLive } from "./live";
import { openRun, refreshRuns, setSetup, simulate, useMotion } from "./state";
import "./motion.css";

export function SimulatePanel() {
  const { setup, busy } = useMotion();
  const doc = useStore((s) => s.document);
  const { id: live, starting } = useLive();
  if (!doc) return null;
  if (live) return <LivePanel />;
  const joints = Object.values(doc.joints), grounded = joints.some((j) => !j.parent);
  const motors = joints.filter((j) => j.motor?.enabled).length;
  return (
    <>
      <Field label={t("motion.duration")}>{(id) => <NumberInput id={id} value={setup.duration} min={0.1} max={120} step={0.5} unit="s" onCommit={(duration) => setSetup({ duration })} />}</Field>
      <Field label={t("motion.gravity")}>{(id) => <Switch id={id} checked={setup.gravity} onChange={(gravity) => setSetup({ gravity })} />}</Field>
      <Field label={t("motion.floor")}>{(id) => <Switch id={id} checked={setup.floor} onChange={(floor) => setSetup({ floor })} />}</Field>
      <Field label={t("motion.motors")} hint={t("motion.motorsHint")}>{(id) => (
        <span className="motion-with"><small className="muted">{t("motion.motorsOn", { n: motors })}</small><Switch id={id} checked={setup.motors && motors > 0} disabled={!motors} onChange={(on) => setSetup({ motors: on })} /></span>
      )}</Field>
      {!grounded && <Field label={t("motion.anchor")} hint={t("motion.anchorHint")}>{(id) => (
        <select id={id} className="ui-input" value={doc.parts[setup.anchor] ? setup.anchor : ""} onChange={(e) => setSetup({ anchor: e.target.value })}>
          <option value="">{t("motion.anchorNone")}</option>
          {Object.values(doc.parts).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
      )}</Field>}
      <Field label={t("motion.draft")} hint={t("motion.draftHint")}>{(id) => <Switch id={id} checked={setup.draft} onChange={(draft) => setSetup({ draft })} />}</Field>
      <Button variant="primary" icon={Play} busy={busy} onClick={() => void simulate()}>{t(busy ? "motion.simulating" : "motion.simulate")}</Button>
      <Button icon={HandGrabbing} busy={starting} disabled={busy} onClick={() => void startLive()}>{t("motion.live.start")}</Button>
      <p className="muted">{t("motion.live.startHint")}</p>
    </>
  );
}

const force = (n: number) => (Math.abs(n) >= 1000 ? `${num(n / 1000, 2)} kN` : `${num(n, Math.abs(n) < 10 ? 2 : 1)} N`);

export function ResultActions() {
  const run = useMotion((s) => s.run);
  return run?.summary.draft ? <Draft /> : null;
}

export function ResultPanel() {
  const { run, runs } = useMotion();
  if (!run) return null;
  const s = run.summary, info = runs.find((r) => r.run === run.id);
  const moving = s.joints.toSorted((a, b) => b.peak_force_N - a.peak_force_N).slice(0, 4);
  return (
    <>
      {runs.length > 1 && (
        <select name="run" className="ui-input" aria-label={t("motion.runs")} value={run.id} onChange={(e) => void openRun(e.target.value, "show", 0)}>
          {runs.map((r) => <option key={r.run} value={r.run}>{r.title}{r.draft ? ` · ${t("ui.draft")}` : ""}{r.stale ? ` · ${t("motion.staleShort")}` : ""}</option>)}
        </select>
      )}
      {info?.stale && <p className="motion-warn">{t("motion.stale")}</p>}
      {s.stable
        ? <p className="motion-ok"><CheckCircle size={16} weight="fill" aria-hidden />{s.stopped_by ? t("motion.stopped", { why: s.stopped_by }) : t("motion.stable", { s: num(s.duration_s, 2) })}</p>
        : <p className="motion-bad" role="alert"><WarningOctagon size={16} weight="fill" aria-hidden />{t("motion.unstable")}</p>}
      {moving.length > 0 && (
        <table className="motion-table">
          <thead><tr><th scope="col">{t("motion.peaks")}</th><th scope="col">{t("motion.force")}</th><th scope="col">{t("motion.torque")}</th></tr></thead>
          <tbody>{moving.map((j) => (
            <tr key={j.id}><th scope="row" title={j.name}>{j.name}</th><td>{force(j.peak_force_N)}</td><td>{num(j.peak_torque_Nm, 2)} N·m</td></tr>
          ))}</tbody>
        </table>
      )}
      {s.contacts.length > 0 && (
        <table className="motion-table">
          <thead><tr><th scope="col">{t("motion.contacts")}</th><th scope="col">{t("motion.peak")}</th></tr></thead>
          <tbody>{s.contacts.slice(0, 5).map((c) => (
            <tr key={c.names.join()}><th scope="row"><button type="button" title={c.names.join(" – ")} onClick={() => { void openRun(run.id, "show", c.peak_at_s); void command("view.select", { parts: [c.a, c.b].filter(Boolean) }); }}>{c.names.join(" – ")}</button></th><td>{force(c.peak_force_N)}</td></tr>
          ))}</tbody>
        </table>
      )}
      {s.warnings.length > 0 && <ul className="motion-warnings">{s.warnings.map((w) => <li key={w}><Warning size={14} aria-hidden /><span>{w}</span></li>)}</ul>}
      <p className="muted">{t("motion.estimate")}</p>
      <div className="motion-buttons">
        <Button onClick={() => void command("motion.apply", { run: run.id, time: useMotion.getState().time })}>{t("motion.apply")}</Button>
        <IconButton icon={Trash} label={t("motion.deleteRun")} onClick={() => void command("motion.delete_run", { run: run.id }).then(refreshRuns)} />
      </div>
    </>
  );
}
