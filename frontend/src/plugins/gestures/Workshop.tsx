/** El taller de gestos a pantalla completa: la cámara a un lado, la mano 3D al otro y debajo las tomas. */
import { Check, Pause, Play, Record, Stop, Trash, X } from "@phosphor-icons/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { run } from "../../core/api";
import { num, t } from "../../core/i18n";
import { Button, Dialog, IconButton, Segmented } from "../../ui";
import { shutdown, useCamera } from "./camera";
import { CameraPane, type ModelInfo } from "./CameraPane";
import { Form } from "./Form";
import { Stage3D } from "./Stage3D";
import { cancel, chooseBest, currentTake, fresh, load, refresh, removeTake, save, show, startCount, stop, useStudio } from "./studio";
import { Timeline } from "./Timeline";
import type { GestureRow } from "./types";
import "./gestures.css";

function Hand3D() {
  const ref = useRef<HTMLCanvasElement>(null), take = useStudio((s) => s.take), takes = useStudio((s) => s.draft.takes.length);
  useEffect(() => { const stage = new Stage3D(ref.current!); return () => stage.dispose(); }, []);
  return (
    <section className="gst-pane" aria-label={t("gestures.model3d")}>
      <header>
        <h3>{t("gestures.model3d")}</h3>
        {takes > 0 && <Segmented label={t("gestures.model3d")} value={take ? "take" : "live"} onChange={(v) => show(v === "live" ? null : useStudio.getState().draft.best)}
          options={[{ value: "live", label: t("gestures.live") }, { value: "take", label: t("gestures.takeShown") }]} />}
      </header>
      <div className="gst-screen"><canvas ref={ref} tabIndex={0} aria-label={t("gestures.keys3d")} data-tip={t("gestures.keys3d")} /></div>
    </section>
  );
}

function Countdown() {
  const phase = useStudio((s) => s.phase), count = useStudio((s) => s.count), since = useStudio((s) => s.since);
  const [now, setNow] = useState(0);
  useEffect(() => { if (phase !== "recording") return; const id = setInterval(() => setNow(performance.now()), 200); return () => clearInterval(id); }, [phase]);
  if (phase === "idle") return null;
  const text = phase === "count" ? String(count) : phase === "recording" ? t("gestures.recording", { n: num(Math.max(0, now - since) / 1000, 0) }) : t(phase === "baking" ? "gestures.baking" : "gestures.calibrating");
  return <div className="gst-count" data-phase={phase} role="status">{text}</div>;
}

function Transport() {
  const s = useStudio(), c = useCamera(), take = currentTake(s), ready = c.state === "on" && c.finder === "ready", busy = s.phase === "baking" || s.phase === "calibrating";
  const rolling = s.phase === "recording" || s.phase === "count";
  return (
    <footer className="gst-transport">
      <div className="gst-bar">
        {rolling ? <Button variant="primary" icon={Stop} onClick={() => (s.phase === "count" ? cancel() : void stop())}>{t(s.phase === "count" ? "gestures.cancel" : "gestures.stop")}</Button>
          : <Button variant="primary" icon={Record} disabled={!ready || busy} onClick={startCount} data-tip={ready ? undefined : t("gestures.recordHint")}>{t("gestures.record")}</Button>}
        <span className="gst-takes" role="group" aria-label={t("gestures.takes")}>
          {s.draft.takes.map((x, i) => (
            <Button key={x.id} pressed={s.take === x.id} icon={s.draft.best === x.id && s.draft.takes.length > 1 ? Check : undefined} onClick={() => show(x.id)}>{t("gestures.take", { n: i + 1 })}</Button>
          ))}
        </span>
        {take && (
          <>
            {s.draft.best !== take.id && <Button variant="ghost" onClick={() => chooseBest(take.id)}>{t("gestures.useTake")}</Button>}
            <IconButton icon={Trash} label={t("gestures.removeTake")} onClick={() => removeTake(take.id)} />
            <span className="gst-grow" />
            <IconButton icon={s.playing ? Pause : Play} size={18} label={t(s.playing ? "gestures.pause" : "gestures.play")} onClick={() => useStudio.setState({ playing: !s.playing })} />
            <Segmented label={t("gestures.speed")} value={String(s.speed)} onChange={(v) => useStudio.setState({ speed: Number(v) })} options={["0.25", "0.5", "1"].map((v) => ({ value: v, label: `${num(Number(v), 2)}×` }))} />
          </>
        )}
      </div>
      {s.problem && <p className="gst-problem" role="alert">{s.problem}</p>}
      {take ? <Timeline take={take} /> : !s.draft.takes.length && <p className="muted gst-hint">{t("gestures.noTakes")}</p>}
    </footer>
  );
}

function Window() {
  const root = useRef<HTMLDivElement>(null), s = useStudio();
  const [info, setInfo] = useState<ModelInfo | null>(null);
  const [ask, setAsk] = useState<{ run: () => void } | null>(null);
  const [gone, setGone] = useState<GestureRow | null>(null);
  const status = useCallback(async () => setInfo((await run<ModelInfo>("gestures.status", {}, { quiet: true })) ?? null), []);
  /** Antes de tirar trabajo sin guardar, se pregunta. */
  const guard = (go: () => void) => { const x = useStudio.getState(); if (x.dirty && x.draft.takes.length) setAsk({ run: go }); else go(); };
  const close = () => guard(() => { cancel(); fresh(); useStudio.setState({ open: false }); });
  useEffect(() => {
    // Con el taller delante, los atajos de la aplicación no llegan a lo de detrás.
    const app = document.querySelector<HTMLElement>(".app");
    if (app) app.inert = true;
    root.current?.focus();
    void status();
    void refresh();
    return () => { if (app) app.inert = false; cancel(); shutdown(); };
  }, [status]);
  const keys = (e: React.KeyboardEvent) => {
    e.stopPropagation();
    const typing = (e.target as HTMLElement).matches("input, textarea, select");
    if (e.key === "Escape") { if (s.phase === "count" || s.phase === "recording") cancel(); else if (!typing) close(); }
    else if (!typing && !e.ctrlKey && !e.metaKey && e.key.toLowerCase() === "r") { if (s.phase === "idle") startCount(); else void stop(); }
    else if (e.key === " " && e.target === root.current && s.take) { e.preventDefault(); useStudio.setState({ playing: !s.playing }); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); void save(); }
  };
  return (
    <div ref={root} className="gst" role="dialog" aria-modal="true" aria-label={t("gestures.title")} tabIndex={-1} onKeyDown={keys}>
      <header className="gst-top">
        <h2>{t("gestures.title")}</h2>
        <span className="gst-grow" />
        <Button onClick={() => guard(() => fresh({ tool: s.draft.tool, tool_size: s.draft.tool_size, hand: s.draft.hand }))}>{t("gestures.new")}</Button>
        <Button variant="primary" busy={s.saving} disabled={!s.draft.takes.length || !s.dirty} onClick={() => void save()}>{t("gestures.save")}</Button>
        <IconButton icon={X} size={18} label={t("gestures.close")} onClick={close} />
      </header>
      <div className="gst-stage">
        <CameraPane info={info} onModel={() => void status()} />
        <Hand3D />
        <Countdown />
      </div>
      <Form onOpen={(id) => guard(() => void load(id))} onDelete={setGone} />
      <Transport />
      <Dialog open={ask !== null} onClose={() => setAsk(null)} title={t("gestures.discardTitle")}
        actions={<><Button onClick={() => setAsk(null)}>{t("gestures.keep")}</Button><Button variant="danger" onClick={() => { const go = ask!.run; setAsk(null); useStudio.setState({ dirty: false }); go(); }}>{t("gestures.discard")}</Button></>}>
        <p>{t("gestures.discardText")}</p>
      </Dialog>
      <Dialog open={gone !== null} onClose={() => setGone(null)} title={t("gestures.deleteTitle", { name: gone?.name ?? "" })}
        actions={<><Button onClick={() => setGone(null)}>{t("gestures.cancel")}</Button><Button variant="danger" onClick={async () => {
          const id = gone!.id;
          setGone(null);
          if (await run("gestures.delete", { gesture: id }, { confirmed: true })) { if (useStudio.getState().draft.id === id) fresh(); await refresh(); }
        }}>{t("gestures.deleteYes")}</Button></>}>
        <p>{t("gestures.deleteText")}</p>
      </Dialog>
    </div>
  );
}

export function Workshop() {
  return useStudio((s) => s.open) ? <Window /> : null;
}
