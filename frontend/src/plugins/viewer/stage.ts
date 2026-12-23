/** Escena three.js. Implementa SceneApi; React solo la monta y le pasa el estado. */
import {
  ACESFilmicToneMapping, Box3, Color, DirectionalLight, GridHelper, Group, HemisphereLight, LineBasicMaterial, LineSegments, Matrix4, Mesh,
  MeshStandardMaterial, type Object3D, PerspectiveCamera, Quaternion, Raycaster, Scene, Vector2, Vector3, WebGLRenderer, WebGLRenderTarget, SRGBColorSpace,
} from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import type { Camera, Part, Pose, Selection } from "../../core/contract.gen";
import { DUR, easeInOutCubic, motionScale } from "../../core/motion";
import type { CaptureOptions, PickHit, SceneApi, Vec3 } from "../../core/scene";
import type { Doc } from "../../core/store";
import { decodeMesh, faceAt, type PartMesh } from "./mesh";

interface Node { group: Group; surface: Mesh; edges: LineSegments; material: MeshStandardMaterial; geometry: string; overlay: boolean }

const css = (name: string) => {
  const el = document.createElement("i");
  el.style.color = `var(${name})`;
  document.body.append(el);
  const ctx = document.createElement("canvas").getContext("2d", { willReadFrequently: true })!;
  ctx.fillStyle = getComputedStyle(el).color;
  ctx.fillRect(0, 0, 1, 1);
  el.remove();
  const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data;
  return new Color().setRGB(r! / 255, g! / 255, b! / 255, SRGBColorSpace);
};

export class Stage implements SceneApi {
  readonly three: SceneApi["three"];
  private scene = new Scene();
  private cam = new PerspectiveCamera(35, 1, 1, 20000);
  private renderer: WebGLRenderer;
  private controls: OrbitControls;
  private root = new Group();
  private layers = new Group();
  private nodes = new Map<string, Node>();
  private meshes = new Map<string, Promise<PartMesh>>();
  private ready = new Map<string, PartMesh>();
  private transient = new Map<string, Pose>();
  private veil = new Map<string, "hidden" | "ghost">();
  private frames = new Set<(dt: number, now: number) => void>();
  private grid?: GridHelper;
  private lineMaterial = new LineBasicMaterial();
  private accent = new Color();
  private raf = 0;
  private last = 0;
  private doc: Doc | null = null;
  private selection: Selection = { parts: [], faces: [] };
  private resize: ResizeObserver;
  private fitted: string | null = null;
  onCamera?: (c: Camera) => void;

  constructor(private host: HTMLElement) {
    this.renderer = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
    this.renderer.toneMapping = ACESFilmicToneMapping;
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    const canvas = this.renderer.domElement;
    canvas.style.cssText = "display:block;width:100%;height:100%;touch-action:none";
    host.append(canvas);
    this.cam.up.set(0, 0, 1);
    this.cam.position.set(260, -320, 220);
    const key = new DirectionalLight(0xffffff, 2.6);
    key.position.set(300, -400, 700);
    const rim = new DirectionalLight(0xdfe9ff, 1.1);
    rim.position.set(-500, 300, 200);
    this.scene.add(new HemisphereLight(0xffffff, 0x9aa3ab, 1.6), key, rim, this.root, this.layers);
    this.controls = new OrbitControls(this.cam, canvas);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.12;
    this.controls.addEventListener("change", () => this.invalidate());
    this.controls.addEventListener("end", () => this.onCamera?.(this.camera()));
    this.three = { scene: this.scene, camera: this.cam, renderer: this.renderer, canvas };
    this.resize = new ResizeObserver(() => this.onResize());
    this.resize.observe(host);
    this.refreshTheme();
    this.onResize();
  }

  dispose() {
    cancelAnimationFrame(this.raf);
    this.resize.disconnect();
    this.controls.dispose();
    for (const m of this.ready.values()) { m.surface.dispose(); m.edges.dispose(); }
    for (const n of this.nodes.values()) n.material.dispose();
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }

  refreshTheme() {
    this.accent = css("--accent");
    this.lineMaterial.color = css("--text");
    this.lineMaterial.transparent = true;
    this.lineMaterial.opacity = 0.55;
    if (this.grid) { this.scene.remove(this.grid); this.grid.dispose(); }
    this.grid = new GridHelper(1000, 100, css("--border-strong"), css("--border"));
    this.grid.rotation.x = Math.PI / 2;
    this.grid.position.z = -0.05;
    this.scene.add(this.grid);
    this.paint();
  }

  /** Aplica el documento. Las piezas nuevas aparecen cuando llega su malla. */
  update(doc: Doc, selection: Selection) {
    this.doc = doc;
    this.selection = selection;
    for (const [id, node] of this.nodes) {
      if (doc.parts[id]?.geometry !== node.geometry) { this.root.remove(node.group); node.material.dispose(); this.nodes.delete(id); }
    }
    for (const part of Object.values(doc.parts)) if (!this.nodes.has(part.id)) void this.load(part);
    this.paint();
    void this.autoFit();
  }

  private async autoFit() {
    const doc = this.doc!;
    if (this.fitted === doc.id || !Object.keys(doc.parts).length) return;
    this.fitted = doc.id;
    await Promise.allSettled(Object.values(doc.parts).map((p) => this.meshes.get(p.geometry)));
    if (this.doc?.id === doc.id) await this.fit(undefined, 0);
  }

  private fetchMesh(id: string): Promise<PartMesh> {
    let p = this.meshes.get(id);
    if (!p) {
      p = fetch(`/api/geometry/${id}/mesh`).then(async (r) => {
        if (!r.ok) throw new Error(`malla ${id}: ${r.status}`);
        const mesh = decodeMesh(await r.arrayBuffer());
        this.ready.set(id, mesh);
        return mesh;
      });
      p.catch(() => this.meshes.delete(id));
      this.meshes.set(id, p);
    }
    return p;
  }

  private async load(part: Part) {
    let mesh: PartMesh;
    try {
      mesh = await this.fetchMesh(part.geometry);
    } catch (e) {
      console.error(e);
      return;
    }
    if (this.doc?.parts[part.id]?.geometry !== part.geometry || this.nodes.has(part.id)) return;
    const material = new MeshStandardMaterial({ polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 });
    const surface = new Mesh(mesh.surface, material);
    const edges = new LineSegments(mesh.edges, this.lineMaterial);
    const group = new Group();
    group.name = part.id;
    surface.userData.part = part.id;
    group.add(surface, edges);
    this.root.add(group);
    this.nodes.set(part.id, { group, surface, edges, material, geometry: part.geometry, overlay: false });
    this.paint();
  }

  private paint() {
    const doc = this.doc;
    if (!doc) return;
    const selected = new Set(this.selection.parts);
    for (const [id, node] of this.nodes) {
      const part = doc.parts[id];
      if (!part) continue;
      const mat = part.material ? doc.materials[part.material] : undefined;
      const veil = this.veil.get(id);
      node.group.visible = part.visible && veil !== "hidden";
      node.material.transparent = veil === "ghost";
      node.material.opacity = veil === "ghost" ? 0.12 : 1;
      node.material.depthWrite = veil !== "ghost";
      node.material.color.set(part.color ?? mat?.color ?? "#9aa3ab");
      node.material.roughness = mat?.roughness ?? 0.5;
      node.material.metalness = (mat?.metalness ?? 0) * 0.35;
      node.material.emissive.copy(this.accent);
      node.material.emissiveIntensity = selected.has(id) ? 0.38 : 0;
      this.place(id);
    }
    this.invalidate();
  }

  private place(id: string) {
    const node = this.nodes.get(id);
    const pose = this.transient.get(id) ?? this.doc?.parts[id]?.pose;
    if (!node || !pose) return;
    node.group.position.fromArray(pose.position ?? [0, 0, 0]);
    node.group.quaternion.fromArray(pose.quat ?? [0, 0, 0, 1]);
  }

  private onResize() {
    const { clientWidth: w, clientHeight: h } = this.host;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    this.cam.aspect = w / h;
    this.cam.updateProjectionMatrix();
    this.renderer.render(this.scene, this.cam);
  }

  private tick = (now: number) => {
    this.raf = 0;
    const dt = Math.min((now - (this.last || now)) / 1000, 0.1);
    for (const fn of [...this.frames]) fn(dt, now);
    this.controls.update();
    this.renderer.render(this.scene, this.cam);
    this.last = this.frames.size ? now : 0;
    if (this.frames.size) this.invalidate();
  };

  // --- SceneApi ---
  invalidate = () => { if (!this.raf) this.raf = requestAnimationFrame(this.tick); };
  partIds = () => [...this.nodes.keys()];
  partObject = (id: string) => this.nodes.get(id)?.group;

  setTransientPose(id: string, pose: Pose | null) {
    if (pose) this.transient.set(id, pose); else this.transient.delete(id);
    this.place(id);
    this.invalidate();
  }

  clearTransientPoses() {
    const ids = [...this.transient.keys()];
    this.transient.clear();
    ids.forEach((id) => this.place(id));
    this.invalidate();
  }

  setTransientVisibility(id: string, state: "hidden" | "ghost" | null) {
    if (state) this.veil.set(id, state); else this.veil.delete(id);
    this.paint();
  }

  clearTransientVisibility() {
    this.veil.clear();
    this.paint();
  }

  setPartOverlay(id: string, overlay: Parameters<SceneApi["setPartOverlay"]>[1]) {
    const node = this.nodes.get(id);
    if (!node) return;
    const base = this.ready.get(node.geometry)!;
    node.surface.geometry = overlay?.geometry ?? base.surface;
    node.surface.material = overlay?.material ?? node.material;
    node.edges.visible = !overlay;
    node.overlay = overlay !== null;
    this.invalidate();
  }

  addLayer(name: string, object: Object3D) {
    object.name ||= name;
    this.layers.add(object);
    this.invalidate();
    return () => { this.layers.remove(object); this.invalidate(); };
  }

  onFrame(fn: (dt: number, now: number) => void) {
    this.frames.add(fn);
    this.invalidate();
    return () => void this.frames.delete(fn);
  }

  private bounds(ids?: string[]): Box3 {
    this.root.updateMatrixWorld(true);
    const box = new Box3();
    for (const id of ids?.length ? ids : this.nodes.keys()) {
      const n = this.nodes.get(id);
      if (!n || !n.group.visible) continue;
      n.surface.geometry.computeBoundingBox();
      box.union(new Box3().copy(n.surface.geometry.boundingBox!).applyMatrix4(n.surface.matrixWorld));
    }
    return box;
  }

  async fit(ids?: string[], ms: number = DUR.camera) {
    const box = this.bounds(ids);
    if (box.isEmpty()) return;
    const center = box.getCenter(new Vector3());
    const radius = Math.max(box.getSize(new Vector3()).length() / 2, 1);
    const half = (this.cam.fov * Math.PI) / 360;
    const distance = (radius * 1.08) / Math.sin(Math.min(half, Math.atan(Math.tan(half) * this.cam.aspect)));
    const dir = this.cam.position.clone().sub(this.controls.target).normalize();
    await this.flyTo({ position: center.clone().addScaledVector(dir, distance).toArray(), target: center.toArray() }, ms);
  }

  flyTo(camera: Partial<Camera>, ms: number = DUR.camera): Promise<void> {
    const p0 = this.cam.position.clone(), t0 = this.controls.target.clone(), f0 = this.cam.fov;
    const p1 = new Vector3(...(camera.position ?? p0.toArray())), t1 = new Vector3(...(camera.target ?? t0.toArray()));
    const f1 = camera.fov ?? f0;
    const total = ms * motionScale();
    return new Promise((resolve) => {
      let elapsed = 0;
      const off = this.onFrame((dt) => {
        elapsed += dt * 1000;
        const k = total ? easeInOutCubic(Math.min(elapsed / total, 1)) : 1;
        // Se interpola la distancia aparte para que la cámara gire alrededor de la pieza en vez de atravesarla.
        const target = t0.clone().lerp(t1, k);
        const a = p0.clone().sub(t0), b = p1.clone().sub(t1);
        const length = a.length() + (b.length() - a.length()) * k;
        const dir = a.normalize().lerp(b.normalize(), k);
        this.cam.position.copy(target).addScaledVector(dir.lengthSq() < 1e-6 ? new Vector3(0, -1, 0) : dir.normalize(), length);
        this.controls.target.copy(target);
        this.cam.fov = f0 + (f1 - f0) * k;
        this.cam.near = Math.max(length / 200, 0.1);
        this.cam.far = length * 60;
        this.cam.updateProjectionMatrix();
        if (k >= 1) { off(); resolve(); }
      });
    });
  }

  camera(): Camera {
    return { position: this.cam.position.toArray(), target: this.controls.target.toArray(), up: [0, 0, 1], fov: this.cam.fov, projection: "perspective" };
  }

  project(point: Vec3) {
    const v = new Vector3(...point).project(this.cam);
    const { clientWidth: w, clientHeight: h } = this.host;
    return { x: ((v.x + 1) / 2) * w, y: ((1 - v.y) / 2) * h, visible: v.z < 1 && Math.abs(v.x) <= 1 && Math.abs(v.y) <= 1 };
  }

  anchor(part: string, face?: string | null): Vec3 | null {
    const node = this.nodes.get(part);
    if (!node) return null;
    node.group.updateMatrixWorld(true);
    const meta = this.doc?.geometries[node.geometry];
    const center = face ? meta?.faces?.find((f) => f.id === face)?.center : undefined;
    if (center) return new Vector3(...center).applyMatrix4(node.group.matrixWorld).toArray();
    return this.bounds([part]).getCenter(new Vector3()).toArray();
  }

  pick(clientX: number, clientY: number): PickHit | null {
    const r = this.renderer.domElement.getBoundingClientRect();
    const ray = new Raycaster();
    ray.setFromCamera(new Vector2(((clientX - r.left) / r.width) * 2 - 1, 1 - ((clientY - r.top) / r.height) * 2), this.cam);
    const hit = ray.intersectObjects([...this.nodes.values()].filter((n) => n.group.visible).map((n) => n.surface), false)[0];
    if (!hit) return null;
    const id = hit.object.userData.part as string;
    const node = this.nodes.get(id)!;
    const normal = hit.face!.normal.clone().transformDirection(hit.object.matrixWorld);
    return { part: id, face: node.overlay ? null : faceAt(this.ready.get(node.geometry)!.faces, hit.faceIndex!), point: hit.point.toArray(), normal: normal.toArray() };
  }

  async capture({ width, height, camera, transparent, layers = true }: CaptureOptions): Promise<Blob> {
    const cam = this.cam.clone();
    if (camera) {
      cam.position.set(...(camera.position ?? cam.position.toArray()));
      cam.up.set(...(camera.up ?? [0, 0, 1]));
      cam.fov = camera.fov ?? cam.fov;
      cam.lookAt(new Vector3(...(camera.target ?? [0, 0, 0])));
    }
    cam.aspect = width / height;
    cam.updateProjectionMatrix();
    cam.updateMatrixWorld(true);
    const target = new WebGLRenderTarget(width, height, { samples: 4, colorSpace: SRGBColorSpace });
    const background = this.scene.background;
    const shown = this.layers.visible;
    if (!transparent) this.scene.background = css("--bg");
    this.layers.visible = layers && shown;
    this.renderer.setRenderTarget(target);
    this.renderer.render(this.scene, cam);
    this.renderer.setRenderTarget(null);
    this.scene.background = background;
    this.layers.visible = shown;
    const pixels = new Uint8Array(width * height * 4);
    await this.renderer.readRenderTargetPixelsAsync(target, 0, 0, width, height, pixels);
    target.dispose();
    const canvas = new OffscreenCanvas(width, height);
    const ctx = canvas.getContext("2d")!;
    const image = ctx.createImageData(width, height);
    for (let y = 0; y < height; y++) image.data.set(pixels.subarray((height - 1 - y) * width * 4, (height - y) * width * 4), y * width * 4);
    ctx.putImageData(image, 0, 0);
    this.invalidate();
    return canvas.convertToBlob({ type: "image/png" });
  }
}

export const poseMatrix = (p: Pose) =>
  new Matrix4().compose(new Vector3(...(p.position ?? [0, 0, 0])), new Quaternion(...(p.quat ?? [0, 0, 0, 1])), new Vector3(1, 1, 1));
