import { describe, expect, it } from "vitest";
import { autoTool } from "./tool";

const step = (tool: string | null, turns = 6) => ({ turns, axis: [0, 0, 1] as [number, number, number], tool });

describe("herramienta de un paso que atornilla", () => {
  it("un tornillo Allen lleva destornillador con su punta", () => {
    expect(autoTool(step("Destornillador Allen de 2,5 mm"), ["Tornillo M3"])).toEqual({ id: "screwdriver_phillips", size: "H2.5" });
  });
  it("respeta Phillips, plano y Torx", () => {
    expect(autoTool(step("Destornillador PH2"), ["Tornillo"])).toEqual({ id: "screwdriver_phillips", size: "PH2" });
    expect(autoTool(step("Destornillador plano de 3 mm"), ["Tornillo"])).toEqual({ id: "screwdriver_slotted", size: "3" });
    expect(autoTool(step("Torx T10"), ["Tornillo"])).toEqual({ id: "screwdriver_torx", size: "T10" });
  });
  it("una tuerca lleva llave", () => {
    expect(autoTool(step("Llave fija de 5,5 mm"), ["Tuerca M3"])).toEqual({ id: "combination_wrench", size: "5.5" });
    expect(autoTool(step(null), ["Tuerca M3", "Tuerca M3"])?.id).toBe("combination_wrench");
  });
  it("sin texto, un tornillo lleva destornillador; sin rosca, nada", () => {
    expect(autoTool(step(null), ["Tornillo M3"])?.id).toBe("screwdriver_phillips");
    expect(autoTool(step("Destornillador", 0), ["Tapa"])).toBeNull();
    expect(autoTool(undefined, [])).toBeNull();
  });
});
