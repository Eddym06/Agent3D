import { describe, expect, it } from "vitest";
import { type Finding, rows } from "./state";

const f = (id: string, like: string, accepted = false) => ({ id, like, accepted, kind: "clearance", level: "medium" }) as Finding;

describe("lista de hallazgos", () => {
  it("junta los iguales sin cambiar el orden de gravedad", () => {
    const out = rows([f("a", "x"), f("b", "y"), f("c", "x"), f("d", "x")]);
    expect(out.map((r) => [r.finding.id, r.same.length])).toEqual([["a", 3], ["b", 1]]);
  });
  it("no mezcla lo dado por bueno con lo pendiente", () => {
    expect(rows([f("a", "x"), f("b", "x", true)])).toHaveLength(2);
  });
});
