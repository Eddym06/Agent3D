import { Matrix4, Vector3 } from "three";
import { expect, test } from "vitest";
import { cloud, gaze, sight } from "./sense";
import type { SensorSpec } from "./types";

const lidar: SensorSpec = { device: "lidar", eye: { at: [0, 0, 28], way: [1, 0, 0] } };

test("los puntos del LiDAR caen donde está la cosa: 90° es a su derecha", () => {
  const [a, b] = [0, 1].map((i) => new Vector3().fromArray(cloud([1000, 700, 0, 0]), i * 3).applyMatrix4(gaze(lidar)));
  expect(a!.toArray().map(Math.round)).toEqual([1000, 0, 28]);
  expect(b!.toArray().map(Math.round)).toEqual([0, -700, 28]);
  expect(cloud([1000, 0, 0, 0])).toHaveLength(3);
});

test("el haz solo se ve encendido, y las ondas vuelven solo si hay eco", () => {
  const s = sight({ device: "ultrasonic", half_deg: 15, eye: { at: [0, 0, 0], way: [0, 0, 1] } })!, waves = () => s.group.children[0]!.children.slice(1).filter((w) => w.visible).length;
  expect(s.tick(0)).toBe(false);
  s.update({ powered: true, distance_mm: 500 }, new Matrix4());
  s.tick(100);
  expect([s.group.visible, waves()]).toEqual([true, 4]);
  s.update({ powered: true, distance_mm: null }, new Matrix4());
  s.tick(100);
  expect(waves()).toBe(2);
  s.update({ powered: false }, new Matrix4());
  expect(s.group.visible).toBe(false);
});
