import { expect, it } from "vitest";
import type { Doc } from "../../core/store";
import { explodeOffsets } from "./explode";
import parity from "./parity.json";

it.each(Object.entries(parity))("despieza «%s» igual que el servidor", (_, { document, offsets }) => {
  const mine = [...explodeOffsets(document as unknown as Doc)];
  expect(mine.map(([part]) => part)).toEqual(offsets.map((o) => o.part));
  mine.forEach(([, { offset, turn }], i) => {
    offset.forEach((v, k) => expect(v).toBeCloseTo(offsets[i]!.offset[k]!, 5));
    expect(turn).toBeCloseTo(offsets[i]!.turn, 6);
  });
});
