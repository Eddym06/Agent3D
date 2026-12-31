// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import { addMessages } from "../../core/i18n";
import { useStore } from "../../core/store";
import { messages } from "./messages";
import { UnfinishedNotice } from "./Unfinished";
import { unfinished } from "./pending";

vi.mock("../viewer/state", () => ({ select: vi.fn() }));
(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
addMessages(messages);

const at = (x: number) => ({ position: [x, 0, 0], quat: [0, 0, 0, 1] });
const doc = (more: { poses?: number[]; homes?: number[]; joints?: object; pending?: object | null } = {}) => ({
  parts: Object.fromEntries(["a", "b"].map((id, i) => [id, { id, name: id.toUpperCase(), pose: at(more.poses?.[i] ?? i * 8), home: at(more.homes?.[i] ?? i * 8) }])),
  joints: more.joints ?? {}, groups: { g: { name: "Fila" } },
  ext: { forge: { parts: Object.fromEntries(["a", "b"].map((id, i) => [id, { set: "s", piece: `p${i}`, at: at(i * 8) }])),
    sets: { s: { group: "g", source: "", ...(more.pending === null ? {} : { pending: more.pending ?? { failed: [], omitted: [], waiting: [], overlaps: [{ pieces: ["p0", "p1"], volume_mm3: 200, error: "se cortan", hint: "Muévelas" }] } }) } } } },
}) as never;
const failing = { failed: [{ what: "la pieza «p2»", line: 9, error: "Ese radio no cabe.", hint: "El mayor es 4,95 mm." }], omitted: [{ what: "la unión «j»", because: "la pieza «p2»" }], overlaps: [], waiting: ["p1"] };

describe("conjuntos a medias", () => {
  it("un choque cuenta hasta que alguien separa las piezas", () => {
    expect(unfinished(doc())[0]!.overlaps[0]!.parts).toEqual(["a", "b"]);
    expect(unfinished(doc({ poses: [0, 60], homes: [0, 8] }))).toEqual([]);
    // Mover el conjunto entero no separa nada
    expect(unfinished(doc({ poses: [100, 108], homes: [100, 108] }))).toHaveLength(1);
    // Con una junta, moverse no es separarlas
    const joints = { j: { parent: "a", child: "b" } };
    expect(unfinished(doc({ joints, poses: [0, 60], homes: [0, 8] }))).toHaveLength(1);
    expect(unfinished(doc({ joints, homes: [0, 60] }))).toEqual([]);
  });
  it("un proyecto entero o de antes no avisa", () => {
    expect(unfinished(doc({ pending: null }))).toEqual([]);
    expect(unfinished({ parts: {}, ext: {} } as never)).toEqual([]);
    expect(unfinished(null)).toEqual([]);
  });

  let root: ReturnType<typeof createRoot> | null = null;
  afterEach(() => { act(() => root?.unmount()); document.body.innerHTML = ""; useStore.setState({ document: null }); });
  it("se ve en la pantalla qué falla, por qué y qué espera", () => {
    useStore.setState({ document: doc({ pending: failing }) });
    const box = document.body.appendChild(document.createElement("div"));
    root = createRoot(box);
    act(() => root!.render(<UnfinishedNotice />));
    expect(box.textContent).toBe("Conjunto incompleto1 fallo");
    act(() => box.querySelector("button")!.click());
    for (const said of ["la pieza «p2»", "Ese radio no cabe.", "El mayor es 4,95 mm.", "la unión «j»", "Por la pieza «p2»", "última forma buena"]) expect(box.textContent).toContain(said);
    act(() => useStore.setState({ document: doc({ pending: null }) }));
    expect(box.textContent).toBe("");
  });
});
