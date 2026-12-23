import { Matrix4, Quaternion, Vector3 } from "three";
import { expect, it } from "vitest";
import type { Step } from "../../core/contract.gen";
import { poseAt } from "../steps/path";
import { carried, handAt } from "./motion";
import { boneOf, CHAINS, DIGITS, LIMITS, pad, pose, REST } from "./anatomy";
import { buildHand, solid } from "./form";
import reach from "../../../../backend/agent3d/plugins/hands/reach.json";
import { type Contact, type Grasp, solve, type Style, volume } from "./solve";

type P = [number, number, number];
/** Agarres de muestra: avance hacia −Z, dedos hacia +X e índice hacia +Y. */
export function sample(style: Style, w: number): Grasp {
  const lane = { index: 30, middle: 10, ring: -10, pinky: -28 } as const, contacts: Contact[] = [];
  const add = (digit: string, point: P, normal: P) => contacts.push({ digit: digit as Contact["digit"], point, normal });
  if (style === "grip" || style === "pinch") {
    add("thumb", [-w / 2, style === "grip" ? 24 : 0, 0], [-1, 0, 0]);
    if (style === "pinch") add("index", [w / 2, 0, 0], [1, 0, 0]);
    else for (const [d, y] of Object.entries(lane)) add(d, [w / 2, y, d === "pinky" ? 3 : 0], [1, 0, 0]);
  } else if (style === "twist" || style === "uncap") {
    const k = (Math.asin(Math.min(1, 8 / (w / 2 + 7))) * 180) / Math.PI;
    const at = style === "twist" ? { thumb: 170, index: k, middle: -k } : { thumb: 180, index: 58, middle: 18, ring: -20, pinky: -58 };
    for (const [d, deg] of Object.entries(at)) { const x = Math.cos((deg * Math.PI) / 180), y = Math.sin((deg * Math.PI) / 180); add(d, [(x * w) / 2, (y * w) / 2, 0], [x, y, 0]); }
  } else if (style === "press") add("index", [0, 0, 0], [0, 0, 1]);
  else if (style === "push") for (const [d, y] of Object.entries(lane)) add(d, [d === "pinky" ? -10 : d === "middle" ? 4 : 0, y, 0], [0, 0, 1]);
  else for (const [d, y] of Object.entries(lane)) add(d, [0, y, d === "pinky" ? 4 : 0], [1, 0, 0]);
  return { side: "right", style, point: [0, 0, 0], approach: [0, 0, -1], close: [1, 0, 0], scale: 1, contacts };
}
const CASES: [Style, number[]][] = [["pinch", [2, 20, 45]], ["grip", [4, 30, 72]], ["twist", [6, 30, 60]], ["uncap", [40, 75]], ["press", [0]], ["push", [0]], ["hold", [0]]];

it("las yemas llegan a donde se les pide, sin forzar ninguna articulación", () => {
  for (const [style, widths] of CASES) for (const w of widths) {
    const g = sample(style, w), s = solve(g), bones = pose(s.posture);
    expect(s.error, `${style} ${w}`).toBeLessThan(1.2);
    for (const d of DIGITS) s.posture[d].forEach((v, i) => { expect(v).toBeGreaterThanOrEqual(LIMITS[d][i]![0]); expect(v).toBeLessThanOrEqual(LIMITS[d][i]![1]); });
    for (const c of g.contacts) {
      const t = pad(bones, c.digit), gap = new Vector3(...c.point).sub(t.center.applyMatrix4(s.wrist)).dot(new Vector3(...c.normal));
      expect(-gap, `${style} ${w} ${c.digit} no se mete en la pieza`).toBeGreaterThan(t.radius - 1.6);
    }
  }
});

it("la izquierda es el reflejo de la derecha y la escala no cambia la postura", () => {
  const g = sample("pinch", 20), right = solve(g);
  const mirror = (p: P): P => [-p[0], p[1], p[2]];
  const left = solve({ ...g, side: "left", close: mirror(g.close), contacts: g.contacts.map((c) => ({ ...c, point: mirror(c.point), normal: mirror(c.normal) })) });
  expect(left.posture).toEqual(right.posture);
  expect(left.wrist.determinant()).toBeCloseTo(-right.wrist.determinant(), 6);
  const half = solve({ ...g, scale: 0.5, contacts: g.contacts.map((c) => ({ ...c, point: c.point.map((v) => v / 2) as P })) });
  half.posture.index.forEach((v, i) => expect(v).toBeCloseTo(right.posture.index[i]!, 3));
  expect(new Vector3().setFromMatrixScale(half.wrist).x).toBeCloseTo(0.5, 6);
});

it("el servidor conoce el sitio que ocupa la mano (reach.json)", async () => {
  const now = Object.fromEntries(CASES.map(([s, ws]) => [s, Object.fromEntries(ws.map((w) => [w, volume(sample(s, w))]))]));
  if (process.env.UPDATE_REACH) {
    const { writeFileSync } = await import("node:fs");
    writeFileSync("../backend/agent3d/plugins/hands/reach.json", JSON.stringify(now).replaceAll('},"', '},\n"') + "\n");
    return;
  }
  for (const [s, table] of Object.entries(reach as unknown as typeof now)) for (const [w, rows] of Object.entries(table))
    rows.forEach((row, i) => row.forEach((v, k) => expect(Math.abs(v - now[s]![w]![i]![k]!), `${s} ${w}`).toBeLessThanOrEqual(3)));
});

it("la malla es una superficie cerrada, sin caras sueltas y repartida entre los huesos", () => {
  const g = buildHand(3), index = g.index!.array, edges = new Map<string, number>();
  for (let i = 0; i < index.length; i += 3) for (const [a, b] of [[0, 1], [1, 2], [2, 0]] as const) { const k = `${index[i + a]},${index[i + b]}`; edges.set(k, (edges.get(k) ?? 0) + 1); }
  for (const [k, n] of edges) expect(edges.get(k.split(",").reverse().join())).toBe(n);
  const share = g.getAttribute("skinWeight"), normal = g.getAttribute("normal");
  for (let i = 0; i < share.count; i += 7) {
    expect(share.getX(i) + share.getY(i) + share.getZ(i) + share.getW(i)).toBeCloseTo(1, 5);
    expect(Math.hypot(normal.getX(i), normal.getY(i), normal.getZ(i))).toBeCloseTo(1, 4);
  }
  const bones = pose(REST);
  for (const d of DIGITS) expect(solid(...(new Vector3(0, CHAINS[d].bones[2] / 2, 0).applyMatrix4(bones[boneOf(d, 2)] as Matrix4).toArray() as P))).toBeLessThan(-4);
});

it("la mano llega, acompaña y se va según la fase, y no da vueltas con el tornillo", () => {
  const g = sample("twist", 10), s = solve(g), still = new Matrix4();
  const at = (phase: number, thread: number | null = null, calm = false) => handAt(g, s, { phase, thread, strokes: 3, carry: still, heading: [0, 0, -1], still: calm });
  const place = (m: Matrix4) => new Vector3().setFromMatrixPosition(m);
  expect(at(0).opacity).toBe(0);
  expect(at(1).opacity).toBe(0);
  expect(at(0.5).opacity).toBe(1);
  expect(place(at(0.5).world).distanceTo(place(s.wrist))).toBeLessThan(1e-6);
  expect(at(0.5).posture).toEqual(s.posture);
  expect(place(at(0.02).world).z).toBeGreaterThan(place(s.wrist).z + 40);
  // Al empezar y al acabar la rosca la muñeca está centrada; en medio gira, nunca más de 25°.
  for (const t of [0.001, 0.999]) expect(place(at(0.5, t).world).distanceTo(place(s.wrist))).toBeLessThan(0.5);
  const turned = [...Array(50).keys()].map((i) => place(at(0.5, i / 50).world).setZ(0).angleTo(place(s.wrist).setZ(0)) * 57.3);
  expect(Math.max(...turned)).toBeGreaterThan(15);
  expect(Math.max(...turned)).toBeLessThan(25);
  // Con «reducir movimiento», solo aparece y desaparece.
  for (const u of [0.05, 0.5, 0.95]) expect(place(at(u, 0.3, true).world).distanceTo(place(s.wrist))).toBeLessThan(1e-6);
});

it("sigue a la pieza por su recorrido sin el giro de la rosca", () => {
  const doc = { parts: { a: { geometry: "g", home: { position: [10, 0, 5] as P, quat: [0, 0, 0.6, 0.8] as [number, number, number, number] } } }, geometries: { g: { bbox_min: [-5, -5, 0] as P, bbox_max: [5, 5, 30] as P, center_of_mass: [1, 2, 15] as P } } };
  const step = { id: "s", title: "", parts: ["a"], action: "screw", turns: 4, axis: [0, 0, 1], path: [{ position: [0, 0, 60], quat: [0, 0, 0, 1] }] } as unknown as Step;
  for (const u of [0.1, 0.5, 0.83, 1]) {
    const x = poseAt(doc, step, "a", u), m = carried(x.pose as never, doc.parts.a.home, [1, 2, 15], x.turn, [0, 0, 1], [0, 0, -1]);
    const q = new Quaternion().setFromRotationMatrix(m), moved = new Vector3().setFromMatrixPosition(m);
    expect(Math.abs(q.w)).toBeCloseTo(1, 6);
    expect(Math.hypot(moved.x, moved.y)).toBeLessThan(1e-6);
    expect(moved.z).toBeCloseTo(x.pose.position![2]! - 5, 6);
  }
});
