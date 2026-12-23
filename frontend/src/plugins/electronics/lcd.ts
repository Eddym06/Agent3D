/** Dibuja la pantalla de caracteres punto a punto, igual en el visor y en el panel. La letra es propia, en la rejilla de 5x8 del chip. */
import type { LcdSpec, LcdState } from "./types";

// Siete filas por letra, de arriba abajo. Cada fila son cinco puntos en un dígito de base 32 (0 a v). Va del espacio a «}».
const ASCII = `0000000 4444404 aaa0000 aavavaa 4fke5u4 op248j3 cik8lid c480000 2488842 8422248 04lel40 044v440 0000c48 000v000 00000cc 01248g0
ehjlphe 4c4444e eh1248v v2421he 26aiv22 vgu11he 68guhhe v124888 ehhehhe ehhf12c 0cc0cc0 0cc0c48 248g842 00v0v00 8421248 eh12404
eh1dlle ehhhvhh uhhuhhu ehggghe sihhhis vgguggv vgguggg ehgnhhf hhhvhhh e44444e 72222ic hikokih ggggggv hrllhhh hhpljhh ehhhhhe
uhhuggg ehhhlid uhhukih fgge11u v444444 hhhhhhe hhhhha4 hhhllla hha4ahh hhha444 v1248gv e88888e hav4v44 e22222e 4ah0000 000000v
8420000 00e1fhf ggmphhu 00egghe 11djhhf 00ehvge 698s888 0fhhf1e ggmphhh 40c444e 20622ic ggikoki c44444e 00qllhh 00mphhh 00ehhhe
00uhugg 00djf11 00mpggg 00ege1u 88s8896 00hhhjd 00hhha4 00hhlla 00ha4ah 00hhf1e 00v248v 2448442 4444444 8442448`.split(/\s+/);
const OTHERS: Record<number, string> = {
  0x7e: "042v240", 0x7f: "048v840", 0xa5: "00cc000", 0xdf: "sks0000", 0xe1: "a0e1fhf", 0xe4: "00hhjtg", 0xee: "e0mphhh", 0xef: "a0ehhhe", 0xf4: "00ehhar", 0xf5: "a0hhhjd", 0xf7: "00vaaaj", 0xff: "vvvvvvv",
};
const UNKNOWN = "vhhhhhv";

/** Ocho filas de cinco bits. Del 0 al 15 son los dibujos que hizo el programa. */
export function glyph(code: number, own: number[] | null): number[] {
  if (code < 16) return Array.from({ length: 8 }, (_, r) => own?.[(code & 7) * 8 + r] ?? 0);
  const rows = code >= 0x20 && code < 0x7e ? ASCII[code - 0x20]! : OTHERS[code] ?? UNKNOWN;
  return [...rows].map((c) => parseInt(c, 32)).concat(0);
}

const LIT = { back: "#a8c832", dot: "#1c2b12", rest: "#a0bf2f" }, DARK = { back: "#58662f", dot: "#1c2312", rest: "#54622c" };

/** `scale`: píxeles por milímetro. El lienzo mide la ventana de la pantalla. */
export function drawLcd(canvas: HTMLCanvasElement, state: LcdState | null, spec: LcdSpec, scale: number) {
  const c = canvas.getContext("2d");
  if (!c) return;
  const [w, h] = spec.view, look = state?.backlight ? LIT : DARK;
  c.setTransform(scale, 0, 0, scale, 0, 0);
  c.fillStyle = look.back;
  c.fillRect(0, 0, w, h);
  const left = (w - (spec.columns - 1) * spec.pitch[0] - 4 * spec.dot_pitch[0] - spec.dot[0]) / 2;
  const top = (h - (spec.rows - 1) * spec.pitch[1] - 7 * spec.dot_pitch[1] - spec.dot[1]) / 2;
  for (let row = 0; row < spec.rows; row++) for (let col = 0; col < spec.columns; col++) {
    const bits = state?.cells ? glyph(state.cells[row]![col]!, state.glyphs) : null;
    for (let y = 0; y < 8; y++) for (let x = 0; x < 5; x++) {
      const on = bits !== null && ((bits[y]! >> (4 - x)) & 1) === 1;
      c.fillStyle = on ? look.dot : look.rest;
      c.fillRect(left + col * spec.pitch[0] + x * spec.dot_pitch[0], top + row * spec.pitch[1] + y * spec.dot_pitch[1], spec.dot[0], spec.dot[1]);
    }
  }
}
