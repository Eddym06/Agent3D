import { describe, expect, it } from "vitest";
import { cameraAt, decodeScene, handPhase, lanes, LEAVE_S, moving, poseAt, type RawAction, REACH_S, retime, type Scene } from "./frames";
import { messages } from "./messages";

const camera = (x: number) => ({ position: [x, -300, 200], target: [0, 0, 0], up: [0, 0, 1], fov: 35, projection: "perspective" }) as Scene["shots"][number]["camera"];

/** Dos cuerpos, tres fotogramas: uno quieto y otro que avanza y gira 90° alrededor de Z. */
function sample() {
  const h = Math.SQRT1_2, head = { id: "sc_1", fps: 2, times: 3, bodies: ["quieta", "gira"], duration: 1 };
  let text = JSON.stringify(head);
  text += " ".repeat((4 - (new TextEncoder().encode(text).length % 4)) % 4);
  const json = new TextEncoder().encode(text), still = [1, 2, 3, 0, 0, 0, 1];
  const data = new Float32Array([...still, 0, 0, 0, 0, 0, 0, 1, ...still, 10, 0, 0, 0, 0, h, h, ...still, 20, 0, 0, 0, 0, h, h]);
  const out = new Uint8Array(12 + json.length + data.byteLength), view = new DataView(out.buffer);
  out.set(new TextEncoder().encode("A3SC"));
  view.setUint32(4, 1, true);
  view.setUint32(8, json.length, true);
  out.set(json, 12);
  out.set(new Uint8Array(data.buffer), 12 + json.length);
  return out.buffer;
}

describe("fotogramas", () => {
  it("lee el binario e interpola posición y giro", () => {
    const s = decodeScene(sample()), p = poseAt(s, 1, 0.25);
    expect(p.position).toEqual([5, 0, 0]);
    expect(2 * Math.atan2(p.quat![2]!, p.quat![3]!) * (180 / Math.PI)).toBeCloseTo(45, 4);
    expect(poseAt(s, 1, 99).position).toEqual([20, 0, 0]);
    expect(poseAt(s, 0, 0.7).position).toEqual([1, 2, 3]);
    expect([...moving(s)]).toEqual([1]);
  });
  it("rechaza un archivo cortado", () => expect(() => decodeScene(sample().slice(0, -4))).toThrow());
});

describe("cámara", () => {
  const shots = [{ t: 1, camera: camera(0) }, { t: 3, camera: camera(400) }];
  it("se queda en los extremos y pasa por el medio", () => {
    expect(cameraAt(shots, 0, 2)).toEqual(shots[0]!.camera);
    expect(cameraAt(shots, 9, 2)).toEqual(shots[1]!.camera);
    expect(cameraAt(shots, 2, 2)!.position[0]).toBeGreaterThan(50);
  });
  it("con menos movimiento salta de plano en plano", () => expect(cameraAt(shots, 2.9, 2, true)).toEqual(shots[0]!.camera));
  it("en una ventana estrecha se aleja", () => expect(cameraAt(shots, 0, 0.65)!.position[1]).toBeCloseTo(-600));
});

describe("manos", () => {
  const h = { start: 2, end: 4, still: false };
  it("llega antes, sujeta y se va después", () => {
    expect(handPhase(h, 2 - REACH_S - 0.01, 0.15, 0.85)).toBeNull();
    expect(handPhase(h, 2, 0.15, 0.85)).toBeCloseTo(0.15);
    expect(handPhase(h, 4, 0.15, 0.85)).toBeCloseTo(0.85);
    expect(handPhase(h, 4 + LEAVE_S, 0.15, 0.85)).toBeCloseTo(1);
    expect(handPhase(h, 5, 0.15, 0.85)).toBeNull();
  });
  it("si lo sostiene toda la escena, no llega ni se va", () => expect(handPhase({ ...h, still: true }, 0, 0.15, 0.85)).toBe(0.5));
});

describe("línea de tiempo", () => {
  it("junta en una fila lo que no se pisa", () => {
    const rows = lanes([{ start: 3, end: 6 }, { start: 0, end: 2 }, { start: 1, end: 2 }, { start: 3, end: 5 }]);
    expect(rows.map((r) => r.length)).toEqual([2, 2]);
    for (const r of rows) for (let i = 1; i < r.length; i++) expect(r[i]!.start).toBeGreaterThanOrEqual(r[i - 1]!.end);
  });
  it("al cambiar el tramo, los puntos se reparten igual", () => {
    const a = { start: 1, end: 3, keys: [{ t: 1 }, { t: 1.5 }, { t: 3 }] } as RawAction;
    expect(retime(a, 0, 4).keys.map((k) => k.t)).toEqual([0, 1, 4]);
  });
});

it("los textos están en los dos idiomas", () => expect(Object.keys(messages.en).sort()).toEqual(Object.keys(messages.es).sort()));
