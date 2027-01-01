import { CheckCircle, MinusCircle, Question, XCircle } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button, type IconType } from "../../ui";
import { openSection, type Outcome, type Part, refresh, test, useChecks, waive } from "./state";
import "./checks.css";

const ICON: Record<Outcome, IconType> = { pass: CheckCircle, fail: XCircle, unknown: Question, skip: MinusCircle };
const ANSWER: Record<"yes" | "no" | "unknown", Outcome> = { yes: "pass", no: "fail", unknown: "unknown" };
const label = (s: Outcome) => t(s === "skip" ? "checks.final.skip" : `checks.status.${s}`);

/** Quitar un apartado pide el motivo: queda escrito en la respuesta. */
function Waive({ part }: { part: Part }) {
  const [why, setWhy] = useState<string | null>(null);
  if (part.waived) return <Button onClick={() => void waive(part.id, null)}>{t("checks.final.back")}</Button>;
  if (why === null) return <Button onClick={() => setWhy("")}>{t("checks.final.waive")}</Button>;
  return (
    <form className="checks-waive" onSubmit={(e) => { e.preventDefault(); if (why.trim()) void waive(part.id, why.trim()).then(() => setWhy(null)); }}
      onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setWhy(null); } }}>
      <input name="waive" className="ui-input" autoFocus maxLength={300} aria-label={t("checks.final.why")} placeholder={t("checks.final.why")} value={why} onChange={(e) => setWhy(e.target.value)} />
      <Button type="submit" disabled={!why.trim()}>{t("checks.save")}</Button>
    </form>
  );
}

function Section({ part }: { part: Part }) {
  const on = useChecks((s) => s.section === part.id), Icon = ICON[part.status];
  return (
    <li data-on={on || undefined}>
      <button type="button" className="checks-item" aria-expanded={on} onClick={() => openSection(part)}>
        <span className="checks-icon" data-status={part.status}><Icon size={16} weight={part.status === "pass" || part.status === "fail" ? "fill" : "regular"} aria-label={label(part.status)} /></span>
        <span className="checks-text"><strong>{t(`checks.section.${part.id}`)}</strong><span>{part.text}</span></span>
      </button>
      {on && <div className="checks-more">{part.notes.map((n) => <p key={n} className="muted">{n}</p>)}{(part.waived || part.status !== "skip") && <div><Waive part={part} /></div>}</div>}
    </li>
  );
}

export function FinalPanel() {
  const { final, testing, loaded } = useChecks(), parts = useStore((s) => Object.keys(s.document?.parts ?? {}).length);
  useEffect(() => { void refresh(); }, []);
  if (!loaded || !parts) return null;
  const go = <Button variant={!final || final.stale ? "primary" : "default"} busy={testing} onClick={() => void test()}>{t(testing ? "checks.final.running" : final ? "checks.final.again" : "checks.final.run")}</Button>;
  if (!final) return <><p className="muted checks-note">{t("checks.final.hint")}</p>{go}</>;
  const Icon = ICON[ANSWER[final.answer]];
  return (
    <>
      <p className="checks-answer" role="status" data-stale={final.stale || undefined}>
        <span className="checks-icon" data-status={ANSWER[final.answer]}><Icon size={20} weight={final.answer === "unknown" ? "regular" : "fill"} aria-hidden /></span><strong>{t(`checks.final.${final.answer}`)}</strong>
      </p>
      {final.stale && <p className="muted checks-note">{t("checks.final.stale")}</p>}
      <ul className="checks-list">{final.sections.map((p) => <Section key={p.id} part={p} />)}</ul>
      {go}
      <p className="muted checks-note">{t("checks.final.note")}</p>
    </>
  );
}
