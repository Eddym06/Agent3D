import { describe, expect, it } from "vitest";
import type { Store } from "../../core/store";
import { ago, comparing, mix, showing } from "./state";

const at = (mode: string, ext: object) => ({ session: { mode, ext } }) as unknown as Store;

describe("versiones", () => {
  it("en el centro se ven las dos enteras y en los extremos solo una", () => {
    expect(mix(0)).toEqual({ before: 1, now: 0 });
    expect(mix(0.5)).toEqual({ before: 1, now: 1 });
    expect(mix(1)).toEqual({ before: 0, now: 1 });
    expect(mix(0.75).before).toBeCloseTo(0.5);
  });
  it("solo compara en Ensamblar", () => {
    const ext = { versions: { base: "v_1", blend: 0.3 } };
    expect(comparing(at("assemble", ext))).toBe(true);
    expect(comparing(at("motion", ext))).toBe(false);
    expect(showing(at("assemble", {}))).toBeUndefined();
  });
  it("cuenta el tiempo en palabras", () => {
    const now = Date.parse("2026-12-23T12:00:00Z");
    expect(ago("2026-12-23T11:55:00.000000Z", "en", now)).toBe("5 min. ago");
    expect(ago("2026-12-22T11:00:00Z", "es", now)).toBe("ayer");
    expect(ago("2026-11-02T11:00:00Z", "es", now)).toContain("2026");
  });
});
