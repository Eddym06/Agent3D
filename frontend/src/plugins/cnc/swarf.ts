/** Viruta y refrigerante. Es dibujo: la cantidad de viruta sigue al material quitado y sale hacia atrás del avance, pero no se calcula ni el líquido ni el calor. */
import { AdditiveBlending, type BufferGeometry, Color, CylinderGeometry, DoubleSide, DynamicDrawUsage, Euler, Group, IcosahedronGeometry, InstancedMesh, Matrix4, Mesh, MeshBasicMaterial, MeshStandardMaterial, Quaternion, TorusGeometry, Vector3 } from "three";
import type { Kit } from "../making/machines";

const MOST = 1400, GRAVITY = 9810, UP = new Vector3(0, 0, 1);

/** Virutas que saltan del filo, caen y se quedan donde caen, en los ejes del bloque: viajan con la mesa. */
export class Swarf {
  readonly mesh: InstancedMesh;
  private p = new Float32Array(MOST * 3); private v = new Float32Array(MOST * 3); private size = new Float32Array(MOST); private flying = new Uint8Array(MOST); private spin = new Float32Array(MOST * 3);
  private next = 0; private debt = 0; private used = 0;
  private _m = new Matrix4(); private _q = new Quaternion(); private _e = new Euler(); private _s = new Vector3(); private _at3 = new Vector3();
  /** `floor`: altura a la que se para una viruta en ese punto. */
  constructor(k: Kit, color: string, metal: boolean, private floor: (x: number, y: number) => number) {
    const g: BufferGeometry = metal ? new TorusGeometry(1, 0.26, 4, 9, 4.6) : new TorusGeometry(0.9, 0.34, 3, 7, 3.2);
    this.mesh = k.keep(new InstancedMesh(k.keep(g), k.keep(new MeshStandardMaterial({ color, roughness: metal ? 0.28 : 0.75, metalness: metal ? 0.9 : 0, side: DoubleSide })), MOST));
    this.mesh.instanceMatrix.setUsage(DynamicDrawUsage);
    this.mesh.frustumCulled = false; this.mesh.count = 0; this.mesh.castShadow = false;
  }
  clear() { this.used = this.next = this.debt = 0; this.flying.fill(0); this.mesh.count = 0; }
  /** `cut`: material quitado desde el último fotograma, mm³. `feed`: hacia dónde avanza. Devuelve si algo se mueve. */
  update(dt: number, at: Vector3 | null, r: number, cut: number, feed: Vector3, turn: number): boolean {
    if (at && cut > 0) {
      const size = Math.min(Math.max(r * 0.2, 0.8), 2.6);
      this.debt = Math.min(this.debt + Math.max(cut / (size ** 3 * 3.2), 0.6), 30);
      const back = feed.x || feed.y ? Math.atan2(-feed.y, -feed.x) : Math.random() * 6.28;
      for (; this.debt >= 1; this.debt--) {
        const i = this.next, a = back + turn * 0.5 + (Math.random() - 0.5) * 1.5, fast = 260 + Math.random() * 520;
        this.next = (i + 1) % MOST; this.used = Math.min(this.used + 1, MOST);
        this.p.set([at.x + Math.cos(a) * r, at.y + Math.sin(a) * r, at.z + Math.random() * r * 0.6 + 0.3], i * 3);
        this.v.set([Math.cos(a) * fast, Math.sin(a) * fast, 180 + Math.random() * 620], i * 3);
        this.spin.set([Math.random() * 6.28, Math.random() * 6.28, Math.random() * 6.28], i * 3);
        this.size[i] = size * (0.6 + Math.random() * 0.8); this.flying[i] = 1;
      }
    }
    const m = this._m, q = this._q, e = this._e, s = this._s, at3 = this._at3;
    let any = false;
    const h = Math.min(dt, 0.05);
    for (let i = 0; i < this.used; i++) {
      if (!this.flying[i]) continue;
      any = true;
      const j = i * 3;
      this.v[j + 2]! -= GRAVITY * h * 0.35; // Algo más lento que en la realidad, para que se vea
      for (let n = 0; n < 3; n++) this.p[j + n]! += this.v[j + n]! * h;
      const z = this.floor(this.p[j]!, this.p[j + 1]!) + this.size[i]! * 0.3;
      if (this.p[j + 2]! <= z && this.v[j + 2]! < 0) { this.p[j + 2] = z; this.flying[i] = 0; this.spin[j] = Math.random() * 0.6 - 0.3; this.spin[j + 1] = Math.random() * 0.6 - 0.3; } else { this.spin[j]! += h * 17; this.spin[j + 1]! += h * 11; }
      m.compose(at3.set(this.p[j]!, this.p[j + 1]!, this.p[j + 2]!), q.setFromEuler(e.set(this.spin[j]!, this.spin[j + 1]!, this.spin[j + 2]!)), s.setScalar(this.size[i]!));
      this.mesh.setMatrixAt(i, m);
    }
    this.mesh.count = this.used;
    if (any) this.mesh.instanceMatrix.needsUpdate = true;
    return any;
  }
}

const DROPS = 360, JET_SEGS = 7;
/** El chorro parabólico de taladrina emulsionada desde las boquillas hasta la punta y su salpicadura radial. */
export class Coolant {
  readonly root = new Group();
  private jets: Mesh[][]; private drops: InstancedMesh; private seed = Float32Array.from({ length: DROPS * 4 }, () => Math.random()); private time = 0; private flow = 0;
  private _m = new Matrix4(); private _q = new Quaternion(); private _p0 = new Vector3(); private _p1 = new Vector3(); private _seg = new Vector3(); private _dir = new Vector3(); private _ctrl = new Vector3(); private _end = new Vector3(); private _s = new Vector3(); private _horiz = new Vector3();
  constructor(k: Kit, count: number, private scale: number) {
    // Taladrina emulsionada blanco-azulada (más opaca y brillante que agua pura)
    const wet = k.keep(new MeshStandardMaterial({ color: "#e4f2f6", emissive: "#b7d5df", emissiveIntensity: 0.16, roughness: 0.12, metalness: 0.02, transparent: true, opacity: 0.68, depthWrite: false }));
    const g = k.keep(new CylinderGeometry(1.05, 0.92, 1, 8, 1, true).rotateX(Math.PI / 2).translate(0, 0, 0.5));
    this.jets = Array.from({ length: count }, () =>
      Array.from({ length: JET_SEGS }, () => { const j = new Mesh(g, wet); this.root.add(j); return j; })
    );
    this.drops = k.keep(new InstancedMesh(k.keep(new IcosahedronGeometry(1, 0)), k.keep(new MeshBasicMaterial({ color: new Color("#d9eef4"), transparent: true, opacity: 0.58, blending: AdditiveBlending, depthWrite: false })), DROPS));
    this.drops.frustumCulled = false;
    this.root.add(this.drops);
    this.root.visible = false;
  }
  /** `mode`: 0 cerrado, 1 chorro, 2 niebla. Se abre y se cierra en un cuarto de segundo. */
  update(dt: number, mode: number, from: Vector3[], tip: Vector3, r: number): boolean {
    this.flow = Math.min(Math.max(this.flow + (mode ? dt : -dt) * 4, 0), 1);
    this.root.visible = this.flow > 0;
    if (!this.root.visible) return false;
    this.time += dt;
    const m = this._m, q = this._q, p0 = this._p0, p1 = this._p1, seg = this._seg, dir = this._dir, ctrl = this._ctrl, end = this._end, s = this._s, horiz = this._horiz, f = this.scale;
    this.jets.forEach((chain, i) => {
      const origin = from[i]!;
      end.copy(tip);
      // Apunta al borde exterior del filo de la fresa
      dir.copy(end).sub(origin);
      horiz.copy(dir).setZ(0);
      if (horiz.lengthSq() > 1e-4) end.addScaledVector(horiz.normalize(), -r * 0.75);
      // Punto de control elevado para arco parabólico realista (sale tangente a la boquilla y cae por gravedad)
      ctrl.copy(origin).lerp(end, 0.48);
      ctrl.z += Math.min(26 * f, origin.distanceTo(end) * 0.16);
      const reach = this.flow;
      for (let k = 0; k < JET_SEGS; k++) {
        const j = chain[k]!;
        const t0 = (k / JET_SEGS) * reach, t1 = ((k + 1) / JET_SEGS) * reach;
        j.visible = mode !== 2 && t1 > t0 + 1e-3;
        if (!j.visible) continue;
        // Curva de Bézier cuadrática: B(t) = (1-t)²·origin + 2(1-t)t·ctrl + t²·end
        const a0 = (1 - t0) * (1 - t0), b0 = 2 * (1 - t0) * t0, c0 = t0 * t0;
        const a1 = (1 - t1) * (1 - t1), b1 = 2 * (1 - t1) * t1, c1 = t1 * t1;
        p0.set(a0 * origin.x + b0 * ctrl.x + c0 * end.x, a0 * origin.y + b0 * ctrl.y + c0 * end.y, a0 * origin.z + b0 * ctrl.z + c0 * end.z);
        p1.set(a1 * origin.x + b1 * ctrl.x + c1 * end.x, a1 * origin.y + b1 * ctrl.y + c1 * end.y, a1 * origin.z + b1 * ctrl.z + c1 * end.z);
        seg.copy(p1).sub(p0);
        const len = seg.length();
        if (len < 1e-4) { j.visible = false; continue; }
        j.position.copy(p0);
        j.quaternion.setFromUnitVectors(UP, dir.copy(seg).divideScalar(len));
        // Chorro más fino al salir y ligeramente más ancho y turbulento al llegar a la herramienta
        const pulse = 1 + 0.14 * Math.sin(this.time * 58 - k * 1.3 + i * 2.1);
        const rad = (1.35 + 0.95 * t1) * f * pulse;
        j.scale.set(rad, rad * (2 - pulse * 0.5), len * 1.06);
      }
    });
    for (let i = 0; i < DROPS; i++) {
      const [a, b, c, d] = [0, 1, 2, 3].map((n) => this.seed[i * 4 + n]!) as [number, number, number, number], t = (this.time * (1.8 + b * 1.2) + c) % 1;
      if (mode === 2) { const o = from[i % from.length]!; p0.copy(o).lerp(tip, t).add(s.set(a - 0.5, b - 0.5, d - 0.5).multiplyScalar(42 * f * t)); }
      else {
        // Salpicadura tangencial en abanico (arrastrada por el giro de la fresa) + lluvia sobre la pieza
        const w = a * Math.PI * 2 + t * 1.8, out = (r + (16 + 58 * d) * t) * f;
        p0.set(tip.x + Math.cos(w) * out, tip.y + Math.sin(w) * out, tip.z + f * (2 + (18 + 38 * b) * t - 78 * t * t));
      }
      m.compose(p0, q.identity(), s.setScalar(this.flow * f * (0.4 + 0.85 * d) * (1 - t * 0.55)));
      this.drops.setMatrixAt(i, m);
    }
    this.drops.instanceMatrix.needsUpdate = true;
    return true;
  }
}
