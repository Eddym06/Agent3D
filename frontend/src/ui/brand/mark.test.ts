import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { BLOCKS, LOOP, mark, moment, order, SCATTER, scene, swap } from "./mark";

it("el icono y la portada llevan el mismo dibujo que la aplicación", () => {
  expect(readFileSync("public/icon.svg", "utf8")).toContain(mark());
  expect(readFileSync("index.html", "utf8")).toContain(mark());
  expect(readFileSync("../backend/agent3d/plugins/agent/icon.svg", "utf8")).toBe(readFileSync("public/icon.svg", "utf8"));
  expect(decodeURIComponent(readFileSync("movil.html", "utf8"))).toContain(mark());
});
it("el glifo de carga empieza y acaba en el logo, y a mitad está del revés", () => {
  expect(mark(swap(0))).toBe(mark());
  expect(swap(0.5)).toEqual({ pillar: [1, 0], turn: Math.PI / 2, lift: 0 });
  expect(swap(0.9999).turn).toBeCloseTo(0);
  // Nunca se cruzan: la azul solo se mueve con la naranja en alto.
  for (let u = 0; u < 1; u += 0.005) { const p = swap(u); if (p.pillar[0] > 0.001 && p.pillar[0] < 0.999) expect(p.lift).toBeGreaterThan(1); }
});
it("los cubos salen del logo, se reparten, se arman y el bucle no da saltos", () => {
  const home = BLOCKS.map((b) => b.home), away = BLOCKS.map((b) => b.away);
  const near = (a: number[][], b: number[][]) => a.forEach((p, i) => p.forEach((v, j) => expect(v).toBeCloseTo(b[i]![j]!, 2)));
  near(moment(0).cubes, home); near(moment(SCATTER - 1).cubes, away); near(moment(SCATTER + LOOP * 0.55).cubes, home); near(moment(SCATTER + LOOP - 1).cubes, away);
  let last = moment(0).cubes;
  for (let t = 16; t < SCATTER + LOOP * 2; t += 16) {
    const now = moment(t).cubes;
    now.forEach((p, i) => p.forEach((v, j) => expect(Math.abs(v - last[i]![j]!)).toBeLessThan(0.4)));
    last = now;
  }
});
it("armado se pintan de atrás adelante, y al tomar color acaba siendo el logo", () => {
  const o = order(BLOCKS.map((b) => b.home));
  expect(o[0]).toBe(0);
  expect(o.indexOf(4)).toBeGreaterThan(o.indexOf(2));
  expect(scene({ cubes: BLOCKS.map((b) => b.home), sweep: 1 })).toBe(mark());
});
