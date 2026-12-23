import { Matrix4, Quaternion, Vector3 } from "three";
import { expect, it } from "vitest";
import type { Step } from "../../core/contract.gen";
import parity from "./parity.json";
import { poseAt, seconds, windows } from "./path";
import { grouped } from "./Stage";

it.each(Object.entries(parity))("coloca las piezas de «%s» igual que el servidor", (_, raw) => {
  const doc = raw as unknown as Parameters<typeof poseAt>[0], steps = raw.steps as unknown as Step[];
  for (const c of raw.cases) {
    const { pose } = poseAt(doc, steps.find((s) => s.id === c.step)!, c.part, c.phase);
    pose.position!.forEach((v, i) => expect(v).toBeCloseTo(c.position[i]!, 4));
    const m = new Matrix4().compose(new Vector3(), new Quaternion(...pose.quat!), new Vector3(1, 1, 1)).elements;
    [0, 4, 8, 1, 5, 9, 2, 6, 10].forEach((k, i) => expect(m[k]).toBeCloseTo(c.rotation[i]!, 5));
  }
});

const step = (p: Partial<Step>) => ({ id: "s", title: "", parts: ["a", "b"], duration: 2, ...p }) as Step;

it("atornilla de una en una y coloca a la vez", () => {
  expect(windows(step({ action: "screw" }))).toEqual([["a", 0, 0.5], ["b", 0.5, 1]]);
  expect(windows(step({ action: "place" }))).toEqual([["a", 0, 1], ["b", 0, 1]]);
  expect([seconds(step({ action: "screw" })), seconds(step({ action: "place" }))]).toEqual([4, 2]);
});

it("agrupa las piezas iguales en la tarjeta", () => {
  const parts = { a: { name: "Tornillo M6 (1)", geometry: "g" }, b: { name: "Tornillo M6 (2)", geometry: "g" }, c: { name: "Pomo (3)", geometry: "h" } };
  expect(grouped(step({ parts: ["a", "b", "c"] }), parts)).toEqual([{ name: "Tornillo M6", n: 2, ids: ["a", "b"] }, { name: "Pomo (3)", n: 1, ids: ["c"] }]);
});
