import type { SensorState } from "./types";

/** La OLED de 128×64: un bit por punto, en ocho páginas de 128 columnas. */
export function drawDots(canvas: HTMLCanvasElement, state: SensorState | null, scale: number): void {
  const g = canvas.getContext("2d");
  if (!g) return;
  g.fillStyle = "#05070a";
  g.fillRect(0, 0, canvas.width, canvas.height);
  if (!state?.on || !state.pixels) return;
  const ram = atob(state.pixels);
  g.fillStyle = "#cfe8ff";
  for (let i = 0; i < 1024; i++)
    for (let bit = 0; bit < 8; bit++)
      if (Boolean((ram.charCodeAt(i) >> bit) & 1) !== Boolean(state.inverse)) g.fillRect((i % 128) * scale, (Math.floor(i / 128) * 8 + bit) * scale, scale, scale);
}

const SEGMENTS: Record<number, string> = { 0x3f: "0", 0x06: "1", 0x5b: "2", 0x4f: "3", 0x66: "4", 0x6d: "5", 0x7d: "6", 0x07: "7", 0x7f: "8", 0x6f: "9", 0x77: "A", 0x7c: "b", 0x39: "C", 0x5e: "d", 0x79: "E", 0x71: "F", 0x40: "-", 0x00: " " };

/** Lo que dice un TM1637. El bit 7 de la segunda cifra son los dos puntos. */
export function digits(segs: number[]): string {
  return segs.map((s, i) => (SEGMENTS[s & 0x7f] ?? "?") + (i === 1 && s & 0x80 ? ":" : "")).join("");
}
