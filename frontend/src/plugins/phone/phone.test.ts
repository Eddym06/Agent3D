import { Vector3 } from "three";
import { describe, expect, it } from "vitest";
import { apart, during, makePlan } from "../../movil/build";
import { facing, firstScale, pinch } from "../../movil/hold";
import { qr } from "./qr";

const flat = { x: 1, y: 0.7, z: -1, yaw: 0, scale: 1 };

describe("la pieza en la mesa", () => {
  it("empieza a tamaño real y mirando a la persona", () => {
    expect(firstScale(0.4)).toBe(1);
    expect(firstScale(8) * 8).toBeCloseTo(0.8);
    expect(facing(new Vector3(0, 0, -1), new Vector3(0, 1.5, 0))).toBeCloseTo(0);
    expect(facing(new Vector3(-1, 0, 0), new Vector3(0, 1.5, 0))).toBeCloseTo(Math.PI / 2);
  });
  it("dos dedos cambian el tamaño y giran, y cerca del real se queda en él", () => {
    const was: [{ x: number; y: number }, { x: number; y: number }] = [{ x: 0, y: 0 }, { x: 100, y: 0 }];
    expect(pinch(flat, was, [{ x: 0, y: 0 }, { x: 200, y: 0 }]).scale).toBeCloseTo(2);
    expect(pinch(flat, was, [{ x: 0, y: 0 }, { x: 103, y: 0 }]).scale).toBe(1);
    // En pantalla, y va hacia abajo: girar los dedos a la derecha gira la pieza a la derecha vista desde arriba
    expect(pinch(flat, was, [{ x: 0, y: 0 }, { x: 0, y: 100 }]).yaw).toBeCloseTo(-Math.PI / 2);
  });
});

describe("el montaje", () => {
  const home = (z: number) => ({ position: [0, 0, z] as [number, number, number], quat: [0, 0, 0, 1] as [number, number, number, number] });
  const part = (id: string, z: number) => ({ id, name: id, geometry: "g", home: home(z), material: null, mass_g: null, supply: null });
  const raw = { parts: { a: part("a", 0), b: part("b", 10), c: part("c", -10) }, groups: {}, joints: {}, geometries: { g: { bbox_min: [-5, -5, -5], bbox_max: [5, 5, 5], center_of_mass: [0, 0, 0] } },
    steps: [["a", 80], ["b", 80], ["c", -80]].map(([id, z]) => ({ id: `s${id}`, title: String(id), parts: [id], path: [home(z as number)], duration: 1 })) };
  const plan = makePlan(raw as never);
  it("separa sin hundir nada en la mesa", () => {
    expect(apart(plan, 0).at.get("b")!.position).toEqual([0, 0, 10]);
    const out = apart(plan, 1), lowest = Math.min(...[...out.at.values()].map((p) => p.position[2] - 5));
    expect(out.at.get("b")!.position[2]).toBeGreaterThan(10);
    expect(lowest).toBeLessThan(-15);
    expect(lowest + out.lift * 1000).toBeCloseTo(-15);
  });
  it("arma paso a paso: lo que falta no se ve y lo de ahora llega a su sitio", () => {
    const start = during(plan, 1, 0), end = during(plan, 1, 1);
    expect([...start.hidden]).toEqual(["c"]);
    expect(start.at.get("b")!.position[2]).toBeCloseTo(90);
    expect(end.at.get("b")!.position[2]).toBeCloseTo(10);
  });
});

describe("el código QR", () => {
  it("tiene el tamaño de su versión y las tres esquinas", () => {
    for (const [n, size] of [[10, 21], [40, 29], [70, 33], [106, 37]] as const) {
      const m = qr("a".repeat(n));
      expect(m.length).toBe(size);
      for (const [r, c] of [[0, 0], [0, size - 7], [size - 7, 0]] as const) expect(m[r]!.slice(c, c + 7).every(Boolean)).toBe(true);
    }
    expect(() => qr("a".repeat(107))).toThrow();
  });
});
