import { expect, it } from "vitest";
import { Vector3 } from "three";
import type { Part } from "../../core/contract.gen";
import { duration, groupWarnings, isIncluded, type PartCheck } from "./state";
import { hose } from "./catalog";
import { type Motion, purged, sample } from "./sim";
import { decodeToolpath } from "./toolpath";

it("lee el recorrido", () => {
  let head = JSON.stringify({ segments: 1, layers: [[0.2, 0, 1]], types: ["other"] });
  head += " ".repeat((4 - (head.length % 4)) % 4);
  const buffer = new ArrayBuffer(12 + head.length + 33);
  const view = new DataView(buffer);
  [..."A3DG"].forEach((c, i) => view.setUint8(i, c.charCodeAt(0)));
  view.setUint32(8, head.length, true);
  new Uint8Array(buffer, 12).set(new TextEncoder().encode(head));
  view.setFloat32(12 + head.length + 12, 7, true);
  const p = decodeToolpath(buffer);
  expect([p.data[3], p.kinds.length, p.layers[0]![2]]).toEqual([7, 1, 1]);
  expect(() => decodeToolpath(new ArrayBuffer(20))).toThrow();
});
it("escribe duraciones", () => expect([duration(1500), duration(3723)]).toEqual(["25 min", "1 h 02 min"]));
it("agrupa avisos de piezas iguales", () => {
  const part = (size: number[]) => ({ size, warnings: [{ code: "overhang", message: "m" }] }) as unknown as PartCheck;
  expect(groupWarnings({ a: part([1]), b: part([1]), c: part([2]) }).map((g) => [g.id, g.more])).toEqual([["a", 1], ["c", 0]]);
});
it("lo comprado empieza fuera y la elección manda", () => {
  const p = (id: string, more: object = {}) => ({ id, name: id, geometry: "g", visible: true, supply: null, ...more }) as unknown as Part;
  const buy = p("b", { supply: "buy" });
  expect([p("a"), buy, p("c", { visible: false })].map((x) => isIncluded(x, undefined))).toEqual([true, false, false]);
  expect([p("a"), buy, p("c", { visible: false })].map((x) => isIncluded(x, { include: { a: false, b: true, c: true } }))).toEqual([false, true, false]);
});
it("el metal y los tornillos empiezan fuera", () => {
  const p = (material: string | null, name = "Base", supply: string | null = null) => ({ id: "a", name, geometry: "g", visible: true, supply, material }) as unknown as Part;
  expect([p("steel"), p("stainless__aisi_316l"), p("pla"), p(null), p("de_un_cad"), p(null, "Tornillo M6×44 (1)"), p("pla", "Tornillo"), p("steel", "Base", "print")].map((x) => isIncluded(x, undefined)))
    .toEqual([false, false, true, true, true, false, true, true]);
});
it("sabe qué hace la impresora en cada instante", () => {
  // Un viaje de 1 s hasta x = 10 y un cordón de 2 s hasta x = 30, tras una purga de 3 cordones.
  const m = { moves: 2, layers: [[0.2, 0, 1.5], [0.4, 1.5, 3]], types: ["other", "travel"], end: new Float64Array([1, 3]), points: new Float32Array([0, 0, 1, 10, 0, 1, 30, 0, 1]), speed: new Float32Array([10, 10]), drawn: new Uint32Array([3, 4]), kinds: new Uint8Array([1, 0]) } as Motion;
  expect(purged(m)).toBe(3);
  expect(sample(m, 0.5)).toMatchObject({ at: [5, 0, 1], done: 3, part: 0, kind: "travel", layer: 0 });
  expect(sample(m, 2)).toMatchObject({ at: [20, 0, 1], done: 3, part: 0.5, kind: "other", layer: 1 });
  expect(sample(m, 99)).toMatchObject({ at: [30, 0, 1], done: 3, part: 1 });
});
it("el tubo de filamento conserva su largo", () => {
  const up = new Vector3(0, 0, 1), out = new Vector3(-1, 0, 0), end = new Vector3(95, 74, 436);
  for (const x of [-128, 0, 128]) for (const z of [146, 402]) expect(hose(new Vector3(x, 0, z), up, end, out, 470).getLength()).toBeCloseTo(470, -1);
});
