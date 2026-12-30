/** Buscar la mejor impresión: tres opciones reales para elegir, y llevar la elegida al programa de la persona. */
import { ArrowSquareOut, Check, DownloadSimple, Eye, MagnifyingGlass, Warning as WarnIcon } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { run } from "../../core/api";
import { num, t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Button, Field, IconButton, MenuButton, NumberInput } from "../../ui";
import { NeedSlicer, PrinterField } from "./Printer";
import { chosenOption, duration, explore, GOALS, include, included, inPlastic, loadOptions, openOption, type Option, quiet, setSetup, usePrint } from "./state";
import "./print.css";

export const BestPanel = () => <><EmptyBed /><NeedSlicer><Best /></NeedSlicer></>;

/** Aunque falte el laminador: si no, se ve una cama vacía sin saber por qué. */
function EmptyBed() {
  const empty = useStore(() => included().length === 0 && inPlastic().length > 0);
  return empty && <>
    <p className="muted">{t("print.emptyBed")}</p>
    <Button onClick={() => void include(inPlastic(), "add")}>{t("print.inPlastic")}</Button>
  </>;
}

function Best() {
  const { setup, found, option } = usePrint(), [busy, setBusy] = useState(false), chosen = useStore(chosenOption);
  const parts = useStore((s) => s.document?.parts), any = useStore(() => included().length > 0);
  useEffect(() => { void loadOptions(); }, [parts]);
  const go = async () => { setBusy(true); await quiet(explore()); setBusy(false); };
  const show = (part: string, faces: string[]) => {
    void run("view.select", faces.length ? { faces: faces.map((face) => ({ part, face })) } : { parts: [part] });
    void getScene()?.fit([part]);
  };
  return (
    <>
      <PrinterField />
      <Field label={t("print.goal")}>{(id) => (
        <select id={id} className="ui-input" value={setup.goal} onChange={(e) => setSetup({ goal: e.target.value })}>
          {GOALS.map((g) => <option key={g} value={g}>{t(`print.goal.${g}`)}</option>)}
        </select>
      )}</Field>
      <Field label={t("print.maxHours")}>{(id) => (
        <NumberInput id={id} value={setup.hours || null} min={0} max={1000} step={0.5} digits={1} unit="h" empty={t("print.noLimit")} onCommit={(hours) => setSetup({ hours })} />
      )}</Field>
      <Button variant={found?.options.length && !found.stale ? "default" : "primary"} icon={MagnifyingGlass} busy={busy} disabled={!setup.printer || !any} onClick={() => void go()}>{t(found?.options.length ? "print.findAgain" : "print.find")}</Button>
      {any && !found?.options.length && <p className="muted">{t("print.findHint")}</p>}
      {found && found.options.length > 0 && <>
        {found.stale && <p className="print-stale">{t("print.optionsStale")}</p>}
        {!found.within_limits && <p className="print-stale">{t("print.overAll")}</p>}
        {found.other_material.length > 0 && <p className="print-stale">{t("print.otherMaterial", { n: found.other_material.length, what: found.other_material[0]! })}</p>}
        <fieldset className="print-options" disabled={found.stale}>
          <legend className="sr-only">{t("print.best")}</legend>
          {found.options.map((o) => <Row key={o.id} o={o} open={o.id === option} chosen={o.id === chosen} show={show} />)}
        </fieldset>
        <p className="muted"><span className="print-tip" tabIndex={0} data-tip={found.note}>{t("print.estimated")}</span> {t(`print.basis.${found.strength_basis}`)}</p>
        {found.shape_ideas.length > 0 && (
          <div className="print-ideas"><h3>{t("print.ideas")}</h3>
            <ul>{found.shape_ideas.map((i) => <li key={i.part + i.text}><span><b>{i.name}.</b> {i.text}</span><IconButton icon={Eye} label={t("print.showFaces")} onClick={() => show(i.part, i.faces)} /></li>)}</ul>
          </div>
        )}
        <details className="print-tested"><summary>{t("print.tested", { n: found.tested.length })}</summary>
          <table><thead><tr><th>{t("print.layerMm")}</th><th>{t("print.walls")}</th><th>{t("print.infill")}</th><th>{t("print.time")}</th><th>g</th><th>{t("print.strengthShort")}</th></tr></thead>
            <tbody>{found.tested.map((x, i) => <tr key={i}><td>{num(x.layer_height, 2)}</td><td>{x.walls}</td><td>{x.infill} %</td><td>{x.time_s ? duration(x.time_s) : "—"}</td><td>{x.filament_g === null ? "—" : num(x.filament_g, 0)}</td><td>{x.strength ?? "—"}</td></tr>)}</tbody></table>
        </details>
      </>}
    </>
  );
}

function Row({ o, open, chosen, show }: { o: Option; open: boolean; chosen: boolean; show: (part: string, faces: string[]) => void }) {
  const programs = usePrint((s) => s.programs), [busy, setBusy] = useState(false);
  const use = async () => { setBusy(true); await run("print.choose", { option: o.id }); setBusy(false); };
  return (
    <div className="print-option" data-open={open || undefined}>
      <label>
        <input type="radio" name="print-option" checked={open} onChange={() => void quiet(openOption(o))} />
        <strong>{t(`print.kind.${o.kind}`)}{chosen && <Check size={14} weight="bold" role="img" aria-label={t("print.inUse")} />}</strong>
        <span className="mono">{duration(o.time_s)} · {num(o.filament_g, 0)} g</span>
        <span className="print-power"><small>{t("print.strength", { n: o.strength })}</small><span className="print-meter"><i style={{ transform: `scaleX(${o.strength / 100})` }} /></span></span>
      </label>
      {open && <div className="print-detail">
        <p>{o.why}</p>
        <p className="muted">{t("print.with", { layer: num(o.layer_height, 2), walls: o.walls, infill: o.infill })}{" · "}{o.supports ? t("print.withSupports", { g: num(o.support_g, 1) }) : t("print.noSupports")}{o.slice.plates.length > 1 && ` · ${t("print.nPlates", { n: o.slice.plates.length })}`}</p>
        {o.warnings.length > 0 && <ul className="print-warnings">
          {o.warnings.map((w) => <li key={w.part + w.code}><button type="button" data-level={w.level} onClick={() => show(w.part, w.faces)}><WarnIcon size={16} weight="fill" aria-hidden /><span><strong>{w.name}{w.count > 1 && ` × ${w.count}`}</strong>{w.message}</span></button></li>)}
        </ul>}
        <div className="print-actions">
          {chosen ? <span className="muted">{t("print.inUse")}</span> : <Button variant="primary" busy={busy} onClick={() => void use()}>{t("print.use")}</Button>}
          {programs.length > 0 && <MenuButton icon={ArrowSquareOut} items={programs.map((p) => ({ label: p.keeps_settings ? p.name : t("print.onlyParts", { name: p.name }), run: () => void run("print.open", { program: p.id, slice: o.id }) }))}>{t("print.openIn")}</MenuButton>}
          <a className="ui-btn" data-icon href={o.slice.url} download aria-label={t("print.save")} data-tip={t("print.save")}><DownloadSimple size={16} aria-hidden /></a>
        </div>
      </div>}
    </div>
  );
}
