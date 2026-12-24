import { BoxGeometry, Mesh, SphereGeometry, Vector3 } from "three";
import { describe, expect, it } from "vitest";
import { LIMITS } from "../../hands/anatomy";
import { graspAt } from "./grasp";
import { frameOf } from "./show";
import type { DemoData } from "./types";

const look = new Vector3(-0.28, 0.9, -0.36).normalize(), up = new Vector3(0, 0, 1);
const at = (m: Mesh, x: number, y: number, z: number) => { m.position.set(x, y, z); m.updateMatrixWorld(true); return m; };

describe("agarre sobre la geometría", () => {
  it("coge un taco, una bola y una pieza demasiado grande con el brazo por el lado de quien mira", () => {
    const cases: [string, Mesh, Vector3][] = [
      ["taco", at(new Mesh(new BoxGeometry(62, 30, 30)), 0, 0, 15), new Vector3(0, 0, 30)],
      ["bola", at(new Mesh(new SphereGeometry(11, 24, 16)), 0, 0, 11), new Vector3(0, 0, 22)],
      ["llave", at(new Mesh(new BoxGeometry(209, 14, 13)), 0, 0, 6.5), new Vector3(20, 0, 13)],
      ["bloque", at(new Mesh(new BoxGeometry(300, 300, 200)), 0, 0, 100), new Vector3(0, 0, 200)],
    ];
    for (const [name, mesh, point] of cases) {
      const hold = graspAt(mesh, [], point, up, look, 0);
      expect(hold, name).not.toBeNull();
      const elbow = new Vector3(0, -220, 0).applyMatrix4(hold!.wrist), wrist = new Vector3().setFromMatrixPosition(hold!.wrist);
      expect(elbow.z, `${name}: el codo no atraviesa la mesa`).toBeGreaterThan(20);
      expect(elbow.x, `${name}: el brazo no cruza la imagen`).toBeGreaterThan(-60);
      expect(wrist.distanceTo(point), name).toBeLessThan(200);
      for (const [d, bounds] of Object.entries(LIMITS)) bounds.forEach(([lo, hi], i) => {
        const v = (hold!.posture as unknown as Record<string, number[]>)[d]![i]!;
        expect(v).toBeGreaterThanOrEqual(lo - 1e-6); expect(v).toBeLessThanOrEqual(hi + 1e-6);
      });
    }
  });

  it("no mete la mano en lo que hay al lado", () => {
    const work = at(new Mesh(new BoxGeometry(26, 46, 38)), 0, 0, 40), jaws = [at(new Mesh(new BoxGeometry(30, 90, 50)), -28.5, 0, 25), at(new Mesh(new BoxGeometry(30, 90, 50)), 28.5, 0, 25)];
    const hold = graspAt(work, jaws, new Vector3(0, 0, 59), up, look, 0)!;
    const palm = new Vector3(0, 60, 0).applyMatrix4(hold.wrist);
    expect(palm.z).toBeGreaterThan(60);
  });
});

it("la cámara de salida mira al conjunto desde delante y por encima", async () => {
  const { Box3 } = await import("three"), d = { camera: null, table_z: 0, center: [0, 0], bench: [1900, 800] } as unknown as DemoData;
  const c = frameOf(d, new Box3(new Vector3(-80, -45, 0), new Vector3(80, 45, 60)));
  expect(c.position[1]).toBeLessThan(-250);
  expect(c.position[2]).toBeGreaterThan(100);
});

it("el registro de lugares tiene el taller y responde a un lugar desconocido con un error claro", async () => {
  const { PLACES, buildPlace, placeIds } = await import("./places");
  expect(placeIds()).toContain("workshop");
  expect(PLACES.workshop).toBeTypeOf("function");
  await expect(buildPlace("nada" as never, {} as DemoData, {} as never, false)).rejects.toThrow(/desconocido/);
});
