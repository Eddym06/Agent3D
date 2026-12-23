/** Objetos de la escena: apoyo, cuerpos sencillos y maniquí. Mates y neutros, para que destaque la pieza. */
import {
  BoxGeometry, type BufferGeometry, CanvasTexture, CapsuleGeometry, Color, CylinderGeometry, Group, LatheGeometry, Matrix4, Mesh, MeshStandardMaterial, type Object3D,
  PlaneGeometry, SphereGeometry, Vector2, Vector3,
} from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import type { Vec3 } from "../../core/scene";
import { CASTER_LAYER } from "../viewer/ground";
import type { Placed, Prop } from "./frames";

const PROP = { light: "#98958f", dark: "#7f7d79" }, TOP = { light: "#868d8f", dark: "#363c40" }, WALL = { light: "#b2b7b8", dark: "#5a6368" }, LEG = { light: "#6f7678", dark: "#262b2e" };

export interface Built { object: Object3D; fade(k: number): void; dispose(): void }

function kit() {
  const trash: { dispose(): void }[] = [], materials: MeshStandardMaterial[] = [];
  return {
    trash, materials,
    paint(color: string, roughness = 0.82) {
      const m = new MeshStandardMaterial({ color: new Color(color), roughness, metalness: 0 });
      trash.push(m);
      materials.push(m);
      return m;
    },
    solid(g: BufferGeometry, m: MeshStandardMaterial, cast = true) {
      trash.push(g);
      const mesh = new Mesh(g, m);
      mesh.castShadow = cast;
      mesh.receiveShadow = true;
      if (cast) mesh.layers.enable(CASTER_LAYER);
      return mesh;
    },
    done(object: Object3D): Built {
      return {
        object, dispose: () => trash.forEach((x) => x.dispose()),
        fade(k) {
          object.visible = k > 0.004;
          for (const m of materials) {
            const see = k < 0.996;
            if (m.transparent !== see) { m.transparent = see; m.needsUpdate = true; }
            m.opacity = k;
          }
        },
      };
    },
  };
}

/** Base centrada en el origen, como en el servidor (props.py). */
export function buildProp(p: Prop & { size: Vec3 }, dark: boolean): Built {
  const k = kit(), [x, y, z] = p.size, m = k.paint(p.color ?? PROP[dark ? "dark" : "light"]), root = new Group();
  if (p.shape === "person") {
    root.add(...person(k, m, z / 1700));
    return k.done(root);
  }
  const round = Math.min(x, y, z) * 0.05;
  const g = p.shape === "sphere" ? new SphereGeometry(x / 2, 48, 32)
    : p.shape === "cylinder" ? new CylinderGeometry(x / 2, x / 2, z, 64).rotateX(Math.PI / 2)
      : p.shape === "bar" ? new CylinderGeometry(y / 2, y / 2, x, 48).rotateZ(Math.PI / 2)
        : new RoundedBoxGeometry(x, y, z, 3, Math.min(round, 3));
  const mesh = k.solid(g, m);
  mesh.position.z = z / 2;
  root.add(mesh);
  return k.done(root);
}

/** Maniquí de pie, de 1,70 m con s = 1. Solo da escala: proporciones corrientes y ningún rasgo. */
function person(k: ReturnType<typeof kit>, m: MeshStandardMaterial, s: number): Object3D[] {
  const out: Object3D[] = [], limb = (a: Vec3, b: Vec3, r: number) => {
    const from = new Vector3(...a), to = new Vector3(...b), way = to.clone().sub(from), mesh = k.solid(new CapsuleGeometry(r * s, way.length() * s, 8, 20), m);
    mesh.position.copy(from.add(to).multiplyScalar(0.5 * s));
    mesh.quaternion.setFromUnitVectors(new Vector3(0, 1, 0), way.normalize());
    out.push(mesh);
  };
  const lathe = (points: [number, number][], flat: number) => {
    const mesh = k.solid(new LatheGeometry(points.map(([r, h]) => new Vector2(r * s, h * s)), 40).rotateX(Math.PI / 2), m);
    mesh.scale.y = flat;
    out.push(mesh);
  };
  // Tronco: de la cadera a los hombros, más ancho que hondo.
  lathe([[0, 800], [96, 806], [156, 850], [166, 905], [146, 990], [132, 1070], [150, 1180], [178, 1290], [184, 1350], [160, 1395], [96, 1424], [54, 1440], [48, 1490], [0, 1492]], 0.62);
  const head = k.solid(new SphereGeometry(1, 40, 28), m);
  head.scale.set(76 * s, 92 * s, 112 * s);
  head.position.set(0, -4 * s, 1588 * s);
  out.push(head);
  for (const x of [-1, 1]) {
    limb([x * 84, 0, 830], [x * 92, 0, 470], 66);
    limb([x * 92, 0, 470], [x * 96, 6, 90], 46);
    const foot = k.solid(new RoundedBoxGeometry(84 * s, 236 * s, 66 * s, 4, 30 * s), m);
    foot.position.set(x * 98 * s, -52 * s, 33 * s);
    out.push(foot);
    limb([x * 192, 0, 1352], [x * 226, 4, 1078], 42);
    limb([x * 226, 4, 1078], [x * 236, -20, 838], 34);
    const hand = k.solid(new SphereGeometry(1, 24, 16), m);
    hand.scale.set(24 * s, 40 * s, 82 * s);
    hand.position.set(x * 239 * s, -30 * s, 748 * s);
    out.push(hand);
  }
  return out;
}

/** El borde que se apaga va por fuera de la medida pedida. */
const SPREAD = 1.6;
/** Mancha que se apaga hacia el borde: una pared o un suelo sin corte visible. */
function haze(): CanvasTexture {
  const c = document.createElement("canvas");
  c.width = c.height = 256;
  const g = c.getContext("2d")!, image = g.createImageData(256, 256);
  for (let i = 0; i < 65536; i++) {
    const x = ((i % 256) - 127.5) / 127.5, y = (Math.floor(i / 256) - 127.5) / 127.5, r = Math.min(Math.hypot(x, y), 1), u = Math.max(r - 0.12, 0) / 0.88, k = 255 * (1 - u * u * (3 - 2 * u));
    image.data.set([k, k, k, 255], i * 4);
  }
  g.putImageData(image, 0, 0);
  return new CanvasTexture(c);
}

/** Mesa, pared o suelo. La cara que toca al objeto queda `drop` mm por debajo, para no pelear con la sombra de contacto. */
export function buildPlace(p: Placed, dark: boolean, drop: number): Built | null {
  if (!p.center || !p.size) return null;
  const k = kit(), root = new Group(), [w, d, h] = p.size, tone = dark ? "dark" : "light";
  root.position.fromArray(p.center);
  if (p.kind === "table") {
    root.position.z -= drop;
    const top = k.solid(new RoundedBoxGeometry(w, d, h, 4, Math.min(h * 0.22, 8)), k.paint(TOP[tone], 0.9), false);
    top.position.z = -h / 2;
    const side = Math.min(Math.max(Math.min(w, d) * 0.07, 6), 60), tall = Math.max(720 * Math.min(Math.max(w / 1000, 0.6), 3), 200), leg = k.paint(LEG[tone]);
    root.add(top);
    for (const x of [-1, 1]) for (const y of [-1, 1]) {
      const post = k.solid(new BoxGeometry(side, side, tall), leg, false);
      post.position.set(x * (w / 2 - side * 1.3), y * (d / 2 - side * 1.3), -h - tall / 2);
      root.add(post);
    }
    return k.done(root);
  }
  const alpha = haze();
  k.trash.push(alpha);
  const m = k.paint((p.kind === "wall" ? WALL : TOP)[tone], 0.95), sheet = k.solid(new PlaneGeometry(w * SPREAD, d * SPREAD), m, false), n = new Vector3(...(p.normal ?? [0, 0, 1]));
  m.alphaMap = alpha;
  m.transparent = true;
  m.depthWrite = p.kind !== "floor";
  sheet.renderOrder = -15;
  root.position.addScaledVector(n, -drop);
  if (p.kind === "wall") root.quaternion.setFromRotationMatrix(new Matrix4().makeBasis(new Vector3(0, 0, 1).cross(n), new Vector3(0, 0, 1), n));
  root.add(sheet);
  return k.done(root);
}
