/** Graba en esta ventana el video que pida el servidor. Cada fotograma se coloca, se dibuja y se codifica antes de pasar al siguiente: un equipo lento tarda más, pero no pierde ninguno. */
import { clientId } from "../../core/api";
import type { Event, Session } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { type Film, getScene, type SceneApi } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { stage as cables } from "../cables/layer";
import { looksReady } from "../electronics/looks";
import { decodeRun, type Run } from "../motion/result";
import { seek, useMotion } from "../motion/state";
import { benchOpen, draw as drawStep } from "../steps/state";
import { setHover, useViewer } from "../viewer/state";
import { drawCaption, ink } from "./captions";
import { mp4, type Sample } from "./mp4";
import { type Frame, type Order, script } from "./script";
import { useVideo } from "./state";

const FPS = 30, BLEND = 0.35;
class Stopped extends Error {}
/** Lo que enseña la ventana mientras graba. */
export const screen: { canvas: HTMLCanvasElement | null; size: [number, number] } = { canvas: null, size: [1280, 720] };

const post = (id: string, what: string, query: Record<string, string | number | boolean> = {}, body?: Uint8Array) =>
  fetch(`/api/x/video/${id}/${what}?${new URLSearchParams({ window: clientId, ...Object.fromEntries(Object.entries(query).map(([k, v]) => [k, String(v)])) })}`, { method: "POST", body: body as BodyInit | undefined });
const wait = (ms: number) => new Promise((ok) => setTimeout(ok, ms));
/** Cede el turno a la página. Un `setTimeout` se frenaría con la ventana tapada. */
const breathe = () => new Promise<void>((ok) => { const c = new MessageChannel(); c.port1.onmessage = () => { c.port1.close(); ok(); }; c.port2.postMessage(0); });

interface Codec { name: "h264" | "vp9"; config: VideoEncoderConfig }
/** El mejor formato que esta ventana sepa escribir. H.264 se abre en todas partes. */
export async function codecFor(width: number, height: number): Promise<Codec | null> {
  if (typeof VideoEncoder === "undefined") return null;
  for (const [name, codec] of [["h264", "avc1.640028"], ["h264", "avc1.4d0028"], ["h264", "avc1.42e028"], ["vp9", "vp09.00.40.08"]] as const) {
    const config: VideoEncoderConfig = { codec, width, height, framerate: FPS, bitrate: Math.round(width * height * FPS * 0.16), ...(name === "h264" ? { avc: { format: "avc" as const } } : {}) };
    if (await VideoEncoder.isConfigSupported(config).then((r) => r.supported, () => false)) return { name, config };
  }
  return null;
}

let busy = false;
/** Ajustes de la vista que cambiaron fuera mientras se grababa: al acabar mandan ellos. */
let meanwhile: Partial<Session> = {};

export function onVideoEvent(e: Event) {
  if (e.type === "video.wanted") void answer((e.data as { id: string }).id);
  else if (e.type === "session.patch" && busy) Object.assign(meanwhile, (e.data as { patch: Partial<Session> }).patch);
}

async function answer(id: string) {
  // Primero, la ventana desde la que se pidió; después, las que están a la vista.
  await wait(document.hidden ? 1500 : useVideo.getState().asked ? 0 : 500);
  if (busy || !getScene() || !useStore.getState().document) return;
  const able = await codecFor(1280, 720);
  const { order } = (await (await post(id, "claim", able ? {} : { cannot: true })).json()) as { order: Order | null };
  if (!order) return;
  busy = true;
  meanwhile = {};
  // Si la ventana se cierra a medias, quien espera el video se entera en el acto.
  const gone = () => navigator.sendBeacon(`/api/x/video/${id}/failed?${new URLSearchParams({ window: clientId, message: t("video.closed") })}`);
  addEventListener("pagehide", gone);
  try {
    const { file, seconds, codec } = await film(id, order);
    await post(id, "file", { seconds, codec }, file);
  } catch (e) {
    if (e instanceof Stopped) return;
    console.error("No se pudo grabar el video", e);
    await post(id, "failed", { message: e instanceof Error ? e.message : String(e) }).catch(() => {});
  } finally {
    busy = false;
    removeEventListener("pagehide", gone);
    useVideo.setState({ filming: null });
  }
}

/** Avisa de que sigue viva y se entera de si se canceló. */
function pulse(id: string) {
  let last = 0, stopped = false;
  return (done: number, total: number) => {
    if (stopped) throw new Stopped();
    const now = performance.now();
    if (now - last < 400) return;
    last = now;
    void post(id, "progress", { done, total }).then((r) => { stopped ||= r.status === 410; }, () => {});
  };
}

async function film(id: string, order: Order): Promise<{ file: Uint8Array; seconds: number; codec: "h264" | "vp9" }> {
  const scene = getScene()!, doc = useStore.getState().document as Doc, beat = pulse(id);
  if (doc.id !== order.document) throw new Error(t("video.otherProject"));
  const shown = Object.values(doc.parts).filter((p) => p.visible);
  for (const until = performance.now() + 60_000; shown.some((p) => !scene.partObject(p.id)); await wait(100)) {
    if (performance.now() > until) throw new Error(t("video.notLoaded"));
    beat(0, 0);
  }
  await looksReady();
  const runs = new Map<string, Run>();
  for (const { run } of order.scenes) if (run && !runs.has(run)) {
    const r = await fetch(`/api/x/motion/runs/${run}`);
    if (!r.ok) throw new Error(t("motion.runLost"));
    runs.set(run, decodeRun(await r.arrayBuffer()));
  }
  screen.size = [order.width, order.height];
  const shots = script(doc, order, runs), lengths = shots.map((s) => Math.round(s.seconds * FPS)), total = lengths.reduce((a, b) => a + b, 0);
  const { width, height } = order, codec = await codecFor(width, height);
  if (!total) throw new Error(t("video.nothing"));
  if (!codec) throw new Error(t("video.noCodec"));

  const samples: Sample[] = [];
  let description: Uint8Array | undefined, color: VideoColorSpaceInit | undefined, broken: Error | null = null;
  const encoder = new VideoEncoder({
    output: (chunk, meta) => {
      const data = new Uint8Array(chunk.byteLength), d = meta?.decoderConfig?.description;
      chunk.copyTo(data);
      if (d) description = new Uint8Array(ArrayBuffer.isView(d) ? d.buffer.slice(d.byteOffset, d.byteOffset + d.byteLength) as ArrayBuffer : (d as ArrayBuffer).slice(0));
      color = meta?.decoderConfig?.colorSpace ?? color;
      samples.push({ data, key: chunk.type === "key", time: chunk.timestamp });
    },
    error: (e) => { broken = e; },
  });
  encoder.configure(codec.config);

  const canvas = Object.assign(document.createElement("canvas"), { width, height }), g = canvas.getContext("2d", { alpha: false })!;
  const before = Object.assign(document.createElement("canvas"), { width, height }), old = before.getContext("2d", { alpha: false })!;
  const colors = ink(), put = stager(scene, doc);
  await document.fonts.load(`700 20px ${colors.font}`);
  // Se dibuja más grande y se reduce: los bordes salen finos. Un equipo sin tarjeta gráfica lo hace a su tamaño.
  let scale = 1.5, lens: Film | null = null, slow = 0, at = 0;
  g.imageSmoothingQuality = "high";
  try {
    lens = scene.film(width * scale, height * scale);
    for (const [k, shot] of shots.entries()) {
      for (let i = 0; i < lengths[k]!; i++, at++) {
        if (broken) throw broken;
        beat(at, total);
        const start = performance.now(), frame = shot.at(i / FPS);
        put.frame(frame);
        g.drawImage(lens.shot(frame.camera, ["cables"]), 0, 0, width, height);
        if (scene.three.renderer.getContext().isContextLost()) throw new Error(t("video.lost"));
        if (frame.caption) drawCaption(g, frame.caption, width, height, colors);
        if (k > 0 && i < BLEND * FPS) { g.globalAlpha = 1 - (i + 1) / (BLEND * FPS + 1); g.drawImage(before, 0, 0); g.globalAlpha = 1; }
        if (i === lengths[k]! - 1) old.drawImage(canvas, 0, 0);
        const image = new VideoFrame(canvas, { timestamp: Math.round((at / FPS) * 1e6), duration: Math.round(1e6 / FPS) });
        encoder.encode(image, { keyFrame: at % (2 * FPS) === 0 });
        image.close();
        while (encoder.encodeQueueSize > 3 && !broken) await wait(2);
        if (at % 3 === 0) {
          screen.canvas?.getContext("2d")?.drawImage(canvas, 0, 0, screen.canvas.width, screen.canvas.height);
          useVideo.setState({ filming: { scene: shot.kind, index: k + 1, count: shots.length, share: at / total } });
        }
        await breathe();
        if (scale > 1 && at > 2 && performance.now() - start > 300 && ++slow > 2) {
          scale = 1;
          lens.end();
          lens = scene.film(width, height);
        }
      }
    }
    await encoder.flush();
    if (broken) throw broken;
    if (samples.length !== total) throw new Error(t("video.missing"));
  } finally {
    put.back();
    lens?.end();
    if (encoder.state !== "closed") encoder.close();
  }
  return { file: mp4({ codec: codec.name, width, height, fps: FPS, description, color, samples }), seconds: total / FPS, codec: codec.name };
}

/** Pone la escena como pide cada fotograma, entera cada vez: lo que otros muevan entre medias no sale. */
function stager(scene: SceneApi, doc: Doc) {
  const store = useStore.getState(), was = store.session!, none = { parts: [], faces: [] }, off = { ...was.section, enabled: false };
  const hot = useViewer.getState().scrub;
  setHover(null);
  return {
    frame({ poses, veil, explode, section, cables: laid }: Frame) {
      useViewer.setState({ scrub: true }); // Los cambios de la vista se aplican en el acto, sin animarse
      const now = useStore.getState().session!, next = section ?? off;
      if (now.explode !== explode || now.section !== next || now.selection !== none) useStore.getState().patchSession({ explode, section: next, selection: none });
      cables.override = laid;
      scene.clearTransientPoses();
      for (const [id, pose] of poses) scene.setTransientPose(id, pose);
      for (const id of Object.keys(doc.parts)) scene.setTransientVisibility(id, veil.get(id) ?? null);
    },
    back() {
      cables.override = null;
      scene.clearTransientPoses();
      scene.clearTransientVisibility();
      useStore.getState().patchSession({ explode: was.explode, section: was.section, selection: was.selection, ...meanwhile });
      useViewer.setState({ scrub: hot });
      const motion = useMotion.getState();
      if (benchOpen()) drawStep();
      else if (motion.live) seek(motion.time);
    },
  };
}
