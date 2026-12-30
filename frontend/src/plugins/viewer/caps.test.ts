// @vitest-environment node
import { readdirSync, readFileSync } from "node:fs";
import { BoxGeometry, BufferGeometry, Color, CylinderGeometry, Group, Matrix4, Mesh, Plane, PlaneGeometry, Vector2, Vector3 } from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { expect, it } from "vitest";
import { Caps, filling, solids } from "./caps";
import { sharedUniforms } from "./surface";

const LIBRARY = "src/plugins/electronics/library";
async function model(type: string) {
  const raw = readFileSync(`${LIBRARY}/${type}/modelo.glb`), size = raw.readUInt32LE(12), json = JSON.parse(raw.toString("utf8", 20, 20 + size));
  for (const m of json.materials ?? []) for (const k of ["normalTexture", "emissiveTexture", "occlusionTexture"]) delete m[k];
  for (const m of json.materials ?? []) { delete m.pbrMetallicRoughness?.baseColorTexture; delete m.pbrMetallicRoughness?.metallicRoughnessTexture; }
  delete json.textures; delete json.images;
  const text = Buffer.from(JSON.stringify(json)), pad = Buffer.concat([text, Buffer.alloc((4 - (text.length % 4)) % 4, 32)]), head = Buffer.alloc(20), rest = raw.subarray(20 + size);
  head.write("glTF"); head.writeUInt32LE(2, 4); head.writeUInt32LE(20 + pad.length + rest.length, 8); head.writeUInt32LE(pad.length, 12); head.write("JSON", 16);
  const all = Buffer.concat([head, pad, rest]);
  return (await new GLTFLoader().parseAsync(all.buffer.slice(all.byteOffset, all.byteOffset + all.length) as ArrayBuffer, "")).scene;
}

/** Lo que ve un ojo pegado al plano que pasa por `x`, `y` mirando hacia -`axis`: cuántas veces sale de algo menos cuántas entra, y si lo primero que ve es una cara por dentro. */
function inside(p: ArrayLike<number>, axis: number, height: number, x: number, y: number) {
  const u = (axis + 1) % 3, v = (axis + 2) % 3;
  let count = 0, near = Infinity, back = false;
  for (let i = 0; i < p.length; i += 9) {
    const ax = p[i + u]! - x, ay = p[i + v]! - y, bx = p[i + 3 + u]! - x, by = p[i + 3 + v]! - y, cx = p[i + 6 + u]! - x, cy = p[i + 6 + v]! - y;
    const a = bx * cy - by * cx, b = cx * ay - cy * ax, c = ax * by - ay * bx, all = a + b + c;
    if (!all || !((a > 0 && b > 0 && c > 0) || (a < 0 && b < 0 && c < 0))) continue;
    const deep = height - (a * p[i + axis]! + b * p[i + 3 + axis]! + c * p[i + 6 + axis]!) / all;
    if (deep <= 0) continue;
    count += all < 0 ? 1 : -1;
    if (deep < near) { near = deep; back = all < 0; }
  }
  return { count, back };
}
const volume = (p: number[]) => { let v = 0; for (let i = 0; i < p.length; i += 9) v += p[i]! * (p[i + 4]! * p[i + 8]! - p[i + 5]! * p[i + 7]!) + p[i + 1]! * (p[i + 5]! * p[i + 6]! - p[i + 3]! * p[i + 8]!) + p[i + 2]! * (p[i + 3]! * p[i + 7]! - p[i + 4]! * p[i + 6]!); return v / 6; };
const still = new Matrix4();

it("un tubo abierto cuenta como macizo, aunque venga del revés, y una pegatina no rellena nada", () => {
  const tube = new CylinderGeometry(5, 5, 20, 48, 1, true), whole = Math.PI * 25 * 20;
  expect(volume(solids(tube, still)) / whole).toBeCloseTo(1, 1);
  expect(volume(solids(tube, new Matrix4().makeScale(-1, 1, 1))) / whole).toBeCloseTo(1, 1);
  expect(volume(solids(new BoxGeometry(2, 3, 4), still))).toBeCloseTo(24, 6);
  expect(volume(solids(new PlaneGeometry(9, 9), still))).toBeCloseTo(0, 9);
});

it("ningún componente de la biblioteca se ve hueco al cortarlo, tampoco los que se añadan", async () => {
  const hollow: Record<string, number> = {}, STEPS = 9;
  for (const type of readdirSync(LIBRARY)) {
    const scene = await model(type), raw: number[] = [];
    scene.updateMatrixWorld(true);
    scene.traverse((o) => {
      if (!(o instanceof Mesh)) return;
      const g = (o.geometry as BufferGeometry).toNonIndexed().getAttribute("position");
      for (let i = 0; i < g.count; i++) raw.push(...new Vector3().fromBufferAttribute(g, i).applyMatrix4(o.matrixWorld).toArray());
    });
    const full = filling(new BufferGeometry().setAttribute("position", new BoxGeometry(1e-3, 1e-3, 1e-3).getAttribute("position")), scene).getAttribute("position").array;
    const low = [Infinity, Infinity, Infinity], high = [-Infinity, -Infinity, -Infinity];
    raw.forEach((x, i) => { low[i % 3] = Math.min(low[i % 3]!, x); high[i % 3] = Math.max(high[i % 3]!, x); });
    for (const axis of [0, 1, 2]) {
      const at = (k: number, n: number) => low[k]! + (high[k]! - low[k]!) * n, u = (axis + 1) % 3, v = (axis + 2) % 3, height = at(axis, 0.4871);
      for (let i = 0; i < STEPS; i++) for (let j = 0; j < STEPS; j++) {
        const x = at(u, (i + 0.513) / STEPS), y = at(v, (j + 0.4413) / STEPS);
        if (inside(raw, axis, height, x, y).back && inside(full, axis, height, x, y).count <= 0) hollow[type] = (hollow[type] ?? 0) + 1;
      }
    }
  }
  expect(hollow).toEqual({});
}, 60_000);

it("la tapa sigue al plano y a la pieza, y desaparece si el corte no pasa por ella", () => {
  const cut = new Plane(new Vector3(-1, 0, 0), 0), caps = new Caps(sharedUniforms(), cut), group = new Group(), look = new Mesh(new BoxGeometry(4, 4, 4));
  group.position.set(1, 20, 0);
  group.add(look);
  group.updateMatrixWorld(true);
  const list = new Map([["p_1", { group, solid: new BoxGeometry(4, 4, 4), look, color: new Color("#334455"), hatch: new Vector2(1, 1) }]]);
  caps.show(list);
  const [back, , face] = caps.group.children as Mesh[];
  expect(face!.visible).toBe(true);
  expect(new Vector3().setFromMatrixPosition(face!.matrixWorld).toArray()).toEqual([0, 20, 0]);
  expect(back!.matrixWorld.equals(group.matrixWorld)).toBe(true);
  cut.constant = -30;
  caps.show(list);
  expect(face!.visible).toBe(false);
  caps.show(new Map());
  expect(caps.group.children).toHaveLength(0);
});
