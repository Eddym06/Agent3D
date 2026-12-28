import { describe, expect, it, vi } from "vitest";
vi.mock("../../core/api", () => ({ run: vi.fn(), call: vi.fn() }));
import { useGuide } from "../guide/state";
import { benchFor, followIntent } from "./follow";
import { compare, pace, typed } from "./writing";

describe("lo que la IA escribe", () => {
  it("solo teclea las líneas nuevas", () => {
    expect(compare("a\nb\nc", "a\nc").map((l) => l.fresh)).toEqual([false, true, false]);
    expect(compare("a\na", "a").map((l) => l.fresh)).toEqual([false, true]);
  });
  it("va línea a línea, con las demás ya puestas", () => {
    const lines = compare("viejo\nabc\ndef", "viejo");
    expect(typed(lines, 0)).toEqual({ shown: [5, 0, 0], at: 1 });
    expect(typed(lines, 4)).toEqual({ shown: [5, 3, 1], at: 2 });
    expect(typed(lines, 99)).toEqual({ shown: [5, 3, 3], at: 2 });
  });
  it("lo largo no hace esperar más del tope", () => { expect(20_000 / pace(20_000)).toBeLessThanOrEqual(12); });
});

describe("la pantalla sigue a la IA", () => {
  it("lleva cada orden a su banco", () => {
    expect(benchFor("steps.create", "edit")).toBe("steps");
    expect(benchFor("print.slice", "query")).toBe("produce");
    expect(benchFor("steps.verify", "query")).toBe("steps");
    expect(benchFor("cables.create", "edit")).toBe("assemble");
  });
  it("si enseña el modelo, la guía abierta se quita de delante", () => {
    useGuide.setState({ open: true });
    followIntent({ command: "steps.list", kind: "query", targets: [] } as never);
    expect(useGuide.getState().open).toBe(true);
    followIntent({ command: "view.set", kind: "view", targets: [] } as never);
    expect(useGuide.getState().open).toBe(false);
  });
  it("lo que solo lee no mueve a nadie", () => {
    expect(benchFor("steps.list", "query")).toBeNull();
    expect(benchFor("project.save", "edit")).toBeNull();
  });
});
