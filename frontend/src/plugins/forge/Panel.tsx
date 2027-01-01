/** Panel «Diseño»: las medidas que se pueden mover, lo que se pidió que cumpla y los pasos. Diseñar es cosa de la IA; aquí se ajusta y se mira. */
import { ArrowCounterClockwise, CheckCircle, Copy, WarningCircle } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { num, t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Button, IconButton, NumberInput, Segmented, Slider } from "../../ui";
import { select } from "../viewer/state";
import { RouteCard } from "./RouteCard";
import { change, type Check, type Design, designed, facesOf, load, move, ownerOf, type Param, rest, settle, stride, subject, useForge, type Value, versionOf } from "./state";

const show = (p: Param, v: Value) => (typeof v === "string" ? v : `${num(v, 2)}${p.unit ? ` ${p.unit}` : ""}`);

function Measure({ p, value }: { p: Param; value: Value }) {
  const label = p.label, set = (v: Value) => { move(p.name, v); void settle(); };
  if (p.options) {
    const keys = p.options.map(String), pick = (k: string) => set(p.options![keys.indexOf(k)]!);
    return <div className="forge-measure" data-pick><span className="ui-field-label">{label}</span>{keys.length <= 4
      ? <Segmented label={label} value={String(value)} options={p.options.map((o) => ({ value: String(o), label: show(p, o) }))} onChange={pick} />
      : <select className="ui-input" aria-label={label} value={String(value)} onChange={(e) => pick(e.target.value)}>{p.options.map((o) => <option key={String(o)} value={String(o)}>{show(p, o)}</option>)}</select>}</div>;
  }
  if (typeof value === "string" || p.formula) return <div className="forge-measure" data-pick><span className="ui-field-label">{label}</span><span className="mono">{show(p, value)}</span></div>;
  const step = stride(p), digits = step >= 1 ? 1 : 2;
  const field = <NumberInput aria-label={label} value={value} unit={p.unit || undefined} min={p.min} max={p.max} step={step} digits={digits} onCommit={(v) => set(step === 1 && !p.unit ? Math.round(v) : v)} />;
  if (p.min === undefined || p.max === undefined) return <div className="forge-measure" data-pick><span className="ui-field-label">{label}</span><span className="forge-value">{field}</span></div>;
  return <div className="forge-measure"><span className="ui-field-label">{label}</span>
    <Slider label={label} value={value} min={p.min} max={p.max} step={step} format={(v) => show(p, v)} onChange={(v) => move(p.name, v)} onCommit={() => void settle()} field={<span className="forge-value" data-tip={t("forge.between", { a: num(p.min), b: show(p, p.max) })}>{field}</span>} />
  </div>;
}

const Rules = ({ checks }: { checks: Check[] }) => <ul className="forge-rules" aria-live="polite">{checks.map((c) => (
  <li key={c.line} data-ok={c.ok}>{c.ok ? <CheckCircle size={16} aria-hidden /> : <WarningCircle size={16} weight="fill" aria-hidden />}<span><b>{c.why ?? c.rule}</b><small>{t(c.ok ? "forge.ok" : "forge.broken", { v: c.value.replace(/-?\d+(\.\d+)?/, (n) => num(Number(n), 1)) })}</small></span></li>
))}</ul>;

function Steps({ d }: { d: Design }) {
  const lit = useForge((s) => s.lit), face = useStore((s) => (s.session?.selection.faces.length === 1 ? s.session.selection.faces[0]! : null));
  const from = face && face.part === d.part ? ownerOf(d, face.face) : null;
  // Tocar una cara de la pieza enseña qué paso la hizo.
  useEffect(() => { if (from) useForge.setState({ lit: from }); }, [from]);
  return <ol className="forge-steps">{d.steps.map((s) => {
    const some = facesOf(d, s.name).length > 0;
    return <li key={s.name}><button type="button" aria-pressed={lit === s.name} disabled={!some} title={some ? undefined : t("forge.noFaces")} onClick={() => useForge.setState({ lit: lit === s.name ? null : s.name })}><b>{s.name.replaceAll("_", " ").replaceAll(".", " · ")}</b><small>{s.text}</small></button></li>;
  })}{d.skipped?.map((name) => <li key={name} className="forge-skipped"><b>{name.replaceAll("_", " ")}</b><small>{t("forge.skipped")}</small></li>)}</ol>;
}

function Text({ d }: { d: Design }) {
  const [text, setText] = useState<string | null>(null), saving = useForge((s) => s.saving), toast = useStore((s) => s.toast), dirty = text !== null && text !== d.source;
  const save = async () => { if (await change({ source: text })) setText(null); };
  return <>
    <div className="forge-title"><h4>{t("forge.text")}</h4><IconButton icon={Copy} label={t("forge.copy")} onClick={() => void navigator.clipboard.writeText(text ?? d.source).then(() => toast({ kind: "ok", message: t("forge.copied") }))} /></div>
    <textarea className="forge-text mono" aria-label={t("forge.text")} spellCheck={false} wrap="off" rows={14} value={text ?? d.source} onChange={(e) => setText(e.target.value)} />
    {dirty && <div className="forge-row"><Button variant="primary" busy={saving} onClick={() => void save()}>{t("forge.apply")}</Button><Button variant="ghost" onClick={() => { setText(null); rest(); }}>{t("forge.cancel")}</Button></div>}
  </>;
}

function Editor({ part }: { part: string }) {
  const version = useStore((s) => versionOf(s, part)), advanced = useStore((s) => s.ui.advanced), { design, key, moving, live, error, saving } = useForge();
  useEffect(() => { if (!useForge.getState().saving && useForge.getState().key !== version) void load(part, version); }, [part, version, saving]);
  useEffect(() => () => { rest(); useForge.setState({ lit: null, step: null, point: null }); }, [part]);
  const d = design?.part === part ? design : null;
  const trouble = error && <p className="forge-error" role="alert"><strong>{error.message.replace(/^Línea \d+: /, "")}</strong>{error.hint && <small>{error.hint}</small>}</p>;
  if (!d) return trouble || <p className="muted">{t("forge.reading")}</p>;
  if (!d.in_sync) return <div className="forge"><p className="forge-error"><strong>{t("forge.drift")}</strong><small>{t("forge.driftHint")}</small></p><div className="forge-row"><Button icon={ArrowCounterClockwise} busy={saving} onClick={() => void change({ source: d.source, drift: "discard" })}>{t("forge.back")}</Button></div></div>;
  const now = live ?? d, warnings = now.warnings;
  return <div className="forge" data-busy={saving || (key !== version) || undefined}>
    {d.routes.length > 0 && <>{trouble}<RouteCard d={d} /></>}
    {d.params.length ? d.params.map((p) => <Measure key={p.name} p={p} value={moving[p.name] ?? p.value} />) : !d.routes.length && <p className="muted">{t("forge.noMeasures")}</p>}
    <p className="forge-size"><span className="muted">{t("forge.size")}</span> <span className="mono">{now.size.map((v) => num(v, 1)).join(" × ")}</span> <small className="muted">mm</small></p>
    {!d.routes.length && trouble}
    {!!now.checks?.length && <Rules checks={now.checks} />}
    {warnings.map((w) => <p key={w} className="forge-warn">{w}</p>)}
    <div className="forge-title"><h4>{t("forge.steps")}</h4></div>
    <Steps d={d} />
    {advanced && <Text key={d.source} d={d} />}
  </div>;
}

export function ForgePanel() {
  const part = useStore(subject), key = useStore((s) => designed(s).join("|")), doc = useStore((s) => s.document);
  if (part) return <Editor key={part} part={part} />;
  return <div className="forge"><p className="muted">{t("forge.pick")}</p><ul className="forge-steps">{key.split("|").filter((id) => doc?.parts[id]).map((id) => (
    <li key={id}><button type="button" onClick={() => { select([id]); void getScene()?.fit([id]); }}><b>{doc!.parts[id]!.name}</b></button></li>
  ))}</ul></div>;
}
