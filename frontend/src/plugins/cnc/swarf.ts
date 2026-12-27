/** Viruta y refrigerante. Es dibujo: la cantidad de viruta sigue al material quitado y sale hacia atrás del avance, pero no se calcula ni el líquido ni el calor. */
import { AdditiveBlending, type BufferGeometry, Color, CylinderGeometry, DoubleSide, DynamicDrawUsage, Euler, Group, IcosahedronGeometry, InstancedMesh, Matrix4, Mesh, MeshBasicMaterial, MeshStandardMaterial, Quaternion, TorusGeometry, Vector3 } from "three";
import type { Kit } from "../making/machines";

const MOST = 1400, GRAVITY = 9810, UP = new Vector3(0, 0, 1);

/** Virutas que saltan del filo, caen y se quedan donde caen, en los ejes del bloque: viajan con la mesa. */
export class Swarf {
  readonly mesh: InstancedMesh;
  private p = new Float32Array(MOST * 3); private v = new Float32Array(MOST * 3); private size = new Float32Array(MOST); private flying = new Uint8Array(MOST); private spin = new Float32Array(MOST * 3);
  private next = 0; private debt = 0; private used = 0;
  /** `floor`: altura a la que se para una viruta en ese punto. */
  constructor(k: Kit, color: string, metal: boolean, private floor: (x: number, y: number) => number) {
    const g: BufferGeometry = metal ? new TorusGeometry(1, 0.26, 4, 9, 4.6) : new TorusGeometry(0.9, 0.34, 3, 7, 3.2);
    this.mesh = k.keep(new InstancedMesh(k.keep(g), k.keep(new MeshStandardMaterial({ color, roughness: metal ? 0.28 : 0.75, metalness: metal ? 0.9 : 0, side: DoubleSide })), MOST));
    this.mesh.instanceMatrix.setUsage(DynamicDrawUsage);
    this.mesh.frustumCulled = false; this.mesh.count = 0; this.mesh.castShadow = true;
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
    const m = new Matrix4(), q = new Quaternion(), e = new Euler(), s = new Vector3(), at3 = new Vector3();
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

const DROPS = 260;
/** El chorro de las boquillas a la punta de la herramienta y lo que salpica. */
export class Coolant {
  readonly root = new Group();
  private jets: Mesh[]; private drops: InstancedMesh; private seed = Float32Array.from({ length: DROPS * 4 }, () => Math.random()); private time = 0; private flow = 0;
  constructor(k: Kit, count: number, private scale: number) {
    const wet = k.keep(new MeshStandardMaterial({ color: "#dcebee", roughness: 0.08, metalness: 0, transparent: true, opacity: 0.5, depthWrite: false })), g = k.keep(new CylinderGeometry(1.25, 0.8, 1, 10, 10, true).rotateX(Math.PI / 2).translate(0, 0, 0.5));
    this.jets = Array.from({ length: count }, () => { const j = new Mesh(g, wet); this.root.add(j); return j; });
    this.drops = k.keep(new InstancedMesh(k.keep(new IcosahedronGeometry(1, 0)), k.keep(new MeshBasicMaterial({ color: new Color("#c9dfe4"), transparent: true, opacity: 0.5, blending: AdditiveBlending, depthWrite: false })), DROPS));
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
    const m = new Matrix4(), q = new Quaternion(), way = new Vector3(), p = new Vector3(), s = new Vector3(), f = this.scale;
    this.jets.forEach((j, i) => {
      j.visible = mode !== 2;
      way.copy(tip).sub(from[i]!);
      way.addScaledVector(way.clone().setZ(0).normalize(), -r * 0.8);
      j.position.copy(from[i]!);
      j.quaternion.setFromUnitVectors(UP, p.copy(way).normalize());
      const pulse = 1 + 0.12 * Math.sin(this.time * 61 + i * 2);
      j.scale.set(1.7 * f * pulse, 1.7 * f * (2 - pulse), way.length() * this.flow);
    });
    for (let i = 0; i < DROPS; i++) {
      const [a, b, c, d] = [0, 1, 2, 3].map((n) => this.seed[i * 4 + n]!) as [number, number, number, number], t = (this.time * (1.6 + b) + c) % 1;
      if (mode === 2) { const o = from[i % from.length]!; p.copy(o).lerp(tip, t).add(s.set(a - 0.5, b - 0.5, d - 0.5).multiplyScalar(40 * f * t)); }
      else { const w = a * Math.PI * 2, out = (r + (12 + 46 * d) * t) * f; p.set(tip.x + Math.cos(w) * out, tip.y + Math.sin(w) * out, tip.z + f * (2 + (14 + 34 * b) * t - 60 * t * t)); }
      m.compose(p, q.identity(), s.setScalar(this.flow * f * (0.35 + 0.75 * d) * (1 - t * 0.6)));
      this.drops.setMatrixAt(i, m);
    }
    this.drops.instanceMatrix.needsUpdate = true;
    return true;
  }
}
