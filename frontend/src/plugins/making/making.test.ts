import { BoxGeometry, CylinderGeometry } from "three";
import { hasModel } from "../print/catalog";
import { MACHINE, printerFit } from "./printer";
import { describe, expect, it } from "vitest";
import { laserFit, latheFit, millFit } from "./models";
import type { Vec3 } from "../../core/scene";
import { basisFor, cross, drill, mill, Profile, silhouette, trace, type Hole, type Way } from "./field";

const soup = (g: BoxGeometry | CylinderGeometry) => g.toNonIndexed().getAttribute("position").array as Float32Array;
const low: Vec3 = [-21.5, -16.5, -14], high: Vec3 = [21.5, 16.5, 11.5], part = { low: [-20, -15, -10] as Vec3, high: [20, 15, 10] as Vec3 };
const block = () => true;
const volume = (f: { now: Float32Array; floor: Float32Array; c: number }) => f.now.reduce((s, h, i) => s + (h - f.floor[i]!), 0) * f.c ** 2;

describe("quitar material", () => {
  it("los ejes de cada lado son un giro, no un reflejo", () => {
    for (const w of ["+x", "-x", "+y", "-y", "+z", "-z"] as Way[]) { const b = basisFor(w, [40, 30, 20]); expect(cross(b.u, b.v).map((x) => x + 0)).toEqual(b.w.map((x) => x + 0)); }
  });
  it("fresar por las dos caras deja solo la pieza, y lo quitado es lo que sobraba", () => {
    const tri = soup(new BoxGeometry(40, 30, 20)), a = mill(tri, "+z", low, high, part, block, [], true), b = mill(tri, "-z", low, high, part, a.after, [], false);
    const waste = volume(a.field) + volume(b.field), real = 43 * 33 * 25.5 - 40 * 30 * 20;
    expect(waste / real).toBeGreaterThan(0.97);
    expect(waste / real).toBeLessThan(1.2); // El margen que tapa rendijas cuenta un poco de más
    for (const f of [a.field, b.field]) { f.seek(1); expect(volume(f)).toBeLessThan(1e-2); expect(f.moves.length).toBeGreaterThan(5); }
    expect(b.after(0, 0, 0)).toBe(true);
    expect(b.after(20.8, 0, 0)).toBe(false);
    expect(b.after(0, 0, -12)).toBe(false);
  });
  it("retroceder en la animación devuelve el material", () => {
    const { field } = mill(soup(new BoxGeometry(40, 30, 20)), "+z", low, high, part, block, [], true), full = volume(field);
    field.seek(0.6);
    const half = volume(field);
    expect(half).toBeLessThan(full);
    field.seek(1); field.seek(0.6);
    expect(volume(field)).toBeCloseTo(half, 3);
    field.seek(0);
    expect(volume(field)).toBeCloseTo(full, 3);
  });
  it("la fresa nunca entra en la pieza", () => {
    const { field: f } = mill(soup(new BoxGeometry(40, 30, 20)), "+z", low, high, part, block, [], true);
    for (const m of f.moves.filter((x) => x.cut)) { const i = Math.floor((m.u - f.u0) / f.c), j = Math.floor((m.v - f.v0) / f.c); expect(m.w).toBeGreaterThanOrEqual(f.top[j * f.nu + i]! - 1e-2); }
  });
  it("la broca vacía su cilindro y nada más", () => {
    const hole: Hole = { diameter: 6, depth: 8, at: [5, 0, 10], through: false }, { field, after } = drill(hole, "+z", part.low, part.high, block);
    expect(volume(field) / (Math.PI * 9 * 8)).toBeGreaterThan(0.95);
    expect(volume(field) / (Math.PI * 9 * 8)).toBeLessThan(1.35);
    field.seek(1);
    expect(volume(field)).toBeLessThan(1e-2);
    expect([after(5, 0, 5), after(5, 0, 1), after(9, 0, 5)]).toEqual([false, true, true]);
  });
  it("el contorno de una plancha se recorre entero", () => {
    const f = trace(soup(new BoxGeometry(60, 40, 3)), [-38, -28, -1.5], [38, 28, 1.5]), cut = f.moves.filter((m) => m.cut).length * f.c;
    expect(cut).toBeGreaterThan(190);
    expect(cut).toBeLessThan(260);
  });
  it("el torno baja a la silueta y tronza al final", () => {
    const tri = soup(new CylinderGeometry(4, 8, 40, 48).rotateX(Math.PI / 2)), n = 220, z0 = -34, dz = 56 / n, p = new Profile(z0, dz, n, silhouette(tri, 0, 0, z0, dz, n), 10, -20, 20);
    p.seek(0.5);
    expect(Math.max(...p.now)).toBe(10); // La parte que agarra el plato sigue entera
    p.seek(1);
    const middle = Math.round((0 - z0) / dz);
    expect(p.final[middle]).toBeCloseTo(6, 0);
    expect(p.now[middle]).toBeLessThan(6.1);
    expect(p.parted).toBeGreaterThan(0.8);
  });
});
it("escala las máquinas para que la pieza quepa", () => {
  const { f, gap } = latheFit(10, 96);
  expect([10 / f <= 60, (96 + gap) / f <= 390, gap / f]).toEqual([true, true, 32]);
  expect((900 + latheFit(100, 900).gap) / latheFit(100, 900).f).toBeLessThanOrEqual(390.001);
  expect(laserFit(800, 300, 5)).toBe(2);
  expect(laserFit(220, 100, 40)).toBe(2);
  expect(laserFit(110, 80, 3)).toBe(0.5);
  expect(millFit([79, 163, 29.5], 29.5)).toBe(1);
  expect(millFit([600, 300, 20], 300)).toBeCloseTo(300 / 95);
});

describe("impresora", () => {
  it("tiene modelo propio y solo se agranda si la pieza no cabe", () => {
    expect(hasModel(MACHINE.name)).toBe(true);
    expect(printerFit(200, 150, 30)).toBe(1);
    expect(printerFit(460, 10, 10)).toBeCloseTo(2);
  });
});
