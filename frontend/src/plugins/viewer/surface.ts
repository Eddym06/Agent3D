/** Material de las piezas: barrido de sólido a color y tapa de sección en una sola pasada. */
import { Color, DoubleSide, FrontSide, type IUniform, Matrix4, MeshStandardMaterial, type Plane, ShaderChunk, type Sphere, type WebGLProgramParametersWithUniforms, Vector2, Vector4 } from "three";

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
  /** 1 = acabado con relieve, para verlo de cerca en un lugar con luz fotográfica. */
  uDetail: IUniform<number>;
}

export const sharedUniforms = (): SharedUniforms => ({
  uSweep: { value: 1e9 }, uBand: { value: 1 }, uSolid: { value: new Color("#b9c0c5") },
  uBias: { value: 0.01 }, uProjection: { value: new Matrix4() }, uHatch: { value: 9 }, uDetail: { value: 0 },
});

/** Color del material cortado, con su rayado. Necesita `uHatch`, `uHatchDir` y `diffuseColor`. */
export const hatched = `a3dHatched(diffuseColor.rgb, uHatch, uHatchDir)`;
export const HATCHED = `vec3 a3dHatched(vec3 color, float gap, vec2 way) {
  float line = abs(fract(dot(gl_FragCoord.xy, way) / gap) - 0.5) * gap;
  float ink = 1.0 - smoothstep(0.35, 1.25, line);
  vec3 base = mix(color, vec3(1.0), 0.1);
  return mix(base, dot(color, vec3(0.3, 0.59, 0.11)) > 0.015 ? base * 0.36 : base * 1.8, ink);
}`;

/** Donde three lee el mapa de luz al reflejar. Si una versión nueva lo cambia, la prueba avisa. */
export const REFLECTED = "vec4 envMapColor = textureLod( envMap, envMapRotation * reflectVec, roughnessToMip( roughness ) );";
/** Un espejo refleja una sala cercana: cada punto de una cara plana ve otra parte de ella. Con la luz lejana de las demás piezas, saldría de un solo color. */
const ROOM = `float a3dStrip(float x, float half_, float soft) { return 1.0 - smoothstep(half_ - soft, half_ + soft, abs(x)); }
float a3dRoom(vec3 d) {
  float wall = mix(0.55, 1.15, smoothstep(0.0, 0.8, d.z)), ground = mix(0.95, 0.2, smoothstep(0.0, 0.75, -d.z));
  float turn = fract(atan(d.y, d.x) / 1.5708 + 0.32) - 0.5;  // Un ventanal de dos hojas en cada pared
  float glass = a3dStrip(turn, 0.24, 0.012) * (1.0 - a3dStrip(turn, 0.012, 0.006));
  float window = glass * a3dStrip(d.z - 0.36, 0.25, 0.012), shine = glass * a3dStrip(d.z + 0.4, 0.26, 0.12);
  return mix(ground, wall, smoothstep(-0.012, 0.012, d.z)) + 1.5 * window + 0.5 * shine;
}`;
const NEAR = `if (uMirror > 0.0) reflectVec = normalize(reflectVec + 0.6 * vNear);
${REFLECTED}
if (uMirror > 0.0 && uDetail == 0.0) envMapColor.rgb *= a3dRoom(reflectVec);`;

export class SurfaceMaterial extends MeshStandardMaterial {
  /** Con sección activa, las caras traseras visibles son justo el interior del sólido: se pintan como tapa. */
  capped = false;
  /** Dirección del rayado: las piezas vecinas llevan rayados distintos, como en un plano técnico. */
  readonly hatch: IUniform<Vector2> = { value: new Vector2(1, 1) };
  private readonly mirror: IUniform<number> = { value: 0 };
  /** Centro y radio de la pieza, en sus coordenadas. */
  private readonly ball: IUniform<Vector4> = { value: new Vector4(0, 0, 0, 1) };
  private open: boolean;

  constructor(private shared: SharedUniforms, open: boolean) {
    super({ polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1, side: open ? DoubleSide : FrontSide });
    this.open = open;
  }

  setMirror(on: boolean, around: Sphere | null) {
    this.mirror.value = on ? 1 : 0;
    if (around) this.ball.value.set(around.center.x, around.center.y, around.center.z, Math.max(around.radius, 1e-6));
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
    Object.assign(shader.uniforms, this.shared, { uHatchDir: this.hatch, uMirror: this.mirror, uBall: this.ball });
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nvarying float vWorldZ; varying vec3 vLocal; varying vec3 vLocalN; varying vec3 vNear; uniform vec4 uBall;")
      .replace("#include <project_vertex>", "vLocal = position; vLocalN = normal; vNear = mat3(modelMatrix) * (position - uBall.xyz) / uBall.w;\n#include <project_vertex>\nvWorldZ = (modelMatrix * vec4(transformed, 1.0)).z;");
    let f = shader.fragmentShader
      .replace("#include <common>", `#include <common>
varying float vWorldZ; varying vec3 vLocal; varying vec3 vLocalN; varying vec3 vNear; uniform float uDetail; uniform float uMirror;
${ROOM}
float a3dHash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float a3dNoise(vec3 x) {
  vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(a3dHash(i), a3dHash(i + vec3(1, 0, 0)), f.x), mix(a3dHash(i + vec3(0, 1, 0)), a3dHash(i + vec3(1, 1, 0)), f.x), f.y),
    mix(mix(a3dHash(i + vec3(0, 0, 1)), a3dHash(i + vec3(1, 0, 1)), f.x), mix(a3dHash(i + vec3(0, 1, 1)), a3dHash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
uniform float uSweep; uniform float uBand; uniform vec3 uSolid;
uniform float uBias; uniform mat4 uProjection; uniform float uHatch; uniform vec2 uHatchDir;
${HATCHED}`)
      .replace("#include <envmap_physical_pars_fragment>", ShaderChunk.envmap_physical_pars_fragment.replace(REFLECTED, NEAR))
      .replace("#include <color_fragment>", `#include <color_fragment>
float a3dSolid = smoothstep(uSweep - uBand, uSweep + uBand, vWorldZ);
diffuseColor.rgb = mix(diffuseColor.rgb, uSolid, a3dSolid);`)
      .replace("#include <metalnessmap_fragment>", `#include <metalnessmap_fragment>
roughnessFactor = mix(roughnessFactor, 0.6, a3dSolid);
metalnessFactor = mix(metalnessFactor, 0.0, a3dSolid);
totalEmissiveRadiance += vec3(0.22) * (4.0 * a3dSolid * (1.0 - a3dSolid));
float a3dGrain = 0.5;
if (uDetail > 0.0) {
  // Pequeñas diferencias de brillo y de tono: manos, aceite y mecanizado. Sin ellas, cualquier pieza parece de plástico.
  float smudge = a3dNoise(vLocal * 0.09 + 3.0) * 0.6 + a3dNoise(vLocal * 0.31) * 0.4;
  a3dGrain = a3dNoise(vLocal * 3.1) * 0.5 + a3dNoise(vLocal * 6.7) * 0.5;
  roughnessFactor = clamp(roughnessFactor + uDetail * (0.24 * (smudge - 0.5) + 0.1 * (a3dGrain - 0.5)), 0.08, 1.0);
  diffuseColor.rgb *= 1.0 + uDetail * (0.16 * (smudge - 0.5) + 0.1 * (a3dGrain - 0.5) * roughnessFactor);
}`)
      .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
if (uDetail > 0.0) {
  vec3 sx = dFdx(-vViewPosition), sy = dFdy(-vViewPosition), r1 = cross(sy, normal), r2 = cross(normal, sx);
  float det = dot(sx, r1) * faceDirection, h = a3dGrain * 0.05 * roughnessFactor * (1.0 - smoothstep(0.12, 0.5, length(sx)));
  normal = normalize(abs(det) * normal - uDetail * sign(det) * (dFdx(h) * r1 + dFdy(h) * r2));
}`);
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
  outgoingLight = ${hatched} + totalEmissiveRadiance;
  diffuseColor.a = 1.0; // El corte se ve macizo también en una pieza translúcida
}
#include <opaque_fragment>`);
    }
    shader.fragmentShader = f;
  }
}
