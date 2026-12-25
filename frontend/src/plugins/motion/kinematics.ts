/** Cinemática para arrastrar sin esperar al servidor. Hace el mismo cálculo que backend/agent3d/plugins/motion/kinematics.py:
 * cada cuerpo tiene un desplazamiento T (pose = T · home) y cada junta fija el relativo del hijo respecto a la base.
 * parity.json comprueba que ambos coinciden; si cambias uno, cambia el otro. */
import { Matrix4, Quaternion, Vector3 } from "three";
import type { Coupling, Joint, Limits, Pose } from "../../core/contract.gen";
import type { Doc } from "../../core/store";

/** r = giro (grados), t = avance (mm). */
export type JointType = Joint["type"];
export const DOFS: Record<JointType, string> = { fixed: "", revolute: "r", slider: "t", cylindrical: "rt", pin_slot: "rt", planar: "ttr", ball: "rrr" };
const RAD = Math.PI / 180;
export type MiniDoc = Pick<Doc, "parts" | "joints" | "geometries"> & Partial<Pick<Doc, "couplings">>;

const vec = (v: readonly number[] | null | undefined) => new Vector3(v![0], v![1], v![2]);

function perpendicular(a: Vector3): Vector3 {
  const m = [Math.abs(a.x), Math.abs(a.y), Math.abs(a.z)];
  const e = new Vector3().setComponent(m.indexOf(Math.min(...m)), 1);
  return new Vector3().crossVectors(a, e).normalize();
}

export function axes(j: Joint): Vector3[] {
  const a = vec(j.axis ?? [0, 0, 1]);
  if (j.type === "pin_slot") return [a, j.axis2 ? vec(j.axis2) : perpendicular(a)];
  if (j.type === "planar") {
    const e = j.axis2 ? vec(j.axis2) : perpendicular(a);
    e.addScaledVector(a, -a.dot(e)).normalize();
    return [e, new Vector3().crossVectors(a, e), a];
  }
  if (j.type === "ball") {
    const e = perpendicular(a);
    return [a, e, new Vector3().crossVectors(a, e)];
  }
  return [...DOFS[j.type]].map(() => a);
}

export const limitsOf = (j: Joint): (Limits | null)[] =>
  j.type === "ball" ? [null, null, null] : [j.limits ?? null, j.limits2 ?? null, null].slice(0, DOFS[j.type].length);

const rotation = (m: Matrix4) => new Quaternion().setFromRotationMatrix(m);

function rotvec(m: Matrix4): Vector3 {
  const q = rotation(m);
  if (q.w < 0) q.set(-q.x, -q.y, -q.z, -q.w);
  const v = new Vector3(q.x, q.y, q.z), n = v.length();
  return v.multiplyScalar(n > 1e-12 ? (2 * Math.atan2(n, q.w)) / n : 2);
}

export const poseMatrix = (p: Pose) =>
  new Matrix4().compose(vec(p.position ?? [0, 0, 0]), new Quaternion(...(p.quat ?? [0, 0, 0, 1])).normalize(), new Vector3(1, 1, 1));

export function matrixPose(m: Matrix4): Pose {
  const p = new Vector3(), q = new Quaternion();
  m.decompose(p, q, new Vector3());
  return { position: p.toArray(), quat: [q.x, q.y, q.z, q.w] };
}

function displacement(j: Joint, q: number[]): Matrix4 {
  const ax = axes(j), o = vec(j.origin), turn = new Quaternion(), move = new Vector3();
  if (j.type === "ball") {
    const v = ax.reduce((s, a, i) => s.addScaledVector(a, q[i]! * RAD), new Vector3()), n = v.length();
    if (n > 1e-12) turn.setFromAxisAngle(v.divideScalar(n), n);
  } else [...DOFS[j.type]].forEach((k, i) => {
    if (k === "r") turn.setFromAxisAngle(ax[i]!, q[i]! * RAD); else move.addScaledVector(ax[i]!, q[i]!);
  });
  return new Matrix4().compose(move.add(o).sub(o.clone().applyQuaternion(turn)), turn, new Vector3(1, 1, 1));
}

/** Valores de la junta más próximos a un desplazamiento. `near` elige la vuelta del giro. */
export function measure(j: Joint, d: Matrix4, near?: number): number[] {
  const ax = axes(j), o = vec(j.origin);
  if (j.type === "ball") { const v = rotvec(d); return ax.map((a) => v.dot(a) / RAD); }
  const t = o.clone().applyMatrix4(d).sub(o), q = rotation(d), im = new Vector3(q.x, q.y, q.z);
  return [...DOFS[j.type]].map((k, i) => {
    if (k === "t") return t.dot(ax[i]!);
    let angle = (2 * Math.atan2(im.dot(ax[i]!), q.w)) / RAD;
    angle = ((((angle + 180) % 360) + 360) % 360) - 180;
    return near === undefined ? angle : angle + 360 * Math.round((near - angle) / 360);
  });
}

function mismatch(j: Joint, d: Matrix4, arm: number): number[] {
  const e = displacement(j, measure(j, d)).invert().multiply(d), o = vec(j.origin);
  const t = o.clone().applyMatrix4(e).sub(o), r = rotvec(e);
  return [t.x, t.y, t.z, r.x * arm, r.y * arm, r.z * arm];
}

interface Edge { joint: Joint; parent: number; child: number; flip: boolean }
export type Values = Record<string, number[]>;

export class Mechanism {
  bodies: string[][] = [[]];
  tree: Edge[] = [];
  cuts: Joint[] = [];
  private bodyOf = new Map<string | null, number>([[null, 0]]);
  private component: number[] = [];
  private roots = new Map<number, number>();
  private couplings: Coupling[] = [];

  constructor(private doc: MiniDoc, prefer?: string) {
    const joints = Object.values(doc.joints), group = new Map<string | null, string | null>([[null, null]]);
    for (const p of Object.keys(doc.parts)) group.set(p, p);
    const find = (x: string | null): string | null => { while (group.get(x) !== x) x = group.get(x)!; return x; };
    for (const j of joints) if (j.type === "fixed") {
      let a = find(j.parent ?? null), b = find(j.child);
      if (b === null) [a, b] = [b, a];
      if (a !== b) group.set(b, a);
    }
    const index = new Map<string | null, number>([[null, 0]]);
    for (const p of Object.keys(doc.parts)) {
      const r = find(p);
      if (!index.has(r)) { index.set(r, this.bodies.length); this.bodies.push([]); }
      this.bodyOf.set(p, index.get(r)!);
      this.bodies[index.get(r)!]!.push(p);
    }
    const ends = (j: Joint) => [this.body(j.parent), this.body(j.child)] as const;
    const moving = joints.filter((j) => j.type !== "fixed" && ends(j)[0] !== ends(j)[1]);
    this.couplings = Object.values(doc.couplings ?? {});
    const tied = new Set(this.couplings.flatMap((k) => [k.first, k.second]));
    const rank = (j: Joint) => (j.id === prefer ? -1 : j.motor || j.limits || tied.has(j.id) ? 0 : j.type !== "revolute" ? 1 : 2);
    const comp = this.bodies.map((_, i) => i);
    const top = (i: number) => { while (comp[i] !== i) i = comp[i]!; return i; };
    const links = new Map<number, Joint[]>();
    for (const j of moving.toSorted((a, b) => rank(a) - rank(b))) {
      const [a, b] = ends(j);
      if (top(a) === top(b)) { this.cuts.push(j); continue; }
      comp[Math.max(top(a), top(b))] = Math.min(top(a), top(b));
      for (const x of [a, b]) links.set(x, [...(links.get(x) ?? []), j]);
    }
    this.component = this.bodies.map((_, i) => top(i));
    const children = new Set(moving.map((j) => ends(j)[1]));
    const size = (i: number) => this.bodies[i]!.reduce((s, p) => s + (doc.geometries[doc.parts[p]!.geometry]?.volume ?? 0), 0);
    for (const c of new Set(this.component)) {
      const ids = this.component.flatMap((x, i) => (x === c ? [i] : []));
      const root = ids.includes(0) ? 0 : ids.toSorted((a, b) => Number(children.has(a)) - Number(children.has(b)) || size(b) - size(a) || a - b)[0]!;
      this.roots.set(c, root);
      const queue = [root], seen = new Set(queue);
      while (queue.length) {
        const here = queue.shift()!;
        for (const joint of links.get(here) ?? []) {
          const [a, b] = ends(joint), child = a === here ? b : a;
          if (seen.has(child)) continue;
          seen.add(child);
          this.tree.push({ joint, parent: here, child, flip: child === a });
          queue.push(child);
        }
      }
    }
  }

  private body = (part: string | null | undefined) => this.bodyOf.get(part ?? null) ?? 0;

  /** False si las dos piezas ya son un solo cuerpo: la junta no puede moverse. */
  free = (j: Joint) => j.type !== "fixed" && this.body(j.parent) !== this.body(j.child);

  /** Desplazamiento actual de un cuerpo según el documento. */
  private current(body: number): Matrix4 {
    const p = this.doc.parts[this.bodies[body]?.[0] ?? ""];
    return body === 0 || !p ? new Matrix4() : poseMatrix(p.pose!).multiply(poseMatrix(p.home!).invert());
  }

  values(j: Joint): number[] {
    return measure(j, this.current(this.body(j.parent)).invert().multiply(this.current(this.body(j.child))), j.value ?? 0);
  }

  private forward(c: number, q: Values): Map<number, Matrix4> {
    const root = this.roots.get(c)!, t = new Map([[root, this.current(root)]]);
    for (const e of this.tree) {
      const base = t.get(e.parent);
      if (!base) continue;
      const d = displacement(e.joint, q[e.joint.id]!);
      t.set(e.child, base.clone().multiply(e.flip ? d.invert() : d));
    }
    return t;
  }

  /** Poses de las piezas con la junta en `target`, partiendo de `from` (la última solución) o del documento. Mueve también
   * las juntas acopladas, estén o no en el mismo mecanismo. Devuelve null si alguno no llega. Requiere construirlo con `prefer`. */
  solve(joint: Joint, target: number[], from?: Values): { poses: Record<string, Pose>; q: Values } | null {
    const goals = new Map<number, Values>([[this.component[this.body(joint.child)]!, { [joint.id]: [...target] }]]), done = new Set<number>();
    const poses: Record<string, Pose> = {}, q: Values = {};
    this.follow({ [joint.id]: target }, goals, done, from);
    for (;;) {
      const c = [...goals.keys()].find((x) => !done.has(x));
      if (c === undefined) return { poses, q };
      done.add(c);
      const out = this.solveOne(c, goals.get(c)!, from);
      if (!out) return null;
      Object.assign(poses, out.poses);
      Object.assign(q, out.q);
      this.follow(out.q, goals, done, from);
    }
  }

  /** Apunta en `goals` a dónde llevan los acoples a las demás juntas, partiendo de las que ya tienen valor. */
  private follow(known: Values, goals: Map<number, Values>, done: Set<number>, from?: Values) {
    const queue = Object.entries(known).map(([k, v]) => [k, v[0]!] as [string, number]), seen = new Set(Object.keys(known));
    while (queue.length) {
      const [here, value] = queue.pop()!;
      for (const k of this.couplings) {
        if (here !== k.first && here !== k.second) continue;
        const other = here === k.first ? k.second : k.first, j = this.doc.joints[other];
        if (!j || seen.has(other) || !this.free(j)) continue;
        seen.add(other);
        const there = here === k.first ? k.ratio * value : value / k.ratio, c = this.component[this.body(j.child)]!;
        queue.push([other, there]);
        if (done.has(c)) continue;
        if (!goals.has(c)) goals.set(c, {});
        goals.get(c)![other] ??= [there, ...(from?.[other] ?? this.values(j)).slice(1)];
      }
    }
  }

  private solveOne(c: number, goals: Values, from?: Values): { poses: Record<string, Pose>; q: Values } | null {
    const edges = this.tree.filter((e) => this.component[e.child] === c), cuts = this.cuts.filter((k) => this.component[this.body(k.child)] === c);
    const q: Values = Object.fromEntries(edges.map((e) => [e.joint.id, [...(from?.[e.joint.id] ?? this.values(e.joint))]]));
    const start: Values = Object.fromEntries(Object.keys(goals).map((k) => [k, [...(q[k] ?? from?.[k] ?? this.values(this.doc.joints[k]!))]]));
    const steps = cuts.length ? Math.max(1, Math.min(90, Math.ceil(Math.max(...Object.entries(goals).flatMap(([k, v]) => v.map((b, i) => Math.abs(b - start[k]![i]!) / 4)))))) : 1;
    for (let s = 1; s <= steps; s++) {
      const now: Values = Object.fromEntries(Object.entries(goals).map(([k, v]) => [k, v.map((b, i) => (s === steps ? b : start[k]![i]! + ((b - start[k]![i]!) * s) / steps))]));
      if (!cuts.length) Object.assign(q, now);
      else if (!this.close(c, q, edges, cuts, now)) return null;
    }
    const t = this.forward(c, q), poses: Record<string, Pose> = {};
    for (const [body, m] of t) for (const p of this.bodies[body]!) poses[p] = matrixPose(m.clone().multiply(poseMatrix(this.doc.parts[p]!.home!)));
    for (const k of cuts) q[k.id] = measure(k, t.get(this.body(k.parent))!.clone().invert().multiply(t.get(this.body(k.child))!), from?.[k.id]?.[0] ?? k.value ?? 0);
    return { poses, q };
  }

  /** Gauss-Newton amortiguado hasta que los lazos cierran y los acoples se cumplen. `goals` son las juntas con valor pedido. */
  private close(c: number, q: Values, edges: Edge[], cuts: Joint[], goals: Values): boolean {
    const loose = new Map(cuts.map((k) => [k.id, k])), known = (id: string) => id in q || loose.has(id);
    for (const [k, v] of Object.entries(goals)) if (!loose.has(k)) q[k] = [...v];
    const pins = Object.entries(goals).filter(([k]) => loose.has(k));
    const ties = this.couplings.filter((k) => known(k.first) && known(k.second) && !(k.first in goals && k.second in goals));
    const free = edges.filter((e) => !(e.joint.id in goals)).flatMap((e) => [...DOFS[e.joint.type]].map((kind, i) => ({ id: e.joint.id, i, kind })));
    const arm = Math.max(...cuts.flatMap((k) => edges.map((e) => vec(k.origin).distanceTo(vec(e.joint.origin))))) || 50;
    const residual = () => {
      const t = this.forward(c, q);
      const across = (k: Joint) => t.get(this.body(k.parent))!.clone().invert().multiply(t.get(this.body(k.child))!);
      const main = (id: string) => { const k = loose.get(id); return k ? measure(k, across(k), k.value ?? 0)[0]! : q[id]![0]!; };
      const size = (id: string) => (DOFS[this.doc.joints[id]!.type][0] === "t" ? 1 : RAD * arm);
      return [...cuts.flatMap((k) => mismatch(k, across(k), arm)), ...ties.map((k) => (main(k.second) - k.ratio * main(k.first)) * size(k.second)),
        ...pins.map(([k, v]) => (main(k) - v[0]!) * size(k))];
    };
    const worst = (r: number[]) => Math.max(...r.map(Math.abs)), norm = (r: number[]) => r.reduce((s, x) => s + x * x, 0);
    let r = residual(), damp = 1e-6;
    for (let n = 0; n < 40; n++) {
      if (worst(r) < 1e-5) return true;
      if (!free.length) return false;
      const cols = free.map(({ id, i, kind }) => {
        const h = 1e-4, unit = kind === "t" ? 1 : 1 / RAD / arm;
        q[id]![i]! += h;
        const moved = residual();
        q[id]![i]! -= h;
        return moved.map((x, k) => ((x - r[k]!) / h) * unit);
      });
      const a = cols.map((x, i) => cols.map((y, k) => x.reduce((s, v, m) => s + v * y[m]!, 0) + (i === k ? damp : 0)));
      const step = linear(a, cols.map((x) => -x.reduce((s, v, m) => s + v * r[m]!, 0)));
      const apply = (sign: number) => free.forEach(({ id, i, kind }, k) => { q[id]![i]! += sign * step[k]! * (kind === "t" ? 1 : 1 / RAD / arm); });
      apply(1);
      const next = residual();
      if (norm(next) > norm(r)) {
        apply(-1);
        damp = Math.max(damp * 10, 1e-4);
        if (damp > 1e8) return false;
      } else { r = next; damp = Math.max(damp / 10, 1e-9); }
    }
    return worst(r) < 1e-3;
  }
}

/** Resuelve a·x = b por eliminación con pivote. `a` se modifica. */
function linear(a: number[][], b: number[]): number[] {
  const n = b.length;
  for (let i = 0; i < n; i++) {
    let p = i;
    for (let k = i + 1; k < n; k++) if (Math.abs(a[k]![i]!) > Math.abs(a[p]![i]!)) p = k;
    [a[i], a[p]] = [a[p]!, a[i]!];
    [b[i], b[p]] = [b[p]!, b[i]!];
    for (let k = i + 1; k < n; k++) {
      const f = a[k]![i]! / (a[i]![i]! || 1e-30);
      for (let m = i; m < n; m++) a[k]![m]! -= f * a[i]![m]!;
      b[k]! -= f * b[i]!;
    }
  }
  for (let i = n - 1; i >= 0; i--) {
    for (let k = i + 1; k < n; k++) b[i]! -= a[i]![k]! * b[k]!;
    b[i]! /= a[i]![i]! || 1e-30;
  }
  return b;
}
