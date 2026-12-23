import { ArrowsClockwise, CheckCircle, DownloadSimple, Warning as WarnIcon, WarningOctagon } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { CommandError, run, runJob } from "../../core/api";
import { num, t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Button, Dialog, Empty, Field, Slider, Switch } from "../../ui";
import { checkKey, type Choice, duration, groupWarnings, include, included, isIncluded, type PartCheck, setSetup, sliceNow, usePrint } from "./state";
import "./print.css";

const quiet = (p: Promise<unknown>) => p.catch((e) => { if (!(e instanceof CommandError)) throw e; });

export function PartsPanel() {
  const all = useStore((s) => s.document?.parts);
  const face = useStore((s) => s.session?.selection.faces[0]);
  const selected = useStore((s) => s.session?.selection.parts);
  const choice = useStore((s) => s.document?.ext?.print) as Choice | undefined, layout = usePrint((s) => s.layout);
  const [busy, setBusy] = useState(false);
  const parts = Object.values(all ?? {}).filter((p) => p.visible), chosen = parts.filter((p) => isIncluded(p, choice)).length;
  const orient = async (params: object) => { setBusy(true); await run("print.orient", params); setBusy(false); };
  return (
    <>
      {parts.length > 1 && (
        <div className="print-pick">
          <span className="muted">{t("print.chosen", { n: chosen, all: parts.length })}</span>
          <Button variant="ghost" disabled={chosen === parts.length} onClick={() => void include([], "add")}>{t("print.all")}</Button>
          <Button variant="ghost" disabled={!chosen} onClick={() => void include([], "remove")}>{t("print.noneOf")}</Button>
        </div>
      )}
      <ul className="print-parts">
        {parts.map((p) => {
          const on = isIncluded(p, choice);
          return (
            <li key={p.id} data-off={!on || undefined} data-selected={selected?.includes(p.id) || undefined}>
              <button type="button" onClick={() => void run("view.select", { parts: [p.id] })}>{p.name}</button>
              {p.supply === "buy" && <small>{t("print.bought")}</small>}
              <Switch label={t("print.include", { what: p.name })} checked={on}
                onChange={() => void include([p.id], on ? "remove" : "add")} />
            </li>
          );
        })}
      </ul>
      {layout && !layout.fits && <p className="muted">{t("print.noFit")}</p>}
      <div className="print-row">
        <Button icon={ArrowsClockwise} busy={busy} disabled={!chosen} onClick={() => void orient({ parts: included() })}>{t("print.orient")}</Button>
      </div>
      {face ? <Button disabled={busy} onClick={() => void orient({ parts: [face.part], face: face.face })}>{t("print.face")}</Button>
        : <p className="muted">{t("print.faceHint")}</p>}
    </>
  );
}

const MATERIALS = ["pla", "petg", "abs", "nylon", "tpu"];

export function CheckPanel() {
  const { check, setup } = usePrint();
  const now = useStore(checkKey);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    const key = checkKey();
    setBusy(true);
    await quiet(runJob<{ parts: Record<string, PartCheck> }>("print.check", { parts: included(), material: setup.material || null, bed: usePrint.getState().bed })
      .then((r) => usePrint.setState({ check: { parts: r.parts, key } })));
    setBusy(false);
  };
  const found = groupWarnings(check?.parts ?? {}).sort((a, b) => (a.w.level === b.w.level ? 0 : a.w.level === "high" ? -1 : 1));
  const show = (part: string, faces: string[]) => {
    void run("view.select", faces.length ? { faces: faces.map((face) => ({ part, face })) } : { parts: [part] });
    void getScene()?.fit([part]);
  };
  return (
    <>
      <Field label={t("print.material")}>{(id) => (
        <select id={id} className="ui-input" value={setup.material} onChange={(e) => setSetup({ material: e.target.value })}>
          <option value="">{t("print.byPart")}</option>
          {MATERIALS.map((m) => <option key={m} value={m}>{m.toUpperCase()}</option>)}
        </select>
      )}</Field>
      {!check && <p className="muted">{t("print.checkHint")}</p>}
      {check && check.key !== now && <p className="print-stale">{t("print.stale")}</p>}
      {check && Object.values(check.parts).some((p) => p.material_assumed) && <p className="muted">{t("print.assumed")}</p>}
      {check && !found.length && <Empty title={t("print.clean")}><p><CheckCircle size={14} aria-hidden /> {t("print.cleanHint")}</p></Empty>}
      <ul className="print-warnings">
        {found.map(({ id, p, w, more }, i) => (
          <li key={id + w.code + w.message}>
            <button type="button" data-level={w.level} onClick={() => show(id, w.faces)}>
              {w.level === "high" ? <WarningOctagon size={16} weight="fill" aria-hidden /> : <WarnIcon size={16} weight="fill" aria-hidden />}
              <span><strong>{p.name}{more > 0 && ` ${t("print.more", { n: more })}`}</strong>{w.message}{/* El mismo consejo no se repite en cada pieza: se lee en la primera. */}{w.fix && found.findIndex((x) => x.w.fix === w.fix) === i && <small>{w.fix}</small>}</span>
            </button>
          </li>
        ))}
      </ul>
      <Button busy={busy} disabled={!included().length} onClick={() => void go()}>{t(check ? "print.again" : "print.run")}</Button>
    </>
  );
}

interface Slicer { available: boolean; download: { version: string; bytes: number } | null }
interface Profiles { bed: [number, number, number]; processes: string[]; filaments: string[]; default_process?: string; default_filament?: string[]; plates: string[]; default_plate: string }

export function SlicePanel() {
  const [slicer, setSlicer] = useState<Slicer | null>(null);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const refresh = () => run<Slicer>("print.slicer", {}, { quiet: true }).then((s) => s && setSlicer(s));
  useEffect(() => { void refresh(); }, []);
  if (!slicer) return <p className="muted">{t("shell.working")}</p>;
  if (slicer.available) return <SliceForm />;
  const install = async () => {
    setAsking(false);
    setBusy(true);
    await quiet(runJob("print.install_slicer", {}, { confirmed: true }));
    setBusy(false);
    void refresh();
  };
  return (
    <>
      <Empty title={t("print.noSlicer")}><p>{t("print.noSlicerHint")}</p>
        <Button icon={DownloadSimple} busy={busy} onClick={() => setAsking(true)}>{t("print.install")}</Button></Empty>
      <Dialog open={asking} onClose={() => setAsking(false)} title={t("print.installTitle", { v: slicer.download!.version })} actions={<>
        <Button onClick={() => setAsking(false)}>{t("ui.cancel")}</Button>
        <Button variant="primary" onClick={() => void install()}>{t("print.download")}</Button>
      </>}><p className="muted">{t("print.installBody", { mb: Math.round(slicer.download!.bytes / 1048576) })}</p></Dialog>
    </>
  );
}

function SliceForm() {
  const { setup, slice, path } = usePrint();
  const [search, setSearch] = useState("");
  const [found, setFound] = useState<{ name: string; vendor: string }[]>([]);
  const known = useRef(setup.printer);
  const [options, setOptions] = useState<Profiles | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const id = setTimeout(() => void run<{ printers: typeof found }>("print.profiles", { search }).then((r) => setFound(r?.printers ?? [])), 200);
    return () => clearTimeout(id);
  }, [search]);
  useEffect(() => {
    if (!setup.printer) return;
    void run<Profiles>("print.profiles", { printer: setup.printer }).then((r) => {
      if (!r) { setSetup({ printer: "" }); return; }
      setOptions(r);
      usePrint.setState({ bed: r.bed });
      const now = usePrint.getState().setup;
      setSetup({ process: r.processes.includes(now.process) ? now.process : r.default_process ?? "", filament: r.filaments.includes(now.filament) ? now.filament : r.default_filament?.[0] ?? "", bed: known.current === setup.printer && r.plates.includes(now.bed) ? now.bed : r.default_plate });
      known.current = setup.printer;
    });
  }, [setup.printer]);
  const select = (key: "process" | "filament" | "bed", label: string, list: string[], name = (x: string) => x) => (
    <Field label={label} wide>{(id) => (
      <select id={id} className="ui-input" value={setup[key]} onChange={(e) => setSetup({ [key]: e.target.value })}>
        {list.map((x) => <option key={x} value={x}>{name(x)}</option>)}
      </select>
    )}</Field>
  );
  return (
    <>
      <Field label={t("print.printer")} wide>{(id) => (
        <><input id={id} className="ui-input" list="print-printers" placeholder={t("print.search")} defaultValue={setup.printer}
          onChange={(e) => { setSearch(e.target.value); if (found.some((p) => p.name === e.target.value)) setSetup({ printer: e.target.value }); }} />
          <datalist id="print-printers">{found.map((p) => <option key={p.name} value={p.name} />)}</datalist></>
      )}</Field>
      {setup.printer && options && <>
        {select("process", t("print.quality"), options.processes)}
        {select("filament", t("print.filament"), options.filaments)}
        {select("bed", t("print.bed"), options.plates, (x) => t(`print.bed.${x.split(" ")[0]!.toLowerCase()}`))}
        <Field label={t("print.supports")}>{(id) => <Switch id={id} checked={setup.supports} onChange={(supports) => setSetup({ supports })} />}</Field>
        <Field label={t("print.infill")}>{() => <Slider label={t("print.infill")} min={0} max={100} step={5} value={setup.infill} format={(v) => `${v} %`} onCommit={(infill) => setSetup({ infill })} />}</Field>
      </>}
      <Button variant="primary" busy={busy} disabled={!setup.printer || !options || !included().length}
        onClick={async () => { setBusy(true); await quiet(sliceNow()); setBusy(false); }}>{t("print.go")}</Button>
      {slice && path && <>
        <dl className="print-result">
          {slice.time_s && <div><dt>{t("print.time")}</dt><dd>{duration(slice.time_s)}</dd></div>}
          <div><dt>{t("print.mass")}</dt><dd>{slice.filament_g ? `${num(slice.filament_g, 1)} g · ` : ""}{num(slice.filament_m, 1)} m</dd></div>
          <div><dt>{t("print.count")}</dt><dd>{slice.plates.map((p) => p.layers).join(" + ")}</dd></div>
          {slice.bed_temperature ? <div><dt>{t("print.bed")}</dt><dd>{num(slice.bed_temperature, 0)} °C</dd></div> : null}
          <div><dt>{t("print.supportShare")}</dt><dd>{num(Math.max(...slice.plates.map((p) => p.share.support ?? 0)) * 100, 0)} %</dd></div>
        </dl>
        <p className="muted">{t("print.estimate")}</p>
        <a className="ui-btn" href={slice.url} download><DownloadSimple size={16} aria-hidden />{t("print.save")}</a>
      </>}
    </>
  );
}
