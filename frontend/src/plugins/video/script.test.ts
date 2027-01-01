import { Box3, Vector3 } from "three";
import { expect, it } from "vitest";
import type { Camera } from "../../core/contract.gen";
import { addMessages } from "../../core/i18n";
import type { Doc } from "../../core/store";
import type { Run } from "../motion/result";
import { halfHeight } from "../viewer/cameras";
import { wrap } from "./captions";
import { messages } from "./messages";
import { boxAt, covering, type Order, script } from "./script";
import { offered } from "./state";

addMessages(messages);
const pose = (x = 0, y = 0, z = 0) => ({ position: [x, y, z], quat: [0, 0, 0, 1] });
const cube = (r: number) => ({ bbox_min: [-r, -r, -r], bbox_max: [r, r, r], center_of_mass: [0, 0, 0] });
/** Una caja de 100 mm con un eje dentro, una tapa encima y una pieza oculta. */
const doc = {
  name: "Prueba", geometries: { g_box: cube(50), g_axle: cube(10), g_lid: { bbox_min: [-50, -50, 0], bbox_max: [50, 50, 8], center_of_mass: [0, 0, 4] } },
  parts: {
    box: { id: "box", name: "Caja", geometry: "g_box", visible: true, pose: pose(), home: pose() },
    axle: { id: "axle", name: "Eje", geometry: "g_axle", visible: true, pose: pose(), home: pose() },
    lid: { id: "lid", name: "Tapa", geometry: "g_lid", visible: true, pose: pose(0, 0, 50), home: pose(0, 0, 50) },
    spare: { id: "spare", name: "Repuesto", geometry: "g_box", visible: false, pose: pose(900), home: pose(900) },
  },
  joints: {}, groups: {},
  steps: [
    { id: "s1", title: "Caja", parts: ["box"], path: [], action: "place", turns: 0, axis: null },
    { id: "s2", title: "Eje", parts: ["axle"], path: [pose(0, 0, 90)], action: "place", turns: 0, axis: null },
    { id: "s3", title: "", parts: ["lid"], path: [pose(0, 0, 60)], action: "place", turns: 0, axis: null },
  ],
} as unknown as Doc;
const order = (kind: Order["scenes"][number]["kind"], more: Partial<Order> = {}): Order => ({ scenes: [{ kind, ...(kind === "run" ? { run: "r" } : {}) }], title: "Prueba", subtitle: "", captions: true, speed: 1, run_speed: null, see_through: null, hide: [], width: 1280, height: 720, document: "d", ...more });
/** El eje da media vuelta y la caja no se mueve. */
const spin = { id: "r", title: "Gira", parts: ["box", "axle"], channels: [{ joint: "j", key: "velocity", unit: "deg/s" }], times: new Float32Array([0, 1, 2]),
  poses: new Float32Array([0, 90, 180].flatMap((a) => [0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, Math.sin((a * Math.PI) / 360), Math.cos((a * Math.PI) / 360)])),
  series: new Float32Array([0, 600, 600]), summary: { draft: true, joints: [{ id: "j", name: "Eje", type: "hinge", unit: "deg" }] } } as unknown as Run;
const shot = (kind: Parameters<typeof order>[0], more?: Partial<Order>) => script(doc, order(kind, more), new Map([["r", spin]]))[0]!;

/** Si toda la caja cae dentro de la imagen de esa cámara. */
function inside(box: Box3, cam: Camera, aspect: number) {
  const eye = new Vector3(...(cam.position as [number, number, number])), front = new Vector3(...(cam.target as [number, number, number])).sub(eye).normalize(), right = front.clone().cross(new Vector3(0, 0, 1)).normalize(), up = right.clone().cross(front), tan = halfHeight(cam.fov!, aspect);
  return Array.from({ length: 8 }, (_, i) => new Vector3(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z).sub(eye))
    .every((v) => { const d = v.dot(front); return d > 0 && Math.abs(v.dot(up)) <= d * tan && Math.abs(v.dot(right)) <= d * tan * aspect; });
}
const whole = () => ["box", "axle", "lid"].reduce((b, id) => b.union(boxAt(doc, id, doc.parts[id]!.home)), new Box3());

it.each([["wide", 1280, 720], ["tall", 720, 1280], ["square", 1080, 1080]])("el conjunto cabe entero en todo momento (%s)", (_, width, height) => {
  for (const kind of ["tour", "explode", "build", "cut", "run"] as const) {
    const s = shot(kind, { width, height });
    for (let k = 0; k <= 20; k++) expect(inside(whole(), s.at((s.seconds * k) / 20).camera, width / height), `${kind} ${k}`).toBe(true);
  }
});

it("el mismo instante da el mismo fotograma, aunque se pida salteado", () => {
  const a = shot("build"), b = shot("build");
  b.at(3); b.at(0.1);
  expect(JSON.stringify(a.at(1.7))).toBe(JSON.stringify(b.at(1.7)));
});

it("en el montaje cada pieza aparece en su paso, y se ve a través de lo que la encierra", () => {
  const s = shot("build"), first = s.at(0.3), second = s.at(2), end = s.at(s.seconds - 0.1);
  expect([...first.veil]).toEqual([["axle", "hidden"], ["lid", "hidden"]]);
  expect(second.veil.get("box")).toBe("ghost");
  expect(second.veil.has("axle")).toBe(false);
  expect(second.caption).toMatchObject({ type: "step", index: 2, count: 3, title: "Eje" });
  expect(end.veil.size).toBe(0);
  expect(end.poses.get("lid")!.position).toEqual([0, 0, 50]);
  expect(end.caption).toMatchObject({ title: "Tapa" });
  expect(shot("build", { see_through: [] }).at(2).veil.has("box")).toBe(false);
});

it("la velocidad acorta el video, y los rótulos se pueden quitar", () => {
  expect(shot("tour", { speed: 2 }).seconds).toBe(shot("tour").seconds / 2);
  expect(shot("tour").at(2).caption).toMatchObject({ title: "Prueba", line: "3 piezas" });
  expect(shot("tour", { captions: false }).at(2).caption).toBeNull();
});

it("el corte entra desde el borde hasta el medio y mira a la cámara", () => {
  const s = shot("cut"), from = s.at(0).section!, to = s.at(s.seconds).section!;
  expect(from.offset).toBeGreaterThanOrEqual(50);
  expect(to.offset).toBeCloseTo(0, 5);
  const cam = s.at(3).camera, look = new Vector3(...(cam.position as [number, number, number])).sub(new Vector3(...(cam.target as [number, number, number])));
  expect(look.dot(new Vector3(...to.normal))).toBeGreaterThan(0);
});

it("el despiece abre del todo y termina cerrado", () => {
  const s = shot("explode"), open = Array.from({ length: 40 }, (_, k) => s.at((s.seconds * k) / 40).explode);
  expect(Math.max(...open)).toBe(1);
  expect([open[0], s.at(s.seconds).explode]).toEqual([0, 0]);
});

it("una simulación dice siempre que lo es, a qué ritmo va y si es un borrador", () => {
  const s = shot("run"), at = s.at(s.seconds * 0.8);
  expect(at.caption).toMatchObject({ title: "Gira", line: "Simulación · 2,5 veces más lento · borrador", rows: [{ name: "Eje", value: "100 vueltas/min" }] });
  expect(at.veil.get("box")).toBe("ghost");
  expect(shot("run", { captions: false }).at(2).caption).toMatchObject({ title: "Simulación", rows: [] });
  expect(shot("run", { run_speed: 1 }).seconds).toBeCloseTo(2.8);
  expect(shot("run", { hide: ["box"] }).at(2).veil.get("box")).toBe("hidden");
});

it("encierra solo lo que cabe entero dentro", () => {
  const boxes = new Map(["box", "axle", "lid"].map((id) => [id, boxAt(doc, id, doc.parts[id]!.home)]));
  expect(covering(boxes, boxes.keys(), ["axle"])).toEqual(["box"]);
  expect(covering(boxes, boxes.keys(), ["lid"])).toEqual([]);
});

it("ofrece solo lo que el proyecto tiene", () => {
  const ready = (d: Doc, runs: { stale: boolean }[]) => offered({ document: d }, runs).filter((x) => x.ready).map((x) => x.kind);
  expect(ready(doc, [{ stale: true }])).toEqual(["tour", "explode", "build", "cut"]);
  expect(ready({ ...doc, steps: [], parts: { box: doc.parts.box } } as unknown as Doc, [{ stale: false }])).toEqual(["tour", "cut", "run"]);
});

it("parte los rótulos largos y corta lo que no cabe", () => {
  const wide = (s: string) => s.length;
  expect(wrap(wide, "uno dos tres", 7, 2)).toEqual(["uno dos", "tres"]);
  expect(wrap(wide, "uno dos tres cuatro", 7, 2)).toEqual(["uno dos", "tres…"]);
  expect(wrap(wide, "larguísimo", 5, 1)).toEqual(["larg…"]);
});
