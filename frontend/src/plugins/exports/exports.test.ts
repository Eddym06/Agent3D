import { describe, expect, it } from "vitest";
import { messages } from "./messages";
import { order, remarks } from "./state";

describe("descargar piezas", () => {
  it("sin nada elegido va el proyecto entero; un contorno exige una sola pieza", () => {
    expect(order("3mf", ["a", "b"], [], null)).toEqual({ command: "export.model", params: { format: "3mf", parts: [] } });
    expect(order("stl", ["a", "b"], ["a"], null)!.params).toEqual({ format: "stl", parts: ["a"], merge: true });
    expect(order("dxf", ["a", "b"], [], null)).toBeNull();
    expect(order("dxf", ["a", "b"], ["b"], "f")!.params).toEqual({ part: "b", format: "dxf", face: "f" });
    expect(order("svg", ["a"], [], null)!.params).toEqual({ part: "a", format: "svg" });
  });
  it("cuenta los avisos y lo que se quedó fuera", () => {
    expect(remarks({ url: "", file: "", warnings: ["uno"], skipped: [{ name: "Tapa", reason: "falta" }] })).toEqual(["uno", "Tapa: falta"]);
  });
  it("los dos idiomas dicen lo mismo", () => expect(Object.keys(messages.en)).toEqual(Object.keys(messages.es)));
});
