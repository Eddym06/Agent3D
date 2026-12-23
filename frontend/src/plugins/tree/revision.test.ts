import { expect, it } from "vitest";
import { type Revision, revisionNotices } from "./state";

const none: Revision = { updated: [], moved: [], added: [], missing: [], suspect_joints: [], faces_lost: [] };

it("cuenta primero lo que hay que decidir y resume los nombres", () => {
  const r = revisionNotices({ ...none, updated: ["a", "b", "c", "d", "e"].map((name) => ({ name })), missing: [{ name: "Tapa" }], suspect_joints: [{ name: "Giro", reason: "Sin eje." }] });
  expect(r.map((x) => x.code)).toEqual(["joint", "missing", "updated"]);
  expect(revisionNotices(none)).toHaveLength(1);
});
