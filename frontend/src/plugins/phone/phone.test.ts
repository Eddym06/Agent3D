import { Vector3 } from "three";
import { describe, expect, it } from "vitest";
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
