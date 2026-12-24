/** Patio en milímetros. El plano físico pasa por el tablero o las losas según la escala. */
import {
  ACESFilmicToneMapping, BackSide, Box3, CanvasTexture, PlaneGeometry, RepeatWrapping, EquirectangularReflectionMapping,
  Euler, Group, Mesh, MeshBasicMaterial, MeshStandardMaterial, PMREMGenerator, SphereGeometry, SRGBColorSpace, TextureLoader,
  Vector3, type WebGLRenderer,
} from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { cast } from "./cast";
import { gardenObject } from "./objects";
import { planting, seed } from "./planting";
import { grain } from "../workshop";
import type { DemoData } from "../../types";
import { furnish, planks, type Workshop } from "../workshop";
import wood from "../../assets/madera.webp?url";
import normal from "../../assets/madera_nor.webp?url";

let loading: Promise<MeshStandardMaterial> | undefined;
export function load() {
  const loader = new TextureLoader();
  loading ??= Promise.all([loader.loadAsync(wood), loader.loadAsync(normal)]).then(([map, normalMap]) => {
    map.colorSpace = SRGBColorSpace;
    map.anisotropy = 8;
    map.wrapS = map.wrapT = normalMap.wrapS = normalMap.wrapT = RepeatWrapping;
    return new MeshStandardMaterial({ map, normalMap, roughness: 0.78 });
  }).catch((error) => { loading = undefined; throw error; });
  return loading;
}

function sky(dark: boolean) {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 256;
  const c = canvas.getContext("2d")!, tint = c.createLinearGradient(0, 0, 0, 256);
  const colors = dark ? ["#313252", "#a07894", "#ffbf83", "#9f7059", "#51433c"] : ["#3888d6", "#4989cc", "#b5dcff", "#d6d6a4", "#888464"];
  [0, 0.34, 0.5, 0.56, 1].forEach((p, i) => tint.addColorStop(p, colors[i]!));
  c.fillStyle = tint;
  c.fillRect(0, 0, 512, 256);
  const random = seed(119);
  for (let i = 0; i < 32; i++) {
    const x = random() * 512, y = 69 + random() * 45;
    for (let j = 0; j < 24; j++) {
      const glow = c.createRadialGradient(0, 0, 0, 0, 0, 14);
      glow.addColorStop(0, dark ? "#ffd0a428" : "#ffffff44");
      glow.addColorStop(1, "#ffffff00");
      c.save();
      c.translate(x + random() * 40, y + random() * 6);
      c.scale(1, 0.37);
      c.fillStyle = glow;
      c.fillRect(-14, -14, 28, 28);
      c.restore();
    }
  }
  const map = new CanvasTexture(canvas);
  map.colorSpace = SRGBColorSpace;
  map.mapping = EquirectangularReflectionMapping;
  return map;
}

export function build(pale: MeshStandardMaterial, d: DemoData, renderer: WebGLRenderer, dark: boolean): Workshop {
  const group = new Group(), trash: { dispose(): void }[] = [];
  const [cx, cy] = d.center, [w, t] = d.bench, z = d.table_z, table = w === 1600, floor = table ? -750 : 0;
  const own = <T extends { dispose(): void }>(v: T) => { trash.push(v); return v; };
  const map = own(sky(dark)), pmrem = new PMREMGenerator(renderer), env = own(pmrem.fromEquirectangular(map));
  pmrem.dispose();
  const { block, props } = furnish({ pale, models: new Map() }, d, group, trash, gardenObject);
  const yard = new Group();
  yard.position.set(cx, cy, z + floor);
  group.add(yard);
  const material = (color: string) => own(new MeshStandardMaterial({ color }));
  const timber = own(pale.clone());
  timber.color.set("#95a9b7");
  timber.vertexColors = true;
  const box = (x: number, y: number, bottom: number, a: number, b: number, h: number, m: MeshStandardMaterial) => {
    const mesh: Mesh = new Mesh(own(new RoundedBoxGeometry(a, b, h, 1, Math.min(5, b / 4))), m);
    mesh.position.set(x, y, bottom + h / 2);
    mesh.castShadow = mesh.receiveShadow = true;
    yard.add(mesh);
    return mesh;
  };
  const patio = Math.max(3050, w / 2 + 1500), back = Math.max(2140, t * 0.62 + 800);
  const lawn = material("#7d9246"), stone = material("#bbb5a5"), cedar = material("#9c8369"), rail = material("#776352");
  const random = seed(654);
  const mottled = (m: MeshStandardMaterial, scale: number, strength: number) => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 512;
    const c = canvas.getContext("2d")!;
    c.fillStyle = "#f9f9f9";
    c.fillRect(0, 0, 512, 512);
    for (let i = 0; i < 18000; i++) {
      const r = 0.45 + random() ** 6 * 14;
      c.fillStyle = "rgba(30,26,10," + (0.32 * random() / Math.sqrt(r)) + ")";
      c.beginPath();
      c.arc(random() * 512, random() * 512, r, 0, Math.PI * 2);
      c.fill();
    }
    const tex = own(new CanvasTexture(canvas));
    tex.wrapS = tex.wrapT = RepeatWrapping;
    tex.repeat.set(scale, scale);
    tex.colorSpace = SRGBColorSpace;
    m.map = m.bumpMap = tex;
    m.bumpScale = strength;
    m.roughnessMap = tex;
  };
  mottled(lawn, 17, 9);
  mottled(stone, 0.85, 2);
  box(0, 0, -120, 34000, 34000, 106, lawn);
  for (let i = -4; i < 4; i++) {
    for (let j = 0; j < 7; j++) {
      const width = patio / 4;
      const tile = box((i + 0.5) * width, back - (j + 0.5) * 545, -90, width - 2, 543, 90, stone);
      tile.rotation.z = random() < 0.5 ? Math.PI : 0;
    }
  }
  if (table) {
    const top = new Mesh(own(planks(w, t, 38)), timber);
    top.position.set(0, 0.12 * t, -floor);
    // Gobo de hojas: el volumen de sombras se concentra sobre la pieza.
    const mask = document.createElement("canvas");
    mask.width = mask.height = 512;
    const ink = mask.getContext("2d")!;
    for (let i = 0; i < 77; i++) {
      const a = random() * 512, b = random() * 512;
      if (Math.hypot(a - 256, b - 256) < 136) continue;
      for (let j = 0; j < 19; j++) {
        ink.beginPath();
        ink.ellipse(a + random() * 56 - 28, b + random() * 58 - 29, 3 + random() * 9, 2 + random() * 5, random() * 3, 0, Math.PI * 2);
        ink.fill();
      }
    }
    const shadow = new Mesh(own(new PlaneGeometry(w, t)), own(new MeshBasicMaterial({
      color: 0x273547, map: own(new CanvasTexture(mask)), transparent: true, opacity: 0.21, depthWrite: false,
    })));
    shadow.position.copy(top.position);
    shadow.position.z += 0.15;
    yard.add(shadow);
    top.castShadow = top.receiveShadow = true;
    yard.add(top);
    for (const x of [-690, 690]) for (const y of [-220, 415]) box(x, y, 0, 72, 72, 712, cedar);
  }
  const fence = back + 3100;
  const boards = own(timber.clone());
  boards.color.set("#978c78");
  for (let x = -6500; x <= 6500; x += 145) {
    const h = 997 + random() * 30;
    const plank = box(x, fence, -14, 139, 40, h, boards);
    plank.geometry = own(grain(plank.geometry, new Vector3(139, 40, h), Math.floor(random() * 5000)));
    plank.rotation.y = (random() - 0.5) * 0.006;
  }
  for (const h of [225, 830]) box(0, fence - 40, h, 13200, 60, 80, rail);
  planting(yard, back, fence, material("#64503c"), trash);
  const dome = new Mesh(own(new SphereGeometry(15000, 48, 24)), own(new MeshBasicMaterial({ map, side: BackSide, depthWrite: false })));
  dome.rotation.x = Math.PI / 2;
  dome.renderOrder = -10;
  yard.add(dome);
  const region = new Box3(new Vector3(cx - w / 2, cy - t / 2, z + floor), new Vector3(cx + w / 2, cy + t * 0.62, z + (table ? 1120 : w)));
  // La cámara del suelo necesita sombras de las patas y del tronco además de la mesa.
  if (table) region.expandByPoint(new Vector3(cx - 2450, cy + 1300, z + 1270)).expandByPoint(new Vector3(cx + 2050, cy - 400, z));
  return {
    group, props, block, still: [], update: cast(group, d, trash),
    studio: {
      environment: env.texture, intensity: dark ? 1.35 : 1.24, turn: new Euler(Math.PI / 2, 0, 0), exposure: dark ? 1.18 : 1.05, toneMapping: ACESFilmicToneMapping,
      key: { from: [-0.85, -0.58, dark ? 0.43 : 1], color: dark ? "#ffb673" : "#fff1db", power: dark ? 3.45 : 3.8, blur: 3.1 },
      region, reach: { tilt: [0.09, 1.4], turn: [-1.25, 1.25], distance: [90, Math.max(6400, w * 2)] },
    },
    dispose() { trash.forEach((x) => x.dispose()); group.clear(); },
  };
}
