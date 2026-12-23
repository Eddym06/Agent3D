import { beforeEach, describe, expect, it, vi } from "vitest";
import { usePrint } from "../print/state";
import { messages } from "./messages";
import { conditionsNow, keyOf, KINDS, useFits } from "./state";

vi.stubGlobal("localStorage", { getItem: () => null, setItem: () => {} });

describe("ajustes", () => {
  beforeEach(() => useFits.setState({ conditions: { printer: "", material: "pla", layer_height: 0.2 } }));

  it("usa la impresora ya elegida para laminar mientras no se escriba otra", () => {
    usePrint.setState((s) => ({ setup: { ...s.setup, printer: "Impresora A" } }));
    expect(conditionsNow().printer).toBe("Impresora A");
    useFits.setState((s) => ({ conditions: { ...s.conditions, printer: "Impresora B" } }));
    expect(conditionsNow().printer).toBe("Impresora B");
  });

  it("una comparación caduca al cambiar cualquier condición", () => {
    const c = conditionsNow(), key = keyOf(c);
    for (const other of [{ printer: "X" }, { material: "petg" }, { layer_height: 0.12 }]) expect(keyOf({ ...c, ...other })).not.toBe(key);
  });

  it("tiene los mismos textos en los dos idiomas y uno por tipo de ajuste", () => {
    // Los textos del servidor ya vienen en español: su versión propia solo existe en inglés.
    expect(Object.keys(messages.en).filter((k) => !/^fits\.(src|test)\./.test(k)).sort()).toEqual(Object.keys(messages.es).sort());
    for (const k of KINDS) { expect(messages.es[`fits.does.${k}`]).toBeTruthy(); expect(messages.en[`fits.src.${k}`] && messages.en[`fits.test.${k}`]).toBeTruthy(); }
  });
});
