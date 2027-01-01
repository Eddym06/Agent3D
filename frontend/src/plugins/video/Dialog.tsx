import { DownloadSimple } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { num, t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button, Dialog, Field, Progress, Segmented, Switch } from "../../ui";
import { refreshRuns, useMotion } from "../motion/state";
import { screen } from "./record";
import type { Kind } from "./script";
import { cancel, make, offered, type Shape, useVideo } from "./state";

const SHAPES: Shape[] = ["wide", "tall", "square"];
/** Lo que se eligió la última vez en esta ventana. */
const chosen: { off: Set<Kind>; on: Set<Kind>; shape: Shape; captions: boolean } = { off: new Set(), on: new Set(), shape: "wide", captions: true };

export function Videos() {
  const open = useVideo((s) => s.open), filming = useVideo((s) => s.filming !== null);
  return <>{filming && <Filming />}{open && !filming && <Ask />}</>;
}

function Ask() {
  const { last, error } = useVideo(), doc = useStore((s) => s.document), runs = useMotion((s) => s.runs), list = offered({ document: doc }, runs), ready = runs.filter((r) => !r.stale);
  const steps = (doc?.steps?.length ?? 0) > 0;
  // Con pasos de montaje, el despiece sobra: se ofrece, pero no va marcado.
  const on = (k: Kind) => chosen.on.has(k) || (!chosen.off.has(k) && !(k === "explode" && steps));
  const [, again] = useState(0), [title, setTitle] = useState(doc?.name ?? ""), [run, setRun] = useState(""), [result, setResult] = useState(last !== null && !error);
  useEffect(() => { void refreshRuns(); }, []);
  const close = () => useVideo.setState({ open: false }), picked = list.filter((x) => x.ready && on(x.kind)).map((x) => x.kind);
  const flip = (k: Kind, v: boolean) => { chosen[v ? "on" : "off"].add(k); chosen[v ? "off" : "on"].delete(k); again((n) => n + 1); };
  if (result && last) return (
    <Dialog open onClose={close} title={t("video.done")} actions={<>
      <Button onClick={() => setResult(false)}>{t("video.another")}</Button>
      <Button variant="primary" icon={DownloadSimple} onClick={() => Object.assign(document.createElement("a"), { href: last.url, download: "" }).click()}>{t("video.download")}</Button>
    </>}>
      <video className="video-result" src={last.url} controls autoPlay muted loop playsInline style={{ aspectRatio: `${last.width} / ${last.height}` }} />
      <p className="muted video-facts">{last.file.split(/[\\/]/).pop()} · {t("video.facts", { s: num(last.seconds, 0), mb: num(last.bytes / 1e6, 1) })}</p>
      {last.note && <p className="video-warn">{last.note}</p>}
    </Dialog>
  );
  return (
    <Dialog open onClose={close} title={t("video.title")} actions={<>
      <Button onClick={close}>{t("ui.cancel")}</Button>
      <Button variant="primary" disabled={!picked.length} onClick={() => void make({ scenes: picked, runs: picked.includes("run") && run ? [run] : [], title: title.trim(), shape: chosen.shape, captions: chosen.captions })}>{t("video.go")}</Button>
    </>}>
      <fieldset className="video-scenes">
        <legend className="muted">{t("video.what")}</legend>
        {list.map(({ kind, ready: can }) => (
          <label key={kind} data-off={!can || undefined}>
            <input type="checkbox" name={`video-${kind}`} checked={can && on(kind)} disabled={!can} onChange={(e) => flip(kind, e.target.checked)} />
            <b>{t(`video.${kind}`)}</b><small>{t(can ? `video.${kind}Hint` : `video.${kind}None`)}</small>
          </label>
        ))}
      </fieldset>
      {picked.includes("run") && ready.length > 1 && <Field label={t("video.which")}>{(id) => (
        <select id={id} className="ui-input" value={run || ready[0]!.run} onChange={(e) => setRun(e.target.value)}>{ready.map((r) => <option key={r.run} value={r.run}>{r.title}</option>)}</select>)}</Field>}
      <Field label={t("video.name")}>{(id) => <input id={id} className="ui-input" maxLength={80} autoComplete="off" value={title} onChange={(e) => setTitle(e.target.value)} />}</Field>
      <div className="ui-field"><span className="ui-field-label">{t("video.shape")}</span>
        <Segmented label={t("video.shape")} value={chosen.shape} onChange={(v) => { chosen.shape = v; again((n) => n + 1); }} options={SHAPES.map((v) => ({ value: v, label: t(`video.${v}`) }))} /></div>
      <Field label={t("video.captions")}>{(id) => <Switch id={id} checked={chosen.captions} onChange={(v) => { chosen.captions = v; again((n) => n + 1); }} />}</Field>
      <div aria-live="polite">{error && <p className="video-warn"><strong>{error.message}</strong>{error.hint && <small>{error.hint}</small>}</p>}</div>
    </Dialog>
  );
}

/** Tapa el visor mientras su lienzo graba, y enseña cómo va quedando. */
function Filming() {
  const f = useVideo((s) => s.filming)!, ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => { screen.canvas = ref.current; return () => { screen.canvas = null; }; }, []);
  return (
    <div className="video-filming" role="status">
      <canvas ref={ref} width={screen.size[0]} height={screen.size[1]} aria-label={t("video.preview")} role="img" />
      <div>
        <p><b>{t("video.filming")}</b><span className="muted">{t("video.scene", { i: f.index, n: f.count })} · {t(`video.${f.scene}`)} · {num(f.share * 100, 0)} %</span></p>
        <Progress value={f.share} label={t("video.filming")} />
        <Button onClick={cancel}>{t("ui.cancel")}</Button>
      </div>
    </div>
  );
}
