/** Pone la demo en el visor: el taller, los objetos que mueve la física, la mano y el arrastre con el puntero. */
import { Box3, Color, type Mesh, Matrix4, Quaternion, Raycaster, Vector2, Vector3 } from "three";
import { run } from "../../../core/api";
import type { Camera, Pose } from "../../../core/contract.gen";
import { motionScale, reducedMotion } from "../../../core/motion";
import type { SceneApi, Vec3 } from "../../../core/scene";
import { useStore } from "../../../core/store";
import { Hand } from "../../hands/hand";
import { mix, open } from "../../hands/solve";
import { onPlane, takeFrame, useLive } from "../../motion/live";
import { themed } from "../../motion/theme";
import { firstHit } from "../../viewer/pick";
import type { Stand, Studio } from "../../viewer/stage";
import { latest, mounted, setHover } from "../../viewer/state";
import { graspAt, type Hold } from "./grasp";
import { Pipeline } from "./pipeline";
import { useDemo } from "./state";
import type { DemoData } from "./types";
import type { Build } from "./places";

const ONE = new Vector3(1, 1, 1), STRENGTH = 150;
const SCALES = [1, 0.86, 0.74, 0.62, 0.5];

/** Encuadre de salida: el conjunto en el centro y sitio arriba para los botones. */
export function frameOf(d: DemoData, box: Box3): Camera {
  if (d.camera) return d.camera;
  if (d.place === "garden") {
    const target = box.getCenter(new Vector3()), size = box.getSize(new Vector3());
    const radius = Math.max(125, size.x * 0.57 + size.y * 0.26, (box.max.z - d.table_z) * 1.24);
    target.z += radius * 0.1;
    const position = target.clone().addScaledVector(new Vector3(0.29, -1, 0.17).normalize(), radius / Math.tan(Math.PI / 10));
    return { position: position.toArray(), target: target.toArray(), up: [0, 0, 1], fov: 36, projection: "perspective" };
  }
  const c = box.getCenter(new Vector3()), s = box.getSize(new Vector3()), reach = Math.max(Math.hypot(s.x, s.y) * 0.5 + 62, s.z * 0.9 + 30, 95), dir = new Vector3(0.3, -1, 0.4).normalize();
  const target = new Vector3(c.x, c.y, d.table_z + (c.z - d.table_z) * 0.9 + reach * 0.06);
  return { position: target.clone().addScaledVector(dir, reach / Math.tan((15.5 * Math.PI) / 180)).toArray(), target: target.toArray(), up: [0, 0, 1], fov: 31, projection: "perspective" };
}

export interface Show { /** Punto del que cuelga un botón, en el mundo. */ anchor(id: string): Vec3 | null; dispose(): void }

export function mountDemo(scene: SceneApi, d: DemoData, build: Build): Show {
  const dark = themed("--bg").reduce((a, b) => a + b, 0) < 380, shop = build(d, scene.three.renderer, dark), pipeline = new Pipeline(), offs: (() => void)[] = [];
  const density = Math.min(devicePixelRatio, 2);
  let level = density > 1.6 ? 3 : density > 1.1 ? 1 : 0;
  const aperture = d.place === "garden" ? 0.21 : dark ? 0.62 : 0.55;
  const studio: Studio = { ...shop.studio, outline: null, scale: SCALES[level]!, render(r, s, c, focus) {
    if (d.place !== "garden") return pipeline.render(r, s, c, focus, aperture);
    // El recorte automático del visor se ajusta a la pieza. Sólo el decorado necesita ver hasta el cielo.
    const far = c.far;
    c.far = Math.max(24000, far);
    c.updateProjectionMatrix();
    try {
      pipeline.render(r, s, c, focus, aperture);
    } finally {
      c.far = far;
      c.updateProjectionMatrix();
    }
  } };
  const stand: Stand = { ground: null, reach: studio.region, moved: true, studio };
  shop.group.userData.stand = stand;
  offs.push(scene.addLayer("scenes.demo", shop.group));

  const sleeves = { human: new Color("#3d5f87"), agent: new Color("#b8622f") }, hand = new Hand(sleeves.human);
  hand.setTheme(dark);
  shop.group.add(hand.group);

  // --- Qué hay y dónde ---
  const partMesh = (id: string) => scene.partObject(id)?.children[0] as Mesh | undefined;
  const meshOf = (id: string) => shop.props.get(id)?.mesh ?? partMesh(id);
  const fixed = () => useLive.getState().fixed;
  const loose = () => { const { parts, fixed: f } = useLive.getState(); return new Set(parts.filter((p) => !f.has(p))); };
  const block = shop.block;

  // --- La mano ---
  let grip: { id: string; hold: Hold; /** Agarre en el espacio del objeto. */ local: Matrix4; pivot: Vector3; from: Quaternion; last: Matrix4 } | null = null;
  let there = 0, closed = 0, wanted = false;
  const take = (id: string, point: Vector3, normal: Vector3, who: "human" | "agent") => {
    const mesh = meshOf(id);
    if (!mesh) return;
    shop.group.updateMatrixWorld(true);
    mesh.updateWorldMatrix(true, false);
    const others = [...scene.partIds().filter((p) => p !== id).map(partMesh), ...[...shop.props.values()].map((p) => p.mesh).filter((m) => m !== mesh), block].filter((m): m is Mesh => m !== undefined && m !== null);
    const hold = graspAt(mesh, others, point, normal, scene.three.camera.getWorldDirection(new Vector3()), d.table_z);
    if (!hold) return;
    const inverse = mesh.matrixWorld.clone().invert();
    grip = { id, hold, local: inverse.clone().multiply(hold.wrist), pivot: point.clone().applyMatrix4(inverse), from: new Quaternion().setFromRotationMatrix(mesh.matrixWorld), last: hold.wrist.clone() };
    hand.setSleeve(sleeves[who]);
    wanted = true;
    there = closed = reducedMotion() ? 1 : 0;
  };
  const letGo = () => { wanted = false; };
  const limit = (38 * Math.PI) / 180, moveHand = (dt: number) => {
    if (!grip) return;
    const quick = reducedMotion(), step = (v: number, to: number, s: number) => (quick ? to : to > v ? Math.min(v + dt / s, to) : Math.max(v - dt / s, to));
    // Llega abierta y cierra al final; al soltar, abre primero y después se retira.
    there = step(there, wanted || closed > 0.55 ? 1 : 0, wanted ? 0.2 : 0.34);
    closed = step(closed, wanted && there > 0.55 ? 1 : 0, wanted ? 0.13 : 0.2);
    if (!wanted && there <= 0) { grip = null; hand.hide(); stand.moved = true; return; }
    if (wanted) {
      const mesh = meshOf(grip.id);
      if (mesh) {
        // La mano acompaña al punto que sujeta y gira con él hasta donde una muñeca puede.
        const now = new Quaternion().setFromRotationMatrix(mesh.matrixWorld), spin = now.clone().multiply(grip.from.clone().invert()), angle = 2 * Math.acos(Math.min(Math.abs(spin.w), 1));
        if (angle > limit) spin.slerp(new Quaternion(), 1 - limit / angle);
        const pivot = grip.pivot.clone().applyMatrix4(mesh.matrixWorld), first = new Matrix4().compose(new Vector3(), grip.from, ONE), start = grip.pivot.clone().applyMatrix4(first);
        grip.last.compose(pivot, spin, ONE).multiply(new Matrix4().makeTranslation(start.negate())).multiply(first).multiply(grip.local);
      }
    }
    const ease = there * there * (3 - 2 * there), away = new Matrix4().makeTranslation(grip.hold.approach.clone().multiplyScalar(-75 * (1 - ease)));
    hand.set(mix(open(grip.hold.posture), grip.hold.posture, closed), away.multiply(grip.last), Math.min(ease * 1.6, 1));
    stand.moved = true;
  };

  // --- El puntero ---
  const host = scene.three.canvas.parentElement!, ray = new Raycaster(), send = latest((p: object) => run("motion.live_pull", p, { quiet: true }));
  let held: { pointer: number; id: string; through: Vector3; facing: Vector3; low: number; aim: Vector3; deep: number } | null = null;
  const point = (e: PointerEvent) => { const r = host.getBoundingClientRect(); ray.setFromCamera(new Vector2(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2), scene.three.camera); };
  const under = (e: PointerEvent): { id: string; point: Vector3; normal: Vector3 } | null => {
    point(e);
    const part = scene.pick(e.clientX, e.clientY), prop = firstHit([...shop.props.values()].map((p) => p.mesh), ray.ray, null), from = ray.ray.origin;
    const near = part ? from.distanceTo(new Vector3(...part.point)) : Infinity;
    if (prop && from.distanceTo(prop.hit.point) < near) return { id: prop.mesh.userData.prop as string, point: prop.hit.point.clone(), normal: prop.hit.face!.normal.clone().transformDirection(prop.mesh.matrixWorld) };
    return part ? { id: part.part, point: new Vector3(...part.point), normal: new Vector3(...part.normal) } : null;
  };
  const lit = (id: string | null) => {
    const prop = id ? shop.props.get(id) : undefined;
    studio.outline = prop ? { geometry: prop.mesh.geometry, matrix: prop.mesh.matrixWorld, hover: true } : null;
    setHover(id && !prop ? { part: id, face: null } : null);
    mounted.stage?.touchOutline();
  };
  const down = (e: PointerEvent) => {
    if (e.button || !e.isPrimary || e.altKey || e.shiftKey || e.ctrlKey || e.metaKey || useLive.getState().state?.broken) return;
    const hit = under(e);
    if (!hit || fixed().has(hit.id) || !loose().has(hit.id)) return; // La cámara sigue con lo suyo.
    e.stopPropagation();
    host.setPointerCapture(e.pointerId);
    lit(null);
    host.style.cursor = "grabbing";
    held = { pointer: e.pointerId, id: hit.id, through: hit.point.clone(), facing: scene.three.camera.getWorldDirection(new Vector3()).negate(), low: Math.max(d.table_z + 3, hit.point.z - lowest(hit.id)), aim: hit.point.clone(), deep: 0 };
    useDemo.setState({ dragged: true, holding: true });
    void send({ part: hit.id, point: hit.point.toArray(), to: hit.point.toArray(), seconds: 0, hold: true, strength: STRENGTH, steady: true });
    take(hit.id, hit.point, hit.normal, "human");
  };
  /** Cuánto puede bajar el punto agarrado antes de que el objeto toque la mesa. */
  const lowest = (id: string) => { const m = meshOf(id)!; return Math.max(new Box3().setFromObject(m).min.z - d.table_z, 0) + (shop.props.has(id) ? 1.5 : 60); };
  const pull = () => {
    if (!held) return;
    const to = onPlane(ray.ray, held.through, held.facing);
    if (!to) return;
    to.z = Math.max(to.z, held.low);
    const [cx, cy] = d.center, [w, t] = d.bench;
    to.x = Math.min(Math.max(to.x, cx - w * (d.place === "garden" ? 0.48 : 0.36)), cx + w * (d.place === "garden" ? 0.48 : 0.36));
    to.y = Math.min(Math.max(to.y, cy - t * 0.33), cy + t * 0.4);
    held.aim.copy(to);
    void send({ part: held.id, to: to.toArray(), seconds: 0, hold: true, strength: STRENGTH, steady: true });
  };
  let asked = 0;
  const move = (e: PointerEvent) => {
    if (held) { if (held.pointer === e.pointerId) { e.stopPropagation(); point(e); pull(); } return; }
    if (e.buttons || e.pointerType === "touch") return;
    e.stopPropagation(); // El resalte normal del visor no sabe de estos objetos.
    cancelAnimationFrame(asked);
    asked = requestAnimationFrame(() => {
      const hit = under(e), id = hit && loose().has(hit.id) ? hit.id : null;
      host.style.cursor = id ? "grab" : "";
      lit(id);
    });
  };
  const up = (e: PointerEvent) => {
    if (held?.pointer !== e.pointerId) return;
    e.stopPropagation();
    const { id, aim } = held;
    held = null;
    useDemo.setState({ holding: false });
    host.style.cursor = "";
    letGo();
    void send({ part: id, to: aim.toArray(), seconds: 0, hold: true, strength: STRENGTH, steady: true }).then(() => run("motion.live_release", {}, { quiet: true }));
  };
  // Con algo en la mano, la rueda lo acerca o lo aleja.
  const wheel = (e: WheelEvent) => {
    if (!held) return;
    e.stopPropagation(); e.preventDefault();
    held.through.addScaledVector(new Vector3(held.facing.x, held.facing.y, 0).normalize(), e.deltaY * 0.12);
    pull();
  };
  const on = <K extends keyof HTMLElementEventMap>(name: K, fn: (e: HTMLElementEventMap[K]) => void) => { host.addEventListener(name, fn, { capture: true, passive: false }); offs.push(() => host.removeEventListener(name, fn, true)); };
  const swallow = (e: Event) => e.stopPropagation(); // Aquí pulsar no selecciona.
  on("pointerdown", down); on("pointermove", move); on("pointerup", up); on("pointercancel", up); on("wheel", wheel); on("click", swallow); on("dblclick", swallow);
  on("pointerleave", () => { cancelAnimationFrame(asked); lit(null); });

  // --- Cada fotograma ---
  let slow = 0, warm = 0;
  offs.push(scene.onFrame((dt) => {
    const f = takeFrame();
    if (f) {
      useLive.getState().parts.forEach((id, i) => {
        const at = i * 7, q = f.poses, pose: Pose = { position: [q[at]!, q[at + 1]!, q[at + 2]!], quat: [q[at + 3]!, q[at + 4]!, q[at + 5]!, q[at + 6]!] }, prop = shop.props.get(id);
        if (prop) { prop.mesh.position.fromArray(pose.position); prop.mesh.quaternion.fromArray(pose.quat); prop.mesh.updateMatrixWorld(); }
        else if (useStore.getState().document?.parts[id]) { scene.setTransientPose(id, pose); scene.partObject(id)?.updateMatrixWorld(true); }
      });
      stand.moved = true;
      // Quien tira no siempre es el puntero: un botón o la IA también traen su mano.
      const pulling = useLive.getState().state?.pulling?.[0];
      if (!held) {
        const other = f.who ? pulling : undefined;
        if (other && !wanted && meshOf(other.part)) {
          const box = new Box3().setFromObject(meshOf(other.part)!), top = new Vector3((box.min.x + box.max.x) / 2, (box.min.y + box.max.y) / 2, box.max.z);
          take(other.part, top, new Vector3(0, 0, 1), other.actor === "agent" ? "agent" : "human");
        } else if (!f.who && wanted) letGo();
      }
    }
    moveHand(dt);
    if (shop.update && motionScale()) {
      const part = useLive.getState().state?.pulling?.[0]?.part;
      shop.update(Math.min(dt, 0.1), held?.aim ?? (part ? meshOf(part)?.getWorldPosition(new Vector3()) : undefined));
      scene.invalidate();
    }
    // Si el equipo no llega, se baja la resolución y, al final, los efectos.
    if (document.hidden || ++warm < 40 || dt >= 0.1) return;
    slow = dt > 0.0195 ? slow + 1 : Math.max(slow - 0.5, 0);
    if (slow > 24) {
      slow = 0; warm = 10;
      if (level < SCALES.length - 1) studio.scale = SCALES[++level]!; else pipeline.lean = true;
    }
  }));

  const boxOf = new Box3();
  return {
    anchor(id) {
      const m = meshOf(id);
      if (!m) return null;
      boxOf.setFromObject(m);
      return [(boxOf.min.x + boxOf.max.x) / 2, (boxOf.min.y + boxOf.max.y) / 2, boxOf.max.z - (boxOf.max.z - boxOf.min.z) * 0.12];
    },
    dispose() {
      if (held) void run("motion.live_release", {}, { quiet: true });
      cancelAnimationFrame(asked);
      lit(null);
      host.style.cursor = "";
      offs.forEach((f) => f());
      scene.clearTransientPoses();
      hand.dispose(); pipeline.dispose(); shop.dispose();
      scene.invalidate();
    },
  };
}

/** Lleva la cámara a la demo con un acercamiento corto. */
export function enterCamera(scene: SceneApi, d: DemoData, box: Box3) {
  const end = frameOf(d, box);
  if (!motionScale()) { void scene.flyTo(end, 0); return; }
  const t = new Vector3(...end.target), from = new Vector3(...end.position).sub(t).multiplyScalar(1.32).applyAxisAngle(new Vector3(0, 0, 1), -0.16).add(t);
  void scene.flyTo({ ...end, position: from.toArray() }, 0).then(() => scene.flyTo(end, 1500));
}
