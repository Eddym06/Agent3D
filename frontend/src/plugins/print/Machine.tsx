/** La impresora en la escena, su barra de tiempo y lo que encontró la simulación. */
import { CaretRight, CheckCircle, Pause, Play, Printer as PrinterIcon, Warning as WarnIcon, X } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { num, t } from "../../core/i18n";
import { getScene, withScene } from "../../core/scene";
import { Button, IconButton, Segmented, Slider } from "../../ui";
import { Kit } from "../making/machines";
import { hasModel, loadPrinter } from "./catalog";
import { closeSim, purged, sample, seek, simulate, SPEEDS, type SimWarning, useSim } from "./sim";
import { duration, quiet, usePrint } from "./state";
import { COLORS, toolpathMesh } from "./toolpath";
import "./print.css";

/** Altura de la cama de la máquina que se está viendo, con Z = 0. */
let zero = 62;

/** Sin interfaz: dibuja la máquina y la mueve con el tiempo de la simulación. */
export function Machine() {
  const report = useSim((s) => s.report), motion = useSim((s) => s.motion), path = useSim((s) => s.path);
  useEffect(() => {
    if (!report || !motion || !path) return;
    const kit = new Kit(), ready = loadPrinter(kit, report.machine);
    const stop = withScene((scene) => {
      let gone = false, clean = () => {};
      void ready.then((printer) => {
        if (gone) return;
        const drawn = toolpathMesh(path), [w, d] = report.machine.bed, skip = purged(motion);
        zero = printer.zero;
        drawn.mesh.position.set(-report.machine.origin[0] - w / 2, -report.machine.origin[1] - d / 2, 0);
        printer.plate.add(drawn.mesh);
        const apply = () => { const s = sample(motion, useSim.getState().time); printer.move(s.at); drawn.part(skip, s.done, s.part); scene.invalidate(); };
        apply();
        const off = scene.addLayer("print.machine", printer.root), unsubscribe = useSim.subscribe(apply);
        const top = motion.layers.at(-1)![0], z = report.machine.structure === "corexy" ? zero - top / 2 : zero + 10 + top / 2, r = Math.max(w, d) * 1.95;
        void scene.flyTo(printer.closed ? { target: [0, 0, zero + 6], position: [r * 0.3, -r * 1.02, zero + 46] } : { target: [0, 0, z], position: [r * 0.5, -r * 0.88, z + r * 0.42] });
        clean = () => { unsubscribe(); off(); drawn.dispose(); };
      });
      return () => { gone = true; clean(); };
    });
    return () => { stop(); void ready.finally(() => kit.dispose()); };
  }, [report, motion, path]);
  return null;
}

const clock = (s: number) => { const v = Math.floor(s); return [Math.floor(v / 3600), Math.floor(v / 60) % 60, v % 60].map((x, i) => (i ? String(x).padStart(2, "0") : x)).join(":"); };

export function SimBar() {
  const { motion, time, playing, speed } = useSim(), [read, setRead] = useState(0);
  const total = motion?.end[motion.moves - 1] ?? 0;
  useEffect(() => {
    if (!playing) return;
    let raf = 0, last = performance.now();
    const step = (now: number) => {
      const s = useSim.getState(), next = Math.min(s.time + (Math.min(now - last, 100) / 1000) * s.speed, total);
      last = now;
      seek(next, next < total);
      if (next < total) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    // La cifra cambia cuatro veces por segundo: más deprisa no se lee.
    const slow = setInterval(() => setRead(useSim.getState().time), 250);
    return () => { cancelAnimationFrame(raf); clearInterval(slow); };
  }, [playing, total]);
  if (!motion) return null;
  const now = sample(motion, playing ? read : time);
  return (
    <div className="print-bar" data-sim>
      <IconButton icon={playing ? Pause : Play} label={t(playing ? "print.pause" : "print.play")} onClick={() => seek(!playing && time >= total ? 0 : time, !playing)} />
      <Slider label={t("print.simTime")} min={0} max={total} step={1} value={time} onChange={(v) => seek(v)} format={(v) => `${clock(v)} / ${clock(total)}`} />
      <Segmented label={t("print.simSpeed")} value={String(speed)} onChange={(v) => useSim.setState({ speed: Number(v) })} options={[...new Set([...SPEEDS, speed])].sort((a, b) => a - b).map((s) => ({ value: String(s), label: `${num(s, 1)}×` }))} />
      <p className="print-now"><i style={{ background: COLORS[now.kind] ?? "transparent" }} /><span>{t(`print.t.${now.kind}`)}</span><span className="mono">{t("print.simNow", { v: num(now.speed, 0), i: now.layer + 1, n: motion.layers.length })}</span></p>
      <IconButton icon={X} label={t("print.simClose")} onClick={closeSim} />
    </div>
  );
}

export function SimPanel() {
  const { report } = useSim(), slice = usePrint((s) => s.slice), [busy, setBusy] = useState(false);
  const go = async () => { setBusy(true); await quiet(simulate()); setBusy(false); };
  const show = (w: SimWarning) => {
    seek(Math.max(w.time_s - 0.01, 0));
    const { machine } = report!, [bw, bd] = machine.bed, core = machine.structure === "corexy";
    const at: [number, number, number] = [w.at[0] - machine.origin[0] - bw / 2, core ? w.at[1] - machine.origin[1] - bd / 2 : 0, zero + (core ? 0 : w.at[2])];
    void getScene()?.flyTo({ target: at, position: [at[0] + 110, at[1] - 230, at[2] + 70] });
  };
  if (!slice) return <p className="muted">{t("print.simNeeds")}</p>;
  if (!report) return <><p className="muted">{t("print.simHint")}</p><Button icon={PrinterIcon} busy={busy} onClick={() => void go()}>{t("print.sim")}</Button></>;
  const travel = report.time_by.travel ?? 0;
  return (
    <>
      {report.warnings.length === 0
        ? <p className="print-ok"><CheckCircle size={16} weight="fill" aria-hidden />{t("print.simClean")}</p>
        : <ul className="print-warnings">{report.warnings.map((w) => (
          <li key={w.code}><button type="button" data-level={w.level} onClick={() => show(w)}><WarnIcon size={16} weight="fill" aria-hidden /><span><strong>{w.message}</strong>{w.fix}<small>{t("print.simWhere", { i: w.layer, time: clock(w.time_s) })}</small></span><CaretRight size={14} aria-hidden /></button></li>
        ))}</ul>}
      <dl className="print-result">
        <div><dt>{t("print.simTotal")}</dt><dd>{duration(report.time_s)}</dd></div>
        {report.slicer_time_s && <div><dt>{t("print.simSlicer")}</dt><dd>{duration(report.slicer_time_s)}</dd></div>}
        <div><dt>{t("print.simTravel")}</dt><dd>{num((100 * travel) / report.time_s, 0)} %</dd></div>
        {report.print_speed_mm_s && <div><dt>{t("print.simPace")}</dt><dd>{num(report.print_speed_mm_s.typical, 0)} · {num(report.print_speed_mm_s.max, 0)} mm/s</dd></div>}
      </dl>
      <p className="muted"><span className="print-tip" tabIndex={0} data-tip={report.note}>{t(hasModel(report.machine.name) ? "print.simModel" : "print.simGeneric")}</span>{report.machine.assumed.length > 0 && ` ${t("print.simAssumed")}`}</p>
    </>
  );
}
