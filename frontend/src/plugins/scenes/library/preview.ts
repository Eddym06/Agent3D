import { Box3, DirectionalLight, HemisphereLight, OrthographicCamera, Scene, Vector3, WebGLRenderer } from "three";
import { single } from ".";
import { gardener } from "./actors/gardener";
import { pet } from "./actors/pets";

const cache = new Map<string, string>();

/** Miniaturas del catálogo: vistas del mismo modelo, en luz neutra. El contexto y el esqueleto sólo viven al abrir por primera vez. */
export async function previews(entries: { model: string; actor: boolean }[], each?: (done: Map<string, string>) => void) {
  if (entries.every((e) => cache.has(e.model))) return cache;
  const renderer = new WebGLRenderer({ alpha: true, antialias: true });
  renderer.setSize(184, 130, false);
  const stage = new Scene(), light = new DirectionalLight(0xfff0dc, 3.3), camera = new OrthographicCamera(-1, 1, 1, -1, 1, 10000);
  light.position.set(2, -3, 5);
  stage.add(light, new HemisphereLight(0xfffcf5, 0xc5baaa, 1.92));
  camera.up.set(0, 0, 1);
  try {
    for (const { model: id, actor } of entries) {
      if (cache.has(id)) continue;
      await new Promise((done) => requestAnimationFrame(done));
      const trash: { dispose(): void }[] = [], prop = actor ? null : await single(id);
      const obj = prop ?? (id === "gardener" ? gardener(trash) : pet(id === "dog", trash)).group;
      try {
        stage.add(obj);
        const box = new Box3().setFromObject(obj), center = box.getCenter(new Vector3()), span = box.getSize(new Vector3());
        const r = Math.max(Math.hypot(span.x, span.y) * 0.43, (span.z + span.y * 0.32) * 0.57);
        camera.left = -1.41 * r;
        camera.right = 1.41 * r;
        camera.bottom = -r;
        camera.top = r;
        const heading = id === "bench" || id === "chair" ? 0.27 : id === "dog" || id === "cat" ? 0.83 : 0.45;
        camera.position.copy(center).add(new Vector3(heading, -1, id === "gardener" ? 0.15 : 0.52).normalize().multiplyScalar(3000));
        camera.lookAt(center);
        camera.updateProjectionMatrix();
        renderer.render(stage, camera);
        cache.set(id, renderer.domElement.toDataURL("image/webp", 0.87));
        each?.(new Map(cache));
      } finally {
        stage.remove(obj);
        trash.forEach((x) => x.dispose());
      }
    }
  } finally {
    renderer.dispose();
    renderer.forceContextLoss();
  }
  return cache;
}
