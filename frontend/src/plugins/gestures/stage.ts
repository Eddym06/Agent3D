/** En el banco Armar, los pasos con un gesto asignado enseñan la mano grabada con su herramienta en lugar de la automática. */
import { Group } from "three";
import { create } from "zustand";
import { run } from "../../core/api";
import type { Step } from "../../core/contract.gen";
import { reducedMotion } from "../../core/motion";
import type { SceneApi, Vec3 } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { Hand } from "../hands/hand";
import { carried } from "../hands/motion";
import { shown } from "../hands/state";
import { themed } from "../motion/theme";
import { stepProgress } from "../steps/progress";
import { type Motion, perform, prepareFile, type Target } from "./play";
import { handleOf, useStudio } from "./studio";
import { buildTool, fade, type ToolModel } from "./tools";
import type { GestureFile, Side, Tool } from "./types";

export interface Assigned { gesture: string; yaw?: number; repeats?: number | null }
export interface Used { steps: Record<string, Assigned>; library: Record<string, GestureFile> }
export const usedIn = (d: Doc | null) => (d?.ext?.gestures as Used | undefined) ?? null;

interface Plan { scale: number; targets: Record<string, Target>; warnings: string[] }
export const useStage = create<{ warnings: string[] }>(() => ({ warnings: [] }));

interface Ready { motion: Motion; tool: ToolModel | null; memo: object; plan: Plan }
let ready: Ready | null = null, wanted = "";

const doc = () => useStore.getState().document as Doc | null;
const group = new Group(), hands: Record<Side, Hand> = { right: new Hand(), left: new Hand() };
group.add(hands.right.group, hands.left.group);

function drop() {
  if (ready?.tool) { group.remove(ready.tool.group); ready.tool.dispose(); }
  ready = null;
}
export function forget() { drop(); wanted = ""; useStage.setState({ warnings: [] }); }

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
  const file = own && used!.library[own.gesture], step = d?.steps.find((x) => x.id === p.step);
  if (!p.active || !d || !own || !file || !step) { if (wanted) { forget(); scene.invalidate(); } return; }
  const key = JSON.stringify([d.id, step, own, file.takes[0]?.id, file.fit, Object.values(d.parts).map((x) => x.home)]);
  if (key === wanted) return;
  forget();
  wanted = key;
  const [list, plan] = await Promise.all([tools(), run<Plan>("gestures.plan", { step: step.id }, { quiet: true })]);
  const spec = list.find((x) => x.id === file.tool);
  if (key !== wanted || !spec || !plan) return;
  const model = buildTool(spec, file.tool_size ?? null);
  if (model) group.add(model.group);
  ready = { motion: prepareFile(file, spec, handleOf(spec, file.tool_size ?? null)), tool: model, memo: {}, plan };
  useStage.setState({ warnings: plan.warnings });
  draw(scene);
}

function draw(scene: SceneApi) {
  const p = stepProgress.getState(), d = doc(), seen = group.children.some((x) => x.visible);
  hands.right.hide(); hands.left.hide();
  if (ready?.tool) ready.tool.group.visible = false;
  const step = d?.steps.find((x) => x.id === p.step) as Step | undefined, own = p.step ? usedIn(d)?.steps[p.step] : undefined;
  // Si las piezas del paso se mueven a la vez, la mano acompaña a la primera.
  const x = p.moving.find((m) => m.phase > 0 && m.phase < 1), geo = x && d?.geometries[d.parts[x.part]?.geometry ?? ""], target = x && ready?.plan.targets[x.part];
  if (ready && p.active && d && step && own && x && geo && target && shown(useStore.getState())) {
    const turns = step.turns ?? 0;
    const at = perform(ready.motion, target, {
      phase: x.phase, turns, seconds: step.duration ?? 1.2, spun: turns ? -(turns * 360 - x.turnLeft) : 0,
      carry: carried(x.pose as { position: Vec3; quat: number[] }, x.home as { position: Vec3; quat: number[] }, geo.center_of_mass as Vec3, x.turnLeft, (step.axis as Vec3 | null) ?? null, p.heading),
      repeats: own.repeats, yaw: own.yaw ?? 0, scale: ready.plan.scale, still: reducedMotion(),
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
  const offSteps = stepProgress.subscribe(update);
  const offStore = useStore.subscribe((s, old) => {
    if (s.document !== old.document || shown(s) !== shown(old)) update();
    if (s.ui.theme !== old.ui.theme) requestAnimationFrame(() => requestAnimationFrame(theme));
  });
  const scheme = matchMedia("(prefers-color-scheme: dark)"), later = () => requestAnimationFrame(theme);
  scheme.addEventListener("change", later);
  update();
  return () => { off(); offSteps(); offStore(); scheme.removeEventListener("change", later); forget(); };
}
