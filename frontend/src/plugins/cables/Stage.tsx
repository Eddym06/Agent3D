import { ArrowUUpLeft, Check, X } from "@phosphor-icons/react";
import { useEffect } from "react";
import { Group, Mesh, MeshStandardMaterial } from "three";
import { num, t } from "../../core/i18n";
import { withScene } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { Button, Field, IconButton, NumberInput, Segmented } from "../../ui";
import { themedHex, useSettledTheme } from "../motion/theme";
import { bead, bundle } from "./layer";
import { curve, tightest, total } from "./path";
import { cableOf, finish, type Kind, patchTrace, pointWorld, spotWorld, stop, type Trace, traceCurve, undoPoint, useCables, usual } from "./state";
import { Tube } from "./tube";
import "./cables.css";

function Scene() {
  const doc = useStore((s) => s.document) as Doc | null, theme = useSettledTheme(), { open, point, trace, placing } = useCables();
  const mode = useStore((s) => s.session?.mode);

  useEffect(() => {
    if (!doc || !Object.keys(doc.cables).length) return;
    return withScene((scene) => {
      const b = bundle(doc, { accent: themedHex("--accent"), danger: themedHex("--danger") }, open), off = scene.addLayer("cables", b.group);
      return () => { off(); b.dispose(); };
    });
  }, [doc?.cables, doc?.parts, doc?.steps, open, theme]);

  // Puntos del cable abierto.
  useEffect(() => {
    const cable = cableOf(open);
    if (!doc || !cable || mode !== "assemble") return;
    return withScene((scene) => {
      const root = new Group(), trash: (() => void)[] = [], accent = themedHex("--accent"), paper = themedHex("--surface");
      cable.points.forEach((p, i) => {
        const at = pointWorld(p, doc);
        if (!at) return;
        for (const [color, px, order] of [[paper, i === point ? 8.5 : 6, 9], [accent, i === point ? 6.5 : 4.2, 10]] as const) { const b = bead(at, color, px); b.mesh.renderOrder = order; root.add(b.mesh); trash.push(b.dispose); }
      });
      const off = scene.addLayer("cables.points", root);
      return () => { off(); trash.forEach((f) => f()); };
    });
  }, [doc?.cables, doc?.parts, open, point, mode, theme]);

  // Lo que se está trazando o moviendo.
  useEffect(() => {
    if (!trace && !placing?.hover) return;
    return withScene((scene) => {
      const root = new Group(), trash: (() => void)[] = [], accent = themedHex("--accent");
      const dots = trace ? [...trace.points, ...(trace.hover ? [trace.hover] : [])] : [placing!.hover!];
      dots.forEach((s, i) => { const at = spotWorld(s, 0); if (at) { const b = bead(at, accent, 4.5, !trace || i < trace.points.length); root.add(b.mesh); trash.push(b.dispose); } });
      let c = trace && traceCurve(trace), diameter = trace?.diameter ?? 0;
      const cable = placing && cableOf(useCables.getState().open);
      if (cable && placing.index !== null) {
        const end = placing.index === 0 || placing.index === cable.points.length - 1;
        c = curve(cable.points.map((p, i) => (i === placing.index ? spotWorld(placing.hover!, end ? 0 : cable.diameter / 2) : pointWorld(p, useStore.getState().document as Doc))));
        diameter = cable.diameter;
      }
      if (c) {
        const tube = new Tube(), material = new MeshStandardMaterial({ color: accent, roughness: 0.6, transparent: true, opacity: 0.75 });
        tube.write(c, diameter / 2);
        root.add(new Mesh(tube.geometry, material));
        trash.push(() => { tube.dispose(); material.dispose(); });
      }
      const off = scene.addLayer("cables.trace", root);
      return () => { off(); trash.forEach((f) => f()); };
    });
  }, [trace, placing, theme]);
  return null;
}

export const KINDS: Kind[] = ["cable", "hose", "tube"];

function TraceCard({ trace }: { trace: Trace }) {
  const c = traceCurve({ ...trace, hover: null }), tight = c && tightest(c), min = trace.radius ?? usual(trace.kind, trace.diameter), n = trace.points.length;
  return (
    <section className="cables-card" aria-label={t("cables.trace")}>
      <header><h2>{t("cables.trace")}</h2><IconButton icon={X} label={t("ui.cancel")} keys="Esc" onClick={stop} /></header>
      <p className="muted" role="status">{t(n === 0 ? "cables.first" : n === 1 ? "cables.second" : "cables.more")}</p>
      <Segmented<Kind> label={t("cables.kind")} value={trace.kind} onChange={(kind) => patchTrace({ kind })} options={KINDS.map((k) => ({ value: k, label: t(`cables.kind.${k}`) }))} />
      <Field label={t("cables.diameter")}>{(id) => <NumberInput id={id} value={trace.diameter} unit="mm" min={0.1} max={500} step={0.5} onCommit={(diameter) => patchTrace({ diameter })} />}</Field>
      <Field label={t("cables.minRadius")} hint={t("cables.assumedHint")}>{(id) => <NumberInput id={id} value={min} unit="mm" min={0.1} max={5000} onCommit={(radius) => patchTrace({ radius })} />}</Field>
      {c && <dl><div><dt>{t("cables.length")}</dt><dd className="mono">{num(total(c), 1)} mm</dd></div>
        {tight && <div data-bad={tight.radius < min || undefined}><dt>{t("cables.radius")}</dt><dd className="mono">{num(tight.radius, 1)} mm</dd></div>}</dl>}
      <div className="cables-buttons"><Button variant="primary" icon={Check} busy={trace.busy} disabled={n < 2} onClick={() => void finish()}>{t("cables.finish")}</Button>
        <IconButton icon={ArrowUUpLeft} label={t("cables.undoPoint")} keys="⌫" disabled={!n} onClick={undoPoint} /></div>
    </section>
  );
}

export function Stage() {
  const { trace, placing } = useCables();
  return (
    <>
      <Scene />
      {trace && <TraceCard trace={trace} />}
      {placing && <section className="cables-card" aria-label={t("cables.movePoint")}><header><p role="status">{placing.index === null ? t("cables.placeNew") : t("cables.placeOld", { i: placing.index + 1 })}</p><IconButton icon={X} label={t("ui.cancel")} keys="Esc" onClick={stop} /></header></section>}
    </>
  );
}
