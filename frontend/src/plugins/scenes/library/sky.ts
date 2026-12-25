/** Cielo dibujado, de arriba abajo, con nubes bajas. Para los lugares que no necesitan uno fotografiado. */
import { CanvasTexture, SRGBColorSpace } from "three";
import { seed } from "./seed";

export function paintSky(colors: string[], cloud = "#ffffff44") {
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 256;
  const c = canvas.getContext("2d")!, tint = c.createLinearGradient(0, 0, 0, 256);
  [0, 0.34, 0.5, 0.56, 1].forEach((p, i) => tint.addColorStop(p, colors[i] ?? "#a0b4c8"));
  c.fillStyle = tint;
  c.fillRect(0, 0, 512, 256);
  const random = seed(119);
  for (let i = 0; i < 32; i++) {
    const x = random() * 512, y = 69 + random() * 45;
    for (let j = 0; j < 24; j++) {
      const glow = c.createRadialGradient(0, 0, 0, 0, 0, 14);
      glow.addColorStop(0, cloud);
      glow.addColorStop(1, "#ffffff00");
      c.save();
      c.translate(x + random() * 40, y + random() * 6);
      c.scale(1, 0.37);
      c.fillStyle = glow;
      c.fillRect(-14, -14, 28, 28);
      c.restore();
    }
  }
  const map = new CanvasTexture(canvas);
  map.colorSpace = SRGBColorSpace;
  return map;
}
