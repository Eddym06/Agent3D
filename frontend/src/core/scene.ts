/** Contrato entre el visor (plugin viewer) y los demás plugins. Nadie más toca three.js directamente sobre la escena. */
import type { BufferGeometry, Camera as ThreeCamera, Material, Object3D, Scene, WebGLRenderer } from "three";
import type { Camera, Pose } from "./contract.gen";

export type Vec3 = [number, number, number];
export interface PickHit { part: string; face: string | null; point: Vec3; normal: Vec3 }
export interface CaptureOptions { width: number; height: number; camera?: Camera; transparent?: boolean; layers?: boolean }

export interface SceneApi {
  /** Acceso de solo lectura para casos avanzados. */
  readonly three: { scene: Scene; camera: ThreeCamera; renderer: WebGLRenderer; canvas: HTMLCanvasElement };
  partIds(): string[];
  partObject(id: string): Object3D | undefined;
  /** Pose temporal (simulación, animación, arrastre). null devuelve la pieza a la del documento. No genera comandos. */
  setTransientPose(id: string, pose: Pose | null): void;
  clearTransientPoses(): void;
  /** Oculta o atenúa una pieza de forma temporal, sin tocar el documento. null la restaura. */
  setTransientVisibility(id: string, state: "hidden" | "ghost" | null): void;
  clearTransientVisibility(): void;
  /** Sustituye la apariencia de una pieza, por ejemplo con un mapa de tensiones. null la restaura. */
  setPartOverlay(id: string, overlay: { geometry: BufferGeometry; material: Material } | null): void;
  /** Añade contenido propio en coordenadas del mundo (mm). Devuelve cómo quitarlo; el dueño libera sus recursos. */
  addLayer(name: string, object: Object3D): () => void;
  /** Bucle por fotograma. Mientras haya suscriptores se dibuja en continuo; si no, solo bajo demanda. */
  onFrame(fn: (dt: number, now: number) => void): () => void;
  invalidate(): void;
  fit(ids?: string[], ms?: number): Promise<void>;
  flyTo(camera: Partial<Camera>, ms?: number): Promise<void>;
  camera(): Camera;
  /** Del mundo a píxeles CSS relativos al visor. */
  project(point: Vec3): { x: number; y: number; visible: boolean };
  /** Centro visible de una pieza o cara, en el mundo. */
  anchor(part: string, face?: string | null): Vec3 | null;
  pick(clientX: number, clientY: number): PickHit | null;
  capture(opts: CaptureOptions): Promise<Blob>;
}

type Ready = (scene: SceneApi) => void | (() => void);
let current: SceneApi | null = null;
const waiting = new Map<Ready, (() => void) | void>();

/** Solo lo llama el visor al montarse (y con null al desmontarse). */
export function provideScene(scene: SceneApi | null) {
  current = scene;
  for (const [fn, cleanup] of waiting) {
    if (cleanup) cleanup();
    waiting.set(fn, scene ? fn(scene) : undefined);
  }
}

export const getScene = () => current;

let returning: Camera | null = null;
/** Para lo que mueve la vista por su cuenta: recuerda dónde estaba y devuelve cómo volver. */
export function keepView(): () => void {
  let before: Camera | null = null;
  // Al saltar de un banco a otro, la vista aún viene de camino: vale el destino, no el punto por donde pasa.
  const stop = withScene((scene) => { before ??= returning ?? scene.camera(); });
  return () => {
    stop();
    const to = before;
    if (!to || !current) return;
    returning = to;
    void current.flyTo(to).finally(() => { if (returning === to) returning = null; });
  };
}

/** Ejecuta `fn` cuando el visor esté listo; lo que devuelva se llama al desmontar. */
export function withScene(fn: Ready): () => void {
  waiting.set(fn, current ? fn(current) : undefined);
  return () => {
    const cleanup = waiting.get(fn);
    if (cleanup) cleanup();
    waiting.delete(fn);
  };
}
