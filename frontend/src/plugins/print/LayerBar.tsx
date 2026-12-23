import { Pause, Play, Printer, Stack, X } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { num, t } from "../../core/i18n";
import { IconButton, Segmented, Slider } from "../../ui";
import { SimBar } from "./Machine";
import { simulate, useSim } from "./sim";
import { closePath, openSlice, quiet, usePrint } from "./state";
import { COLORS } from "./toolpath";
import "./print.css";

export const LayerBar = () => (useSim((s) => s.motion !== null) ? <SimBar /> : <Layers />);

function Layers() {
  const { path, layer, only, slice, plate } = usePrint();
  const [playing, setPlaying] = useState(false);
  const count = path?.layers.length ?? 0;
  useEffect(() => {
    if (!playing || !count) return;
    // Todo el recorrido dura unos ocho segundos, tenga las capas que tenga.
    let raf = 0, last = performance.now(), at = usePrint.getState().layer;
    const step = (now: number) => {
      at += ((now - last) / 8000) * count;
      last = now;
      const next = Math.min(Math.floor(at), count - 1);
      if (next !== usePrint.getState().layer) usePrint.setState({ layer: next });
      if (next >= count - 1) setPlaying(false); else raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [playing, count]);
  if (!path || !slice) return null;
  const toggle = () => { if (!playing && layer >= count - 1) usePrint.setState({ layer: 0 }); setPlaying(!playing); };
  return (
    <div className="print-bar" data-plates={slice.plates.length > 1 || undefined}>
      {slice.plates.length > 1 && <Segmented label={t("print.plates")} value={String(plate)} onChange={(v) => { setPlaying(false); void openSlice(slice, Number(v)); }}
        options={slice.plates.map((_, i) => ({ value: String(i), label: t("print.plate", { i: i + 1 }) }))} />}
      <IconButton icon={playing ? Pause : Play} label={t(playing ? "print.pause" : "print.play")} onClick={toggle} />
      <Slider label={t("print.layers")} min={0} max={Math.max(count - 1, 1)} step={1} value={layer}
        onChange={(v) => { setPlaying(false); usePrint.setState({ layer: v }); }}
        format={(v) => `${t("print.layer", { i: v + 1, n: count })} · ${num(path.layers[v]?.[0] ?? 0)} mm`} />
      <IconButton icon={Stack} label={t("print.only")} pressed={only} onClick={() => usePrint.setState({ only: !only })} />
      <IconButton icon={Printer} label={t("print.sim")} onClick={() => void quiet(simulate())} />
      <ul className="print-legend">
        {Object.entries(slice.plates[plate]!.share).filter(([, v]) => v >= 0.005).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
          <li key={k}><i style={{ background: COLORS[k] }} />{t(`print.t.${k}`)} <span>{num(v * 100, 0)} %</span></li>
        ))}
      </ul>
      <IconButton icon={X} label={t("print.close")} onClick={closePath} />
    </div>
  );
}
