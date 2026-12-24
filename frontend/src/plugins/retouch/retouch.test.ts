import { describe, expect, it } from "vitest";
import { fresh, hasList, subject } from "./state";

const doc = (n: number, parts = ["a", "b"]) => ({ parts: Object.fromEntries(parts.map((p) => [p, {}])), ext: n ? { retouch: { parts: { a: { base: { id: "g" }, log: Array.from({ length: n }, (_, i) => ({ n: i + 1, text: `r${i + 1}` })) } } } } : {} }) as never;

describe("retoques", () => {
  it("marca solo el retoque recién hecho", () => {
    expect(fresh(doc(0), doc(1))?.entry.text).toBe("r1");
    expect(fresh(doc(1), doc(2))?.entry.text).toBe("r2");
    expect(fresh(doc(2), doc(1))).toBeNull(); // Deshacer
    expect(fresh(null, doc(1))).toBeNull(); // Abrir un proyecto
    expect(fresh(doc(0, ["b"]), doc(1))).toBeNull();
  });
  it("la vista sencilla lo enseña solo si hay algo que contar", () => {
    const s = (n: number, parts: string[]) => ({ document: doc(n), session: { selection: { parts, faces: [] } } }) as never;
    expect(hasList(s(0, []))).toBe(false);
    expect(hasList(s(1, []))).toBe(true);
    expect(hasList(s(1, ["a"]))).toBe(true);
    expect(hasList(s(1, ["b"]))).toBe(false);
  });
  it("trabaja con una sola pieza", () => {
    const s = (parts: string[], faces: { part: string; face: string }[] = []) => ({ document: doc(0), session: { selection: { parts, faces } } }) as never;
    expect(subject(s(["a"]))?.part).toBe("a");
    expect(subject(s([], [{ part: "b", face: "f" }, { part: "b", face: "g" }]))?.faces.length).toBe(2);
    expect(subject(s(["a", "b"]))).toBeNull();
    expect(subject(s(["zz"]))).toBeNull();
  });
});
