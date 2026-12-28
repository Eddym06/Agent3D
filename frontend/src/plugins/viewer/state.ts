/** Estado propio de la ventana y acciones de vista con respuesta inmediata. */
import { create } from "zustand";
import { call, CommandError, run } from "../../core/api";
import type { Camera, FaceRef, Selection, Session } from "../../core/contract.gen";
import { type Store, useStore } from "../../core/store";
import { getScene, withScene } from "../../core/scene";
import type { Stage } from "./stage";

export const useViewer = create<{
  /** Pieza o cara bajo el puntero, en el visor o en la lista. */
  hover: { part: string; face: string | null } | null;
  pick: "part" | "face";
  /** Se está arrastrando un control: la escena sigue el valor sin animar. */
  scrub: boolean;
  /** Hay una herramienta que necesita ver y tocar las demás piezas: elegir una no las vuelve transparentes. */
  solid: boolean;
  /** Una herramienta guiada recibe las caras pulsadas en lugar de la selección normal. */
  onFace: ((f: FaceRef) => void) | null;
  /** Otra herramienta se queda con el puntero: decide ella qué hay debajo (aristas, vértices) y qué hacer al pulsar. */
  probe: { move(x: number, y: number, alt: boolean): boolean; leave(): void; click(x: number, y: number, alt: boolean): void; /** Ya tiene lo que necesita: Intro es para confirmar, no para elegir más. */ full?(): boolean } | null;
}>(() => ({ hover: null, pick: "part", scrub: false, solid: false, onFace: null, probe: null }));

export const setHover = (hover: { part: string; face: string | null } | null) => {
  const old = useViewer.getState().hover;
  if (old?.part !== hover?.part || old?.face !== hover?.face) useViewer.setState({ hover });
};

/** El visor montado. Los demás plugins usan SceneApi. */
export const mounted: { stage: Stage | null } = { stage: null };

/** Envía de uno en uno y solo el último valor pendiente: arrastrar no acumula peticiones ni las desordena. */
export function latest<T>(send: (value: T) => Promise<unknown>): (value: T) => Promise<void> {
  let next: { value: T } | null = null;
  let running: Promise<void> | null = null;
  const pump = async () => {
    while (next) {
      const { value } = next;
      next = null;
      await send(value);
    }
    running = null;
  };
  return (value) => {
    next = { value };
    return (running ??= pump());
  };
}

export type SelectOp = "set" | "add" | "toggle" | "remove";

export function mergeSelection(old: Selection, parts: string[], faces: FaceRef[], op: SelectOp): Selection {
  const id = (f: FaceRef) => `${f.part}/${f.face}`;
  const mix = <T,>(current: T[], given: T[], key: (x: T) => string): T[] => {
    const has = new Set(current.map(key)), wanted = new Set(given.map(key));
    const unique = given.filter((g, i) => given.findIndex((x) => key(x) === key(g)) === i);
    if (op === "set") return unique;
    if (op === "remove") return current.filter((c) => !wanted.has(key(c)));
    const fresh = unique.filter((g) => !has.has(key(g)));
    return op === "add" ? [...current, ...fresh] : [...current.filter((c) => !wanted.has(key(c))), ...fresh];
  };
  return { parts: mix(old.parts, parts, (x) => x), faces: mix(old.faces, faces, id) };
}

const sendSelection = latest(async (s: Selection) => {
  try {
    await call("view.select", { ...s, op: "set" }, { quiet: true });
  } catch (e) {
    // Lo elegido ya no existe (otra persona o la IA lo borró): se limpia en vez de dejar un estado falso.
    if (e instanceof CommandError && e.error.code !== "offline") useStore.getState().patchSession({ selection: { parts: [], faces: [] } });
  }
});

/** Selecciona al instante en pantalla y después lo comparte. */
export function select(parts: string[], faces: FaceRef[] = [], op: SelectOp = "set") {
  const old = useStore.getState().session?.selection ?? { parts: [], faces: [] };
  const selection = mergeSelection(old, parts, faces, op);
  if (JSON.stringify(old) === JSON.stringify(selection)) return;
  useStore.getState().patchSession({ selection });
  void sendSelection(selection);
}

export const clearSelection = () => select([]);

/** Piezas que se miran a solas: las elegidas en Modelo, salvo que haya una herramienta en marcha. */
export function focused(s: Store, v: { solid: boolean; onFace: unknown; probe: unknown }): string[] | null {
  const parts = s.session?.mode === "assemble" ? s.session.selection.parts.filter((id) => s.document?.parts[id]?.visible) : [];
  return parts.length && !v.solid && !v.onFace && !v.probe ? parts : null;
}

/** Cambia la vista al instante y después la comparte. */
export function setView(patch: Partial<Session>) {
  useStore.getState().patchSession(patch);
  void run("view.set", patch);
}

/** Mientras se arrastra: solo en esta ventana. */
export function scrubView(patch: Partial<Session>) {
  useViewer.setState({ scrub: true });
  useStore.getState().patchSession(patch);
}

export function commitView(patch: Partial<Session>) {
  setView(patch);
  useViewer.setState({ scrub: false });
}

// --- Cámara -----------------------------------------------------------------------------------

const cameraKey = (c: Camera) => JSON.stringify([c.position, c.target, c.fov, c.projection].flat().map((v) => (typeof v === "number" ? +v.toPrecision(9) : v)));
const sent: string[] = [];
const sendCamera = latest((camera: Camera) => run("view.set", { camera }, { quiet: true }));

export function shareCamera(camera: Camera) {
  sent.push(cameraKey(camera));
  if (sent.length > 60) sent.shift();
  void sendCamera(camera);
}

/** El eco de nuestras propias cámaras no debe mover la vista. */
export const isOwnCamera = (c: Camera) => sent.includes(cameraKey(c));

export const isDefaultCamera = (c: Camera) => c.position.join() === "260,-320,220" && c.target.join() === "0,0,0";

export const visibleSelection = (): string[] => {
  const s = useStore.getState(), sel = s.session?.selection;
  return [...new Set([...(sel?.parts ?? []), ...(sel?.faces ?? []).map((f) => f.part)])].filter((id) => s.document?.parts[id]);
};

let returning: Camera | null = null;
/** Para lo que mueve la vista por su cuenta: recuerda dónde estaba y devuelve cómo volver. */
export function keepView(): () => void {
  let before: Camera | null = null;
  // Al saltar de un banco a otro, la vista aún viene de camino: vale el destino, no el punto por donde pasa.
  const stop = withScene((scene) => { before ??= returning ?? scene.camera(); });
  return () => {
    stop();
    const to = before;
    if (!to || !getScene()) return;
    returning = to;
    shareCamera(to);
    void getScene()!.flyTo(to).finally(() => { if (returning === to) returning = null; });
  };
}
