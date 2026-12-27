/** Carga un .glb nuestro. Los empaquetados hasta diciembre de 2026 traen mal los límites de cada malla: Three.js las tomaba por un punto y las escondía al acercarse. Aquí se miden. */
import type { Mesh } from "three";
import { type GLTF, GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

export async function loadGltf(url: string): Promise<GLTF> {
  const gltf = await new GLTFLoader().loadAsync(url);
  gltf.scene.traverse((o) => {
    const g = (o as Mesh).geometry;
    if (g?.attributes.position?.normalized) { g.computeBoundingBox(); g.computeBoundingSphere(); }
  });
  return gltf;
}
