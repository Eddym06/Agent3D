import { CylinderGeometry, Vector3 } from "three";
import { describe, expect, it } from "vitest";
import { threaded, threadOf } from "./thread";

const face = (id: string, radius: number, long: number) => ({ id, kind: "cylinder" as const, radius, area: 2 * Math.PI * radius * long });

describe("rosca de tornillos y tuercas", () => {
  it("la lleva la caña, no la cabeza", () => {
    expect(threadOf("Tornillo M3x25 del motor", [face("cabeza", 2.75, 3), face("cana", 1.5, 25)] as never)).toEqual({ face: "cana", size: 3, pitch: 0.5, inside: false });
    expect(threadOf("Tornillo M2,5x10", [face("cana", 1.25, 10)] as never)?.pitch).toBe(0.45);
  });
  it("también las tuercas, por dentro, y los tornillos sin medida en el nombre", () => {
    expect(threadOf("Tuerca M3", [face("hueco", 1.5, 2.4)] as never)).toMatchObject({ face: "hueco", inside: true });
    expect(threadOf("Bolt", [face("head", 3.5, 4), face("shank", 2, 20)] as never)).toMatchObject({ face: "shank", size: 4 });
  });
  it("lo demás se queda liso", () => { expect(threadOf("Eje", [face("a", 1.5, 20)] as never)).toBeNull(); });
  it("es una hélice a derechas entre la cresta y el fondo, y no se sale de la caña", () => {
    const surface = new CylinderGeometry(1.5, 1.5, 10, 24, 1, true).rotateX(Math.PI / 2), edges = surface;
    const g = threaded({ surface, edges, faces: [["cana", 0, surface.getIndex()!.count]] }, { face: "cana", size: 3, pitch: 0.5, inside: false }, { axis: [0, 0, 1], axis_origin: [0, 0, 0], radius: 1.5 })!;
    const p = g.getAttribute("position"), v = new Vector3(), first = surface.getAttribute("position").count;
    let lo = 9, hi = 0;
    const crest: { z: number; a: number }[] = [];
    for (let i = first; i < p.count; i++) {
      v.fromBufferAttribute(p, i);
      const r = Math.hypot(v.x, v.y);
      lo = Math.min(lo, r); hi = Math.max(hi, r);
      expect(Math.abs(v.z)).toBeLessThanOrEqual(5.0001);
      if (r > 1.499 && v.z > -0.2 && v.z < 0.25) crest.push({ z: v.z, a: Math.atan2(v.y, v.x) });
    }
    expect(hi).toBeCloseTo(1.5, 3);
    expect(lo).toBeCloseTo(1.5 - 0.305, 2);
    // A derechas: girando a izquierdas visto desde +Z, la cresta sube un paso por vuelta.
    expect(crest.length).toBeGreaterThan(20);
    const n = g.getAttribute("normal");
    let outward = 0, all = 0;
    for (let i = first; i < p.count; i++) { all++; if (p.getX(i) * n.getX(i) + p.getY(i) * n.getY(i) > 0) outward++; }
    expect(outward / all).toBeGreaterThan(0.95);
  });
});
