/** Contorno de lo seleccionado y de lo que está bajo el puntero. Se ve también a través de otras piezas. */
import {
  AddEquation, type BufferGeometry, type Camera, Color, CustomBlending, DoubleSide, Matrix4, Mesh, MeshBasicMaterial, OneFactor, OneMinusSrcAlphaFactor,
  type Plane, Scene, ShaderMaterial, Vector2, WebGLRenderTarget, type WebGLRenderer,
} from "three";
import { FullScreenQuad } from "three/addons/postprocessing/Pass.js";

export interface OutlineItem { geometry: BufferGeometry; matrix: Matrix4; hover: boolean }

export class Outline {
  private scene = new Scene();
  private pool: Mesh[] = [];
  private used = 0;
  private target = new WebGLRenderTarget(1, 1, { depthBuffer: false, samples: 4 });
  private select = this.mask(0xff0000);
  private hover = this.mask(0x00ff00);
  private quad = new FullScreenQuad(new ShaderMaterial({
    transparent: true, depthTest: false, depthWrite: false, toneMapped: false,
    blending: CustomBlending, blendEquation: AddEquation, blendSrc: OneFactor, blendDst: OneMinusSrcAlphaFactor,
    uniforms: { map: { value: null }, texel: { value: new Vector2() }, radius: { value: 2 }, color: { value: new Color() }, halo: { value: new Color() } },
    vertexShader: "varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }",
    fragmentShader: `varying vec2 vUv; uniform sampler2D map; uniform vec2 texel; uniform float radius; uniform vec3 color; uniform vec3 halo;
void main() {
  vec2 inside = texture2D(map, vUv).rg, near = vec2(0.0), far = vec2(0.0);
  for (int i = 0; i < 12; i++) {
    float a = float(i) * 0.5235988; vec2 d = vec2(cos(a), sin(a)) * texel;
    near = max(near, texture2D(map, vUv + d * radius * 0.55).rg);
    far += texture2D(map, vUv + d * radius).rg;
  }
  vec2 edge = clamp(max(near, far / 5.0), 0.0, 1.0) * (1.0 - inside);
  float s = edge.r, h = edge.g * (1.0 - max(inside.r, s)) * 0.6;
  float a = max(s, h);
  gl_FragColor = vec4((s >= h ? color : halo) * a, a);
}`,
  }));

  private mask(color: number) {
    return new MeshBasicMaterial({ color, side: DoubleSide, depthTest: false, depthWrite: false, toneMapped: false, transparent: true,
      blending: CustomBlending, blendEquation: AddEquation, blendSrc: OneFactor, blendDst: OneFactor });
  }

  get empty() { return this.used === 0; }

  setColor(accent: Color, width: number) {
    const u = (this.quad.material as ShaderMaterial).uniforms;
    u.color!.value = accent.clone().convertLinearToSRGB();
    u.halo!.value = u.color!.value;
    u.radius!.value = width;
  }

  setItems(items: OutlineItem[]) {
    while (this.pool.length < items.length) {
      const m = new Mesh();
      m.matrixAutoUpdate = false;
      m.matrixWorldAutoUpdate = false;
      m.frustumCulled = false;
      this.pool.push(m);
      this.scene.add(m);
    }
    this.pool.forEach((m, i) => {
      const item = items[i];
      m.visible = item !== undefined;
      if (!item) return;
      m.geometry = item.geometry;
      m.material = item.hover ? this.hover : this.select;
      m.matrixWorld = item.matrix;
    });
    this.used = items.length;
  }

  setSection(plane: Plane | null) {
    this.select.clippingPlanes = this.hover.clippingPlanes = plane ? [plane] : null;
  }

  render(renderer: WebGLRenderer, camera: Camera) {
    const size = renderer.getDrawingBufferSize(new Vector2());
    if (this.target.width !== size.x || this.target.height !== size.y) this.target.setSize(size.x, size.y);
    const color = renderer.getClearColor(new Color()), alpha = renderer.getClearAlpha(), auto = renderer.autoClear, shadows = renderer.shadowMap.enabled;
    renderer.shadowMap.enabled = false;
    renderer.setClearColor(0x000000, 0);
    renderer.setRenderTarget(this.target);
    renderer.clear();
    renderer.render(this.scene, camera);
    renderer.setRenderTarget(null);
    const u = (this.quad.material as ShaderMaterial).uniforms;
    u.map!.value = this.target.texture;
    u.texel!.value.set(1 / size.x, 1 / size.y);
    renderer.autoClear = false;
    this.quad.render(renderer);
    renderer.autoClear = auto;
    renderer.shadowMap.enabled = shadows;
    renderer.setClearColor(color, alpha);
  }

  dispose() {
    this.target.dispose(); this.select.dispose(); this.hover.dispose();
    (this.quad.material as ShaderMaterial).dispose(); this.quad.dispose();
  }
}
