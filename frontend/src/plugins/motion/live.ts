/** Física en vivo: escucha las poses del servidor y convierte el arrastre del puntero en tirones (motion.live_pull). */
import { BufferAttribute, BufferGeometry, Group, Line, LineBasicMaterial, Mesh, MeshBasicMaterial, Plane, Raycaster, SphereGeometry, Vector2, Vector3 } from "three";
import { create } from "zustand";
import { CommandError, run, runJob } from "../../core/api";
import type { Pose } from "../../core/contract.gen";
import { num, t } from "../../core/i18n";
import { getScene, type SceneApi, type Vec3 } from "../../core/scene";
import { useStore } from "../../core/store";
import { latest } from "../viewer/state";
import { useMotion } from "./state";
import { themedHex } from "./theme";

export interface LiveJoint { id: string; name: string; value: number; unit: string; goal?: number; motor?: number; saturated?: boolean }
export interface LiveState {
  live: string; pulling: { part: string; actor: string; at_limit: boolean }[]; meters?: Record<string, number>; on?: string[]; /** La demo está haciendo sola su movimiento. */ playing?: boolean;
  /** Estado de cada acoplamiento, con la forma que él quiera. */ links?: Record<string, unknown>;
  time_s: number; paused: boolean; broken?: string; joints: LiveJoint[];
  contacts: { a: string | null; b: string; names: [string, string]; peak_force_N: number }[];
  passed_through: { names: [string, string] }[];
}
/** Cabecera de cada fotograma: ver live.py. */
export interface Frame { time: number; rate: number; force: number; who: 0 | 1 | 2; point: Vec3; goal: Vec3; full: boolean; poses: Float32Array }
export const HEAD = 12;

export const useLive = create<{ id: string | null; /** Demo a la que pertenece, si la hay. */ scene: string | null; starting: boolean; parts: string[]; fixed: Set<string>; notes: string[]; state: LiveState | null; paused: boolean; rate: number; strength: number }>(() => ({
  id: null, scene: null, starting: false, parts: [], fixed: new Set(), notes: [], state: null, paused: false, rate: 1, strength: 150,
}));
const set = useLive.setState, get = useLive.getState;

export function decodeFrame(buffer: ArrayBuffer): Frame {
  const f = new Float32Array(buffer);
  return { time: f[0]!, rate: f[1]!, force: f[2]!, who: f[3] as 0 | 1 | 2, point: [f[4]!, f[5]!, f[6]!], goal: [f[7]!, f[8]!, f[9]!], full: f[10]! > 0, poses: f.subarray(HEAD) };
}

let socket: WebSocket | null = null;
let last: Frame | null = null;
let fresh = false;
export const lastFrame = () => last;
/** El último fotograma, solo si aún no se había recogido. */
export function takeFrame(): Frame | null { const f = fresh ? last : null; fresh = false; return f; }

export function connect() {
  closeLive();
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/x/motion/live`);
  ws.binaryType = "arraybuffer";
  socket = ws;
  ws.onmessage = (m) => {
    if (socket !== ws) return;
    if (m.data instanceof ArrayBuffer) { last = decodeFrame(m.data); fresh = true; return; }
    const msg = JSON.parse(m.data as string);
    if (msg.type === "start") set({ id: msg.live, scene: msg.scene ?? null, parts: msg.parts, fixed: new Set(msg.fixed), notes: msg.notes, state: null, paused: false });
    else if (msg.type === "state") set({ state: msg, paused: msg.paused, rate: last?.rate ?? 1 });
    else if (msg.type === "end") finish(msg.reason);
  };
  ws.onclose = () => { if (socket === ws) finish(get().id ? "lost" : "none"); };
}

function finish(reason: string) {
  const had = get().id;
  closeLive();
  const say = { changed: "motion.live.changed", error: "motion.live.error", lost: "motion.live.lost" }[reason];
  if (had && say) useStore.getState().toast({ kind: reason === "changed" ? "info" : "error", message: t(say) });
}

/** Deja de mirar. La física del servidor se queda quieta sola si nadie mira. */
export function closeLive() {
  const ws = socket;
  socket = null;
  ws?.close();
  last = null;
  fresh = false;
  if (!get().id) return;
  set({ id: null, scene: null, state: null, parts: [], paused: false });
  getScene()?.clearTransientPoses();
}

export function onLiveEvent(e: { live: string | null; reason?: string }) {
  if (e.live) connect();
  else if (get().id && e.reason !== "replaced") finish(e.reason ?? "stopped");
}

/** Al abrir el banco puede haber ya una en marcha, por ejemplo la que empezó la IA. */
export async function findLive() {
  if (!socket && (await run("motion.live_read", {}, { quiet: true }))) connect();
}

export async function startLive() {
  const { setup } = useMotion.getState(), parts = useStore.getState().document?.parts ?? {};
  set({ starting: true });
  try {
    await runJob("motion.live_start", {
      gravity: setup.gravity, floor: setup.floor, motors: setup.motors, draft: setup.draft, anchors: setup.anchor && parts[setup.anchor] ? [setup.anchor] : [],
    });
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  } finally {
    set({ starting: false });
  }
}

export const controlLive = (action: "pause" | "resume" | "reset" | "stop") => run("motion.live_control", { action });
const sendDrive = latest((p: { joint: string; value: number }) => run("motion.live_drive", { ...p, seconds: 0 }));
export const driveLive = (joint: string, value: number) => void sendDrive({ joint, value });
export const releaseJoint = (joint: string) => void run("motion.live_drive", { joint, value: null, seconds: 0 });

// --- En la escena -----------------------------------------------------------------------------

/** Dónde corta el rayo del puntero el plano que pasa por el punto agarrado y mira a la cámara. */
export function onPlane(ray: Raycaster["ray"], through: Vector3, facing: Vector3): Vector3 | null {
  return ray.intersectPlane(new Plane().setFromNormalAndCoplanarPoint(facing, through), new Vector3());
}

export function mountHand(scene: SceneApi): () => void {
  const host = scene.three.canvas.parentElement!, ray = new Raycaster();
  let held: { pointer: number; through: Vector3; facing: Vector3 } | null = null;

  const send = latest((p: { part: string; point?: Vec3; to: Vec3 }) => run("motion.live_pull", { ...p, seconds: 0, hold: true, strength: get().strength }));
  let part = "";
  const aim = (e: PointerEvent): Vector3 | null => {
    const r = host.getBoundingClientRect();
    ray.setFromCamera(new Vector2(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2), scene.three.camera);
    return onPlane(ray.ray, held!.through, held!.facing);
  };
  const down = (e: PointerEvent) => {
    if (e.button || !e.isPrimary || e.altKey || e.shiftKey || e.ctrlKey || e.metaKey || get().state?.broken) return;
    const hit = scene.pick(e.clientX, e.clientY);
    if (!hit || get().fixed.has(hit.part) || !get().parts.includes(hit.part)) return; // La cámara sigue con lo suyo.
    e.stopPropagation();
    host.setPointerCapture(e.pointerId);
    part = hit.part;
    held = { pointer: e.pointerId, through: new Vector3(...hit.point), facing: scene.three.camera.getWorldDirection(new Vector3()).negate() };
    host.style.cursor = "grabbing";
    void send({ part, point: hit.point, to: hit.point });
  };
  const move = (e: PointerEvent) => {
    if (held?.pointer !== e.pointerId) return;
    e.stopPropagation();
    const to = aim(e);
    if (to) void send({ part, to: to.toArray() });
  };
  const up = (e: PointerEvent) => {
    if (held?.pointer !== e.pointerId) return;
    e.stopPropagation();
    held = null;
    host.style.cursor = "";
    // Detrás del último tirón, para que no llegue después de soltar.
    void send({ part, to: (aimLast ?? new Vector3()).toArray() }).then(() => run("motion.live_release", {}, { quiet: true }));
  };
  let aimLast: Vector3 | null = null;
  const track = (e: PointerEvent) => { if (held) aimLast = aim(e); };
  const on = <K extends keyof HTMLElementEventMap>(name: K, fn: (e: HTMLElementEventMap[K]) => void) => {
    host.addEventListener(name, fn, true);
    return () => host.removeEventListener(name, fn, true);
  };
  const offs = [on("pointerdown", down), on("pointerdown", track), on("pointermove", track), on("pointermove", move), on("pointerup", up), on("pointercancel", up)];

  // El hilo entre la mano y la pieza: azul si tira la persona, naranja si tira la IA.
  const colors = [0, themedHex("--accent"), themedHex("--agent")], group = new Group();
  const line = new Line(new BufferGeometry().setAttribute("position", new BufferAttribute(new Float32Array(6), 3)), new LineBasicMaterial({ depthTest: false, transparent: true, toneMapped: false }));
  const ball = new SphereGeometry(1, 20, 14), fill = new MeshBasicMaterial({ depthTest: false, transparent: true, toneMapped: false });
  const from = new Mesh(ball, fill), to = new Mesh(ball, fill);
  line.frustumCulled = false;
  line.renderOrder = from.renderOrder = to.renderOrder = 18;
  group.add(line, from, to);
  group.visible = false;
  offs.push(scene.addLayer("motion.hand", group));

  offs.push(scene.onFrame(() => {
    if (!fresh || !last) return;
    fresh = false;
    const f = last, known = useStore.getState().document?.parts ?? {};
    get().parts.forEach((id, i) => {
      if (!known[id]) return;
      const at = i * 7, q = f.poses;
      const pose: Pose = { position: [q[at]!, q[at + 1]!, q[at + 2]!], quat: [q[at + 3]!, q[at + 4]!, q[at + 5]!, q[at + 6]!] };
      scene.setTransientPose(id, pose);
    });
    group.visible = f.who > 0;
    if (f.who) {
      const a = line.geometry.getAttribute("position") as BufferAttribute, size = scene.three.camera.position.distanceTo(new Vector3(...f.point)) * 0.0042;
      a.setXYZ(0, ...f.point);
      a.setXYZ(1, ...f.goal);
      a.needsUpdate = true;
      from.position.set(...f.point);
      to.position.set(...f.goal);
      from.scale.setScalar(size);
      to.scale.setScalar(size * 0.6);
      line.material.color.setHex(colors[f.who]!);
      fill.color.setHex(colors[f.who]!);
    }
    const label = document.querySelector<HTMLElement>(".motion-pull");
    if (label) {
      const p = scene.project(f.point);
      label.style.visibility = f.who && p.visible ? "visible" : "hidden";
      label.style.transform = `translate(${p.x + 14}px, ${p.y - 34}px)`;
      label.toggleAttribute("data-full", f.full);
      label.textContent = t(f.full ? "motion.live.max" : "motion.live.pull", { f: num(f.force, f.force < 10 ? 1 : 0) });
    }
    scene.invalidate();
  }));
  return () => {
    if (held) void run("motion.live_release", {}, { quiet: true });
    host.style.cursor = "";
    offs.forEach((f) => f());
    line.geometry.dispose(); line.material.dispose(); ball.dispose(); fill.dispose();
  };
}
