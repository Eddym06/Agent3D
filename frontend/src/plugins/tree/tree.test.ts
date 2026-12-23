import { describe, expect, it } from "vitest";
import type { Face, Part } from "../../core/contract.gen";
import type { Doc } from "../../core/store";
import { en, es } from "./messages";
import { ancestors, between, common, flatten, partsIn, totals } from "./rows";

const pose = { position: [0, 0, 0], quat: [0, 0, 0, 1] };
const part = (id: string, name: string, parent: string | null = null, extra = {}) => ({ id, name, parent, visible: true, geometry: "g", material: "steel", density: null, color: null, pose, home: pose, ...extra });
const doc = {
  groups: { a: { id: "a", name: "Conjunto", parent: null }, b: { id: "b", name: "Tapa", parent: "a" } },
  parts: { p1: part("p1", "Cañón", "a"), p2: part("p2", "Tornillo (1)", "b", { visible: false }), p3: part("p3", "Tornillo (2)", "b", { material: null }), p4: part("p4", "Suelta") },
  geometries: { g: { volume: 1000, area: 600 } }, materials: { steel: { density: 7850 } },
} as unknown as Doc;
const ids = (closed: string[] = [], q = "") => flatten(doc, new Set(closed), q).map((r) => r.id);

describe("árbol", () => {
  it("respeta la jerarquía y lo plegado", () => {
    expect(ids()).toEqual(["a", "b", "p2", "p3", "p1", "p4"]);
    expect(ids(["b"])).toEqual(["a", "b", "p1", "p4"]);
    expect(flatten(doc, new Set(["b"]))[0]).toMatchObject({ count: 3, depth: 0, visible: true });
  });
  it("busca sin acentos, abre lo plegado y conserva los conjuntos", () => {
    expect(ids(["a"], "canon")).toEqual(["a", "p1"]);
    expect(ids([], "torn 2")).toEqual(["a", "b", "p3"]);
    expect(ids([], "tapa")).toEqual(["a", "b", "p2", "p3"]);
    expect(ids([], "nada")).toEqual([]);
  });
  it("un padre que ya no existe no pierde la pieza", () => {
    expect(flatten({ ...doc, groups: {} } as Doc, new Set()).length).toBe(4);
  });
  it("sube y baja por los grupos", () => {
    expect(partsIn(doc, "a")).toEqual(["p2", "p3", "p1"]);
    expect(ancestors(doc, "p2")).toEqual(["b", "a"]);
  });
  it("500 piezas en pocos milisegundos", () => {
    const parts = Object.fromEntries(Array.from({ length: 500 }, (_, i) => [`x${i}`, part(`x${i}`, `Pieza ${i}`, "b")]));
    const t0 = performance.now();
    expect(flatten({ ...doc, parts } as unknown as Doc, new Set()).length).toBe(502);
    expect(performance.now() - t0).toBeLessThan(50);
  });
});

describe("medidas", () => {
  it("suma masas y avisa de lo que falta", () => {
    expect(totals(doc, ["p1", "p2", "p3"])).toMatchObject({ mass: expect.closeTo(0.0157, 6), missing: 1, volume: 3000 });
    expect(totals(doc, ["p3"]).mass).toBeNull();
  });
  it("valor común o varios", () => { expect(common([1, 1])).toBe(1); expect(common([1, 2])).toBeUndefined(); });
  const face = (o: Partial<Face>) => ({ center: [0, 0, 0], normal: null, axis: null, axis_origin: null, ...o }) as Face;
  const at = (z: number, quat = [0, 0, 0, 1]) => ({ pose: { position: [0, 0, z], quat } }) as unknown as Part;
  const up = face({ normal: [0, 0, 1] });
  it("entre planos: distancia o ángulo", () => {
    expect(between({ part: at(0), face: up }, { part: at(12.5), face: up })).toEqual({ kind: "distance", value: 12.5 });
    const tilt = between({ part: at(0), face: up }, { part: at(0, [Math.sin(Math.PI / 12), 0, 0, Math.cos(Math.PI / 12)]), face: up });
    expect(tilt).toMatchObject({ kind: "angle", value: expect.closeTo(30, 6) });
  });
  it("entre ejes y de eje a plano", () => {
    const hole = (x: number, z: number) => face({ axis: [0, 1, 0], axis_origin: [x, 7, z], normal: [1, 0, 0] });
    expect(between({ part: at(0), face: hole(0, 0) }, { part: at(0), face: hole(3, 4) })).toEqual({ kind: "axes", value: 5 });
    expect(between({ part: at(0), face: up }, { part: at(0), face: hole(3, 4) })).toEqual({ kind: "axisToPlane", value: 4 });
  });
});

it("los dos idiomas tienen las mismas claves", () => expect(Object.keys(en).sort()).toEqual(Object.keys(es).sort()));

it("da una referencia de tamaño que cambia con la unidad", async () => {
  const { likeness } = await import("./MeshImport");
  expect(new Set([3.15, 31.5, 80, 3150].map(likeness)).size).toBe(4);
});
