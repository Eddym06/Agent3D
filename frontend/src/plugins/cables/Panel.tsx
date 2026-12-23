import { ArrowsOutCardinal, CornersOut, Path, Plus, PushPin, Trash, WarningCircle, X } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { run } from "../../core/api";
import type { Cable, CablePoint, Step } from "../../core/contract.gen";
import { num, t } from "../../core/i18n";
import type { Vec3 } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { Button, Empty, Field, IconButton, NumberInput, Segmented } from "../../ui";
import { KINDS } from "./Stage";
import { frame, type Kind, lookAt, openCable, placePoint, pointWorld, type Report, startTrace, update, useCables, warningText } from "./state";
import "./cables.css";

export const PanelActions = () => {
  const any = useStore((s) => Object.keys(s.document?.cables ?? {}).length > 0);
  return any ? <IconButton icon={Plus} label={t("cables.trace")} onClick={startTrace} /> : null;
};

function Text({ label, value, max, placeholder, onCommit, bare }: { label: string; value: string; max: number; placeholder?: string; onCommit: (v: string) => void; bare?: boolean }) {
  const [text, setText] = useState<string | null>(null);
  const done = () => { if (text !== null && text.trim() !== value) onCommit(text.trim()); setText(null); };
  const input = (id?: string) => <input id={id} name={id ?? "cable-title"} autoComplete="off" className="ui-input" aria-label={bare ? label : undefined} placeholder={placeholder} maxLength={max} value={text ?? value} onChange={(e) => setText(e.target.value)} onBlur={done}
    onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); if (e.key === "Escape") { e.stopPropagation(); setText(null); } }} />;
  return bare ? input() : <Field label={label}>{input}</Field>;
}

/** `change` nativo: un solo cambio al cerrar el selector. */
function ColorInput({ id, value, onCommit }: { id: string; value: string; onCommit: (c: string) => void }) {
  const ref = useRef<HTMLInputElement>(null), commit = useRef(onCommit);
  commit.current = onCommit;
  useEffect(() => { const el = ref.current!, done = () => commit.current(el.value); el.addEventListener("change", done); return () => el.removeEventListener("change", done); }, []);
  useEffect(() => { if (ref.current) ref.current.value = value; }, [value]);
  return <input id={id} name={id} ref={ref} type="color" className="cables-color" defaultValue={value} />;
}

function Point({ cable, p, i, doc }: { cable: Required<Cable>; p: CablePoint; i: number; doc: Doc }) {
  const on = useCables((s) => s.point === i), part = p.anchor?.part, lost = !!part && !doc.parts[part], at = lost ? null : pointWorld(p, doc);
  const name = lost ? t("cables.lost") : part ? doc.parts[part]!.name : t("cables.world");
  const nudge = (k: number, v: number) => void run("cables.set_point", { cable: cable.id, index: i, at: at!.map((x, j) => (j === k ? v : x)) });
  return (
    <li data-open={on || undefined} data-lost={lost || undefined}>
      <div>
        <button type="button" className="cables-point" aria-expanded={on} onClick={() => useCables.setState({ point: on ? null : i })}><span className="mono">{i + 1}</span><span title={name}>{p.name || name}</span></button>
        <IconButton icon={PushPin} label={t("cables.clamp", { i: i + 1 })} pressed={!!p.clamp} onClick={() => void run("cables.set_point", { cable: cable.id, index: i, clamp: !p.clamp })} />
        <IconButton icon={ArrowsOutCardinal} label={t("cables.move", { i: i + 1 })} onClick={() => placePoint(i)} />
        <IconButton icon={X} size={14} label={t("cables.removePoint", { i: i + 1 })} disabled={cable.points.length < 3} onClick={() => void run("cables.remove_point", { cable: cable.id, index: i })} />
      </div>
      {on && at && <div className="motion-triple" role="group" aria-label={t("cables.position")}><span className="ui-field-label">{t("cables.position")} <small>mm</small></span>
        {["X", "Y", "Z"].map((a, k) => <NumberInput key={a} id={`cable-at-${a}`} aria-label={`${t("cables.position")} ${a}`} value={at[k]!} digits={1} step={1} unit={a} onCommit={(v) => nudge(k, v)} />)}</div>}
    </li>
  );
}

function Warnings({ report, near }: { report: Report; near: number }) {
  if (!report.warnings.length) return null;
  return (
    <ul className="cables-warnings">{report.warnings.map((w, i) => (
      <li key={i}><button type="button" data-level={w.level} disabled={!w.at} data-tip={w.fix} onClick={() => lookAt(w.at as Vec3 | null, near)}><WarningCircle size={16} weight="fill" aria-hidden /><span>{warningText(w)}</span></button></li>
    ))}</ul>
  );
}

function Detail({ cable, doc, report }: { cable: Required<Cable>; doc: Doc; report?: Report }) {
  const steps = doc.steps as Step[], step = steps.find((s) => s.cables?.includes(cable.id)), assumed = ((doc.ext.cables as { assumed_radius?: string[] } | undefined)?.assumed_radius ?? []).includes(cable.id);
  const save = (p: object) => void update(cable.id, p);
  return (
    <div className="cables-detail">
      <Text bare label={t("cables.name")} value={cable.name} max={120} onCommit={(name) => name && save({ name })} />
      {report && <dl>
        <div><dt>{t("cables.length")}</dt><dd className="mono">{report.length_mm === null ? "–" : `${num(report.length_mm, 1)} mm`}</dd></div>
        <div><dt>{t("cables.cut")}</dt><dd className="mono">{report.cut_mm === null ? "–" : `${num(report.cut_mm, 0)} mm`}</dd></div>
        <div><dt>{t("cables.radius")}</dt><dd className="mono">{report.radius_mm === null ? t("cables.straight") : `${num(report.radius_mm, 1)} mm`}</dd></div>
      </dl>}
      {report && <Warnings report={report} near={Math.max((report.length_mm ?? 100) * 0.8, cable.diameter * 14)} />}
      {report && report.slack_needed !== null && report.slack_needed > cable.slack && <Button onClick={() => save({ slack: Math.min(report.slack_needed!, 1) })}>{t("cables.giveSlack", { n: num(report.slack_needed * 100, 0) })}</Button>}
      <Segmented<Kind> label={t("cables.kind")} value={cable.kind} onChange={(kind) => save({ kind })} options={KINDS.map((k) => ({ value: k, label: t(`cables.kind.${k}`) }))} />
      <Field label={t("cables.diameter")}>{(id) => <NumberInput id={id} value={cable.diameter} unit="mm" min={0.1} max={500} step={0.5} onCommit={(diameter) => save({ diameter })} />}</Field>
      <Field label={t("cables.minRadius")}>{(id) => <NumberInput id={id} value={cable.min_bend_radius} unit="mm" min={0.1} max={5000} onCommit={(min_bend_radius) => save({ min_bend_radius })} />}</Field>
      {assumed && <p className="muted cables-note">{t("cables.assumed")} <button type="button" onClick={() => save({ min_bend_radius: cable.min_bend_radius })}>{t("cables.confirm")}</button></p>}
      <Field label={t("cables.slack")} hint={t("cables.slackHint")}>{(id) => <NumberInput id={id} value={cable.slack * 100} unit="%" min={0} max={100} digits={1} onCommit={(v) => save({ slack: v / 100 })} />}</Field>
      <Text label={t("cables.spec")} placeholder={t("cables.specHint")} value={cable.spec} max={300} onCommit={(spec) => save({ spec })} />
      <Field label={t("cables.color")}>{(id) => <ColorInput id={id} value={cable.color} onCommit={(color) => save({ color })} />}</Field>
      <Field label={t("cables.step")}>{(id) => (
        <select id={id} name={id} className="ui-input" value={step?.id ?? ""} onChange={(e) => void run("cables.set_step", { cable: cable.id, ...(e.target.value === "+" ? {} : e.target.value ? { step: e.target.value } : { remove: true }) })}>
          <option value="">{t("cables.noStep")}</option>{steps.map((s, i) => <option key={s.id} value={s.id}>{`${i + 1}. ${s.title}`}</option>)}{!(step && !step.parts.length) && <option value="+">{t("cables.ownStep")}</option>}
        </select>
      )}</Field>
      <h3>{t("cables.points")}</h3>
      <ol>{cable.points.map((p, i) => <Point key={i} cable={cable} p={p} i={i} doc={doc} />)}</ol>
      <div className="cables-buttons"><Button icon={Plus} onClick={() => placePoint(null)}>{t("cables.addPoint")}</Button>
        <IconButton icon={CornersOut} label={t("cables.frame")} onClick={() => frame(cable)} />
        <IconButton icon={Trash} label={t("cables.delete")} onClick={() => void run("cables.delete", { cables: [cable.id] })} /></div>
      {report && report.skipped_joints.length > 0 && <p className="muted cables-note">{t("cables.skipped", { names: report.skipped_joints.map((j) => j.name).join(", ") })}</p>}
    </div>
  );
}

export function CablesPanel() {
  const doc = useStore((s) => s.document) as Doc | null, { open, reports, trace } = useCables();
  const list = Object.values(doc?.cables ?? {}) as Required<Cable>[];
  if (!doc) return null;
  if (!list.length) return <Empty title={t("cables.none")}><p>{t("cables.noneHint")}</p><Button variant="primary" icon={Path} disabled={trace !== null} onClick={startTrace}>{t("cables.trace")}</Button></Empty>;
  return (
    <ul className="cables-list">{list.map((c) => {
      const on = open === c.id, report = reports[c.id], bad = report?.warnings.filter((w) => w.level !== "low").length ?? 0;
      return (
        <li key={c.id} data-open={on || undefined}>
          <button type="button" className="cables-row" aria-expanded={on} onClick={() => { openCable(on ? null : c.id); if (!on) frame(c); }}>
            <i style={{ background: c.color }} aria-hidden /><span title={c.name}>{c.name}</span>
            {bad > 0 ? <em><WarningCircle size={14} weight="fill" aria-hidden />{t("cables.warnings", { n: bad })}</em> : report?.length_mm != null && <b className="mono">{num(report.length_mm, 0)} mm</b>}
          </button>
          {on && <Detail key={c.id} cable={c} doc={doc} report={report} />}
        </li>
      );
    })}</ul>
  );
}
