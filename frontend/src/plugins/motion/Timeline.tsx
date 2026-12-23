/** Franja inferior: transporte y gráficas de fuerza y par, sincronizadas entre sí y con la escena. */
import { ChartLine, Pause, Play, X } from "@phosphor-icons/react";
import { useEffect, useMemo, useRef } from "react";
import uPlot from "uplot";
import "uplot/dist/uPlot.min.css";
import { num, t } from "../../core/i18n";
import { Draft, IconButton, Segmented, Slider } from "../../ui";
import { lastTime, locate, type Run, seriesOf, valueAt } from "./result";
import { closeRun, pause, seek, SPEEDS, togglePlay, useMotion } from "./state";
import { useSettledTheme } from "./theme";
import "./motion.css";

interface Line { joint: string; name: string; values: Float32Array }

/** Las cuatro juntas con más carga, siempre en el mismo orden y con el mismo color en las dos gráficas. */
function lines(run: Run, key: string): Line[] {
  const keep = new Set(run.summary.joints.toSorted((a, b) => b.peak_force_N - a.peak_force_N).slice(0, 4).map((j) => j.id));
  return run.summary.joints.filter((j) => keep.has(j.id)).flatMap((j) => {
    const values = seriesOf(run, j.id, key);
    return values ? [{ joint: j.id, name: j.name, values }] : [];
  });
}

const read = (v: number) => num(v, Math.abs(v) < 0.1 ? 3 : 2);
const clock = (s: number) => new Intl.NumberFormat(document.documentElement.lang || "es", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(s);

const token = (el: Element, name: string) => {
  const probe = document.createElement("i");
  probe.style.color = `var(${name})`;
  el.append(probe);
  const c = getComputedStyle(probe).color;
  probe.remove();
  return c;
};

function Chart({ run, channel, title, unit }: { run: Run; channel: string; title: string; unit: string }) {
  const host = useRef<HTMLDivElement>(null);
  const theme = useSettledTheme();
  const chosen = useMotion((s) => s.joint);
  const data = useMemo(() => lines(run, channel), [run, channel]);
  const at = useMotion((s) => s.hover ?? s.time);
  const place = locate(run.times, at);
  useEffect(() => {
    const el = host.current!, end = lastTime(run);
    const muted = token(el, "--text-muted"), grid = token(el, "--border"), font = `11px ${getComputedStyle(document.documentElement).getPropertyValue("--font-mono")}`;
    const head = document.createElement("div");
    head.className = "motion-head";
    let over = false;
    const plot = new uPlot({
      width: el.clientWidth || 300, height: el.clientHeight || 110, legend: { show: false }, padding: [6, 16, 0, 0],
      scales: { x: { time: false, range: [0, end] }, y: { range: (_, lo, hi) => { const top = hi - Math.min(lo, 0) || 1; return [Math.min(lo, 0), hi + top * 0.08]; } } },
      cursor: { sync: { key: "motion" }, y: false, drag: { setScale: false, x: false, y: false }, points: { size: 7, width: 2 } },
      axes: [
        { stroke: muted, font, size: 22, gap: 3, space: 60, grid: { show: false }, ticks: { show: false }, values: (_, v) => v.map((x) => `${num(x, 2)} s`) },
        { stroke: muted, font, size: 50, gap: 4, space: 28, grid: { stroke: grid, width: 1 }, ticks: { show: false }, values: (_, v) => v.map((x) => num(x, 3)) },
      ],
      series: [{}, ...data.map((d, i) => ({ stroke: token(el, `--motion-${i + 1}`), width: chosen && chosen !== d.joint ? 1.25 : 2, alpha: chosen && chosen !== d.joint && data.some((x) => x.joint === chosen) ? 0.35 : 1, points: { show: false } }))],
      hooks: {
        setCursor: [(u) => { if (over && u.cursor.idx != null) useMotion.setState({ hover: u.data[0]![u.cursor.idx]! }); }],
        ready: [(u) => {
          u.over.append(head);
          u.over.addEventListener("pointerenter", () => { over = true; });
          u.over.addEventListener("pointerleave", () => { over = false; useMotion.setState({ hover: null }); });
          const go = (e: PointerEvent) => { pause(); seek(u.posToVal(e.clientX - u.over.getBoundingClientRect().left, "x")); };
          u.over.addEventListener("pointerdown", (e) => { u.over.setPointerCapture(e.pointerId); go(e); });
          u.over.addEventListener("pointermove", (e) => { if (e.buttons & 1) go(e); });
        }],
      },
    }, [run.times, ...data.map((d) => d.values)] as unknown as uPlot.AlignedData, el);
    const move = () => { head.style.transform = `translateX(${plot.valToPos(useMotion.getState().time, "x")}px)`; };
    move();
    const off = useMotion.subscribe((s, p) => { if (s.time !== p.time) move(); });
    const size = new ResizeObserver(() => { if (el.clientWidth) { plot.setSize({ width: el.clientWidth, height: el.clientHeight }); move(); } });
    size.observe(el);
    return () => { off(); size.disconnect(); plot.destroy(); };
  }, [run, data, theme, chosen]);
  return (
    <figure className="motion-chart">
      <figcaption><strong>{title}</strong> <small>{unit}</small>
        <ul>{data.map((d, i) => (
          <li key={d.joint} data-dim={(chosen && chosen !== d.joint && data.some((x) => x.joint === chosen)) || undefined}><i style={{ background: `var(--motion-${i + 1})` }} /><span title={d.name}>{d.name}</span><b>{read(valueAt(d.values, place))}</b></li>
        ))}</ul>
      </figcaption>
      <div ref={host} className="motion-plot" role="img" aria-label={t("motion.chartLabel", { what: title, unit })} />
    </figure>
  );
}

export function Timeline() {
  const run = useMotion((s) => s.run);
  const { playing, time, speed, charts, hover } = useMotion();
  if (!run) return null;
  const end = lastTime(run), plotted = run.summary.joints.length > 0;
  return (
    <div className="motion-time" onKeyDown={(e) => { if (e.key === "Home") seek(0); else if (e.key === "End") seek(end); }}>
      <div className="motion-bar">
        <IconButton icon={playing ? Pause : Play} label={t(playing ? "motion.pause" : "motion.play")} keys={t("shell.keySpace")} size={18} onClick={togglePlay} />
        <Slider label={t("motion.time")} min={0} max={end} step={end / 1000} value={time} onChange={(v) => { pause(); seek(v); }}
          format={() => `${clock(time)} / ${clock(end)} s`} />
        <Segmented label={t("motion.speed")} value={String(speed)} options={SPEEDS.map((v) => ({ value: v, label: `${num(Number(v))}×` }))} onChange={(v) => useMotion.setState({ speed: Number(v) })} />
        {run.summary.draft && <Draft />}
        {plotted && <IconButton icon={ChartLine} label={t("motion.charts")} pressed={charts} onClick={() => useMotion.setState({ charts: !charts })} />}
        <IconButton icon={X} label={t("motion.close")} onClick={closeRun} />
      </div>
      {charts && plotted && <div className="motion-charts" data-hover={hover !== null || undefined}>
        <Chart run={run} channel="force" title={t("motion.force")} unit="N" />
        <Chart run={run} channel="torque" title={t("motion.torque")} unit="N·m" />
      </div>}
    </div>
  );
}
