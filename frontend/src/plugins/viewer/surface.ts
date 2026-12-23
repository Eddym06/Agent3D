/** Material de las piezas: barrido de sólido a color y tapa de sección en una sola pasada. */
import { Color, DoubleSide, FrontSide, type IUniform, Matrix4, MeshStandardMaterial, type Plane, type WebGLProgramParametersWithUniforms, Vector2 } from "three";

/** Compartidos por todas las piezas: cambiarlos no recompila ni recorre materiales. */
export interface SharedUniforms {
  [name: string]: IUniform;
  /** Altura del barrido: por debajo, color; por encima, gris. */
  uSweep: IUniform<number>;
  uBand: IUniform<number>;
  uSolid: IUniform<Color>;
  /** Cuánto se adelanta el interior de un sólido cortado, en mm. */
  uBias: IUniform<number>;
  uProjection: IUniform<Matrix4>;
  uHatch: IUniform<number>;
}

export const sharedUniforms = (): SharedUniforms => ({
  uSweep: { value: 1e9 }, uBand: { value: 1 }, uSolid: { value: new Color("#b9c0c5") },
  uBias: { value: 0.01 }, uProjection: { value: new Matrix4() }, uHatch: { value: 9 },
});

export class SurfaceMaterial extends MeshStandardMaterial {
  /** Con sección activa, las caras traseras visibles son justo el interior del sólido: se pintan como tapa. */
  capped = false;
  /** Dirección del rayado: las piezas vecinas llevan rayados distintos, como en un plano técnico. */
  readonly hatch: IUniform<Vector2> = { value: new Vector2(1, 1) };
  private open: boolean;

  constructor(private shared: SharedUniforms, open: boolean) {
    super({ polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, side: open ? DoubleSide : FrontSide });
    this.open = open;
  }

  setSection(plane: Plane | null, cap: boolean) {
    const capped = plane !== null && cap && !this.open;
    const side = this.open || plane ? DoubleSide : FrontSide;
    if (capped !== this.capped || side !== this.side) this.needsUpdate = true;
    this.capped = capped;
    this.side = side;
    this.clippingPlanes = plane ? [plane] : null;
    this.clipShadows = true;
  }

  override customProgramCacheKey() { return `a3d-surface-${this.capped}`; }

  override onBeforeCompile(shader: WebGLProgramParametersWithUniforms) {
    Object.assign(shader.uniforms, this.shared, { uHatchDir: this.hatch });
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying float vWorldZ;")
      .replace("#include <project_vertex>", "#include <project_vertex>\nvWorldZ = (modelMatrix * vec4(transformed, 1.0)).z;");
    let f = shader.fragmentShader
      .replace("#include <common>", `#include <common>
varying float vWorldZ;
uniform float uSweep; uniform float uBand; uniform vec3 uSolid;
uniform float uBias; uniform mat4 uProjection; uniform float uHatch; uniform vec2 uHatchDir;`)
      .replace("#include <color_fragment>", `#include <color_fragment>
float a3dSolid = smoothstep(uSweep - uBand, uSweep + uBand, vWorldZ);
diffuseColor.rgb = mix(diffuseColor.rgb, uSolid, a3dSolid);`)
      .replace("#include <metalnessmap_fragment>", `#include <metalnessmap_fragment>
roughnessFactor = mix(roughnessFactor, 0.6, a3dSolid);
metalnessFactor = mix(metalnessFactor, 0.0, a3dSolid);
totalEmissiveRadiance += vec3(0.22) * (4.0 * a3dSolid * (1.0 - a3dSolid));`);
    if (this.capped) {
      f = f.replace("#include <opaque_fragment>", `
// Un rayo que nace dentro del material sale por una cara trasera: si es lo primero que se ve, ese píxel es corte.
// La trasera se adelanta uBias para ganar a la pieza que esté en contacto con ella.
vec3 a3dP = -vViewPosition;
vec3 a3dDir = isOrthographic ? vec3(0.0, 0.0, -1.0) : normalize(a3dP);
vec4 a3dClip = uProjection * vec4(a3dP - a3dDir * uBias, 1.0);
float a3dZ = gl_FragCoord.z, a3dSlope = max(abs(dFdx(a3dZ)), abs(dFdy(a3dZ)));
gl_FragDepth = gl_FrontFacing ? a3dZ + a3dSlope * 0.75 + 1e-6 : clamp(a3dClip.z / a3dClip.w * 0.5 + 0.5, 0.0, 1.0);
if (!gl_FrontFacing) {
  float a3dLine = abs(fract(dot(gl_FragCoord.xy, uHatchDir) / uHatch) - 0.5) * uHatch;
  float a3dInk = 1.0 - smoothstep(0.35, 1.25, a3dLine);
  float a3dLuma = dot(diffuseColor.rgb, vec3(0.3, 0.59, 0.11));
  vec3 a3dBase = mix(diffuseColor.rgb, vec3(1.0), 0.1);
  outgoingLight = mix(a3dBase, a3dLuma > 0.015 ? a3dBase * 0.36 : a3dBase * 1.8, a3dInk) + totalEmissiveRadiance;
}
#include <opaque_fragment>`);
    }
    shader.fragmentShader = f;
  }
}
