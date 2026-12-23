import { ArrowCounterClockwise, ArrowSquareOut, CornersOut, CheckCircle, ArrowsInLineHorizontal, ArrowsOutLineHorizontal, Trash } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { run } from "../../core/api";
import { num, t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button, Field, IconButton, NumberInput, Segmented } from "../../ui";
import { usePrint } from "../print/state";
import { select } from "../viewer/state";
import { compare, type Coupon, conditionsNow, createCoupon, type Fit, focusOnBed, keyOf, type Kind, KINDS, onlyCoupon, record, refresh, setConditions, showPair, useFits } from "./state";
import "./fits.css";

const MATERIALS = ["pla", "petg", "abs", "nylon", "tpu"];
const VERDICT = { tight: ArrowsInLineHorizontal, matches: CheckCircle, loose: ArrowsOutLineHorizontal } as const;
const mm = (v: number) => num(v, 3);

/** El servidor escribe en español. Si hay texto propio en el idioma elegido, se usa; si no, el suyo. */
const own = (key: string, text: string, vars?: Record<string, string | number>) => { const s = t(key, vars); return s === key ? text : s; };

function Advice() {
  const { kind, advice } = useFits(), a = advice.find((x) => x.kind === kind);
  if (!a) return null;
  return (
    <div className="fits-advice">
      <p><b className="mono">{mm(a.clearance)}</b><span>{t("fits.perSide")}{(kind === "press" || kind === "turn") && <small>{t("fits.total", { n: mm(2 * a.clearance) })}</small>}</span>
        <em data-basis={a.basis}>{t(`fits.${a.basis}`)}</em>
        {a.measure && <IconButton icon={ArrowCounterClockwise} label={t("fits.forget")} onClick={() => void run("fits.forget", { measure: a.measure }).then(refresh)} />}</p>
      <small className="muted">{own(`fits.src.${a.basis === "suggested" ? a.kind : a.basis}`, a.source)}{a.url && <> <a href={a.url} target="_blank" rel="noreferrer">{t("fits.source")}<ArrowSquareOut size={12} aria-hidden /></a></>}</small>
    </div>
  );
}

function CouponBox({ coupon }: { coupon: Coupon }) {
  const [busy, setBusy] = useState(false), printer = coupon.printer || conditionsNow().printer;
  return (
    <div className="fits-coupon">
      <div className="fits-head"><strong>{t("fits.which")}</strong>
        <IconButton icon={CornersOut} label={t("fits.show")} onClick={() => { select(coupon.parts); focusOnBed(coupon.parts); }} />
        <IconButton icon={Trash} label={t("fits.remove")} onClick={() => void run("fits.remove_coupon", { coupon: coupon.id }).then(refresh)} /></div>
      <div className="fits-holes" role="group" aria-label={t("fits.which")}>
        {coupon.values.map((v, i) => (
          <button key={i} type="button" aria-pressed={coupon.worked === i + 1} aria-label={t("fits.hole", { n: i + 1, v: mm(v) })} disabled={busy || !printer.trim()}
            onClick={async () => { setBusy(true); await record(coupon, i + 1); setBusy(false); }}><b>{i + 1}</b><small className="mono">{mm(v)}</small></button>
        ))}
      </div>
      <small className="muted">{printer.trim() ? `${own(`fits.test.${coupon.kind}`, coupon.how_to_test)} ${t("fits.dots")}` : t("fits.needPrinter")}</small>
      <Button onClick={() => void onlyCoupon(coupon.parts)}>{t("fits.only")}</Button>
    </div>
  );
}

function Row({ f }: { f: Fit }) {
  const Icon = VERDICT[f.verdict], c = f.change;
  const show = () => {
    select([], f.faces);
    void showPair([f.a, f.b]);
  };
  return (
    <li>
      <button type="button" onClick={show}>
        <span data-verdict={f.verdict}><Icon size={16} aria-hidden /></span>
        <span className="fits-row"><strong>{f.a_name} · {f.b_name}</strong><span>{t(`fits.verdict.${f.verdict}`)}</span>
          {c && <span>{c.hole !== undefined ? t("fits.change", { h: mm(c.hole), s: mm(c.shaft!) }) : t(c.move_apart! > 0 ? "fits.changeFlat" : "fits.changeFlatLess", { n: mm(Math.abs(c.move_apart!)) })}</span>}
          {f.not_printed.length > 0 && <span className="fits-warn">{t("fits.notPrinted")}</span>}</span>
        <span className="fits-values mono"><span><small>{t("fits.today")}</small> {mm(f.today)}</span><span><small>{t("fits.want")}</small> {mm(f.recommended)}</span></span>
      </button>
    </li>
  );
}

export function FitsPanel() {
  const { kind, conditions, size, coupons, checked, busy } = useFits(), [making, setMaking] = useState(false);
  const slicer = usePrint((s) => s.setup.printer), picked = useStore((s) => s.session?.selection.parts) ?? [], linked = useStore((s) => Object.values(s.document?.joints ?? {}).some((j) => j.parent && j.type !== "fixed"));
  const [printer, setPrinter] = useState<string | null>(null);
  useEffect(() => { void refresh(); }, [slicer]);
  const coupon = coupons.filter((c) => c.kind === kind && !c.lost).at(-1);
  const pair = picked.length === 2;
  return (
    <>
      <Segmented<Kind> label={t("fits.kind")} value={kind} onChange={(k) => useFits.setState({ kind: k })} options={KINDS.map((k) => ({ value: k, label: t(`fits.${k}`) }))} />
      <p className="muted">{t(`fits.does.${kind}`)}</p>
      <Field label={t("fits.printer")} hint={t("fits.printerHint")}>{(id) => <input id={id} className="ui-input" placeholder={slicer || t("fits.printerNone")} maxLength={120} value={printer ?? conditions.printer}
        onChange={(e) => setPrinter(e.target.value)} onBlur={() => { if (printer !== null) setConditions({ printer: printer.trim() }); setPrinter(null); }} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />}</Field>
      <Field label={t("fits.material")}>{(id) => <select id={id} className="ui-input" value={conditions.material} onChange={(e) => setConditions({ material: e.target.value })}>{MATERIALS.map((m) => <option key={m} value={m}>{m.toUpperCase()}</option>)}</select>}</Field>
      <Field label={t("fits.layer")}>{(id) => <NumberInput id={id} value={conditions.layer_height} unit="mm" min={0.04} max={0.8} step={0.04} onCommit={(layer_height) => setConditions({ layer_height })} />}</Field>
      <Advice />
      {coupon && <CouponBox key={coupon.id} coupon={coupon} />}
      <Field label={t("fits.size")} hint={t("fits.sizeHint")}>{(id) => <NumberInput id={id} value={size} unit="mm" min={5} max={25} step={1} onCommit={(v) => useFits.setState({ size: v })} />}</Field>
      <Button busy={making} onClick={async () => { setMaking(true); await createCoupon(); setMaking(false); }}>{t(coupon ? "fits.another" : "fits.create")}</Button>
      <h3 className="fits-title">{t("fits.pairs")}</h3>
      {!pair && !linked ? <p className="muted">{t("fits.pairsHint")}</p>
        : <Button busy={busy} onClick={() => void compare(pair ? [...picked] : [])}>{t(pair ? "fits.compare" : "fits.compareAll")}</Button>}
      {checked && checked.key !== keyOf(conditionsNow()) && <p className="fits-warn">{t("fits.old")}</p>}
      {checked && (checked.rows.length ? <ul className="fits-list">{checked.rows.map((f, i) => <Row key={i} f={f} />)}</ul> : <p className="muted">{t("fits.none")}. {checked.empty[0]?.reason}</p>)}
    </>
  );
}
