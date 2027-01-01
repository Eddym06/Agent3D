/** Escribe un MP4 de una sola pista de video, con el índice delante para que empiece a verse antes de bajar entero. Sin sonido. */
export interface Sample { data: Uint8Array; key: boolean; /** Microsegundos. */ time: number }
export interface Track { codec: "h264" | "vp9"; width: number; height: number; fps: number; /** La caja avcC que da el codificador. */ description?: Uint8Array; /** Cómo codificó los colores. Sin esto, algún reproductor los lava. */ color?: VideoColorSpaceInit; samples: Sample[] }

type Bytes = Uint8Array | number[];
const u16 = (n: number) => [(n >>> 8) & 255, n & 255], u32 = (n: number) => [(n >>> 24) & 255, (n >>> 16) & 255, (n >>> 8) & 255, n & 255];
const ascii = (s: string) => [...s].map((c) => c.charCodeAt(0));
function join(parts: Bytes[]): Uint8Array {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of parts) { out.set(p, at); at += p.length; }
  return out;
}
const box = (type: string, ...parts: Bytes[]) => { const body = join(parts); return join([u32(body.length + 8), ascii(type), body]); };
const full = (type: string, version: number, flags: number, ...parts: Bytes[]) => box(type, [version, ...u32(flags).slice(1)], ...parts);
const MATRIX = [0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000].flatMap(u32);

/** Valores seguidos iguales, en parejas [cuántos, cuánto]. */
function runs(values: number[]): [number, number][] {
  const out: [number, number][] = [];
  for (const v of values) { const last = out.at(-1); if (last?.[1] === v) last[0]++; else out.push([1, v]); }
  return out;
}

/** Números de la norma para lo que dan los codificadores de los navegadores. */
const PRIMARIES: Record<string, number> = { bt709: 1, bt470bg: 5, smpte170m: 6 }, TRANSFER: Record<string, number> = { bt709: 1, smpte170m: 6, "iec61966-2-1": 13 }, SPACE: Record<string, number> = { rgb: 0, bt709: 1, bt470bg: 5, smpte170m: 6 };

export function mp4({ codec, width, height, fps, description, color, samples }: Track): Uint8Array {
  const tone = [PRIMARIES[color?.primaries ?? ""] ?? 1, TRANSFER[color?.transfer ?? ""] ?? 1, SPACE[color?.matrix ?? ""] ?? 1], wide = color?.fullRange ? 1 : 0;
  const n = samples.length, duration = Math.round((n / fps) * 1000), tick = 1000; // Cada fotograma dura `tick` de una escala de fps·1000
  // El orden de salida puede no ser el de ver: entonces cada muestra lleva cuánto se adelanta o se retrasa.
  const shift = samples.map((s, i) => Math.round((s.time / 1e6) * fps) - i), shifted = shift.some((v) => v !== 0);
  const config = codec === "h264" ? box("avcC", description!) : full("vpcC", 1, 0, [0, 40, 0x82 | wide, ...tone, 0, 0]);
  const entry = box(codec === "h264" ? "avc1" : "vp09", [0, 0, 0, 0, 0, 0, 0, 1], new Uint8Array(16), u16(width), u16(height), u32(0x480000), u32(0x480000), u32(0), u16(1), new Uint8Array(32), u16(24), [255, 255],
    config, box("colr", ascii("nclx"), ...tone.map(u16), [wide << 7]));
  const keys = samples.flatMap((s, i) => (s.key ? [i + 1] : []));
  const table = (offset: number) => box("stbl",
    full("stsd", 0, 0, u32(1), entry),
    full("stts", 0, 0, u32(1), u32(n), u32(tick)),
    ...(shifted ? [(() => { const r = runs(shift); return full("ctts", 1, 0, u32(r.length), r.flatMap(([c, v]) => [...u32(c), ...u32(v * tick)])); })()] : []),
    full("stss", 0, 0, u32(keys.length), join(keys.map(u32))),
    full("stsc", 0, 0, u32(1), u32(1), u32(n), u32(1)),
    full("stsz", 0, 0, u32(0), u32(n), join(samples.map((s) => u32(s.data.length)))),
    full("stco", 0, 0, u32(1), u32(offset)));
  const moov = (offset: number) => box("moov",
    full("mvhd", 0, 0, u32(0), u32(0), u32(1000), u32(duration), u32(0x10000), u16(0x100), new Uint8Array(10), MATRIX, new Uint8Array(24), u32(2)),
    box("trak",
      full("tkhd", 0, 3, u32(0), u32(0), u32(1), u32(0), u32(duration), new Uint8Array(8), u16(0), u16(0), u16(0), u16(0), MATRIX, u32(width * 65536), u32(height * 65536)),
      box("mdia",
        full("mdhd", 0, 0, u32(0), u32(0), u32(fps * tick), u32(n * tick), u16(0x55c4), u16(0)),
        full("hdlr", 0, 0, u32(0), ascii("vide"), new Uint8Array(12), ascii("Agent3D\0")),
        box("minf", full("vmhd", 0, 1, new Uint8Array(8)), box("dinf", full("dref", 0, 0, u32(1), full("url ", 0, 1))), table(offset)))));
  const head = box("ftyp", ascii("isom"), u32(0x200), ascii("isom"), ascii("iso2"), ascii(codec === "h264" ? "avc1" : "vp09"), ascii("mp41"));
  const data = head.length + moov(0).length + 8; // El índice mide lo mismo sea cual sea el sitio de los datos
  const size = samples.reduce((a, s) => a + s.data.length, 8);
  return join([head, moov(data), u32(size), ascii("mdat"), ...samples.map((s) => s.data)]);
}
