/** Una toma inventada con la verdad conocida: enroscar a vaivenes con la mano 3D. Solo la usan las pruebas y el vídeo de prueba. */
import { Matrix4, Quaternion, Vector3 } from "three";
import type { Posture } from "../hands/anatomy";
import { smooth } from "../hands/motion";
import { lerpPosture, OPEN } from "./grip";
import { flat } from "./landmarks";
import type { Frames, HandFrame, Setup } from "./types";

export const SETUP: Setup = { hand_mm: 185, hand_measured: false, table: false, opened: false, fov_deg: 60, mirrored: false, width: 640, height: 480 };
/** Fases de verdad de la toma, en segundos. */
export const TRUTH = { grasp: 0.9, act: 1.2, release: 4.2, back: 4.5, end: 5.4, strokes: 5, deg: 70 };

/** Muñeca y postura en el instante `t`: llega, cierra, da cinco vaivenes alrededor de `axis` (en los ejes de la mano), suelta y se va. */
export function screwing(t: number, axis: Vector3, center: Vector3): { posture: Posture; quat: Quaternion; pos: Vector3; turn: number } {
  const q = TRUTH, near = smooth(0, q.grasp, t) * (1 - smooth(q.back, q.end, t)), hold = smooth(q.grasp, q.act, t) * (1 - smooth(q.release, q.back, t));
  const one = (q.release - q.act) / q.strokes, x = Math.min(Math.max((t - q.act) / one, 0), q.strokes), f = x >= q.strokes ? 0 : x - Math.floor(x);
  // Dos tercios de avance y uno de retorno; el último vaivén no vuelve.
  const last = x > q.strokes - 1, turn = t >= q.release ? q.deg : f < 0.66 ? q.deg * smooth(0, 0.66, f) : last ? q.deg : q.deg * (1 - smooth(0.66, 1, f));
  // A derechas visto desde fuera es negativo alrededor del eje que sale.
  const quat = new Quaternion().setFromAxisAngle(axis, (-turn * (1 - smooth(q.back, q.end, t)) * Math.PI) / 180);
  const pos = center.clone().sub(center.clone().applyQuaternion(quat)).add(new Vector3(120, 160, -30).multiplyScalar(1 - near));
  return { posture: lerpPosture(OPEN.none, OPEN.driver, hold), quat, pos, turn };
}

export function screwTake(fps = 30, axis = new Vector3(0.72, -0.62, 0.3).normalize(), center = new Vector3(-2, 66, -28)): Frames {
  const n = Math.round(TRUTH.end * fps) + 1, t = Array.from({ length: n }, (_, i) => i / fps);
  return { t, hands: { right: t.map((x): HandFrame => { const s = screwing(x, axis, center); return { conf: 0.95, seen: [1, 1, 1, 1, 1], posture: flat(s.posture), pos: s.pos.toArray(), quat: s.quat.toArray() as HandFrame["quat"] }; }) } };
}
export const at = (pos: Vector3, quat: Quaternion, k = 1) => new Matrix4().compose(pos, quat, new Vector3(k, k, k));
