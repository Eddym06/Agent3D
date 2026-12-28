import { describe, expect, it } from "vitest";
import { helperAt, LEAST, momentOf, type Pace, shownTurns, toolAt, travel, type Work } from "./pace";
import { APPROACH } from "./path";

const all = Object.keys(LEAST) as Work[], pace = (work: Work): Pace => ({ work, gap: 0.2 });
const line = Array.from({ length: 401 }, (_, i) => i / 400);

describe("ritmo de un paso con herramienta", () => {
  it.each(all)("%s: la pieza sale de su sitio, no retrocede y acaba colocada", (work) => {
    const at = line.map((u) => travel(pace(work), u));
    expect(at[0]).toBe(0);
    expect(at.at(-1)).toBeCloseTo(1);
    at.forEach((x, i) => { if (i) expect(x).toBeGreaterThanOrEqual(at[i - 1]! - 1e-9); });
  });
  it.each(["spin", "swing", "power"] as Work[])("%s: la rosca espera a que la herramienta esté apoyada", (work) => {
    for (const u of line) if (travel(pace(work), u) > APPROACH + 1e-6 && travel(pace(work), u) < 1 - 1e-6) expect(toolAt(work, u)!.away).toBe(0);
  });
  it("con destornillador hay pausas entre tirones", () => {
    const at = line.map((u) => travel(pace("spin"), u)), still = at.filter((x, i) => i && x > APPROACH + 0.01 && x < 0.99 && x - at[i - 1]! < 1e-9).length;
    expect(still).toBeGreaterThan(20);
  });
  it("la llave aprieta lo mismo que gira la tuerca", () => {
    let turned = 0;
    line.forEach((u, i) => { if (!i) return; const a = toolAt("swing", line[i - 1]!), b = toolAt("swing", u); if (a && b && b.raise === 0 && b.swing < a.swing) turned += a.swing - b.swing; });
    expect(turned / 360).toBeCloseTo(shownTurns("swing", 6), 1);
  });
  it("no aparece ni desaparece de golpe", () => {
    for (const w of all) { const o = line.map((u) => toolAt(w, u)?.opacity ?? 0); o.forEach((x, i) => { if (i) expect(Math.abs(x - o[i - 1]!)).toBeLessThan(0.2); }); expect(Math.max(...o)).toBe(1); }
  });
  it("el soldador empuja el inserto cuando la pinza ya se ha ido", () => {
    for (const u of line) { const x = travel(pace("melt"), u); if (helperAt("tweeze", u)) expect(x).toBeLessThanOrEqual(0.8 + 1e-9); if (x > 0.8 + 1e-6 && x < 1 - 1e-6) expect(toolAt("melt", u)!.away).toBe(0); }
  });
  it("la llave que sujeta está puesta mientras se aprieta", () => { for (const u of line) if (u > 0.36 && u < 0.9) expect(helperAt("hold", u)).toMatchObject({ away: 0, opacity: 1 }); });
  it("se vuelve al momento de un choque", () => { for (const w of all) expect(travel(pace(w), momentOf(pace(w), 0.7))).toBeCloseTo(0.7, 2); });
});
