/** La biblioteca en pantalla: descarga lo que pide un lugar, una sola vez, y lo da listo para colocar. Un objeto nuevo es un .glb en `models/` y su ficha en el servidor. */
import {
  type BufferAttribute, BufferGeometry, Color, EquirectangularReflectionMapping, Float32BufferAttribute, LinearSRGBColorSpace, Mesh, MeshStandardMaterial, RepeatWrapping, SRGBColorSpace,
  type Texture, TextureLoader, Vector2, Vector3,
} from "three";
import { loadGltf } from "../../../core/gltf";
import { HDRLoader } from "three/addons/loaders/HDRLoader.js";
import { made } from "./made";
import { paintSky } from "./sky";
import type { Cards, MaterialCard, ModelCard, SkyCard } from "./types";

const urls = (found: Record<string, unknown>) => new Map(Object.entries(found).map(([path, url]) => [path.replace(/^.*\/|\.\w+$/g, ""), url as string]));
const modelUrls = urls(import.meta.glob("./models/*.glb", { query: "?url", import: "default", eager: true }));
const imageUrls = urls(import.meta.glob("./materials/*.webp", { query: "?url", import: "default", eager: true }));
const skyUrls = urls(import.meta.glob("./skies/*.hdr", { query: "?url", import: "default", eager: true }));

/** Una descarga por archivo mientras viva la ventana. Si falla, se puede volver a intentar. */
const cache = new Map<string, Promise<unknown>>();
function once<T>(key: string, make: () => Promise<T>): Promise<T> {
  let p = cache.get(key) as Promise<T> | undefined;
  if (!p) {
    p = make();
    cache.set(key, p);
    p.catch(() => cache.delete(key));
  }
  return p;
}
const address = (from: Map<string, string>, name: string) => {
  const url = from.get(name);
  if (!url) throw new Error(`Falta el archivo «${name}» en la biblioteca.`);
  return url;
};

const texture = (name: string, color: boolean) => once(`t:${name}`, async () => {
  const t = await new TextureLoader().loadAsync(address(imageUrls, name));
  t.wrapS = t.wrapT = RepeatWrapping;
  t.anisotropy = 8;
  t.colorSpace = color ? SRGBColorSpace : LinearSRGBColorSpace;
  return t;
});

async function material(m: MaterialCard): Promise<MeshStandardMaterial> {
  const [map, normalMap, rough, arm] = await Promise.all([m.color ? texture(m.color, true) : null, m.normal ? texture(m.normal, false) : null, m.rough ? texture(m.rough, false) : null, m.arm ? texture(m.arm, false) : null]);
  return new MeshStandardMaterial({ map, normalMap, normalScale: new Vector2(m.relief ?? 1, m.relief ?? 1), roughnessMap: rough ?? arm, aoMap: arm, metalnessMap: m.metal ? arm : null, metalness: m.metal ? 1 : 0, roughness: m.roughness ?? 1, color: m.tint ?? "#ffffff", vertexColors: m.wood ?? false });
}

/** Una sola malla en mm y coma flotante, con un grupo por material: así el puntero, las manos y la sombra trabajan todos en las mismas unidades. */
const model = (id: string) => once(`m:${id}`, async () => {
  const drawn = modelUrls.has(id) ? null : made(id);
  if (drawn) return drawn;
  const { scene } = await loadGltf(address(modelUrls, id));
  scene.updateMatrixWorld(true);
  const pieces: Mesh[] = [];
  scene.traverse((o) => { if (o instanceof Mesh) pieces.push(o); });
  const total = pieces.reduce((n, p) => n + p.geometry.getAttribute("position").count, 0), painted = pieces.some((p) => p.geometry.hasAttribute("color"));
  const at = new Float32Array(total * 3), dir = new Float32Array(total * 3), uv = new Float32Array(total * 2), paint = new Float32Array(painted ? total * 3 : 0).fill(1), index: number[] = [], out = new BufferGeometry(), v = new Vector3(), c = new Color();
  let start = 0;
  const materials = pieces.map((piece, n) => {
    const g = piece.geometry as BufferGeometry, [q, d, t, k] = (["position", "normal", "uv", "color"] as const).map((x) => g.getAttribute(x) as BufferAttribute | undefined), from = index.length;
    for (let i = 0; i < q!.count; i++) {
      v.fromBufferAttribute(q!, i).applyMatrix4(piece.matrixWorld).toArray(at, (start + i) * 3);
      v.fromBufferAttribute(d!, i).normalize().toArray(dir, (start + i) * 3);
      if (t) uv.set([t.getX(i), t.getY(i)], (start + i) * 2);
      if (k) c.fromBufferAttribute(k, i).toArray(paint, (start + i) * 3);
    }
    for (let i = 0; i < g.index!.count; i++) index.push(start + g.index!.getX(i));
    out.addGroup(from, index.length - from, n);
    start += q!.count;
    const m = piece.material as MeshStandardMaterial;
    if (m.map) m.map.anisotropy = 4;
    return m;
  });
  out.setAttribute("position", new Float32BufferAttribute(at, 3));
  out.setAttribute("normal", new Float32BufferAttribute(dir, 3));
  out.setAttribute("uv", new Float32BufferAttribute(uv, 2));
  if (painted) out.setAttribute("color", new Float32BufferAttribute(paint, 3));
  out.setIndex(index);
  for (const piece of pieces) piece.geometry.dispose();
  if (materials.length === 1) out.clearGroups();
  return new Mesh(out, materials.length === 1 ? materials[0]! : materials);
});

const sky = (id: string, card: SkyCard) => once(`s:${id}`, async (): Promise<Texture> => {
  const map: Texture = card.file ? await new HDRLoader().loadAsync(address(skyUrls, card.file)) : paintSky(card.colors ?? [], card.cloud);
  map.mapping = EquirectangularReflectionMapping;
  return map;
});

export interface Library {
  /** Copia ligera: comparte forma y material con las demás. */ model(id: string): Mesh | null;
  material(id: string): MeshStandardMaterial;
  card(id: string): ModelCard | undefined;
  tile(id: string): number;
  sky(id: string): Texture;
}

/** Trae los modelos de `cards`, los materiales y los cielos que se nombran. */
export async function fetchLibrary(cards: Cards, materials: string[], skies: string[]): Promise<Library> {
  const all = async <T>(ids: Iterable<string>, get: (id: string) => Promise<T>) => new Map(await Promise.all([...new Set(ids)].map(async (id) => [id, await get(id)] as const)));
  const [models, surfaces, heavens] = await Promise.all([
    all(Object.values(cards.models).filter((m) => m.source !== "actor").map((m) => m.id), model),
    all(materials, (id) => once(`x:${id}`, () => material(cards.materials[id] ?? {}))),
    all(skies, (id) => sky(id, cards.skies[id]!)),
  ]);
  return {
    model(id) { const m = models.get(id); return m ? new Mesh(m.geometry, m.material) : null; },
    material: (id) => surfaces.get(id)!, card: (id) => cards.models[id], tile: (id) => cards.materials[id]?.tile ?? 1000, sky: (id) => heavens.get(id)!,
  };
}

/** Un modelo suelto, para las miniaturas del catálogo. */
export const single = async (id: string) => { const m = await model(id); return new Mesh(m.geometry, m.material); };
