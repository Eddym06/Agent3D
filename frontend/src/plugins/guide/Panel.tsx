import { BookOpen, Check, WarningCircle } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { run } from "../../core/api";
import { t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button, Field, IconButton, Segmented } from "../../ui";
import { select } from "../viewer/state";
import { assign, chosen, later, openGuide, type Purchase, type Row, SUPPLIES, type Supply, useGuide } from "./state";
import { missingText, supplyName } from "./words";
import "./guide.css";

function Text({ label, hint, value, max, type, onCommit }: { label: string; hint?: string; value: string; max: number; type?: "url"; onCommit: (v: string) => void }) {
  const [text, setText] = useState<string | null>(null);
  const done = () => { if (text !== null && text.trim() !== value) onCommit(text.trim()); setText(null); };
  return (
    <Field label={label} hint={hint}>{(id) => <input id={id} className="ui-input" type={type ?? "text"} placeholder={hint} maxLength={max} value={text ?? value} onChange={(e) => setText(e.target.value)} onBlur={done}
      onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); if (e.key === "Escape") { e.stopPropagation(); setText(null); } }} />}</Field>
  );
}

const BLANK: Purchase = { spec: "", supplier: "", reference: "", url: null };

/** Decide de una vez lo elegido en la lista, en el árbol o en el visor. */
function Assign({ parts }: { parts: string[] }) {
  const all = useStore((s) => s.document?.parts)!;
  const own = parts.map((p) => all[p]!), first = own[0]!;
  const supply = own.every((p) => (p.supply ?? null) === (first.supply ?? null)) ? ((first.supply ?? null) as Supply | null) : undefined;
  const same = own.every((p) => JSON.stringify(p.purchase ?? null) === JSON.stringify(first.purchase ?? null)), bought = (first.purchase ?? BLANK) as Purchase;
  const key = parts.join(), save = (p: Partial<Purchase>) => void run("guide.set_purchase", { parts, ...p });
  return (
    <div className="guide-assign">
      <p><strong>{parts.length === 1 ? first.name : t("guide.picked", { n: parts.length })}</strong></p>
      <Segmented<string> label={t("guide.how")} value={supply ?? ""} onChange={(v) => void assign(parts, v as Supply)} options={SUPPLIES.map((s) => ({ value: s, label: supplyName(s) }))} />
      {supply === "buy" && (same ? (
        <>
          <Text key={`${key}s`} label={t("guide.spec")} hint={t("guide.specHint")} value={bought.spec} max={300} onCommit={(spec) => save({ spec })} />
          <Text key={`${key}p`} label={t("guide.supplier")} value={bought.supplier} max={120} onCommit={(supplier) => save({ supplier })} />
          <Text key={`${key}r`} label={t("guide.reference")} value={bought.reference} max={120} onCommit={(reference) => save({ reference })} />
          <Text key={`${key}u`} label={t("guide.url")} hint="https://" type="url" value={bought.url ?? ""} max={500} onCommit={(url) => save({ url })} />
        </>
      ) : <p className="muted">{t("guide.differ")}</p>)}
    </div>
  );
}

function Line({ row, picked }: { row: Row; picked: Set<string> }) {
  const on = row.parts.every((p) => picked.has(p)), p = row.proposal, warn = row.missing.filter((m) => m !== "supply");
  return (
    <li>
      <button type="button" className="guide-line" aria-pressed={on} onClick={(e) => select(row.parts, [], e.ctrlKey || e.metaKey || e.shiftKey ? "toggle" : "set")}>
        <span className="mono">{row.quantity}</span>
        <span><span title={row.name}>{row.name}</span>
          {p && <small data-proposal data-tip={t(`guide.why.${p.why}`)}>{t("guide.proposed", { what: supplyName(p.supply).toLowerCase() })}</small>}
          {row.supply === "buy" && row.purchase?.spec && <small>{row.purchase.spec}</small>}
          {warn.length > 0 && <small className="guide-warn">{warn.map((m) => t(`guide.rowMissing.${m}`)).join(". ")}</small>}</span>
      </button>
      {p && <IconButton icon={Check} label={t("guide.acceptOne", { what: supplyName(p.supply).toLowerCase() })} onClick={() => void run("guide.accept", { parts: row.parts })} />}
    </li>
  );
}

export function GuidePanel() {
  const data = useGuide((s) => s.data), doc = useStore((s) => s.document);
  useStore((s) => s.session?.selection);
  useEffect(later, [doc?.parts, doc?.steps, doc?.cables, doc?.joints, doc?.annotations, doc?.ext]);
  if (!data) return <p className="muted">{t("shell.working")}</p>;
  const parts = chosen(), picked = new Set(parts), { summary, edition } = data, gaps = data.missing.filter((m) => m.code !== "supply");
  return (
    <>
      <Button variant="primary" icon={BookOpen} onClick={openGuide}>{t("guide.open")}</Button>
      {edition.stale && <p className="guide-warn"><WarningCircle size={14} weight="fill" aria-hidden />{t("guide.stale")}</p>}
      {summary.proposed > 0 && <div className="guide-proposals"><span>{t("guide.proposals", { n: summary.proposed })}</span><Button onClick={() => void run("guide.accept", {})}>{t("guide.acceptAll")}</Button></div>}
      {parts.length ? <Assign parts={parts} /> : <p className="muted">{t("guide.pick")}</p>}
      {(["undecided", ...SUPPLIES] as const).map((k) => data.groups[k].length > 0 && (
        <section key={k} className="guide-group"><h3>{t(`guide.sec.${k}`)}</h3><ul>{data.groups[k].map((r) => <Line key={r.parts[0]} row={r} picked={picked} />)}</ul></section>
      ))}
      {gaps.length > 0 && <section className="guide-group"><h3>{t("guide.missing")}</h3><ul className="guide-gaps">{gaps.map((m) => <li key={m.code}>{missingText(m, 2)}</li>)}</ul></section>}
    </>
  );
}
