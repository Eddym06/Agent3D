import { CheckCircle, CrosshairSimple, Play, Plus, Question, Trash, XCircle } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { num, t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button, Empty, Field, IconButton, type IconType, NumberInput } from "../../ui";
import { add, type Kind, measure, moveThere, refresh, remove, type Row, type Rule, show, type Status, useChecks, watch } from "./state";
import { lines, seconds, tally } from "./expect";
import "./checks.css";

const ICON: Record<Status, IconType> = { pass: CheckCircle, fail: XCircle, unknown: Question };
const KINDS: Kind[] = ["no_clash", "clearance", "wall", "mass", "size", "strength", "assembles"];
const digits = (v: number) => num(v, Math.abs(v) < 1 ? 3 : 2);
const shown = (v: number | number[] | undefined) => (v === undefined ? "" : Array.isArray(v) ? v.map(digits).join(" × ") : digits(v));

const partName = (id: unknown) => useStore.getState().document?.parts[id as string]?.name ?? "?";
const who = (parts: unknown) => { const p = (parts ?? []) as string[]; return !p.length ? t("checks.all") : p.length === 1 ? partName(p[0]) : t("checks.parts", { n: p.length }); };
const studies = () => (useStore.getState().document?.ext?.fea?.studies ?? []) as { id: string; name: string }[];

/** El nombre que escribió alguien o, si no lo hay, uno en el idioma de la pantalla. */
function title(row: Row): string {
  const own = (useStore.getState().document?.ext?.checks?.items as Record<string, { name: string }> | undefined)?.[row.id]?.name;
  const r = row.rule;
  if (own) return own;
  switch (r.kind) {
    case "no_clash": return t(Array.isArray(r.joints) && !r.joints.length ? "checks.name.still" : "checks.name.no_clash");
    case "clearance": return t("checks.name.clearance", { a: partName(r.a), b: partName(r.b), n: shown(r.min_mm as number) });
    case "wall": return t("checks.name.wall", { a: partName(r.part), n: shown(r.min_mm as number) });
    case "mass": return t("checks.name.mass", { a: who(r.parts), n: shown(r.max_kg as number) });
    case "size": return t("checks.name.size", { a: who(r.parts), n: shown(r.max_mm as number[]) });
    case "assembles": return t("checks.name.assembles", { a: who(r.parts), n: shown(r.min_percent as number) });
    case "function": return t(Number(r.repeat) > 1 ? "checks.name.functionLaps" : "checks.name.function", { n: (r.expect as unknown[] | undefined)?.length ?? 0, k: shown(r.repeat as number) });
    default: return t("checks.name.strength", { a: studies().find((s) => s.id === r.study)?.name ?? "?", n: shown(r.min_factor as number) });
  }
}

/** El servidor escribe en español y con más detalle; en otro idioma se enseña el texto propio. */
function said(row: Row): string {
  const key = row.status === "unknown" ? `checks.say.unknown${row.needs === "checks.run" ? ".run" : row.needs ? ".solve" : ""}` : `checks.say.${row.rule.kind}.${row.status}`;
  const s = t(key, { v: shown(row.value), a: partName(row.parts?.[0]), b: partName(row.parts?.[1]) });
  return s === key ? row.text : s;
}

/** Qué se pidió en cada condición y qué salió. */
function Conditions({ row }: { row: Row }) {
  return (
    <ul className="checks-expect" aria-label={t("checks.expect")}>
      {lines(row).map((x, i) => {
        const Icon = ICON[x.status];
        return (
          <li key={i} data-status={x.status}>
            <span className="checks-icon" data-status={x.status}><Icon size={14} weight={x.status === "unknown" ? "regular" : "fill"} aria-label={t(`checks.status.${x.status}`)} /></span>
            <span className="checks-text"><strong>{x.name}</strong><span>{x.detail}</span></span>
            {x.value && <b className="mono">{x.value}</b>}
          </li>
        );
      })}
    </ul>
  );
}

function Item({ row }: { row: Row }) {
  const on = useChecks((s) => s.focus === row.id), Icon = ICON[row.status];
  return (
    <li data-on={on || undefined}>
      <button type="button" className="checks-item" aria-expanded={on} onClick={() => void show(row)}>
        <span className="checks-icon" data-status={row.status}><Icon size={16} weight={row.status === "unknown" ? "regular" : "fill"} aria-label={t(`checks.status.${row.status}`)} /></span>
        <span className="checks-text"><strong>{title(row)}</strong><span>{(on && tally(row)) || said(row)}</span></span>
      </button>
      {on && (
        <div className="checks-more">
          {row.why && <p>{row.why}</p>}
          {row.rule.kind === "function" && <Conditions row={row} />}
          {row.notes?.map((n) => <p key={n} className="muted">{n}</p>)}
          <div>
            {row.joint && row.at !== undefined && <Button icon={CrosshairSimple} onClick={() => void moveThere(row)}>{t("checks.there")}</Button>}
            {row.run && row.at !== undefined && <Button icon={Play} onClick={() => void watch(row)}>{t("checks.watch", { a: seconds(row.at) })}</Button>}
            <span />
            <IconButton icon={Trash} label={t("checks.remove")} onClick={() => void remove(row.id)} />
          </div>
        </div>
      )}
    </li>
  );
}

function PartSelect({ id, value, onChange }: { id: string; value: string; onChange: (v: string) => void }) {
  const parts = useStore((s) => s.document?.parts);
  return <select id={id} className="ui-input" value={value} onChange={(e) => onChange(e.target.value)}>{Object.values(parts ?? {}).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>;
}

function NewCheck() {
  const doc = useStore((s) => s.document), picked = useStore((s) => s.session?.selection.parts) ?? [], parts = Object.keys(doc?.parts ?? {});
  const [kind, setKind] = useState<Kind>("no_clash"), [why, setWhy] = useState(""), [busy, setBusy] = useState(false);
  const [a, setA] = useState(picked[0] ?? parts[0] ?? ""), [b, setB] = useState(picked[1] ?? parts.find((p) => p !== a) ?? "");
  const [n, setN] = useState({ clearance: 0.2, wall: 1, mass: 1, strength: 3, assembles: 99 }), [box, setBox] = useState([200, 200, 200]), [only, setOnly] = useState(false);
  const every = studies(), [study, setStudy] = useState(every[0]?.id ?? "");
  const of = only ? picked : [];
  const rule = (): Rule => {
    switch (kind) {
      case "clearance": return { kind, a, b, min_mm: n.clearance };
      case "wall": return { kind, part: a, min_mm: n.wall };
      case "mass": return { kind, parts: of, max_kg: n.mass };
      case "size": return { kind, parts: of, max_mm: box };
      case "strength": return { kind, study, min_factor: n.strength };
      case "assembles": return { kind, min_percent: n.assembles };
      default: return { kind };
    }
  };
  const ready = kind === "clearance" ? a !== b : kind === "strength" ? !!study : true;
  const number = (key: keyof typeof n, label: string, unit: string, min: number, max: number, step: number) => (
    <Field label={t(label)}>{(id) => <NumberInput id={id} value={n[key]} unit={unit} min={min} max={max} step={step} onCommit={(v) => setN({ ...n, [key]: v })} />}</Field>);
  return (
    <form className="checks-new" onSubmit={(e) => { e.preventDefault(); setBusy(true); void add(rule(), why.trim()).finally(() => setBusy(false)); }}
      onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); useChecks.setState({ adding: false }); } }}>
      <Field label={t("checks.kind")}>{(id) => <select id={id} className="ui-input" autoFocus value={kind} onChange={(e) => setKind(e.target.value as Kind)}>{KINDS.map((k) => <option key={k} value={k}>{t(`checks.kind.${k}`)}</option>)}</select>}</Field>
      {kind === "no_clash" && <p className="muted">{t("checks.noClashHint")}</p>}
      {(kind === "clearance" || kind === "wall") && <Field label={t("checks.a")}>{(id) => <PartSelect id={id} value={a} onChange={setA} />}</Field>}
      {kind === "clearance" && <Field label={t("checks.b")}>{(id) => <PartSelect id={id} value={b} onChange={setB} />}</Field>}
      {(kind === "mass" || kind === "size") && picked.length > 0 && <Field label={t("checks.of")}>{(id) => (
        <select id={id} className="ui-input" value={only ? "1" : ""} onChange={(e) => setOnly(!!e.target.value)}><option value="">{t("checks.all")}</option><option value="1">{t("checks.picked", { n: picked.length })}</option></select>)}</Field>}
      {kind === "clearance" && number("clearance", "checks.min", "mm", 0.01, 20, 0.05)}
      {kind === "wall" && number("wall", "checks.min", "mm", 0.05, 50, 0.1)}
      {kind === "mass" && number("mass", "checks.max", "kg", 0.001, 1e5, 0.1)}
      {kind === "assembles" && <><p className="muted">{t("checks.assemblesHint")}</p>{number("assembles", "checks.min", "%", 1, 100, 1)}</>}
      {kind === "size" && <div className="checks-box" role="group" aria-label={t("checks.box")}>{["X", "Y", "Z"].map((axis, i) => <NumberInput key={axis} aria-label={`${t("checks.box")} ${axis}`} value={box[i]!} unit="mm" min={1} max={1e5} step={10} digits={1} onCommit={(v) => setBox(box.map((x, k) => (k === i ? v : x)))} />)}</div>}
      {kind === "strength" && (every.length ? <>
        <Field label={t("checks.study")}>{(id) => <select id={id} className="ui-input" value={study} onChange={(e) => setStudy(e.target.value)}>{every.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>}</Field>
        {number("strength", "checks.factor", "", 0.1, 100, 0.5)}
      </> : <p className="muted">{t("checks.noStudy")}</p>)}
      <Field label={t("checks.why")}>{(id) => <input id={id} className="ui-input" maxLength={300} placeholder={t("checks.whyPlaceholder")} value={why} onChange={(e) => setWhy(e.target.value)} />}</Field>
      <div className="checks-buttons"><Button variant="ghost" onClick={() => useChecks.setState({ adding: false })}>{t("ui.cancel")}</Button><Button type="submit" variant="primary" busy={busy} disabled={!ready}>{t("checks.save")}</Button></div>
    </form>
  );
}

export function ChecksActions() {
  const adding = useChecks((s) => s.adding), any = useStore((s) => Object.keys(s.document?.parts ?? {}).length > 0);
  return any ? <IconButton icon={Plus} label={t("checks.add")} pressed={adding} onClick={() => useChecks.setState({ adding: !adding })} /> : null;
}

export function ChecksPanel() {
  const { rows, counts, loaded, busy, adding } = useChecks(), parts = useStore((s) => Object.keys(s.document?.parts ?? {}).length);
  useEffect(() => { void refresh(); }, []);
  if (!loaded || !parts) return null;
  return (
    <>
      {adding && <NewCheck />}
      {!rows.length && !adding && <Empty title={t("checks.empty")}><p>{t("checks.emptyHint")}</p><Button icon={Plus} onClick={() => useChecks.setState({ adding: true })}>{t("checks.add")}</Button></Empty>}
      {rows.length > 0 && <>
        <ul className="checks-list" aria-label={t("checks.sum", counts)}>{rows.map((r) => <Item key={r.id} row={r} />)}</ul>
        {rows.some((r) => ["no_clash", "clearance", "wall", "assembles", "function"].includes(r.rule.kind)) && <Button variant={rows.some((r) => r.needs === "checks.run") ? "primary" : "default"} busy={busy} onClick={() => void measure(!rows.some((r) => r.needs === "checks.run"))}>{t(busy ? "checks.running" : "checks.again")}</Button>}
        <p className="muted checks-note">{t("checks.note")}</p>
      </>}
    </>
  );
}
