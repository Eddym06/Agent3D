/** Dibuja las cotas y enseña la tarjeta de la medida en curso. */
import { FloppyDisk, X } from "@phosphor-icons/react";
import { useEffect } from "react";
import { Group } from "three";
import { num, t } from "../../core/i18n";
import { withScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Button, IconButton, Segmented } from "../../ui";
import { themed, useSettledTheme } from "../motion/theme";
import { digits, dimension, type Drawn, format, highlight, type Ink } from "./draw";
import { type Use, usesOf } from "./pick";
import { BENCHES, drop, save, setActive, setAngle, setUse, useMeasure } from "./state";
import "./measure.css";

const css = (name: string) => `rgb(${themed(name).join()})`;

function Scene() {
  const doc = useStore((s) => s.document), theme = useSettledTheme();
  const { hover, picks, reading, list, open, active } = useMeasure();
  useEffect(() => {
    if (!doc) return;
    return withScene((scene) => {
      const paper = css("--surface"), text = css("--text"), mine: Ink = { line: css("--accent"), paper, text }, ai: Ink = { line: css("--agent"), paper, text };
      const root = new Group(), drawn: Drawn[] = [];
      const put = (d: Drawn | null) => { if (d) { drawn.push(d); root.add(d.group); } };
      for (const m of list) if (m.status === "ok" && m.visible) put(dimension(m, m.refs, doc, scene, m.author === "agent" ? ai : mine, m.id === open));
      for (const p of picks) put(highlight(scene, doc, p.ref, mine, true));
      if (reading) put(dimension(reading, picks.map((p) => p.ref), doc, scene, mine, true));
      if (hover) put(highlight(scene, doc, hover.ref, mine, false));
      const off = scene.addLayer("measure", root);
      return () => { off(); drawn.forEach((d) => d.dispose()); };
    });
  }, [doc?.parts, doc?.geometries, hover, picks, reading, list, open, active, theme]);
  return null;
}

const LABEL: Record<Use, string> = { surface: "measure.use.surface", axis: "measure.use.axis", center: "measure.use.center" };

function Card() {
  const { active, picks, reading, error, angle, busy } = useMeasure();
  if (!active) return null;
  const extra: [string, string][] = [];
  if (reading) {
    if (reading.kind === "radius") extra.push([t("measure.radius"), `${num(reading.value!, digits(reading.value!))} mm`]);
    if (reading.parallel_mm !== undefined && Math.abs(reading.parallel_mm - (reading.value ?? 0)) > 1e-4) extra.push([t("measure.perpendicular"), `${num(reading.parallel_mm, digits(reading.parallel_mm))} mm`]);
    if (reading.delta_mm && reading.delta_mm.filter((v) => Math.abs(v) > 5e-4).length > 1) extra.push(["X · Y · Z", reading.delta_mm.map((v) => num(Math.abs(v), 2)).join(" · ")]);
    if (reading.kind === "distance" && reading.angle_deg !== undefined && reading.angle_deg > 0.005) extra.push([t("measure.angle"), `${num(reading.angle_deg, 2)}°`]);
    if (reading.kind === "angle" && reading.supplement_deg !== undefined) extra.push([t("measure.supplement"), `${num(reading.supplement_deg, 2)}°`]);
    if (reading.kind === "position") extra.push(["X · Y · Z", reading.points[0]!.map((v) => num(v, 2)).join(" · ")]);
  }
  return (
    <section className="measure-card" aria-label={t("measure.title")}>
      <header><h2>{t("measure.title")}</h2><IconButton icon={X} label={t("ui.close")} keys="Esc" onClick={() => setActive(false)} /></header>
      {picks.length > 0 && <ol className="measure-picks">{picks.map((p, i) => {
        const uses = usesOf(p.kind);
        return (
          <li key={JSON.stringify([p.ref.part, p.ref.face, p.ref.edge, p.ref.point])}>
            <span>{reading?.of[i] ?? "…"}</span>
            <IconButton icon={X} size={12} label={t("measure.drop")} onClick={() => drop(i)} />
            {picks.length === 2 && !angle && uses.length > 1 && <Segmented label={t("measure.take")} value={p.ref.use ?? "surface"} onChange={(u) => setUse(i, u)} options={uses.map((u) => ({ value: u, label: t(p.kind === "line" || p.kind === "circle" ? `${LABEL[u]}Edge` : LABEL[u]) }))} />}
          </li>
        );
      })}</ol>}
      {picks.length < 2 && <p className="muted">{t(picks.length ? "measure.second" : "measure.first")}</p>}
      {picks.length === 2 && <Segmented label={t("measure.what")} value={angle ? "angle" : "distance"} onChange={(v) => setAngle(v === "angle")} options={[{ value: "distance", label: t("measure.distance") }, { value: "angle", label: t("measure.angle") }]} />}
      {error && <p className="measure-error" role="alert">{error}</p>}
      {reading && (
        <div className="measure-out" aria-live="polite" data-busy={busy || undefined}>
          {reading.value !== null && <output>{picks.length === 1 && <small>{t(`measure.is.${reading.kind}`)}</small>}{format(reading)}</output>}
          {extra.length > 0 && <dl>{extra.map(([k, v]) => <div key={k}><dt>{k}</dt><dd className="mono">{v}</dd></div>)}</dl>}
          {reading.note && <p className="muted">{reading.note}</p>}
          <Button icon={FloppyDisk} variant="primary" onClick={() => void save()}>{t("measure.save")}</Button>
        </div>
      )}
    </section>
  );
}

export function Stage() {
  const mode = useStore((s) => s.session?.mode ?? "");
  return <>{BENCHES.includes(mode) && <Scene />}<Card /></>;
}
