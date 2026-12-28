import { expect, it } from "vitest";
import { shared } from "./layer";

const p = (part: string, x: number) => ({ anchor: { part, point: [x, 0, 0] as [number, number, number], face: null }, clamp: false, name: "" });
it("un empalme es una punta que comparten dos cables", () => {
  const out = shared([{ id: "a", points: [p("m", 0), p("x", 9)] }, { id: "b", points: [p("m", 0), p("y", 9)] }, { id: "c", points: [p("m", 3), p("x", 8)] }] as never);
  expect(out).toHaveLength(1);
  expect(out[0]!.cables).toEqual(["a", "b"]);
});
