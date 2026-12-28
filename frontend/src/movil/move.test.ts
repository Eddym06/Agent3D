import { describe, expect, it } from "vitest";
import { carriedBy, jointOf, type JointInfo, moved, type Pose, rangeOf } from "./move";

const at = (x: number, y: number, z: number): Pose => ({ position: [x, y, z], quat: [0, 0, 0, 1] });
const joint = (parent: string | null, child: string, type: string, origin: [number, number, number], more: Partial<JointInfo> = {}): JointInfo => ({ parent, child, type, axis: [0, 0, 1], origin, limits: null, value: 0, name: "", ...more });
// base → brazo (gira en el origen) → mano (gira en x=10) → uña (fija a la mano)
const joints = { a: joint("base", "brazo", "revolute", [0, 0, 0]), b: joint("brazo", "mano", "revolute", [10, 0, 0], { limits: { lower: -90, upper: 45 } }), c: joint("mano", "una", "fixed", [20, 0, 0]) };
const homes = { base: { home: at(0, 0, 0) }, brazo: { home: at(5, 0, 0) }, mano: { home: at(15, 0, 0) }, una: { home: at(20, 0, 0) } };
const now = new Map(Object.entries(homes).map(([k, v]) => [k, v.home]));
const near = (p: Pose, x: number, y: number) => { expect(p.position[0]).toBeCloseTo(x); expect(p.position[1]).toBeCloseTo(y); };

describe("mover una pieza en el celular", () => {
  it("lo que va fijo se mueve con la junta de su dueña", () => { expect(jointOf(joints, "una")).toBe("b"); expect(jointOf(joints, "base")).toBeNull(); });
  it("arrastra lo que cuelga", () => { expect([...carriedBy(joints, "brazo")].sort()).toEqual(["brazo", "mano", "una"]); });
  it("los giros se suman de la base hacia fuera", () => {
    const one = moved(joints, homes, now, new Map([["a", 90]])).at;
    near(one.get("una")!, 0, 20); near(one.get("base")!, 0, 0);
    const two = moved(joints, homes, now, new Map([["b", 90], ["a", 90]])).at;
    near(two.get("brazo")!, 0, 5); near(two.get("una")!, -10, 10);
  });
  it("parte de donde esté en el ordenador", () => {
    const turned = moved(joints, homes, now, new Map([["a", 90]])).at, there = { ...joints, a: { ...joints.a, value: 90 } };
    near(moved(there, homes, turned, new Map([["a", 0]])).at.get("una")!, 20, 0);
  });
  it("respeta los topes, y sin ellos da margen", () => { expect(rangeOf(joints.b)).toEqual({ min: -90, max: 45, unit: "°" }); expect(rangeOf(joints.a).max).toBe(180); });
});
