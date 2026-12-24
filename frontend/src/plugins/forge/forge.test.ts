import { describe, expect, it } from "vitest";
import { changed, type Design, facesOf, offered, ownerOf, type Param, stride, subject } from "./state";

const store = (parts: string[], selected: string[] = [], faces: { part: string; face: string }[] = []) => ({
  document: { parts: { a: {}, b: {}, c: {} }, ext: { forge: { parts: Object.fromEntries(parts.map((p) => [p, { source: "", geometry: "g" }])) } } }, session: { selection: { parts: selected, faces } },
}) as never;
const p = (more: Partial<Param>): Param => ({ name: "x", label: "X", value: 40, unit: "mm", ...more });
const design = { part: "a", params: [p({ name: "ancho" }), p({ name: "talla", value: "M4" })], steps: [{ name: "pie" }, { name: "patas" }, { name: "caja" }, { name: "pie2" }],
  face_ids: { "pie.top": ["f1"], "pie.side[0]": ["f2"], "patas.[1].top": ["f3"], "caja.poste.top": ["f4", "f1"], "pie2.top": ["f5"] } } as unknown as Design;

describe("editor de medidas", () => {
  it("elige la pieza marcada o la única con diseño", () => {
    expect(subject(store(["a"]))).toBe("a");
    expect(subject(store(["a", "b"]))).toBeNull();
    expect(subject(store(["a", "b"], ["b"]))).toBe("b");
    expect(subject(store(["a"], ["c"]))).toBeNull();
    expect(subject(store(["a"], [], [{ part: "a", face: "f1" }]))).toBe("a");
    expect([offered(store(["a", "b"])), offered(store(["a"], ["c"])), offered(store([]))]).toEqual([true, false, false]);
  });
  it("da pasos redondos a cada barra", () => {
    expect(stride(p({ min: 20, max: 80 }))).toBe(0.5);
    expect(stride(p({ min: 1, max: 3 }))).toBe(0.02);
    expect(stride(p({ min: 0, max: 1000 }))).toBe(10);
    expect(stride(p({ min: 2, max: 8, value: 4, unit: "" }))).toBe(1);
  });
  it("encuentra las caras de un paso, sin mezclar nombres parecidos, y al revés", () => {
    expect(facesOf(design, "pie")).toEqual(["f1", "f2"]);
    expect(facesOf(design, "caja")).toEqual(["f4", "f1"]);
    expect(ownerOf(design, "f3")).toBe("patas");
    expect(ownerOf(design, "f1")).toBe("caja");
    expect(ownerOf(design, "nada")).toBeNull();
  });
  it("solo manda lo que cambia", () => expect(changed(design, { ancho: 40, talla: "M5" })).toEqual({ talla: "M5" }));
});
