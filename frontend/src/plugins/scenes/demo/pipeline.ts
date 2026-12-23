/** Dibujo de la demo: la escena en alto rango, sombra ambiental en los rincones, profundidad de campo, un poco de halo y el revelado final. */
import {
  type Camera, DepthTexture, FloatType, GLSL3, HalfFloatType, LinearFilter, Matrix4, NearestFilter, NoBlending, type PerspectiveCamera, RawShaderMaterial, RedFormat, type Scene, ShaderMaterial,
  type Texture, UnsignedIntType, Vector2, type WebGLRenderer, WebGLRenderTarget,
} from "three";
import { FullScreenQuad } from "three/addons/postprocessing/Pass.js";

const vertex = "in vec3 position; in vec2 uv; out vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }";
const DEPTH = `
uniform highp sampler2D depth; uniform mat4 unproject; uniform vec2 range;
float viewZ(vec2 uv) { float d = texture(depth, uv).r; return range.x * range.y / (range.y - d * (range.y - range.x)); }
vec3 viewAt(vec2 uv, float z) { vec4 p = unproject * vec4(uv * 2.0 - 1.0, 0.5, 1.0); vec3 r = p.xyz / p.w; return r * (z / -r.z); }`;

const pass = (fragmentShader: string, uniforms: Record<string, { value: unknown }>) =>
  new FullScreenQuad(new RawShaderMaterial({ glslVersion: GLSL3, depthTest: false, depthWrite: false, blending: NoBlending, uniforms, vertexShader: vertex, fragmentShader: `precision highp float; in vec2 vUv; ${fragmentShader}` }));

export class Pipeline {
  /** Con `lean`, sin sombra ambiental y con menos muestras: para equipos lentos. */
  lean = false;
  private depth = new DepthTexture(1, 1, UnsignedIntType);
  private main = new WebGLRenderTarget(1, 1, { type: HalfFloatType, samples: 4, depthTexture: this.depth });
  private ao = [0, 1].map(() => new WebGLRenderTarget(1, 1, { format: RedFormat, depthBuffer: false, minFilter: LinearFilter }));
  private half = [0, 1].map(() => new WebGLRenderTarget(1, 1, { type: HalfFloatType, depthBuffer: false }));
  private glow = [0, 1].map(() => new WebGLRenderTarget(1, 1, { type: HalfFloatType, depthBuffer: false }));
  private lens = { depth: { value: this.depth as Texture }, unproject: { value: new Matrix4() }, range: { value: new Vector2() }, texel: { value: new Vector2() }, focus: { value: 500 }, aperture: { value: 0 } };

  private occlusion = pass(`${DEPTH} uniform vec2 texel; uniform float radius; uniform mat4 project; out float o;
void main() {
  float z = viewZ(vUv);
  if (z > range.y * 0.98) { o = 1.0; return; }
  vec3 p = viewAt(vUv, z);
  vec2 dx = vec2(texel.x, 0.0), dy = vec2(0.0, texel.y);
  vec3 r = viewAt(vUv + dx, viewZ(vUv + dx)) - p, l = p - viewAt(vUv - dx, viewZ(vUv - dx)), u = viewAt(vUv + dy, viewZ(vUv + dy)) - p, d = p - viewAt(vUv - dy, viewZ(vUv - dy));
  vec3 n = normalize(cross(abs(r.z) < abs(l.z) ? r : l, abs(u.z) < abs(d.z) ? u : d));
  float noise = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))), sum = 0.0;
  // Dos escalas: el hueco fino donde una pieza apoya en otra y el rincón ancho.
  for (int i = 0; i < 10; i++) {
    float t = (float(i) + 0.5) / 10.0, a = (float(i) + noise) * 2.3999632, R = radius * mix(0.12, 1.0, t * t);
    vec2 q = vUv + vec2(cos(a), sin(a)) * R * vec2(project[0][0], project[1][1]) * 0.5 / z;
    vec3 v = viewAt(q, viewZ(q)) - p;
    float vv = dot(v, v), vn = dot(v, n) - 0.0012 * z;
    sum += max(vn, 0.0) / (sqrt(vv) + 0.02) * (1.0 - smoothstep(R * 0.6, R * 1.9, sqrt(vv)));
  }
  o = clamp(1.0 - 1.7 * sum / 10.0, 0.0, 1.0);
}`, { ...this.lens, radius: { value: 34 }, project: { value: new Matrix4() } });

  private smooth = pass(`${DEPTH} uniform sampler2D map; uniform vec2 delta; out float o;
void main() {
  float z = viewZ(vUv), s = 0.0, w = 0.0;
  for (int i = -4; i <= 4; i++) { vec2 q = vUv + delta * float(i); float k = exp(-float(i * i) * 0.12) * exp(-abs(viewZ(q) - z) * 0.35); s += texture(map, q).r * k; w += k; }
  o = s / w;
}`, { ...this.lens, map: { value: null }, delta: { value: new Vector2() } });

  /** Mitad de resolución: color ya con sombra ambiental y, en alfa, cuánto se desenfoca (0–1, con signo hacia delante). */
  private shrink = pass(`${DEPTH} uniform sampler2D map; uniform sampler2D ao; uniform vec2 texel; uniform float focus; uniform float aperture; uniform float occlude; out vec4 o;
float blur(float z) { return clamp(aperture * (1.0 / focus - 1.0 / z), -1.0, 1.0); }
void main() {
  vec2 h = texel * 0.5; vec3 c = vec3(0.0); float w = 0.0;
  for (int i = 0; i < 4; i++) { vec3 s = min(texture(map, vUv + h * vec2(i & 1, i >> 1) * 2.0 - h).rgb, vec3(12.0)); float k = 1.0 / (1.0 + max(s.r, max(s.g, s.b))); c += s * k; w += k; }
  o = vec4(c / w * mix(1.0, texture(ao, vUv).r, occlude), blur(viewZ(vUv)));
}`, { ...this.lens, map: { value: null }, ao: { value: null }, occlude: { value: 1 } });

  private bokeh = pass(`uniform sampler2D map; uniform vec2 texel; uniform float size; uniform int taps; out vec4 o;
void main() {
  vec4 c = texture(map, vUv); float mine = abs(c.a) * size, noise = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) * 6.2831;
  vec3 s = c.rgb; float w = 1.0, front = 0.0;
  for (int i = 1; i < taps; i++) {
    float r = sqrt(float(i) / float(taps)) * size, a = float(i) * 2.3999632 + noise * 0.25;
    vec4 q = texture(map, vUv + vec2(cos(a), sin(a)) * r * texel);
    float far = abs(q.a) * size;
    // Una muestra enfocada no ensucia el fondo, y una del fondo no invade lo enfocado.
    float k = smoothstep(r - 1.0, r + 1.0, q.a > c.a ? min(far, max(mine, 0.0)) : far);
    s += q.rgb * k; w += k; front += q.a < 0.0 && q.a < c.a ? k : 0.0;
  }
  o = vec4(s / w, max(abs(c.a), min(front / float(taps) * 2.0, 1.0)));
}`, { map: { value: null }, texel: { value: new Vector2() }, size: { value: 10 }, taps: { value: 40 } });

  private spread = pass(`uniform sampler2D map; uniform vec2 delta; uniform float cut; out vec4 o;
void main() {
  vec3 s = vec3(0.0); float w = 0.0;
  for (int i = -6; i <= 6; i++) { float k = exp(-float(i * i) * 0.09); vec3 c = texture(map, vUv + delta * float(i)).rgb; s += (cut > 0.0 ? max(c - cut, 0.0) : c) * k; w += k; }
  o = vec4(s / w, 1.0);
}`, { map: { value: null }, delta: { value: new Vector2() }, cut: { value: 0 } });

  private develop = new FullScreenQuad(new ShaderMaterial({
    depthTest: false, depthWrite: false, blending: NoBlending,
    uniforms: { map: { value: null }, soft: { value: null }, glow: { value: null }, ao: { value: null }, occlude: { value: 1 }, texel: { value: new Vector2() }, aspect: { value: 1.6 } },
    vertexShader: "varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }",
    fragmentShader: `varying vec2 vUv; uniform sampler2D map; uniform sampler2D soft; uniform sampler2D glow; uniform sampler2D ao; uniform float occlude; uniform vec2 texel; uniform float aspect;
void main() {
  vec3 sharp = texture2D(map, vUv).rgb * mix(1.0, texture2D(ao, vUv).r, occlude);
  vec4 blurred = texture2D(soft, vUv);
  vec3 c = mix(sharp, blurred.rgb, smoothstep(0.04, 0.22, blurred.a)) + texture2D(glow, vUv).rgb * 0.35;
  vec2 p = (vUv - 0.5) * vec2(aspect, 1.0);
  c *= 1.0 - 0.3 * smoothstep(0.35, 1.15, length(p));
  gl_FragColor = vec4(c, 1.0);
  #include <tonemapping_fragment>
  gl_FragColor.rgb = clamp(gl_FragColor.rgb, 0.0, 1.0);
  // Curva suave de revelado: sombras con cuerpo y blancos que no se queman.
  gl_FragColor.rgb = mix(gl_FragColor.rgb, gl_FragColor.rgb * gl_FragColor.rgb * (3.0 - 2.0 * gl_FragColor.rgb), 0.12);
  #include <colorspace_fragment>
  gl_FragColor.rgb += (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) / 190.0;
}`,
  }));

  constructor() {
    this.depth.type = FloatType;
    this.depth.minFilter = this.depth.magFilter = NearestFilter;
  }

  private resize(w: number, h: number) {
    if (this.main.width === w && this.main.height === h) return;
    this.main.setSize(w, h);
    const a = Math.ceil(w / 2), b = Math.ceil(h / 2);
    for (const t of [...this.ao, ...this.half]) t.setSize(a, b);
    for (const t of this.glow) t.setSize(Math.ceil(w / 8), Math.ceil(h / 8));
  }

  render(renderer: WebGLRenderer, scene: Scene, camera: Camera, focus: number, aperture: number) {
    const size = renderer.getDrawingBufferSize(new Vector2()), cam = camera as PerspectiveCamera, lens = this.lens, out = renderer.getRenderTarget();
    this.resize(size.x, size.y);
    renderer.setRenderTarget(this.main);
    renderer.render(scene, camera);
    lens.unproject.value.copy(camera.projectionMatrixInverse);
    lens.range.value.set(cam.near, cam.far);
    lens.focus.value = focus;
    // En una cámara sin perspectiva no hay profundidad de campo.
    lens.aperture.value = cam.isPerspectiveCamera ? aperture * focus : 0;
    lens.texel.value.set(1 / size.x, 1 / size.y);
    const run = (quad: FullScreenQuad, target: WebGLRenderTarget | null, set: Record<string, unknown> = {}) => {
      const u = (quad.material as ShaderMaterial).uniforms;
      for (const [k, v] of Object.entries(set)) u[k]!.value = v;
      renderer.setRenderTarget(target);
      quad.render(renderer);
    };
    const [ao0, ao1] = this.ao as [WebGLRenderTarget, WebGLRenderTarget], [h0, h1] = this.half as [WebGLRenderTarget, WebGLRenderTarget], [g0, g1] = this.glow as [WebGLRenderTarget, WebGLRenderTarget];
    const occlude = this.lean || !cam.isPerspectiveCamera ? 0 : 1, texel = new Vector2(1 / h0.width, 1 / h0.height);
    if (occlude) {
      run(this.occlusion, ao0, { project: camera.projectionMatrix });
      run(this.smooth, ao1, { map: ao0.texture, delta: new Vector2(texel.x, 0) });
      run(this.smooth, ao0, { map: ao1.texture, delta: new Vector2(0, texel.y) });
    }
    run(this.shrink, h0, { map: this.main.texture, ao: ao0.texture, occlude });
    run(this.bokeh, h1, { map: h0.texture, texel, size: size.y / 2 * 0.0145, taps: this.lean ? 22 : 40 });
    run(this.spread, g0, { map: h1.texture, delta: new Vector2(1 / g0.width, 0), cut: 1.1 });
    run(this.spread, g1, { map: g0.texture, delta: new Vector2(0, 1 / g0.height), cut: 0 });
    run(this.develop, out, { map: this.main.texture, soft: h1.texture, glow: g1.texture, ao: ao0.texture, occlude, texel, aspect: size.x / size.y });
  }

  dispose() {
    for (const t of [this.main, ...this.ao, ...this.half, ...this.glow]) t.dispose();
    this.depth.dispose();
    for (const q of [this.occlusion, this.smooth, this.shrink, this.bokeh, this.spread, this.develop]) { q.material.dispose(); q.dispose(); }
  }
}
