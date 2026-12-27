import { Baby, CaretRight, CheckCircle, HandPalm, Info, Question, Warning, WarningOctagon } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { run } from "../../core/api";
import { t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button, Empty, Field, type IconType, NumberInput, Segmented } from "../../ui";
import { type Context, look, refresh, review, type Risk, tell, useSafety } from "./state";
import "./safety.css";

const LEVEL: Record<Risk["level"], IconType> = { high: WarningOctagon, medium: Warning, low: Info };
const ICON: Partial<Record<string, IconType>> = { pinch: HandPalm, small_parts: Baby };
type Yes = "carries_load" | "holds_people" | "children" | "fixed" | "food" | "outdoors";
const ASK: Yes[] = ["carries_load", "holds_people", "children", "fixed", "food", "outdoors"];

/** Sí, No o «no lo sé», que es una respuesta y no un hueco: decide qué se puede afirmar. */
function Ask({ field, c }: { field: Yes; c: Context }) {
  const v = c[field], label = t(`safety.ask.${field}`);
  return (
    <div className="safety-ask" role="group" aria-label={label}>
      <span>{label}</span>
      <Segmented label={label} value={v === null ? "?" : v ? "y" : "n"} onChange={(x) => void tell({ [field]: x === "?" ? null : x === "y" })}
        options={[{ value: "y", label: t("safety.yes") }, { value: "n", label: t("safety.no") }, { value: "?", label: "?" }]} />
    </div>
  );
}

export function ContextPanel() {
  const { context: c, loaded } = useSafety();
  const [use, setUse] = useState<string | null>(null);
  useEffect(() => { void refresh(); }, []);
  if (!loaded || !c) return null;
  return (
    <>
      <textarea className="ui-input" name="safety-use" rows={2} maxLength={400} aria-label={t("safety.use")} placeholder={t("safety.usePlaceholder")} value={use ?? c.use}
        onChange={(e) => setUse(e.target.value)} onBlur={() => { if (use !== null && use !== c.use) void tell({ use }); setUse(null); }} />
      <div className="safety-asks">
        {ASK.map((k) => <Ask key={k} field={k} c={c} />)}
      </div>
      {(c.carries_load || c.holds_people) && <Field label={t("safety.load")} hint={t("safety.loadHint")}>{(id) => <NumberInput id={id} value={c.load_n} unit="N" min={0} max={1e7} step={10} digits={0} onCommit={(load_n) => void tell({ load_n })} />}</Field>}
      {c.children && <Field label={t("safety.age")}>{(id) => <NumberInput id={id} value={c.min_age} unit={t("safety.years")} min={0} max={99} step={1} digits={0} onCommit={(min_age) => void tell({ min_age })} />}</Field>}
      <Field label={t("safety.temp")} hint={t("safety.tempHint")}>{(id) => <NumberInput id={id} value={c.max_temp} unit="°C" min={-60} max={2000} step={5} digits={0} onCommit={(max_temp) => void tell({ max_temp })} />}</Field>
    </>
  );
}

function Item({ r }: { r: Risk }) {
  const { focus, noting } = useSafety(), on = focus === r.id, Icon = ICON[r.kind] ?? LEVEL[r.level], [text, setText] = useState(r.note);
  const save = () => { useSafety.setState({ noting: null }); void run("safety.note", { risk: r.id, note: text }).then(refresh); };
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => { if (on) ref.current?.scrollIntoView({ block: "nearest" }); }, [on]);
  return (
    <li ref={ref} data-on={on || undefined}>
      <button type="button" className="safety-item" aria-expanded={on} onClick={() => look(r)}>
        <span className="safety-icon" data-level={r.level}><Icon size={16} weight={r.handled ? "regular" : "fill"} aria-hidden /></span>
        <span><strong>{r.title}</strong>{r.handled ? <small>{r.note}</small> : <small>{t(`safety.level.${r.level}`)}</small>}</span>
        <CaretRight size={12} aria-hidden />
      </button>
      {on && (
        <div className="safety-more">
          <p>{r.why}</p>
          <dl>
            <dt>{t("safety.action")}</dt><dd>{r.action}</dd>
            <dt>{t("safety.test")}</dt><dd>{r.test}</dd>
            <dt>{t("safety.unknown")}</dt><dd>{r.unknown}</dd>
            <dt>{t("safety.basis")}</dt><dd>{r.basis}</dd>
          </dl>
          {noting === r.id ? (
            <form onSubmit={(e) => { e.preventDefault(); if (text.trim()) save(); }} onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); useSafety.setState({ noting: null }); } }}>
              <textarea className="ui-input" name="risk-note" rows={2} maxLength={500} autoFocus aria-label={t("safety.what")} placeholder={t("safety.whatPlaceholder")} value={text} onChange={(e) => setText(e.target.value)} />
              <div><Button type="submit" disabled={!text.trim()}>{t("safety.save")}</Button><Button variant="ghost" onClick={() => useSafety.setState({ noting: null })}>{t("ui.cancel")}</Button></div>
            </form>
          ) : r.handled ? <Button variant="ghost" onClick={() => void run("safety.note", { risk: r.id, handled: false }).then(refresh)}>{t("safety.reopen")}</Button>
            : <Button icon={CheckCircle} onClick={() => { setText(r.note); useSafety.setState({ noting: r.id }); }}>{t("safety.handle")}</Button>}
        </div>
      )}
    </li>
  );
}

export function RisksPanel() {
  const { report, loaded, busy, context } = useSafety(), parts = useStore((s) => Object.keys(s.document?.parts ?? {}).length);
  if (!loaded || !parts) return null;
  const missing = context ? [...ASK, "max_temp" as const].filter((k) => context[k] === null).length : 0;
  const open = report?.risks.filter((r) => !r.handled) ?? [], done = report?.risks.filter((r) => r.handled) ?? [];
  return (
    <>
      <Button variant={report && !report.stale ? "default" : "primary"} busy={busy} onClick={() => void review()}>{t(busy ? "safety.running" : report ? "safety.again" : "safety.run")}</Button>
      {!report && <p className="muted">{t("safety.hint")}</p>}
      {missing > 0 && <p className="safety-hint"><Question size={14} aria-hidden />{t("safety.missing", { n: missing })}</p>}
      {report?.stale && <p className="safety-stale"><Warning size={14} weight="fill" aria-hidden />{t("safety.stale")}</p>}
      {report && !open.length && <Empty title={t(done.length ? "safety.allDone" : "safety.none")}><p>{t("safety.noneHint")}</p></Empty>}
      {open.length > 0 && <ul className="safety-list" aria-label={t("safety.found", { n: open.length })}>{open.map((r) => <Item key={r.id} r={r} />)}</ul>}
      {done.length > 0 && <details className="safety-fold"><summary>{t("safety.done")} ({done.length})</summary><ul className="safety-list">{done.map((r) => <Item key={r.id} r={r} />)}</ul></details>}
      {report && <details className="safety-fold"><summary>{t("safety.blind")} ({report.not_checked.length})</summary><ul className="safety-blind">{report.not_checked.map((x) => <li key={x}>{x}</li>)}</ul></details>}
      {report && <p className="muted safety-foot">{t("safety.note")}</p>}
    </>
  );
}
