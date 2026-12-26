import { describe, expect, it } from "vitest";
import { decodeMesh, faceAt } from "../plugins/viewer/mesh";
import { filterActions } from "../shell/Palette";
import { en, es } from "../shell/messages";
import type { Event } from "./contract.gen";
import { addMessages, num, t } from "./i18n";
import main from "../main.tsx?raw";
import { matchKeys } from "./plugins";
import { type Doc, patchDocument, useStore } from "./store";

const event = (type: string, data: object): Event => ({ seq: 1, type, time: 0, actor: "human", by: null, data: data as Event["data"] });

describe("parches del documento", () => {
  const doc = { name: "a", parts: { p1: { id: "p1" }, p2: { id: "p2" } }, steps: [] } as unknown as Doc;
  it("cambia, añade y quita sin tocar lo demás", () => {
    const next = patchDocument(doc, { name: "b", parts: { set: { p1: { id: "p1", name: "x" }, p3: { id: "p3" } }, remove: ["p2"] } });
    expect(next.name).toBe("b");
    expect(Object.keys(next.parts)).toEqual(["p1", "p3"]);
    expect(next.steps).toBe(doc.steps);
    expect(Object.keys(doc.parts)).toEqual(["p1", "p2"]);
  });
  it("el almacén sigue los eventos", () => {
    const s = useStore.getState();
    s.apply(event("hello", { state: { revision: 1, document: doc, session: { mode: "assemble" }, history: {}, jobs: [] } }));
    s.apply(event("document.patch", { patch: { name: "z" }, revision: 2, history: { can_undo: true }, dirty: true, path: null }));
    s.apply(event("session.patch", { patch: { explode: 0.5 } }));
    expect(useStore.getState()).toMatchObject({ revision: 2, dirty: true, document: { name: "z" }, session: { mode: "assemble", explode: 0.5 } });
  });
});

describe("hojas de estilo", () => {
  // Vite sube los import.meta.glob al principio del módulo: si main.tsx tuviera uno, ui.css pisaría los ajustes de los plugins.
  it("la base se carga antes que las de los plugins", () => {
    expect(main).not.toContain("import.meta.glob");
    expect(main.match(/^import .*$/m)?.[0]).toBe('import "./ui/tokens.css";');
  });
});

describe("malla A3DM", () => {
  it("rechaza datos ajenos", () => expect(() => decodeMesh(new ArrayBuffer(40))).toThrow());
  it("encuentra la cara de un triángulo", () => {
    const faces: [string, number, number][] = [["a", 0, 6], ["vacia", 6, 0], ["b", 6, 3]];
    expect([0, 1, 2, 3].map((i) => faceAt(faces, i))).toEqual(["a", "a", "b", null]);
  });
});

describe("textos y atajos", () => {
  it("los dos idiomas tienen las mismas claves", () => expect(Object.keys(en).sort()).toEqual(Object.keys(es).sort()));
  it("usa el singular", () => {
    addMessages({ es: { "x.n": "{n} piezas", "x.n.one": "{n} pieza" } });
    expect([t("x.n", { n: 1 }), t("x.n", { n: 3 })]).toEqual(["1 pieza", "3 piezas"]);
  });
  it("no escribe un cero negativo", () => expect([num(-0), num(-0.001, 1), num(-0.2, 1)]).toEqual(["0", "0", "-0,2"]));
  it("busca sin acentos", () => {
    const a = [{ id: "1", label: "Simulación rápida", run() {} }, { id: "2", label: "Guardar", run() {} }];
    expect(filterActions(a, "simulacion").map((x) => x.id)).toEqual(["1"]);
  });
  it("distingue modificadores", () => {
    const k = (init: KeyboardEventInit) => new KeyboardEvent("keydown", init);
    expect(matchKeys("mod+z", k({ key: "z", ctrlKey: true }))).toBe(true);
    expect(matchKeys("mod+z", k({ key: "Z", ctrlKey: true, shiftKey: true }))).toBe(false);
    expect(matchKeys("f", k({ key: "f", ctrlKey: true }))).toBe(false);
  });
});
