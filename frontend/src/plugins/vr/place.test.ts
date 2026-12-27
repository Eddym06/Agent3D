import { Box3, Vector3 } from "three";
import { describe, expect, it } from "vitest";
import { drag, seat, seatMatrix } from "./place";

const box = (l: number) => new Box3(new Vector3(-l / 2, -l / 2, 0), new Vector3(l / 2, l / 2, l)), room = (s: ReturnType<typeof seat>, p: Vector3) => p.clone().applyMatrix4(seatMatrix(s).invert());

describe("el modelo en la sala", () => {
  it("a tamaño real sobre la mesa, delante y derecho", () => {
    const s = seat(box(300), new Vector3(0, 1, 0)), foot = room(s, new Vector3(0, 0, 0)), top = room(s, new Vector3(0, 0, 300));
    expect(s.scale).toBe(1000);
    expect(foot.toArray().map((v) => +v.toFixed(3))).toEqual([0, 0.85, -0.7]);
    expect(top.y - foot.y).toBeCloseTo(0.3);
  });
  it("mira hacia donde miraba la cámara", () => {
    const s = seat(box(300), new Vector3(1, 0, 0)), far = room(s, new Vector3(100, 0, 0)), near = room(s, new Vector3(-100, 0, 0));
    expect(far.z).toBeLessThan(near.z); expect(far.x).toBeCloseTo(near.x);
  });
  it("una máquina, de pie en el suelo; una tuerca, ampliada", () => {
    expect(room(seat(box(2300), new Vector3(0, 1, 0)), new Vector3()).y).toBeCloseTo(0);
    expect(seat(box(10), new Vector3(0, 1, 0)).scale).toBeLessThan(100);
  });
  it("lo agarrado sigue bajo la mano", () => {
    const s = seat(box(300), new Vector3(0, 1, 0)), was = [new Vector3(-0.1, 1, -0.5), new Vector3(0.1, 1, -0.5)], now = [new Vector3(-0.1, 1.2, -0.6), new Vector3(0, 1.2, -0.3)], next = drag(s, was, now);
    for (const i of [0, 1]) { // Con dos manos a distinta distancia cambia el tamaño y las dos siguen en su sitio
      const p = was[i]!.clone().applyMatrix4(seatMatrix(s)), q = room(next, p);
      expect(q.distanceTo(now[i]!)).toBeLessThan(1e-6);
    }
    const one = drag(s, [was[0]!], [now[0]!]);
    expect(room(one, was[0]!.clone().applyMatrix4(seatMatrix(s))).distanceTo(now[0]!)).toBeLessThan(1e-6); expect(one.scale).toBe(s.scale);
  });
});
