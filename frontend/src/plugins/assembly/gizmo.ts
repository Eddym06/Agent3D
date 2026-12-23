/**
 * Tirador para mover y girar con el puntero: flechas, arcos y planos a la vez, con tamaño constante en pantalla.
 * No sabe de piezas ni de comandos: avisa de cada movimiento y de cómo terminó.
 */
import {
  type Camera, Color, ConeGeometry, CylinderGeometry, DoubleSide, Group, type Intersection, Matrix4, Mesh, MeshBasicMaterial, PerspectiveCamera, PlaneGeometry,
  Quaternion, Raycaster, TorusGeometry, Vector2, Vector3,
} from "three";
import type { SceneApi } from "../../core/scene";
import { across, alongAxis, aroundAxis, unwrap } from "./rigid";

export type HandleKind = "slide" | "spin" | "plane";
export interface Handle { id: string; kind: HandleKind; dir: Vector3; color: string; /** Anillo entero en vez de un cuarto. */ full?: boolean }
export interface Motion { handle: Handle; /** mm o radianes a lo largo o alrededor de dir. */ amount: number; /** Desplazamiento en el mundo. */ shift: Vector3; fine: boolean }
export interface GizmoEvents { start: (h: Handle) => void; move: (m: Motion) => void; end: (h: Handle) => void; cancel: () => void }

const SIZE = 100, HALO = 0.013, ARC = 0.74, SQUARE = [0.2, 0.42] as const, NEAR = 9;
const UP = new Vector3(0, 1, 0);

export class Gizmo {
  readonly object = new Group();
  private handles: { handle: Handle; group: Group; material: MeshBasicMaterial; halo: MeshBasicMaterial; meshes: Mesh[] }[] = [];
  private pivot = new Vector3();
  private hover: Handle | null = null;
  private held: { handle: Handle; pointer: number; start: number; total: number; from: Vector3; zero: Vector3; at: Vector2; tangent: boolean } | null = null;
  private host: HTMLElement;
  private off: () => void;
  private accent = new Color();
  private under = new Color();

  constructor(private scene: SceneApi, private on: GizmoEvents) {
    this.host = scene.three.canvas.parentElement!;
    // Se escucha antes que la cámara y la selección: si el puntero está en el tirador, ellas no se enteran.
    const add = <K extends keyof HTMLElementEventMap>(name: K, fn: (e: HTMLElementEventMap[K]) => void) => {
      this.host.addEventListener(name, fn, true);
      return () => this.host.removeEventListener(name, fn, true);
    };
    const offs = [add("pointerdown", this.down), add("pointermove", this.track), add("pointerup", this.up), add("pointercancel", this.lost)];
    window.addEventListener("keydown", this.key, true);
    const layer = scene.addLayer("assembly.gizmo", this.object);
    this.off = () => { offs.forEach((f) => f()); window.removeEventListener("keydown", this.key, true); layer(); };
  }

  dispose() {
    this.abort();
    this.leave();
    this.clear();
    this.off();
  }

  get dragging() { return this.held !== null; }

  setColors(accent: Color, under: Color) { this.accent.copy(accent); this.under.copy(under); this.paint(); }

  setHandles(handles: Handle[]) {
    if (this.held) return;
    this.clear();
    for (const handle of handles) this.build(handle);
    this.paint();
  }

  setPivot(p: Vector3) { this.pivot.copy(p); this.scene.invalidate(); }

  /** Termina el arrastre sin aplicar nada. */
  abort() {
    if (!this.held) return;
    this.release();
    this.on.cancel();
  }

  private clear() {
    for (const h of this.handles) { h.meshes.forEach((m) => m.geometry.dispose()); h.material.dispose(); h.halo.dispose(); this.object.remove(h.group); }
    this.handles = [];
    this.scene.invalidate();
  }

  // --- Forma ------------------------------------------------------------------------------

  private build(handle: Handle) {
    const group = new Group();
    const flat = { transparent: true, depthTest: false, depthWrite: false, toneMapped: false, side: DoubleSide };
    const material = new MeshBasicMaterial({ color: handle.color, ...flat }), halo = new MeshBasicMaterial(flat);
    const meshes: Mesh[] = [];
    const add = (mesh: Mesh) => { mesh.renderOrder = mesh.material === halo ? 19 : 20; mesh.frustumCulled = false; mesh.updateMatrix(); this.follow(mesh, handle); meshes.push(mesh); group.add(mesh); };
    if (handle.kind === "slide") {
      const shaft = new Mesh(new CylinderGeometry(0.014, 0.014, 0.66, 10), material), tip = new Mesh(new ConeGeometry(0.052, 0.17, 20), material);
      const under = new Mesh(new CylinderGeometry(0.014 + HALO, 0.014 + HALO, 0.68, 10), halo), cap = new Mesh(new ConeGeometry(0.052 + HALO * 1.6, 0.17 + HALO * 4, 20), halo);
      shaft.position.y = under.position.y = 0.52; tip.position.y = cap.position.y = 0.92;
      add(under); add(cap); add(shaft); add(tip);
    } else if (handle.kind === "spin") {
      for (const [r, m] of [[0.014 + HALO, halo], [0.014, material]] as const) add(new Mesh(new TorusGeometry(ARC, r, 8, handle.full ? 96 : 40, handle.full ? Math.PI * 2 : Math.PI / 2), m));
    } else {
      const [a, b] = SQUARE, square = new Mesh(new PlaneGeometry(b - a, b - a), material);
      square.position.set((a + b) / 2, (a + b) / 2, 0);
      add(square);
    }
    this.object.add(group);
    this.handles.push({ handle, group, material, halo, meshes });
  }

  /** Se coloca justo antes de dibujarse, con la cámara de esa pasada: así también sale bien en las capturas. */
  private follow(mesh: Mesh, handle: Handle) {
    mesh.matrixAutoUpdate = mesh.matrixWorldAutoUpdate = false;
    mesh.onBeforeRender = (renderer, _s, camera) => {
      const height = renderer.getSize(new Vector2()).y;
      mesh.matrixWorld.multiplyMatrices(this.frame(handle, camera, height), mesh.matrix);
    };
  }

  private scale(camera: Camera, height: number): number {
    const e = camera.projectionMatrix.elements;
    if (!(camera instanceof PerspectiveCamera)) return (2 / e[5]! / height) * SIZE;
    const depth = -this.pivot.clone().applyMatrix4(camera.matrixWorldInverse).z;
    return ((2 * Math.max(depth, 1e-3)) / e[5]! / height) * SIZE;
  }

  private eye(camera: Camera): Vector3 {
    return camera instanceof PerspectiveCamera ? camera.position.clone().sub(this.pivot).normalize() : camera.getWorldDirection(new Vector3()).negate();
  }

  /** Ejes de un arco o plano, girados hacia el cuadrante que mira a la cámara. */
  private quadrant(handle: Handle, camera: Camera): [Vector3, Vector3] {
    const others = this.handles.filter((h) => h.handle.kind === "slide" && Math.abs(h.handle.dir.dot(handle.dir)) < 0.1).map((h) => h.handle.dir);
    const [u, v] = others.length === 2 ? [others[0]!.clone(), others[1]!.clone()] : across(handle.dir);
    const eye = this.eye(camera);
    if (u.dot(eye) < 0) u.negate();
    if (v.dot(eye) < 0) v.negate();
    return [u, v];
  }

  private frame(handle: Handle, camera: Camera, height: number): Matrix4 {
    const s = this.scale(camera, height), m = new Matrix4();
    if (handle.kind === "slide") return m.compose(this.pivot, new Quaternion().setFromUnitVectors(UP, handle.dir), new Vector3(s, s, s));
    const [u, v] = this.quadrant(handle, camera);
    return m.makeBasis(u, v, u.clone().cross(v)).scale(new Vector3(s, s, s)).setPosition(this.pivot);
  }

  private paint() {
    const active = this.held?.handle ?? this.hover;
    for (const { handle, material, halo } of this.handles) {
      const on = active?.id === handle.id, away = this.held !== null && !on;
      if (on) material.color.copy(this.accent); else material.color.set(handle.color);
      material.opacity = away ? 0.12 : handle.kind === "plane" ? (on ? 0.85 : 0.5) : 1;
      halo.color.copy(this.under);
      halo.opacity = away ? 0 : on ? 0.95 : 0.6;
    }
    this.scene.invalidate();
  }

  // --- Puntero ----------------------------------------------------------------------------

  private caster(e: PointerEvent) {
    const r = this.scene.three.canvas.getBoundingClientRect(), ray = new Raycaster(), camera = this.scene.three.camera;
    camera.updateMatrixWorld();
    ray.setFromCamera(new Vector2(((e.clientX - r.left) / r.width) * 2 - 1, 1 - ((e.clientY - r.top) / r.height) * 2), camera as PerspectiveCamera);
    return ray;
  }

  /** Tirador bajo el puntero, medido en píxeles: un objetivo cómodo aunque el trazo sea fino. */
  private at(e: PointerEvent): Handle | null {
    const canvas = this.scene.three.canvas, r = canvas.getBoundingClientRect(), camera = this.scene.three.camera;
    const x = e.clientX - r.left, y = e.clientY - r.top, reach = e.pointerType === "touch" ? NEAR * 2 : NEAR;
    let best: { handle: Handle; d: number } | null = null;
    const ray = this.caster(e);
    for (const { handle, meshes } of this.handles) {
      const m = this.frame(handle, camera, r.height);
      const px = (p: Vector3) => { const q = this.scene.project(p.applyMatrix4(m).toArray()); return new Vector2(q.x, q.y); };
      let d = Infinity;
      if (handle.kind === "plane") {
        const hits: Intersection[] = [];
        meshes[0]!.matrixWorld.multiplyMatrices(m, meshes[0]!.matrix);
        meshes[0]!.raycast(ray, hits);
        if (hits.length) d = NEAR * 0.6;
      } else {
        const points = handle.kind === "slide" ? [new Vector3(0, 0.2, 0), new Vector3(0, 1.02, 0)]
          : Array.from({ length: handle.full ? 49 : 13 }, (_, i) => new Vector3(Math.cos((i * Math.PI) / 24) * ARC, Math.sin((i * Math.PI) / 24) * ARC, 0));
        const line = points.map(px);
        for (let i = 1; i < line.length; i++) d = Math.min(d, segmentDistance(x, y, line[i - 1]!, line[i]!));
      }
      if (d < reach && (!best || d < best.d)) best = { handle, d };
    }
    return best?.handle ?? null;
  }

  private point = (h: NonNullable<Gizmo["held"]>, e: PointerEvent): number | Vector3 | null => {
    const { ray } = this.caster(e), { handle, from } = h;
    if (handle.kind === "slide") return alongAxis(ray, from, handle.dir);
    if (handle.kind === "spin" && !h.tangent) return aroundAxis(ray, from, handle.dir, h.zero);
    if (handle.kind === "spin") {
      // Plano visto de canto: se gira arrastrando de lado, como una rueda.
      const side = handle.dir.clone().cross(this.eye(this.scene.three.camera)).normalize();
      const s = alongAxis(ray, from, side);
      return s === null ? null : s / (this.scale(this.scene.three.camera, this.scene.three.canvas.clientHeight) * ARC);
    }
    const slope = ray.direction.dot(handle.dir);
    return Math.abs(slope) < 0.02 ? null : ray.origin.clone().addScaledVector(ray.direction, from.clone().sub(ray.origin).dot(handle.dir) / slope);
  };

  private grab = new Vector3();

  private down = (e: PointerEvent) => {
    if (e.button !== 0 || this.held || !this.handles.length) return;
    const handle = this.at(e);
    if (!handle) return;
    e.stopPropagation();
    e.preventDefault();
    const zero = across(handle.dir)[0];
    const held = { handle, pointer: e.pointerId, start: 0, total: 0, from: this.pivot.clone(), zero, at: new Vector2(e.clientX, e.clientY), tangent: Math.abs(this.eye(this.scene.three.camera).dot(handle.dir)) < 0.2 };
    const p = this.point(held, e);
    if (p === null) return;
    if (typeof p === "number") held.start = p; else this.grab.copy(p);
    this.held = held;
    this.hover = handle;
    this.scene.three.canvas.setPointerCapture(e.pointerId);
    this.host.style.cursor = "grabbing";
    this.paint();
    this.on.start(handle);
  };

  private track = (e: PointerEvent) => {
    const h = this.held;
    if (!h) {
      if (e.buttons || e.pointerType === "touch") return;
      const next = this.handles.length ? this.at(e) : null;
      if (next) { e.stopPropagation(); this.host.style.cursor = "grab"; } else if (this.hover) this.host.style.cursor = "";
      if (next?.id !== this.hover?.id) { this.hover = next; this.paint(); this.onHover?.(next !== null); }
      return;
    }
    e.stopPropagation();
    if (e.pointerId !== h.pointer) return;
    const p = this.point(h, e);
    if (p === null) return;
    const shift = new Vector3();
    if (typeof p === "number") {
      h.total = h.handle.kind === "spin" ? unwrap(h.total, p - h.start) : p - h.start;
      if (h.handle.kind === "slide") shift.copy(h.handle.dir).multiplyScalar(h.total);
    } else shift.copy(p).sub(this.grab);
    this.on.move({ handle: h.handle, amount: h.total, shift, fine: e.shiftKey });
  };

  /** El puntero entró o salió del tirador. */
  onHover?: (inside: boolean) => void;

  private up = (e: PointerEvent) => {
    const h = this.held;
    if (!h || e.pointerId !== h.pointer) return;
    e.stopPropagation();
    this.release();
    this.on.end(h.handle);
  };

  private lost = (e: PointerEvent) => { if (e.pointerId === this.held?.pointer) this.abort(); };

  private release() {
    const h = this.held;
    this.held = null;
    this.hover = null;
    this.host.style.cursor = "";
    if (h && this.scene.three.canvas.hasPointerCapture(h.pointer)) this.scene.three.canvas.releasePointerCapture(h.pointer);
    // Al soltar llega un clic que no es de selección.
    const swallow = (c: MouseEvent) => { c.stopPropagation(); };
    this.host.addEventListener("click", swallow, { capture: true, once: true });
    setTimeout(() => this.host.removeEventListener("click", swallow, true), 60);
    this.paint();
  }

  private leave() { if (this.hover) this.host.style.cursor = ""; this.hover = null; }

  private key = (e: KeyboardEvent) => {
    if (e.key !== "Escape" || !this.held) return;
    e.stopImmediatePropagation();
    e.preventDefault();
    this.abort();
  };
}

export function segmentDistance(x: number, y: number, a: Vector2, b: Vector2): number {
  const dx = b.x - a.x, dy = b.y - a.y, l = dx * dx + dy * dy;
  const k = l ? Math.min(Math.max(((x - a.x) * dx + (y - a.y) * dy) / l, 0), 1) : 0;
  return Math.hypot(x - a.x - dx * k, y - a.y - dy * k);
}
