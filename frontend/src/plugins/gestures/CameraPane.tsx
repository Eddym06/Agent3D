/** La mitad izquierda del taller: lo que ve la cámara, con los puntos encima. La cámara solo se enciende con los botones de aquí. */
import { DownloadSimple, VideoCamera, VideoCameraSlash } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { runJob } from "../../core/api";
import { t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { themed } from "../motion/theme";
import { Button, Progress } from "../../ui";
import { loadFinder, turnOff, turnOn, useCamera, video } from "./camera";
import { live, onLive, useStudio } from "./studio";

export interface ModelInfo { model: boolean; download: { mb: number; license: string } | null }
const PARENT = [0, 0, 1, 2, 3, 0, 5, 6, 7, 0, 9, 10, 11, 0, 13, 14, 15, 0, 17, 18, 19];

/** Huesos y puntos sobre la imagen, en el azul de la persona. */
function Skeleton({ width, height }: { width: number; height: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => onLive(() => {
    const c = ref.current?.getContext("2d");
    if (!c) return;
    c.clearRect(0, 0, width, height);
    const [r, g, b] = themed("--accent"), color = `rgb(${r} ${g} ${b})`, k = width / 640;
    c.strokeStyle = c.fillStyle = color;
    c.lineWidth = 2.5 * k;
    for (const h of live.hands) {
      const at = (i: number) => [h.image[i * 3]! * width, h.image[i * 3 + 1]! * height] as const;
      c.beginPath();
      for (let i = 1; i < 21; i++) { c.moveTo(...at(PARENT[i]!)); c.lineTo(...at(i)); }
      c.stroke();
      for (let i = 0; i < 21; i++) { const [x, y] = at(i); c.beginPath(); c.arc(x, y, 3.5 * k, 0, Math.PI * 2); c.fill(); }
    }
  }), [width, height]);
  return <canvas ref={ref} width={width} height={height} aria-hidden />;
}

function Download({ info, onDone }: { info: ModelInfo; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const job = useStore((s) => Object.values(s.jobs).find((j) => !j.finished && j.command === "gestures.install_model"));
  const get = async () => {
    setBusy(true);
    try { await runJob("gestures.install_model", {}, { confirmed: true }); onDone(); if (useCamera.getState().state === "on") await loadFinder(); }
    catch { /* El aviso ya se enseñó. */ } finally { setBusy(false); }
  };
  return (
    <div className="gst-note">
      <p>{t("gestures.modelMissing", { mb: info.download?.mb ?? 8, license: info.download?.license ?? "Apache-2.0" })}</p>
      <Button icon={DownloadSimple} busy={busy} onClick={() => void get()}>{t("gestures.download")}</Button>
      {busy && <Progress value={job?.progress ?? null} label={t("gestures.downloading")} />}
    </div>
  );
}

const PROBLEM = { denied: "gestures.cameraDenied", none: "gestures.cameraNone", busy: "gestures.cameraBusy", lost: "gestures.cameraLost", failed: "gestures.cameraFailed" } as const;

export function CameraPane({ info, onModel }: { info: ModelInfo | null; onModel: () => void }) {
  const c = useCamera(), mirrored = useStudio((s) => s.bench.mirrored), host = useRef<HTMLDivElement>(null), on = c.state === "on";
  useEffect(() => { if (on) { host.current?.prepend(video); void video.play().catch(() => {}); return () => video.remove(); } return undefined; }, [on]);
  const problem = c.state in PROBLEM ? PROBLEM[c.state as keyof typeof PROBLEM] : null;
  return (
    <section className="gst-pane" aria-label={t("gestures.camera")}>
      <header>
        <h3>{t("gestures.camera")}</h3>
        {on && c.devices.length > 1 && (
          <select className="ui-input" aria-label={t("gestures.device")} value={c.device ?? ""} onChange={(e) => void turnOn(e.nativeEvent, e.target.value)}>
            {c.devices.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
        )}
        {on && <Button variant="ghost" icon={VideoCameraSlash} onClick={turnOff}>{t("gestures.turnOff")}</Button>}
      </header>
      <div className="gst-screen">
        {on ? (
          <div ref={host} className="gst-video" data-mirrored={mirrored || undefined}><Skeleton width={c.width || 640} height={c.height || 480} /></div>
        ) : (
          <div className="gst-off">
            {problem && <p role="alert">{t(problem)}</p>}
            <Button variant="primary" icon={VideoCamera} busy={c.state === "asking"} onClick={(e) => void turnOn(e.nativeEvent)}>{t("gestures.turnOn")}</Button>
            <p className="muted">{t(c.state === "asking" ? "gestures.asking" : "gestures.private")}</p>
          </div>
        )}
      </div>
      {info && !info.model && <Download info={info} onDone={onModel} />}
      {on && info?.model && (
        <p className="gst-meter muted" role="status">
          {c.finder === "loading" ? t("gestures.finderLoading") : c.finder === "failed" ? t("gestures.finderFailed") : c.finder === "ready" ? (
            <>{c.found ? t("gestures.hands", { n: c.found }) : t("gestures.noHand")} · {t("gestures.fps", { n: Math.round(c.fps) })}{c.delay > 0 && ` · ${t("gestures.delay", { n: Math.round(c.delay) })}`}
              {c.light !== null && c.light < 0.18 && <b> · {t("gestures.dark")}</b>}</>
          ) : null}
        </p>
      )}
    </section>
  );
}
