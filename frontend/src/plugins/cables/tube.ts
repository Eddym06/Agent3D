/** Tubo liso alrededor de una curva. Conserva el número de vértices mientras no cambien los puntos: mover una pieza solo reescribe posiciones. */
import { BufferAttribute, BufferGeometry } from "three";
import type { Vec3 } from "../../core/scene";
import { at, type Curve } from "./path";

const AROUND = 14, PER_SPAN = 20;
const cross = (a: Vec3, b: Vec3): Vec3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const unit = (a: Vec3): Vec3 => { const n = Math.hypot(...a) || 1; return [a[0] / n, a[1] / n, a[2] / n]; };

export class Tube {
  readonly geometry = new BufferGeometry();
  private spans = -1;
  private rings = 0;

  write(c: Curve, radius: number) {
    if (c.h.length !== this.spans) this.build(c.h.length);
    const pos = this.geometry.getAttribute("position") as BufferAttribute, nor = this.geometry.getAttribute("normal") as BufferAttribute;
    let side: Vec3 | null = null, last: Vec3 = [0, 0, 1];
    const cap = this.rings * AROUND;
    for (let i = 0; i < this.rings; i++) {
      const k = Math.min(Math.floor(i / PER_SPAN), c.h.length - 1), { p, d } = at(c, k, (i - k * PER_SPAN) / PER_SPAN), t = unit(d);
      // Marco que no gira sobre sí mismo: el lado anterior, enderezado contra la nueva dirección.
      const seed: Vec3 = side ?? (Math.abs(t[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0]), along = dot(seed, t);
      side = unit([seed[0] - t[0] * along, seed[1] - t[1] * along, seed[2] - t[2] * along]);
      const up = cross(t, side);
      for (let j = 0; j < AROUND; j++) {
        const a = (j / AROUND) * Math.PI * 2, x = Math.cos(a), y = Math.sin(a), n: Vec3 = [side[0] * x + up[0] * y, side[1] * x + up[1] * y, side[2] * x + up[2] * y];
        const q: Vec3 = [p[0] + n[0] * radius, p[1] + n[1] * radius, p[2] + n[2] * radius];
        pos.setXYZ(i * AROUND + j, ...q); nor.setXYZ(i * AROUND + j, ...n);
        if (i === 0) { pos.setXYZ(cap + j, ...q); nor.setXYZ(cap + j, -t[0], -t[1], -t[2]); }
        if (i === this.rings - 1) { pos.setXYZ(cap + AROUND + j, ...q); nor.setXYZ(cap + AROUND + j, ...t); }
      }
      last = t;
    }
    void last;
    pos.needsUpdate = nor.needsUpdate = true;
    this.geometry.boundingBox = null;
    this.geometry.computeBoundingSphere();
  }

  /** Dibuja solo el principio, de 0 a 1: el cable se tiende. */
  show(share: number) {
    const faces = Math.round((this.rings - 1) * Math.min(Math.max(share, 0), 1)) * AROUND * 6;
    this.geometry.setDrawRange(0, share >= 1 ? Infinity : faces);
  }

  dispose() { this.geometry.dispose(); }

  private build(spans: number) {
    this.spans = spans;
    this.rings = spans * PER_SPAN + 1;
    const vertices = (this.rings + 2) * AROUND, index: number[] = [], cap = this.rings * AROUND;
    for (let i = 0; i < this.rings - 1; i++) for (let j = 0; j < AROUND; j++) {
      const a = i * AROUND + j, b = i * AROUND + ((j + 1) % AROUND);
      index.push(a, b, a + AROUND, b, b + AROUND, a + AROUND);
    }
    for (let j = 1; j < AROUND - 1; j++) index.push(cap, cap + j + 1, cap + j, cap + AROUND, cap + AROUND + j, cap + AROUND + j + 1);
    this.geometry.setAttribute("position", new BufferAttribute(new Float32Array(vertices * 3), 3));
    this.geometry.setAttribute("normal", new BufferAttribute(new Float32Array(vertices * 3), 3));
    this.geometry.setIndex(index);
  }
}
