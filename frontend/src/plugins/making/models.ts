/** Máquinas con modelo propio, en milímetros. Se construyen en `modelos/` y se comprimen con `modelos/empaquetar.mjs`. Si un modelo no carga, se usa la dibujada en `machines.ts`. */
import { type BufferGeometry, Color, CylinderGeometry, Group, Mesh, MeshBasicMaterial, type MeshStandardMaterial, type Object3D, type Texture, Vector3 } from "three";
import { loadGltf } from "../../core/gltf";
import { CASTER_LAYER } from "../viewer/ground";
import { cutters, glowing, type Kit, type Rig, shade } from "./machines";
import mill from "./models/fresadora.glb?url";
import laser from "./models/laser.glb?url";
import lathe from "./models/torno.glb?url";

/** Carga un modelo; lo que ocupa se libera con el kit. */
export async function loadModel(k: Kit, url: string): Promise<Group> {
  const { scene } = await loadGltf(url);
  scene.traverse((o) => {
    if (!(o instanceof Mesh)) return;
    const m = o.material as MeshStandardMaterial;
    k.keep(o.geometry as BufferGeometry); k.keep(m);
    for (const map of [m.map, m.roughnessMap, m.metalnessMap, m.normalMap, m.bumpMap, m.aoMap, m.emissiveMap] as (Texture | null)[]) if (map) { map.anisotropy = 8; k.keep(map); }
    o.receiveShadow = true;
    o.castShadow = !m.transparent;
    if (!m.transparent) o.layers.enable(CASTER_LAYER);
  });
  return scene;
}

const AXIS = 300, GRIP = 32, REACH = 390, PARK = 620, clamp = (x: number, a: number, b: number) => Math.min(b, Math.max(a, x));

/** Escala del torno para una barra de radio `r` y una pieza de largo `long`, y lo que hay que dejar entre el plato y la pieza. */
export function latheFit(r: number, long: number): { f: number; gap: number } {
  const f = Math.max(r / 60, long / (REACH - GRIP), Math.min(1, r / 20));
  return { f, gap: GRIP * f };
}

/** Torno: `len` es lo que sobresale la barra de la cara del plato. */
export async function latheModel(k: Kit, r: number, len: number, support: boolean, f: number): Promise<Rig> {
  const scene = await loadModel(k, lathe), root = new Group(), machine = new Group(), spin = new Group(), front = -len * 0.45, part = (name: string) => scene.getObjectByName(name) as Object3D;
  const chuck = part("chuck"), jaw = part("jaw"), carriage = part("carriage"), tool = part("tool"), tail = part("tail");
  machine.scale.setScalar(f);
  machine.position.x = front;
  spin.position.z = AXIS;
  chuck.position.set(0, 0, 0);
  spin.add(chuck);
  for (let i = 0; i < 3; i++) {
    const turn = new Group(), one = i ? jaw.clone() : jaw;
    one.position.set(0, 0, r / f);
    turn.rotation.x = (i / 3) * Math.PI * 2;
    turn.add(one);
    spin.add(turn);
  }
  machine.add(scene, spin);
  const ground = shade(k, 1300 * f, 500 * f);
  ground.position.x = front + 170 * f;
  root.add(machine, ground);
  const tip = support ? len / f : PARK;
  return {
    root, bed: AXIS * f, spin, front, span: new Vector3(1300 * f, 500 * f, 470 * f),
    tool(at) {
      const x = clamp((at.x - front) / f, 28, 410);
      carriage.position.x = tool.position.x = x;
      tool.position.y = clamp(at.y / f, -130, 0);
      // El contrapunto deja sitio al carro.
      tail.position.x = clamp(x + 105, tip, PARK);
    },
  };
}

export const millUrl = mill, REST = 250, JAW = 17.8;

/** Escala de la fresadora para un bloque: la misma en todas sus operaciones, salvo que uno muy alto no quepa bajo el puente. */
export function millFit(stock: number[], height: number): number {
  const [, mid, long] = [...stock].sort((a, b) => a - b) as [number, number, number];
  return Math.max(long / 200, mid / 138, height / 95, Math.min(1, long / 70));
}

/** La misma escala, pero que además deje sitio en el recorrido (220 mm en su ficha, menos 60 para apartarse) a la herramienta que más sobresale. */
export const millScale = (stock: number[], reach: number): number => Math.max(millFit(stock, stock[2]!), (stock[2]! + reach) / 160);

/** Fresadora de pórtico: el bloque no se mueve. `grip` es lo que muerden las mordazas y `s`, el tamaño del bloque. */
export async function millModel(k: Kit, s: number, grip: number, drilling: boolean, height: number, f: number): Promise<Rig> {
  const scene = await loadModel(k, mill), root = new Group(), bed = REST * f, part = (name: string) => scene.getObjectByName(name) as Object3D;
  const gantry = part("gantry"), saddle = part("saddle"), spindle = part("spindle"), holder = part("holder"), jaw = part("jaw"), other = jaw.clone();
  other.rotation.z = Math.PI;
  scene.add(other);
  scene.scale.setScalar(f);
  const len = Math.max(height * 1.06 + 6 * f, 62 * f), tool = cutters(k, s, len, drilling), top = bed + 235 * f;
  root.add(scene, tool.root, shade(k, 860 * f, 740 * f));
  return {
    root, bed, span: new Vector3(840 * f, 740 * f, 640 * f),
    tool(at, r, spin) {
      const z = Math.min(at.z, top - len), x = at.x / f, y = at.y / f, up = (z + len) / f;
      gantry.position.y = saddle.position.y = y;
      saddle.position.x = x;
      spindle.position.set(x, y, up);
      holder.position.set(x, y, up);
      holder.rotation.z = -spin;
      tool.root.position.set(at.x, at.y, z);
      tool.root.rotation.z = -spin;
      tool.size(r);
    },
    // Con un bloque bajo, las mordazas se hunden para no estorbar a la fresa.
    hold(half) { const down = REST + Math.min(0, grip / f - JAW); jaw.position.set(0, half / f, down); other.position.set(0, -half / f, down); },
  };
}

const SHEET = 100, TIP = 4;

/** Escala de la cortadora láser para una plancha de `w` × `h` y grosor `thick`: la cama mide 400 × 400 mm y el cabezal sube 20. */
export const laserFit = (w: number, h: number, thick: number): number => Math.max(Math.max(w, h) / 400, thick / 20, Math.min(1, Math.max(w, h) / 220));

/** Cortadora láser: la plancha no se mueve. `at` es el punto de corte, en la cara de arriba de la plancha. */
export async function laserModel(k: Kit, w: number, h: number, thick: number): Promise<Rig> {
  const scene = await loadModel(k, laser), f = laserFit(w, h, thick), root = new Group(), bed = SHEET * f, part = (name: string) => scene.getObjectByName(name) as Object3D;
  const gantry = part("gantry"), head = part("head"), spot = new Group(), glow = glowing(k, 26 * f);
  const beam = new Mesh(k.keep(new CylinderGeometry(0.5 * f, 0.35 * f, (TIP + 1) * f, 10).rotateX(Math.PI / 2)), k.keep(new MeshBasicMaterial({ color: new Color(3, 1.1, 0.8), toneMapped: false })));
  beam.position.z = ((TIP + 1) * f) / 2;
  spot.add(beam, glow);
  scene.scale.setScalar(f);
  root.add(scene, spot, shade(k, 720 * f, 760 * f));
  return {
    root, bed, span: new Vector3(680 * f, 720 * f, 240 * f),
    tool(at, _r, _spin, cut) {
      const x = clamp(at.x / f, -200, 200), y = clamp(at.y / f, -200, 200);
      gantry.position.y = y;
      head.position.set(x, y, SHEET + thick / f);
      spot.position.set(at.x, at.y, bed + thick);
      spot.visible = cut;
    },
  };
}
