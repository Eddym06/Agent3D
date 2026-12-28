import { describe, expect, it } from "vitest";
import { autoTool } from "./tool";

const step = (tool: string | null, turns = 6) => ({ turns, axis: [0, 0, 1] as [number, number, number], tool });

describe("herramienta de un paso que atornilla", () => {
  it("un tornillo Allen lleva su llave en ele, diga lo que diga el texto", () => {
    expect(autoTool(step("Destornillador Allen de 2,5 mm"), ["Tornillo M3"])).toEqual({ id: "hex_key", size: "2.5" });
  });
  it("respeta Phillips, plano y Torx", () => {
    expect(autoTool(step("Destornillador PH2"), ["Tornillo"])).toEqual({ id: "screwdriver_phillips", size: "PH2" });
    expect(autoTool(step("Destornillador plano de 3 mm"), ["Tornillo"])).toEqual({ id: "screwdriver_slotted", size: "3" });
    expect(autoTool(step("Torx T10"), ["Tornillo"])).toEqual({ id: "torx_key", size: "T10" });
  });
  it("una tuerca lleva llave", () => {
    expect(autoTool(step("Llave fija de 5,5 mm"), ["Tuerca M3"])).toEqual({ id: "combination_wrench", size: "5.5" });
    expect(autoTool(step(null), ["Tuerca M3", "Tuerca M3"])?.id).toBe("combination_wrench");
  });
  it("cada llave es la suya", () => {
    for (const [text, id] of [["Llave Allen de 3 mm", "hex_key"], ["Llave inglesa", "adjustable_wrench"], ["Carraca de 10 mm", "ratchet"], ["Llave dinamométrica de 13 mm", "torque_wrench"], ["Taladro con punta PH2", "drill"]] as const)
      expect(autoTool(step(text), ["Tornillo M4"])?.id).toBe(id);
  });
  it("lo que no enrosca también lleva la suya", () => {
    for (const [text, id] of [["Mazo de goma", "mallet"], ["Martillo", "hammer"], ["Alicates de punta", "needle_nose"], ["Pinzas", "tweezers"], ["Soldador de punta fina", "soldering_iron"], ["Cúter", "cutter"]] as const)
      expect(autoTool(step(text, 0), ["Pieza"])?.id).toBe(id);
  });
  it("sin texto, la llave sale del nombre; sin rosca, nada", () => {
    expect(autoTool(step(null), ["Tornillo M3x8"])).toEqual({ id: "hex_key", size: "2.5" });
    expect(autoTool(step(null), ["Tornillo M2,5x10 avellanado"])).toEqual({ id: "hex_key", size: "1.5" });
    expect(autoTool(step(null), ["Tornillo M4 Torx"])).toEqual({ id: "torx_key", size: "T20" });
    expect(autoTool(step(null), ["Tuerca M4"])).toEqual({ id: "combination_wrench", size: "7" });
    expect(autoTool(step("Destornillador", 0), ["Tapa"])).toBeNull();
    expect(autoTool(undefined, [])).toBeNull();
  });
  it("un inserto se pone con el soldador", () => {
    expect(autoTool(step(null, 0), ["Inserto M3", "Inserto M3"])?.id).toBe("soldering_iron");
    expect(autoTool(step("Soldador con punta para insertos", 0), ["x"])?.id).toBe("soldering_iron");
  });
});
