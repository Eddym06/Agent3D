import { Color, type MeshDepthMaterial, ShaderLib, type WebGLProgramParametersWithUniforms, type WebGLRenderer } from "three";
import { describe, expect, it } from "vitest";
import { Kit } from "../making/machines";
import { bends, Remains } from "../making/show";
import { Cut } from "./state";
import { BARE, choreography, facing } from "./vertical";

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
  it("lee cuánto se mueve cada esquina para que el borde salga suave", () => {
    const plain = new Uint8Array(file()), old = new TextDecoder().decode(plain.slice(12, 12 + new DataView(plain.buffer).getUint32(8, true)));
    let head = JSON.stringify({ ...JSON.parse(old), nudge: true });
    while ((12 + head.length) % 8) head += " ";
    const body = plain.slice(12 + old.length), corners = new Int8Array(2 * 3 * 2), out = new Uint8Array(12 + head.length + body.length + corners.length);
    corners[2] = 127; corners[3] = -127; // Solo la esquina (1, 0)
    out.set(plain.slice(0, 8)); new DataView(out.buffer).setUint32(8, head.length, true); out.set(new TextEncoder().encode(head), 12); out.set(body, 12 + head.length); out.set(new Uint8Array(corners.buffer), 12 + head.length + body.length);
    const c = new Cut(out.buffer, 5);
    expect([...c.nudge!]).toEqual([0, 0, 2, -2, 0, 0, 0, 0, 0, 0, 0, 0]);
    expect(bends(c.nudge!, 2, 0, 0) && bends(c.nudge!, 2, 1, 0)).toBe(true);
    expect(bends(new Float32Array(12), 2, 0, 0)).toBe(false);
    expect(new Cut(file(), 5).nudge).toBeNull();
  });
  it("proyecta sombra: el paso de sombras no usa la normal, que ahí no existe", () => {
    const left = new Remains(new Kit(), new Cut(file(), 5), new Color(), new Color(), 0.5, 0.5);
    const compile = (m: MeshDepthMaterial | typeof left.material, lib: { vertexShader: string; fragmentShader: string }) => {
      const sh = { uniforms: {}, vertexShader: lib.vertexShader, fragmentShader: lib.fragmentShader } as unknown as WebGLProgramParametersWithUniforms;
      m.onBeforeCompile(sh, null as unknown as WebGLRenderer);
      return sh.vertexShader;
    };
    const dark = compile(left.mesh.customDepthMaterial as MeshDepthMaterial, ShaderLib.depth);
    expect(dark).toContain("aSpan");
    expect(dark).not.toContain("objectNormal");
    expect(compile(left.material, ShaderLib.standard)).toContain("vObjNorm = objectNormal");
  });
  it("rechaza otro formato", () => { expect(() => new Cut(new ArrayBuffer(40), 5)).toThrow(); });
});

describe("cambio de herramienta", () => {
  it("empieza y acaba con el carrusel aparcado", () => { for (const u of [0, 1]) for (const [k, v] of Object.entries(choreography(u))) if (k !== "index") expect(v).toBeCloseTo(0); });
  it("el carrusel solo gira con el cabezal arriba y solo se mueve con el cabezal a la altura de cambio", () => {
    for (let u = 0; u <= 1; u += 0.005) {
      const c = choreography(u), before = choreography(Math.max(u - 0.005, 0)), turning = Math.abs(c.index - before.index) > 1e-9, sliding = Math.abs(c.shuttle - before.shuttle) > 1e-9;
      if (turning) { expect(c.clear).toBeCloseTo(1); expect(c.shuttle).toBeCloseTo(1); }
      if (sliding) { expect(c.clear).toBeCloseTo(0); expect(c.rise).toBeGreaterThan(0.93); }
      if (u > BARE[0] && u < BARE[1]) expect(c.shuttle).toBeCloseTo(1); // Nadie suelta la herramienta en el aire
    }
  });
  it("cada hueco queda mirando al husillo", () => { for (const i of [0, 7, 19]) expect(Math.cos((i / 20) * Math.PI * 2 + facing(i))).toBeCloseTo(1); });
});
