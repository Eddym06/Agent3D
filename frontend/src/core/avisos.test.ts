import { afterEach, expect, it } from "vitest";
import table from "./avisos.en.json";
import { translator, watch } from "./avisos";

const say = translator(table);
let stop = () => {};
afterEach(() => { stop(); document.body.replaceChildren(); });
const settle = () => new Promise((r) => setTimeout(r));

it("traduce un aviso fijo y otro con huecos", () => {
  expect(say("El archivo supera 600 MB.")).toBe("The file exceeds 600 MB.");
  expect(say("No existe la pieza «tapa».")).toMatch(/^(the )?part “tapa” does not exist\.$/i);
});

it("no toca lo que no conoce", () => {
  expect(say("Tornillo M3 de la carcasa azul")).toBeNull();
  expect(say("12,5")).toBeNull();
});

it("traduce por frases, los decimales y los plurales", () => {
  const own = translator({ "Hay {0} pieza{1}.": "There are {0} part{1}.", "Mide {0}.": "It measures {0}.", "Mover pieza": "Move part" });
  expect(own("Hay 2 piezas. Mide 12,5 mm.")).toBe("There are 2 parts. It measures 12.5 mm.");
  expect(own("Undo: Mover pieza")).toBe("Undo: Move part");
});

it("cambia lo que aparece en la página y lo que cambia después, pero no lo que se escribe", async () => {
  stop = watch(document.body, say);
  document.body.innerHTML = '<p title="El archivo supera 600 MB.">Origen no permitido.</p><textarea>Origen no permitido.</textarea>';
  await settle();
  const p = document.querySelector("p")!;
  expect(p.textContent).toBe("Origin not allowed.");
  expect(p.title).toBe("The file exceeds 600 MB.");
  expect(document.querySelector("textarea")!.value).toBe("Origen no permitido.");
  (p.firstChild as Text).data = "Trabajo cancelado.";
  await settle();
  expect(p.textContent).toBe(table["Trabajo cancelado."]);
});

it("cada traducción lleva los mismos huecos que su original", () => {
  const gaps = (s: string) => [...new Set(s.match(/\{\d+\}/g))].sort().join();
  expect(Object.entries(table).filter(([a, b]) => gaps(a) !== gaps(b))).toEqual([]);
});
