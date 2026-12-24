/** El taller: banco de teca, pared de ladrillo pintado, listones con herramienta y luz de ventana. Los recursos se descargan solo al abrir la demo. */
import {
  ACESFilmicToneMapping, AmbientLight, Box3, type BufferAttribute, BufferGeometry, CylinderGeometry, EquirectangularReflectionMapping, Euler, Float32BufferAttribute, Group, LinearSRGBColorSpace,
  Mesh, MeshStandardMaterial, PlaneGeometry, PMREMGenerator, PointLight, RepeatWrapping, SphereGeometry, SRGBColorSpace, type Texture, TextureLoader, Vector3, type WebGLRenderer,
} from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { HDRLoader } from "three/addons/loaders/HDRLoader.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import type { Studio } from "../../../../viewer/stage";
import paleUrl from "../../assets/clara.webp?url";
import woodUrl from "../../assets/madera.webp?url";
import woodNormalUrl from "../../assets/madera_nor.webp?url";
import woodRoughUrl from "../../assets/madera_rug.webp?url";
import wallUrl from "../../assets/pared.webp?url";
import wallArmUrl from "../../assets/pared_arm.webp?url";
import wallNormalUrl from "../../assets/pared_nor.webp?url";
import modelsUrl from "../../assets/taller.glb?url";
import lightUrl from "../../assets/taller.hdr?url";
import type { DemoData, DemoProp } from "../../types";

export interface Assets { models: Map<string, Mesh>; wood: MeshStandardMaterial; pale: MeshStandardMaterial; wall: MeshStandardMaterial; hdr: Texture }
let loading: Promise<Assets> | null = null;

/** Se descargan una vez y se conservan mientras viva la ventana. */
export function load(): Promise<Assets> {
  loading ??= (async () => {
    const loader = new TextureLoader(), texture = async (url: string, color = false) => {
      const t = await loader.loadAsync(url);
      t.wrapS = t.wrapT = RepeatWrapping;
      t.anisotropy = 8;
      t.colorSpace = color ? SRGBColorSpace : LinearSRGBColorSpace;
      return t;
    };
    const [gltf, hdr, wood, woodNormal, woodRough, pale, wall, wallNormal, wallArm] = await Promise.all([
      new GLTFLoader().loadAsync(modelsUrl), new HDRLoader().loadAsync(lightUrl), texture(woodUrl, true), texture(woodNormalUrl), texture(woodRoughUrl), texture(paleUrl, true),
      texture(wallUrl, true), texture(wallNormalUrl), texture(wallArmUrl),
    ]);
    hdr.mapping = EquirectangularReflectionMapping;
    const models = new Map<string, Mesh>();
    gltf.scene.updateMatrixWorld(true);
    // A milímetros en coma flotante: así el puntero, las manos y la sombra trabajan todos en las mismas unidades.
    const flat = (o: Mesh) => {
      const g = o.geometry, q = g.getAttribute("position"), n = g.getAttribute("normal"), at = new Float32Array(q.count * 3), dir = new Float32Array(q.count * 3), v = new Vector3();
      for (let i = 0; i < q.count; i++) { v.fromBufferAttribute(q as BufferAttribute, i).applyMatrix4(o.matrixWorld).toArray(at, i * 3); v.fromBufferAttribute(n as BufferAttribute, i).normalize().toArray(dir, i * 3); }
      const out = new BufferGeometry();
      out.setAttribute("position", new Float32BufferAttribute(at, 3));
      out.setAttribute("normal", new Float32BufferAttribute(dir, 3));
      out.setAttribute("uv", g.getAttribute("uv"));
      out.setIndex(g.index);
      return out;
    };
    gltf.scene.traverse((o) => {
      if (!(o instanceof Mesh)) return;
      const m = o.material as MeshStandardMaterial;
      if (m.map) m.map.anisotropy = 4;
      models.set((o.parent && o.parent !== gltf.scene ? o.parent.name : o.name).replace(/_\d+$/, ""), new Mesh(flat(o), m));
    });
    return {
      models, hdr,
      wood: new MeshStandardMaterial({ map: wood, normalMap: woodNormal, roughnessMap: woodRough, roughness: 0.92, color: "#c3d3dd", vertexColors: true }),
      pale: new MeshStandardMaterial({ map: pale, normalMap: woodNormal, roughness: 0.74 }),
      wall: new MeshStandardMaterial({ map: wall, normalMap: wallNormal, roughnessMap: wallArm, aoMap: wallArm, color: "#d9b39a" }),
    };
  })();
  loading.catch(() => { loading = null; });
  return loading;
}

const random = (seed: number) => () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };

/** Textura de madera sobre una caja: la veta sigue el lado largo y las testas la enseñan apretada. */
export function grain(g: BufferGeometry, size: Vector3, seed: number, scale = 1 / 520): BufferGeometry {
  const flat = g.index ? g.toNonIndexed() : g, p = flat.getAttribute("position"), n = flat.getAttribute("normal"), uv = new Float32Array(p.count * 2), color = new Float32Array(p.count * 3), next = random(seed);
  const long = size.x >= size.y && size.x >= size.z ? 0 : size.y >= size.z ? 1 : 2, [a, b] = [0, 1, 2].filter((i) => i !== long) as [number, number], u0 = next(), v0 = next(), axis = new Vector3();
  // Las tres esquinas de un triángulo comparten cara: si no, la textura se estira en los cantos redondeados.
  for (let i = 0; i < p.count; i += 3) {
    axis.set(0, 0, 0);
    for (let k = 0; k < 3; k++) axis.add(new Vector3(n.getX(i + k), n.getY(i + k), n.getZ(i + k)));
    const w = [Math.abs(axis.x), Math.abs(axis.y), Math.abs(axis.z)], face = w.indexOf(Math.max(...w));
    for (let k = i; k < i + 3; k++) {
      const at = [p.getX(k), p.getY(k), p.getZ(k)], end = face === long;
      uv[k * 2] = u0 + (end ? at[b]! * scale * 0.22 : at[long]! * scale);
      uv[k * 2 + 1] = v0 + face * 0.37 + (end ? at[a]! * scale * 2.4 : at[face === a ? b : a]! * scale);
      color.fill(end ? 0.72 : 1, k * 3, k * 3 + 3);
    }
  }
  flat.setAttribute("uv", new Float32BufferAttribute(uv, 2));
  flat.setAttribute("color", new Float32BufferAttribute(color, 3));
  return flat;
}

/** Tablones con los cantos matados y cada uno con su trozo de veta. */
export function planks(length: number, depth: number, thick: number): BufferGeometry {
  const next = random(41), rows: BufferGeometry[] = [], wide = 132, count = Math.round(depth / wide), w = depth / count, r = 1.3;
  for (let i = 0; i < count; i++) {
    const y0 = -depth / 2 + i * w + 0.35, y1 = y0 + w - 0.7, at: number[] = [], nor: number[] = [], uv: number[] = [], color: number[] = [], u = next(), v = next(), tone = 0.86 + next() * 0.2, warm = next() * 0.07;
    const quad = (a: [number, number], b: [number, number], n: [number, number]) => {
      for (const [x, [y, z]] of [[-1, a], [1, a], [1, b], [-1, a], [1, b], [-1, b]] as [number, [number, number]][]) {
        at.push((x * length) / 2, y, z); nor.push(0, ...n); uv.push(u + (x * length) / 2000, v + (y - y0 - z) / 1000);
        const k = tone * (z < -r * 0.9 && y > -depth / 2 + 2 ? 0.3 : 1);
        color.push(k, k * (1 - warm * 0.5), k * (1 - warm));
      }
    };
    const s = Math.SQRT1_2;
    quad([y0, -thick], [y0, -r], [-1, 0]); quad([y0, -r], [y0 + r, 0], [-s, s]); quad([y0 + r, 0], [y1 - r, 0], [0, 1]); quad([y1 - r, 0], [y1, -r], [s, s]);
    const g = new BufferGeometry();
    g.setAttribute("position", new Float32BufferAttribute(at, 3)); g.setAttribute("normal", new Float32BufferAttribute(nor, 3));
    g.setAttribute("uv", new Float32BufferAttribute(uv, 2)); g.setAttribute("color", new Float32BufferAttribute(color, 3));
    rows.push(g);
  }
  const all = mergeGeometries(rows);
  rows.forEach((g) => g.dispose());
  return all;
}

const LOOKS: Record<string, () => MeshStandardMaterial> = {
  steel: () => new MeshStandardMaterial({ color: "#c9ccd0", metalness: 1, roughness: 0.16 }),
  brass: () => new MeshStandardMaterial({ color: "#c99a4b", metalness: 1, roughness: 0.28 }),
  rubber: () => new MeshStandardMaterial({ color: "#26282a", roughness: 0.86 }),
  plastic: () => new MeshStandardMaterial({ color: "#8c3b2e", roughness: 0.42 }),
};

export interface Placed { prop: DemoProp; mesh: Mesh }
export interface Workshop { update?(dt: number, target?: Vector3): void; group: Group; props: Map<string, Placed>; still: Mesh[]; /** Calzo bajo el conjunto. */ block: Mesh | null; studio: Omit<Studio, "render" | "outline" | "scale">; dispose(): void }

export function build(a: Assets, d: DemoData, renderer: WebGLRenderer, dark: boolean): Workshop {
  const group = new Group(), trash: { dispose(): void }[] = [], still: Mesh[] = [], z = d.table_z, [cx, cy] = d.center, [long, deep] = d.bench, front = cy - deep * 0.38, back = front + deep;
  const add = (g: BufferGeometry, m: MeshStandardMaterial, x: number, y: number, h: number, shadow = true) => {
    const o = new Mesh(g, m);
    o.position.set(x, y, h);
    o.castShadow = shadow; o.receiveShadow = true;
    trash.push(g);
    group.add(o);
    return o;
  };
  const own = <T extends { dispose(): void }>(x: T) => { trash.push(x); return x; };

  add(planks(long, deep, 46), a.wood, cx, front + deep / 2, z, false);
  // Pared: la baldosa mide 1,8 m.
  const wall = new PlaneGeometry(4200, 2600).rotateX(Math.PI / 2), uv = wall.getAttribute("uv"), wallY = back + 26;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * (4200 / 1500), uv.getY(i) * (2600 / 1500));
  add(wall, a.wall, cx, wallY, z + 700, false);

  // Listones con la herramienta colgada: cada una de su clavija.
  const dowel = own(new MeshStandardMaterial({ color: "#3b2c22", roughness: 0.6 })), rail = own(a.wood.clone());
  rail.color.set("#8f7a68");
  const rails: [number, number][] = [[118, 74], [352, 74], [560, 74]], width = Math.min(long * 0.8, 1500);
  rails.forEach(([h, tall], i) => {
    const size = new Vector3(width, 20, tall);
    add(grain(new RoundedBoxGeometry(size.x, size.y, size.z, 2, 2), size, 90 + i, 1 / 1000), rail, cx + 60, wallY - 11, z + h);
  });
  const place = (name: string, x: number, y: number, h: number, turn: [number, number, number] = [0, 0, 0], scale = 1) => {
    const source = a.models.get(name);
    if (!source) return null;
    const o = new Mesh(source.geometry, source.material);
    o.position.set(x, y, h);
    o.rotation.set(turn[0], turn[1], turn[2], "ZYX");
    o.scale.setScalar(scale);
    o.castShadow = o.receiveShadow = true;
    group.add(o);
    return o;
  };
  const RAD = Math.PI / 180, hang = (name: string, x: number, top: number, turn: [number, number, number], scale = 1, out = 9) => {
    const o = place(name, 0, 0, 0, turn, scale);
    if (!o) return;
    o.updateMatrixWorld(true);
    const b = new Box3().setFromObject(o), c = b.getCenter(new Vector3());
    // Colgada del borde de arriba y casi rozando el listón.
    o.position.set(cx + x - c.x, wallY - 22 - out - b.max.y, z + top - b.max.z);
    const peg = new CylinderGeometry(3.6, 3.6, 34, 14);
    add(peg, dowel, cx + x, wallY - 34, z + top - 4);
  };
  const s = Math.max(long / 1900, 1);
  hang("saw", 430 * s, 372, [0, 0, 90 * RAD], 1, 6);
  hang("hacksaw", -120 * s, 600, [0, 0, 0]);
  hang("hand_drill", -420 * s, 582, [0, 0, 20 * RAD], 1, 4);
  hang("adjustable", -160 * s, 372, [0, 0, 90 * RAD]);
  hang("pliers", -30 * s, 366, [0, 0, 0]);
  hang("wrench", 60 * s, 372, [0, 90 * RAD, 90 * RAD], 1.12);
  hang("wrench", 104 * s, 366, [0, 90 * RAD, 90 * RAD], 0.96);
  hang("wrench", 143 * s, 361, [0, 90 * RAD, 90 * RAD], 0.82);
  hang("hammer", -300 * s, 376, [0, -90 * RAD, 90 * RAD], 1.1);

  // Lo que vive en el fondo del banco. Lejos del conjunto, para que no compita con él.
  const y = back - 150;
  still.push(...[
    place("toolbox", cx - 560 * s, y - 20, z, [0, 0, 14 * RAD]), place("lamp", cx - 270 * s, y + 20, z, [0, 0, 28 * RAD]), place("plane", cx + 330 * s, y + 6, z, [0, 0, -18 * RAD]),
    place("oil_tin", cx + 560 * s, y + 30, z, [0, 0, 24 * RAD]), place("oil_can", cx + 700 * s, y - 60, z, [0, 0, 200 * RAD]), place("plant", cx + 790 * s, y + 66, z),
  ].filter((o): o is Mesh => o !== null));

  const { props, block } = furnish(a, d, group, trash);

  // La bombilla del flexo, cálida, y un relleno mínimo para que la sombra no sea negra.
  const bulb = new PointLight("#ffb468", dark ? 340000 : 190000, 1500 * s, 2);
  bulb.position.set(cx - 300 * s, y - 70, z + 330);
  group.add(bulb, new AmbientLight("#ffe9d2", 0.04));

  const pmrem = new PMREMGenerator(renderer), env = pmrem.fromEquirectangular(a.hdr);
  pmrem.dispose();
  trash.push(env);
  const region = new Box3(new Vector3(cx - 620 * s, front, z - 20), new Vector3(cx + 620 * s, wallY, z + 420));
  return {
    group, props, still, block,
    studio: {
      environment: env.texture, intensity: dark ? 0.6 : 0.86, turn: new Euler(Math.PI / 2, 0, 0), exposure: dark ? 0.86 : 1.02, toneMapping: ACESFilmicToneMapping,
      key: { from: [-0.85, -0.75, 1.15], color: dark ? "#ffe4c6" : "#fff3e4", power: dark ? 2.1 : 3.1, blur: 3.5 },
      region, reach: { tilt: [0.25, 1.49], turn: [-1.15, 1.15], distance: [90, 1250 * s] },
    },
    dispose() { trash.forEach((x) => x.dispose()); group.clear(); },
  };
}

export function furnish(a: Pick<Assets, "models" | "pale">, d: DemoData, group: Group, trash: { dispose(): void }[], custom?: (model: string) => Mesh | null) {
  const own = <T extends { dispose(): void }>(x: T) => { trash.push(x); return x; };
  const RAD = Math.PI / 180;
  let block: Mesh | null = null;
  if (d.block) {
    const [w, t, h] = d.block.size, size = new Vector3(w, t, h), oak = own(a.pale.clone());
    oak.color.set("#8f8b82"); oak.vertexColors = true; oak.roughness = 0.62;
    block = new Mesh(own(grain(new RoundedBoxGeometry(w, t, h, 3, Math.min(2.4, h * 0.1)), size, 7)), oak);
    block.position.set(...d.block.position);
    block.position.z += h / 2;
    block.castShadow = block.receiveShadow = true;
    group.add(block);
  }

  const props = new Map<string, Placed>(), light = own(a.pale.clone());
  light.vertexColors = true;
  light.color.set("#f3dcba");
  d.props.forEach((p, i) => {
    const source = a.models.get(p.model), [x, w, h] = p.size;
    let mesh: Mesh;
    const made = custom?.(p.model);
    if (made) {
      mesh = made;
      trash.push(mesh.geometry, ...(Array.isArray(mesh.material) ? mesh.material : [mesh.material]));
    } else if (source) {
      let m = source.material as MeshStandardMaterial;
      if (p.model === "tape_roll") { m = own(m.clone()); m.color.set("#efe6d2"); }
      mesh = new Mesh(source.geometry, m);
    } else {
      const shape = p.model === "box" ? new RoundedBoxGeometry(x, w, h, 4, Math.min(1.6, Math.min(x, w, h) * 0.08)).translate(0, 0, h / 2)
        : p.model === "sphere" ? new SphereGeometry(x / 2, 48, 32).translate(0, 0, x / 2) : new CylinderGeometry(x / 2, x / 2, h, 56).rotateX(Math.PI / 2).translate(0, 0, h / 2);
      mesh = new Mesh(own(p.look === "wood" ? grain(shape, new Vector3(x, w, h), 11 + i * 7, 1 / 330) : shape), p.look === "wood" ? light : own((LOOKS[p.look] ?? LOOKS.steel)!()));
    }
    mesh.castShadow = mesh.receiveShadow = true;
    mesh.position.set(...p.position);
    mesh.quaternion.setFromEuler(new Euler(...(p.rotation.map((v) => v * RAD) as [number, number, number]), "ZYX"));
    mesh.userData.prop = p.id;
    group.add(mesh);
    props.set(p.id, { prop: p, mesh });
  });

  return { props, block };
}
