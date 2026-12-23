/** Cómo cogería una mano derecha un objeto por donde se ha señalado: prueba direcciones, mide el grosor con rayos y descarta las que chocan. */
import { Matrix4, type Mesh, Ray, Sphere, Vector3 } from "three";
import type { Vec3 } from "../../../core/scene";
import { boneOf, CHAINS, DIGITS, type FingerName, FINGERS, pose, type Posture } from "../../hands/anatomy";
import { type Contact, type Grasp, lie, type Solved, solve, type Style } from "../../hands/solve";
import { treeOf } from "../../viewer/pick";

export interface Hold { approach: Vector3; posture: Posture; wrist: Matrix4 }

const FAR = 130;
interface Body { mesh: Mesh; inverse: Matrix4 }
const bodyOf = (mesh: Mesh): Body => ({ mesh, inverse: mesh.matrixWorld.clone().invert() });

/** Primer punto donde un rayo entra en el cuerpo. */
function cast(b: Body, from: Vector3, dir: Vector3, far = FAR * 2): { point: Vector3; normal: Vector3; distance: number } | null {
  const ray = new Ray(from.clone(), dir.clone()).applyMatrix4(b.inverse), hit = treeOf(b.mesh.geometry).raycastFirst(ray, 0, 0, far);
  if (!hit?.face) return null;
  return { point: hit.point.clone().applyMatrix4(b.mesh.matrixWorld), normal: hit.face.normal.clone().transformDirection(b.mesh.matrixWorld), distance: hit.distance };
}

const near = { point: new Vector3(), distance: 0, faceIndex: 0 };
/** Cuánto se mete una bola en un cuerpo, mm. */
function sink(b: Body, at: Vector3, r: number): number {
  const p = at.clone().applyMatrix4(b.inverse), box = b.mesh.geometry.boundingBox ?? (b.mesh.geometry.computeBoundingBox(), b.mesh.geometry.boundingBox!);
  if (box.distanceToPoint(p) > r) return 0;
  const hit = treeOf(b.mesh.geometry).closestPointToPoint(p, near, 0, r);
  return hit ? r - hit.distance : 0;
}

const PALM = [[-15, 76, -1, 11], [12, 72, -1, 11], [-14, 42, 0, 13], [13, 42, 0, 13], [0, 8, 0, 17], [0, -26, 0, 20], [0, -70, 0, 32], [0, -130, 0, 36]] as const;
/** Bolas que ocupan la mano y el antebrazo, en el mundo. */
function balls(posture: Posture, wrist: Matrix4): [Vector3, number][] {
  const bones = pose(posture), out: [Vector3, number][] = PALM.map(([x, y, z, r]) => [new Vector3(x, y, z).applyMatrix4(wrist), r]);
  for (const d of DIGITS) for (const [i, k] of [[0, 0.7], [1, 0.1], [1, 0.6], [2, 0.1]] as const) out.push([new Vector3(0, CHAINS[d].bones[i] * k, 0).applyMatrix4(bones[boneOf(d, i)]!).applyMatrix4(wrist), CHAINS[d].radii[i]! * 0.85]);
  return out;
}

/** Dobla un dedo que no sujeta nada hasta que toca algo; si no toca, se queda recogido con naturalidad. */
function curl(p: Posture, d: FingerName, wrist: Matrix4, solids: Body[]) {
  const [spread] = p[d], rest: [number, number] = [30 + FINGERS.indexOf(d) * 5, 44 + FINGERS.indexOf(d) * 4];
  const hits = () => {
    const bones = pose(p);
    for (const [i, k] of [[0, 0.7], [1, 0.4], [1, 0.9], [2, 0.4], [2, 0.8]] as const) {
      const at = new Sphere(new Vector3(0, CHAINS[d].bones[i] * k, 0).applyMatrix4(bones[boneOf(d, i)]!).applyMatrix4(wrist), CHAINS[d].radii[i + 1]! * 0.92);
      if (solids.some((b) => sink(b, at.center, at.radius) > 0.3)) return true;
    }
    return false;
  };
  for (let i = 0; i <= 12; i++) {
    const k = i / 12, next: Posture[FingerName] = [spread, 6 + k * (rest[0] + 26), 8 + k * (rest[1] + 26)], old = p[d];
    p[d] = next;
    if (hits()) { p[d] = i ? old : [spread, 14, 26]; return; }
  }
  p[d] = [spread, ...rest];
}

/** `look` es hacia donde mira la cámara. `table` es la altura de la mesa. */
export function graspAt(target: Mesh, others: Mesh[], point: Vector3, normal: Vector3, look: Vector3, table: number): Hold | null {
  const body = bodyOf(target), around = others.map(bodyOf), up = new Vector3(0, 0, 1), ahead = new Vector3(look.x, look.y, 0).normalize(), right = ahead.clone().cross(up);
  const mix = (r: number, f: number, z: number) => new Vector3().addScaledVector(right, r).addScaledVector(ahead, f).addScaledVector(up, z).normalize();
  // De la más cómoda a la menos: el brazo llega desde abajo a la derecha de la imagen.
  const ways: [Vector3, number][] = [[mix(-0.42, 0.5, -0.75), 0], [mix(-0.2, 0.25, -0.95), 0.25], [mix(-0.55, 0.72, -0.42), 0.2], [mix(-0.85, 0.3, -0.42), 0.35], [mix(0, 0.05, -1), 0.45], [mix(-0.1, 0.95, -0.28), 0.6]];
  /** El antebrazo viene de quien mira: por abajo o por la derecha, sin cruzar la imagen ni la mesa, y con el dorso arriba o hacia fuera. */
  const awkward = (arm: Vector3, back: Vector3) => Math.max(0, 0.35 - arm.dot(right)) * 1.9 + Math.max(0, arm.dot(ahead) + 0.35) * 2 + Math.max(0, arm.z - 0.7) * 2.5 + Math.max(0, 0.18 - arm.z) * 4 + Math.max(0, 0.15 - Math.max(back.z, back.dot(right))) * 1.6;
  const found: { score: number; grasp: Grasp }[] = [];
  for (const [a, cost] of ways) {
    const e1 = (Math.abs(a.z) > 0.95 ? right.clone() : up.clone().cross(a)).normalize(), e2 = a.clone().cross(e1);
    for (let turn = 0; turn < 24; turn++) {
      const angle = (turn * Math.PI) / 12, c = e1.clone().multiplyScalar(Math.cos(angle)).addScaledVector(e2, Math.sin(angle)), u = c.clone().cross(a), pains = (["pick", "twist", "grip"] as const).map((s) => { const l = lie(s, a, c); return awkward(l.arm, l.back); }) as [number, number, number];
      if (Math.min(...pains) > 2.4) continue;
      for (const depth of [20, 11, 5, 2]) {
        const g0 = point.clone().addScaledVector(normal, -0.5).addScaledVector(a, depth), thumb = cast(body, g0.clone().addScaledVector(c, -FAR), c), finger = cast(body, g0.clone().addScaledVector(c, FAR), c.clone().negate());
        if (!thumb || !finger) continue;
        const width = FAR * 2 - thumb.distance - finger.distance, middle = thumb.point.clone().add(finger.point).multiplyScalar(0.5);
        if (width < 1.5 || width > 98 || Math.min(thumb.point.z, finger.point.z) < table + 3) continue;
        const square = (-thumb.normal.dot(c) + finger.normal.dot(c)) / 2;
        if (square < 0.55) continue;
        // Cuántos dedos caben a lo largo del objeto.
        const at = (off: number) => cast(body, middle.clone().addScaledVector(u, off).addScaledVector(c, FAR), c.clone().negate(), FAR), flat = (h: ReturnType<typeof at>) => h !== null && Math.abs(h.point.clone().sub(finger.point).dot(c)) < 14;
        const four = [30, 10, -10, -30].map(at), two = [10, -10].map(at), style: Style = four.every(flat) && pains[2] < Math.min(pains[0], pains[1]) + 0.3 ? "grip" : pains[0] <= pains[1] ? "pick" : two.every(flat) ? "twist" : "pinch", pain = style === "grip" ? pains[2] : style === "pick" ? pains[0] : pains[1];
        const tips = style === "grip" ? four : two.every(flat) ? two : [finger], base = style === "grip" ? cast(body, middle.clone().addScaledVector(u, 12).addScaledVector(c, -FAR), c, FAR) ?? thumb : thumb;
        const arr = (v: Vector3) => v.toArray() as Vec3, contacts: Contact[] = [{ digit: "thumb", point: arr(base.point), normal: arr(base.normal) }, ...tips.map((h, i) => ({ digit: FINGERS[i]!, point: arr(h!.point), normal: arr(h!.normal) }))];
        found.push({ score: 2.4 * square - pain - Math.abs(width - 38) / 55 - middle.distanceTo(point) / 60 - cost + (style === "grip" ? 0.35 : style === "twist" ? 0.2 : 0) + depth * 0.012,
          grasp: { side: "right", style, point: arr(middle), approach: arr(a), close: arr(c), scale: 1, contacts } });
      }
    }
  }
  if (!found.length) {
    // Demasiado grande para abarcarlo: se apoya la mano y se empuja con las yemas.
    for (const [w, cost] of ways) {
      const a = w.clone().addScaledVector(normal, -0.8).normalize(), e1 = (Math.abs(a.z) > 0.95 ? right.clone() : up.clone().cross(a)).normalize(), e2 = a.clone().cross(e1);
      for (let turn = 0; turn < 16; turn++) {
        const angle = (turn * Math.PI) / 8, c = e1.clone().multiplyScalar(Math.cos(angle)).addScaledVector(e2, Math.sin(angle)), u = c.clone().cross(a), pre = lie("push", a, c), pain = awkward(pre.arm, pre.back);
        const tips = [24, 8, -8, -24].map((o) => cast(body, point.clone().addScaledVector(u, o).addScaledVector(a, -60), a, 90)).flatMap((h, i) => (h ? [{ digit: FINGERS[i]!, point: h.point.toArray() as Vec3, normal: h.normal.toArray() as Vec3 }] : []));
        if (tips.length) found.push({ score: tips.length * 0.3 - pain - cost, grasp: { side: "right", style: "push", point: point.toArray() as Vec3, approach: a.toArray() as Vec3, close: c.toArray() as Vec3, scale: 1, contacts: tips } });
      }
    }
    if (!found.length) return null;
  }
  found.sort((a, b) => b.score - a.score);
  // Se resuelven unos pocos, distintos entre sí, y gana el que menos choca con lo que hay alrededor.
  const picked: typeof found = [];
  for (const f of found) {
    if (picked.length >= 10) break;
    if (picked.every((p) => new Vector3(...p.grasp.close).dot(new Vector3(...f.grasp.close)) < 0.88 || new Vector3(...p.grasp.approach).dot(new Vector3(...f.grasp.approach)) < 0.94)) picked.push(f);
  }
  let best: { cost: number; solved: Solved; grasp: Grasp } | null = null;
  for (const { score, grasp } of picked) {
    const solved = solve(grasp);
    let cost = solved.error * 0.12 - score + 1.5 * awkward(new Vector3(0, -1, 0).transformDirection(solved.wrist), new Vector3(0, 0, 1).transformDirection(solved.wrist));
    for (const [at, r] of balls(solved.posture, solved.wrist)) {
      cost += Math.max(0, table + r * 0.9 - at.z) * 0.14 + Math.max(0, sink(body, at, r * 0.8)) * 0.1;
      for (const b of around) cost += sink(b, at, r) * 0.07;
    }
    if (!best || cost < best.cost) best = { cost, solved, grasp };
  }
  const { solved, grasp } = best!, used = new Set(grasp.contacts.map((k) => k.digit)), all = [body, ...around];
  for (const d of FINGERS) if (!used.has(d)) curl(solved.posture, d, solved.wrist, all);
  return { approach: new Vector3(...grasp.approach), posture: solved.posture, wrist: solved.wrist };
}
