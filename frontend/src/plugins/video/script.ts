/** Qué se ve en cada instante del video: cámara, piezas, corte y rótulos. Solo cuentas: el mismo instante da siempre el mismo fotograma. */
import { Box3, Matrix4, Quaternion, Vector3 } from "three";
import type { Camera, Pose, SectionPlane, Step } from "../../core/contract.gen";
import { num, t } from "../../core/i18n";
import type { Doc } from "../../core/store";
import { lastTime, locate, poseAt as poseIn, type Run, seriesOf, valueAt } from "../motion/result";
import { heading, poseAt, windows } from "../steps/path";
import { fitBox, halfHeight } from "../viewer/cameras";
import { explodeOffsets, stagger } from "../viewer/explode";

export type Kind = "tour" | "explode" | "build" | "cut" | "run";
export interface Order {
  scenes: { kind: Kind; run?: string }[]; title: string; subtitle: string; captions: boolean; speed: number; run_speed: number | null;
  see_through: string[] | null; hide: string[]; width: number; height: number; document: string;
}
export type Caption = { alpha: number } & (
  | { type: "title"; title: string; line: string }
  | { type: "step"; index: number; count: number; title: string; done: number }
  | { type: "label"; text: string; line?: string }
  | { type: "readout"; title: string; line: string; rows: { name: string; value: string; share: number }[] });
export type Veil = "hidden" | "ghost";
export interface Frame {
  camera: Camera;
  /** Piezas que no están donde dice el documento. */
  poses: Map<string, Pose>;
  veil: Map<string, Veil>;
  explode: number;
  section: SectionPlane | null;
  /** Hasta qué paso están tendidos los cables. */
  cables: { index: number; phase: number } | null;
  caption: Caption | null;
}
export interface Shot { kind: Kind; seconds: number; at(time: number): Frame }

const clamp = (x: number, a = 0, b = 1) => Math.min(Math.max(x, a), b), mix = (a: number, b: number, k: number) => a + (b - a) * k;
export const ease = (x: number) => { const k = clamp(x); return k * k * (3 - 2 * k); };
/** Entra y sale con suavidad dentro de un tramo. */
const fade = (time: number, length: number, from = 0) => clamp(Math.min((time - from) / 0.5, (length - time) / 0.4));
const FOV = 30, RAD = Math.PI / 180;
const away = (az: number, el: number) => new Vector3(Math.sin(az * RAD) * Math.cos(el * RAD), -Math.cos(az * RAD) * Math.cos(el * RAD), Math.sin(el * RAD));

/** Caja en el mundo de una pieza en una pose. */
export function boxAt(doc: Doc, id: string, pose: Pose): Box3 {
  const g = doc.geometries[doc.parts[id]!.geometry]!;
  return new Box3(new Vector3(...g.bbox_min), new Vector3(...g.bbox_max))
    .applyMatrix4(new Matrix4().compose(new Vector3(...pose.position!), new Quaternion(...(pose.quat as [number, number, number, number])), new Vector3(1, 1, 1)));
}
const union = (boxes: Iterable<Box3>) => { const out = new Box3(); for (const b of boxes) out.union(b); return out; };
const volume = (b: Box3) => { const s = b.getSize(new Vector3()); return s.x * s.y * s.z; };

/** Desde dónde se ve entera una caja en todo el arco que va a recorrer la cámara. */
interface Rig { center: Vector3; distance: number; /** Media altura de la imagen por milímetro de distancia. */ half: number; /** Cuánto se sube el conjunto, en medias alturas. */ lift: number; /** Cuánto se aparta a la derecha, en medias anchuras: deja sitio al tablero. */ aside?: number }
function rig(box: Box3, arc: [number, number][], aspect: number, aside = 0): Rig {
  const safe = box.clone();
  if (safe.getSize(new Vector3()).length() < 0.1) safe.expandByScalar(0.05);
  // Abajo van los rótulos: el conjunto se sube un poco y se le deja ese sitio.
  const distance = Math.max(...arc.map(([az, el]) => fitBox(safe, away(az, el), FOV, aspect, false, [0.92 * (1 - aside), 0.76])));
  return { center: safe.getCenter(new Vector3()), distance, half: halfHeight(FOV, aspect), lift: 0.1 * Math.min(1, aspect), aside: aside * halfHeight(FOV, aspect) * aspect };
}
function view({ center, distance, half, lift, aside = 0 }: Rig, az: number, el: number, zoom = 1): Camera {
  const d = distance * zoom, target = center.clone(), back = away(az, el), up = new Vector3(0, 0, 1).addScaledVector(back, -back.z).normalize();
  target.addScaledVector(up, -lift * d * half);
  const right = new Vector3(0, 0, 1).cross(back).normalize();
  target.addScaledVector(right, -aside * d);
  return { position: target.clone().addScaledVector(back, d).toArray(), target: target.toArray(), up: [0, 0, 1], fov: FOV, projection: "perspective" };
}
const arc = (from: number, to: number, el: number): [number, number][] => [0, 0.25, 0.5, 0.75, 1].map((k) => [mix(from, to, k), el]);

/** Piezas que encierran a otras y no dejarían verlas entrar o moverse. */
export function covering(boxes: Map<string, Box3>, hosts: Iterable<string>, inner: readonly string[]): string[] {
  const inside = inner.map((id) => boxes.get(id)).filter((b): b is Box3 => !!b);
  return [...hosts].filter((id) => {
    const host = boxes.get(id);
    return !!host && !inner.includes(id) && inside.some((b) => volume(host) > 2.5 * volume(b) && host.clone().expandByScalar(1e-3).containsBox(b));
  });
}

export function script(doc: Doc, order: Order, runs: ReadonlyMap<string, Run>): Shot[] {
  const aspect = order.width / order.height, parts = Object.values(doc.parts).filter((p) => p.visible && doc.geometries[p.geometry]);
  const now = union(parts.map((p) => boxAt(doc, p.id, p.pose))), last = doc.steps.length ? { index: doc.steps.length, phase: 1 } : null;
  const still = (camera: Camera, more: Partial<Frame> = {}): Frame => ({ camera, poses: new Map(), veil: new Map(), explode: 0, section: null, cables: last, caption: null, ...more });
  const say = (caption: Caption) => (order.captions && caption.alpha > 0 ? caption : null);
  const pieces = t("video.pieces", { n: parts.length });

  const tour = (): Shot => {
    const seconds = 6 / order.speed, from = -38, to = 22, at = rig(now, arc(from, to, 20), aspect);
    return { kind: "tour", seconds, at: (time) => still(view(at, mix(from, to, time / seconds), 20, mix(1.06, 1, ease(time / seconds))),
      { caption: say({ type: "title", title: order.title, line: order.subtitle || pieces, alpha: fade(time, seconds, 0.2) }) }) };
  };

  const explode = (): Shot => {
    const seconds = 9 / order.speed, from = -32, to = 14, offsets = explodeOffsets(doc);
    const open = (v: number) => union(parts.map((p) => { const o = offsets.get(p.id), b = boxAt(doc, p.id, p.pose); return o ? b.translate(new Vector3(...o.offset).multiplyScalar(stagger(v, o.turn))) : b; }));
    const a = rig(now, arc(from, to, 20), aspect), b = rig(open(1), arc(from, to, 20), aspect);
    return { kind: "explode", seconds, at: (time) => {
      const k = time / seconds, value = k < 0.5 ? clamp((k - 0.06) / 0.38) : clamp((0.96 - k) / 0.26);
      // La cámara se retira un poco antes de que las piezas lleguen y vuelve un poco después.
      const wide = k < 0.5 ? ease((k - 0.02) / 0.3) : ease((1 - k) / 0.26);
      return still(view({ center: a.center.clone().lerp(b.center, wide), distance: mix(a.distance, b.distance, wide), half: a.half, lift: a.lift }, mix(from, to, k), 20),
        { explode: value, caption: say({ type: "label", text: t("video.explode"), line: pieces, alpha: fade(time, seconds) }) });
    } };
  };

  const cut = (): Shot => {
    const seconds = 8 / order.speed, size = now.getSize(new Vector3()), c = now.getCenter(new Vector3());
    // Se corta a lo largo y se mira de frente al corte.
    const x = size.x >= size.y, normal: [number, number, number] = x ? [0, -1, 0] : [1, 0, 0], base = x ? 0 : 90;
    const start = x ? -now.min.y : now.max.x, end = x ? -c.y : c.x, from = base + 34, to = base + 12, at = rig(now, arc(from, to, 16), aspect);
    return { kind: "cut", seconds, at: (time) => {
      const k = ease(time / (seconds * 0.42));
      return still(view(at, mix(from, to, ease(time / seconds)), mix(20, 13, ease(time / seconds)), mix(1, 0.92, ease(time / seconds))), {
        section: { enabled: true, normal, offset: mix(start + size.length() * 1e-3, end, k), cap: true },
        caption: say({ type: "label", text: t("video.cut"), alpha: fade(time, seconds) }),
      });
    } };
  };

  const build = (): Shot => {
    const steps = doc.steps as Step[], homes = new Map(parts.map((p) => [p.id, boxAt(doc, p.id, p.home)]));
    const long = steps.map((s) => (s.turns ? 1.5 : 1.15) + Math.min(0.12 * (s.parts.length - 1), 0.9)), sum = long.reduce((a, b) => a + b, 0);
    const pace = Math.min(1, 75 / sum) / order.speed, each = long.map((s) => s * pace), starts = each.map((_, i) => each.slice(0, i).reduce((a, b) => a + b, 0));
    const length = sum * pace, seconds = length + 1.4, pending = new Map(steps.flatMap((s, i) => s.parts.map((p) => [p, i] as const)).reverse());
    const shown = (id: string, step: number) => (pending.get(id) ?? -1) <= step;
    const ghosts = steps.map((s, i) => order.see_through ?? covering(homes, [...homes.keys()].filter((id) => shown(id, i) && !s.parts.includes(id)), s.parts));
    const from = -30, sides = steps.map((s) => side(s, from)), box = union(homes.values());
    const reach = Math.max(...steps.map((s) => s.path.reduce((a, p) => Math.max(a, Math.hypot(...p.position)), 0)), 0);
    const roomy = box.clone().expandByScalar(Math.min(reach, box.getSize(new Vector3()).length() * 0.5) * 0.12);
    // Cada paso pide su distancia; entre uno y otro la cámara se acerca y se aleja poco a poco.
    const near = sides.map(([az, el]) => rig(roomy, [0, 5, 10].map((more) => [from + az * 45 + more, 20 - el * 18]), aspect)), at = near[0]!;
    return { kind: "build", seconds, at: (time) => {
      let i = steps.length - 1;
      while (i > 0 && time < starts[i]!) i--;
      const step = steps[i]!, phase = clamp((time - starts[i]!) / (each[i]! * 0.86)), poses = new Map<string, Pose>(), veil = new Map<string, Veil>();
      for (const p of parts) { poses.set(p.id, p.home); if (!shown(p.id, i)) veil.set(p.id, "hidden"); }
      const live = windows(step), together = live.length > 2 && live.every((w) => w[1] === 0 && w[2] === 1);
      live.forEach(([id, a, b], n) => {
        if (!homes.has(id)) return;
        // Varias a la vez entran en cadena: se ve cada una.
        if (together) { a = (n / (live.length - 1)) * 0.5; b = a + 0.5; }
        const u = (phase - a) / (b - a);
        if (u < 0 || (u === 0 && n > 0)) veil.set(id, "hidden");
        poses.set(id, poseAt(doc, step, id, step.turns ? clamp(u) : ease(u)).pose);
      });
      // Lo que tapa se aclara también en los pasos de al lado, para que no parpadee.
      if (time < length) for (const near of [i - 1, i, i + 1]) for (const id of ghosts[near] ?? []) if (!veil.has(id) && !step.parts.includes(id)) veil.set(id, "ghost");
      // La cámara se va al lado por el que entra cada pieza, despacio y sin saltos.
      let az = 0, el = 0, distance = 0, weight = 1e-12;
      sides.forEach((s, k) => { const w = Math.exp(-(((time - starts[k]! - each[k]! / 2) / 1.6) ** 2)); az += s[0] * w; el += s[1] * w; distance += near[k]!.distance * w; weight += w; });
      return { camera: view({ ...at, distance: distance / weight }, from + (az / weight) * 45 + 10 * (time / seconds), 20 - (el / weight) * 18), poses, veil, explode: 0, section: null, cables: { index: i, phase: time >= length ? 1 : phase },
        caption: say({ type: "step", index: i + 1, count: steps.length, title: step.title || step.parts.map((p) => doc.parts[p]?.name ?? "").join(", "), done: clamp(time / length), alpha: fade(time, seconds) }) };
    } };
  };

  const play = (run: Run): Shot => {
    const real = lastTime(run), length = order.run_speed ? real / order.run_speed : real < 4 ? Math.min(Math.max(real * 2.5, 5), 8) : Math.min(real, 15), rate = real / length, seconds = length + 0.8;
    const own = new Map(run.parts.map((id, i) => [id, i])), hide = new Set(order.hide), some = Array.from({ length: 25 }, (_, k) => locate(run.times, (real * k) / 24));
    const moving: string[] = [], boxes: Box3[] = [], first = new Map<string, Box3>();
    for (const p of parts) {
      if (hide.has(p.id)) continue;
      const i = own.get(p.id), path = i === undefined ? [boxAt(doc, p.id, p.pose)] : some.map((at) => boxAt(doc, p.id, poseIn(run, i, at)));
      const q = i === undefined ? null : some.map((at) => new Quaternion(...(poseIn(run, i, at).quat as [number, number, number, number])));
      if (path.some((b) => b.min.distanceTo(path[0]!.min) > 0.05 || b.max.distanceTo(path[0]!.max) > 0.05) || q?.some((r) => r.angleTo(q[0]!) > 0.005)) moving.push(p.id);
      first.set(p.id, path[0]!);
      boxes.push(union(path));
    }
    const quiet = [...first.keys()].filter((id) => !moving.includes(id)), ghost = order.see_through ?? covering(first, quiet, moving);
    // Lo que se cae o sale disparado no encoge todo lo demás: se encuadra hasta un límite.
    const all = union(boxes), start = union(first.values()), limit = start.clone().expandByScalar(start.getSize(new Vector3()).length() * 0.5), at = rig(all.intersect(limit), arc(-34, 6, 18), aspect, order.captions && aspect > 1.2 && run.summary.joints.length ? 0.24 : 0);
    const joints = run.summary.joints.map((j) => ({ j, v: seriesOf(run, j.id, "velocity") })).filter((x) => x.v)
      .map(({ j, v }) => ({ name: /^[a-z0-9]*_\w*$/i.test(j.name) ? doc.parts[doc.joints[j.id]?.child ?? ""]?.name ?? j.name : j.name, v: v!, turns: j.type !== "slider" && !j.unit.startsWith("mm"), peak: v!.reduce((a, b) => Math.max(a, Math.abs(b)), 0) })).filter((x) => x.peak > 0.5);
    const shown = joints.sort((a, b) => b.peak * (b.turns ? 1 : 2) - a.peak * (a.turns ? 1 : 2)).slice(0, 3), top = { true: Math.max(1e-9, ...shown.filter((x) => x.turns).map((x) => x.peak)), false: Math.max(1e-9, ...shown.filter((x) => !x.turns).map((x) => x.peak)) };
    const pace = Math.abs(rate - 1) < 0.02 ? t("video.realTime") : rate < 1 ? t("video.slower", { n: num(1 / rate, 1) }) : t("video.faster", { n: num(rate, 1) });
    return { kind: "run", seconds, at: (time) => {
      const when = locate(run.times, clamp((time - 0.4) * rate, 0, real)), poses = new Map<string, Pose>(), veil = new Map<string, Veil>();
      for (const [id, i] of own) if (doc.parts[id]) poses.set(id, poseIn(run, i, when));
      for (const id of ghost) veil.set(id, "ghost");
      for (const id of hide) veil.set(id, "hidden");
      return { camera: view(at, mix(-34, 6, ease(time / seconds)), 18), poses, veil, explode: 0, section: null, cables: last, caption: {
        // Que es una simulación se dice siempre, aunque no se pidan rótulos.
        type: "readout", title: order.captions ? run.title : t("video.simulation"), line: [...(order.captions ? [t("video.simulation")] : []), pace, ...(run.summary.draft ? [t("video.draft")] : [])].join(" · "), alpha: fade(time, seconds),
        rows: order.captions ? shown.map((x) => { const v = Math.abs(valueAt(x.v, when)); return { name: x.name, value: x.turns ? t("video.rpm", { n: num(v / 6, v < 60 ? 1 : 0) }) : t("video.mms", { n: num(v, 0) }), share: v / top[`${x.turns}`] }; }) : [],
      } };
    } };
  };

  return order.scenes.flatMap(({ kind, run }) => {
    if (kind === "run") { const r = run && runs.get(run); return r ? [play(r)] : []; }
    return [{ tour, explode, cut, build }[kind]()];
  });
}

/** Hacia qué lado (−1 a 1) y cuánto hacia abajo hay que irse para ver entrar las piezas de un paso. */
function side(step: Step, az: number): [number, number] {
  const d = heading(step).negate(), right = new Vector3(Math.cos(az * RAD), Math.sin(az * RAD), 0), front = away(az, 0);
  const across = d.dot(right), behind = -d.dot(front);
  return [clamp(behind > 0.5 ? Math.sign(across || 1) : across, -1, 1), clamp(-d.z)];
}
