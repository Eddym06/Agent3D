/** Números de una toma ↔ base64. Enteros de 16 bits: unas diez veces menos que escribirlos como texto. */
import type { Vec3 } from "../../core/scene";
import type { Channel, Frames, HandFrame, Side, Take, Track } from "./types";

/** Lo mismo que CHANNELS en store.py. */
export const CHANNELS = { image: [63, 5e-5], world: [63, 1e-5], conf: [1, 1e-3], seen: [5, 1e-3], posture: [17, 0.01], wrist_p: [3, 0.05], wrist_q: [4, 1 / 32767] } as const;

export function encode(rows: readonly (readonly number[])[], scale: number, type: Channel["type"] = "i16"): Channel {
  const size = rows[0]?.length ?? 1, wide = type === "i16" ? 2 : 4, top = type === "i16" ? 32767 : 2 ** 31 - 1;
  const view = new DataView(new ArrayBuffer(rows.length * size * wide));
  let at = 0;
  for (const row of rows) for (const x of row) {
    const v = Math.max(-top, Math.min(top, Math.round((Number.isFinite(x) ? x : 0) / scale)));
    if (wide === 2) view.setInt16(at, v, true); else view.setInt32(at, v, true);
    at += wide;
  }
  const bytes = new Uint8Array(view.buffer);
  let text = "";
  for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return { type, size, scale, data: btoa(text) };
}

export function decode(c: Channel): number[][] {
  const text = atob(c.data), bytes = Uint8Array.from(text, (ch) => ch.charCodeAt(0)), view = new DataView(bytes.buffer), wide = c.type === "i16" ? 2 : 4;
  return Array.from({ length: bytes.length / wide / c.size }, (_, i) => Array.from({ length: c.size }, (_, k) => {
    const at = (i * c.size + k) * wide;
    return (wide === 2 ? view.getInt16(at, true) : view.getInt32(at, true)) * c.scale;
  }));
}

export function encodeFrames(f: Frames): Pick<Take, "t" | "hands"> {
  const hands: Partial<Record<Side, Track>> = {};
  for (const side of Object.keys(f.hands) as Side[]) {
    const rows = f.hands[side]!, put = (name: keyof typeof CHANNELS, get: (h: HandFrame) => readonly number[]) => encode(rows.map(get), CHANNELS[name][1]);
    hands[side] = { conf: put("conf", (h) => [h.conf]), seen: put("seen", (h) => h.seen), posture: put("posture", (h) => h.posture), wrist_p: put("wrist_p", (h) => h.pos), wrist_q: put("wrist_q", (h) => h.quat) };
    if (rows.every((h) => h.image && h.world)) Object.assign(hands[side], { image: put("image", (h) => h.image!), world: put("world", (h) => h.world!) });
  }
  return { t: encode(f.t.map((t) => [t * 1000]), 0.1, "i32"), hands };
}

export function decodeFrames(take: Pick<Take, "t" | "hands">): Frames {
  const hands: Frames["hands"] = {};
  for (const side of Object.keys(take.hands) as Side[]) {
    const k = take.hands[side]!, [conf, seen, posture, p, q] = [k.conf, k.seen, k.posture, k.wrist_p, k.wrist_q].map(decode) as [number[][], number[][], number[][], number[][], number[][]];
    const image = k.image ? decode(k.image) : null, world = k.world ? decode(k.world) : null;
    hands[side] = conf.map((c, i) => {
      const w = q[i]!, n = Math.hypot(...w) || 1;
      return { conf: c[0]!, seen: seen[i]!, posture: posture[i]!, pos: p[i] as Vec3, quat: w.map((x) => x / n) as HandFrame["quat"], ...(image && world ? { image: image[i]!, world: world[i]! } : {}) };
    });
  }
  return { t: decode(take.t).map((x) => x[0]! / 1000), hands };
}
