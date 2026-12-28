/** Elegir máquina y programa, leer lo que encontró la simulación y moverse por ella. */
import { CaretRight, CheckCircle, FileCode, Pause, Play, Warning as WarnIcon, X } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { useShallow } from "zustand/react/shallow";
import { num, t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Button, Field, IconButton, NumberInput, Segmented, Slider, Switch } from "../../ui";
import "../print/print.css";
import { quiet } from "../print/state";
import { toWorld } from "./Stage";
import { choose, chosenPart, close, type CutWarning, load, seek, setSetup, simulate, SPEEDS, useCnc, type Zero } from "./state";
import "./cnc.css";

const EXTENSIONS = ".nc,.cnc,.ngc,.tap,.gcode", ZEROS: Zero[] = ["top_center", "top_corner", "bottom_center", "bottom_corner"];
const clock = (s: number) => { const v = Math.floor(s); return [Math.floor(v / 3600), Math.floor(v / 60) % 60, v % 60].map((x, i) => (i ? String(x).padStart(2, "0") : x)).join(":"); };

export function MachinePanel() {
  const machine = useCnc((s) => s.machine);
  return <Segmented label={t("cnc.machine")} value={machine} onChange={choose} options={[{ value: "print", label: t("cnc.print") }, { value: "mill", label: t("cnc.mill") }, { value: "laser", label: t("cnc.laser") }]} />;
}

export function ProgramPanel() {
  const { setup, busy, report, machine } = useCnc(useShallow((s) => ({ setup: s.setup, busy: s.busy, report: s.report, machine: s.machine }))), laser = machine === "laser", file = useRef<HTMLInputElement>(null), all = useStore((s) => s.document?.parts), selected = useStore((s) => s.session?.selection.parts[0]);
  const parts = Object.values(all ?? {}), part = chosenPart(setup, parts.map((p) => p.id), selected);
  return (
    <>
      {setup.file ? <p className="cnc-file"><FileCode size={16} aria-hidden /><span>{setup.fileName}</span><Button variant="ghost" onClick={() => file.current?.click()}>{t("cnc.change")}</Button></p>
        : <><p className="muted">{t(laser ? "cnc.hintLaser" : "cnc.hint")}</p><Button icon={FileCode} onClick={() => file.current?.click()}>{t("cnc.pick")}</Button></>}
      <input ref={file} type="file" name="program" hidden accept={EXTENSIONS} onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void quiet(load(f)); }} />
      {setup.file && (
        <>
          <Field label={t("cnc.part")}>{(id) => <select id={id} className="ui-input" value={part} onChange={(e) => setSetup({ part: e.target.value })}>{parts.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>}</Field>
          {laser ? (
            <>
              <Field label={t("cnc.kerf")}>{(id) => <NumberInput id={id} value={setup.kerf} min={0} max={5} unit="mm" empty={t("cnc.unknown")} onCommit={(x) => setSetup({ kerf: x || null })} />}</Field>
              <Field label={t("cnc.power")}>{(id) => <NumberInput id={id} value={setup.power} min={0} max={100} unit="%" empty={t("cnc.unknown")} onCommit={(x) => setSetup({ power: x || null })} />}</Field>
              <Field label={t("cnc.pace")}>{(id) => <NumberInput id={id} value={setup.pace} min={0} max={100000} unit="mm/min" empty={t("cnc.unknown")} onCommit={(x) => setSetup({ pace: x || null })} />}</Field>
            </>
          ) : <><Field label={t("cnc.zero")}>{(id) => (
            <select id={id} className="ui-input" value={setup.zero} onChange={(e) => setSetup({ zero: e.target.value as Zero | "" })}>
              <option value="">{t("cnc.zeroAuto")}</option>
              {ZEROS.map((z) => <option key={z} value={z}>{t(`cnc.z.${z}`)}</option>)}
            </select>
          )}</Field>
          <div className="cnc-stock" role="group" aria-label={t("cnc.stock")}>
            <span>{t("cnc.stock")}</span>
            {setup.stock.map((v, i) => <NumberInput key={i} aria-label={t("cnc.axis", { a: "XYZ"[i]! })} value={v} min={0} max={2000} empty={t("cnc.auto")} onCommit={(x) => setSetup({ stock: setup.stock.map((o, j) => (j === i ? x || null : o)) as typeof setup.stock })} />)}
          </div>
          <Field label={t("cnc.model")}>{(id) => <select id={id} className="ui-input" value={setup.model} onChange={(e) => setSetup({ model: e.target.value as typeof setup.model })}>{(["", "vertical", "gantry"] as const).map((m) => <option key={m} value={m}>{t(`cnc.m.${m || "auto"}`)}</option>)}</select>}</Field></>}
          <Button variant={report ? "default" : "primary"} busy={busy} disabled={!part} onClick={() => void simulate(part)}>{t(report ? "cnc.again" : laser ? "cnc.runLaser" : "cnc.run")}</Button>
        </>
      )}
    </>
  );
}

export function ResultPanel() {
  const { report, compare, inside, follow } = useCnc(useShallow((s) => ({ report: s.report, compare: s.compare, inside: s.inside, follow: s.follow })));
  if (!report) return null;
  const { match } = report, laser = report.kind === "laser", worst = laser ? Math.max(0, ...report.released.map((x) => Math.max(x.smaller_max_mm, x.bigger_max_mm))) : 0, assumed = [...report.assumed, ...(report.shapes.some((s) => s.assumed.length) ? ["tools"] : [])];
  const show = (w: CutWarning) => {
    useCnc.setState({ compare: false });
    seek(w.time_s);
    if (!w.at) return;
    const at = toWorld(report, w.at), r = Math.max(...report.stock) * 1.3;
    void getScene()?.flyTo({ target: at.toArray(), position: [at.x + r * 0.45, at.y - r * 1.2, at.z + r * 0.55] });
  };
  return (
    <>
      {report.warnings.length === 0 ? <p className="print-ok"><CheckCircle size={16} weight="fill" aria-hidden />{report.engrave ? t("cnc.engraved", { x: report.engrave }) : t(laser ? "cnc.cleanLaser" : "cnc.clean")}</p>
        : <ul className="print-warnings">{report.warnings.map((w) => (
          <li key={w.code + w.message}><button type="button" data-level={w.level} onClick={() => show(w)}><WarnIcon size={16} weight="fill" aria-hidden /><span><strong>{w.message}</strong>{w.fix}<small>{t("cnc.where", { n: w.line, time: clock(w.time_s) })}</small></span><CaretRight size={14} aria-hidden /></button></li>
        ))}</ul>}
      <dl className="print-result">
        <div><dt>{t("cnc.time")}</dt><dd>{clock(report.time_s)}</dd></div>
        <div><dt>{t("cnc.cutting")}</dt><dd>{num((100 * report.cutting_s) / report.time_s, 0)} %</dd></div>
        {laser ? <>
          {!report.engrave && <>
          <div><dt>{t("cnc.released")}</dt><dd>{report.released.length || t("cnc.none")}</dd></div>
          <div><dt>{t("cnc.off")}</dt><dd>{report.released.length ? `${num(worst, 2)} mm` : "–"}</dd></div>
          <div><dt>{t("cnc.cutLength")}</dt><dd>{num(report.cut_mm / 1000, 2)} m</dd></div>
          </>}
          {report.marked_mm > 0 && <div><dt>{t("cnc.marked")}</dt><dd>{num(report.marked_mm / 1000, 2)} m</dd></div>}
        </> : <>
        <div><dt>{t("cnc.removed")}</dt><dd>{num(report.removed_mm3 / 1000, 1)} cm³</dd></div>
        <div><dt>{t("cnc.gouge")}</dt><dd>{match.gouge_max_mm ? `${num(match.gouge_max_mm, 2)} mm` : t("cnc.none")}</dd></div>
        <div><dt>{t("cnc.left")}</dt><dd>{match.left_max_mm ? `${num(match.left_max_mm, 2)} mm` : t("cnc.none")}</dd></div></>}
      </dl>
      {!laser && <div className="cnc-compare"><span>{t("cnc.compare")}</span><Switch label={t("cnc.compare")} checked={compare} onChange={(v) => useCnc.setState({ compare: v, playing: false })} /></div>}
      {report.machine.model === "vertical" && <>
        <div className="cnc-compare"><span>{t("cnc.inside")}</span><Switch label={t("cnc.inside")} checked={inside} onChange={(v) => useCnc.setState({ inside: v })} /></div>
        {report.tool_changes > 0 && <div className="cnc-compare"><span>{t("cnc.follow")}</span><Switch label={t("cnc.follow")} checked={follow} onChange={(v) => useCnc.setState({ follow: v })} /></div>}
      </>}
      {compare && <p className="muted">{t("cnc.legend")} {match.left_mm3 > 0 && t("cnc.legendLeft")}</p>}
      <p className="muted">{assumed.length > 0 && `${t("cnc.assumed", { what: assumed.map((a) => t(`cnc.a.${a}`)).join(", ") })} `}<span className="print-tip" tabIndex={0} data-tip={report.note}>{t("cnc.note")}</span></p>
    </>
  );
}

export function ToolsPanel() {
  const report = useCnc((s) => s.report), setup = useCnc((s) => s.setup);
  if (!report?.shapes.length) return null;
  return (
    <>
      <ul className="cnc-tools">{report.shapes.map((s) => {
        const guessed = s.assumed.includes("diameter");
        return (
          <li key={s.number}><strong>T{s.number}</strong><span>{t(`cnc.t.${s.type}`)}</span>
            {guessed || setup.diameters[s.number] ? <NumberInput aria-label={t("cnc.diameter", { n: s.number })} unit="mm" min={0.05} max={200} value={setup.diameters[s.number] ?? s.diameter} onCommit={(v) => setSetup({ diameters: { ...setup.diameters, [s.number]: v } })} /> : <span className="mono">Ø {num(s.diameter, 2)} mm</span>}
            <span className="mono">{clock(report.tools.find((x) => x.tool === s.number)?.time_s ?? 0)}</span></li>
        );
      })}</ul>
      {report.shapes.some((s) => s.assumed.includes("diameter")) && <p className="muted">{t("cnc.toolHint")}</p>}
    </>
  );
}

export function CutBar() {
  // El tiempo cambia en cada fotograma. En marcha, la barra lo lee ocho veces por segundo y no se rehace con cada uno.
  const { cut, code, time, playing, speed, report } = useCnc(useShallow((s) => ({ cut: s.cut, code: s.code, time: s.playing ? null : s.time, playing: s.playing, speed: s.speed, report: s.report }))), [read, setRead] = useState(0);
  // La línea cambia ocho veces por segundo: más deprisa no se lee.
  useEffect(() => { if (!playing) return; const timer = setInterval(() => setRead(useCnc.getState().time), 125); setRead(useCnc.getState().time); return () => clearInterval(timer); }, [playing]);
  if (!cut) return null;
  const total = cut.total, laser = report?.kind === "laser", shown = time ?? read, now = cut.sample(shown);
  return (
    <div className="print-bar cnc-bar">
      <IconButton icon={playing ? Pause : Play} label={t(playing ? "cnc.pause" : "cnc.play")} onClick={() => { useCnc.setState({ compare: false }); const at = useCnc.getState().time; seek(!playing && at >= total ? 0 : at, !playing); }} />
      <Slider label={t("cnc.time")} min={0} max={total} step={0.1} value={Math.min(shown, total)} onChange={(v) => { useCnc.setState({ compare: false }); seek(v); }} format={(v) => `${clock(v)} / ${clock(total)}`} />
      <Segmented label={t("cnc.speed")} value={String(speed)} onChange={(v) => useCnc.setState({ speed: Number(v) })} options={[...new Set([...SPEEDS, speed])].sort((a, b) => a - b).map((s) => ({ value: String(s), label: `${num(s, 1)}×` }))} />
      <p className="cnc-now" aria-label={t("cnc.line")}><span className="mono">{now.line}</span><code>{code[now.line - 1]?.trim()}</code><span className="mono">{laser ? t("cnc.beam", { p: num(now.kind === "cut" ? (100 * Math.abs(now.spin)) / (report?.machine.max_s ?? 1000) : 0, 0) }) : `T${now.tool}`} · {now.kind === "cut" ? t("cnc.cut", { v: num(now.feed, 0) }) : t(now.kind === "change" ? "cnc.swap" : `cnc.${now.kind}`)}{now.coolant ? ` · ${t(now.coolant === 2 ? "cnc.mist" : "cnc.flood")}` : ""}</span></p>
      <IconButton icon={X} label={t("cnc.close")} onClick={close} />
    </div>
  );
}
