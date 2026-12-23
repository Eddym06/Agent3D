/** Una mano en la escena: malla, huesos y material. Quien la usa le da una postura, dónde está y cuánto se ve. */
import { Bone, Color, Group, Matrix4, MeshBasicMaterial, MeshStandardMaterial, Skeleton, SkinnedMesh } from "three";
import { pose, type Posture, REST } from "./anatomy";
import { handGeometry } from "./form";

/** Porcelana mate: neutra, y distinta de los metales y plásticos que suele tener al lado. */
const SKIN = { light: "#a6a29d", dark: "#8f8c88" };
const inverses = pose(REST).map((m) => m.invert());

function skin(): MeshStandardMaterial {
  const m = new MeshStandardMaterial({ color: SKIN.light, roughness: 0.78, metalness: 0, transparent: true, depthWrite: false });
  m.onBeforeCompile = (s) => {
    s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nattribute vec4 nail; varying vec4 vNail; varying float vArm;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvNail = nail; vArm = position.y;");
    s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying vec4 vNail; varying float vArm;")
      .replace("#include <color_fragment>", `#include <color_fragment>
// La muñeca se desvanece: no hay brazo.
diffuseColor.a *= smoothstep(-66.0, -14.0, vArm);
// Uña: un rectángulo de esquinas redondas sobre el dorso de la última falange.
vec2 nailAt = vec2(vNail.x / 0.72, vNail.y / 0.8);
float nailR = 0.62;
vec2 nailQ = abs(nailAt) - vec2(1.0 - nailR);
float nailD = length(max(nailQ, 0.0)) + min(max(nailQ.x, nailQ.y), 0.0) - nailR;
float nailW = max(fwidth(nailD), 0.02);
float nailOn = vNail.w > 0.98 && vNail.z > 0.2 ? 1.0 : 0.0;
float nailIn = nailOn * (1.0 - smoothstep(-nailW, nailW, nailD));
float nailEdge = nailOn * (1.0 - smoothstep(0.05, 0.05 + nailW * 1.5, abs(nailD)));
diffuseColor.rgb = mix(diffuseColor.rgb, diffuseColor.rgb * vec3(1.03, 1.0, 0.985) + 0.02, nailIn);
diffuseColor.rgb *= 1.0 - 0.2 * nailEdge;`)
      .replace("#include <roughnessmap_fragment>", "#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor, 0.36, nailIn);")
      .replace("#include <opaque_fragment>", `
// Borde algo más oscuro: separa la mano de un fondo claro, y un dedo de otro.
float rimHand = 1.0 - clamp(dot(normalize(vViewPosition), normal), 0.0, 1.0);
outgoingLight *= 1.0 - 0.34 * rimHand * rimHand;
#include <opaque_fragment>`);
  };
  return m;
}

export class Hand {
  readonly group = new Group();
  private bones = Array.from({ length: 16 }, () => { const b = new Bone(); b.matrixAutoUpdate = false; return b; });
  private material = skin();
  /** Solo profundidad: al desvanecerse, la mano se ve entera y no por dentro. */
  private depth = new MeshBasicMaterial({ colorWrite: false, transparent: true });
  private scratch = pose(REST);

  constructor() {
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
    this.group.matrixAutoUpdate = false;
    this.group.visible = false;
  }

  set(posture: Posture, world: Matrix4, opacity: number) {
    pose(posture, this.scratch).forEach((m, i) => this.bones[i]!.matrix.copy(m));
    this.group.matrix.copy(world);
    this.group.matrixWorldNeedsUpdate = true;
    this.material.opacity = opacity;
    this.group.visible = opacity > 0.01;
  }

  hide() { this.group.visible = false; }
  setTheme(dark: boolean) { this.material.color = new Color(dark ? SKIN.dark : SKIN.light); }
  dispose() { this.material.dispose(); this.depth.dispose(); }
}
