import { describe, expect, it } from "vitest";
import { againstLimit, autoScale, buildGeometry, colorAt, decodeResult, ticks, topOf, topOfAll, withShape } from "./result";

/** Dos triángulos de caras distintas que comparten la arista 1-2. */
function sample(summary: object = {}, shapes: number[][] = []): ArrayBuffer {
  const head = {
    id: "res_1", title: "Prueba", geometry: "g", vertices: 4, triangles: 2, faces: ["f_a", "f_b"],
    fields: [{ key: "von_mises", unit: "MPa", min: 0, max: 30 }, { key: "displacement", unit: "mm", min: 0, max: 0.1 }],
    summary: { max_away: null, max_displacement: { value: 0.1 }, max_von_mises: { value: 30 }, ...summary },
    ...(shapes.length ? { shapes: shapes.map((_, i) => ({ title: `Modo ${i + 1}`, value: 10 * (i + 1), unit: "Hz" })) } : {}),
  };
  let text = new TextEncoder().encode(JSON.stringify(head));
  text = Uint8Array.from([...text, ...new Array((4 - (text.length % 4)) % 4).fill(32)]);
  const positions = [0, 0, 0, 10, 0, 0, 0, 10, 0, 10, 10, 5], move = [0, 0, 0, 0, 0, 0.05, 0, 0, 0.05, 0, 0, 0.1], values = [0, 10, 20, 30, 0, 0.05, 0.05, 0.1];
  const out = new ArrayBuffer(12 + text.length + 4 * 4 * 8 + 2 * 16 + shapes.length * 48), view = new DataView(out);
  new Uint8Array(out).set(new TextEncoder().encode("A3DR"));
  view.setUint32(4, 1, true); view.setUint32(8, text.length, true);
  new Uint8Array(out).set(text, 12);
  let at = 12 + text.length;
  for (const v of [...positions, ...move, ...values]) { view.setFloat32(at, v, true); at += 4; }
  for (const v of [0, 1, 2, 1, 3, 2, 0, 1]) { view.setUint32(at, v, true); at += 4; }
  for (const v of shapes.flat()) { view.setFloat32(at, v, true); at += 4; }
  return out;
}

describe("resultado de resistencia", () => {
  it("lee el formato A3DR y rechaza lo dañado", () => {
    const r = decodeResult(sample());
    expect([...r.triangles]).toEqual([0, 1, 2, 1, 3, 2]);
    expect([...r.owner]).toEqual([0, 1]);
    expect(r.values.displacement![3]).toBeCloseTo(0.1);
    expect(() => decodeResult(sample().slice(0, -4))).toThrow();
    expect(() => decodeResult(new ArrayBuffer(16))).toThrow();
  });

  it("enseña una forma de vibrar sin confundirla con milímetros, y lo de siempre queda igual", () => {
    const up = [0, 0, 0, 0, 0, 0.5, 0, 0, 0.5, 0, 0, 1], side = [0, 0, 0, 0.6, 0.8, 0, 0, 0, 0, 0, 0, 0];
    const r = decodeResult(sample({ kind: "modes", max_displacement: null }, [up, side]));
    const second = withShape(r, 2);
    expect(second.fields).toEqual([{ key: "shape", unit: "", min: 0, max: 1 }]);
    expect(second.values.shape![1]).toBeCloseTo(1);
    expect(second.values.von_mises).toBeUndefined();
    expect([...withShape(r, 99).displacement]).toEqual([...second.displacement]);
    expect(autoScale(second)).toBe(1);
    const plain = decodeResult(sample());
    expect(withShape(plain, 2)).toBe(plain);
    expect(() => decodeResult(sample({}, [up]).slice(0, -4))).toThrow();
  });

  it("separa los nodos entre caras para que la arista quede viva, y dibuja solo esa arista", () => {
    const { surface, edges } = buildGeometry(decodeResult(sample()), "von_mises");
    expect(surface.attributes.position!.count).toBe(6);
    expect(edges.attributes.position!.count).toBe(2);
    expect(surface.attributes.aValue!.getX(2)).toBe(20);
  });

  it("la escala llega al máximo fiable y lo que pasa se dice aparte", () => {
    expect(topOf(decodeResult(sample()), "von_mises")).toEqual({ top: 30, over: null });
    const away = decodeResult(sample({ max_away: { value: 12 } }));
    expect(topOf(away, "von_mises")).toEqual({ top: 12, over: 30 });
    expect(topOf(away, "displacement").over).toBeNull();
  });

  it("varias piezas comparten una escala de lo cerca que está cada una de su límite", () => {
    const steel = decodeResult(sample({ strength: { basis: "yield", yield: 300 } })), pla = decodeResult(sample({ strength: { basis: "yield", yield: 20 }, max_away: { value: 24 } }));
    const all = againstLimit([steel, pla])!;
    expect(all[0]!.values.von_mises![3]).toBeCloseTo(10);
    expect(topOfAll(all, "von_mises")).toEqual({ top: 100, over: 120, unit: "%" });
    expect(topOfAll(all, "displacement").top).toBeCloseTo(0.1);
    expect(topOfAll([all[0]!], "von_mises")).toEqual({ top: 10, over: null, unit: "%" });
    expect(steel.values.von_mises![3]).toBe(30);
    expect(againstLimit([steel, decodeResult(sample({ strength: { basis: null, yield: null } }))])).toBeNull();
  });

  it("las marcas son redondas y acaban en el máximo", () => {
    expect(ticks(4.88)).toEqual([0, 1, 2, 3, 4, 4.88]);
    expect(ticks(78.7)).toEqual([0, 20, 40, 60, 78.7]);
    expect(ticks(0)).toEqual([0]);
    expect(ticks(70, 5, 25.2)).toEqual([25.2, 30, 40, 50, 60, 70]);
    expect(ticks(-5, 5, -30)).toEqual([-30, -25, -20, -15, -10, -5]);
  });

  it("exagera con un número redondo, y nunca encoge lo que ya se ve", () => {
    expect(autoScale(decodeResult(sample()))).toBe(10);
    expect(autoScale(decodeResult(sample({ max_displacement: { value: 5 } })))).toBe(1);
  });

  it("la claridad crece a lo largo de toda la escala", () => {
    const light = Array.from({ length: 50 }, (_, i) => { const [r, g, b] = colorAt(i / 49); return 0.2126 * r + 0.7152 * g + 0.0722 * b; });
    expect(light.every((v, i) => i === 0 || v > light[i - 1]!)).toBe(true);
  });
});
