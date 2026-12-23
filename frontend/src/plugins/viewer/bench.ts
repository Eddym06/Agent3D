/** Medida real de fluidez: orbita una vuelta y cronometra fotogramas, CPU y GPU. Solo en desarrollo. */
import { Vector3 } from "three";
import { num, t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { mounted } from "./state";

export interface BenchResult {
  gpuName: string; fps: number; p95: number; cpu: number; gpu: number | null; triangles: number; calls: number; parts: number; pixels: [number, number]; pick: number;
}

const median = (a: number[]) => a.toSorted((x, y) => x - y)[a.length >> 1] ?? 0;

export async function measure(seconds = 5, moving = false): Promise<BenchResult | null> {
  const stage = mounted.stage;
  if (!stage || document.hidden) return null;
  const { renderer } = stage.three;
  const gl = renderer.getContext() as WebGL2RenderingContext;
  const info = gl.getExtension("WEBGL_debug_renderer_info");
  const timer = gl.getExtension("EXT_disjoint_timer_query_webgl2");
  const start = stage.camera();
  const away = new Vector3(...start.position).sub(new Vector3(...start.target));
  const gaps: number[] = [], cpu: number[] = [], gpu: number[] = [], queries: WebGLQuery[] = [];
  const render = renderer.render.bind(renderer);
  let spent = 0, calls = 0, triangles = 0;
  // Se suman todas las pasadas del fotograma: escena, sombras y contornos.
  renderer.info.autoReset = false;
  renderer.render = (...a) => { const t0 = performance.now(); render(...a); spent += performance.now() - t0; };
  let last = 0, elapsed = 0, open = false;
  await new Promise<void>((resolve) => {
    const step = (now: number) => {
      if (open) { gl.endQuery(timer.TIME_ELAPSED_EXT); open = false; }
      if (last) { gaps.push(now - last); cpu.push(spent); elapsed += now - last; calls = renderer.info.render.calls; triangles = renderer.info.render.triangles; }
      last = now; spent = 0;
      renderer.info.reset();
      if (elapsed > seconds * 1000) { resolve(); return; }
      if (timer && queries.length < 400) { const q = gl.createQuery()!; gl.beginQuery(timer.TIME_ELAPSED_EXT, q); queries.push(q); open = true; }
      const angle = (elapsed / (seconds * 1000)) * Math.PI * 2;
      const p = away.clone().applyAxisAngle(new Vector3(0, 0, 1), angle).add(new Vector3(...start.target));
      void stage.flyTo({ ...start, position: p.toArray() }, 0);
      if (moving) for (const id of stage.partIds()) {
        const pose = useStore.getState().document!.parts[id]!.pose;
        stage.setTransientPose(id, { ...pose, position: [pose.position[0], pose.position[1], pose.position[2] + Math.sin(angle * 4) * 3] });
      }
      requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  });
  delete (renderer as { render?: unknown }).render;
  renderer.render = render;
  renderer.info.autoReset = true;
  stage.clearTransientPoses();
  await stage.flyTo(start, 0);
  await new Promise((r) => setTimeout(r, 300));
  for (const q of queries) if (gl.getQueryParameter(q, gl.QUERY_RESULT_AVAILABLE)) { gpu.push(gl.getQueryParameter(q, gl.QUERY_RESULT) / 1e6); gl.deleteQuery(q); }
  const box = renderer.domElement.getBoundingClientRect();
  const t0 = performance.now();
  for (let i = 0; i < 100; i++) stage.pick(box.left + box.width * (0.2 + 0.006 * i), box.top + box.height * (0.3 + 0.004 * i));
  const pick = (performance.now() - t0) / 100;
  const result: BenchResult = {
    gpuName: info ? String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)) : "?", fps: 1000 / (gaps.reduce((a, b) => a + b, 0) / gaps.length),
    p95: gaps.toSorted((a, b) => a - b)[Math.floor(gaps.length * 0.95)] ?? 0, cpu: median(cpu), gpu: gpu.length ? median(gpu) : null,
    triangles, calls, parts: stage.partIds().length, pixels: [renderer.domElement.width, renderer.domElement.height], pick,
  };
  console.info("Agent3D: medida del visor", JSON.stringify(result));
  useStore.getState().toast({ kind: "info", message: t("viewer.benchDone", { fps: num(result.fps, 0) }),
    hint: t("viewer.benchHint", { gpu: result.gpu === null ? "?" : num(result.gpu, 1), cpu: num(result.cpu, 1), tris: num(triangles, 0), calls }) });
  return result;
}
