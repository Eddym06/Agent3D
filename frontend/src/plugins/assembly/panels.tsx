/** Paneles del banco Ensamblar: colocar, encajar y buscar choques. */
import {
  ArrowClockwise, ArrowCounterClockwise, ArrowsLeftRight, ArrowsOutCardinal, HandGrabbing, House, Intersect, Lock, LockOpen, Magnet, PushPin, X,
} from "@phosphor-icons/react";
import { useState } from "react";
import { run } from "../../core/api";
import type { FaceRef } from "../../core/contract.gen";
import { num, t } from "../../core/i18n";
import { type Doc, useStore } from "../../core/store";
import { Button, Draft, Field, IconButton, NumberInput, Segmented, Switch } from "../../ui";
import { visibleSelection } from "../viewer/state";
import { awayFromHome, centerOf } from "./rigid";
import { moveTarget } from "./session";
import {
  applyFit, assembleAll, checkCollisions, clearFocus, disassembleAll, fitFaces, focusPair, type Pair, resetPose, setHome, setPrefs, setTool, toggleTool, useAssembly,
} from "./state";

const AXES = ["x", "y", "z"] as const;
type Axis = (typeof AXES)[number];
const NO_FACES: FaceRef[] = [];
const along = (axis: Axis, v = 1) => AXES.map((a) => (a === axis ? v : 0));

export function ToolButtons() {
  const tool = useAssembly((s) => s.tool);
  return (
    <>
      <IconButton icon={HandGrabbing} size={18} label={t("assembly.move")} keys="M" pressed={tool === "move"} onClick={() => toggleTool("move")} />
      <IconButton icon={Magnet} size={18} label={t("assembly.fit")} keys="E" pressed={tool === "fit"} onClick={() => toggleTool("fit")} />
    </>
  );
}

export function Readout() {
  const r = useAssembly((s) => s.readout);
  return r && <div className="asm-readout mono" style={{ transform: `translate(${Math.round(r.x)}px, ${Math.round(r.y)}px)` }}>{r.text}</div>;
}

function Position({ doc, ids }: { doc: Doc; ids: string[] }) {
  const c = centerOf(doc, ids).toArray();
  return (
    <div className="asm-xyz" role="group" aria-label={t("assembly.position")}>
      {AXES.map((a, i) => (
        <div key={a} data-axis={a}><span aria-hidden>{a.toUpperCase()}</span>
          <NumberInput id={`asm-${a}`} aria-label={`${t("assembly.position")}, ${t("assembly.axis", { a: a.toUpperCase() })} (mm)`} value={c[i]!} digits={3}
            onCommit={(v) => void run("parts.move", { parts: ids, translate: along(a, v - c[i]!) })} />
        </div>
      ))}
    </div>
  );
}

function Rotate({ ids }: { ids: string[] }) {
  const [axis, setAxis] = useState<Axis>("z");
  const [deg, setDeg] = useState(90);
  const space = useAssembly((s) => s.space);
  const turn = (sign: number) => void run("parts.move", { parts: ids, rotate_axis: along(axis), rotate_deg: deg * sign, space });
  return (
    <div className="asm-turn" role="group" aria-label={t("assembly.rotate")}>
      <Segmented label={t("assembly.rotAxis")} value={axis} onChange={setAxis} options={AXES.map((a) => ({ value: a, label: a.toUpperCase() }))} />
      <NumberInput id="asm-turn" aria-label={t("assembly.rotateBy")} value={deg} unit="°" min={0} max={360} step={5} onCommit={setDeg} />
      <IconButton icon={ArrowCounterClockwise} label={`${t("assembly.rotateRight")} +${num(deg)}°`} onClick={() => turn(1)} />
      <IconButton icon={ArrowClockwise} label={`${t("assembly.rotateLeft")} −${num(deg)}°`} onClick={() => turn(-1)} />
    </div>
  );
}

function MoveOptions() {
  const { space, step, turn, byJoint, commands } = useAssembly();
  const joint = moveTarget().joint;
  return (
    <>
      <div className="ui-field"><span className="ui-field-label" aria-hidden>{t("assembly.space")}</span><Segmented label={t("assembly.space")} value={space} onChange={(v) => setPrefs({ space: v })}
        options={[{ value: "world", label: t("assembly.world") }, { value: "local", label: t("assembly.local") }]} /></div>
      <Field label={t("assembly.step")} hint={t("assembly.stepHint")}>{(id) => (
        <span className="asm-pair">
          <NumberInput id={id} aria-label={t("assembly.stepMm")} value={step} unit="mm" min={0} max={1000} step={0.5} digits={3} onCommit={(v) => setPrefs({ step: v })} />
          <NumberInput id={`${id}-deg`} aria-label={t("assembly.stepDeg")} value={turn} unit="°" min={0} max={180} step={5} onCommit={(v) => setPrefs({ turn: v })} />
        </span>
      )}</Field>
      {commands.has("joints.set_value") && <Field label={t("assembly.byJoint")}>{(id) => <Switch id={id} checked={byJoint} onChange={(v) => setPrefs({ byJoint: v })} />}</Field>}
      {joint && <p className="asm-note">{t("assembly.byJointHint", { name: joint.name })}</p>}
    </>
  );
}

function Home({ doc, ids }: { doc: Doc; ids: string[] }) {
  const away = ids.map((id) => awayFromHome(doc, id)).filter((a) => a.mm || a.deg);
  if (!away.length) return null;
  const mm = Math.max(...away.map((a) => a.mm)), deg = Math.max(...away.map((a) => a.deg));
  return (
    <div className="asm-home">
      <div className="prop"><span className="muted">{t("assembly.away")}</span><span>{mm > 0 && <><span className="mono">{num(mm, 2)}</span> <small>mm</small></>}{mm > 0 && deg > 0 && " · "}{deg > 0 && <span className="mono">{num(deg, 1)}°</span>}</span></div>
      <div className="asm-buttons">
        <Button icon={House} onClick={() => resetPose(ids)}>{t("assembly.reset")}</Button>
        <Button variant="ghost" icon={PushPin} data-tip={t("assembly.setHomeHint")} onClick={() => void setHome(ids)}>{t("assembly.setHome")}</Button>
      </div>
    </div>
  );
}

function Fit({ doc }: { doc: Doc }) {
  const faces = useStore((s) => s.session?.selection.faces ?? NO_FACES);
  const { fit, preview, fitError } = useAssembly();
  const set = (p: Partial<typeof fit>) => useAssembly.setState({ fit: { ...fit, ...p } });
  const pair = fitFaces(faces, fit.swap);
  const name = (id: string) => doc.parts[id]?.name ?? "";
  if (!pair) {
    return (
      <>
        <ol className="asm-steps">
          <li aria-current={faces.length ? undefined : "step"}>{t("assembly.fit1")}{faces[0] && <strong>{name(faces[0].part)}</strong>}</li>
          <li aria-current={faces.length ? "step" : undefined}>{t("assembly.fit2")}</li>
        </ol>
        <p className="asm-note">{t("assembly.fitKinds")}</p>
        <div className="asm-buttons"><Button onClick={() => setTool("none")}>{t("assembly.cancel")}</Button></div>
      </>
    );
  }
  const gap = preview?.diameters?.difference;
  return (
    <>
      <div className="asm-mates">
        <dl><dt>{t("assembly.moves")}</dt><dd>{name(pair.moving.part)}</dd><dt>{t("assembly.stays")}</dt><dd>{name(pair.target.part)}</dd></dl>
        <IconButton icon={ArrowsLeftRight} label={t("assembly.swap")} onClick={() => set({ swap: !fit.swap })} />
      </div>
      {fitError ? <p className="asm-error" role="alert">{fitError}</p> : (
        <>
          <Field label={t("assembly.flip")}>{(id) => <Switch id={id} checked={fit.flip} onChange={(flip) => set({ flip })} />}</Field>
          <Field label={t("assembly.center")}>{(id) => <Switch id={id} checked={fit.center} onChange={(center) => set({ center })} />}</Field>
          <Field label={t("assembly.offset")}>{(id) => <NumberInput id={id} value={fit.offset} unit="mm" step={0.1} digits={3} onCommit={(offset) => set({ offset })} />}</Field>
          {gap ? <div className="prop"><span className="muted">{t(gap > 0 ? "assembly.clearance" : "assembly.interference")}</span><span><span className="mono">{num(Math.abs(gap), 3)}</span> <small>mm</small></span></div> : null}
        </>
      )}
      <div className="asm-buttons">
        <Button variant="primary" icon={Magnet} disabled={!preview} onClick={() => void applyFit()}>{t("assembly.apply")}</Button>
        <Button variant="ghost" onClick={() => setTool("none")}>{t("assembly.cancel")}</Button>
      </div>
    </>
  );
}

function Whole({ doc, exploded }: { doc: Doc; exploded: boolean }) {
  const moved = Object.keys(doc.parts).filter((id) => { const a = awayFromHome(doc, id); return a.mm > 0 || a.deg > 0; }).length;
  return (
    <>
      <p className="muted">{t(exploded ? "assembly.exploded" : "assembly.nothing")}</p>
      {moved > 0 && <p className="asm-note">{t("assembly.moved", { n: moved })}</p>}
      <div className="asm-buttons">
        <Button icon={House} disabled={!moved && !exploded} onClick={assembleAll}>{t("assembly.assemble")}</Button>
        {!exploded && <Button variant="ghost" icon={ArrowsOutCardinal} onClick={disassembleAll}>{t("assembly.disassemble")}</Button>}
      </div>
    </>
  );
}

export function PlacePanel() {
  const doc = useStore((s) => s.document);
  const exploded = useStore((s) => (s.session?.explode ?? 0) > 0.001);
  useStore((s) => s.session?.selection);
  const tool = useAssembly((s) => s.tool);
  if (!doc) return null;
  if (tool === "fit" && !exploded) return <Fit doc={doc} />;
  const ids = visibleSelection();
  if (!ids.length || exploded) return <Whole doc={doc} exploded={exploded} />;
  const locked = ids.filter((id) => doc.parts[id]!.locked).length > 0;
  return (
    <>
      <div className="asm-buttons">
        <Button icon={HandGrabbing} pressed={tool === "move"} disabled={locked} onClick={() => toggleTool("move")}>{t(tool === "move" ? "assembly.stop" : "assembly.move")}</Button>
        <span style={{ flex: 1 }} />
        <IconButton icon={Magnet} label={t("assembly.fit")} keys="E" onClick={() => setTool("fit")} />
        <IconButton icon={locked ? Lock : LockOpen} pressed={locked} label={t(locked ? "assembly.unlock" : "assembly.lock")} onClick={() => void run("parts.set_locked", { parts: ids, locked: !locked })} />
      </div>
      {locked ? <p className="asm-note">{t("assembly.locked")}</p> : (
        <>
          <Position doc={doc} ids={ids} />
          <Rotate ids={ids} />
          {tool === "move" && <MoveOptions />}
        </>
      )}
      <Home doc={doc} ids={ids} />
    </>
  );
}

// --- Choques ----------------------------------------------------------------------------------

function Row({ pair }: { pair: Pair }) {
  const on = useAssembly((s) => s.focus === pair);
  return (
    <li>
      <button type="button" className="asm-hit" data-kind={pair.kind} aria-pressed={on} aria-label={t("assembly.focus", { a: pair.a_name, b: pair.b_name })} onClick={() => (on ? clearFocus() : focusPair(pair))}>
        <span>{pair.a_name}<br />{pair.b_name}</span>
        <span>{pair.kind === "overlap" ? <><span className="mono">≈ {num(pair.depth!, 2)}</span> <small>mm</small></> : <small>{t(pair.kind === "contact" ? "assembly.contact" : "assembly.crossing")}</small>}</span>
      </button>
      {on && (
        <dl className="props">
          {pair.volume ? <div className="prop"><dt>{t("assembly.volume")}</dt><dd><span className="mono">{num(pair.volume, pair.volume < 10 ? 2 : 0)}</span> <small>mm³</small></dd></div> : null}
          {pair.kind === "contact" && !pair.volume ? <div className="prop"><dt>{t("assembly.gap")}</dt><dd><span className="mono">{num(pair.gap, 3)}</span> <small>mm</small></dd></div> : null}
          <div className="prop"><dt>{t("assembly.error")}</dt><dd><span className="mono">± {num(pair.accuracy, 3)}</span> <small>mm</small></dd></div>
          {pair.joined && <p className="asm-note">{t("assembly.joined")}</p>}
        </dl>
      )}
    </li>
  );
}

export function CollisionsPanel() {
  const { report, checked, tolerance, focus } = useAssembly();
  const parts = useStore((s) => s.document?.parts);
  const busy = useStore((s) => Object.values(s.jobs).some((j) => j.command === "parts.check_collisions" && !j.finished));
  const some = useStore((s) => (s.session?.selection.parts.length ?? 0) + (s.session?.selection.faces.length ?? 0) > 0);
  const [all, setAll] = useState(false);
  const bad = report?.pairs.filter((p) => p.kind !== "contact") ?? [], touch = report?.pairs.filter((p) => p.kind === "contact") ?? [];
  return (
    <>
      <Field label={t("assembly.tolerance")} hint={t("assembly.toleranceHint")}>{(id) => <NumberInput id={id} value={tolerance} unit="mm" min={0} max={10} step={0.01} digits={3} onCommit={(v) => useAssembly.setState({ tolerance: v })} />}</Field>
      <div className="asm-buttons"><Button icon={Intersect} busy={busy} onClick={() => void checkCollisions()}>{t(some ? "assembly.checkSelection" : "assembly.check")}</Button></div>
      {report && (
        <div className="asm-report" aria-live="polite">
          {checked !== parts && <p className="asm-stale">{t("assembly.stale")}</p>}
          <div className="asm-verdict" data-ok={!bad.length || undefined}>
            {bad.length ? t("assembly.overlaps", { n: bad.length }) : t("assembly.free")}<Draft />
            {focus && <IconButton icon={X} label={t("assembly.closeFocus")} keys="Esc" onClick={clearFocus} />}
          </div>
          {!bad.length && <p className="asm-note">{t("assembly.freeHint", { n: report.checked_parts, c: report.contacts })}</p>}
          {bad.length > 0 && <ul className="asm-hits">{bad.map((p) => <Row key={`${p.a}/${p.b}`} pair={p} />)}</ul>}
          {touch.length > 0 && <div className="asm-buttons"><Button variant="ghost" aria-expanded={all} onClick={() => setAll(!all)}>{t("assembly.contacts", { n: touch.length })}</Button></div>}
          {all && <ul className="asm-hits">{touch.map((p) => <Row key={`${p.a}/${p.b}`} pair={p} />)}</ul>}
        </div>
      )}
    </>
  );
}
