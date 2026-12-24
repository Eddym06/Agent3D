/** La cámara y el detector. Solo se enciende desde `turnOn`, que solo se llama en el clic de la persona: ningún evento ni comando llega hasta aquí. */
import loaderUrl from "@mediapipe/tasks-vision/vision_wasm_module_internal.js?url";
import wasmUrl from "@mediapipe/tasks-vision/vision_wasm_module_internal.wasm?url";
import { create } from "zustand";
import type { Answer, Ask, Found } from "./detector.worker";

export type CameraState = "off" | "asking" | "on" | "denied" | "none" | "busy" | "lost" | "failed";
export interface CameraInfo {
  state: CameraState; detail: string; devices: { id: string; name: string }[]; device: string | null; width: number; height: number;
  finder: "off" | "loading" | "ready" | "missing" | "failed"; gpu: boolean;
  /** Medidas, actualizadas unas cuatro veces por segundo. */
  fps: number; found: number; ms: number; delay: number; light: number | null;
}
const idle: CameraInfo = { state: "off", detail: "", devices: [], device: null, width: 0, height: 0, finder: "off", gpu: false, fps: 0, found: 0, ms: 0, delay: 0, light: null };
export const useCamera = create<CameraInfo>(() => idle);
const set = useCamera.setState, get = useCamera.getState;

/** Lo que ve el detector en un fotograma. `at`: cuándo lo captó la cámara, en el reloj de la página. */
export interface Seen { t: number; at: number; hands: Found[] }
type Listener = (s: Seen) => void;
const listeners = new Set<Listener>();
export const onSeen = (fn: Listener) => { listeners.add(fn); return () => void listeners.delete(fn); };

export const video = document.createElement("video");
video.muted = true; video.playsInline = true;

let worker: Worker | null = null, stream: MediaStream | null = null, busy = false, turn = 0, handle = 0;
const recent = { frames: [] as number[], ms: 0, delay: 0, told: 0 };
const post = (m: Ask, move: Transferable[] = []) => worker?.postMessage(m, move);

/** Carga el detector. El modelo sale del servidor local, que lo descargó una vez. */
export async function loadFinder() {
  if (worker && get().finder !== "failed") return;
  worker?.terminate();
  set({ finder: "loading" });
  const r = await fetch("/api/x/gestures/model").catch(() => null);
  if (!r?.ok) { set({ finder: r?.status === 409 ? "missing" : "failed" }); worker = null; return; }
  const model = await r.arrayBuffer(), mine = new Worker(new URL("./detector.worker.ts", import.meta.url), { type: "module" });
  worker = mine;
  mine.onmessage = (e: MessageEvent<Answer>) => {
    const a = e.data;
    if (a.type === "ready") { set({ finder: "ready", gpu: a.gpu }); busy = false; }
    else if (a.type === "failed") { console.error("Detector de manos:", a.message); set({ finder: "failed", detail: a.message }); busy = false; }
    else {
      busy = false;
      if (get().state !== "on") return;
      recent.ms += (a.ms - recent.ms) * 0.1;
      if (a.light !== null) set({ light: a.light });
      for (const fn of listeners) fn({ t: a.t / 1000, at: a.at, hands: a.hands });
      const now = performance.now();
      if (now - recent.told > 250) { recent.told = now; set({ found: a.hands.length, ms: recent.ms, delay: recent.delay, fps: rate(now) }); }
    }
  };
  mine.onerror = (e) => { set({ finder: "failed", detail: e.message }); };
  post({ type: "open", model, loader: new URL(loaderUrl, location.href).href, wasm: new URL(wasmUrl, location.href).href, gpu: !new URLSearchParams(location.search).has("cpu") }, [model]);
}
function rate(now: number) { recent.frames = recent.frames.filter((t) => now - t < 1500); return recent.frames.length / 1.5; }
/** Quien dibuja la mano dice cuándo salió en pantalla: así el retraso incluye todo el camino. */
export const drawn = (at: number) => { const d = performance.now() - at; if (d > 0 && d < 2000) recent.delay = recent.delay ? recent.delay + (d - recent.delay) * 0.1 : d; };
export const delayNow = () => recent.delay;

function next() {
  handle = video.requestVideoFrameCallback((now, meta) => {
    const mine = turn;
    recent.frames.push(performance.now());
    // Si el detector sigue ocupado, este fotograma se salta: mejor perder uno que acumular retraso.
    if (!busy && get().finder === "ready" && get().state === "on") {
      busy = true;
      try { const frame = new VideoFrame(video, { timestamp: Math.round(now * 1000) }), at = meta.captureTime ?? now; post({ type: "frame", frame, t: at, at }, [frame]); } catch { busy = false; }
    }
    if (mine === turn && stream) next();
  });
}

const PROBLEM: Record<string, CameraState> = { NotAllowedError: "denied", SecurityError: "denied", NotFoundError: "none", OverconstrainedError: "none", NotReadableError: "busy", AbortError: "busy" };

/** Enciende la cámara. Llamar solo desde un clic de la persona. */
export async function turnOn(click: { isTrusted: boolean }, device: string | null = get().device) {
  if (!click.isTrusted || get().state === "asking") return;
  turnOff();
  const mine = ++turn;
  set({ state: "asking", detail: "" });
  void loadFinder();
  if (!navigator.mediaDevices?.getUserMedia) { set({ state: "none" }); return; }
  try {
    const got = await navigator.mediaDevices.getUserMedia({ audio: false, video: { ...(device ? { deviceId: { exact: device } } : { facingMode: "user" }), width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 60, min: 15 } } })
      .catch((e: DOMException) => (e.name === "OverconstrainedError" ? navigator.mediaDevices.getUserMedia({ audio: false, video: device ? { deviceId: device } : true }) : Promise.reject(e)));
    if (mine !== turn) { got.getTracks().forEach((x) => x.stop()); return; }
    stream = got;
    const track = got.getVideoTracks()[0]!;
    track.onended = () => { if (stream === got) { turnOff(); set({ state: "lost" }); } };
    video.srcObject = got;
    await video.play();
    const all = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput");
    if (mine !== turn) return;
    set({ state: "on", width: video.videoWidth, height: video.videoHeight, device: track.getSettings().deviceId ?? null, devices: all.map((d, i) => ({ id: d.deviceId, name: d.label || `${i + 1}` })) });
    recent.frames = []; recent.delay = recent.ms = 0; busy = false;
    next();
  } catch (e) {
    if (mine !== turn) return;
    const name = e instanceof DOMException ? e.name : "";
    turnOff();
    set({ state: PROBLEM[name] ?? "failed", detail: e instanceof Error ? e.message : "" });
  }
}

export function turnOff() {
  turn++;
  if (handle) video.cancelVideoFrameCallback(handle);
  stream?.getTracks().forEach((x) => { x.onended = null; x.stop(); });
  stream = null;
  video.srcObject = null;
  set({ state: "off", fps: 0, found: 0, delay: 0, light: null });
}
/** Al salir del taller no queda nada encendido ni cargado. */
export function shutdown() { turnOff(); worker?.terminate(); worker = null; busy = false; set({ ...idle }); }
export const currentStream = () => stream;
