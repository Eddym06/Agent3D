import { expect, it } from "vitest";
import { arc, format } from "./draw";
import { closest, type EdgeShape, usesOf, usual } from "./pick";

const edge = (id: string, line: number[], closed = false): EdgeShape => ({ id, kind: closed ? "circle" : "line", line, center: null, closed });
const box = [edge("x", [0, 0, 0, 40, 0, 0]), edge("y", [0, 0, 0, 0, 30, 0]), edge("tiny", [20, 5, 0, 21, 5, 0])];

it("elige la esquina antes que la arista, y la arista más cercana", () => {
  expect(closest(box, [0.8, 0.6, 0], 2, 1.5)).toMatchObject({ point: [0, 0, 0] });
  expect(closest(box, [12, 1, 0], 2, 1.5)).toMatchObject({ edge: { id: "x" }, point: null });
  expect(closest(box, [12, 9, 0], 2, 1.5)).toBeNull();
  // Las esquinas de un detalle minúsculo no tapan la propia arista.
  expect(closest(box, [20.1, 5.2, 0], 2, 1.5)).toMatchObject({ edge: { id: "tiny" }, point: null });
});

it("un círculo no tiene esquinas", () => {
  expect(closest([edge("c", [5, 0, 0, 0, 5, 0, -5, 0, 0, 0, -5, 0, 5, 0, 0], true)], [5, 0, 0], 2, 1.5)).toMatchObject({ point: null });
});

it("propone el eje de un agujero y el centro de un círculo", () => {
  expect([usual("cylinder"), usual("circle"), usual("plane"), usual("line")]).toEqual(["axis", "center", "surface", "surface"]);
  expect(usesOf("point")).toEqual(["surface"]);
});

it("escribe la cota con su unidad y avisa si es aproximada", () => {
  expect(format({ kind: "distance", value: 40, unit: "mm", exact: true })).toBe("40 mm");
  expect(format({ kind: "radius", value: 4, unit: "mm", diameter_mm: 8, exact: false })).toBe("≈ Ø 8 mm");
  expect(format({ kind: "angle", value: 63.4349, unit: "deg" })).toBe("63,43°");
  expect(format({ kind: "distance", value: 0.05125, unit: "mm" })).toBe("0,051 mm");
});

it("el arco va de un brazo al otro, también en ángulos llanos", () => {
  const { line, middle } = arc([10, 0, 0], [0, 0, 0], [0, 10, 0], 0.5);
  expect(line.slice(0, 3)).toEqual([5, 0, 0]);
  expect(middle.x).toBeCloseTo(5 * Math.SQRT1_2, 6);
  const flat = arc([10, 0, 0], [0, 0, 0], [-10, 0, 0], 0.5);
  expect(flat.middle.length()).toBeCloseTo(5, 6);
  expect(flat.line.at(-3)).toBeCloseTo(-5, 6);
});
