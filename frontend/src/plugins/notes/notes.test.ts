import { describe, expect, it, vi } from "vitest";
import type { Annotation, Camera } from "../../core/contract.gen";
import { curves, path, place, type Point, simplify, toView } from "./ink";

vi.stubGlobal("fetch", vi.fn());
const { atView, canSave, sinceText } = await import("./state");

describe("trazos", () => {
  it("simplifica sin deformar", () => {
    const line: Point[] = Array.from({ length: 200 }, (_, i) => [i, 0]);
    expect(simplify(line, 0.8)).toEqual([[0, 0], [199, 0]]);
    const arc: Point[] = Array.from({ length: 200 }, (_, i) => [100 * Math.cos(i / 40), 100 * Math.sin(i / 40)]);
    const s = simplify(arc, 0.8);
    expect(s.length).toBeLessThan(45);
    expect(s.length).toBeGreaterThan(8);
    for (const [x, y] of s) expect(Math.hypot(x, y)).toBeCloseTo(100, 6);
  });

  it("una vuelta cerrada no se queda en un punto", () => {
    const loop: Point[] = Array.from({ length: 61 }, (_, i) => [50 * Math.cos((i * Math.PI) / 30), 50 * Math.sin((i * Math.PI) / 30)]);
    expect(simplify(loop, 0.8).length).toBeGreaterThan(10);
  });

  it("el dibujo cae en el mismo sitio de la escena aunque cambie la ventana", () => {
    // La cámara conserva el ángulo vertical: a igual alto, lo de los lados se recorta o se añade por igual.
    const [p] = toView([[400, 300]], 1600, 900);
    expect(place(p!, 1600 / 900, 1600, 900)).toEqual([400, expect.closeTo(300, 1)]);
    const [x, y] = place(p!, 1600 / 900, 1200, 900);
    expect(x).toBeCloseTo(200, 1);
    expect(y).toBeCloseTo(300, 0);
  });

  it("las flechas de la IA conservan las esquinas y los trazos largos se suavizan", () => {
    const c = curves([{ points: [[0, 0], [0.5, 0.5], [1, 0]], color: "#d4581f", width: 4 }], 1, 100, 100)[0]!;
    expect(c.d).toBe("M0.0 0.0L50.0 50.0L100.0 0.0");
    expect(path(Array.from({ length: 9 }, (_, i): Point => [i, i * i]))).toContain("Q");
    expect(path([[5, 5]])).toBe("M5.0 5.0h0.01");
  });
});

describe("notas", () => {
  const camera = { position: [100, 0, 50], target: [0, 0, 0], up: [0, 0, 1], fov: 35 } as Camera;
  it("reconoce su vista", () => {
    const n = { view: { camera } } as unknown as Annotation;
    expect(atView(n, camera)).toBe(true);
    expect(atView(n, { ...camera, position: [0, 100, 50] })).toBe(false);
    expect(atView({} as Annotation, camera)).toBe(false);
  });
  it("no guarda notas vacías", () => {
    const d = { note: null, anchor: null, strokes: [], mode: "point", text: "  " } as const;
    expect(canSave({ ...d, strokes: [] })).toBe(false);
    expect(canSave({ ...d, strokes: [], text: "hola" })).toBe(true);
    expect(canSave({ ...d, note: "n_1", strokes: [], text: "hola" })).toBe(false);
  });
  it("solo avisa si sabe que algo cambió", () => {
    expect(sinceText(undefined)).toBeNull();
    expect(sinceText({ known: false, moved: [], gone: [] })).toBeNull();
    expect(sinceText({ known: true, moved: [], gone: [] })).toBeNull();
    expect(sinceText({ known: true, moved: [{ part: "p", name: "Base" }], gone: [] })).not.toBeNull();
  });
});
