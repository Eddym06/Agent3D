/** La mano en 3D del taller: lo que hace la persona ahora, o la toma elegida, con su herramienta. Escena propia, con la luz del visor. */
import {
  Color, DirectionalLight, GridHelper, HemisphereLight, type LineBasicMaterial, Matrix4, Mesh, MeshBasicMaterial, NeutralToneMapping, PerspectiveCamera, PlaneGeometry, RingGeometry, Scene, ShadowMaterial, Spherical, Vector3, WebGLRenderer,
} from "three";
import { useStore } from "../../core/store";
import { handGeometry } from "../hands/form";
import { Hand } from "../hands/hand";
import { themed } from "../motion/theme";
import { buildReflections, environment } from "../viewer/environments";
import { drawn } from "./camera";
import { aperture, HOLDS, lerpPosture, OPEN, pinchPoint, seatWith, wrap } from "./grip";
import { HAND_MM } from "./landmarks";
import { replay } from "./play";
import { currentTake, handleOf, live, onLive, readyOf, toolOf, useStudio } from "./studio";
import { buildTool, type ToolModel } from "./tools";
import { type Posture } from "../hands/anatomy";
import type { Side } from "./types";

const MIRROR = new Matrix4().makeScale(-1, 1, 1);
const dark = () => themed("--bg").reduce((a, b) => a + b, 0) < 380;

export class Stage3D {
  private renderer: WebGLRenderer;
  private scene = new Scene();
  private camera = new PerspectiveCamera(32, 1, 5, 8000);
  private hands: Record<Side, Hand> = { right: new Hand(), left: new Hand() };
  private tool: ToolModel | null = null;
  private toolKey = "";
  private grid = new GridHelper(1600, 32);
  private floor = new Mesh(new PlaneGeometry(1600, 1600), new ShadowMaterial({ opacity: 0.16 }));
  private mark = new Mesh(new RingGeometry(5, 7, 40), new MeshBasicMaterial({ transparent: true, opacity: 0.8, depthTest: false }));
  private key = new DirectionalLight(0xffffff, 1.9);
  /** Desde detrás de la persona, como ella ve sus manos. */
  private orbit = new Spherical(620, 1.0, 0);
  private target = new Vector3(0, 0, 90);
  private aim = new Vector3(0, 0, 90);
  private raf = 0;
  private stale = true;
  private last = 0;
  private fresh = 0;
  private held = new Map<Side, { posture: Posture; on: number }>();
  private off: (() => void)[] = [];
  private lights: ReturnType<typeof buildReflections>;
  /** Fotogramas por segundo del 3D y lo que cuesta cada uno, para medirlo de verdad. */
  readonly stats = { frames: 0, since: performance.now(), fps: 0, cost: 0 };

  constructor(private canvas: HTMLCanvasElement) {
    this.renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
    this.renderer.toneMapping = NeutralToneMapping;
    this.renderer.shadowMap.enabled = true;
    this.lights = buildReflections(this.renderer, environment("studio"));
    this.scene.environment = this.lights.texture;
    this.scene.environmentIntensity = 0.8;
    this.key.castShadow = true;
    this.key.shadow.mapSize.set(1024, 1024);
    Object.assign(this.key.shadow.camera, { left: -330, right: 330, top: 330, bottom: -330, near: 50, far: 1600 });
    this.key.shadow.radius = 6; this.key.shadow.bias = -0.0008;
    this.grid.rotation.x = Math.PI / 2;
    this.floor.receiveShadow = true;
    this.mark.renderOrder = 9; this.mark.visible = false;
    this.scene.add(this.hands.right.group, this.hands.left.group, this.grid, this.floor, this.mark, this.key, this.key.target, new HemisphereLight(0xffffff, 0x9aa3a8, 0.5));
    this.camera.up.set(0, 0, 1);
    this.theme();
    this.controls();
    const size = new ResizeObserver(() => { this.stale = true; });
    size.observe(canvas);
    const scheme = matchMedia("(prefers-color-scheme: dark)"), later = () => requestAnimationFrame(() => this.theme());
    scheme.addEventListener("change", later);
    this.off.push(() => size.disconnect(), () => scheme.removeEventListener("change", later), onLive(() => { this.fresh = live.at; this.stale = true; }),
      useStudio.subscribe((s, old) => { if (s.take !== old.take) this.jump = true; this.stale = true; }), useStore.subscribe((s, old) => { if (s.ui.theme !== old.ui.theme) later(); }));
    // La malla de la mano tarda unas décimas la primera vez.
    handGeometry();
    this.raf = requestAnimationFrame(this.tick);
  }
  private jump = true;

  private theme() {
    const night = dark(), line = new Color(night ? "#5b6870" : "#8c989f");
    for (const h of Object.values(this.hands)) h.setTheme(night);
    const m = this.grid.material as LineBasicMaterial;
    m.vertexColors = false; m.color = line; m.transparent = true; m.opacity = night ? 0.32 : 0.38; m.needsUpdate = true; m.depthWrite = false;
    (this.floor.material as ShadowMaterial).opacity = night ? 0.42 : 0.17;
    const [r, g, b] = themed("--accent");
    (this.mark.material as MeshBasicMaterial).color.setRGB(r / 255, g / 255, b / 255);
    this.stale = true;
  }

  /** Arrastrar gira, la rueda acerca y el doble clic vuelve a la vista de la persona. */
  private controls() {
    const c = this.canvas;
    let from: { x: number; y: number } | null = null;
    const down = (e: PointerEvent) => { from = { x: e.clientX, y: e.clientY }; c.setPointerCapture(e.pointerId); };
    const go = (e: PointerEvent) => { if (!from) return; this.turn(-(e.clientX - from.x) * 0.007, -(e.clientY - from.y) * 0.006); from = { x: e.clientX, y: e.clientY }; };
    const up = () => { from = null; };
    const wheel = (e: WheelEvent) => { e.preventDefault(); this.zoom(Math.exp(e.deltaY * 0.001)); };
    const home = () => this.home();
    const keys = (e: KeyboardEvent) => {
      const k = ({ ArrowLeft: [-0.12, 0], ArrowRight: [0.12, 0], ArrowUp: [0, -0.1], ArrowDown: [0, 0.1] } as Record<string, [number, number]>)[e.key];
      if (k) this.turn(...k); else if (e.key === "+" || e.key === "-") this.zoom(e.key === "+" ? 0.9 : 1.1); else return;
      e.preventDefault(); e.stopPropagation();
    };
    c.addEventListener("pointerdown", down); c.addEventListener("pointermove", go); c.addEventListener("pointerup", up); c.addEventListener("pointercancel", up);
    c.addEventListener("wheel", wheel, { passive: false }); c.addEventListener("dblclick", home); c.addEventListener("keydown", keys);
  }
  turn(a: number, b: number) { this.orbit.theta += a; this.orbit.phi = Math.min(Math.max(this.orbit.phi + b, 0.08), 1.62); this.stale = true; }
  zoom(k: number) { this.orbit.radius = Math.min(Math.max(this.orbit.radius * k, 180), 2200); this.stale = true; }
  home() { this.orbit.set(620, 1.0, 0); this.stale = true; }

  private useTool(id: string, size: string | null) {
    const spec = toolOf(id), key = `${id}|${size}|${spec ? 1 : 0}`;
    if (key === this.toolKey) return this.tool;
    this.toolKey = key;
    if (this.tool) { this.scene.remove(this.tool.group); this.tool.dispose(); }
    this.tool = spec ? buildTool(spec, size) : null;
    if (this.tool) this.scene.add(this.tool.group);
    return this.tool;
  }

  private place(m: Matrix4 | null, open = 0) {
    if (!this.tool) return;
    this.tool.group.visible = m !== null;
    if (m) { this.tool.group.matrix.copy(m); this.tool.group.matrixWorldNeedsUpdate = true; this.tool.set({ open, spin: 0 }); }
  }

  /** La mano de ahora: con herramienta elegida, los dedos se cierran sobre el mango si la persona los tiene más o menos así. */
  private drawLive() {
    const s = useStudio.getState(), d = s.draft, spec = toolOf(d.tool, s.tools), k = s.bench.hand_mm / HAND_MM, seen = new Set<Side>(), model = this.useTool(d.tool, d.tool_size), handle = handleOf(spec, d.tool_size);
    let put: Matrix4 | null = null, open = 0;
    const mid = new Vector3();
    for (const h of live.hands) {
      const base = new Matrix4().compose(h.pos, h.quat, new Vector3(1, 1, 1));
      let posture = h.posture;
      if (h.side === d.hand && model && spec && handle) {
        const m = this.held.get(h.side) ?? { posture: h.posture, on: 0 };
        m.posture = lerpPosture(m.posture, h.posture, 0.12);
        const own = seatWith(spec.grip, handle, spec.motion, m.posture, k, d.fit, "right"), closed = wrap(lerpPosture(OPEN[spec.grip], m.posture, 0.35), handle, own, k, HOLDS[spec.grip]).posture;
        // Mano abierta: no está cogiendo nada, así que no se fuerza.
        const bent = (h.posture.middle[1] + h.posture.middle[2] + h.posture.ring[1] + h.posture.ring[2]) / 4, want = spec.grip === "precision" ? (aperture(h.posture) < 45 ? 1 : 0) : bent > 26 ? 1 : 0;
        m.on += (want - m.on) * 0.2;
        this.held.set(h.side, m);
        posture = lerpPosture(h.posture, closed, m.on);
        put = base.clone().multiply(d.hand === "left" ? MIRROR.clone().multiply(own).multiply(MIRROR) : own);
        open = aperture(h.posture);
      }
      const world = base.scale(new Vector3(k, k, k));
      this.hands[h.side].set(posture, h.side === "left" ? world.multiply(MIRROR) : world, 1);
      seen.add(h.side);
      mid.add(new Vector3(0, 60, -10).applyMatrix4(world));
    }
    for (const side of ["right", "left"] as const) if (!seen.has(side)) this.hands[side].hide();
    this.place(put, open);
    this.mark.visible = false;
    if (live.hands.length) this.aim.copy(mid.divideScalar(live.hands.length));
  }

  private drawTake() {
    const s = useStudio.getState(), take = currentTake(s), r = take && readyOf(take, s.draft, s.tools);
    if (!take || !r) { this.drawLive(); return; }
    this.useTool(s.draft.tool, s.draft.tool_size);
    const at = replay(r.motion, s.at), seen = new Set<Side>();
    for (const h of at.hands) { this.hands[h.side].set(h.posture, h.world, 1); seen.add(h.side); }
    for (const side of ["right", "left"] as const) if (!seen.has(side)) this.hands[side].hide();
    this.place(at.tool, at.open);
    // El punto de trabajo: donde quedaría el tornillo.
    this.mark.visible = true;
    this.mark.matrixAutoUpdate = false;
    this.mark.matrix.copy(r.motion.work); this.mark.matrixWorldNeedsUpdate = true;
    // Se encuadra la mano mientras actúa, no como empieza: al principio puede estar lejos del punto de trabajo.
    if (this.jump) { const main = replay(r.motion, r.motion.phases.act).hands[0]!, p = pinchPoint(main.posture).applyMatrix4(main.world); this.aim.copy(new Vector3().setFromMatrixPosition(r.motion.work)).lerp(p, 0.5); }
  }

  private tick = (now: number) => {
    this.raf = requestAnimationFrame(this.tick);
    const dt = Math.min((now - this.last) / 1000, 0.1), s = useStudio.getState();
    this.last = now;
    const take = s.playing ? currentTake(s) : null;
    if (take) {
      const next = s.at + dt * s.speed;
      useStudio.setState({ at: next > take.trim[1] ? take.trim[0] : Math.max(next, take.trim[0]) });
      this.stale = true;
    }
    // La cámara acompaña a la mano despacio, sin marear.
    const far = this.aim.distanceTo(this.target);
    if (this.jump && far > 0) { this.target.copy(this.aim); this.jump = false; this.stale = true; }
    else if (far > 0.5) { this.target.lerp(this.aim, far > 120 ? 0.08 : 0.03); this.stale = true; }
    if (!this.stale || document.hidden) return;
    this.stale = false;
    const start = performance.now();
    this.resize();
    if (s.take) this.drawTake(); else this.drawLive();
    const o = this.orbit, eye = new Vector3(Math.sin(o.theta) * Math.sin(o.phi), -Math.cos(o.theta) * Math.sin(o.phi), Math.cos(o.phi)).multiplyScalar(o.radius);
    this.camera.position.copy(this.target).add(eye);
    this.camera.lookAt(this.target);
    // Tras guardar, el origen es la punta: la mesa se baja para no cortar la mano.
    const low = s.take ? Math.min(0, this.target.z - 90) : 0;
    this.grid.position.z = this.floor.position.z = low;
    this.grid.position.x = Math.round(this.target.x / 50) * 50; this.grid.position.y = Math.round(this.target.y / 50) * 50;
    this.floor.position.x = this.target.x; this.floor.position.y = this.target.y;
    this.key.target.position.copy(this.target); this.key.position.copy(this.target).add(new Vector3(180, -240, 620));
    this.renderer.render(this.scene, this.camera);
    if (this.fresh && !s.take) { drawn(this.fresh); this.fresh = 0; }
    this.stats.cost += (performance.now() - start - this.stats.cost) * 0.05;
    this.stats.frames++;
    if (now - this.stats.since > 1000) { this.stats.fps = (this.stats.frames * 1000) / (now - this.stats.since); this.stats.frames = 0; this.stats.since = now; }
  };

  private resize() {
    const { clientWidth: w, clientHeight: h } = this.canvas, ratio = Math.min(devicePixelRatio, 2);
    if (!w || !h || (this.canvas.width === Math.round(w * ratio) && this.canvas.height === Math.round(h * ratio))) return;
    this.renderer.setPixelRatio(ratio);
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
  }

  dispose() {
    cancelAnimationFrame(this.raf);
    this.off.forEach((f) => f());
    this.tool?.dispose();
    Object.values(this.hands).forEach((h) => h.dispose());
    this.lights.dispose();
    this.renderer.dispose();
    this.renderer.forceContextLoss();
  }
}
