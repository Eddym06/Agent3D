/** Busca las manos en cada fotograma, fuera del hilo de la interfaz para que el 3D no pierda fluidez. Nada de lo que ve sale de este hilo salvo puntos. */
import { HandLandmarker } from "@mediapipe/tasks-vision";

export interface Found { /** Mano según el detector, ya en la imagen sin reflejar. */ side: "right" | "left"; score: number; image: number[]; world: number[] }
export type Ask = { type: "open"; model: ArrayBuffer; loader: string; wasm: string; gpu: boolean } | { type: "frame"; frame: VideoFrame | ImageBitmap; t: number; at: number };
export type Answer = { type: "ready"; gpu: boolean; ms: number } | { type: "failed"; message: string } | { type: "hands"; t: number; at: number; ms: number; light: number | null; hands: Found[] };

let finder: HandLandmarker | null = null, frames = 0;
const eye = new OffscreenCanvas(32, 18), look = eye.getContext("2d", { willReadFrequently: true })!;
const say = (a: Answer) => postMessage(a);
const round = (v: number, k: number) => Math.round(v * k) / k;

/** Luz media de la imagen, 0–1. */
function light(frame: CanvasImageSource): number {
  look.drawImage(frame, 0, 0, 32, 18);
  const d = look.getImageData(0, 0, 32, 18).data;
  let sum = 0;
  for (let i = 0; i < d.length; i += 4) sum += 0.2126 * d[i]! + 0.7152 * d[i + 1]! + 0.0722 * d[i + 2]!;
  return sum / (d.length / 4) / 255;
}

async function open(m: Extract<Ask, { type: "open" }>) {
  const start = performance.now(), make = (delegate: "GPU" | "CPU") => HandLandmarker.createFromOptions({ wasmLoaderPath: m.loader, wasmBinaryPath: m.wasm }, {
    baseOptions: { modelAssetBuffer: new Uint8Array(m.model.slice(0)), delegate }, runningMode: "VIDEO", numHands: 2, minHandDetectionConfidence: 0.5, minHandPresenceConfidence: 0.5, minTrackingConfidence: 0.5,
  });
  let gpu = m.gpu;
  try { finder = await make(gpu ? "GPU" : "CPU"); } catch (e) { if (!gpu) throw e; gpu = false; finder = await make("CPU"); }
  // La primera imagen compila los programas: que no le toque a la persona.
  const blank = new OffscreenCanvas(64, 64);
  blank.getContext("2d")!.fillRect(0, 0, 64, 64);
  finder.detectForVideo(blank, 1);
  say({ type: "ready", gpu, ms: performance.now() - start });
}

onmessage = (e: MessageEvent<Ask>) => {
  const m = e.data;
  if (m.type === "open") { open(m).catch((x: unknown) => say({ type: "failed", message: x instanceof Error ? x.message : String(x) })); return; }
  if (!finder) { m.frame.close(); return; }
  const start = performance.now();
  try {
    const r = finder.detectForVideo(m.frame, Math.max(2, m.t));
    const flat = (v: { x: number; y: number; z: number }[]) => v.flatMap((p) => [round(p.x, 1e6), round(p.y, 1e6), round(p.z, 1e6)]);
    say({
      type: "hands", t: m.t, at: m.at, ms: performance.now() - start, light: frames++ % 12 === 0 ? light(m.frame) : null,
      hands: r.landmarks.map((p, i) => ({ side: r.handedness[i]?.[0]?.categoryName === "Left" ? "left" : "right", score: r.handedness[i]?.[0]?.score ?? 0, image: flat(p), world: flat(r.worldLandmarks[i]!) })),
    });
  } catch (x) { say({ type: "failed", message: x instanceof Error ? x.message : String(x) }); } finally { m.frame.close(); }
};
