/** De lo que ve el detector a manos en la mesa: en directo, con el menor retraso; y con la toma entera, sin él. */
import { Matrix4, Quaternion, Vector3 } from "three";
import type { Posture } from "../hands/anatomy";
import type { Vec3 } from "../../core/scene";
import type { Found } from "./detector.worker";
import { OneEuro, smoothBoth } from "./filter";
import { type Fitted, fitHand, placed } from "./fit";
import { flat, fromWorld, HAND_MM, locate, solveHand, unflat, visibility } from "./landmarks";
import type { Frames, HandFrame, Setup, Side } from "./types";

/** Preparación del puesto, además de lo que se guarda con el gesto. */
export interface Bench extends Setup {
  /** Vertical de la mesa vista desde la cámara, y a qué distancia queda por debajo (mm). null = supuesta. */
  up: Vec3 | null; drop: number;
  /** Largo de cada hueso respecto a la palma, medido con la mano abierta: 20 números. */
  bones: number[] | null;
}
export const START: Bench = { hand_mm: HAND_MM, hand_measured: false, table: false, opened: false, fov_deg: 60, mirrored: true, width: 0, height: 0, up: null, drop: 0, bones: null };
/** Inclinación que se supone a una cámara sin calibrar: algo por encima, mirando hacia abajo. */
const PITCH = (20 * Math.PI) / 180;

/** Giro de los ejes de cámara a los de la mesa: X a la derecha de la persona, Y hacia delante y Z arriba. */
export function toBench(b: Pick<Bench, "up" | "mirrored">): Quaternion {
  const z = b.up ? new Vector3(...b.up).normalize() : new Vector3(0, Math.cos(PITCH), Math.sin(PITCH));
  // De frente (portátil, webcam), la cámara está delante de la persona; si mira por encima del hombro, detrás.
  const y = new Vector3(0, 0, b.mirrored ? 1 : -1);
  if (Math.abs(y.dot(z)) > 0.95) y.set(0, b.mirrored ? -1 : 1, 0); // Cámara cenital
  y.addScaledVector(z, -y.dot(z)).normalize();
  return new Quaternion().setFromRotationMatrix(new Matrix4().makeBasis(y.clone().cross(z), y, z).transpose());
}

const PARENT = [0, 0, 1, 2, 3, 0, 5, 6, 7, 0, 9, 10, 11, 0, 13, 14, 15, 0, 17, 18, 19];
const palmOf = (p: Vector3[]) => (p[0]!.distanceTo(p[5]!) + p[0]!.distanceTo(p[9]!) + p[0]!.distanceTo(p[17]!)) / 3;
export const boneLengths = (p: Vector3[]) => { const k = palmOf(p); return PARENT.slice(1).map((a, i) => p[i + 1]!.distanceTo(p[a]!) / k); };

/** Con el largo real de cada hueso, lo que se ve corto en la imagen es que va en profundidad: corrige la mitad de la diferencia. */
export function reconcile(p: Vector3[], bones: readonly number[], strength = 0.5): Vector3[] {
  const k = palmOf(p), out = p.map((v) => v.clone());
  for (let i = 1; i < 21; i++) {
    const a = PARENT[i]!, d = p[i]!.clone().sub(p[a]!), want = bones[i - 1]! * k, flat2 = d.x * d.x + d.y * d.y;
    const z = Math.sign(d.z || 1) * Math.sqrt(Math.max(want * want - flat2, 0));
    d.z += (z - d.z) * strength;
    out[i] = out[a]!.clone().add(d);
  }
  return out;
}

export interface Live {
  side: Side; score: number; seen: number[]; posture: Posture; /** Muñeca en la mesa, mm. */ pos: Vector3; quat: Quaternion; image: number[]; /** Instante de la cámara, s. */ t: number;
}

/** Dos manos y sus nombres, sin que se intercambien porque el detector dude un fotograma. */
export class Tracker {
  private memory = new Map<Side, { world: OneEuro; place: OneEuro; image: OneEuro; posture?: Posture; size: number; at: Vector3; t: number; doubt: number }>();
  /** Punto de la mesa que se toma como origen, en ejes de cámara. */
  anchor: Vector3 | null = null;

  reset() { this.memory.clear(); this.anchor = null; }

  /** Quién es quién: manda la etiqueta, salvo que esa mano ya estuviera en otro sitio y la otra encaje mejor. */
  name(found: readonly Found[], t: number): (Found & { side: Side })[] {
    const far = (f: Found, s: Side) => { const m = this.memory.get(s); return m && t - m.t < 0.4 ? Math.hypot(f.image[27]! - m.at.x, f.image[28]! - m.at.y) : null; };
    const list = found.map((f) => {
      const other: Side = f.side === "right" ? "left" : "right", mine = far(f, f.side), theirs = far(f, other);
      const swap = theirs !== null && theirs < 0.12 && (mine === null || mine > theirs + 0.1), m = this.memory.get(other);
      // Si insiste muchos fotogramas seguidos, es que tenía razón.
      if (swap && m && m.doubt < 12) { m.doubt++; return { ...f, side: other }; }
      return { ...f };
    });
    if (list.length === 2 && list[0]!.side === list[1]!.side) { const weak = list[0]!.score < list[1]!.score ? 0 : 1; list[weak]!.side = list[weak]!.side === "right" ? "left" : "right"; }
    return list;
  }

  /** `named`: lo que devuelve `name` para ese mismo fotograma. */
  follow(named: readonly (Found & { side: Side })[], t: number, b: Bench): Live[] {
    const aspect = b.width / Math.max(b.height, 1) || 4 / 3, turn = toBench(b);
    return named.map((f) => {
      let m = this.memory.get(f.side);
      if (!m || t - m.t > 0.5) this.memory.set(f.side, (m = { world: new OneEuro(1.6, 0.03), place: new OneEuro(1, 0.012), image: new OneEuro(4, 20), size: 0, at: new Vector3(), t, doubt: 0 }));
      if (f.score > 0.8 && m.doubt) m.doubt--;
      const smooth = m.world.push(f.world.map((v) => v * 1000), t).map((v) => v / 1000), raw = fromWorld(smooth), pts = b.bones ? reconcile(raw, b.bones) : raw, s = solveHand(pts, f.side, m.posture);
      // El tamaño de una mano no cambia: se va afinando en vez de latir con cada fotograma.
      m.size = m.size ? m.size + (s.scale - m.size) * 0.04 : s.scale;
      const k = b.hand_mm / HAND_MM / m.size, rel = pts.map((p) => p.clone().sub(s.origin).multiplyScalar(k));
      const place = new Vector3(...(m.place.push(locate(rel, f.image, b.fov_deg, aspect).toArray(), t) as Vec3));
      m.posture = s.posture; m.t = t; m.at.set(f.image[27]!, f.image[28]!, 0);
      this.anchor ??= anchorFor(place, turn, b);
      return { side: f.side, score: f.score, seen: visibility(rel, b.hand_mm / HAND_MM), posture: s.posture, pos: place.sub(this.anchor).applyQuaternion(turn), quat: turn.clone().multiply(s.quat), image: m.image.push(f.image, t), t };
    });
  }
}

/** Con la mesa marcada, el origen está sobre ella; si no, se supone la mano a un palmo de altura. */
export function anchorFor(place: Vector3, turn: Quaternion, b: Pick<Bench, "up" | "drop">): Vector3 {
  const z = new Vector3(0, 0, 1).applyQuaternion(turn.clone().invert());
  if (!b.up) return place.clone().addScaledVector(z, -110);
  return place.clone().addScaledVector(z, -(place.dot(z) + b.drop));
}

export interface RawFrame { t: number; hands: (Found & { side: Side })[] }

/** La toma entera: rellena los huecos (diciéndolo), suaviza sin retraso y resuelve cada fotograma. null si la mano que trabaja casi no se vio. */
export function bake(raw: readonly RawFrame[], b: Bench, hand: Side): Frames | null {
  if (raw.length < 6) return null;
  const t0 = raw[0]!.t, t = raw.map((f) => f.t - t0), turn = toBench(b), hands: Frames["hands"] = {};
  let anchor: Vector3 | null = null;
  for (const side of [hand, hand === "right" ? "left" : "right"] as Side[]) {
    const got = raw.map((f) => f.hands.find((h) => h.side === side)), known = got.flatMap((h, i) => (h ? [i] : []));
    if (known.length < Math.max(5, raw.length * (side === hand ? 0.35 : 0.5))) { if (side === hand) return null; continue; }
    const fill = (pick: (h: Found) => number[]) => {
      let k = 0;
      return got.map((h, i) => {
        if (h) return pick(h);
        while (k < known.length && known[k]! < i) k++;
        const a = known[k - 1] ?? known[0]!, c = known[k] ?? known.at(-1)!, u = c > a ? (t[i]! - t[a]!) / (t[c]! - t[a]!) : 0, p = pick(got[a]!), q = pick(got[c]!);
        return p.map((v, j) => v + (q[j]! - v) * u);
      });
    };
    const image = fill((h) => h.image), world = fill((h) => h.world);
    // Cada fotograma visto se ajusta entero a la imagen, partiendo del anterior; los huecos se rellenan entre sus vecinos.
    const view = { fov_deg: b.fov_deg, width: b.width || 640, height: b.height || 480, hand_mm: b.hand_mm };
    let before: Fitted | null = null, lastSeen = -2;
    const fits = got.map((h, i) => {
      if (!h) return null;
      const f: Fitted = fitHand(h.image, h.world, side, view, i - lastSeen > 3 ? null : before);
      before = f; lastSeen = i;
      return f;
    });
    // q y -q son el mismo giro: se elige el que sigue al anterior para poder promediar.
    let sign: Quaternion | null = null;
    for (const f of fits) if (f) { if (sign && f.quat.dot(sign) < 0) f.quat.set(-f.quat.x, -f.quat.y, -f.quat.z, -f.quat.w); sign = f.quat; }
    const rows = (pick: (f: Fitted) => number[]) => {
      let k = 0;
      return fits.map((f, i) => {
        if (f) return pick(f);
        while (k < known.length && known[k]! < i) k++;
        const a = known[k - 1] ?? known[0]!, c = known[k] ?? known.at(-1)!, u = c > a ? (t[i]! - t[a]!) / (t[c]! - t[a]!) : 0, p = pick(fits[a]!), q = pick(fits[c]!);
        return p.map((v, j) => v + (q[j]! - v) * u);
      });
    };
    const place = smoothBoth(rows((f) => f.pos.toArray()), t, 1.4, 0.015).map((v) => new Vector3(...(v as Vec3)));
    const quat = smoothBoth(rows((f) => f.quat.toArray()), t, 3, 1).map((v) => new Quaternion(...(v as [number, number, number, number])).normalize());
    const posture = smoothBoth(rows((f) => flat(f.posture)), t, 4, 0.05);
    anchor ??= anchorFor(place[known[0]!]!, turn, b);
    hands[side] = fits.map((f, i): HandFrame => {
      const q = turn.clone().multiply(quat[i]!).normalize(), own = f && placed(f, side, view);
      return { conf: got[i]?.score ?? 0, seen: own ? visibility(own.map((p) => p.sub(f.pos)), b.hand_mm / HAND_MM) : [0, 0, 0, 0, 0], posture: posture[i]!, pos: place[i]!.clone().sub(anchor!).applyQuaternion(turn).toArray(), quat: [q.x, q.y, q.z, q.w], image: image[i]!, world: world[i]! };
    });
  }
  return { t, hands };
}

/** Con la mano abierta y plana sobre la mesa: de ahí salen el plano y el largo de los dedos. */
export function calibrate(raw: readonly RawFrame[], b: Bench): { up: Vec3; drop: number; bones: number[] } | null {
  const good = raw.flatMap((f) => f.hands.filter((h) => h.score > 0.6).slice(0, 1));
  if (good.length < 8) return null;
  const mid = (rows: number[][]) => rows[0]!.map((_, k) => rows.map((r) => r[k]!).sort((x, y) => x - y)[rows.length >> 1]!);
  const side = good.filter((h) => h.side === "right").length * 2 >= good.length ? "right" : "left", same = good.filter((h) => h.side === side);
  const pts = fromWorld(mid(same.map((h) => h.world))), s = solveHand(pts, side), bent = (["index", "middle", "ring", "pinky"] as const).reduce((x, f) => x + s.posture[f][2], 0) / 4;
  if (bent > 42) return null; // No está abierta
  const up = new Vector3(0, 0, 1).applyQuaternion(s.quat), k = b.hand_mm / HAND_MM / s.scale;
  const where = locate(pts.map((p) => p.clone().sub(s.origin).multiplyScalar(k)), mid(same.map((h) => h.image)), b.fov_deg, b.width / Math.max(b.height, 1) || 4 / 3);
  // La muñeca apoyada queda unos 16 mm por encima de la mesa.
  return { up: up.toArray(), drop: -(where.dot(up) - 16), bones: boneLengths(pts) };
}

export const postureOf = (h: HandFrame) => unflat(h.posture);
