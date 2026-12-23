/** Fondo, plano de trabajo con cuadrícula y sombras de contacto. */
import {
  Color, GLSL3, HalfFloatType, Mesh, NoBlending, OrthographicCamera, PlaneGeometry, RawShaderMaterial, RedFormat, type Scene, ShaderMaterial,
  type Plane, Vector2, Vector3, Vector4, WebGLRenderTarget, type WebGLRenderer,
} from "three";
import type { Box3 } from "three";
import { FullScreenQuad } from "three/addons/postprocessing/Pass.js";

/** Capa de three.js con las superficies que proyectan sombra de contacto. */
export const CASTER_LAYER = 2;

const linear = (hex: string) => new Color(hex);
const encoded = (c: Color) => c.clone().convertLinearToSRGB();

/** Fondo a pantalla completa, con tramado para que el cambio de tono no haga bandas. */
export class Backdrop {
  readonly mesh: Mesh<PlaneGeometry, ShaderMaterial>;
  constructor() {
    this.mesh = new Mesh(new PlaneGeometry(2, 2), new ShaderMaterial({
      depthTest: false, depthWrite: false,
      uniforms: { top: { value: new Color() }, middle: { value: new Color() }, bottom: { value: new Color() }, aspect: { value: 1 } },
      vertexShader: "varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 1.0, 1.0); }",
      fragmentShader: `varying vec2 vUv; uniform vec3 top; uniform vec3 middle; uniform vec3 bottom; uniform float aspect;
void main() {
  vec3 c = vUv.y > 0.5 ? mix(middle, top, smoothstep(0.5, 1.0, vUv.y)) : mix(bottom, middle, smoothstep(0.0, 0.5, vUv.y));
  vec2 p = (vUv - vec2(0.5, 0.52)) * vec2(aspect, 1.0);
  c *= 1.045 - 0.13 * smoothstep(0.15, 1.15, length(p));
  float n = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
  gl_FragColor = vec4(c + (n - 0.5) / 255.0, 1.0);
}`,
    }));
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = -1000;
  }
  set(top: string, middle: string, bottom: string) {
    const u = this.mesh.material.uniforms;
    u.top!.value = encoded(linear(top)); u.middle!.value = encoded(linear(middle)); u.bottom!.value = encoded(linear(bottom));
  }
  dispose() { this.mesh.geometry.dispose(); this.mesh.material.dispose(); }
}

/** Paso de la cuadrícula para una distancia de cámara: siempre una potencia de diez, con fundido hacia la siguiente. */
export function gridScale(distance: number): { step: number; fade: number } {
  const x = Math.log10(Math.max(distance, 1e-6) / 32);
  const n = Math.floor(x);
  return { step: 10 ** n, fade: x - n };
}

/** Plano Z = 0 sin límites visibles: se apaga con la distancia. */
export class WorkPlane {
  readonly mesh: Mesh<PlaneGeometry, ShaderMaterial>;
  constructor() {
    this.mesh = new Mesh(new PlaneGeometry(2, 2), new ShaderMaterial({
      transparent: true, depthWrite: false, side: 2,
      uniforms: {
        ink: { value: new Color() }, strength: { value: 0.4 }, step: { value: 10 }, fade: { value: 0 }, center: { value: new Vector2() }, radius: { value: 500 },
        axisX: { value: new Color("#c8413b") }, axisY: { value: new Color("#4d8f3a") }, lines: { value: 1 },
        table: { value: new Color() }, tableAlpha: { value: 0 }, speckle: { value: 0 },
      },
      vertexShader: `varying vec3 vWorld; uniform vec2 center; uniform float radius;
void main() { vWorld = vec3(position.xy * radius + center, 0.0); gl_Position = projectionMatrix * viewMatrix * vec4(vWorld.xy, modelMatrix[3].z, 1.0); }`,
      fragmentShader: `varying vec3 vWorld;
uniform vec3 ink; uniform float strength; uniform float step; uniform float fade; uniform vec2 center; uniform float radius; uniform float lines;
uniform vec3 axisX; uniform vec3 axisY; uniform vec3 table; uniform float tableAlpha; uniform float speckle;
float grid(float size, float width) {
  vec2 q = vWorld.xy / size;
  vec2 w = fwidth(q);
  vec2 d = abs(fract(q - 0.5) - 0.5) / max(w, 1e-6);
  // Cuando las celdas son más finas que un píxel, la línea se funde en vez de hacer muaré.
  vec2 keep = 1.0 - smoothstep(0.25, 0.6, w);
  vec2 l = (1.0 - smoothstep(width - 0.5, width + 0.6, d)) * keep;
  return max(l.x, l.y);
}
float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
void main() {
  float r = length(vWorld.xy - center) / radius;
  float haze = 1.0 - smoothstep(0.12, 0.92, r);
  float minor = grid(step, 0.5) * (1.0 - fade) * 0.55;
  float major = grid(step * 10.0, 0.6);
  float line = max(minor, major * mix(1.0, 0.72, fade)) * lines;
  vec2 a = abs(vWorld.xy) / max(fwidth(vWorld.xy), 1e-6);
  float ax = (1.0 - smoothstep(0.7, 1.7, a.y)) * lines, ay = (1.0 - smoothstep(0.7, 1.7, a.x)) * lines;
  vec3 stone = table;
  if (speckle > 0.0) {
    vec2 cell = vWorld.xy / (step * 0.09);
    float fine = 1.0 - smoothstep(0.35, 1.1, max(fwidth(cell.x), fwidth(cell.y)));
    float n = hash(floor(cell)), m = hash(floor(cell * 0.41) + 7.0);
    stone *= 1.0 + fine * speckle * ((n - 0.5) * 0.34 + (m > 0.93 ? 0.5 : 0.0) - (m < 0.08 ? 0.35 : 0.0));
  }
  float solid = tableAlpha * (1.0 - smoothstep(0.1, 0.62, r));
  vec4 c = vec4(stone, solid);
  float la = line * strength * haze;
  c = vec4(mix(c.rgb, ink, la / max(la + c.a * (1.0 - la), 1e-4)), la + c.a * (1.0 - la));
  float axis = max(ax, ay) * 0.75 * haze;
  c = vec4(mix(c.rgb, ax >= ay ? axisX : axisY, axis), max(c.a, axis));
  if (c.a < 0.003) discard;
  gl_FragColor = c;
}`,
    }));
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = -20;
  }
  get uniforms() { return this.mesh.material.uniforms; }
  set(ink: string, strength: number, table?: string, tableAlpha = 0, speckle = false) {
    const u = this.uniforms;
    u.ink!.value = encoded(linear(ink)); u.strength!.value = strength;
    u.table!.value = encoded(linear(table ?? "#000000")); u.tableAlpha!.value = tableAlpha; u.speckle!.value = speckle ? 1 : 0;
    u.axisX!.value = encoded(linear("#c8413b")); u.axisY!.value = encoded(linear("#4d8f3a"));
  }
  follow(target: Vector3, distance: number) {
    const { step, fade } = gridScale(distance);
    const u = this.uniforms;
    u.step!.value = step; u.fade!.value = fade;
    u.center!.value.set(target.x, target.y);
    u.radius!.value = distance * 3.2;
    return step;
  }
  dispose() { this.mesh.geometry.dispose(); this.mesh.material.dispose(); }
}

const SIZE = 512;
const quadVertex = "in vec3 position; in vec2 uv; out vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }";

/** Sombra de contacto: se mira la pieza desde abajo, se guarda lo cerca que está del suelo y se difumina. */
export class ContactShadow {
  readonly mesh: Mesh<PlaneGeometry, ShaderMaterial>;
  private camera = new OrthographicCamera(-1, 1, 1, -1, 0, 1);
  private targets = [0, 1, 2].map(() => new WebGLRenderTarget(SIZE, SIZE, { type: HalfFloatType, format: RedFormat, depthBuffer: true }));
  private caster = new RawShaderMaterial({
    glslVersion: GLSL3, side: 2, blending: NoBlending,
    uniforms: { cut: { value: new Vector4(0, 0, 0, 1) } },
    vertexShader: "uniform mat4 projectionMatrix, modelViewMatrix, modelMatrix; uniform vec4 cut; in vec3 position; out float vNear; out float vCut; void main() { vCut = dot(modelMatrix * vec4(position, 1.0), cut); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); vNear = 1.0 - (gl_Position.z * 0.5 + 0.5); }",
    fragmentShader: "precision highp float; in float vNear; in float vCut; out vec4 o; void main() { if (vCut < 0.0) discard; o = vec4(clamp(vNear, 0.0, 1.0), 0.0, 0.0, 1.0); }",
  });
  private blur = new FullScreenQuad(new RawShaderMaterial({
    glslVersion: GLSL3, depthTest: false, depthWrite: false, blending: NoBlending,
    uniforms: { map: { value: null }, delta: { value: new Vector2() }, power: { value: 1 } }, vertexShader: quadVertex,
    fragmentShader: `precision highp float; in vec2 vUv; out vec4 o; uniform sampler2D map; uniform vec2 delta; uniform float power;
void main() { float s = 0.0, t = 0.0; for (int i = -12; i <= 12; i++) { float x = float(i) / 12.0; float w = exp(-4.5 * x * x); s += pow(texture(map, vUv + delta * x).r, power) * w; t += w; } o = vec4(s / t, 0.0, 0.0, 1.0); }`,
  }));

  constructor() {
    this.camera.layers.set(CASTER_LAYER);
    this.mesh = new Mesh(new PlaneGeometry(1, 1), new ShaderMaterial({
      transparent: true, depthWrite: false,
      uniforms: { near: { value: null }, wide: { value: null }, strength: { value: 0.5 }, region: { value: new Vector4(-1e9, -1e9, 1e9, 1e9) } },
      vertexShader: "varying vec2 vUv; varying vec2 vAt; void main() { vUv = uv; vAt = (modelMatrix * vec4(position, 1.0)).xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
      fragmentShader: `varying vec2 vUv; varying vec2 vAt; uniform vec4 region; uniform sampler2D near; uniform sampler2D wide; uniform float strength;
void main() {
  if (vAt.x < region.x || vAt.y < region.y || vAt.x > region.z || vAt.y > region.w) discard;
  vec2 uv = vec2(vUv.x, vUv.y);
  float a = 1.0 - (1.0 - 0.62 * texture2D(near, uv).r) * (1.0 - 0.75 * texture2D(wide, uv).r);
  vec2 e = abs(vUv - 0.5) * 2.0; a *= 1.0 - smoothstep(0.85, 1.0, max(e.x, e.y));
  gl_FragColor = vec4(0.015, 0.02, 0.025, a * strength);
}`,
    }));
    this.mesh.renderOrder = -10;
    this.mesh.material.uniforms.near!.value = this.targets[1]!.texture;
    this.mesh.material.uniforms.wide!.value = this.targets[2]!.texture;
  }

  /** La sombra no pasa del borde de lo que la recibe: [x mínima, y mínima, x máxima, y máxima], mm. */
  limit(region: [number, number, number, number] | null) {
    (this.mesh.material.uniforms.region!.value as Vector4).set(...(region ?? ([-1e9, -1e9, 1e9, 1e9] as const)));
  }

  /** Solo hace falta al cambiar la escena, no al mover la cámara. */
  update(renderer: WebGLRenderer, scene: Scene, box: Box3, cut: Plane | null) {
    const c4 = this.caster.uniforms.cut!.value as Vector4;
    if (cut) c4.set(cut.normal.x, cut.normal.y, cut.normal.z, cut.constant); else c4.set(0, 0, 0, 1);
    const size = box.getSize(new Vector3()), c = box.getCenter(new Vector3());
    const extent = Math.max(size.x, size.y, size.z * 0.4, 1e-3) * 1.7;
    const depth = Math.max(Math.min(size.z, Math.max(size.x, size.y) * 0.5), extent * 0.02);
    const floor = box.min.z - extent * 0.0008;
    // Se mira hacia arriba: X se conserva y el eje vertical de la imagen es -Y, igual que la V del plano reflejada.
    this.camera.left = -extent / 2; this.camera.right = extent / 2; this.camera.top = extent / 2; this.camera.bottom = -extent / 2;
    this.camera.near = 0; this.camera.far = depth;
    this.camera.position.set(c.x, c.y, floor);
    this.camera.up.set(0, 1, 0);
    this.camera.lookAt(c.x, c.y, floor + 1);
    this.camera.updateProjectionMatrix();
    this.camera.updateMatrixWorld(true);
    this.mesh.position.set(c.x, c.y, floor);
    // Vista desde abajo la imagen sale reflejada en X. three ya invierte el sentido de las caras con escala negativa.
    this.mesh.scale.set(-extent, extent, 1);
    const [raw, near, wide] = this.targets as [WebGLRenderTarget, WebGLRenderTarget, WebGLRenderTarget];
    const target = renderer.getRenderTarget(), shadows = renderer.shadowMap.enabled, color = renderer.getClearColor(new Color()), alpha = renderer.getClearAlpha();
    renderer.shadowMap.enabled = false;
    renderer.setClearColor(0x000000, 0);
    scene.overrideMaterial = this.caster;
    renderer.setRenderTarget(raw);
    renderer.clear();
    renderer.render(scene, this.camera);
    scene.overrideMaterial = null;
    const u = (this.blur.material as RawShaderMaterial).uniforms;
    const pass = (from: WebGLRenderTarget, to: WebGLRenderTarget, x: number, y: number, power: number) => {
      u.map!.value = from.texture; u.delta!.value.set(x, y); u.power!.value = power;
      renderer.setRenderTarget(to);
      this.blur.render(renderer);
    };
    // Primero la amplia, usando `near` como auxiliar; luego la de contacto, que exige estar casi tocando.
    pass(raw, near, 0.1, 0, 1.6); pass(near, wide, 0, 0.1, 1);
    pass(raw, near, 0.014, 0, 14);
    pass(near, raw, 0, 0.014, 1);
    this.mesh.material.uniforms.near!.value = raw.texture;
    renderer.setRenderTarget(target);
    renderer.shadowMap.enabled = shadows;
    renderer.setClearColor(color, alpha);
  }

  dispose() {
    this.targets.forEach((t) => t.dispose());
    this.caster.dispose(); (this.blur.material as RawShaderMaterial).dispose(); this.blur.dispose();
    this.mesh.geometry.dispose(); this.mesh.material.dispose();
  }
}
