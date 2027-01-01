import { expect, it } from "vitest";
import { mp4, type Sample } from "./mp4";

/** Recorre las cajas y devuelve su contenido por ruta. */
function read(bytes: Uint8Array, at = 0, end = bytes.length, path = "", out: Record<string, [number, number]> = {}) {
  const v = new DataView(bytes.buffer, bytes.byteOffset);
  while (at < end) {
    const size = v.getUint32(at), type = String.fromCharCode(...bytes.subarray(at + 4, at + 8)), name = path ? `${path}/${type}` : type;
    expect(size).toBeGreaterThanOrEqual(8);
    expect(at + size).toBeLessThanOrEqual(end);
    out[name] = [at + 8, at + size];
    if (["moov", "trak", "mdia", "minf", "stbl"].includes(type)) read(bytes, at + 8, at + size, name, out);
    at += size;
  }
  expect(at).toBe(end);
  return out;
}
const sample = (i: number, time = i): Sample => ({ data: new Uint8Array(10 + i).fill(i + 1), key: i === 0 || i === 3, time: Math.round((time / 30) * 1e6) });

it("deja el índice delante y apunta a los datos", () => {
  const samples = [0, 1, 2, 3, 4].map((i) => sample(i)), out = mp4({ codec: "h264", width: 1280, height: 720, fps: 30, description: new Uint8Array([1, 2, 3]), samples });
  const boxes = read(out), v = new DataView(out.buffer), st = "moov/trak/mdia/minf/stbl";
  expect(Object.keys(boxes).filter((k) => !k.includes("/"))).toEqual(["ftyp", "moov", "mdat"]);
  const first = v.getUint32(boxes[`${st}/stco`]![0] + 8);
  expect(first).toBe(boxes.mdat![0]);
  expect([...out.subarray(first, first + 10)]).toEqual(Array(10).fill(1));
  expect(v.getUint32(boxes[`${st}/stsz`]![0] + 8)).toBe(5);
  expect([0, 1].map((k) => v.getUint32(boxes[`${st}/stss`]![0] + 8 + 4 * k))).toEqual([1, 4]);
  expect(v.getUint32(boxes["moov/mvhd"]![0] + 16)).toBe(167);
  expect(boxes[`${st}/ctts`]).toBeUndefined();
});

it("conserva el orden de ver cuando no es el de salida", () => {
  const out = mp4({ codec: "h264", width: 64, height: 64, fps: 30, description: new Uint8Array([1]), samples: [sample(0, 0), sample(1, 2), sample(2, 1)] });
  const [at] = read(out)["moov/trak/mdia/minf/stbl/ctts"]!, v = new DataView(out.buffer);
  expect(v.getUint32(at + 4)).toBe(3);
  expect([0, 1, 2].map((k) => v.getInt32(at + 12 + 8 * k))).toEqual([0, 1000, -1000]);
});
