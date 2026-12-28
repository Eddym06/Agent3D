/** En el banco Armar, la herramienta de cada paso trabaja sola sobre su pieza. Con las manos encendidas la lleva una mano: la del gesto grabado o una automática. */
import { Group, Matrix4, Vector3 } from "three";
import { create } from "zustand";
import { run } from "../../core/api";
import type { Step } from "../../core/contract.gen";
import { DUR, reducedMotion } from "../../core/motion";
import type { SceneApi, Vec3 } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { Hand } from "../hands/hand";
import { carried } from "../hands/motion";
import { shown } from "../hands/state";
import { themed } from "../motion/theme";
import { stepProgress } from "../steps/progress";
import { toolAt, type Work, workFor } from "../steps/pace";
import { autoTool, keyFor } from "../steps/tool";
import { useSteps } from "../steps/state";
import { helperWorld, sized, toolWorld } from "./alone";
import { autoMotion } from "./auto";
import { clearView } from "./clear";
import { type Motion, perform, prepareFile, type Target } from "./play";
import { handleOf, useStudio } from "./studio";
import { buildTool, fade, type ToolModel } from "./tools";
import type { GestureFile, Side, Tool } from "./types";

export interface Assigned { gesture: string; yaw?: number; repeats?: number | null }
export interface Used { steps: Record<string, Assigned>; library: Record<string, GestureFile> }
export const usedIn = (d: Doc | null) => (d?.ext?.gestures as Used | undefined) ?? null;

/** Lo que se sujeta por el otro lado mientras se aprieta. */
interface Held extends Target { part: string; tool: string; metric: string | null }
interface Plan { scale: number; targets: Record<string, Target & { head_mm?: number; hold?: Held }>; warnings: string[] }
export const useStage = create<{ warnings: string[] }>(() => ({ warnings: [] }));

interface Ready { motion: Motion; work: Work; scale: number; tool: ToolModel | null; memo: object; plan: Plan; helpers: Map<string, { tool: ToolModel; memo: object }> }
let ready: Ready | null = null, wanted = "";

const doc = () => useStore.getState().document as Doc | null;
const group = new Group(), hands: Record<Side, Hand> = { right: new Hand(), left: new Hand() };
group.add(hands.right.group, hands.left.group);

function drop() {
  for (const x of [ready?.tool, ...[...(ready?.helpers.values() ?? [])].map((h) => h.tool)]) if (x) { group.remove(x.group); x.dispose(); }
  ready = null;
}
export function forget() { drop(); wanted = ""; useStage.setState({ warnings: [] }); }

/** El encuadre del paso solo cuenta las piezas: se abre lo justo para que entren también la herramienta y la mano. */
function widen(scene: SceneApi) {
  const p = stepProgress.getState(), own = ready, target = own && Object.values(own.plan.targets)[0];
  if (!own || !target || !p.active || !useSteps.getState().follow) return;
  // Sola, basta con ver la punta y parte del mango; con mano, tiene que caber el antebrazo.
  const reach = shown(useStore.getState()) ? (own.motion.tool.length_mm + 120) * own.plan.scale : Math.min(own.motion.tool.length_mm, own.work === "melt" ? 65 : 130), now = scene.camera(), half = ((now.fov ?? 35) * Math.PI) / 360;
  const point = new Vector3(...target.point), arm = new Vector3(...target.axis).add(new Vector3(...target.side).multiplyScalar(0.6)).normalize();
  const center = point.clone().addScaledVector(arm, reach * 0.4), from = new Vector3(...(now.position as Vec3)).sub(new Vector3(...(now.target as Vec3)));
  // Si algo se sujeta por detrás, se mira de canto: así se ven las dos llaves.
  if (Object.values(own.plan.targets).some((x) => x.hold)) { const z = new Vector3(...target.axis).normalize(), far = from.length(); from.addScaledVector(z, -0.92 * from.dot(z)).setLength(far); }
  const near = (reach * 0.75) / Math.sin(half), distance = Math.min(Math.max(near, from.length()), shown(useStore.getState()) ? Infinity : near * 1.35), d = doc()!;
  // Lo que falta por montar no tapa: solo cuentan las piezas que ya están.
  const list = d.steps as Step[], later = new Set(list.slice(p.index).flatMap((x) => x.parts));
  for (const x of list.slice(0, p.index)) for (const id of x.parts) later.delete(id);
  for (const id of p.parts) later.add(id);
  const solids = Object.keys(d.parts).filter((id) => !later.has(id)).flatMap((id) => scene.partObject(id)?.children[0] ?? []);
  const look = shown(useStore.getState()) ? from.normalize() : clearView(from.normalize(), point, new Vector3(...target.axis).normalize(), solids, 260);
  void scene.flyTo({ target: center.toArray(), position: center.addScaledVector(look, distance).toArray() }, DUR.camera);
}

async function tools(): Promise<Tool[]> {
  if (!useStudio.getState().tools.length) {
    const r = await run<{ tools: Tool[] }>("gestures.tools", {}, { quiet: true });
    if (r) useStudio.setState({ tools: r.tools });
  }
  return useStudio.getState().tools;
}

/** Prepara el movimiento del paso actual cuando cambia el paso, la asignación o las piezas. */
async function load(scene: SceneApi) {
  const p = stepProgress.getState(), d = doc(), used = usedIn(d), own = p.step ? used?.steps[p.step] : undefined;
  const file = own && used!.library[own.gesture], step = d?.steps.find((x) => x.id === p.step) as Step | undefined;
  // Sin gesto grabado, un paso que atornilla lleva su destornillador o su llave.
  const auto = own ? null : autoTool(step, (step?.parts ?? []).map((id) => d?.parts[id]?.name ?? ""));
  if (!p.active || !d || !step || !(file || auto)) { if (wanted) { forget(); scene.invalidate(); } return; }
  const key = JSON.stringify([d.id, step, shown(useStore.getState()), own ?? auto, file?.takes[0]?.id, file?.fit, Object.values(d.parts).map((x) => x.home)]);
  if (key === wanted) return;
  forget();
  wanted = key;
  const [list, plan] = await Promise.all([tools(), run<Plan>("gestures.plan", { step: step.id, ...(auto && { tool: auto.id }) }, { quiet: true })]);
  const spec = list.find((x) => x.id === (file?.tool ?? auto!.id)), size = file ? file.tool_size ?? null : auto!.size, handle = handleOf(spec, size);
  if (key !== wanted || !spec || !plan || (!file && !handle)) return;
  const fine = shown(useStore.getState()) ? { size, scale: 1 } : sized(spec.id, size, Object.values(plan.targets)[0]?.head_mm), model = buildTool(spec, fine.size);
  if (model) group.add(model.group);
  const work = workFor(spec.id, step, step.parts.map((id) => d.parts[id]?.name ?? "")), helpers: Ready["helpers"] = new Map();
  const extra = (key: string, id: string, size: string | null) => { const s = list.find((x) => x.id === id), tool = !helpers.has(key) && s && buildTool(s, size); if (tool) { helpers.set(key, { tool, memo: {} }); group.add(tool.group); tool.group.visible = false; } };
  if (!shown(useStore.getState()) && auto) {
    for (const x of Object.values(plan.targets)) if (x.hold) extra(x.hold.part, x.hold.tool, keyFor(d.parts[x.hold.part]?.name, x.hold.tool === "combination_wrench" ? 4 : undefined));
    // Desde arriba el inserto se posa solo en su agujero; de lado o desde abajo se caería y lo lleva una pinza.
    if (work === "melt" && Object.values(plan.targets).some((x) => sideways(x))) extra("tweeze", "tweezers", null);
  }
  ready = { motion: file ? prepareFile(file, spec, handle) : autoMotion(spec, handle!), tool: model, work, scale: fine.scale, memo: {}, plan, helpers };
  useStage.setState({ warnings: plan.warnings });
  draw(scene);
  widen(scene);
}

const sideways = (t: Target) => new Vector3(...t.axis).normalize().z < 0.7;

function draw(scene: SceneApi) {
  const p = stepProgress.getState(), d = doc(), seen = group.children.some((x) => x.visible);
  hands.right.hide(); hands.left.hide();
  if (ready?.tool) ready.tool.group.visible = false;
  ready?.helpers.forEach((h) => { h.tool.group.visible = false; });
  const step = d?.steps.find((x) => x.id === p.step) as Step | undefined, own = p.step ? usedIn(d)?.steps[p.step] : undefined;
  // Si las piezas del paso se mueven a la vez, la mano acompaña a la primera.
  const x = p.moving.find((m) => m.time > 0 && m.time < 1), geo = x && d?.geometries[d.parts[x.part]?.geometry ?? ""], target = x && ready?.plan.targets[x.part];
  if (ready && p.active && d && step && x && geo && target) {
    const { turns } = p, spun = turns ? -(turns * 360 - x.turnLeft) : 0;
    const carry = carried(x.pose as { position: Vec3; quat: number[] }, x.home as { position: Vec3; quat: number[] }, geo.center_of_mass as Vec3, x.turnLeft, (step.axis as Vec3 | null) ?? null, p.heading);
    if (!shown(useStore.getState())) {
      const m = toolAt(ready.work, x.time);
      if (ready.tool && m) {
        fade(ready.tool, m.opacity, ready.memo);
        ready.tool.group.matrix.copy(toolWorld(ready.work, target, m, ready.tool.handle, carry, ready.scale));
        ready.tool.group.matrixWorldNeedsUpdate = true;
        ready.tool.set({ spin: (spun * Math.PI) / 180, open: Math.min(target.head_mm ?? 6, 14) + 8 * m.open });
      }
      const kind = target.hold ? "hold" : ready.work === "melt" && sideways(target) ? "tweeze" : null, helper = kind && ready.helpers.get(kind === "hold" ? target.hold!.part : kind);
      // Lo que se sujeta está quieto; el inserto se mueve con su pinza.
      const now = helper && helperWorld(kind!, kind === "hold" ? target.hold! : target, x.time, kind === "hold" ? new Matrix4() : carry);
      if (helper && now) {
        fade(helper.tool, now.opacity, helper.memo);
        helper.tool.group.matrix.copy(now.world);
        helper.tool.group.matrixWorldNeedsUpdate = true;
        helper.tool.set({ open: (target.head_mm ?? 4) + 5 * now.open });
      }
      scene.invalidate();
      return;
    }
    const at = perform(ready.motion, target, {
      phase: x.phase, turns, seconds: step.duration ?? 1.2, spun,
      carry,
      repeats: own?.repeats, yaw: own?.yaw ?? 0, scale: ready.plan.scale, still: reducedMotion(),
    });
    for (const h of at.hands) hands[h.side].set(h.posture, h.world, h.opacity);
    if (ready.tool && at.tool) {
      fade(ready.tool, at.tool.opacity, ready.memo);
      ready.tool.group.matrix.copy(at.tool.world);
      ready.tool.group.matrixWorldNeedsUpdate = true;
      ready.tool.set({ spin: at.tool.spin, open: at.tool.open });
    }
  }
  if (seen || group.children.some((c) => c.visible)) scene.invalidate();
}

export function mount(scene: SceneApi) {
  const off = scene.addLayer("gestures", group);
  const theme = () => { const dark = themed("--bg").reduce((a, b) => a + b, 0) < 380; Object.values(hands).forEach((h) => h.setTheme(dark)); scene.invalidate(); };
  theme();
  const update = () => { void load(scene); draw(scene); };
  const offSteps = stepProgress.subscribe((p, old) => {
    update();
    // Cambiar de paso o volver a reproducir reencuadra las piezas: la mano se vuelve a meter en el cuadro después.
    if (p.step !== old.step || (p.playing && !old.playing)) requestAnimationFrame(() => widen(scene));
  });
  const offStore = useStore.subscribe((s, old) => {
    if (s.document !== old.document || shown(s) !== shown(old)) update();
    if (s.ui.theme !== old.ui.theme) requestAnimationFrame(() => requestAnimationFrame(theme));
  });
  const scheme = matchMedia("(prefers-color-scheme: dark)"), later = () => requestAnimationFrame(theme);
  scheme.addEventListener("change", later);
  update();
  return () => { off(); offSteps(); offStore(); scheme.removeEventListener("change", later); forget(); };
}
