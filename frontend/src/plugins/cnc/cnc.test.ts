import { describe, expect, it } from "vitest";
import { Cut } from "./state";
import { choreography, pockets } from "./vertical";

/** Dos movimientos (2 s cada uno) y dos celdas que bajan en 1 s y 3 s. */
function file(): ArrayBuffer {
  let head = JSON.stringify({ moves: 2, events: 2, cell: 1, shape: [2, 1], origin: [0, 0] });
  while ((12 + head.length) % 8) head += " ";
  const parts = [new Float64Array([2, 4]), new Float32Array([0, 0, 5, 10, 0, 5, 10, 0, 1]), new Float32Array([0, 600]), new Float32Array([6000, 6000]), new Uint32Array([3, 4]),
    new Float32Array([1, 3]), new Uint32Array([0, 1]), new Float32Array([4, 2]), new Float32Array([4, 2]), new Uint16Array([1, 1]), new Uint8Array([0, 1]), new Uint8Array([0, 2])];
  const out = new Uint8Array(12 + head.length + parts.reduce((n, p) => n + p.byteLength, 0)), view = new DataView(out.buffer);
  out.set(new TextEncoder().encode("A3DC")); view.setUint32(4, 1, true); view.setUint32(8, head.length, true); out.set(new TextEncoder().encode(head), 12);
  let at = 12 + head.length;
  for (const p of parts) { out.set(new Uint8Array(p.buffer), at); at += p.byteLength; }
  return out.buffer;
}

describe("material que queda", () => {
  it("avanza y vuelve atrás", () => {
    const c = new Cut(file(), 5);
    expect([...c.now]).toEqual([5, 5]);
    c.seek(2); expect([...c.now]).toEqual([4, 5]);
    c.seek(9); expect([...c.now]).toEqual([4, 2]);
    c.seek(0); expect([...c.now]).toEqual([5, 5]);
    expect([...c.verdict]).toEqual([0, 2]);
  });
  it("dice dónde está la herramienta y en qué línea", () => {
    const c = new Cut(file(), 5);
    expect(c.sample(1)).toMatchObject({ at: [5, 0, 5], line: 3, kind: "rapid" });
    expect(c.sample(3)).toMatchObject({ at: [10, 0, 3], line: 4, kind: "cut", feed: 600 });
    expect(c.total).toBe(4);
  });
  it("rechaza otro formato", () => { expect(() => new Cut(new ArrayBuffer(40), 5)).toThrow(); });
});

describe("cambio de herramienta", () => {
  it("empieza y acaba con la herramienta en el husillo y el brazo aparcado", () => {
    for (const u of [0, 1]) for (const v of Object.values(choreography(u)).slice(0, 1).concat(choreography(u).reach, choreography(u).drop, choreography(u).pocket)) expect(v).toBeCloseTo(0);
    const mid = choreography(0.5);
    expect(mid.lift).toBeCloseTo(1); expect(mid.drop).toBeCloseTo(1); expect(mid.reach).toBeCloseTo(1); expect(mid.pocket).toBeCloseTo(1); // Gira abajo, con el cabezal arriba
  });
  it("deja la herramienta que sale donde estaba la que entra", () => {
    const plan = pockets([1, 2, 3], 1, [{ start: 0, end: 1, from: 1, to: 3 }, { start: 2, end: 3, from: 3, to: 2 }]);
    expect(plan[0]!.held).toBe(1);
    expect(plan[1]!.held).toBe(3); expect(plan[1]!.slots.get(1)).toBe(plan[0]!.slots.get(3));
    expect(plan[2]!.held).toBe(2); expect(plan[2]!.slots.get(3)).toBe(plan[1]!.slots.get(2));
  });
});
