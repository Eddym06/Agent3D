import { BoxGeometry, Matrix4, Mesh, Vector3 } from "three";
import { describe, expect, it } from "vitest";
import { helperWorld } from "./alone";
import { clearView } from "./clear";

const wall = (x: number, y: number) => { const m = new Mesh(new BoxGeometry(x ? 4 : 80, y ? 4 : 80, 200)); m.position.set(x, y, 0); m.updateMatrixWorld(); return m; };
describe("se ve donde trabaja la herramienta", () => {
  const now = new Vector3(1, 0, 0.4).normalize(), up = new Vector3(0, 0, 1), at = new Vector3();
  it("si ya se ve, la vista no se mueve", () => { expect(clearView(now, at, up, [], 200).distanceTo(now)).toBeLessThan(1e-9); });
  it("con una pared delante, mira por otro lado", () => {
    const d = clearView(now, at, up, [wall(20, 0)], 200);
    expect(d.x / Math.hypot(d.x, d.y)).toBeLessThan(0.9);
  });
  it("un tornillo que entra de lado no se mira desde detrás", () => { expect(clearView(now, at, new Vector3(-1, 0, 0), [], 200).x).toBeLessThan(0.3); });
});

describe("pinza de un inserto de lado", () => {
  it("baja desde arriba y agarra por los lados, sin girar la cara plana", () => {
    const at = helperWorld("tweeze", { point: [0, -40, 6], axis: [0, -1, 0], side: [1, 0, 0] }, 0.1, new Matrix4())!;
    const along = new Vector3().setFromMatrixColumn(at.world, 2), jaws = new Vector3().setFromMatrixColumn(at.world, 1);
    expect(along.z).toBeGreaterThan(0.4);
    expect(along.y).toBeLessThan(-0.7);
    expect(Math.abs(jaws.x)).toBeCloseTo(1);
  });
});
