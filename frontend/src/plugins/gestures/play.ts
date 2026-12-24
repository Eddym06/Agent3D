/** De un gesto grabado a la mano y la herramienta del simulador: la punta al tornillo, el eje al del paso, y la fase central las veces que haga falta. */
import { Matrix4, Quaternion, Vector3 } from "three";
import type { Vec3 } from "../../core/scene";
import type { Posture } from "../hands/anatomy";
import { smooth } from "../hands/motion";
import { decodeFrames } from "./codec";
import { aperture, HOLDS, lerpPosture, OPEN, pinchPoint, seatWith, twistOf, wrap } from "./grip";
import { HAND_MM, unflat } from "./landmarks";
import { indexAt, signals, strokes } from "./signals";
import type { Frames, GestureFile, Handle, Phases, Side, Take, Tool } from "./types";

export interface Target { /** Donde apoya la punta. */ point: Vec3; /** Hacia fuera de la pieza. */ axis: Vec3; /** Lado por el que entra la mano. */ side: Vec3 }

/** Un instante, en los ejes de trabajo: punta en el origen al actuar, Z hacia fuera e Y hacia la mano. mm reales. */
interface Key { t: number; tip: Vector3; tilt: Quaternion; twist: number; posture: Posture; /** Con la herramienta ya en la mano: así llega y se va en un paso. */ carried: Posture; open: number; conf: number; other: { posture: Posture; pos: Vector3; quat: Quaternion; conf: number } | null }
export interface Motion {
  keys: Key[]; phases: Phases; trim: [number, number]; side: Side; tool: Tool; size: number;
  /** De la herramienta a la mano, sin reflejar todavía la izquierda. */
  grip: Matrix4;
  /** Trozo de la fase central que se repite, y lo que avanza en él, en grados. */
  loop: [number, number]; drive: number; /** Parte del trozo en que avanza; el resto es el retorno. */ peak: number; /** Giro que se tomó como centro, radianes. */ zero: number;
  /** +1 si aprieta girando a derechas visto desde fuera. */
  way: 1 | -1;
  /** Ejes de trabajo vistos desde donde se grabó. */
  work: Matrix4;
  /** La toma en los ejes de trabajo, para guardarla sin rastro de dónde estaba la cámara. */
  toWork(f: Frames): Frames;
  /** Una dirección de antes, en los ejes de trabajo. */
  upInWork(v: Vec3): Vec3;
}

const Z = new Vector3(0, 0, 1);
const mean = (v: Vector3[]) => v.reduce((a, b) => a.add(b), new Vector3()).divideScalar(Math.max(v.length, 1));
const MIRROR = new Matrix4().makeScale(-1, 1, 1);
const median = (v: number[]) => [...v].sort((a, b) => a - b)[v.length >> 1] ?? 0;

export function meanPosture(rows: Posture[]): Posture {
  const flat = rows.map((p) => Object.values(p).flat() as number[]), keys = Object.keys(rows[0]!) as (keyof Posture)[];
  let i = 0;
  return Object.fromEntries(keys.map((k) => [k, rows[0]![k].map(() => { const x = median(flat.map((r) => r[i]!)); i++; return x; })])) as unknown as Posture;
}

/** Deja la toma lista para reproducir con esa herramienta. `handle` es el de la talla elegida. */
export function prepare(g: Pick<GestureFile, "hand" | "fit" | "setup" | "direction">, take: Pick<Take, "phases" | "trim">, frames: Frames, tool: Tool, handle: Handle | null): Motion {
  const rows = frames.hands[g.hand]!, other = frames.hands[g.hand === "right" ? "left" : "right"], t = frames.t, size = g.setup.hand_mm / HAND_MM, { phases, trim } = take;
  const a = indexAt(t, phases.act), b = Math.max(indexAt(t, phases.release), a + 1), acting = rows.slice(a, b + 1), seen = acting.filter((h) => h.conf > 0), core = (seen.length ? seen : acting).map((h) => unflat(h.posture));
  const held = meanPosture(core);
  let grip: Matrix4, closed: Posture | null = null;
  if (handle && tool.grip !== "none") {
    grip = seatWith(tool.grip, handle, tool.motion, held, size, g.fit, "right");
    closed = wrap(lerpPosture(OPEN[tool.grip], held, 0.35), handle, grip, size, HOLDS[tool.grip]).posture;
  } else {
    // Sin herramienta, la punta es el punto entre las yemas y el eje, el del antebrazo.
    grip = new Matrix4().makeTranslation(pinchPoint(held).multiplyScalar(size)).multiply(new Matrix4().makeRotationFromQuaternion(new Quaternion().setFromUnitVectors(Z, new Vector3(0, -0.94, 0.34).normalize())));
  }
  const seat = g.hand === "left" ? MIRROR.clone().multiply(grip).multiply(MIRROR) : grip;
  const wrists = rows.map((h) => new Matrix4().compose(new Vector3(...h.pos), new Quaternion(...h.quat), new Vector3(1, 1, 1))), tools = wrists.map((w) => w.clone().multiply(seat));
  const tips = tools.map((m) => new Vector3().setFromMatrixPosition(m)), out = tools.map((m) => Z.clone().transformDirection(m));
  const origin = mean(tips.slice(a, b + 1).map((v) => v.clone())), z = mean(out.slice(a, b + 1).map((v) => v.clone())).normalize();
  // Y, hacia donde queda la mano: por la palanca si la hay; si no, por el antebrazo.
  const lever = handle && Math.abs(handle.to[1] - 0) > 30 ? new Vector3(0, 1, 0) : null;
  const y = mean(tools.slice(a, b + 1).map((m, i) => (lever ? lever.clone().transformDirection(m) : new Vector3().setFromMatrixPosition(wrists[a + i]!).sub(tips[a + i]!).normalize())));
  y.addScaledVector(z, -y.dot(z));
  if (y.lengthSq() < 1e-6) y.set(1, 0, 0).addScaledVector(z, -z.x);
  y.normalize();
  const work = new Matrix4().makeBasis(y.clone().cross(z), y, z).setPosition(origin), into = work.clone().invert();
  let last = 0;
  const keys = tools.map((m, i): Key => {
    const rel = into.clone().multiply(m), q = new Quaternion().setFromRotationMatrix(rel), { twist, tilt } = twistOf(q);
    let angle = twist;
    while (i && angle - last > Math.PI) angle -= 2 * Math.PI;
    while (i && angle - last < -Math.PI) angle += 2 * Math.PI;
    last = angle;
    const o = other?.[i], from = o && into.clone().multiply(new Matrix4().compose(new Vector3(...o.pos), new Quaternion(...o.quat), new Vector3(1, 1, 1)));
    const own = unflat(rows[i]!.posture), hold = closed ? smooth(phases.grasp, Math.max(phases.act, phases.grasp + 0.05), t[i]!) * (1 - smooth(phases.release, Math.max(phases.back, phases.release + 0.05), t[i]!)) : 0;
    return {
      t: t[i]!, tip: new Vector3().setFromMatrixPosition(rel), tilt, twist: angle, posture: closed ? lerpPosture(own, squeeze(closed, own, held, tool), hold) : own, carried: closed ? squeeze(closed, own, held, tool) : own, open: aperture(own), conf: rows[i]!.conf,
      other: o && from ? { posture: unflat(o.posture), pos: new Vector3().setFromMatrixPosition(from), quat: new Quaternion().setFromRotationMatrix(from), conf: o.conf } : null,
    };
  });
  const spin = new Quaternion().setFromRotationMatrix(into);
  const toWork = (f: Frames): Frames => ({ t: f.t, hands: Object.fromEntries(Object.entries(f.hands).map(([side, list]) => [side, list.map((h) => { const q = spin.clone().multiply(new Quaternion(...h.quat)); return { ...h, pos: new Vector3(...h.pos).applyMatrix4(into).toArray(), quat: [q.x, q.y, q.z, q.w] as [number, number, number, number] }; })])) });
  // El giro medio al actuar es el cero: así la mano queda centrada en el lado que se elija.
  const zero = median(keys.slice(a, b + 1).map((k) => k.twist));
  for (const k of keys) k.twist -= zero;
  const way = g.direction === "cw" ? 1 : -1, turned = keys.map((k) => (-way * k.twist * 180) / Math.PI), { loop, drive, peak } = pickLoop(t, turned, a, b);
  return { keys, phases, trim, side: g.hand, tool, size, grip, loop, drive, peak, way, work, toWork, zero, upInWork: (v) => new Vector3(...v).applyQuaternion(spin).toArray() };
}

/** Los dedos se quedan sobre el mango, pero en pinzas y alicates siguen abriendo y cerrando como la persona. */
function squeeze(closed: Posture, own: Posture, held: Posture, tool: Tool): Posture {
  if (tool.motion !== "squeeze") return closed;
  const part = (d: "index" | "middle" | "ring" | "pinky", k: number) => closed[d].map((v, i) => (i ? v + Math.min(0, Math.max(-14, (own[d][i]! - held[d][i]!) * k)) : v)) as [number, number, number];
  return { thumb: closed.thumb, index: part("index", 0.4), middle: part("middle", 0.4), ring: part("ring", 0.4), pinky: part("pinky", 0.4) };
}

/** Trozo de la fase central que empieza y acaba igual, para repetirlo sin saltos: de un arranque de vaivén al siguiente. */
function pickLoop(t: readonly number[], turned: readonly number[], a: number, b: number): Pick<Motion, "loop" | "drive" | "peak"> {
  const all = strokes(turned, a, b);
  const one = all[0];
  if (all.length < 2) return { loop: [t[a]!, t[b]!], drive: one?.deg ?? 0, peak: one ? (t[one.to]! - t[a]!) / Math.max(t[b]! - t[a]!, 1e-6) : 1 };
  // Un ciclo entero, el que mejor cierra.
  let best = 0, miss = Infinity;
  for (let i = 0; i + 1 < all.length; i++) { const d = Math.abs(turned[all[i]!.from]! - turned[all[i + 1]!.from]!) + Math.abs(all[i]!.deg - median(all.map((s) => s.deg))); if (d < miss) { miss = d; best = i; } }
  const from = t[all[best]!.from]!, to = t[all[best + 1]!.from]!;
  return { loop: [from, to], drive: all[best]!.deg, peak: (t[all[best]!.to]! - from) / Math.max(to - from, 1e-6) };
}

function sample(m: Motion, t: number): Key {
  const k = m.keys, i = Math.min(indexOf(k, t), k.length - 2), a = k[Math.max(i, 0)]!, b = k[Math.max(i, 0) + 1]!, u = Math.min(Math.max((t - a.t) / Math.max(b.t - a.t, 1e-6), 0), 1);
  return blend(a, b, u);
}
function indexOf(k: Key[], t: number) { let lo = 0, hi = k.length - 1; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (k[m]!.t <= t) lo = m; else hi = m - 1; } return lo; }
const blend = (a: Key, b: Key, u: number): Key => ({
  t: a.t + (b.t - a.t) * u, tip: a.tip.clone().lerp(b.tip, u), tilt: a.tilt.clone().slerp(b.tilt, u), twist: a.twist + (b.twist - a.twist) * u, posture: lerpPosture(a.posture, b.posture, u), carried: lerpPosture(a.carried, b.carried, u),
  open: a.open + (b.open - a.open) * u, conf: Math.min(a.conf, b.conf),
  other: a.other && b.other ? { posture: lerpPosture(a.other.posture, b.other.posture, u), pos: a.other.pos.clone().lerp(b.other.pos, u), quat: a.other.quat.clone().slerp(b.other.quat, u), conf: Math.min(a.other.conf, b.other.conf) } : a.other,
});

/** Parte de la fase del paso que ocupan llegar, actuar y retirarse. Al enroscar, la pieza viaja hasta 0,4 y gira después. */
export const SPAN = { arrive: 0.2, thread: 0.4, leave: 0.9 } as const;
/** Más deprisa que esto un vaivén ya no se distingue: mejor enseñar menos. s */
const FASTEST = 0.42;
/** Lo que sale la llave del tornillo para volver atrás, mm. */
const LIFT = 9;

export interface Moment {
  /** Fase de la pieza, 0–1. */ phase: number;
  /** Vueltas del paso; 0 si no se atornilla. */ turns: number;
  /** Segundos que dura la pieza en este paso. */ seconds: number;
  /** Grados que ha girado ya la pieza al enroscar, con el signo del mundo alrededor del eje hacia fuera. */ spun: number;
  /** Movimiento de la pieza desde su sitio montado, sin el giro de la rosca. */ carry: Matrix4;
  repeats?: number | null; yaw?: number;
  /** Tamaño con que se dibuja la mano en un conjunto pequeño. */ scale: number;
  /** Reducir movimiento: aparece y desaparece en su sitio. */ still?: boolean;
}
export interface Shown {
  hands: { side: Side; posture: Posture; world: Matrix4; opacity: number }[];
  tool: { world: Matrix4; spin: number; open: number; opacity: number } | null;
  /** Vaivenes que se enseñan y los que harían falta de verdad. */ repeats: { shown: number; real: number };
}

export function repeatsFor(m: Motion, turns: number, seconds: number, asked?: number | null): { shown: number; real: number } {
  const real = turns && m.drive > 5 ? Math.max(1, Math.round((Math.abs(turns) * 360) / m.drive)) : 1;
  if (asked) return { shown: asked, real };
  const room = seconds * (SPAN.leave - (turns ? SPAN.thread : SPAN.arrive));
  return { shown: turns ? Math.max(1, Math.min(real, Math.floor(room / FASTEST))) : 1, real };
}

/** Lleva los ejes de trabajo al tornillo. */
export function workAt(target: Target, yaw: number, scale: number, carry: Matrix4): Matrix4 {
  const z = new Vector3(...target.axis).normalize(), y = new Vector3(...target.side);
  y.addScaledVector(z, -y.dot(z));
  if (y.lengthSq() < 1e-9) y.set(Math.abs(z.x) < 0.9 ? 1 : 0, Math.abs(z.x) < 0.9 ? 0 : 1, 0).addScaledVector(z, -(Math.abs(z.x) < 0.9 ? z.x : z.y));
  y.normalize().applyAxisAngle(z, (yaw * Math.PI) / 180);
  return carry.clone().multiply(new Matrix4().makeBasis(y.clone().cross(z), y, z).setPosition(new Vector3(...target.point))).scale(new Vector3(scale, scale, scale));
}

/** Cuánto se aleja la mano al llegar e irse: lo grabado, sin salirse de la pantalla. */
const soft = (v: Vector3, most: number) => { const d = v.length(); return d < 1e-6 ? v : v.multiplyScalar(most / (d + most)); };

export function perform(m: Motion, target: Target, at: Moment): Shown {
  const { phases: p, trim } = m, threading = at.turns !== 0, begin = threading ? SPAN.thread : SPAN.arrive, u = Math.min(Math.max(at.phase, 0), 1);
  const repeats = repeatsFor(m, at.turns, at.seconds, at.repeats);
  let key: Key, returning = 0;
  if (u < SPAN.arrive || at.still) key = sample(m, at.still ? (p.act + p.release) / 2 : trim[0] + (p.act - trim[0]) * (u / SPAN.arrive));
  else if (u < begin) key = sample(m, p.act);
  else if (u <= SPAN.leave) {
    // La última vez no hay retorno: acaba donde se suelta.
    const s = ((u - begin) / (SPAN.leave - begin)) * (repeats.shown - (threading && m.peak < 0.98 ? 1 - m.peak : 0)), [a, b] = repeats.shown > 1 || threading ? m.loop : [p.act, p.release], n = Math.min(Math.floor(s), repeats.shown - 1), f = s - n;
    key = sample(m, a + (b - a) * f);
    // Costura entre una vuelta y la siguiente: el final se funde con el principio.
    if (repeats.shown > 1) { const seam = 0.14; if (f > 1 - seam) key = blend(key, sample(m, a), smooth(1 - seam, 1, f)); }
    // En el retorno la llave sale del tornillo y vuelve a entrar.
    if (threading && f > m.peak && m.peak < 0.98) returning = Math.sin((Math.PI * (f - m.peak)) / (1 - m.peak)) ** 2;
    // La vuelta elegida no tiene por qué empezar justo donde se agarró ni acabar donde se soltó.
    const edge = 0.04;
    if (u < begin + edge) key = blend(sample(m, p.act), key, smooth(begin, begin + edge, u));
    if (u > SPAN.leave - edge) key = blend(key, sample(m, p.release), smooth(SPAN.leave - edge, SPAN.leave, u));
  } else key = sample(m, p.release + (trim[1] - p.release) * ((u - SPAN.leave) / (1 - SPAN.leave)));

  // Mientras actúa, la punta no se mueve del tornillo; fuera de ahí, manda lo grabado.
  const on = at.still ? 1 : smooth(0, SPAN.arrive, u) * (1 - smooth(SPAN.leave, 1, u)), free = 1 - on;
  const strikes = m.tool.motion === "strike", tip = strikes && on > 0.5 ? new Vector3(0, 0, Math.max(0, soft(key.tip.clone(), 140).z - lowest(m))) : soft(key.tip.clone(), 130).multiplyScalar(free);
  // Al llegar e irse, siempre por fuera: nunca atravesando la pieza.
  tip.z = Math.max(tip.z, 0) + (at.still ? 0 : 46 * free);
  if (m.tool.motion === "swing") tip.z += LIFT * returning;
  const upright = m.tool.motion === "none" || m.tool.motion === "squeeze" ? 0.75 : m.tool.motion === "strike" ? 0.9 : 0.15;
  const tilt = new Quaternion().slerp(key.tilt, Math.min(1, free + upright * on));
  const local = new Matrix4().compose(tip, tilt.multiply(new Quaternion().setFromAxisAngle(Z, key.twist)), new Vector3(1, 1, 1));
  const base = workAt(target, at.yaw ?? 0, at.scale / m.size, at.carry), world = base.clone().multiply(local);
  const opacity = at.still ? smooth(0, 0.08, u) * (1 - smooth(0.94, 1, u)) : smooth(0, 0.09, u) * (1 - smooth(0.95, 1, u));
  const seat = m.side === "left" ? MIRROR.clone().multiply(m.grip).multiply(MIRROR) : m.grip;
  const wrist = (w: Matrix4, side: Side) => { const x = w.clone().scale(new Vector3(m.size, m.size, m.size)); return side === "left" ? x.multiply(MIRROR) : x; };
  const hands: Shown["hands"] = [{ side: m.side, posture: key.carried, world: wrist(world.clone().multiply(seat.clone().invert()), m.side), opacity }];
  const o = key.other;
  if (o && o.conf > 0.3 && !at.still) hands.push({ side: m.side === "right" ? "left" : "right", posture: o.posture, world: wrist(base.clone().multiply(new Matrix4().compose(soft(o.pos.clone(), 260), o.quat, new Vector3(1, 1, 1))), m.side === "right" ? "left" : "right"), opacity });
  const spins = m.tool.motion === "spin" || m.tool.motion === "power";
  // Lo que gira sobre su eje va con el tornillo, no con la muñeca.
  return { hands, tool: m.tool.id === "none" ? null : { world, spin: spins ? (threading ? (at.spun * Math.PI) / 180 : 0) - (threading ? key.twist : 0) : 0, open: key.open, opacity }, repeats };
}

const floors = new WeakMap<Motion, number>();
/** Altura de la punta al golpear: el punto más bajo de la fase central. */
function lowest(m: Motion): number {
  let v = floors.get(m);
  if (v === undefined) { v = Math.min(...m.keys.filter((k) => k.t >= m.phases.act && k.t <= m.phases.release).map((k) => soft(k.tip.clone(), 140).z)); floors.set(m, v); }
  return v;
}

export const prepareFile = (g: GestureFile, tool: Tool, handle: Handle | null, take = g.takes.find((x) => x.id === g.best)!): Motion => prepare(g, take, decodeFrames(take), tool, handle);
/** Las mismas señales que se ven en la línea de tiempo, medidas alrededor del eje de la herramienta. */
export function workSignals(m: Motion, frames: Frames, direction: "cw" | "ccw") {
  const seat = m.side === "left" ? MIRROR.clone().multiply(m.grip).multiply(MIRROR) : m.grip;
  return signals(frames, m.side, m.tool.id === "none" ? null : Z.clone().transformDirection(seat), direction);
}

/** La toma tal como se grabó, para verla en el taller: mano o manos y herramienta en la mesa. */
export function replay(m: Motion, t: number): { hands: { side: Side; posture: Posture; world: Matrix4; conf: number }[]; tool: Matrix4 | null; open: number } {
  const k = sample(m, t), world = m.work.clone().multiply(new Matrix4().compose(k.tip, k.tilt.clone().multiply(new Quaternion().setFromAxisAngle(Z, k.twist + m.zero)), new Vector3(1, 1, 1)));
  // Antes de cogerla y después de soltarla, la herramienta espera puesta en su sitio de trabajo.
  const rest = sample(m, Math.min(Math.max(t, m.phases.act), m.phases.release)), lies = m.work.clone().multiply(new Matrix4().compose(rest.tip, rest.tilt.clone().multiply(new Quaternion().setFromAxisAngle(Z, rest.twist + m.zero)), new Vector3(1, 1, 1)));
  const seat = m.side === "left" ? MIRROR.clone().multiply(m.grip).multiply(MIRROR) : m.grip, size = new Vector3(m.size, m.size, m.size), off: Side = m.side === "right" ? "left" : "right";
  const wrist = (w: Matrix4, side: Side) => { const x = w.scale(size); return side === "left" ? x.multiply(MIRROR) : x; };
  return {
    hands: [{ side: m.side, posture: k.posture, world: wrist(world.clone().multiply(seat.clone().invert()), m.side), conf: k.conf }, ...(k.other ? [{ side: off, posture: k.other.posture, world: wrist(m.work.clone().multiply(new Matrix4().compose(k.other.pos, k.other.quat, new Vector3(1, 1, 1))), off), conf: k.other.conf }] : [])],
    tool: m.tool.id === "none" ? null : lies, open: k.open,
  };
}
