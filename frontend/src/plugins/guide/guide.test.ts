import { expect, it } from "vitest";
import { addMessages } from "../../core/i18n";
import { messages } from "./messages";
import { type Guide, stalePictures } from "./state";
import { changeText, missingText, names, supplyName } from "./words";

addMessages(messages);

it("corta las listas largas sin perder la cuenta", () => {
  expect(names(["A", "B"])).toBe("A, B");
  expect(names(["A", "B", "C", "D", "E"], 2)).toBe("A, B y 3 más");
});

it("todos los códigos que envía el servidor tienen texto en los dos idiomas", () => {
  const codes = ["supply", "spec", "material", "closed", "steps", "tool", "loose", "unchecked", "cable", "cable_radius", "cable_step"].map((c) => `guide.missing.${c}`)
    .concat(["fastener", "catalog", "plastic", "mesh", "sheet", "bar", "metal"].map((c) => `guide.why.${c}`))
    .concat(["parts", "steps", "cables"].flatMap((w) => ["added", "removed", "changed"].map((h) => `guide.change.${w}.${h}`)), "guide.change.steps.reordered");
  for (const c of codes) for (const l of ["es", "en"] as const) expect(messages[l][c], `${l} ${c}`).toBeTruthy();
  expect(Object.keys(messages.es).filter((k) => !k.endsWith(".one") && !(k in messages.en))).toEqual([]);
  expect(changeText({ what: "steps", how: "reordered", names: [], text: "" })).toBe("Cambió el orden de los pasos");
  expect(missingText({ code: "spec", names: ["Tornillo"], parts: [], text: "" })).toContain("Tornillo");
  expect([supplyName("print"), supplyName(null)]).toEqual(["Imprimir", "Sin decidir"]);
});

it("cuenta las imágenes que faltan y las que ya no corresponden", () => {
  const step = (url: string | null, stale: boolean) => ({ image: { url, stale } });
  expect(stalePictures({ steps: [step(null, false), step("x", false), step("y", true)] } as Guide)).toBe(2);
});
