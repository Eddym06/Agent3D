/** La persona ve siempre lo que hace la IA: su pantalla va al banco donde trabaja y encuadra lo que toca. Se puede dejar de seguir. */
import { Vector3 } from "three";
import { run } from "../../core/api";
import { DUR } from "../../core/motion";
import { getScene, type Vec3 } from "../../core/scene";
import { useStore } from "../../core/store";
import { closeGuide, openGuide, useGuide } from "../guide/state";
import type { Intent } from "./state";

const KEY = "agent3d.follow";
export const loadFollow = () => { try { return localStorage.getItem(KEY) !== "off"; } catch { return true; } };
export const saveFollow = (on: boolean) => { try { localStorage.setItem(KEY, on ? "on" : "off"); } catch { /* Dura lo que la ventana. */ } };

const BENCH: Record<string, string> = {
  parts: "assemble", forge: "assemble", cables: "assemble", groups: "assemble", import: "assemble", measure: "assemble", steps: "steps", hands: "steps", gestures: "steps", guide: "steps",
  making: "making", print: "produce", fits: "produce", cnc: "produce", fea: "strength", electronics: "electronics", firmware: "electronics", joints: "motion", motion: "motion", verify: "review", checks: "review",
};
/** Consultas que son trabajo de verdad y tienen algo que enseñar; las demás solo leen. */
const WORK = new Set(["steps.verify", "print.check", "print.slice", "print.simulate", "print.explore", "fea.solve", "verify.run", "parts.check_collisions", "cables.check"]);

/** Banco donde se ve esa orden; null si no se ve en ninguno. */
export function benchFor(command: string, kind: string): string | null {
  if (kind === "query" && !WORK.has(command)) return null;
  if (command.startsWith("motion.live")) return null; // Lo encendido se ve donde se encendió.
  return BENCH[command.split(".")[0]!] ?? null;
}

let last = "";
export function followIntent(x: Intent) {
  if (x.command.startsWith("view.") && useGuide.getState().open) closeGuide(); // Enseña algo del modelo: la guía abierta lo taparía.
  const bench = benchFor(x.command, x.kind);
  if (!bench) return;
  const store = useStore.getState(), guide = x.command.startsWith("guide.");
  if (store.session?.mode !== bench) { store.patchSession({ mode: bench }); void run("view.set", { mode: bench }, { quiet: true }); }
  if (guide !== useGuide.getState().open) { if (guide) openGuide(); else closeGuide(); }
  const key = x.targets.join();
  if (bench !== "assemble" || !x.targets.length || key === last) return;
  last = key;
  frame(x.targets);
}

/** Se acerca a unas piezas desde donde ya se miraba, sin pegarse a un tornillo. */
export function frame(ids: string[]) {
  const scene = getScene();
  if (!scene) return;
  const points = ids.slice(0, 40).map((p) => scene.anchor(p)).filter((p): p is Vec3 => !!p).map((p) => new Vector3(...p));
  if (!points.length) return;
  const center = points.reduce((a, p) => a.add(p), new Vector3()).divideScalar(points.length), whole = scene.worldBox().getSize(new Vector3()).length();
  const reach = Math.max(...points.map((p) => p.distanceTo(center)), whole * 0.24), now = scene.camera(), dir = new Vector3(...(now.position as Vec3)).sub(new Vector3(...(now.target as Vec3))).normalize();
  void scene.flyTo({ target: center.toArray(), position: center.clone().addScaledVector(dir, reach / Math.sin(((now.fov ?? 35) * Math.PI) / 360)).toArray() }, DUR.camera);
}
