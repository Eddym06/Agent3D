/** La columna derecha del taller: qué es el gesto, cómo es tu puesto y los que ya guardaste. */
import { Database, Export, Trash, UploadSimple } from "@phosphor-icons/react";
import { useRef } from "react";
import { call, run, runJob, upload } from "../../core/api";
import { num, t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button, Field, IconButton, NumberInput, Section, Segmented, Switch } from "../../ui";
import { useCamera } from "./camera";
import { measureTable, refresh, setBench, setDirection, setFit, setHand, setLabel, setMeta, setTool, suggestedName, toolOf, useStudio } from "./studio";
import { type Fit, type GestureRow, type Label, LABELS } from "./types";

const AXES = ["X", "Y", "Z"] as const;

function About() {
  const d = useStudio((s) => s.draft), tools = useStudio((s) => s.tools), guess = useStudio((s) => s.guess), lang = useStore((s) => s.ui.locale);
  const tool = toolOf(d.tool, tools), groups = [...new Set(tools.map((x) => x.group))];
  const fit = (key: keyof Fit, i: number, v: number) => setFit({ ...d.fit, [key]: d.fit[key].map((x, k) => (k === i ? v : x)) });
  return (
    <>
      <Field label={t("gestures.tool")} wide>{(id) => (
        <select id={id} className="ui-input" value={d.tool} onChange={(e) => setTool(e.target.value)}>
          {groups.map((g) => <optgroup key={g} label={t(`gestures.group.${g}`)}>{tools.filter((x) => x.group === g).map((x) => <option key={x.id} value={x.id}>{x.name[lang]}</option>)}</optgroup>)}
        </select>
      )}</Field>
      {tool && <p className="muted">{tool.use[lang]}</p>}
      {tool && tool.sizes.length > 0 && <Field label={t("gestures.size")}>{(id) => (
        <select id={id} className="ui-input" value={d.tool_size ?? ""} onChange={(e) => setTool(d.tool, e.target.value)}>{tool.sizes.map((x) => <option key={x}>{x}</option>)}</select>
      )}</Field>}
      <Field label={t("gestures.hand")}>{() => <Segmented label={t("gestures.hand")} value={d.hand} onChange={setHand} options={[{ value: "left", label: t("gestures.left") }, { value: "right", label: t("gestures.right") }]} />}</Field>
      {tool && ["spin", "swing", "ratchet", "power", "none"].includes(tool.motion) && (
        <Field label={t("gestures.direction")}>{() => <Segmented label={t("gestures.direction")} value={d.direction} onChange={setDirection} options={[{ value: "cw", label: t("gestures.cw") }, { value: "ccw", label: t("gestures.ccw") }]} />}</Field>
      )}
      <Field label={t("gestures.label")}>{(id) => (
        <select id={id} className="ui-input" value={d.label} onChange={(e) => setLabel(e.target.value as Label)}>{LABELS.map((x) => <option key={x} value={x}>{t(`gestures.label.${x}`)}</option>)}</select>
      )}</Field>
      {guess && guess.label !== d.label && (
        <p className="gst-guess">{t("gestures.guess", { label: t(`gestures.label.${guess.label}`), n: Math.round(guess.confidence * 100) })} <Button onClick={() => setLabel(guess.label)}>{t("gestures.accept")}</Button></p>
      )}
      <Field label={t("gestures.name")} wide>{(id) => <input id={id} className="ui-input" maxLength={120} value={d.name} placeholder={suggestedName(d)} onChange={(e) => setMeta({ name: e.target.value })} />}</Field>
      <Field label={t("gestures.fastener")}>{(id) => <input id={id} className="ui-input" maxLength={120} value={d.fastener} placeholder={t("gestures.fastenerHint")} onChange={(e) => setMeta({ fastener: e.target.value })} />}</Field>
      <Field label={t("gestures.description")} wide>{(id) => <textarea id={id} className="ui-input" rows={3} maxLength={4000} value={d.description} onChange={(e) => setMeta({ description: e.target.value })} />}</Field>
      {tool && tool.id !== "none" && (
        <details className="gst-fit">
          <summary>{t("gestures.fit")}</summary>
          {(["position", "rotation"] as const).map((key) => AXES.map((axis, i) => (
            <Field key={key + axis} label={t(key === "position" ? "gestures.fitMove" : "gestures.fitTurn", { axis })}>{(id) => (
              <NumberInput id={id} value={d.fit[key][i]!} unit={key === "position" ? "mm" : "°"} digits={0} step={key === "position" ? 2 : 5} min={key === "position" ? -200 : -180} max={key === "position" ? 200 : 180} onCommit={(v) => fit(key, i, v)} />
            )}</Field>
          )))}
          <Button variant="ghost" onClick={() => setFit({ position: [0, 0, 0], rotation: [0, 0, 0] })}>{t("gestures.fitReset")}</Button>
        </details>
      )}
    </>
  );
}

function Bench() {
  const b = useStudio((s) => s.bench), keep = useStudio((s) => s.keepVideo), phase = useStudio((s) => s.phase), c = useCamera(), ready = c.state === "on" && c.finder === "ready";
  return (
    <>
      <Field label={t("gestures.handSize")} hint={t("gestures.handSizeHint")}>{(id) => <NumberInput id={id} value={b.hand_mm} unit="mm" digits={0} min={120} max={250} onCommit={(v) => setBench({ hand_mm: v, hand_measured: true })} />}</Field>
      <Field label={t("gestures.view")}>{() => <Segmented label={t("gestures.view")} value={b.mirrored ? "front" : "behind"} onChange={(v) => setBench({ mirrored: v === "front" })} options={[{ value: "front", label: t("gestures.front") }, { value: "behind", label: t("gestures.behind") }]} />}</Field>
      <Field label={t("gestures.fov")}>{(id) => <NumberInput id={id} value={b.fov_deg} unit="°" digits={0} min={25} max={120} onCommit={(v) => setBench({ fov_deg: v })} />}</Field>
      <Button disabled={!ready || phase !== "idle"} busy={phase === "calibrating"} onClick={measureTable}>{t("gestures.table")}</Button>
      <p className="muted">{t(b.table ? "gestures.measured" : "gestures.tableHint")}</p>
      <Field label={t("gestures.keepVideo")}>{(id) => <Switch id={id} checked={keep} disabled={phase !== "idle"} onChange={(v) => useStudio.setState({ keepVideo: v })} />}</Field>
      <p className="muted">{t("gestures.videoHint")}</p>
    </>
  );
}

function Library({ onOpen, onDelete }: { onOpen: (id: string) => void; onDelete: (row: GestureRow) => void }) {
  const rows = useStudio((s) => s.rows), current = useStudio((s) => s.draft.id), saved = useStudio((s) => s.saved), file = useRef<HTMLInputElement>(null);
  const say = (message: string) => useStore.getState().toast({ kind: "ok", message });
  const exportOne = async () => { const r = await run<{ path: string }>("gestures.export", { gesture: current }); if (r) say(t("gestures.exported", { path: r.path })); };
  const dataset = async () => { try { const r = await runJob<{ path: string; takes: number }>("gestures.export_dataset"); say(t("gestures.datasetDone", { takes: r.takes, path: r.path })); } catch { /* El aviso ya se enseñó. */ } };
  const bring = async (f: File) => {
    try { await call("gestures.import", { path: await upload(f) }); await refresh(); } catch { /* El aviso ya se enseñó. */ }
  };
  return (
    <>
      {rows.length === 0 && <p className="muted">{t("gestures.empty")}</p>}
      <ul className="gst-rows">
        {rows.map((r) => (
          <li key={r.id} aria-current={r.id === current || undefined}>
            <button type="button" aria-label={t("gestures.load", { name: r.name })} onClick={() => onOpen(r.id)}>
              <span>{r.name}</span>
              <small>{t(`gestures.label.${r.label}`)} · {t("gestures.seconds", { n: num(r.seconds, 1) })}</small>
            </button>
            <IconButton icon={Trash} label={t("gestures.delete", { name: r.name })} onClick={() => onDelete(r)} />
          </li>
        ))}
      </ul>
      <div className="gst-buttons">
        <input ref={file} type="file" accept=".json" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void bring(f); e.target.value = ""; }} />
        <Button icon={UploadSimple} onClick={() => file.current?.click()}>{t("gestures.import")}</Button>
        <Button icon={Export} disabled={!saved} onClick={() => void exportOne()}>{t("gestures.export")}</Button>
        <Button icon={Database} disabled={!rows.length} onClick={() => void dataset()}>{t("gestures.dataset")}</Button>
      </div>
    </>
  );
}

export function Form(props: { onOpen: (id: string) => void; onDelete: (row: GestureRow) => void }) {
  return (
    <aside className="gst-form">
      <Section id="gestures.about" title={t("gestures.about")}><About /></Section>
      <Section id="gestures.library" title={t("gestures.library")}><Library {...props} /></Section>
      <Section id="gestures.bench" title={t("gestures.bench")}><Bench /></Section>
    </aside>
  );
}
