/** Estado público del armado: qué se está colocando, por dónde va y dónde está cada pieza ahora mismo.
 *
 * Es la única puerta para quien quiera sincronizarse con los pasos (las manos 3D, por ejemplo). Es de solo lectura.
 *
 *   import { stepProgress } from "../steps/progress";
 *   const off = stepProgress.subscribe((p) => { if (p.active) colocarMano(p.moving[0], p.gesture); });
 *   const ahora = stepProgress.getState();
 *
 * Se publica una vez por fotograma mientras algo se mueve, después de colocar las piezas en la escena, y con cada cambio de
 * paso, salto o pausa. `active` es false fuera del banco Armar o sin pasos: entonces lo demás no significa nada.
 */
import { createStore } from "zustand/vanilla";
import type { Pose, Step } from "../../core/contract.gen";
import type { Vec3 } from "../../core/scene";

export type Gesture = NonNullable<Step["gesture"]>;

export interface MovingPart {
  part: string;
  /** Por dónde va de su recorrido, 0 = punto de partida, 1 = colocada. */
  phase: number;
  /** Momento de la pieza dentro de su turno, 0–1. Con herramienta no va a la par que `phase`: hay pausas y golpes. */
  time: number;
  /** Pose absoluta en el mundo ahora mismo (mm, [x, y, z, w]). Es la que enseña la escena. */
  pose: Pose;
  /** Pose final. */
  home: Pose;
  /** Grados que le faltan por girar alrededor de `axis`; 0 si no se atornilla. */
  turnLeft: number;
  /** true mientras enrosca; en la aproximación aún no gira. */
  turning: boolean;
}

export interface StepProgress {
  active: boolean;
  playing: boolean;
  step: string | null;
  /** Posición del paso en la lista, desde 0, y total de pasos. */
  index: number;
  count: number;
  /** Fase del paso completo, 0 a 1, lineal en el tiempo. Con piezas de una en una, cada una ocupa una parte. */
  phase: number;
  /** Segundos que dura el paso a velocidad normal, y velocidad actual. */
  duration: number;
  speed: number;
  action: NonNullable<Step["action"]>;
  gesture: Gesture;
  /** Todas las piezas del paso. */
  parts: string[];
  /** Las que se mueven a la vez en este instante: una al atornillar o presionar; si no, todas las del paso. */
  moving: MovingPart[];
  /** Vueltas que se enseñan: menos que las de verdad, que serían un borrón. */
  turns: number;
  /** Sentido de entrada, unitario, en el mundo; [0, 0, 0] si el paso no tiene recorrido. */
  heading: Vec3;
}

export const idle: StepProgress = {
  active: false, playing: false, step: null, index: 0, count: 0, phase: 0, duration: 0, speed: 1, action: "place", gesture: "none", parts: [], moving: [], turns: 0, heading: [0, 0, 0],
};

/** Solo lo escribe el reproductor de pasos (state.ts). */
export const stepProgress = createStore<StepProgress>(() => idle);
