import { Box3, BoxGeometry, Mesh, OrthographicCamera, PerspectiveCamera, Plane, Ray, Sphere, Vector3 } from "three";
import { describe, expect, it } from "vitest";
import type { Camera } from "../../core/contract.gen";
import type { Doc } from "../../core/store";
import { applyCamera, blendCamera, CameraRig, fitBox, sameCamera, setDepth } from "./cameras";
import { explodeOffsets, homeBox, stagger } from "./explode";
import { gridScale } from "./ground";
import { unusedMeshes } from "./mesh";
import { en, es } from "./messages";
import { firstHit } from "./pick";
import { latest, mergeSelection } from "./state";

const at = (x: number, y: number, z: number) => ({ position: [x, y, z], quat: [0, 0, 0, 1] });
const cube = { bbox_min: [-5, -5, -5], bbox_max: [5, 5, 5] };
const make = (poses: Record<string, [number, number, number]>, extra: object = {}) => ({
  geometries: { g: cube }, groups: {}, joints: {}, steps: [], materials: {},
  parts: Object.fromEntries(Object.entries(poses).map(([id, p]) => [id, { id, geometry: "g", home: at(...p), pose: at(...p), parent: null }])), ...extra,
}) as unknown as Doc;

describe("profundidad", () => {
  it("el suelo no se corta en la parte baja de la vista aunque la pieza sea pequeña", () => {
    const cam = new PerspectiveCamera(35, 1);
    cam.up.set(0, 0, 1);
    cam.position.set(300, -375, 255);
    cam.lookAt(0, 0, 0);
    setDepth(cam, cam.position.length(), new Sphere(new Vector3(), 20));
    cam.updateMatrixWorld(true);
    const low = new Vector3(0, -1, 0.5).unproject(cam).sub(cam.position).normalize();
    const ground = cam.position.clone().addScaledVector(low, -cam.position.z / low.z);
    expect(ground.project(cam).z).toBeGreaterThan(-1);
  });
});

describe("explosión", () => {
  it("sigue la trayectoria del paso y libra lo que ya estaba montado", () => {
    const doc = make({ base: [0, 0, 0], tapa: [0, 0, 10], tornillo: [0, 0, 14] }, {
      steps: [{ parts: ["base"], path: [] }, { parts: ["tapa"], path: [at(0, 0, 60)] }, { parts: ["tornillo"], path: [at(0, 0, 40)] }],
    });
    const o = explodeOffsets(doc);
    expect(o.get("base")!.offset).toEqual([0, 0, 0]);
    const z = (id: string) => homeBox(doc, id).min[2] + o.get(id)!.offset[2];
    expect(z("tapa")).toBeGreaterThan(5);
    expect(z("tornillo")).toBeGreaterThan(z("tapa") + 10);
    expect(o.get("tornillo")!.offset.slice(0, 2)).toEqual([0, 0]);
    expect(o.get("tornillo")!.turn).toBeLessThan(o.get("base")!.turn);
  });
  it("sin pasos usa el eje de la junta, hacia fuera", () => {
    const doc = make({ base: [0, 0, 0], eje: [-8, 0, 0] }, { joints: { j: { id: "j", type: "revolute", parent: "base", child: "eje", axis: [1, 0, 0] } } });
    const [x, y, z] = explodeOffsets(doc).get("eje")!.offset;
    expect(x).toBeLessThan(0);
    expect([y, z].map(Math.abs)).toEqual([0, 0]);
  });
  it("sin montaje separa en radial y las concéntricas no se quedan juntas", () => {
    const o = explodeOffsets(make({ a: [-20, 0, 0], b: [20, 0, 0] }));
    expect(o.get("a")!.offset[0]).toBeLessThan(0);
    expect(o.get("b")!.offset[0]).toBeGreaterThan(0);
    const c = explodeOffsets(make({ a: [0, 0, 0], b: [0, 0, 0] }));
    expect(c.get("a")!.offset).not.toEqual(c.get("b")!.offset);
  });
  it("una pieza sola no se mueve", () => expect(explodeOffsets(make({ a: [0, 0, 0] })).size).toBe(0));
  it("un ciclo de juntas no la bloquea", () => {
    const j = (id: string, parent: string, child: string) => ({ id, type: "revolute", parent, child, axis: [0, 0, 1] });
    expect(explodeOffsets(make({ a: [0, 0, 0], b: [0, 0, 20] }, { joints: { x: j("x", "a", "b"), y: j("y", "b", "a") } })).size).toBe(2);
  });
  it("escalona entre 0 y 1", () => {
    for (const turn of [0, 0.5, 1]) expect([stagger(0, turn), stagger(1, turn)]).toEqual([0, 1]);
    expect(stagger(0.3, 0)).toBeGreaterThan(stagger(0.3, 1));
  });
});

const cam = (position: [number, number, number], projection: Camera["projection"] = "perspective"): Camera => ({ position, target: [0, 0, 0], up: [0, 0, 1], fov: 35, projection });

describe("cámaras", () => {
  it("lo que se ve de ancho en apaisado se sigue viendo en un celular", () => {
    const edge = (aspect: number, projection: Camera["projection"]) => { const c = projection === "perspective" ? new PerspectiveCamera() : new OrthographicCamera(); applyCamera(c, cam([0, -100, 0], projection), aspect, new Sphere(new Vector3(), 18)); return new Vector3(30, 0, 0).project(c).x; };
    for (const p of ["perspective", "orthographic"] as const) {
      expect(edge(0.5, p)).toBeCloseTo(edge(1.1, p), 5);
      expect(edge(1.8, p)).toBeLessThan(edge(1.1, p));
    }
  });
  it("la esfera cabe en vertical y en pantallas estrechas", () => {
    const box = new Box3(new Vector3(-10, -10, -10), new Vector3(10, 10, 10)), dir = new Vector3(1, -1.25, 0.85).normalize();
    for (const [aspect, fov] of [[1.6, 35], [0.5, 35], [1, 60]] as const) {
      const d = fitBox(box, dir, fov, aspect, false, [0.8, 0.7]);
      const cam = new PerspectiveCamera(fov, aspect);
      applyCamera(cam, { position: dir.clone().multiplyScalar(d).toArray(), target: [0, 0, 0], up: [0, 0, 1], fov, projection: "perspective" }, aspect, new Sphere(new Vector3(), 18));
      let x = 0, y = 0;
      for (let i = 0; i < 8; i++) { const p = new Vector3(i & 1 ? 10 : -10, i & 2 ? 10 : -10, i & 4 ? 10 : -10).project(cam); x = Math.max(x, Math.abs(p.x)); y = Math.max(y, Math.abs(p.y)); }
      expect(Math.max(x / 0.8, y / 0.7)).toBeCloseTo(1, 5);
    }
  });
  it("la ortográfica muestra el mismo alto que la perspectiva en el objetivo", () => {
    const rig = new CameraRig(document.createElement("canvas"), new Sphere(new Vector3(), 50));
    rig.resize(2);
    const point = new Vector3(0, 0, 10);
    rig.set(cam([0, -200, 0]));
    const a = point.clone().project(rig.active).y;
    rig.set(cam([0, -200, 0], "orthographic"));
    expect(rig.isOrthographic).toBe(true);
    expect(point.clone().project(rig.active).y).toBeCloseTo(a, 5);
    const loose = rig.detached(cam([0, -200, 0], "orthographic"), 2);
    applyCamera(loose, cam([0, -200, 0], "orthographic"), 2, rig.sphere);
    expect(point.clone().project(loose).y).toBeCloseTo(a, 5);
  });
  it("va por el camino corto sin atravesar la pieza", () => {
    const mid = blendCamera(cam([0, -100, 0]), cam([0, 100, 0]), 0.5);
    expect(Math.hypot(...mid.position)).toBeCloseTo(100);
    const b = cam([5, 6, 7]);
    expect(sameCamera(blendCamera(cam([0, -100, 0]), b, 1), b)).toBe(true);
    expect(sameCamera(cam([0, -100, 0]), b)).toBe(false);
  });
});

it("la cuadrícula crece de 1, 2, 5 en 10", () => {
  const steps = [10, 100, 1000, 10000].map(gridScale).map((s) => (typeof s === "number" ? s : (s as { step: number }).step));
  expect(steps.toSorted((a, b) => a - b)).toEqual(steps);
  for (const s of steps) expect([1, 2, 5]).toContain(+(s / 10 ** Math.floor(Math.log10(s))).toFixed(6));
});

describe("puntería", () => {
  const near = new Mesh(new BoxGeometry(10, 10, 10)), far = new Mesh(new BoxGeometry(10, 10, 10));
  far.position.set(0, 30, 0);
  far.updateMatrixWorld();
  const ray = new Ray(new Vector3(0, -100, 0), new Vector3(0, 1, 0));
  it("da en la primera pieza", () => {
    const h = firstHit([far, near], ray, null)!;
    expect([h.mesh, h.hit.point.y]).toEqual([near, -5]);
    expect(firstHit([near], new Ray(new Vector3(50, -100, 0), new Vector3(0, 1, 0)), null)).toBeNull();
  });
  it("con sección ignora lo cortado y entra en el sólido", () => {
    const inside = firstHit([near, far], ray, new Plane(new Vector3(0, 1, 0), 0))!;
    expect([inside.mesh, inside.hit.point.y]).toEqual([near, 5]);
    expect(firstHit([near, far], ray, new Plane(new Vector3(0, 1, 0), -10))!.mesh).toBe(far);
    expect(firstHit([near], ray, new Plane(new Vector3(0, -1, 0), -20))).toBeNull();
  });
});

describe("selección", () => {
  const old = { parts: ["a", "b"], faces: [{ part: "a", face: "f1" }] };
  it("sustituye, añade, alterna y quita", () => {
    expect(mergeSelection(old, ["c", "c"], [], "set")).toEqual({ parts: ["c"], faces: [] });
    expect(mergeSelection(old, ["b", "c"], [], "add").parts).toEqual(["a", "b", "c"]);
    expect(mergeSelection(old, ["b", "c"], [], "toggle").parts).toEqual(["a", "c"]);
    expect(mergeSelection(old, ["a"], [{ part: "a", face: "f1" }], "remove")).toEqual({ parts: ["b"], faces: [] });
  });
  it("envía de uno en uno y se queda con lo último", async () => {
    const seen: number[] = [];
    const send = latest(async (n: number) => { seen.push(n); await Promise.resolve(); });
    await Promise.all([1, 2, 3, 4].map(send));
    expect(seen).toEqual([1, 4]);
  });
});

it("los dos idiomas tienen las mismas claves", () => expect(Object.keys(en).sort()).toEqual(Object.keys(es).sort()));

describe("mallas en memoria", () => {
  it("la forma vieja no se suelta mientras siga en pantalla", () => {
    const ready = ["vieja", "nueva", "suelta"], doc = { nueva: {} };
    expect(unusedMeshes(ready, doc, [{ geometry: "vieja" }])).toEqual(["suelta"]);
    expect(unusedMeshes(ready, doc, [{ geometry: "nueva" }])).toEqual(["vieja", "suelta"]);
  });
});
