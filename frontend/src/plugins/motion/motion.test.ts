import { expect, it } from "vitest";
import { Raycaster, Vector3 } from "three";
import { decodeFrame, onPlane } from "./live";
import type { Pose } from "../../core/contract.gen";
import { type MiniDoc, Mechanism, type Values } from "./kinematics";
import parity from "./parity.json";
import { decodeRun, locate, poseAt, seriesOf } from "./result";

type Case = { joint: string; value: number; others: number[]; poses: Record<string, number[]> };

it.each(Object.entries(parity))("mueve «%s» igual que el servidor", (_, raw) => {
  const doc = structuredClone(raw.document) as unknown as MiniDoc;
  for (const c of raw.cases as unknown as Case[]) {
    const joint = doc.joints[c.joint]!, m = new Mechanism(doc, joint.id);
    const target = m.values(joint);
    [c.value, ...c.others].forEach((v, i) => { target[i] = v; });
    const out = m.solve(joint, target)!;
    for (const [id, pose] of Object.entries(out.poses)) doc.parts[id]!.pose = pose;
    for (const [id, q] of Object.entries(out.q)) doc.joints[id]!.value = q[0]!;
    for (const [id, want] of Object.entries(c.poses)) {
      const { position, quat } = doc.parts[id]!.pose as Required<Pose>;
      position.forEach((v, i) => expect(v).toBeCloseTo(want[i]!, 2));
      expect(Math.abs(quat.reduce((s, v, i) => s + v * want[3 + i]!, 0))).toBeCloseTo(1, 6);
    }
  }
});

it("arrastra desde la última solución y avisa cuando no llega", () => {
  const doc = parity.biela.document as unknown as MiniDoc, joint = doc.joints.j_crank!, m = new Mechanism(doc, joint.id);
  let from: Values | undefined;
  for (let v = 0; v <= 360; v += 15) from = m.solve(joint, [v], from)!.q;
  expect(from!.j_piston![0]).toBeCloseTo(0, 3);
  const piston = doc.joints.j_piston!;
  expect(new Mechanism(doc, piston.id).solve(piston, [80])).toBeNull();
});

it("lee una simulación e interpola", () => {
  const head = JSON.stringify({ id: "r", title: "", times: 2, parts: ["p"], channels: [{ joint: "j", key: "force", unit: "N" }], summary: {} });
  const text = new TextEncoder().encode(head + " ".repeat((4 - (head.length % 4)) % 4));
  const data = [0, 1, /* poses */ 0, 0, 0, 0, 0, 0, 1, 10, 0, 0, 0, 0, Math.SQRT1_2, Math.SQRT1_2, /* series */ 3, 5];
  const buffer = new ArrayBuffer(12 + text.length + data.length * 4), view = new DataView(buffer);
  [..."A3DS"].forEach((c, i) => view.setUint8(i, c.charCodeAt(0)));
  view.setUint32(4, 1, true); view.setUint32(8, text.length, true);
  new Uint8Array(buffer, 12).set(text);
  data.forEach((v, i) => view.setFloat32(12 + text.length + i * 4, v, true));
  const run = decodeRun(buffer), pose = poseAt(run, 0, locate(run.times, 0.5));
  expect(pose.position![0]).toBe(5);
  expect(pose.quat![2]).toBeCloseTo(Math.sin(Math.PI / 8));
  expect([...seriesOf(run, "j", "force")!]).toEqual([3, 5]);
  expect(() => decodeRun(buffer.slice(0, 40))).toThrow();
  // La versión 2 lleva detrás los datos de la resistencia
  const longer = new ArrayBuffer(buffer.byteLength + 32);
  new Uint8Array(longer).set(new Uint8Array(buffer));
  expect(() => decodeRun(longer)).toThrow();
  new DataView(longer).setUint32(4, 2, true);
  expect([...seriesOf(decodeRun(longer), "j", "force")!]).toEqual([3, 5]);
});

it("lee un fotograma de la física en vivo", () => {
  const f = decodeFrame(new Float32Array([1.5, 1, 40, 2, 1, 2, 3, 4, 5, 6, 1, 0, 10, 0, 0, 0, 0, 0, 1]).buffer);
  expect(f).toMatchObject({ time: 1.5, force: 40, who: 2, point: [1, 2, 3], goal: [4, 5, 6], full: true });
  expect(f.poses[0]).toBe(10);
});

it("lleva el puntero al plano del punto agarrado", () => {
  const ray = new Raycaster(new Vector3(5, 0, 100), new Vector3(0, 0, -1)).ray;
  expect(onPlane(ray, new Vector3(0, 0, 20), new Vector3(0, 0, 1))!.toArray()).toEqual([5, 0, 20]);
});
