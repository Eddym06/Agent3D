import { Box3, DirectionalLight, HemisphereLight, OrthographicCamera, Scene, Vector3, WebGLRenderer } from "three";
import { gardener } from "./gardener";
import { gardenObject } from "./objects";
import { pet } from "./pets";

const cache = new Map<string, string>();

/** Vistas del mismo modelo, en luz neutra. El contexto y el esqueleto sólo viven al abrir por primera vez. */
export async function previews(keys: string[]) {
  if (keys.every((k) => cache.has(k))) return cache;
  const renderer = new WebGLRenderer({ alpha: true, antialias: true });
  renderer.setSize(184, 130, false);
  const stage = new Scene(), light = new DirectionalLight(0xfff0dc, 3.3), camera = new OrthographicCamera(-1, 1, 1, -1, 1, 10000);
  light.position.set(2, -3, 5);
  stage.add(light, new HemisphereLight(0xfffcf5, 0xc5baaa, 1.92));
  camera.up.set(0, 0, 1);
  try {
    for (const id of keys) {
      if (cache.has(id)) continue;
      await new Promise((done) => requestAnimationFrame(done));
      const trash: { dispose(): void }[] = [], prop = gardenObject(id);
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
      } finally {
        stage.remove(obj);
        if (prop) { prop.geometry.dispose(); prop.material.dispose(); }
        trash.forEach((x) => x.dispose());
      }
    }
  } finally {
    renderer.dispose();
    renderer.forceContextLoss();
  }
  return cache;
}
