import { expect, it } from "vitest";
import type { Part } from "../../core/contract.gen";
import { duration, groupWarnings, isIncluded, type PartCheck } from "./state";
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
