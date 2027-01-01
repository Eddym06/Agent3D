/** Escena three.js. Implementa SceneApi; React solo la monta y le pasa el estado. */
import {
  Box3, BufferAttribute, BufferGeometry, Color, DirectionalLight, DoubleSide, Euler, Group, LineBasicMaterial, LineLoop, LineSegments, type Material, Matrix4, Mesh,
  MeshBasicMaterial, NeutralToneMapping, type Object3D, PCFShadowMap, Plane, Quaternion, Ray, Scene, Sphere, Spherical, SRGBColorSpace, type Texture, type ToneMapping, Vector2, Vector3, WebGLRenderer, PerspectiveCamera} from "three";
import type { Camera, Part, Pose, Selection, Session } from "../../core/contract.gen";
import { lookOf } from "../../core/finish";
import { DUR, easeInOutCubic, easeOutExpo, motionScale } from "../../core/motion";
import type { CaptureOptions, Film, PickHit, SceneApi, Vec3 } from "../../core/scene";
import type { Doc } from "../../core/store";
import { blendCamera, CameraRig, fitBox, halfHeight, setDepth, type ViewCamera, VIEWS, type ViewName } from "./cameras";
import { buildReflections, environment } from "./environments";
import { explodeOffsets, type Offset, stagger } from "./explode";
import { Backdrop, CASTER_LAYER, ContactShadow, WorkPlane } from "./ground";
import { decodeMesh, faceAt, type PartMesh, unusedMeshes } from "./mesh";
import { threaded, threadOf } from "./thread";
import { Outline, type OutlineItem } from "./outline";
import { firstHit, warm } from "./pick";
import { type Capped, Caps } from "./caps";
import { sharedUniforms, SurfaceMaterial } from "./surface";

type Veil = "hidden" | "ghost" | "pending";
const faint = (v: Veil | undefined) => v === "ghost" || v === "pending";
/** Un lugar con su propia luz y su propia forma de dibujar (la demo en vivo). Mientras está, el entorno del visor se aparta. */
export interface Studio {
  environment: Texture; intensity: number; /** Giro del mapa de luz. */ turn: Euler; exposure: number; toneMapping: ToneMapping;
  key: { from: [number, number, number]; color: string; power: number; /** Suavidad de la sombra, en texels. */ blur: number };
  /** Zona que alumbra la luz con sombras. */
  region: Box3;
  /** Lo que se resalta además de las piezas. */
  outline: OutlineItem | null;
  /** Límites de la cámara: inclinación máxima, giro a cada lado (radianes) y distancia, mm. */
  reach: { tilt: [number, number]; turn: [number, number]; distance: [number, number] };
  /** Parte de la resolución a la que se dibuja. */
  scale: number;
  render(renderer: WebGLRenderer, scene: Scene, camera: ViewCamera, focus: number): void;
}
/** Lo que una capa declara en `userData.stand` cuando trae su propio decorado (las escenas de uso). */
export interface Stand { /** Superficie donde se apoya el conjunto; null si no pone ninguna. */ ground: Box3 | null; /** Todo lo que se mueve. */ reach: Box3; /** Hay que rehacer las sombras. */ moved: boolean; studio?: Studio }
interface Node { group: Group; surface: Mesh; edges: LineSegments; material: SurfaceMaterial; geometry: string; overlay: boolean; /** Tornillos y tuercas: la misma pieza con su rosca, solo para verla. */ thread: Mesh | null }
export type Look = Pick<Session, "environment" | "finish" | "edges" | "shadows" | "grid" | "explode" | "section">;

/** Rayados del corte: ángulo y paso. Se reparten por orden de pieza para que dos vecinas no coincidan. */
const HATCHES: [number, number][] = [[1, 1], [1, -1], [0.45, 1.33], [1.33, -0.45], [0, 1.41], [1.33, 0.45], [0.45, -1.33]];

/** Color de un token de la interfaz, ya resuelto para el tema actual. */
export const css = (name: string) => {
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
  /** Tras cada fotograma en que la cámara pudo moverse. Lo usan el cubo de orientación y la escala. */
  onView?: (camera: ViewCamera, gridStep: number) => void;
  /** El usuario movió la cámara. */
  onCamera?: (c: Camera) => void;

  private scene = new Scene();
  private renderer: WebGLRenderer;
  private rig: CameraRig;
  private root = new Group();
  private layers = new Group();
  private backdrop = new Backdrop();
  private plane = new WorkPlane();
  private contact = new ContactShadow();
  private outline = new Outline();
  private key = new DirectionalLight();
  private rim = new DirectionalLight();
  private uniforms = sharedUniforms();
  private lines = new LineBasicMaterial({ transparent: true });
  private linesSelected = new LineBasicMaterial({ transparent: true, opacity: 0.9 });
  private faceFill = new MeshBasicMaterial({ transparent: true, opacity: 0.62, side: DoubleSide, depthWrite: false, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 });
  private faceMeshes = new Group();
  private frame = new LineLoop(new BufferGeometry(), new LineBasicMaterial({ transparent: true, opacity: 0.7, depthTest: false }));
  private cut = new Plane();

  private nodes = new Map<string, Node>();
  private meshes = new Map<string, Promise<PartMesh>>();
  private ready = new Map<string, PartMesh>();
  private faceCache = new Map<string, BufferGeometry>();
  private reflections = new Map<string, ReturnType<typeof buildReflections>>();
  private transient = new Map<string, Pose>();
  private veil = new Map<string, Veil>();
  /** Piezas elegidas para verlas solas: las demás quedan transparentes. */
  private focus: ReadonlySet<string> | null = null;
  private looks = new Map<string, Object3D>();
  private caps: Caps;
  private threads = new Map<string, BufferGeometry | null>();
  /** Piezas en camino hacia su nueva pose: de dónde salieron. */
  private travel = new Map<string, Pose>();
  private traveled = 0;
  private retarget = 0;
  private offsets = new Map<string, Offset>();
  private exploded = 0;
  private box = new Box3();
  private sphere = new Sphere(new Vector3(), 100);
  private stale = { bounds: true, shadows: true, outline: true };

  private frames = new Set<(dt: number, now: number) => void>();
  private tweens = new Map<string, () => void>();
  private raf = 0;
  private last = 0;
  private slow = 0;
  private scale = 1;
  private interacting = false;
  private accent = new Color();
  private dark = false;
  private doc: Doc | null = null;
  private opened: string | null = null;
  private revealed = true;
  private selection: Selection = { parts: [], faces: [] };
  private hovered: { part: string; face: string | null } | null = null;
  private look: Look = { environment: "studio", finish: "color", edges: true, shadows: true, grid: true, explode: 0, section: { enabled: false, normal: [1, 0, 0], offset: 0, cap: true } };
  private styled = "";
  private studio: Studio | null = null;
  private resize: ResizeObserver;
  private stopWarm = () => {};
  private disposed = false;

  constructor(private host: HTMLElement) {
    this.renderer = new WebGLRenderer({ antialias: true, alpha: true, stencil: true, powerPreference: "high-performance" }); // La plantilla rellena el corte de los componentes
    this.renderer.toneMapping = NeutralToneMapping;
    this.renderer.localClippingEnabled = true;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = PCFShadowMap;
    this.renderer.shadowMap.autoUpdate = false;
    const canvas = this.renderer.domElement;
    canvas.style.cssText = "display:block;width:100%;height:100%;touch-action:none";
    host.append(canvas);
    this.rig = new CameraRig(canvas, this.sphere);
    this.rig.controls.addEventListener("change", () => this.invalidate());
    this.rig.controls.addEventListener("start", () => { this.cancel("camera"); this.interacting = true; });
    this.rig.controls.addEventListener("end", () => {
      this.interacting = false;
      this.scale = 1;
      this.applySize();
      this.onCamera?.(this.camera());
    });
    this.key.castShadow = true;
    this.key.shadow.mapSize.set(2048, 2048);
    this.key.shadow.radius = 5;
    this.key.shadow.autoUpdate = true;
    this.frame.visible = false;
    this.frame.renderOrder = 5;
    this.caps = new Caps(this.uniforms, this.cut);
    this.scene.add(this.backdrop.mesh, this.plane.mesh, this.contact.mesh, this.key, this.key.target, this.rim, this.rim.target, this.root, this.caps.group, this.faceMeshes, this.frame, this.layers);
    const rig = this.rig;
    this.three = { scene: this.scene, get camera() { return rig.active; }, renderer: this.renderer, canvas };
    this.resize = new ResizeObserver(() => this.onResize());
    // En píxeles reales: cambiar de monitor o de zoom puede variar solo la densidad, sin tocar el tamaño CSS.
    try { this.resize.observe(host, { box: "device-pixel-content-box" }); } catch { this.resize.observe(host); }
    // Una pestaña oculta no recibe avisos de tamaño: se comprueba al volver a ella.
    document.addEventListener("visibilitychange", this.onResize);
    this.refreshTheme();
    this.onResize();
  }

  dispose() {
    this.disposed = true;
    cancelAnimationFrame(this.raf);
    this.stopWarm();
    this.resize.disconnect();
    document.removeEventListener("visibilitychange", this.onResize);
    this.rig.dispose();
    for (const m of this.ready.values()) { m.surface.dispose(); m.edges.dispose(); }
    for (const n of this.nodes.values()) n.material.dispose();
    for (const g of this.faceCache.values()) g.dispose();
    for (const r of this.reflections.values()) r.dispose();
    for (const x of [this.backdrop, this.plane, this.contact, this.caps, this.outline, this.lines, this.linesSelected, this.faceFill]) x.dispose();
    this.key.shadow.dispose();
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }

  // --- Apariencia -------------------------------------------------------------------------

  refreshTheme() {
    this.accent = css("--accent");
    const bg = css("--bg");
    this.dark = bg.r + bg.g + bg.b < 0.6;
    this.linesSelected.color.copy(this.accent);
    this.faceFill.color.copy(this.accent);
    (this.frame.material as LineBasicMaterial).color.copy(this.accent);
    this.outline.setColor(this.accent, 2.6 * this.renderer.getPixelRatio());
    this.style();
    this.paint();
  }

  /** Aplica la parte visual de la sesión. `live` indica que alguien arrastra un control: sin animaciones. */
  setLook(next: Look, live = false) {
    const old = this.look;
    this.look = next;
    if (next.environment !== old.environment) this.style();
    if (next.finish !== old.finish) this.reveal();
    if (next.explode !== old.explode) this.explodeTo(next.explode, live);
    if (next.section !== old.section) this.setSection();
    if (next.shadows !== old.shadows) this.stale.shadows = true;
    this.plane.uniforms.lines!.value = next.grid ? 1 : 0;
    this.plane.mesh.visible = next.grid || (environment(next.environment)[this.dark ? "dark" : "light"].tableAlpha ?? 0) > 0;
    if (next.edges !== old.edges) this.paint();
    this.invalidate();
  }

  private style() {
    const id = this.studio ? "studio" : `${this.look.environment}/${this.dark}`;
    if (id === this.styled) return;
    if (this.styled) this.crossfade();
    this.styled = id;
    if (this.studio) { this.styleStudio(this.studio); return; }
    const env = environment(this.look.environment);
    const b = this.dark ? env.dark : env.light;
    this.backdrop.set(b.top, b.middle, b.bottom);
    this.plane.set(b.ink, b.grid, b.table, b.tableAlpha, env.speckle);
    this.plane.mesh.visible = this.look.grid || (b.tableAlpha ?? 0) > 0;
    this.lines.color.set(b.edge);
    this.lines.opacity = b.edgeAlpha;
    this.contact.mesh.material.uniforms.strength!.value = b.shadow;
    let r = this.reflections.get(this.look.environment);
    if (!r) this.reflections.set(this.look.environment, (r = buildReflections(this.renderer, env)));
    this.scene.environment = r.texture;
    this.scene.environmentIntensity = env.reflections * (this.dark ? 0.82 : 1);
    this.renderer.toneMappingExposure = env.exposure;
    this.key.color.set(env.key.color); this.key.intensity = env.key.power;
    this.rim.color.set(env.rim.color); this.rim.intensity = env.rim.power;
    this.stale.shadows = true;
    this.invalidate();
  }

  /** Entra o sale de un lugar con luz propia. */
  private enterStudio(next: Studio | null) {
    if (next === this.studio) return;
    this.studio = next;
    this.uniforms.uDetail.value = next ? 1 : 0;
    const c = this.rig.controls;
    [c.minPolarAngle, c.maxPolarAngle] = next?.reach.tilt ?? [0, Math.PI];
    [c.minAzimuthAngle, c.maxAzimuthAngle] = next?.reach.turn ?? [-Infinity, Infinity];
    if (!next) {
      this.scene.environmentRotation.set(0, 0, 0);
      this.renderer.toneMapping = NeutralToneMapping;
      this.key.shadow.radius = 5;
      this.stale.bounds = true;
    }
    this.styled = "";
    this.style();
    this.paint();
    this.applySize();
  }

  private styleStudio(s: Studio) {
    this.scene.environment = s.environment;
    this.scene.environmentIntensity = s.intensity;
    this.scene.environmentRotation.copy(s.turn);
    this.renderer.toneMapping = s.toneMapping;
    this.renderer.toneMappingExposure = s.exposure;
    this.key.color.set(s.key.color); this.key.intensity = s.key.power;
    this.key.shadow.radius = s.key.blur;
    this.rim.intensity = 0;
    this.stale.shadows = true;
    this.invalidate();
  }

  /** Funde el fotograma anterior sobre el nuevo al cambiar de entorno o de tema. */
  private crossfade() {
    if (this.studio) return;
    const { width, height } = this.renderer.domElement;
    if (!motionScale() || !width || document.hidden) return;
    const copy = document.createElement("canvas");
    copy.width = width; copy.height = height;
    this.draw(this.rig.active);
    copy.getContext("2d")!.drawImage(this.renderer.domElement, 0, 0);
    copy.style.cssText = "position:absolute;inset:0;width:100%;height:100%;pointer-events:none";
    this.host.append(copy);
    copy.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 420, easing: "ease-in-out" }).finished.finally(() => copy.remove());
  }

  /** Barrido de abajo arriba: hacia color, sube; hacia sólido, baja. */
  private reveal() {
    if (!this.revealed) return;
    const { min, max } = this.bounds();
    const height = Math.max(max.z - min.z, 1e-3), band = height * 0.07;
    this.uniforms.uBand.value = band;
    const low = min.z - band * 1.5, high = max.z + band * 1.5;
    const toColor = this.look.finish === "color";
    const from = Math.min(Math.max(this.uniforms.uSweep.value, low), high), to = toColor ? high : low;
    void this.tween("reveal", DUR.reveal * Math.abs(to - from) / (high - low), (k) => {
      this.uniforms.uSweep.value = k >= 1 ? (toColor ? 1e9 : -1e9) : from + (to - from) * easeInOutCubic(k);
    });
  }

  private setSection() {
    const s = this.look.section;
    // three descarta donde n·p + d < 0; la sección oculta el lado hacia el que apunta su normal.
    this.cut.normal.set(...s.normal).negate();
    this.cut.constant = s.offset;
    const plane = s.enabled ? this.cut : null;
    for (const n of this.nodes.values()) this.clip(n);
    for (const m of [this.lines, this.linesSelected, this.faceFill]) m.clippingPlanes = plane ? [plane] : null;
    this.outline.setSection(plane);
    this.stale.shadows = this.stale.outline = true;
    this.placeFrame();
  }

  private clip(n: Node) {
    const s = this.look.section;
    const plane = s.enabled ? this.cut : null;
    n.material.setSection(plane, s.cap && !this.isFaint(n.group.name));
    this.looks.get(n.group.name)?.traverse((o) => { if (o instanceof Mesh) (o.material as Material).clippingPlanes = plane ? [plane] : null; });
    if (n.overlay && n.surface.material !== n.material) (n.surface.material as MeshBasicMaterial).clippingPlanes = plane ? [plane] : null;
  }

  /** Componentes con su modelo puesto que el corte tiene que enseñar rellenos. En un lugar con luz propia se dibuja sin plantilla. */
  private capped(): Map<string, Capped> {
    const out = new Map<string, Capped>(), s = this.look.section;
    if (!s.enabled || !s.cap || this.studio) return out;
    for (const [id, look] of this.looks) {
      const n = this.nodes.get(id);
      if (n?.group.visible && look.visible) out.set(id, { group: n.group, solid: n.surface.geometry, look, color: n.material.color, hatch: n.material.hatch.value });
    }
    return out;
  }

  /** Marco del plano de corte, para entender por dónde pasa. */
  private placeFrame() {
    const s = this.look.section;
    this.frame.visible = s.enabled && this.nodes.size > 0;
    if (!this.frame.visible) return;
    const box = this.bounds(), n = new Vector3(...s.normal);
    const u = new Vector3(...(Math.abs(n.z) < 0.9 ? [0, 0, 1] : [1, 0, 0])).cross(n).normalize(), v = n.clone().cross(u);
    const c = box.getCenter(new Vector3()), h = box.getSize(new Vector3()).multiplyScalar(0.54);
    const reach = (d: Vector3) => Math.abs(d.x) * h.x + Math.abs(d.y) * h.y + Math.abs(d.z) * h.z;
    c.addScaledVector(n, s.offset - c.dot(n));
    const a = reach(u), b = reach(v);
    this.frame.geometry.dispose();
    this.frame.geometry = new BufferGeometry().setFromPoints([[-a, -b], [a, -b], [a, b], [-a, b]].map(([x, y]) => c.clone().addScaledVector(u, x!).addScaledVector(v, y!)));
  }

  // --- Documento --------------------------------------------------------------------------

  /** Aplica el documento. `start` es la cámara guardada; sin ella se encuadra. */
  update(doc: Doc, selection: Selection, start?: Camera | null) {
    const old = this.doc;
    this.doc = doc;
    this.selection = selection;
    if (old && old.id === doc.id && old.parts !== doc.parts) this.glide(old, doc);
    const opening = this.opened !== doc.id && Object.keys(doc.parts).length > 0;
    if (opening) this.uniforms.uSweep.value = -1e9;
    if (doc.parts !== old?.parts || doc.joints !== old?.joints || doc.steps !== old?.steps || doc.geometries !== old?.geometries) this.offsets = explodeOffsets(doc);
    // Una pieza que cambia de forma sigue a la vista hasta que llega la nueva: sin huecos ni parpadeos.
    for (const id of [...this.nodes.keys()]) if (!doc.parts[id] || old?.id !== doc.id) this.discard(id);
    this.purgeGeometries(doc);
    for (const part of Object.values(doc.parts)) if (this.nodes.get(part.id)?.geometry !== part.geometry) void this.load(part);
    this.paint();
    if (opening) void this.open(doc, start ?? null);
  }

  /** Libera las mallas y caras que ya no usa nadie. */
  private purgeGeometries(doc: Doc) {
    for (const id of unusedMeshes(this.ready.keys(), doc.geometries, this.nodes.values())) {
      const mesh = this.ready.get(id)!;
      mesh.surface.dispose(); mesh.edges.dispose();
      this.ready.delete(id); this.meshes.delete(id);
      for (const [key, geo] of this.faceCache) if (key.startsWith(`${id}/`)) { geo.dispose(); this.faceCache.delete(key); }
      for (const [key, geo] of this.threads) if (key.startsWith(`${id}/`)) { geo?.dispose(); this.threads.delete(key); }
    }
  }

  private async open(doc: Doc, start: Camera | null) {
    this.opened = doc.id;
    this.revealed = false;
    this.purgeGeometries(doc);
    this.cancel("explode");
    this.exploded = this.look.explode;
    // Las cajas vienen en el documento: se puede encuadrar antes de recibir las mallas.
    const first = start ?? this.framing(undefined, "iso");
    if (first) this.rig.set(first);
    await Promise.allSettled(Object.values(doc.parts).map((p) => this.meshes.get(p.geometry)));
    if (this.doc?.id !== doc.id || this.disposed) return;
    // Al abrir aparecen los paneles y el visor se estrecha: se encuadra otra vez con el tamaño definitivo.
    const final = start ?? this.framing(undefined, "iso");
    if (!start && final) {
      this.rig.set(final);
      this.onCamera?.(final);
    }
    this.revealed = true;
    this.stopWarm();
    this.stopWarm = warm([...this.ready.values()].map((m) => m.surface));
    this.reveal();
    if (!start && final && motionScale() && !document.hidden) {
      // Un acercamiento corto acompaña al barrido: la pieza «llega» a la mesa.
      const away = new Vector3(...final.position).sub(new Vector3(...final.target)).multiplyScalar(1.14).add(new Vector3(...final.target)).toArray();
      void this.tween("camera", 1100, (k) => this.rig.set(blendCamera({ ...final, position: away }, final, easeOutExpo(k))));
    }
  }

  private fetchMesh(id: string): Promise<PartMesh> {
    let p = this.meshes.get(id);
    if (!p) {
      p = fetch(`/api/geometry/${id}/mesh`).then(async (r) => {
        if (!r.ok) throw new Error(`malla ${id}: ${r.status}`);
        const mesh = decodeMesh(await r.arrayBuffer());
        mesh.surface.computeBoundingBox();
        mesh.surface.computeBoundingSphere();
        this.ready.set(id, mesh);
        return mesh;
      });
      p.catch(() => this.meshes.delete(id));
      this.meshes.set(id, p);
    }
    return p;
  }

  /** Se talla una vez por forma: los tornillos iguales la comparten. */
  private threadShape(part: Part, mesh: PartMesh): BufferGeometry | null {
    const faces = this.doc?.geometries[part.geometry]?.faces ?? [], found = threadOf(part.name, faces), key = `${part.geometry}/${found?.size}`;
    if (!found) return null;
    if (!this.threads.has(key)) this.threads.set(key, threaded(mesh, found, faces.find((f) => f.id === found.face)!));
    return this.threads.get(key)!;
  }

  private discard(id: string) {
    const node = this.nodes.get(id);
    if (!node) return;
    this.root.remove(node.group);
    node.material.dispose();
    this.nodes.delete(id);
    this.touch();
  }

  private async load(part: Part) {
    let mesh: PartMesh;
    try {
      mesh = await this.fetchMesh(part.geometry);
    } catch (e) {
      console.error(e);
      if (this.doc?.parts[part.id]?.geometry === part.geometry) { this.discard(part.id); this.invalidate(); }
      return;
    }
    if (this.disposed || this.doc?.parts[part.id]?.geometry !== part.geometry || this.nodes.get(part.id)?.geometry === part.geometry) return;
    this.discard(part.id);
    const open = (this.doc.geometries[part.geometry]?.solids ?? 1) === 0;
    const material = new SurfaceMaterial(this.uniforms, open);
    material.hatch.value.set(...HATCHES[Object.keys(this.doc.parts).indexOf(part.id) % HATCHES.length]!);
    const surface = new Mesh(mesh.surface, material);
    surface.castShadow = surface.receiveShadow = true;
    surface.layers.enable(CASTER_LAYER);
    const edges = new LineSegments(mesh.edges, this.lines);
    const group = new Group();
    group.name = part.id;
    surface.userData = { part: part.id, open };
    group.add(surface, edges);
    const shape = this.threadShape(part, mesh), thread = shape ? new Mesh(shape, material) : null;
    if (thread) { thread.userData.thread = true; thread.castShadow = thread.receiveShadow = true; thread.visible = false; group.add(thread); }
    this.root.add(group);
    const node: Node = { group, surface, edges, material, geometry: part.geometry, overlay: false, thread };
    this.nodes.set(part.id, node);
    const look = this.looks.get(part.id);
    if (look) group.add(look);
    this.purgeGeometries(this.doc); // La forma anterior ya no está en pantalla
    this.clip(node);
    this.paintPart(part.id, node);
    this.touch();
    this.stale.outline = true;
    this.invalidate();
  }

  private touch() { this.stale.bounds = this.stale.shadows = true; }

  private paint() {
    for (const [id, node] of this.nodes) this.paintPart(id, node);
    this.stale.outline = true;
    this.invalidate();
  }

  private isFaint(id: string) { return faint(this.veil.get(id)) || (this.focus !== null && !this.focus.has(id)); }

  private paintPart(id: string, node: Node) {
    const part = this.doc?.parts[id];
    if (!part) return;
    const mat = part.material ? this.doc!.materials[part.material] : undefined;
    const ghost = this.isFaint(id);
    const visible = part.visible && this.veil.get(id) !== "hidden";
    if (visible !== node.group.visible) this.touch();
    node.group.visible = visible;
    const m = node.material;
    // El velo de una pieza apartada manda sobre su acabado
    const own = lookOf(part, mat, 0.8), clear = ghost || own.opacity < 1;
    if (m.transparent !== clear) { m.transparent = clear; m.needsUpdate = true; this.touch(); }
    if (m.userData.ghost !== ghost) { m.userData.ghost = ghost; this.clip(node); this.touch(); }
    m.opacity = ghost ? 0.12 : own.opacity;
    m.depthWrite = !clear;
    node.surface.castShadow = !clear;
    if (ghost) node.surface.layers.disable(CASTER_LAYER); else node.surface.layers.enable(CASTER_LAYER);
    m.color.set(own.color);
    m.roughness = own.roughness;
    m.metalness = own.metalness;
    const shape = node.surface.geometry, mirror = part.finish === "mirror";
    if (mirror && !shape.boundingSphere) shape.computeBoundingSphere();
    m.setMirror(mirror, mirror ? shape.boundingSphere : null);
    const selected = this.selection.parts.includes(id);
    m.emissive.copy(this.accent);
    m.emissiveIntensity = selected ? (this.dark ? 0.1 : 0.2) : 0;
    node.edges.material = selected ? this.linesSelected : this.lines;
    // El modelo solo cuando la pieza se ve entera y sin mapas encima
    const look = this.looks.get(id), worn = Boolean(look) && !ghost && !node.overlay;
    if (look) look.visible = worn;
    const cut = Boolean(node.thread) && !worn && !ghost && !node.overlay;
    if (node.thread) node.thread.visible = cut;
    node.surface.visible = !worn && !cut;
    node.edges.visible = !worn && !ghost && !node.overlay && !this.studio && (this.look.edges || selected);
    this.place(id);
  }

  setHover(target: { part: string; face: string | null } | null) {
    if (this.hovered?.part === target?.part && this.hovered?.face === target?.face) return;
    this.hovered = target;
    this.stale.outline = true;
    this.invalidate();
  }

  /** Triángulos de una cara en coordenadas de la pieza, para resaltarla. Son del visor: no hay que liberarlos. */
  faceShape(part: string, face: string): BufferGeometry | null {
    const n = this.nodes.get(part);
    return n ? this.faceGeometry(n, face) : null;
  }

  /** Subconjunto de triángulos de una cara; comparte los vértices con la pieza. */
  private faceGeometry(node: Node, face: string): BufferGeometry | null {
    const key = `${node.geometry}/${face}`;
    let g = this.faceCache.get(key);
    if (!g) {
      const mesh = this.ready.get(node.geometry);
      const range = mesh?.faces.find((f) => f[0] === face);
      if (!mesh || !range?.[2]) return null;
      g = new BufferGeometry();
      g.setAttribute("position", mesh.surface.getAttribute("position"));
      g.setIndex(new BufferAttribute((mesh.surface.index!.array as Uint32Array).slice(range[1], range[1] + range[2]), 1));
      this.faceCache.set(key, g);
    }
    return g;
  }

  private refreshOutline() {
    const items: OutlineItem[] = [];
    this.faceMeshes.clear();
    const part = (id: string, hover: boolean) => {
      const n = this.nodes.get(id);
      if (n?.group.visible) items.push({ geometry: n.surface.geometry, matrix: n.surface.matrixWorld, hover });
    };
    const face = (id: string, f: string, hover: boolean) => {
      const n = this.nodes.get(id);
      const geometry = n?.group.visible && !n.overlay ? this.faceGeometry(n, f) : null;
      if (!n || !geometry) return;
      items.push({ geometry, matrix: n.surface.matrixWorld, hover });
      if (hover) return;
      const fill = new Mesh(geometry, this.faceFill);
      fill.matrixAutoUpdate = fill.matrixWorldAutoUpdate = false;
      fill.matrixWorld = n.surface.matrixWorld;
      fill.frustumCulled = false;
      this.faceMeshes.add(fill);
    };
    const there = (id: string) => this.veil.get(id) !== "pending";
    for (const id of this.selection.parts) if (there(id)) part(id, false);
    for (const f of this.selection.faces) if (there(f.part)) face(f.part, f.face, false);
    const h = this.hovered;
    if (h?.face) face(h.part, h.face, true);
    else if (h && !this.selection.parts.includes(h.part)) part(h.part, true);
    if (this.studio?.outline) items.push(this.studio.outline);
    this.outline.setItems(items);
    this.stale.outline = false;
  }

  // --- Posición ---------------------------------------------------------------------------

  private place(id: string) {
    const node = this.nodes.get(id);
    const live = this.transient.get(id);
    const goal = this.doc?.parts[id]?.pose, from = live ? undefined : this.travel.get(id);
    const pose = live ?? goal;
    if (!node || !pose) return;
    const before = node.group.position.clone(), turned = node.group.quaternion.clone();
    node.group.position.fromArray(pose.position);
    node.group.quaternion.fromArray(pose.quat);
    if (from) {
      node.group.position.lerpVectors(new Vector3(...from.position), node.group.position, this.traveled);
      node.group.quaternion.slerpQuaternions(new Quaternion(...from.quat), node.group.quaternion.clone(), this.traveled);
    }
    // Una pose temporal ya es la definitiva: quien anima decide dónde está la pieza.
    if (!live && this.exploded > 0) this.shift(node.group.position, id, this.exploded);
    if (!before.equals(node.group.position) || !turned.equals(node.group.quaternion)) this.touch();
  }

  /** Lleva las piezas de donde se ven a su nueva pose, para que se entienda qué cambió, lo haya hecho quien lo haya hecho. */
  private glide(old: Doc, doc: Doc) {
    const now = performance.now(), quick = now - this.retarget < 250;
    this.retarget = now;
    const from = new Map<string, Pose>();
    for (const [id, part] of Object.entries(doc.parts)) {
      const before = old.parts[id], node = this.nodes.get(id);
      if (!before || !node || this.transient.has(id) || (before.pose === part.pose && !this.travel.has(id))) continue;
      if (before.pose !== part.pose && JSON.stringify(before.pose) === JSON.stringify(part.pose) && !this.travel.has(id)) continue;
      const position = node.group.position.clone(), shifted = new Vector3();
      if (this.exploded > 0) this.shift(shifted, id, this.exploded);
      from.set(id, { position: position.sub(shifted).toArray(), quat: node.group.quaternion.toArray() as Pose["quat"] });
    }
    this.cancel("glide");
    this.travel = from;
    if (!from.size) return;
    this.traveled = 0;
    // Una ráfaga de cambios es alguien arrastrando un control: se sigue sin animar.
    void this.tween("glide", quick ? 0 : 480, (k) => {
      this.traveled = easeOutExpo(k);
      const ids = [...this.travel.keys()];
      if (k >= 1) this.travel.clear();
      for (const id of ids) this.place(id);
    });
  }

  private shift(out: Vector3, id: string, value: number) {
    const o = this.offsets.get(id);
    if (!o) return;
    const k = stagger(value, o.turn);
    out.x += o.offset[0] * k; out.y += o.offset[1] * k; out.z += o.offset[2] * k;
  }

  private explodeTo(value: number, live: boolean) {
    const from = this.exploded;
    const apply = (v: number) => {
      this.exploded = v;
      for (const id of this.nodes.keys()) this.place(id);
      this.placeFrame();
    };
    void this.tween("explode", live ? 0 : DUR.explode * Math.max(Math.abs(value - from), 0.35), (k) => apply(from + (value - from) * easeInOutCubic(k)));
  }

  private onResize = () => {
    const { clientWidth: w, clientHeight: h } = this.host;
    if (!w || !h || this.lent) return;
    this.applySize();
    this.rig.resize(w / h);
    this.render();
  };

  private applySize() {
    const { clientWidth: w, clientHeight: h } = this.host;
    const ratio = Math.min(devicePixelRatio, 2) * (this.studio ? this.studio.scale : this.scale);
    if (!w || !h) return;
    const size = this.renderer.getSize(new Vector2());
    if (size.x === w && size.y === h && this.renderer.getPixelRatio() === ratio) return;
    this.renderer.setPixelRatio(ratio);
    this.renderer.setSize(w, h, false);
    this.outline.setColor(this.accent, 2.6 * ratio);
    this.uniforms.uHatch.value = 9 * ratio;
    this.invalidate();
  }

  // --- Dibujo -----------------------------------------------------------------------------

  private bounds(): Box3 {
    if (!this.stale.bounds) return this.box;
    this.root.updateMatrixWorld(true);
    this.box.makeEmpty();
    const one = new Box3();
    for (const n of this.nodes.values()) if (n.group.visible) this.box.union(one.copy(n.surface.geometry.boundingBox ?? new Box3()).applyMatrix4(n.surface.matrixWorld));
    if (this.box.isEmpty()) this.box.set(new Vector3(-50, -50, 0), new Vector3(50, 50, 50));
    this.box.getBoundingSphere(this.sphere);
    this.rig.limits(this.sphere.radius * 2);
    if (this.studio) [this.rig.controls.minDistance, this.rig.controls.maxDistance] = this.studio.reach.distance;
    this.stale.bounds = false;
    return this.box;
  }

  /** Decorado de una capa que pone su propio apoyo. Mientras está, la cuadrícula y las demás capas se apartan. */
  private stand(): Stand | null {
    return (this.layers.children.find((x) => x.visible && x.userData.stand)?.userData.stand as Stand | undefined) ?? null;
  }

  /** Zona que alumbra la luz con sombras: las piezas y, si hay decorado, lo que se mueve en él. */
  private lit(): Sphere {
    if (this.studio) return this.studio.region.getBoundingSphere(new Sphere());
    const extra = this.stand()?.reach;
    return extra ? this.bounds().clone().union(extra).getBoundingSphere(new Sphere()) : this.sphere;
  }

  private refreshShadows() {
    this.stale.shadows = false;
    const on = (this.look.shadows || this.studio !== null) && this.nodes.size > 0;
    // Una máquina que no apoya en el suelo del visor no recibe esa sombra: calcularla sería dibujarla entera para nada.
    const ground = this.stand()?.ground, touching = !ground || ground.max.x > ground.min.x;
    this.contact.mesh.visible = on && !this.studio && touching;
    this.key.castShadow = on;
    const env = environment(this.look.environment), { center, radius } = this.lit();
    for (const [light, from] of [[this.key, this.studio?.key.from ?? env.key.from], [this.rim, env.rim.from]] as const) {
      light.position.copy(new Vector3(...from).normalize().multiplyScalar(radius * 2.5).add(center));
      light.target.position.copy(center);
      light.target.updateMatrixWorld();
    }
    if (!on) return;
    const cam = this.key.shadow.camera;
    cam.left = cam.bottom = -radius; cam.right = cam.top = radius;
    cam.near = radius; cam.far = radius * 4;
    cam.updateProjectionMatrix();
    this.key.shadow.normalBias = radius * 0.0022;
    this.key.shadow.bias = -0.0004;
    if (this.studio) { this.renderer.shadowMap.needsUpdate = true; return; }
    if (touching) {
      this.contact.limit(ground ? [ground.min.x, ground.min.y, ground.max.x, ground.max.y] : null);
      this.contact.update(this.renderer, this.scene, this.bounds(), this.look.section.enabled ? this.cut : null);
    }
    this.renderer.shadowMap.needsUpdate = true;
  }

  private draw(camera: ViewCamera, { layers = true, background = true, marks = layers }: { layers?: boolean; background?: boolean; marks?: boolean } = {}) {
    this.scene.updateMatrixWorld();
    const stand = this.stand();
    if ((stand?.studio ?? null) !== this.studio) this.enterStudio(stand?.studio ?? null);
    const box = this.bounds();
    if (stand?.moved) { stand.moved = false; this.stale.shadows = true; }
    if (this.stale.outline) this.refreshOutline();
    if (this.stale.shadows) this.refreshShadows();
    this.caps.show(this.capped());
    this.plane.mesh.position.z = box.min.z >= -1e-6 && box.min.z < 1e-3 ? -this.sphere.radius * 0.0012 : 0;
    this.uniforms.uBias.value = this.sphere.radius * 0.0008;
    this.uniforms.uProjection.value.copy(camera.projectionMatrix);
    const shown = this.layers.visible, frame = this.frame.visible;
    this.layers.visible = shown && layers;
    this.frame.visible = frame && marks;
    const hidden: Object3D[] = background && !this.studio ? [] : [this.backdrop.mesh, this.plane.mesh, this.contact.mesh].filter((m) => m.visible);
    if (stand && layers) {
      if (stand.ground && background && this.plane.mesh.visible) hidden.push(this.plane.mesh);
      hidden.push(...this.layers.children.filter((x) => x.visible && !x.userData.stand));
    }
    hidden.forEach((m) => { m.visible = false; });
    if (this.studio && layers && background) this.studio.render(this.renderer, this.scene, camera, camera.position.distanceTo(this.rig.controls.target));
    else this.renderer.render(this.scene, camera);
    hidden.forEach((m) => { m.visible = true; });
    this.layers.visible = shown;
    this.frame.visible = frame;
    if (marks && !this.outline.empty) this.outline.render(this.renderer, camera);
  }

  private render() {
    if (this.disposed || this.lent) return;
    this.bounds();
    this.rig.refresh();
    const { clientWidth: w, clientHeight: h } = this.host;
    this.backdrop.mesh.material.uniforms.aspect!.value = w / Math.max(h, 1);
    const step = this.plane.follow(this.rig.controls.target, this.rig.distance);
    this.rig.active.updateMatrixWorld();
    this.draw(this.rig.active);
    this.onView?.(this.rig.active, step);
  }

  /** El lienzo lo usa otro: unas gafas o un video. La pantalla no se dibuja. */
  private lent = false;
  worldBox = () => (this.stand()?.reach ?? this.bounds()).clone();
  /** En las gafas no hay efectos de pantalla: se dibuja directo, sin adornos de selección y con la misma vida por fotograma. */
  presentXr = async (session: XRSession, rig: Group, each: () => void) => {
    const { xr } = this.renderer, camera = new PerspectiveCamera(70, 1, 0.03, 60), size = this.renderer.getSize(new Vector2()), ratio = this.renderer.getPixelRatio();
    cancelAnimationFrame(this.raf); this.raf = 0; this.lent = true;
    const back = () => {
      this.renderer.setAnimationLoop(null);
      xr.enabled = false;
      rig.removeFromParent();
      this.renderer.setPixelRatio(ratio); this.renderer.setSize(size.x, size.y, false);
      this.lent = false; this.last = 0; this.stale.shadows = true; this.invalidate();
    };
    try {
      xr.enabled = true;
      xr.setReferenceSpaceType("local-floor");
      await xr.setSession(session);
    } catch (e) { back(); throw e; }
    rig.add(camera);
    this.scene.add(rig);
    let last = 0;
    this.renderer.setAnimationLoop((now: number) => {
      const dt = Math.min((now - (last || now)) / 1000, 0.1);
      last = now;
      each();
      for (const fn of [...this.frames]) fn(dt, now);
      const stand = this.stand();
      if (stand?.moved) { stand.moved = false; this.stale.shadows = true; }
      if (this.stale.shadows) this.refreshShadows();
      this.renderer.render(this.scene, camera);
    });
    return back;
  };
  private tick = (now: number) => {
    this.raf = 0;
    const gap = now - (this.last || now);
    const dt = Math.min(gap / 1000, 0.1);
    for (const fn of [...this.frames]) fn(dt, now);
    this.rig.controls.update();
    this.adapt(gap);
    this.applySize();
    this.render();
    this.last = this.frames.size || this.interacting || this.raf ? now : 0;
    if (this.frames.size) this.invalidate();
    else if (!this.interacting && this.scale < 1) { this.scale = 1; this.invalidate(); } // Quieto, a toda resolución
  };

  /** Si el equipo no llega a 40 fps al orbitar o con algo en marcha, baja la resolución mientras dura. */
  private adapt(gap: number) {
    if (!this.interacting && !this.frames.size) { this.slow = 0; return; }
    if (gap <= 0) return;
    this.slow = gap > 25 ? this.slow + 1 : Math.max(this.slow - 1, 0);
    if (this.slow > 10 && this.scale > 0.5) { this.scale *= 0.75; this.slow = 0; this.applySize(); }
  }

  /** Una animación por canal: la nueva sustituye a la anterior. */
  private tween(channel: string, ms: number, fn: (k: number) => void): Promise<void> {
    this.cancel(channel);
    const total = document.hidden ? 0 : ms * motionScale();
    if (total <= 0) { fn(1); this.invalidate(); return Promise.resolve(); }
    return new Promise((resolve) => {
      let elapsed = 0;
      const off = this.onFrame((dt) => {
        elapsed += dt * 1000;
        const k = Math.min(elapsed / total, 1);
        fn(k);
        if (k >= 1) this.cancel(channel);
      });
      this.tweens.set(channel, () => { off(); resolve(); });
    });
  }

  private cancel(channel: string) {
    const stop = this.tweens.get(channel);
    this.tweens.delete(channel);
    stop?.();
  }

  // --- SceneApi ---------------------------------------------------------------------------
  /** El resalte de una capa cambió. */
  touchOutline() { this.stale.outline = true; this.invalidate(); }
  invalidate = () => { if (this.lent) return; if (!this.raf && !this.disposed) this.raf = requestAnimationFrame(this.tick); };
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

  /** Deja enteras solo estas piezas y transparentes las demás. null las devuelve todas. */
  setFocus(ids: readonly string[] | null) {
    const next = ids?.length ? new Set(ids) : null, old = this.focus;
    if (next?.size === old?.size && [...(next ?? [])].every((id) => old!.has(id))) return;
    this.focus = next;
    this.paint();
  }

  setTransientVisibility(id: string, state: Veil | null) {
    if ((this.veil.get(id) ?? null) === state) return;
    if (state) this.veil.set(id, state); else this.veil.delete(id);
    const node = this.nodes.get(id);
    if (node) this.paintPart(id, node);
    this.stale.outline = true;
    this.invalidate();
  }

  clearTransientVisibility() {
    this.veil.clear();
    this.paint();
  }

  setPartOverlay(id: string, overlay: Parameters<SceneApi["setPartOverlay"]>[1]) {
    const node = this.nodes.get(id);
    if (!node) return;
    node.surface.geometry = overlay?.geometry ?? this.ready.get(node.geometry)!.surface;
    if (!node.surface.geometry.boundingBox) node.surface.geometry.computeBoundingBox();
    node.surface.material = overlay?.material ?? node.material;
    node.overlay = overlay !== null;
    this.clip(node);
    this.paintPart(id, node);
    this.touch();
    this.stale.outline = true;
    this.invalidate();
  }

  setPartLook(id: string, look: Object3D | null) {
    const node = this.nodes.get(id), old = this.looks.get(id);
    if (old) old.removeFromParent();
    if (look) this.looks.set(id, look); else this.looks.delete(id);
    if (!node) return;
    if (look) node.group.add(look);
    this.clip(node);
    this.paintPart(id, node);
    this.touch();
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

  /** Caja de unas piezas según el documento y la explosión, aunque su malla aún no haya llegado. */
  private extent(ids: string[] | undefined, explode: number): Box3 {
    const doc = this.doc, box = new Box3();
    if (!doc) return box;
    const one = new Box3(), at = new Vector3();
    for (const id of ids?.length ? ids : Object.keys(doc.parts)) {
      const part = doc.parts[id], g = part && doc.geometries[part.geometry];
      if (!part || !g || (!ids?.length && (!part.visible || this.veil.get(id) === "hidden"))) continue;
      const live = this.transient.get(id), pose = live ?? part.pose;
      at.fromArray(pose.position);
      if (!live) this.shift(at, id, explode);
      box.union(one.set(new Vector3(...g.bbox_min), new Vector3(...g.bbox_max)).applyMatrix4(new Matrix4().compose(at, new Quaternion(...pose.quat), new Vector3(1, 1, 1))));
    }
    return box;
  }

  /** Cámara que encuadra unas piezas desde la dirección actual o una vista con nombre. */
  framing(ids?: string[], view?: ViewName): Camera | null {
    const box = this.extent(ids, this.look.explode);
    if (box.isEmpty()) return null;
    const now = this.rig.get(), target = box.getCenter(new Vector3());
    if (box.getSize(new Vector3()).length() < 0.1) box.expandByScalar(0.05);
    const dir = view ? new Vector3(...VIEWS[view]) : new Vector3(...now.position).sub(new Vector3(...now.target));
    const { clientWidth: w, clientHeight: h } = this.host;
    const distance = fitBox(box, dir, now.fov, w && h ? w / h : 1.6, now.projection === "orthographic", ids?.length ? [0.62, 0.58] : [0.84, 0.76]);
    return { ...now, position: target.clone().addScaledVector(dir.normalize(), distance).toArray(), target: target.toArray() };
  }

  /** Tramo que ocupan las piezas visibles a lo largo de una dirección: recorrido útil del corte. */
  span(normal: readonly [number, number, number]): [number, number] {
    const box = this.extent(undefined, this.look.explode);
    if (box.isEmpty()) return [0, 1];
    const n = new Vector3(...normal), c = box.getCenter(new Vector3()).dot(n), h = box.getSize(new Vector3()).multiplyScalar(0.5);
    const r = Math.abs(n.x) * h.x + Math.abs(n.y) * h.y + Math.abs(n.z) * h.z;
    return [c - r, c + r];
  }

  async fit(ids?: string[], ms: number = DUR.camera) {
    const c = this.framing(ids);
    if (c) await this.moveTo(c, ms);
  }

  async view(name: ViewName) {
    const c = this.framing(undefined, name);
    if (c) await this.moveTo(c);
  }

  /** Movimiento pedido por el usuario: al llegar se comparte con la sesión. */
  private async moveTo(c: Camera, ms: number = DUR.camera) {
    this.onCamera?.(c);
    await this.flyTo(c, ms);
  }

  /** Pasos de cámara con el teclado: giro y elevación en grados, desplazamiento en fracción de la vista y acercamiento. */
  nudge({ turn = 0, tilt = 0, right = 0, up = 0, zoom = 1 }: { turn?: number; tilt?: number; right?: number; up?: number; zoom?: number }) {
    const c = this.rig.get(), target = new Vector3(...c.target), away = new Vector3(...c.position).sub(target);
    const at = new Spherical().setFromVector3(new Vector3(away.x, away.z, -away.y));
    at.theta += (turn * Math.PI) / 180;
    at.phi = Math.min(Math.max(at.phi - (tilt * Math.PI) / 180, 1e-3), Math.PI - 1e-3);
    at.radius = Math.min(Math.max(at.radius / zoom, this.rig.controls.minDistance), this.rig.controls.maxDistance);
    const v = new Vector3().setFromSpherical(at), back = new Vector3(v.x, -v.z, v.y), side = new Vector3(0, 0, 1).cross(back).normalize(), above = back.clone().normalize().cross(side);
    const reach = at.radius * halfHeight(c.fov, this.host.clientWidth / Math.max(this.host.clientHeight, 1)) * 2;
    target.addScaledVector(side, right * reach).addScaledVector(above, up * reach);
    void this.moveTo({ ...c, position: target.clone().add(back).toArray(), target: target.toArray() }, 0);
  }

  setProjection(projection: Camera["projection"]) {
    const c = { ...this.rig.get(), projection };
    this.crossfade();
    this.cancel("camera");
    this.rig.set(c);
    this.onCamera?.(c);
    this.invalidate();
  }

  flyTo(camera: Partial<Camera>, ms: number = DUR.camera): Promise<void> {
    const from = this.rig.get(), to = { ...from, ...camera };
    // El cambio de proyección es instantáneo y ocurre al principio; el resto se interpola.
    const start = { ...from, projection: to.projection };
    return this.tween("camera", ms, (k) => this.rig.set(blendCamera(start, to, easeInOutCubic(k))));
  }

  camera = (): Camera => this.rig.get();

  project(point: Vec3) {
    const v = new Vector3(...point).project(this.rig.active);
    const { clientWidth: w, clientHeight: h } = this.host;
    return { x: ((v.x + 1) / 2) * w, y: ((1 - v.y) / 2) * h, visible: Math.abs(v.z) < 1 && Math.abs(v.x) <= 1 && Math.abs(v.y) <= 1 };
  }

  anchor(part: string, face?: string | null): Vec3 | null {
    const node = this.nodes.get(part);
    if (!node) return null;
    node.group.updateMatrixWorld(true);
    const meta = this.doc?.geometries[node.geometry];
    const center = face ? meta?.faces.find((f) => f.id === face)?.center : undefined;
    if (center) return new Vector3(...center).applyMatrix4(node.group.matrixWorld).toArray();
    return new Box3().copy(node.surface.geometry.boundingBox!).applyMatrix4(node.surface.matrixWorld).getCenter(new Vector3()).toArray();
  }

  pick(clientX: number, clientY: number, skip?: string): PickHit | null {
    const r = this.renderer.domElement.getBoundingClientRect();
    const x = ((clientX - r.left) / r.width) * 2 - 1, y = 1 - ((clientY - r.top) / r.height) * 2;
    const cam = this.rig.active;
    cam.updateMatrixWorld();
    this.root.updateMatrixWorld();
    const origin = new Vector3(x, y, -1).unproject(cam), far = new Vector3(x, y, 1).unproject(cam);
    if (!this.rig.isOrthographic) origin.setFromMatrixPosition(cam.matrixWorld);
    const meshes = [...this.nodes].filter(([id, n]) => n.group.visible && id !== skip).map(([, n]) => n.surface);
    const found = firstHit(meshes, new Ray(origin, far.sub(origin).normalize()), this.look.section.enabled ? this.cut : null);
    if (!found) return null;
    const id = found.mesh.userData.part as string, node = this.nodes.get(id)!;
    const normal = found.hit.face!.normal.clone().transformDirection(found.mesh.matrixWorld);
    // El interior de un sólido cortado selecciona la pieza, pero no una cara.
    const inside = this.look.section.enabled && normal.dot(far) > 0;
    return { part: id, face: node.overlay || inside ? null : faceAt(this.ready.get(node.geometry)!.faces, found.hit.faceIndex!), point: found.hit.point.toArray(), normal: normal.toArray() };
  }

  /** Pone el lienzo a un tamaño fijo, sin el ajuste a la pantalla. Devuelve cómo dejarlo como estaba. */
  private borrow(width: number, height: number): () => void {
    const size = this.renderer.getSize(new Vector2()), ratio = this.renderer.getPixelRatio(), hatch = this.uniforms.uHatch.value;
    this.renderer.setPixelRatio(1);
    this.renderer.setSize(width, height, false);
    this.outline.setColor(this.accent, 2.6);
    this.uniforms.uHatch.value = 9;
    return () => {
      this.renderer.setPixelRatio(ratio);
      this.renderer.setSize(size.x, size.y, false);
      this.outline.setColor(this.accent, 2.6 * ratio);
      this.uniforms.uHatch.value = hatch;
      this.render();
    };
  }

  /** Dibuja desde una cámara en el lienzo ya prestado. */
  private shoot(camera: Camera, aspect: number, options: { layers: boolean; background?: boolean; marks?: boolean }) {
    this.bounds();
    const cam = this.rig.detached(camera, aspect), target = new Vector3(...camera.target), distance = cam.position.distanceTo(target);
    setDepth(cam, distance, this.sphere);
    this.backdrop.mesh.material.uniforms.aspect!.value = aspect;
    this.plane.follow(target, distance);
    // Sin capas tampoco debe quedar la sombra de lo que hay en ellas.
    const redo = !options.layers && this.layers.visible;
    if (redo) { this.layers.visible = false; this.stale.shadows = true; }
    this.draw(cam, options);
    if (redo) { this.layers.visible = true; this.stale.shadows = true; }
  }

  /** Dibuja en el propio lienzo con el tamaño pedido y lo restaura antes de que el navegador lo muestre. */
  async capture({ width, height, camera, transparent = false, layers = true }: CaptureOptions): Promise<Blob> {
    const canvas = new OffscreenCanvas(width, height), back = this.borrow(width, height);
    try {
      this.shoot(camera ?? this.rig.get(), width / height, { layers, background: !transparent });
      canvas.getContext("2d")!.drawImage(this.renderer.domElement, 0, 0);
    } finally { back(); }
    return canvas.convertToBlob({ type: "image/png" });
  }
  film = (width: number, height: number): Film => {
    cancelAnimationFrame(this.raf); this.raf = 0; this.lent = true;
    for (const channel of [...this.tweens.keys()]) this.cancel(channel);
    const back = this.borrow(width, height);
    return {
      shot: (camera, layers) => {
        const off = this.layers.children.filter((x) => x.visible && !layers.includes(x.name));
        off.forEach((x) => { x.visible = false; });
        try { this.shoot(camera, width / height, { layers: true, marks: false }); } finally { off.forEach((x) => { x.visible = true; }); }
        return this.renderer.domElement;
      },
      end: () => { this.lent = false; this.last = 0; this.stale.shadows = true; back(); this.onResize(); this.invalidate(); },
    };
  };
}
