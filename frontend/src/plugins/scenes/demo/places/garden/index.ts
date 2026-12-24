/** Patio en milímetros. El plano físico pasa por el tablero o las losas según la escala. */
import {
  ACESFilmicToneMapping, BackSide, Box3, CanvasTexture, CylinderGeometry, EquirectangularReflectionMapping,
  Euler, Group, Mesh, MeshBasicMaterial, MeshStandardMaterial, PMREMGenerator, SphereGeometry, SRGBColorSpace, TextureLoader,
  Vector3, type WebGLRenderer,
} from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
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
    return new MeshStandardMaterial({ map, normalMap, roughness: 0.78 });
  }).catch((error) => { loading = undefined; throw error; });
  return loading;
}

function sky(dark: boolean) {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 256;
  const c = canvas.getContext("2d")!, tint = c.createLinearGradient(0, 0, 0, 256);
  const colors = dark ? ["#313252", "#a07894", "#ffbf83", "#9f7059", "#51433c"] : ["#3888d6", "#79bdec", "#f5faff", "#d6d6a4", "#888464"];
  [0, 0.34, 0.5, 0.56, 1].forEach((p, i) => tint.addColorStop(p, colors[i]!));
  c.fillStyle = tint;
  c.fillRect(0, 0, 512, 256);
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
  const { block, props } = furnish({ pale, models: new Map() }, d, group, trash);
  const yard = new Group();
  yard.position.set(cx, cy, z + floor);
  group.add(yard);
  const material = (color: string) => own(new MeshStandardMaterial({ color }));
  const timber = own(pale.clone());
  timber.color.set("#95a9b7");
  timber.vertexColors = true;
  const box = (x: number, y: number, bottom: number, a: number, b: number, h: number, m: MeshStandardMaterial) => {
    const mesh = new Mesh(own(new RoundedBoxGeometry(a, b, h, 1, Math.min(5, b / 4))), m);
    mesh.position.set(x, y, bottom + h / 2);
    mesh.castShadow = mesh.receiveShadow = true;
    yard.add(mesh);
    return mesh;
  };
  const patio = table ? 2400 : w / 2 + 400, back = table ? 1200 : t * 0.62 + 200;
  const lawn = material("#7d9246"), stone = material("#bbb5a5"), cedar = material("#9c8369"), green = material("#436731");
  box(0, 0, -120, 34000, 34000, 106, lawn);
  box(0, back - 4000, -120, patio * 2, 8000, 120, stone);
  if (table) {
    const top = new Mesh(own(planks(w, t, 38)), timber);
    top.position.set(0, 0.12 * t, -floor);
    top.castShadow = top.receiveShadow = true;
    yard.add(top);
    for (const x of [-690, 690]) for (const y of [-220, 415]) box(x, y, 0, 72, 72, 712, cedar);
  }
  const fence = back + 3100;
  for (let x = -6500; x <= 6500; x += 145) box(x, fence, -14, 139, 40, 1020, cedar);
  for (const h of [225, 830]) box(0, fence - 40, h, 13200, 60, 80, cedar);
  const ball = own(new SphereGeometry(1, 16, 12));
  const crown = (x: number, y: number, h: number, r: number) => {
    const mesh = new Mesh(ball, green);
    mesh.scale.set(r, r, r * 0.86);
    mesh.position.set(x, y, h);
    mesh.castShadow = mesh.receiveShadow = true;
    yard.add(mesh);
  };
  for (let i = -13; i <= 13; i++) crown(i * 520, fence + 750, 540, 520 + 220 * Math.sin(i * 7));
  const trunk = new Mesh(own(new CylinderGeometry(90, 185, 2600, 16).rotateX(Math.PI / 2)), material("#594132"));
  trunk.position.set(-1450, back + 680, 1300);
  trunk.castShadow = true;
  yard.add(trunk);
  crown(-1450, back + 680, 2580, 1490);
  const dome = new Mesh(own(new SphereGeometry(15000, 48, 24)), own(new MeshBasicMaterial({ map, side: BackSide, depthWrite: false })));
  dome.rotation.x = Math.PI / 2;
  dome.renderOrder = -10;
  yard.add(dome);
  const region = new Box3(new Vector3(cx - w / 2, cy - t / 2, z + floor), new Vector3(cx + w / 2, cy + t * 0.62, z + (table ? 690 : w)));
  return {
    group, props, block, still: [],
    studio: {
      environment: env.texture, intensity: dark ? 1.35 : 1.24, turn: new Euler(Math.PI / 2, 0, 0), exposure: dark ? 1.18 : 1.05, toneMapping: ACESFilmicToneMapping,
      key: { from: [-0.85, -0.58, dark ? 0.43 : 1], color: dark ? "#ffb673" : "#fff1db", power: dark ? 3.45 : 3.8, blur: 3.1 },
      region, reach: { tilt: [0.09, 1.4], turn: [-1.25, 1.25], distance: [90, table ? 2500 : w] },
    },
    dispose() { trash.forEach((x) => x.dispose()); group.clear(); },
  };
}
