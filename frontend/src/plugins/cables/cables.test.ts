import { expect, it } from "vitest";
import type { Cable } from "../../core/contract.gen";
import type { Doc } from "../../core/store";
import type { Vec3 } from "../../core/scene";
import { messages } from "./messages";
import { shownShare } from "./layer";
import { at, curve, lengths, sections, tightest, total } from "./path";
import cases from "./parity.json";
import { Tube } from "./tube";

it("calcula lo mismo que el servidor", () => {
  for (const c of cases) {
    const k = curve(c.points as Vec3[])!;
    expect(total(k)).toBeCloseTo(c.length, 8);
    if (c.radius === null) expect(tightest(k)).toBeNull(); else expect(tightest(k)!.radius).toBeCloseTo(c.radius, 6);
    c.at.forEach((p, i) => at(k, i, 0.3).p.forEach((v, j) => expect(v).toBeCloseTo(p[j]!, 8)));
  }
});

it("reparte la longitud entre sujeciones y salta los puntos perdidos", () => {
  const p: (Vec3 | null)[] = [[0, 0, 0], [10, 0, 0], null, [30, 0, 0], [60, 0, 0]], c = curve(p)!;
  expect(c.source).toEqual([0, 1, 3, 4]);
  expect(sections(c, [false, true, false, false, false])).toEqual({ "0-1": expect.closeTo(10), "1-4": expect.closeTo(50) });
  expect(lengths(c).length).toBe(3);
  expect(curve([null, [0, 0, 0]])).toBeNull();
});

it("el tubo tiene el radio pedido y se tiende poco a poco", () => {
  const c = curve([[0, 0, 0], [30, 0, 10], [40, 25, 10]])!, t = new Tube();
  t.write(c, 3);
  const pos = t.geometry.getAttribute("position");
  for (let j = 0; j < 14; j++) expect(Math.hypot(pos.getX(j), pos.getY(j), pos.getZ(j))).toBeCloseTo(3, 4);
  t.show(0.5);
  expect(t.geometry.drawRange.count).toBe((t.geometry.index!.count - 12 * 6) / 2);
  const same = t.geometry.index;
  t.write(curve([[0, 0, 0], [30, 5, 10], [40, 25, 10]])!, 3);
  expect(t.geometry.index).toBe(same);
});

it("aparece en su paso y, si no tiene, cuando están sus piezas", () => {
  const parts = { a: { visible: true }, b: { visible: true } } as unknown as Doc["parts"], steps = [{ parts: ["a"] }, { parts: ["b"] }, { parts: [], cables: ["c"] }] as unknown as Doc["steps"];
  const own = { id: "c", points: [{ anchor: { part: "a" } }, { anchor: { part: "b" } }] } as unknown as Pick<Cable, "id" | "points">, free = { ...own, id: "x" }, doc = { parts, steps };
  expect([0, 1, 2].map((index) => shownShare(own, doc, "steps", { index, phase: 0.4 }))).toEqual([0, 0, 0.4]);
  expect([0, 1].map((index) => shownShare(free, doc, "steps", { index, phase: 0 }))).toEqual([0, 1]);
  expect(shownShare(own, doc, "assemble", null)).toBe(1);
  expect(shownShare(own, doc, "produce", null)).toBe(0);
});

it("todos los textos están en los dos idiomas", () => {
  expect(Object.keys(messages.es).filter((k) => !(k in messages.en))).toEqual([]);
});
