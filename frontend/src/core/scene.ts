/** Contrato entre el visor (plugin viewer) y los demás plugins. Nadie más toca three.js directamente sobre la escena. */
import type { Box3, BufferGeometry, Camera as ThreeCamera, Group, Material, Object3D, Scene, WebGLRenderer } from "three";
import type { Camera, Pose } from "./contract.gen";

export type Vec3 = [number, number, number];
export interface PickHit { part: string; face: string | null; point: Vec3; normal: Vec3 }
export interface CaptureOptions { width: number; height: number; camera?: Camera; transparent?: boolean; layers?: boolean }

/** El lienzo prestado. Cada `shot` dibuja lo que la escena tenga puesto en ese momento, sin esperas. */
export interface Film {
  /** `layers`: capas de otros plugins que salen, por su nombre. El lienzo devuelto vale hasta el siguiente. */
  shot(camera: Camera, layers: readonly string[]): HTMLCanvasElement;
  end(): void;
}

export interface SceneApi {
  /** Acceso de solo lectura para casos avanzados. */
  readonly three: { scene: Scene; camera: ThreeCamera; renderer: WebGLRenderer; canvas: HTMLCanvasElement };
  partIds(): string[];
  partObject(id: string): Object3D | undefined;
  /** Pose temporal (simulación, animación, arrastre). null devuelve la pieza a la del documento. No genera comandos. */
  setTransientPose(id: string, pose: Pose | null): void;
  clearTransientPoses(): void;
  /** Oculta o atenúa una pieza de forma temporal, sin tocar el documento. null la restaura. `pending` la atenúa y calla su contorno de selección: aún no está puesta. */
  setTransientVisibility(id: string, state: "hidden" | "ghost" | "pending" | null): void;
  clearTransientVisibility(): void;
  /** Sustituye la apariencia de una pieza, por ejemplo con un mapa de tensiones. null la restaura. */
  setPartOverlay(id: string, overlay: { geometry: BufferGeometry; material: Material } | null): void;
  /** Viste una pieza con un modelo más detallado, en sus propias coordenadas. Medir, elegir y chocar siguen usando su forma. null la desviste; el dueño libera el modelo. */
  setPartLook(id: string, look: Object3D | null): void;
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
  /** `skip`: una pieza que no cuenta, para ver lo que hay detrás de ella. */
  pick(clientX: number, clientY: number, skip?: string): PickHit | null;
  capture(opts: CaptureOptions): Promise<Blob>;
  /** Presta el lienzo para grabar. Mientras tanto la pantalla no se dibuja; hay que acabar siempre con `end`. */
  film(width: number, height: number): Film;
  /** Lo que ocupa todo lo visible, mm. */
  worldBox(): Box3;
  /** Dibuja en unas gafas. `rig` lleva la cabeza y las manos (metros, Y arriba) a la escena; `each` se llama en cada fotograma. Devuelve cómo volver a la pantalla. */
  presentXr(session: XRSession, rig: Group, each: () => void): Promise<() => void>;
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

/** Ejecuta `fn` cuando el visor esté listo; lo que devuelva se llama al desmontar. */
export function withScene(fn: Ready): () => void {
  waiting.set(fn, current ? fn(current) : undefined);
  return () => {
    const cleanup = waiting.get(fn);
    if (cleanup) cleanup();
    waiting.delete(fn);
  };
}
