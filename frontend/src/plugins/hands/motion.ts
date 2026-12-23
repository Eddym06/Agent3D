/** Qué hace la mano en cada momento del paso. Solo depende de la fase, así que arrastrar la barra de tiempo funciona igual que reproducir. */
import { Matrix4, Quaternion, Vector3 } from "three";
import type { Vec3 } from "../../core/scene";
import { type Grasp, mix, open, type Solved } from "./solve";
import type { Posture } from "./anatomy";

export const smooth = (lo: number, hi: number, x: number) => { const t = Math.min(Math.max((x - lo) / (hi - lo), 0), 1); return t * t * (3 - 2 * t); };

/** Reparto de la fase de una pieza: llegar, sujetar y retirarse. */
export const REACH = 0.15, LEAVE = 0.85;
/** Distancia desde la que llega, mm de mano real. */
const AWAY = 62;

export interface Moment {
  /** Fase de la pieza, 0–1. */
  phase: number;
  /** 0–1 mientras enrosca; null si no gira. */
  thread: number | null;
  /** Vaivenes de la muñeca durante la rosca. */
  strokes: number;
  /** Movimiento de la pieza desde su sitio montado, sin contar el giro de la rosca. */
  carry: Matrix4;
  /** Eje de avance, en el mundo. */
  heading: Vec3;
  /** Con «reducir movimiento» la mano aparece y desaparece en su sitio, sin viajes ni vaivén. */
  still?: boolean;
}

/** Vaivén de enroscar: gira apretando y vuelve con los dedos algo abiertos. Entre −1 y 1. */
export function stroke(t: number): { turn: number; loose: number } {
  const x = t - Math.floor(t), work = 0.66;
  return x < work ? { turn: -1 + 2 * smooth(0, 1, x / work), loose: 0 } : { turn: 1 - 2 * smooth(0, 1, (x - work) / (1 - work)), loose: Math.sin((Math.PI * (x - work)) / (1 - work)) };
}

export function handAt(g: Grasp, s: Solved, m: Moment): { posture: Posture; world: Matrix4; opacity: number } {
  const u = m.phase, arrive = smooth(0, REACH, u), leave = smooth(LEAVE, 1, u), away = m.still ? 0 : 1 - arrive + leave;
  // Los dedos abrazan la pieza al final de la llegada y la sueltan antes de irse.
  let loose = m.still ? 0 : 1 - smooth(REACH * 0.45, REACH, u) + smooth(LEAVE, LEAVE + 0.07, u);
  const a = new Vector3(...g.approach), c = new Vector3(...g.close), point = new Vector3(...g.point), shift = new Vector3(), spin = new Quaternion();
  // Las manos que sujetan por los lados se abren hacia fuera; las demás vuelven por donde vinieron.
  if (g.style === "hold") shift.addScaledVector(c, 0.7).addScaledVector(a, -0.45); else shift.addScaledVector(a, -1);
  shift.multiplyScalar(AWAY * g.scale * away);
  if (m.thread !== null && !m.still && m.thread > 0 && m.thread < 1) {
    // Empieza y acaba centrado, para que no haya saltos al agarrar ni al soltar.
    const w = stroke(m.thread * m.strokes + 0.33), ease = smooth(0, 0.06, m.thread) * (1 - smooth(0.94, 1, m.thread));
    spin.setFromAxisAngle(new Vector3(...m.heading), w.turn * ease * 0.42);
    loose = Math.max(loose, w.loose * ease * 0.24);
  } else if (g.style === "uncap" && !m.still) {
    // Destapar: al soltar, la muñeca vuelca hacia atrás como quien levanta una tapa.
    spin.setFromAxisAngle(a.clone().cross(c).normalize(), leave * 0.7);
  }
  const around = new Matrix4().makeTranslation(point.clone().add(shift)).multiply(new Matrix4().makeRotationFromQuaternion(spin)).multiply(new Matrix4().makeTranslation(point.clone().negate()));
  const gentle = g.style === "press" || g.style === "push" || g.style === "hold" ? 0.45 : 1;
  return {
    posture: loose > 0 ? mix(s.posture, open(s.posture, gentle), Math.min(loose, 1)) : s.posture,
    world: m.carry.clone().multiply(around).multiply(s.wrist),
    opacity: smooth(0, REACH * 0.6, u) * (1 - smooth(LEAVE + 0.05, 1, u)),
  };
}

/** Desplazamiento de una pieza desde su sitio, quitándole el giro de la rosca: la mano no da vueltas con el tornillo. */
export function carried(pose: { position: Vec3; quat: number[] }, home: { position: Vec3; quat: number[] }, com: Vec3, turnLeft: number, axis: Vec3 | null, heading: Vec3): Matrix4 {
  const q = new Quaternion(...(pose.quat as [number, number, number, number])), h = new Quaternion(...(home.quat as [number, number, number, number])), at = new Vector3(...home.position);
  const center = new Vector3(...com).applyQuaternion(h).add(at), total = q.multiply(h.invert());
  const move = new Vector3(...pose.position).sub(center).sub(at.clone().sub(center).applyQuaternion(total));
  if (axis && turnLeft) {
    const a = new Vector3(...axis).normalize();
    if (a.dot(new Vector3(...heading)) < -1e-9) a.negate();
    total.multiply(new Quaternion().setFromAxisAngle(a, (turnLeft * Math.PI) / 180));
  }
  return new Matrix4().makeTranslation(center.clone().add(move)).multiply(new Matrix4().makeRotationFromQuaternion(total)).multiply(new Matrix4().makeTranslation(center.negate()));
}
