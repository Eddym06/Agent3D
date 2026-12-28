import { describe, expect, it, vi } from "vitest";
vi.mock("../core/api", () => ({ run: vi.fn(), call: vi.fn() }));
import { fits, room } from "./Corner";

const box = (left: number, right: number, top: number, bottom: number) => ({ left, right, top, bottom });

describe("trabajos apilados abajo a la izquierda", () => {
  const view = box(0, 1400, 88, 900), corner = box(12, 442, 700, 888);
  it("sin nada encima, llega hasta arriba", () => { expect(room(corner, view, [])).toBe(788); });
  it("la isla del equipo baja el tope", () => { expect(room(corner, view, [box(12, 388, 98, 500)])).toBe(376); });
  it("lo que está a otro lado no cuenta", () => { expect(room(corner, view, [box(600, 900, 98, 500)])).toBe(788); });
  it("si no caben todos, enseña los que caben y cuenta el resto", () => {
    expect(fits(3, 400)).toBe(3);
    expect(fits(9, 376)).toBe(4);
    expect(fits(5, 66)).toBe(1);
  });
});
