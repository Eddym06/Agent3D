/** Una mano en la escena: malla, huesos y material. Quien la usa le da una postura, dónde está y cuánto se ve. */
import { Bone, BufferGeometry, Color, Float32BufferAttribute, Group, Matrix4, Mesh, MeshBasicMaterial, type MeshStandardMaterial, Skeleton, SkinnedMesh } from "three";
import { pose, type Posture, REST } from "./anatomy";
import { handGeometry } from "./form";
import { cloth, SKIN, skin } from "./skin";

const inverses = pose(REST).map((m) => m.invert());

/** Puño y manga: un tubo elíptico con arrugas, algo más ancho que la muñeca. */
function sleeve(): BufferGeometry {
  const rings = 64, sides = 56, at: number[] = [], uv: number[] = [], index: number[] = [];
  for (let i = 0; i <= rings; i++) for (let j = 0; j <= sides; j++) {
    const t = i / rings, a = (j / sides) * Math.PI * 2, y = i < 3 ? -40 - i * 0.6 : -42 - (t ** 1.2) * 440;
    // El borde del puño vuelve hacia dentro; lejos de él, los pliegues son más hondos.
    const lip = i === 0 ? -3.2 : i === 1 ? -0.9 : 0, deep = Math.min(t * 6, 1), wide = 1 + t * 0.62;
    const crease = deep * (1.9 * Math.sin(y * 0.115 + 1.7 * Math.sin(a + 0.6)) * (0.6 + 0.4 * Math.cos(a - 1)) + 1.1 * Math.sin(y * 0.061 - a * 2 + 2)) - 1.6 * Math.exp(-(((y + 61) / 2.4) ** 2));
    at.push(Math.cos(a) * ((34 + crease + lip) * wide), y, Math.sin(a) * ((26 + crease + lip) * wide));
    uv.push((a * 32), y);
  }
  for (let i = 0; i < rings; i++) for (let j = 0; j < sides; j++) { const k = i * (sides + 1) + j, n = k + sides + 1; index.push(k, k + 1, n, k + 1, n + 1, n); }
  const g = new BufferGeometry();
  g.setAttribute("position", new Float32BufferAttribute(at, 3));
  g.setAttribute("uv", new Float32BufferAttribute(uv, 2));
  g.setIndex(index);
  g.computeVertexNormals();
  return g;
}

export class Hand {
  readonly group = new Group();
  private bones = Array.from({ length: 16 }, () => { const b = new Bone(); b.matrixAutoUpdate = false; return b; });
  private material: MeshStandardMaterial;
  /** Solo profundidad: al desvanecerse, la mano se ve entera y no por dentro. */
  private depth = new MeshBasicMaterial({ colorWrite: false, transparent: true });
  private scratch = pose(REST);
  private cuff: { mesh: Mesh<BufferGeometry, MeshStandardMaterial>; depth: Mesh } | null = null;

  /** Con `sleeveColor`, la mano lleva manga y no se desvanece en la muñeca. */
  constructor(sleeveColor?: Color) {
    this.material = skin(sleeveColor !== undefined);
    const skeleton = new Skeleton(this.bones, inverses.map((m) => m.clone()));
    for (const [material, order] of [[this.depth, 3], [this.material, 4]] as const) {
      const mesh = new SkinnedMesh(handGeometry(), material);
      mesh.frustumCulled = false;
      mesh.renderOrder = order;
      mesh.bind(skeleton, new Matrix4());
      mesh.castShadow = order === 4;
      mesh.receiveShadow = true;
      this.group.add(mesh);
    }
    this.group.add(...this.bones);
    if (sleeveColor) {
      const shape = sleeve(), depth = new Mesh(shape, this.depth), mesh = new Mesh(shape, cloth(sleeveColor));
      depth.renderOrder = 3;
      mesh.renderOrder = 4;
      mesh.castShadow = mesh.receiveShadow = true;
      this.group.add(depth, mesh);
      this.cuff = { mesh, depth };
    }
    this.group.matrixAutoUpdate = false;
    this.group.visible = false;
  }

  set(posture: Posture, world: Matrix4, opacity: number) {
    pose(posture, this.scratch).forEach((m, i) => this.bones[i]!.matrix.copy(m));
    this.group.matrix.copy(world);
    this.group.matrixWorldNeedsUpdate = true;
    this.material.opacity = opacity;
    if (this.cuff) this.cuff.mesh.material.opacity = opacity;
    this.group.visible = opacity > 0.01;
  }

  hide() { this.group.visible = false; }
  setTheme(dark: boolean) { this.material.color = new Color(this.cuff ? (dark ? SKIN.photoDark : SKIN.photo) : dark ? SKIN.dark : SKIN.light); }
  setSleeve(color: Color) { this.cuff?.mesh.material.color.copy(color); }
  dispose() { this.material.dispose(); this.depth.dispose(); this.cuff?.mesh.geometry.dispose(); this.cuff?.mesh.material.dispose(); }
}
