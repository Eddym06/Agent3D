import { Matrix4, Quaternion, Vector3 } from "three";
import { describe, expect, it } from "vitest";
import catalog from "../../../../backend/agent3d/plugins/gestures/tools.json";
import { DIGITS, FINGERS, LIMITS, type Posture, REST } from "../hands/anatomy";
import { decode, decodeFrames, encode, encodeFrames } from "./codec";
import { OneEuro, smoothBoth } from "./filter";
import { HOLDS, OPEN, seatWith, wrap } from "./grip";
import { fitPalm, locate, pointsOf, solveHand, unflat, visibility } from "./landmarks";
import { perform, prepare, repeatsFor, type Target } from "./play";
import { accumulate, measure, proposeLabel, proposePhases, signals, strokes, unwrap } from "./signals";
import { at, screwTake, SETUP, TRUTH } from "./synth";
import { buildTool } from "./tools";
import { bake, START } from "./track";
import type { Tool } from "./types";

const TOOLS = catalog.tools as unknown as Tool[], tool = (id: string) => TOOLS.find((x) => x.id === id)!;
let seed = 7;
const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
const between = (a: number, b: number) => a + (b - a) * rnd();
const turn = () => new Quaternion(between(-1, 1), between(-1, 1), between(-1, 1), between(-1, 1)).normalize();
/** Posturas al azar dentro de lo que dobla una mano de verdad. */
const posture = (): Posture => Object.fromEntries(DIGITS.map((d) => [d, LIMITS[d].map(([lo, hi], i) => (d === "thumb" ? between(lo * 0.6, hi * 0.6) : i === 0 ? between(lo * 0.7, hi * 0.7) : between(Math.max(lo, 0), Math.min(hi, 78))))])) as unknown as Posture;
const MIRROR = new Matrix4().makeScale(-1, 1, 1);

describe("de los puntos a la mano", () => {
  it("recupera los ángulos de una mano conocida, en cualquier orientación y tamaño", () => {
    let worst = 0, thumb = 0;
    for (let i = 0; i < 200; i++) {
      const p = posture(), q = turn(), size = between(0.8, 1.2), world = at(new Vector3(between(-200, 200), between(-200, 200), -500), q, size), left = i % 2 === 1;
      const points = pointsOf(p, left ? world.clone().multiply(MIRROR) : world), s = solveHand(points, left ? "left" : "right");
      expect(s.quat.angleTo(q) * 57.3).toBeLessThan(0.1);
      expect(s.scale).toBeCloseTo(size, 4);
      for (const f of FINGERS) p[f].forEach((v, k) => { worst = Math.max(worst, Math.abs(v - s.posture[f][k]!)); });
      // En el pulgar hay varias combinaciones de giros para la misma forma: cuenta dónde queda la yema.
      const back = pointsOf(s.posture, new Matrix4()), true_ = pointsOf(p, new Matrix4());
      thumb = Math.max(thumb, back[4]!.distanceTo(true_[4]!));
    }
    expect(worst).toBeLessThan(0.5); // grados
    expect(thumb).toBeLessThan(6); // mm
  });

  it("nunca pasa de los topes humanos, ni con puntos imposibles", () => {
    for (let i = 0; i < 60; i++) {
      const s = solveHand(Array.from({ length: 21 }, () => new Vector3(between(-90, 90), between(-90, 90), between(-90, 90))), "right");
      for (const d of DIGITS) s.posture[d].forEach((v, k) => { expect(v).toBeGreaterThanOrEqual(LIMITS[d][k]![0]); expect(v).toBeLessThanOrEqual(LIMITS[d][k]![1]); });
    }
  });

  it("con ruido de 2 mm el error medio de los dedos se queda por debajo de 6°", () => {
    let sum = 0, n = 0;
    for (let i = 0; i < 150; i++) {
      const p = posture(), s = solveHand(pointsOf(p, at(new Vector3(), turn())).map((v) => v.add(new Vector3(between(-2, 2), between(-2, 2), between(-2, 2)))), "right");
      for (const f of FINGERS) for (const k of [1, 2]) { sum += Math.abs(p[f][k]! - s.posture[f][k]!); n++; }
    }
    expect(sum / n).toBeLessThan(6);
  });

  it("sitúa la mano delante de la cámara a partir de la imagen y su tamaño", () => {
    const q = turn(), where = new Vector3(60, -40, -520), rel = pointsOf(REST, at(new Vector3(), q)), aspect = 4 / 3, k = 2 * Math.tan(Math.PI / 6);
    const image = rel.flatMap((p) => { const v = p.clone().add(where); return [0.5 + v.x / -v.z / k, 0.5 - (v.y / -v.z / k) * aspect, 0]; });
    expect(locate(rel, image, 60, aspect).distanceTo(where)).toBeLessThan(0.01);
  });

  it("marca los dedos que tapa la palma en vez de darlos por vistos", () => {
    const fist: Posture = { ...REST, index: [0, 85, 100], middle: [0, 85, 100], ring: [0, 85, 100], pinky: [0, 85, 100] };
    const back = visibility(pointsOf(fist, new Matrix4())), open = visibility(pointsOf({ ...REST, index: [9, 5, 5], middle: [1, 5, 5], ring: [-8, 5, 5], pinky: [-18, 5, 5] }, new Matrix4()));
    expect(Math.max(...back.slice(1))).toBeLessThan(0.5); // Se ve el dorso: las yemas quedan detrás.
    expect(Math.min(...open)).toBe(1);
  });

  it("la palma aguanta un nudillo mal visto", () => {
    const q = turn(), p = pointsOf(REST, at(new Vector3(), q));
    p[13]!.add(new Vector3(4, -3, 5));
    expect(fitPalm(p, "right").quat.angleTo(q) * 57.3).toBeLessThan(4);
  });
});

describe("filtro", () => {
  it("quita el temblor en reposo y sigue un movimiento rápido", () => {
    const f = new OneEuro(1.2, 0.02), out: number[] = [];
    for (let i = 0; i < 120; i++) out.push(f.push([between(-1, 1)], i / 30)[0]!);
    const rms = Math.sqrt(out.slice(30).reduce((s, x) => s + x * x, 0) / 90);
    expect(rms).toBeLessThan(0.3); // El ruido de entrada tiene 0,58
    const g = new OneEuro(1.2, 0.02);
    let x = 0;
    for (let i = 0; i < 30; i++) x = g.push([i * 15], 10 + i / 30)[0]!; // 450 mm/s
    expect(29 * 15 - x).toBeLessThan(12); // Menos de 27 ms de retraso
  });
  it("tras un hueco empieza de cero", () => {
    const f = new OneEuro(1, 0);
    f.push([0], 0); f.push([0], 0.03);
    expect(f.push([100], 2)[0]).toBe(100);
  });
  it("a toma pasada no retrasa", () => {
    const t = Array.from({ length: 91 }, (_, i) => i / 30), s = smoothBoth(t.map((x) => [100 * Math.sin(2 * x)]), t, 2, 0.02);
    t.slice(10, 80).forEach((x, i) => expect(Math.abs(s[i + 10]![0]! - 100 * Math.sin(2 * x))).toBeLessThan(6));
  });
});

describe("giro, vaivenes y fases", () => {
  it("acumula lo que avanza y no resta lo que vuelve", () => {
    const saw = [0, 20, 40, 60, 30, 0, 20, 40, 60, 30, 0, 30, 60];
    expect(accumulate(saw).at(-1)).toBe(180);
    expect(accumulate([0, 1, -1, 1, 0, 1]).at(-1)).toBe(0);
    expect(strokes(saw, 0, saw.length - 1).map((s) => s.deg)).toEqual([60, 60, 60]);
    expect(unwrap([170, -170, -150, 170, 150])).toEqual([170, 190, 210, 170, 150]);
  });

  const driver = tool("screwdriver_phillips"), axis = new Vector3(0.72, -0.62, 0.3).normalize(), take = screwTake();
  it("encuentra los cinco vaivenes y las fases de una toma conocida", () => {
    const s = signals(take, "right", axis), p = proposePhases(s, [0, TRUTH.end], driver), m = measure(s, p, take.hands.right!, 40);
    expect(m.cycles).toBe(TRUTH.strokes);
    expect(Math.abs(m.drive_deg - TRUTH.deg)).toBeLessThan(5);
    expect(Math.abs(m.twist_deg - TRUTH.strokes * TRUTH.deg)).toBeLessThan(15);
    expect(Math.abs(m.cycle_s - 0.6)).toBeLessThan(0.05);
    for (const k of ["grasp", "act", "release", "back"] as const) expect(Math.abs(p[k] - TRUTH[k]), k).toBeLessThan(0.25);
    expect(p.confidence).toBeGreaterThan(0.6);
    expect(proposeLabel(s, p, driver)?.label).toBe("screw");
    expect(proposeLabel(s, p, tool("combination_wrench"))?.label).toBe("tighten");
  });
  it("sin herramienta encuentra el eje por el propio movimiento", () => {
    const s = signals(take, "right");
    expect(Math.abs(s.driven.at(-1)! - TRUTH.strokes * TRUTH.deg)).toBeLessThan(40);
  });
  it("sin movimiento claro lo dice con poca confianza y no inventa etiqueta", () => {
    const still = { t: take.t, hands: { right: take.hands.right!.map((h) => ({ ...h, pos: [0, 0, 0] as [number, number, number], quat: [0, 0, 0, 1] as [number, number, number, number] })) } }, s = signals(still, "right", axis), p = proposePhases(s, [0, TRUTH.end], driver);
    expect(p.confidence).toBeLessThan(0.6);
    expect(p.act).toBeLessThan(p.release);
    expect(strokes(s.twist, 0, s.t.length - 1)).toEqual([]);
  });
});

describe("formato", () => {
  it("ida y vuelta dentro de la precisión guardada", () => {
    const f = screwTake(), g = decodeFrames(JSON.parse(JSON.stringify(encodeFrames(f))));
    f.hands.right!.forEach((h, i) => {
      const o = g.hands.right![i]!;
      expect(Math.abs(g.t[i]! - f.t[i]!)).toBeLessThan(1e-4);
      h.pos.forEach((v, k) => expect(Math.abs(v - o.pos[k]!)).toBeLessThan(0.03));
      h.posture.forEach((v, k) => expect(Math.abs(v - o.posture[k]!)).toBeLessThan(0.006));
      expect(new Quaternion(...h.quat).angleTo(new Quaternion(...o.quat)) * 57.3).toBeLessThan(0.02);
    });
    const c = encode([[1.5, -2], [3e9, Number.NaN]], 0.5);
    expect(decode(c)).toEqual([[1.5, -2], [32767 * 0.5, 0]]);
  });
});

describe("herramientas", () => {
  it.each(TOOLS.filter((x) => x.id !== "none"))("$id: punta en el origen, mango donde dice el catálogo y largo real", (spec) => {
    const m = buildTool(spec)!, box = { lo: new Vector3(Infinity, Infinity, Infinity), hi: new Vector3(-Infinity, -Infinity, -Infinity) }, v = new Vector3();
    let count = 0;
    m.group.traverse((o) => { const g = (o as unknown as { geometry?: { getAttribute(n: string): { count: number } } }).geometry; if (g) count += g.getAttribute("position").count / 3; });
    m.group.updateMatrixWorld(true);
    m.group.traverse((o) => { const g = (o as any).geometry; if (!g) return; const p = g.getAttribute("position"); for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i).applyMatrix4(o.matrixWorld); expect(Number.isFinite(v.x + v.y + v.z)).toBe(true); box.lo.min(v); box.hi.max(v); } });
    expect(count).toBeGreaterThan(100);
    expect(count).toBeLessThan(45000);
    // La punta toca el origen (los vasos y las bocas lo abrazan).
    expect(Math.abs(box.lo.z)).toBeLessThan(7);
    expect(box.lo.x).toBeLessThan(0.5); expect(box.hi.x).toBeGreaterThan(-0.5);
    for (const end of [m.handle!.from, m.handle!.to]) end.forEach((x, k) => expect(x).toBeGreaterThanOrEqual(box.lo.getComponent(k) - 3));
    m.handle!.from.forEach((x, k) => { expect(Math.abs(x - spec.handle!.from[k]!), "from").toBeLessThan(1.5); expect(Math.abs(m.handle!.to[k]! - spec.handle!.to[k]!), "to").toBeLessThan(1.5); });
    // El cable del soldador no cuenta como largo.
    const long = Math.max(box.hi.y - (spec.handle!.to[1] > 30 ? 0 : box.lo.y), box.hi.z);
    if (spec.id !== "soldering_iron" && spec.id !== "caliper") expect(Math.abs(long - spec.length_mm)).toBeLessThan(spec.length_mm * 0.08);
    for (const size of spec.sizes) { const x = buildTool(spec, size); expect(x, size).not.toBeNull(); x!.dispose(); }
    m.dispose();
  });

  it("los dedos llegan al mango sin meterse en él, con las dos manos", () => {
    for (const spec of TOOLS) {
      if (spec.grip === "none") continue;
      const g = seatWith(spec.grip, spec.handle!, spec.motion, OPEN[spec.grip], 1, { position: [0, 0, 0], rotation: [0, 0, 0] }, "right"), w = wrap(OPEN[spec.grip], spec.handle!, g, 1, HOLDS[spec.grip]);
      expect(g.determinant()).toBeCloseTo(1, 6);
      expect(w.miss.thumb, spec.id).toBeLessThan(1);
      expect(Math.min(w.miss.index!, w.miss.middle!), spec.id).toBeLessThan(5);
      for (const d of DIGITS) w.posture[d].forEach((v, k) => { expect(v).toBeGreaterThanOrEqual(LIMITS[d][k]![0] - 1e-6); expect(v).toBeLessThanOrEqual(LIMITS[d][k]![1] + 1e-6); });
      expect(seatWith(spec.grip, spec.handle!, spec.motion, OPEN[spec.grip], 1, { position: [3, 0, 0], rotation: [0, 20, 0] }, "left").determinant()).toBeCloseTo(1, 6);
    }
  });
});

describe("del gesto al paso de armado", () => {
  const g = { hand: "right" as const, fit: { position: [0, 0, 0] as [number, number, number], rotation: [0, 0, 0] as [number, number, number] }, setup: SETUP, direction: "cw" as const };
  const phases = { grasp: TRUTH.grasp, act: TRUTH.act, release: TRUTH.release, back: TRUTH.back, source: "human" as const, confidence: 1 }, trim: [number, number] = [0, TRUTH.end];
  /** Lo que haría una persona con esa herramienta: girar alrededor de su eje, con la punta quieta. */
  const takeOf = (spec: Tool, fps = 30) => { const s = seatWith(spec.grip, spec.handle!, spec.motion, OPEN.driver, 1, g.fit, "right"); return screwTake(fps, new Vector3(0, 0, 1).transformDirection(s), new Vector3().setFromMatrixPosition(s)); };
  const targets: Target[] = [{ point: [30, -12, 40], axis: [0, 0, 1], side: [1, 0, 0] }, { point: [-80, 5, 9], axis: [0.6, 0, 0.8], side: [0, -1, 0] }, { point: [0, 0, 0], axis: [0, 0, -1], side: [0, 1, 0] }];
  const moment = (phase: number, more = {}) => ({ phase, turns: 6, seconds: 6, spun: -200, carry: new Matrix4(), scale: 1, ...more });

  it.each(["screwdriver_phillips", "hex_key", "ratchet", "combination_wrench", "drill"])("%s: la punta no se separa del tornillo y el eje va con el del paso", (id) => {
    const spec = tool(id), m = prepare(g, { phases, trim }, takeOf(spec), spec, spec.handle);
    let far = 0, lean = 0, lifted = 0;
    for (const target of targets) for (const scale of [1, 0.4]) for (let u = 0.42; u <= 0.9; u += 0.004) {
      const s = perform(m, target, moment(u, { scale })), tip = new Vector3().setFromMatrixPosition(s.tool!.world).sub(new Vector3(...target.point)), axis = new Vector3(...target.axis);
      const up = tip.dot(axis);
      far = Math.max(far, tip.clone().addScaledVector(axis, -up).length());
      lifted = Math.max(lifted, up / scale);
      expect(up).toBeGreaterThan(-1e-6); // Nunca dentro de la pieza
      lean = Math.max(lean, new Vector3(0, 0, 1).transformDirection(s.tool!.world).angleTo(axis) * 57.3);
      expect(s.hands[0]!.opacity).toBe(1);
    }
    expect(far).toBeLessThan(0.05); // mm
    expect(lifted).toBeLessThan(spec.motion === "swing" ? 9.5 : 0.05); // Solo la llave fija y la Allen salen para volver
    expect(lean).toBeLessThan(8);
  });

  it("la mano va pegada a la herramienta todo el rato", () => {
    const spec = tool("ratchet"), m = prepare(g, { phases, trim }, takeOf(spec), spec, spec.handle), rel: Matrix4[] = [];
    for (const u of [0.05, 0.3, 0.5, 0.7, 0.97]) { const s = perform(m, targets[1]!, moment(u)); rel.push(s.hands[0]!.world.clone().invert().multiply(s.tool!.world)); }
    for (const r of rel) r.elements.forEach((v, i) => expect(Math.abs(v - rel[0]!.elements[i]!)).toBeLessThan(1e-6));
  });

  it("repite la fase central según las vueltas y sin saltos", () => {
    const spec = tool("hex_key"), m = prepare(g, { phases, trim }, takeOf(spec, 60), spec, spec.handle);
    expect(Math.abs(m.drive - TRUTH.deg)).toBeLessThan(5);
    expect(repeatsFor(m, 6, 60)).toEqual({ shown: Math.round((6 * 360) / m.drive), real: Math.round((6 * 360) / m.drive) });
    expect(repeatsFor(m, 6, 2).shown).toBeLessThan(5); // En dos segundos no caben treinta: se enseñan menos y se dice.
    expect(repeatsFor(m, 6, 2, 7).shown).toBe(7);
    let before: Vector3 | null = null, jump = 0;
    for (let u = 0; u <= 1; u += 0.0005) { const p = new Vector3().setFromMatrixPosition(perform(m, targets[0]!, moment(u, { turns: 1, seconds: 4 })).hands[0]!.world); if (before) jump = Math.max(jump, p.distanceTo(before)); before = p; }
    expect(jump).toBeLessThan(4); // mm entre dos instantes separados 2 ms
  });

  it("con reducir movimiento aparece y desaparece sin viajar", () => {
    const spec = tool("hex_key"), m = prepare(g, { phases, trim }, takeOf(spec), spec, spec.handle), where = [0.1, 0.5, 0.9].map((u) => new Vector3().setFromMatrixPosition(perform(m, targets[0]!, moment(u, { still: true })).hands[0]!.world));
    expect(where[0]!.distanceTo(where[1]!)).toBeLessThan(1e-6);
    expect(where[2]!.distanceTo(where[1]!)).toBeLessThan(1e-6);
  });

  it("la zurda es el reflejo: misma punta y agarre rígido", () => {
    const f = screwTake(), left = { t: f.t, hands: { left: f.hands.right!.map((h) => ({ ...h, pos: [-h.pos[0], h.pos[1], h.pos[2]] as [number, number, number], quat: [h.quat[0], -h.quat[1], -h.quat[2], h.quat[3]] as [number, number, number, number] })) } };
    const spec = tool("screwdriver_torx"), m = prepare({ ...g, hand: "left", direction: "ccw" }, { phases, trim }, left, spec, spec.handle), s = perform(m, targets[0]!, moment(0.6));
    expect(new Vector3().setFromMatrixPosition(s.tool!.world).distanceTo(new Vector3(...targets[0]!.point))).toBeLessThan(0.05);
    expect(s.hands[0]!.world.determinant()).toBeLessThan(0);
    expect(Math.abs(m.drive - TRUTH.deg)).toBeLessThan(5);
  });
});

describe("la toma entera", () => {
  it("de puntos proyectados en una cámara salen los mismos ángulos y vaivenes", () => {
    const axis = new Vector3(0.72, -0.62, 0.3).normalize(), truth = screwTake(30, axis), tan = Math.tan(Math.PI / 6), aspect = 640 / 480;
    // Dorso hacia la cámara y algo de lado, a medio metro.
    const work = new Quaternion().setFromAxisAngle(new Vector3(1, 0, 0), -0.55).multiply(new Quaternion().setFromAxisAngle(new Vector3(0, 0, 1), 0.35));
    const raw = truth.t.map((t, i) => {
      const h = truth.hands.right![i]!, q = work.clone().multiply(new Quaternion(...h.quat)), pos = new Vector3(...h.pos).applyQuaternion(work).add(new Vector3(0, -70, -470));
      const points = pointsOf(unflat(h.posture), at(pos, q));
      const image = points.flatMap((p) => [0.5 + p.x / -p.z / (2 * tan), 0.5 - (p.y / -p.z) * aspect / (2 * tan), 0]);
      const world = points.flatMap((p) => [p.x / 1000, -p.y / 1000, -p.z / 1000]);
      return { t, hands: [{ side: "right" as const, score: 0.95, image, world }] };
    });
    const out = bake(raw, { ...START, width: 640, height: 480 }, "right")!, rows = out.hands.right!;
    const error = rows.flatMap((h, i) => [1, 2].map((j) => Math.abs(unflat(h.posture).index[j]! - unflat(truth.hands.right![i]!.posture).index[j]!)));
    expect(error.reduce((a, b) => a + b, 0) / error.length).toBeLessThan(6);
    const s = signals(out, "right", axis, "cw"), found = strokes(s.twist, 0, rows.length - 1);
    expect(found.length).toBe(TRUTH.strokes);
    for (const one of found) expect(Math.abs(one.deg - TRUTH.deg)).toBeLessThan(15);
  });
  it("sin la mano que trabaja casi no hay toma", () => {
    expect(bake(Array.from({ length: 30 }, (_, i) => ({ t: i / 30, hands: [] })), { ...START, width: 640, height: 480 }, "right")).toBeNull();
  });
});
