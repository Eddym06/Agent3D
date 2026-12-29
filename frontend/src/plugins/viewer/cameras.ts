/** Cámaras: perspectiva y ortográfica con los mismos datos (posición, objetivo y ángulo), y su control. */
import { type Box3, OrthographicCamera, PerspectiveCamera, type Sphere, Vector3 } from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import type { Camera } from "../../core/contract.gen";

export type ViewCamera = PerspectiveCamera | OrthographicCamera;
export type ViewName = "iso" | "front" | "back" | "right" | "left" | "top" | "bottom";
/** Hacia dónde está la cámara. Igual que VIEWS en backend/agent3d/plugins/view.py. */
export const VIEWS: Record<ViewName, [number, number, number]> = {
  iso: [1, -1.25, 0.85], front: [0, -1, 0], back: [0, 1, 0], right: [1, 0, 0], left: [-1, 0, 0], top: [0, -1e-4, 1], bottom: [0, -1e-4, -1],
};

/** Las cámaras guardadas y los encuadres se piensan apaisados. Más estrecho que esto, se conserva el ancho visible y se ve más alto. */
const NARROW = 1.1;
/** Tangente de medio ángulo vertical con esa proporción de pantalla. */
export const halfHeight = (fov: number, aspect: number) => Math.tan((fov * Math.PI) / 360) * Math.max(1, NARROW / aspect);
export const verticalFov = (fov: number, aspect: number) => (Math.atan(halfHeight(fov, aspect)) * 360) / Math.PI;

/** Coloca una cámara a partir del contrato. En ortográfica, el alto visible es el que tendría la perspectiva en el objetivo. */
export function applyCamera(cam: ViewCamera, c: Camera, aspect: number, scene: Sphere) {
  cam.up.set(...c.up);
  cam.position.set(...c.position);
  cam.lookAt(...c.target);
  const distance = Math.max(cam.position.distanceTo(new Vector3(...c.target)), 1e-4);
  if (cam instanceof PerspectiveCamera) {
    cam.fov = verticalFov(c.fov, aspect);
    cam.aspect = aspect;
  } else {
    const h = distance * halfHeight(c.fov, aspect);
    cam.top = h; cam.bottom = -h; cam.left = -h * aspect; cam.right = h * aspect; cam.zoom = 1;
  }
  setDepth(cam, distance, scene);
  cam.updateMatrixWorld(true);
}

/** Planos de recorte ajustados a la escena: así no hay parpadeo de profundidad en piezas de 1 mm ni de 10 m. */
export function setDepth(cam: ViewCamera, distance: number, scene: Sphere) {
  const forward = cam.getWorldDirection(new Vector3());
  const depth = scene.center.clone().sub(cam.position).dot(forward);
  const radius = Math.max(scene.radius, 1e-3) * 1.05;
  if (cam instanceof PerspectiveCamera) {
    // El suelo llega más cerca que las piezas: un plano cercano ajustado solo a ellas lo cortaba y dejaba una franja vacía abajo.
    cam.near = Math.max(Math.min(depth - radius, distance * 0.04), distance / 400, 1e-3);
    cam.far = Math.max(depth + radius, distance * 6, cam.near * 10);
  } else {
    // Un ortográfico puede tener la pieza detrás de la cámara: el plano cercano admite valores negativos.
    cam.near = Math.min(depth - radius, -distance * 4);
    cam.far = Math.max(depth + radius, distance * 6);
  }
  cam.updateProjectionMatrix();
}

/** Distancia mínima a la que una caja cabe entera mirando en `dir` (hacia la cámara). `fill` es la parte útil del ancho y del alto. */
export function fitBox(box: Box3, dir: Vector3, fov: number, aspect: number, orthographic: boolean, fill: [number, number]): number {
  const center = box.getCenter(new Vector3()), back = dir.clone().normalize();
  const right = new Vector3(0, 0, 1).cross(back);
  if (right.lengthSq() < 1e-10) right.set(1, 0, 0);
  right.normalize();
  const up = back.clone().cross(right), tan = halfHeight(fov, aspect), v = new Vector3();
  let distance = 0;
  for (let i = 0; i < 8; i++) {
    v.set(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).sub(center);
    const wide = Math.max(Math.abs(v.dot(right)) / (tan * aspect * fill[0]), Math.abs(v.dot(up)) / (tan * fill[1]));
    distance = Math.max(distance, wide + (orthographic ? 0 : v.dot(back)));
  }
  return distance;
}

export class CameraRig {
  readonly perspective = new PerspectiveCamera(35, 1, 1, 20000);
  readonly orthographic = new OrthographicCamera(-1, 1, 1, -1, 1, 20000);
  readonly controls: OrbitControls;
  private aspect = 1;
  private fov = 35;
  sphere: Sphere;

  constructor(canvas: HTMLCanvasElement, sphere: Sphere) {
    this.sphere = sphere;
    for (const c of [this.perspective, this.orthographic]) { c.up.set(0, 0, 1); c.position.set(260, -320, 220); }
    this.controls = new OrbitControls<ViewCamera>(this.perspective, canvas) as OrbitControls;
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.14;
    this.controls.zoomToCursor = true;
    this.controls.zoomSpeed = 1.1;
  }

  get active(): ViewCamera { return this.controls.object as ViewCamera; }
  get isOrthographic() { return this.active === this.orthographic; }
  get distance() { return this.active.position.distanceTo(this.controls.target); }

  resize(aspect: number) { this.aspect = aspect; this.refresh(); }

  /** Tras cada movimiento: el zoom ortográfico se convierte en distancia y se ajusta la profundidad. */
  refresh() {
    const cam = this.active;
    if (cam instanceof OrthographicCamera && cam.zoom !== 1) {
      const away = cam.position.clone().sub(this.controls.target).divideScalar(cam.zoom);
      cam.position.copy(this.controls.target).add(away);
      cam.zoom = 1;
    }
    const distance = this.distance;
    if (cam instanceof OrthographicCamera) {
      const h = distance * halfHeight(this.fov, this.aspect);
      cam.top = h; cam.bottom = -h; cam.left = -h * this.aspect; cam.right = h * this.aspect;
    } else {
      cam.aspect = this.aspect;
      cam.fov = verticalFov(this.fov, this.aspect);
    }
    setDepth(cam, distance, this.sphere);
  }

  limits(size: number) {
    this.controls.minDistance = size * 0.01;
    this.controls.maxDistance = size * 60;
  }

  get(): Camera {
    return {
      position: this.active.position.toArray(), target: this.controls.target.toArray(), up: [0, 0, 1], fov: this.fov,
      projection: this.isOrthographic ? "orthographic" : "perspective",
    };
  }

  set(c: Camera) {
    this.fov = c.fov;
    const cam = c.projection === "orthographic" ? this.orthographic : this.perspective;
    cam.position.set(...c.position);
    this.controls.object = cam;
    this.controls.target.set(...c.target);
    cam.lookAt(this.controls.target);
    this.refresh();
    cam.updateMatrixWorld(true);
  }

  /** Cámara suelta para capturas, sin tocar la del usuario. */
  detached(c: Camera, aspect: number): ViewCamera {
    const cam = c.projection === "orthographic" ? new OrthographicCamera() : new PerspectiveCamera();
    applyCamera(cam, c, aspect, this.sphere);
    return cam;
  }

  dispose() { this.controls.dispose(); }
}

/** Paso intermedio entre dos cámaras. La distancia va aparte para girar alrededor de la pieza y no atravesarla. */
export function blendCamera(a: Camera, b: Camera, k: number): Camera {
  if (k >= 1) return b;
  const t0 = new Vector3(...a.target), t1 = new Vector3(...b.target);
  const va = new Vector3(...a.position).sub(t0), vb = new Vector3(...b.position).sub(t1);
  const la = Math.max(va.length(), 1e-6), lb = Math.max(vb.length(), 1e-6);
  const distance = la * (lb / la) ** k;
  // Se gira en azimut y elevación, sin pasar por el polo: el horizonte nunca se inclina.
  const angle = (v: Vector3, l: number) => ({ az: Math.atan2(v.y, v.x), el: Math.asin(Math.min(Math.max(v.z / l, -1), 1)), flat: Math.hypot(v.x, v.y) / l });
  const p = angle(va, la), q = angle(vb, lb);
  // En vista cenital el azimut lo marca la pantalla: casi siempre -Y, que es hacia donde mira VIEWS.top.
  let turn = q.az - p.az;
  turn -= Math.round(turn / (2 * Math.PI)) * 2 * Math.PI;
  const az = p.az + turn * k, el = p.el + (q.el - p.el) * k;
  const target = t0.lerp(t1, k);
  const safe = Math.min(Math.max(el, -Math.PI / 2 + 1e-4), Math.PI / 2 - 1e-4);
  const dir = new Vector3(Math.cos(az) * Math.cos(safe), Math.sin(az) * Math.cos(safe), Math.sin(safe));
  return { ...b, position: target.clone().addScaledVector(dir, distance).toArray(), target: target.toArray(), fov: a.fov + (b.fov - a.fov) * k };
}

export const sameCamera = (a: Camera, b: Camera) => {
  const scale = Math.max(Math.hypot(...a.position.map((v, i) => v - a.target[i]!)), 1e-6);
  const near = (x: readonly number[], y: readonly number[]) => x.every((v, i) => Math.abs(v - y[i]!) < scale * 1e-4);
  return a.projection === b.projection && Math.abs(a.fov - b.fov) < 1e-3 && near(a.position, b.position) && near(a.target, b.target);
};
