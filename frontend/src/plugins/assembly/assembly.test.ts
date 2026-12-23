import { Quaternion, Ray, Vector3 } from "three";
import { describe, expect, it } from "vitest";
import type { Joint } from "../../core/contract.gen";
import type { Doc } from "../../core/store";
import { en, es } from "./messages";
import { alongAxis, applyRigid, aroundAxis, awayFromHome, centerOf, drivingJoint, jointHandle, snapTo, unwrap } from "./rigid";
import { fitFaces, nextFaces } from "./state";

const quarter = new Quaternion().setFromAxisAngle(new Vector3(0, 0, 1), Math.PI / 2);
const pose = (x = 0, y = 0, z = 0, q = [0, 0, 0, 1]) => ({ position: [x, y, z], quat: q });
const doc = (parts: Record<string, object>, joints: Partial<Joint>[] = []) => ({
  geometries: { g: { bbox_min: [0, -1, -1], bbox_max: [10, 1, 1] } },
  parts: Object.fromEntries(Object.entries(parts).map(([id, p]) => [id, { id, geometry: "g", pose: pose(), home: pose(), ...p }])),
  joints: Object.fromEntries(joints.map((j) => [j.id, j])),
}) as unknown as Doc;

describe("colocar", () => {
  it("gira alrededor del pivote y luego desplaza", () => {
    const p = applyRigid({ turn: quarter, pivot: new Vector3(10, 0, 0), shift: new Vector3(0, 0, 5) }, { position: [20, 0, 0], quat: [0, 0, 0, 1] });
    p.position!.forEach((v, i) => expect(v).toBeCloseTo([10, 10, 5][i]!));
    expect(p.quat![2]).toBeCloseTo(Math.SQRT1_2);
  });
  it("el centro es el de la caja, girada con la pieza", () => {
    centerOf(doc({ a: { pose: pose(1, 0, 0, quarter.toArray()) } }), ["a"]).toArray().forEach((v, i) => expect(v).toBeCloseTo([1, 5, 0][i]!));
    expect(centerOf(doc({ a: {}, b: { pose: pose(20) } }), ["a", "b"]).x).toBeCloseTo(15);
  });
  it("mide cuánto se ha apartado del montaje", () => {
    expect(awayFromHome(doc({ a: {} }), "a")).toEqual({ mm: 0, deg: 0 });
    expect(awayFromHome(doc({ a: { pose: pose(3, 4, 0) } }), "a").mm).toBeCloseTo(5);
  });
  it("ajusta al paso; con 0 es libre", () => {
    [[12.4, 5, 10], [12.4, 0, 12.4], [-0.26, 0.1, -0.3]].forEach(([v, s, r]) => expect(snapTo(v!, s!)).toBeCloseTo(r!));
  });
});

describe("arrastre", () => {
  it("sobre un eje da el punto más cercano al puntero, y nada si se mira de punta", () => {
    const x = new Vector3(1, 0, 0), o = new Vector3(2, 0, 0);
    expect(alongAxis(new Ray(new Vector3(7, -50, 3), new Vector3(0, 1, 0)), o, x)).toBeCloseTo(5);
    expect(alongAxis(new Ray(new Vector3(-50, 0, 0), x.clone()), o, x)).toBeNull();
  });
  it("alrededor de un eje cuenta vueltas enteras y sigue la regla de la mano derecha", () => {
    const z = new Vector3(0, 0, 1), at = (a: number) => aroundAxis(new Ray(new Vector3(Math.cos(a) * 4, Math.sin(a) * 4, 50), new Vector3(0, 0, -1)), new Vector3(), z, new Vector3(1, 0, 0))!;
    expect(at(0.5)).toBeCloseTo(0.5);
    let total = 0;
    for (let a = 0; a <= 7; a += 0.25) total = unwrap(total, at(a));
    expect(total).toBeCloseTo(7);
    expect(aroundAxis(new Ray(new Vector3(0, -9, 0), new Vector3(0, 1, 0)), new Vector3(), z, new Vector3(1, 0, 0))).toBeNull();
  });
});

describe("juntas", () => {
  const slider = { id: "s", type: "slider", parent: "base", child: "jaw", origin: [5, 0, 0], axis: [1, 0, 0] } as Partial<Joint>;
  it("una pieza atornillada se mueve con la junta de la que la lleva", () => {
    const d = doc({ base: {}, jaw: {}, plate: {} }, [slider, { id: "f", type: "fixed", parent: "jaw", child: "plate" }]);
    expect(drivingJoint(d, "plate")?.id).toBe("s");
    expect(drivingJoint(d, "base")).toBeNull();
  });
  it("un ciclo de uniones fijas no se queda dando vueltas", () => {
    expect(drivingJoint(doc({ a: {}, b: {} }, [{ id: "1", type: "fixed", parent: "a", child: "b" }, { id: "2", type: "fixed", parent: "b", child: "a" }]), "a")).toBeNull();
  });
  it("el eje acompaña a la pieza base", () => {
    const d = doc({ base: { pose: pose(0, 0, 7, quarter.toArray()) }, jaw: {} }, [slider]);
    const h = jointHandle(d, d.joints.s!);
    expect(h.drive).toBe("slide");
    h.axis.toArray().forEach((v, i) => expect(v).toBeCloseTo([0, 1, 0][i]!));
    h.origin.toArray().forEach((v, i) => expect(v).toBeCloseTo([0, 5, 7][i]!));
  });
});

describe("encajar", () => {
  const f = (part: string, face: string) => ({ part, face });
  it("la primera cara se mueve y la última de otra pieza se queda", () => {
    expect(fitFaces([f("a", "1")], false)).toBeNull();
    expect(fitFaces([f("a", "1"), f("a", "2")], false)).toBeNull();
    expect(fitFaces([f("a", "1"), f("b", "2"), f("c", "3")], false)).toEqual({ moving: f("a", "1"), target: f("c", "3") });
    expect(fitFaces([f("a", "1"), f("b", "2")], true)!.moving.part).toBe("b");
  });
  it("al pulsar caras se puede corregir tanto la que se mueve como el destino", () => {
    expect(nextFaces([], f("a", "1"))).toEqual([f("a", "1")]);
    expect(nextFaces([f("a", "1")], f("b", "2"))).toEqual([f("a", "1"), f("b", "2")]);
    expect(nextFaces([f("a", "1"), f("b", "2")], f("b", "3"))).toEqual([f("a", "1"), f("b", "3")]);
    expect(nextFaces([f("a", "1"), f("b", "2")], f("a", "9"))).toEqual([f("a", "9"), f("b", "2")]);
  });
});

it("los textos existen en los dos idiomas", () => expect(Object.keys(en).sort()).toEqual(Object.keys(es).sort()));
