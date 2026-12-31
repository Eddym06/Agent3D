import { describe, expect, it } from "vitest";
import { lookOf } from "./finish";
import table from "./finishes.json";

const FINISH_IDS = Object.keys(table);

const steel = { color: "#8a9199", roughness: 0.35, metalness: 0.9 };

describe("Acabado de una pieza", () => {
  it("sin acabado se ve como su material", () => {
    expect(lookOf({ color: null, finish: null }, steel)).toEqual({ color: "#8a9199", roughness: 0.35, metalness: 0.9, opacity: 1 });
    expect(lookOf({ color: "#ff0000", finish: null }, undefined)).toEqual({ color: "#ff0000", roughness: 0.5, metalness: 0, opacity: 1 });
  });

  it("un proyecto antiguo, que no trae el campo, se ve igual", () => {
    const old = { color: null } as unknown as Parameters<typeof lookOf>[0];
    expect(lookOf(old, steel, 0.8)).toEqual({ color: "#8a9199", roughness: 0.35, metalness: 0.9 * 0.8, opacity: 1 });
  });

  it("cada acabado cambia el brillo y respeta el color; solo el translúcido deja ver detrás", () => {
    expect([...FINISH_IDS].sort()).toEqual(["gloss", "matte", "mirror", "rubber", "satin", "translucent"]);
    for (const finish of FINISH_IDS) {
      const look = lookOf({ color: null, finish: finish as "matte" }, steel);
      expect(look.color).toBe("#8a9199");
      expect(look.opacity < 1).toBe(finish === "translucent");
    }
    expect(lookOf({ color: null, finish: "matte" }, steel, 0.8)).toMatchObject({ roughness: 0.95, metalness: 0.9 * 0.8 });
    expect(lookOf({ color: null, finish: "mirror" }, undefined, 0.8).metalness).toBe(1);
    expect(lookOf({ color: null, finish: "rubber" }, steel).metalness).toBe(0);
  });
});
