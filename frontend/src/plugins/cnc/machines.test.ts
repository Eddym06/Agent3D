/** Las dos fresadoras con sus modelos de verdad: qué herramientas se ven y dónde queda la punta. */
import { readFileSync } from "node:fs";
import { Box3, BoxGeometry, Group, Mesh, type Object3D, Texture, Vector3 } from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { Kit } from "../making/machines";
import { millFit, millScale } from "../making/models";
import { millFor, toolModel } from "./rig";
import type { Shape } from "./state";
import { boxUv, shortest, spareSlots, verticalFor } from "./vertical";

vi.mock("../../core/gltf", () => ({
  loadGltf: async (url: string) => {
    const b = readFileSync(url.includes("vertical") ? "src/plugins/cnc/models/vertical.glb" : "src/plugins/making/models/fresadora.glb");
    const own = new ArrayBuffer(b.length); // El de Node no pasa por el de jsdom
    new Uint8Array(own).set(b);
    // Tampoco descifra imágenes: para contar piezas y medir no hacen falta.
    return new GLTFLoader().register(() => ({ name: "sin-imagenes", loadTexture: async () => new Texture() })).parseAsync(own, "");
  },
}));
beforeAll(() => {
  // jsdom no dibuja: basta con que el lienzo acepte las órdenes.
  const pen: object = new Proxy({}, { get: (_, k) => (k === "createImageData" ? (w: number, h: number) => ({ data: new Uint8ClampedArray(w * h * 4) }) : () => pen), set: () => true });
  HTMLCanvasElement.prototype.getContext = (() => pen) as never;
});

const tool = (number: number, more: Partial<Shape> = {}): Shape => ({ number, type: "flat", diameter: 8, flutes: 3, cut_length: 20, stickout: 40, corner: 0, angle: 0, assumed: [], ...more });
const where = (o: Object3D) => o.getWorldPosition(new Vector3());

describe("centro vertical", () => {
  it("el carrusel solo lleva las herramientas del programa", async () => {
    const drawn: number[] = [], shapes = [tool(1), tool(5)];
    await verticalFor(new Kit(), [100, 50, 20], 5, shapes, [], (_k, t) => { drawn.push(t.number); return new Group(); });
    expect(drawn).toEqual([1, 5]);
  });
  it("los portaherramientas vacíos no pisan un hueco ocupado", () => {
    expect(spareSlots(2)).toEqual([2, 4, 6, 8, 10, 12, 14, 16, 18]);
    expect(Math.min(...spareSlots(7))).toBeGreaterThanOrEqual(7);
    expect(spareSlots(20)).toEqual([]);
  });
  it("el husillo se orienta por el camino corto", () => {
    for (const a of [-6, -3.2, 0.4, 3.3, 47]) {
      expect(Math.abs(shortest(a))).toBeLessThanOrEqual(Math.PI);
      expect(Math.cos(shortest(a) - a)).toBeCloseTo(1);
    }
  });
  it("la chapa oscura recibe coordenadas de textura en milímetros", async () => {
    const mesh = new Mesh(new BoxGeometry(2, 2, 2));
    mesh.geometry.deleteAttribute("uv");
    mesh.scale.setScalar(200);
    boxUv(mesh, 400);
    const uv = mesh.geometry.getAttribute("uv");
    expect(Math.max(...uv.array)).toBeCloseTo(0.5);
    expect(Math.min(...uv.array)).toBeCloseTo(-0.5);
    for (let f = 0; f < 6; f++) expect(new Set([0, 1, 2, 3].map((i) => `${uv.getX(4 * f + i)},${uv.getY(4 * f + i)}`)).size).toBe(4); // Ninguna cara queda aplastada
    const rig = await verticalFor(new Kit(), [100, 50, 20], 5, [tool(1)], [], () => new Group());
    let dark = 0;
    rig.root.traverse((o) => { if (o instanceof Mesh && o.material.name === "shellCharcoal") { dark++; expect(o.geometry.hasAttribute("uv")).toBe(true); expect(o.material.bumpMap).toBeTruthy(); } });
    expect(dark).toBeGreaterThan(5);
  });
});

describe("fresadora pequeña", () => {
  it("la punta está donde dice el programa, también con una herramienta larga y una pieza alta", async () => {
    const stock: [number, number, number] = [80, 60, 90], long = tool(2, { stickout: 160, cut_length: 60 }), kit = new Kit();
    const rig = await millFor(kit, stock, 5, [long]), at = new Vector3(10, -5, rig.bed + stock[2]);
    rig.move(at, 2, 0);
    rig.root.updateMatrixWorld(true);
    const model = rig.root.children.at(-1)!, spindle = rig.root.getObjectByName("spindle")!;
    expect(where(model).distanceTo(at)).toBeLessThan(1e-6);
    expect(where(spindle).z).toBeCloseTo(at.z + long.stickout);
    expect((where(spindle).z - rig.bed) / rig.scale).toBeLessThanOrEqual(160 + 1e-6); // Cabe en el recorrido
  });
  it("con una herramienta normal la máquina no cambia de tamaño", () => { expect(millScale([79, 163, 29.5], 60)).toBe(millFit([79, 163, 29.5], 29.5)); });
});

describe("herramientas", () => {
  it("cada tipo llega de la punta al portaherramientas con su diámetro", () => {
    for (const type of ["flat", "ball", "bull", "face", "drill", "vee", "tap"] as const) {
      const box = new Box3().setFromObject(toolModel(new Kit(), tool(1, { type, diameter: 10, cut_length: 3, corner: 1 })), true);
      expect(box.min.z, type).toBeGreaterThan(-0.3);
      expect(box.min.z, type).toBeLessThan(0.6);
      expect(box.max.z, type).toBeCloseTo(42, 0);
      expect(box.max.x, type).toBeGreaterThan(4.7);
      expect(box.max.x, type).toBeLessThan(5.6);
    }
  });
});
