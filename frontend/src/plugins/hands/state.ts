/** Une los pasos de armado con las manos de la escena: pide el agarre al servidor, lo resuelve y lo dibuja en cada fotograma. */
import { Group, Matrix4, Vector3 } from "three";
import { create } from "zustand";
import { run } from "../../core/api";
import type { Event, Step } from "../../core/contract.gen";
import { reducedMotion } from "../../core/motion";
import { getScene, type SceneApi, type Vec3 } from "../../core/scene";
import { type Doc, type Store, useStore } from "../../core/store";
import { themed } from "../motion/theme";
import { stepProgress } from "../steps/progress";
import { autoTool } from "../steps/tool";
import { handGeometry } from "./form";
import { Hand } from "./hand";
import { carried, handAt } from "./motion";
import { type Grasp, solve, type Solved } from "./solve";

interface Plan { step: string | null; gesture: string; scale: number; hands: Record<string, Grasp[]>; warnings: string[] }
type Ready = { grasp: Grasp; solved: Solved }[];

export const useHands = create<{ plan: Plan | null }>(() => ({ plan: null }));
/** Apagadas mientras nadie las pida: en Armar trabajan las herramientas solas. */
export const shown = (s: Store) => (s.session?.ext?.hands as { visible?: boolean } | undefined)?.visible ?? false;
export function setVisible(visible: boolean) {
  const s = useStore.getState().session;
  if (!s) return;
  useStore.getState().patchSession({ ext: { ...s.ext, hands: { ...(s.ext?.hands as object), visible } } });
  void run("hands.set_visible", { visible });
}

const doc = () => useStore.getState().document as Doc | null;
let ready = new Map<string, Ready>();
let wanted = "";
/** Agarres ya pedidos, del más antiguo al más reciente. */
const cache = new Map<string, Promise<{ plan: Plan | null; ready: Map<string, Ready> }>>();
/** Lo que se está enseñando con hands.preview: manda sobre el paso mientras dura. */
let preview: { hands: Ready; start: number } | null = null;

const prepare = (list: Grasp[]): Ready => list.map((grasp) => ({ grasp, solved: solve(grasp) }));

function fetchPlan(d: Doc, step: Step) {
  const key = `${d.id}|${JSON.stringify(step)}|${partsKey(d)}`;
  let p = cache.get(key);
  if (!p) {
    p = run<Plan>("hands.plan", { step: step.id }, { quiet: true }).then((plan) => {
      if (!plan) cache.delete(key);
      return { plan: plan ?? null, ready: new Map(Object.entries(plan?.hands ?? {}).map(([id, list]) => [id, prepare(list)])) };
    });
    cache.set(key, p);
    if (cache.size > 8) cache.delete(cache.keys().next().value!);
  }
  return { key, plan: p };
}

/** Prepara el agarre del paso actual si cambió el paso o el diseño, y adelanta el del siguiente para que la mano llegue a tiempo. */
async function load() {
  const p = stepProgress.getState(), d = doc();
  if (!p.active || !p.step || !d || !shown(useStore.getState())) return;
  const i = d.steps.findIndex((s) => s.id === p.step), step = d.steps[i] as Step | undefined;
  if (!step) return;
  const { key, plan } = fetchPlan(d, step);
  if (key === wanted) return;
  wanted = key;
  ready = new Map();
  const got = await plan;
  if (key !== wanted) return;
  useHands.setState({ plan: got.plan });
  ready = got.ready;
  draw();
  const next = d.steps[i + 1] as Step | undefined;
  if (next && doc() === d) void fetchPlan(d, next).plan;
}
let lastParts: unknown = null, version = 0;
const partsKey = (d: Doc) => { if (d.parts !== lastParts) { lastParts = d.parts; version++; } return version; };

const group = new Group();
let hands: Hand[] = [];

function draw(now = performance.now()) {
  const scene = getScene(), d = doc(), p = stepProgress.getState();
  if (!scene) return;
  const seen = group.children.some((h) => h.visible);
  let used = 0;
  const show = (list: Ready, m: Omit<Parameters<typeof handAt>[2], "still">) => {
    for (const { grasp, solved } of list) {
      const h = (hands[used] ??= addHand());
      const at = handAt(grasp, solved, { ...m, still: reducedMotion() });
      h.set(at.posture, at.world, at.opacity);
      if (h.group.visible) used++;
    }
  };
  if (preview) {
    const u = (now - preview.start) / PREVIEW, g = preview.hands[0]!.grasp;
    if (u >= 1) preview = null;
    else show(preview.hands, { phase: u, thread: g.style === "twist" ? Math.min(Math.max((u - 0.2) / 0.6, 0), 1) : null, strokes: 2, carry: new Matrix4(), heading: g.approach });
  } else if (p.active && d && shown(useStore.getState()) && !(d.ext?.gestures as { steps?: Record<string, unknown> } | undefined)?.steps?.[p.step ?? ""]) {
    // Un paso con gesto grabado enseña esa mano (plugin gestures) y no la automática.
    const step = d.steps.find((s) => s.id === p.step) as Step | undefined;
    // Lo que se atornilla lo lleva la herramienta (plugin gestures), no los dedos.
    for (const x of step?.turns && autoTool(step, p.parts.map((id) => d.parts[id]?.name ?? "")) ? [] : p.moving) {
      const list = ready.get(x.part), part = d.parts[x.part], geo = part && d.geometries[part.geometry];
      if (!list?.length || !geo || !step || x.phase <= 0 || x.phase >= 1) continue;
      const total = Math.abs(p.turns) * 360;
      show(list, {
        phase: x.phase, thread: total ? (x.turning || x.turnLeft === 0 ? 1 - x.turnLeft / total : 0) : null, strokes: Math.max(2, Math.round((step.duration ?? 1.2) * 1.3)),
        carry: carried(x.pose as Pose, x.home as Pose, geo.center_of_mass as Vec3, x.turnLeft, (step.axis as Vec3 | null) ?? null, p.heading), heading: p.heading,
      });
    }
  }
  for (const h of hands.slice(used)) h.hide();
  if (used || seen) scene.invalidate();
}
type Pose = { position: Vec3; quat: number[] };
const PREVIEW = 2600;

function addHand() {
  const h = new Hand();
  h.setTheme(dark());
  group.add(h.group);
  return h;
}
const dark = () => themed("--bg").reduce((a, b) => a + b, 0) < 380;

export function onHandsEvent(e: Event) {
  if (e.type === "project.opened") { wanted = ""; cache.clear(); ready = new Map(); preview = null; useHands.setState({ plan: null }); }
  if (e.type !== "hands.preview") return;
  const { hands: list } = e.data as unknown as { hands: Grasp[] }, scene = getScene();
  if (!scene || !list.length) return;
  handGeometry(); // Antes de contar el tiempo: la primera vez tarda unas décimas.
  preview = { hands: prepare(list), start: performance.now() };
  // Se acerca lo justo para ver la pieza con la mano entera, desde donde ya se miraba.
  const c = scene.camera(), at = new Vector3(...list[0]!.point), dir = new Vector3(...(c.position as Vec3)).sub(new Vector3(...(c.target as Vec3))).normalize();
  void scene.flyTo({ target: at.toArray(), position: at.clone().addScaledVector(dir, 640 * list[0]!.scale).toArray() }, 500);
  const off = scene.onFrame((_, now) => { draw(now); if (!preview) off(); });
}

export function mount(scene: SceneApi) {
  const off = scene.addLayer("hands", group), theme = () => { const d = dark(); hands.forEach((h) => h.setTheme(d)); scene.invalidate(); };
  const offSteps = stepProgress.subscribe((p, old) => {
    if (p.active && !old.active) warm();
    if (p.active && (p.step !== old.step || !old.active)) void load();
    draw();
  });
  const offStore = useStore.subscribe((s, old) => {
    if (s.document !== old.document || shown(s) !== shown(old)) { void load(); draw(); }
    if (s.ui.theme !== old.ui.theme) requestAnimationFrame(() => requestAnimationFrame(theme));
  });
  const scheme = matchMedia("(prefers-color-scheme: dark)"), later = () => requestAnimationFrame(theme);
  scheme.addEventListener("change", later);
  if (stepProgress.getState().active) { warm(); void load(); }
  return () => {
    off(); offSteps(); offStore();
    scheme.removeEventListener("change", later);
    hands.forEach((h) => h.dispose());
    hands = [];
    group.clear();
  };
}

/** La malla se genera en un hueco libre al entrar en el banco, no en medio de la animación. */
const warm = () => { if (shown(useStore.getState())) (globalThis.requestIdleCallback ?? ((f: () => void) => setTimeout(f, 50)))(() => handGeometry()); };
