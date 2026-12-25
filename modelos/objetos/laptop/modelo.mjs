// objetos/portatil/modelo.mjs
// Genera el modelo 3D procedural de un portátil moderno de 14 pulgadas, abierto y encendido.
// Unidades: milímetros (mm). +Z arriba. Usuario en -Y; bisagra en +Y. Origen en (0, 0, 0) sobre la mesa.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  extruirZ,
  rectRedondeado,
  huecoRectRedondeado,
  cilindro,
  cajaRedondeada,
  hash2,
} from "../../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(__dirname, "ficha.json"), "utf8"));
const OUT_GLB = join(__dirname, "modelo.glb");

// ============================================================================
// 1. Cotas nombradas (alineadas con ficha.json)
// ============================================================================
const [BASE_W, BASE_D, BASE_H] = FICHA.medidas.base; // [312, 221, 11]
const CLOSED_H = FICHA.medidas.cerrado; // 15.5
const LID_T = CLOSED_H - BASE_H; // 4.5 mm
const [SCREEN_W, SCREEN_H] = FICHA.medidas.pantalla_visible; // [302, 189]
const OPEN_DEG = FICHA.medidas.apertura_grados; // 112°
const LID_ROT_X = ((180 - OPEN_DEG) * Math.PI) / 180; // 68° desde horizontal (+Y hacia +Z)

const FOOT_H = 1.4; // altura de patas de goma desde la mesa (z=0)
const BASE_Z0 = FOOT_H; // fondo plano del aluminio inferior
const BASE_Z1 = BASE_H; // cubierta superior del teclado = 11.0
const BODY_H = BASE_Z1 - BASE_Z0; // 9.6 mm de cuerpo de aluminio
const CORNER_R = 11.0;

// Bisagra en la parte trasera (+Y) de la base
const HINGE_Y = 107.0;
const HINGE_Z = 10.6;
const HINGE_R = 4.6;
const HINGE_W = 248.0; // deja orejetas de aluminio a los lados

// Tapa: en coords locales, y=0 está en el eje de la bisagra, y=+LID_H es el borde superior
// z=0 es la espalda de aluminio exterior, z=LID_T es la cara interior de cristal
const LID_W = BASE_W; // 312 mm
const LID_H = 216.0; // altura de tapa (pantalla 189 + marco inf 17 + marco sup 10)
const LID_CORNER_R = 10.5;
const SCREEN_Y_BOT = 17.5;
const SCREEN_Y_TOP = SCREEN_Y_BOT + SCREEN_H; // 206.5 (deja 9.5 mm arriba para marco + cámara)

// Teclado y panel táctil sobre la cubierta superior
const TRAY_W = 262.0;
const TRAY_D = 98.5;
const TRAY_CY = 38.0; // y: [-11.25, +87.25]
const TRAY_FLOOR_Z = 9.55;
const TRAY_R = 4.5;

const PAD_W = 132.0;
const PAD_D = 82.0;
const PAD_CY = -59.5; // y: [-100.5, -18.5]
const PAD_R = 6.5;

const SPK_W = 14.2;
const SPK_D = 76.0;
const SPK_X = 142.2;
const SPK_CY = 41.0;

// ============================================================================
// 2. Mini-motor de dibujo en píxeles RGBA + fuente bitmap 5x7 crisp (ISO-ES)
// ============================================================================
class PixelCanvas {
  constructor(w, h) {
    this.w = w;
    this.h = h;
    this.data = new Uint8Array(w * h * 4);
  }
  setPx(x, y, r, g, b, a = 255) {
    const ix = Math.round(x);
    const iy = Math.round(y);
    if (ix < 0 || ix >= this.w || iy < 0 || iy >= this.h) return;
    const i = (iy * this.w + ix) * 4;
    if (a >= 255) {
      this.data[i] = r;
      this.data[i + 1] = g;
      this.data[i + 2] = b;
      this.data[i + 3] = 255;
    } else if (a > 0) {
      const t = a / 255;
      const it = 1 - t;
      this.data[i] = Math.round(this.data[i] * it + r * t);
      this.data[i + 1] = Math.round(this.data[i + 1] * it + g * t);
      this.data[i + 2] = Math.round(this.data[i + 2] * it + b * t);
      this.data[i + 3] = 255;
    }
  }
  fill(r, g, b, a = 255) {
    for (let i = 0; i < this.w * this.h; i++) {
      this.data[i * 4] = r;
      this.data[i * 4 + 1] = g;
      this.data[i * 4 + 2] = b;
      this.data[i * 4 + 3] = a;
    }
  }
  fillRect(x, y, w, h, r, g, b, a = 255) {
    const x0 = Math.max(0, Math.floor(x));
    const y0 = Math.max(0, Math.floor(y));
    const x1 = Math.min(this.w, Math.ceil(x + w));
    const y1 = Math.min(this.h, Math.ceil(y + h));
    for (let py = y0; py < y1; py++) {
      for (let px = x0; px < x1; px++) {
        this.setPx(px, py, r, g, b, a);
      }
    }
  }
  fillRoundRect(x, y, w, h, rad, r, g, b, a = 255) {
    const x0 = Math.max(0, Math.floor(x));
    const y0 = Math.max(0, Math.floor(y));
    const x1 = Math.min(this.w, Math.ceil(x + w));
    const y1 = Math.min(this.h, Math.ceil(y + h));
    for (let py = y0; py < y1; py++) {
      for (let px = x0; px < x1; px++) {
        const cx = Math.max(x + rad, Math.min(x + w - rad, px + 0.5));
        const cy = Math.max(y + rad, Math.min(y + h - rad, py + 0.5));
        const d = Math.hypot(px + 0.5 - cx, py + 0.5 - cy) - rad;
        if (d < -0.5) this.setPx(px, py, r, g, b, a);
        else if (d < 0.5) this.setPx(px, py, r, g, b, Math.round(a * (0.5 - d)));
      }
    }
  }
  strokeRoundRect(x, y, w, h, rad, thickness, r, g, b, a = 255) {
    const x0 = Math.max(0, Math.floor(x - 1));
    const y0 = Math.max(0, Math.floor(y - 1));
    const x1 = Math.min(this.w, Math.ceil(x + w + 1));
    const y1 = Math.min(this.h, Math.ceil(y + h + 1));
    for (let py = y0; py < y1; py++) {
      for (let px = x0; px < x1; px++) {
        const cx = Math.max(x + rad, Math.min(x + w - rad, px + 0.5));
        const cy = Math.max(y + rad, Math.min(y + h - rad, py + 0.5));
        const d = Math.abs(Math.hypot(px + 0.5 - cx, py + 0.5 - cy) - rad);
        if (d <= thickness) {
          const cov = Math.max(0, Math.min(1, thickness + 0.5 - d));
          this.setPx(px, py, r, g, b, Math.round(a * cov));
        }
      }
    }
  }
  fillCircle(cx, cy, rad, r, g, b, a = 255) {
    const x0 = Math.max(0, Math.floor(cx - rad - 1));
    const y0 = Math.max(0, Math.floor(cy - rad - 1));
    const x1 = Math.min(this.w, Math.ceil(cx + rad + 1));
    const y1 = Math.min(this.h, Math.ceil(cy + rad + 1));
    for (let py = y0; py < y1; py++) {
      for (let px = x0; px < x1; px++) {
        const d = Math.hypot(px + 0.5 - cx, py + 0.5 - cy) - rad;
        if (d < -0.5) this.setPx(px, py, r, g, b, a);
        else if (d < 0.5) this.setPx(px, py, r, g, b, Math.round(a * (0.5 - d)));
      }
    }
  }
  drawLine(x0, y0, x1, y1, thickness, r, g, b, a = 255) {
    const dist = Math.hypot(x1 - x0, y1 - y0);
    const steps = Math.max(1, Math.ceil(dist * 2));
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      this.fillCircle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, thickness / 2, r, g, b, a);
    }
  }
  drawGlyph(ch, x, y, scale, r, g, b, a = 255) {
    const gMap = FONT_5X7[ch] ?? FONT_5X7[ch.toUpperCase()];
    if (!gMap) return 6 * scale;
    const rows = gMap.length;
    for (let ry = 0; ry < rows; ry++) {
      const row = gMap[ry];
      for (let rx = 0; rx < row.length; rx++) {
        if (row[rx] === "#") {
          this.fillRect(x + rx * scale, y + ry * scale, scale, scale, r, g, b, a);
        }
      }
    }
    return (gMap[0].length + 1) * scale;
  }
  measureText(txt, scale) {
    let w = 0;
    for (const ch of txt) {
      if (ch === " ") {
        w += 4 * scale;
      } else {
        const gm = FONT_5X7[ch] ?? FONT_5X7[ch.toUpperCase()];
        w += ((gm ? gm[0].length : 5) + 1) * scale;
      }
    }
    return Math.max(0, w - scale);
  }
  drawText(txt, x, y, scale, r, g, b, a = 255, align = "left") {
    let cx = x;
    if (align === "center") cx = x - this.measureText(txt, scale) / 2;
    else if (align === "right") cx = x - this.measureText(txt, scale);
    const topY = y - 3.5 * scale;
    for (const ch of txt) {
      if (ch === " ") cx += 4 * scale;
      else cx += this.drawGlyph(ch, cx, topY, scale, r, g, b, a);
    }
  }
  toDataTexture({ srgb = true } = {}) {
    const tex = new THREE.DataTexture(this.data, this.w, this.h, THREE.RGBAFormat);
    if (srgb) tex.colorSpace = THREE.SRGBColorSpace;
    tex.flipY = false;
    tex.wrapS = THREE.ClampToEdgeWrapping;
    tex.wrapT = THREE.ClampToEdgeWrapping;
    tex.magFilter = THREE.LinearFilter;
    tex.minFilter = THREE.LinearMipmapLinearFilter;
    tex.generateMipmaps = true;
    tex.needsUpdate = true;
    return tex;
  }
}

// Fuente bitmap 5x7 nítida y completa para español (incluye Ñ, Ç, ¡, ¿, º, acentos)
const FONT_5X7 = {
  A: [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
  B: ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
  C: [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
  Ç: [".####", "#....", "#....", "#....", "#....", ".####", "..#.."],
  D: ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
  E: ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
  F: ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
  G: [".####", "#....", "#....", "#..##", "#...#", "#...#", ".###."],
  H: ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
  I: ["###", ".#.", ".#.", ".#.", ".#.", ".#.", "###"],
  J: ["..###", "...#.", "...#.", "...#.", "#..#.", "#..#.", ".##.."],
  K: ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
  L: ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
  M: ["#...#", "##.##", "#.#.#", "#...#", "#...#", "#...#", "#...#"],
  N: ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
  Ñ: [".###.", ".....", "#...#", "##..#", "#.#.#", "#..##", "#...#"],
  O: [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
  P: ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
  Q: [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
  R: ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
  S: [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
  T: ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
  U: ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
  V: ["#...#", "#...#", "#...#", "#...#", ".#.#.", ".#.#.", "..#.."],
  W: ["#...#", "#...#", "#...#", "#...#", "#.#.#", "##.##", "#...#"],
  X: ["#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"],
  Y: ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
  Z: ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
  a: [".....", ".....", ".###.", "....#", ".####", "#...#", ".####"],
  b: ["#....", "#....", "####.", "#...#", "#...#", "#...#", "####."],
  c: [".....", ".....", ".####", "#....", "#....", "#....", ".####"],
  d: ["....#", "....#", ".####", "#...#", "#...#", "#...#", ".####"],
  e: [".....", ".....", ".###.", "#...#", "#####", "#....", ".###."],
  f: ["..##.", ".#...", "####.", ".#...", ".#...", ".#...", ".#..."],
  g: [".....", ".....", ".####", "#...#", ".####", "....#", ".###."],
  h: ["#....", "#....", "####.", "#...#", "#...#", "#...#", "#...#"],
  i: [".#.", "...", "##.", ".#.", ".#.", ".#.", "###"],
  j: ["..#", "...", ".##", "..#", "..#", "#.#", ".#."],
  k: ["#...", "#...", "#..#", "#.#.", "##..", "#.#.", "#..#"],
  l: ["##.", ".#.", ".#.", ".#.", ".#.", ".#.", "###"],
  m: [".....", ".....", "##.#.", "#.#.#", "#.#.#", "#.#.#", "#...#"],
  n: [".....", ".....", "####.", "#...#", "#...#", "#...#", "#...#"],
  o: [".....", ".....", ".###.", "#...#", "#...#", "#...#", ".###."],
  p: [".....", ".....", "####.", "#...#", "####.", "#....", "#...."],
  q: [".....", ".....", ".####", "#...#", ".####", "....#", "....#"],
  r: [".....", ".....", "#.##.", "##..#", "#....", "#....", "#...."],
  s: [".....", ".....", ".####", "#....", ".###.", "....#", "####."],
  t: [".#...", ".#...", "####.", ".#...", ".#...", ".#..#", "..##."],
  u: [".....", ".....", "#...#", "#...#", "#...#", "#...#", ".####"],
  v: [".....", ".....", "#...#", "#...#", ".#.#.", ".#.#.", "..#.."],
  w: [".....", ".....", "#...#", "#...#", "#.#.#", "#.#.#", ".#.#."],
  x: [".....", ".....", "#...#", ".#.#.", "..#..", ".#.#.", "#...#"],
  y: [".....", ".....", "#...#", "#...#", ".####", "....#", ".###."],
  z: [".....", ".....", "#####", "...#.", "..#..", ".#...", "#####"],
  "0": [".###.", "#..##", "#.#.#", "#.#.#", "##..#", "#...#", ".###."],
  "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."],
  "2": [".###.", "#...#", "....#", "..##.", ".#...", "#....", "#####"],
  "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
  "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
  "5": ["#####", "#....", "####.", "....#", "....#", "#...#", ".###."],
  "6": [".###.", "#....", "####.", "#...#", "#...#", "#...#", ".###."],
  "7": ["#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."],
  "8": [".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."],
  "9": [".###.", "#...#", "#...#", ".####", "....#", "...#.", ".##.."],
  ".": ["..", "..", "..", "..", "..", "##", "##"],
  ",": ["..", "..", "..", "..", ".#", ".#", "#."],
  ":": ["..", "##", "##", "..", "##", "##", ".."],
  ";": [".#", ".#", "..", "..", ".#", ".#", "#."],
  "-": ["...", "...", "...", "###", "...", "...", "..."],
  "_": [".....", ".....", ".....", ".....", ".....", ".....", "#####"],
  "+": [".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."],
  "=": [".....", ".....", "#####", ".....", "#####", ".....", "....."],
  "/": ["....#", "...#.", "...#.", "..#..", ".#...", ".#...", "#...."],
  "<": ["...#", "..#.", ".#..", "#...", ".#..", "..#.", "...#"],
  ">": ["#...", ".#..", "..#.", "...#", "..#.", ".#..", "#..."],
  "'": [".#", ".#", "#.", "..", "..", "..", ".."],
  "`": ["#.", ".#", "..", "..", "..", "..", ".."],
  "´": [".#", "#.", "..", "..", "..", "..", ".."],
  "º": [".#.", "#.#", ".#.", "...", "###", "...", "..."],
  "¡": [".#.", "...", ".#.", ".#.", ".#.", ".#.", ".#."],
  "!": [".#.", ".#.", ".#.", ".#.", ".#.", "...", ".#."],
  "?": [".###.", "#...#", "....#", "..##.", "..#..", ".....", "..#.."],
  "(": ["..#", ".#.", "#..", "#..", "#..", ".#.", "..#"],
  ")": ["#..", ".#.", "..#", "..#", "..#", ".#.", "#.."],
  "{": ["..#", ".#.", ".#.", "#..", ".#.", ".#.", "..#"],
  "}": ["#..", ".#.", ".#.", "..#", ".#.", ".#.", "#.."],
  "[": ["###", "#..", "#..", "#..", "#..", "#..", "###"],
  "]": ["###", "..#", "..#", "..#", "..#", "..#", "###"],
  '"': ["#.#", "#.#", "...", "...", "...", "...", "..."],
};

// ============================================================================
// 3. Texturas procedurales: aluminio arenado, rejilla altavoz, teclado ES, pantalla
// ============================================================================
function crearTexturaAluminio(size = 128) {
  const albedo = new Uint8Array(size * size * 4);
  const rough = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const i = (y * size + x) * 4;
      const n1 = hash2(x, y);
      const n2 = hash2((x + 17) & (size - 1), (y + 31) & (size - 1));
      const grain = (n1 * 0.65 + n2 * 0.35 - 0.5) * 5.0;
      const r = Math.max(0, Math.min(255, Math.round(182 + grain)));
      const g = Math.max(0, Math.min(255, Math.round(185 + grain)));
      const b = Math.max(0, Math.min(255, Math.round(190 + grain)));
      albedo[i] = r;
      albedo[i + 1] = g;
      albedo[i + 2] = b;
      albedo[i + 3] = 255;

      // Rugosidad fina y sedosa de aluminio anodizado arenado (0.31..0.37)
      const rv = Math.max(76, Math.min(98, Math.round(86 + (n1 - 0.5) * 14)));
      rough[i] = rv;
      rough[i + 1] = rv;
      rough[i + 2] = rv;
      rough[i + 3] = 255;
    }
  }
  const map = new THREE.DataTexture(albedo, size, size, THREE.RGBAFormat);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.RepeatWrapping;
  map.needsUpdate = true;

  const roughnessMap = new THREE.DataTexture(rough, size, size, THREE.RGBAFormat);
  roughnessMap.wrapS = THREE.RepeatWrapping;
  roughnessMap.wrapT = THREE.RepeatWrapping;
  roughnessMap.needsUpdate = true;

  return { map, roughnessMap };
}

function crearTexturaRejillaAltavoz() {
  const w = 128;
  const h = 512;
  const alb = new PixelCanvas(w, h);
  const rgh = new PixelCanvas(w, h);

  // Fondo de aluminio gris arenado sedoso coincidiendo con el chasis
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const g = (hash2(x, y) - 0.5) * 4;
      alb.setPx(x, y, 178 + g, 181 + g, 186 + g, 255);
      rgh.setPx(x, y, 88, 88, 88, 255);
    }
  }

  // Patrón escalonado hexagonal de micro-agujeros acústicos CNC bien contrastados
  const cols = 7;
  const rows = 44;
  const padX = 16;
  const padY = 18;
  const stepX = (w - 2 * padX) / (cols - 1);
  const stepY = (h - 2 * padY) / (rows - 1);
  for (let ry = 0; ry < rows; ry++) {
    const offX = ry % 2 === 1 ? stepX * 0.5 : 0;
    const cy = padY + ry * stepY;
    for (let rx = 0; rx < cols; rx++) {
      if (ry % 2 === 1 && rx === cols - 1) continue;
      const cx = padX + rx * stepX + offX;
      // Aro biselado sutil y perforación acústica oscura mate
      alb.fillCircle(cx, cy, 4.4, 118, 122, 128, 255);
      alb.fillCircle(cx, cy, 3.25, 22, 24, 28, 255);
      rgh.fillCircle(cx, cy, 3.5, 242, 242, 242, 255);
    }
  }

  return {
    map: alb.toDataTexture({ srgb: true }),
    roughnessMap: rgh.toDataTexture({ srgb: false }),
  };
}

// ============================================================================
// 4. Definición exacta del teclado ISO español (79 teclas en 6 filas)
// ============================================================================
const KEY_U = 17.0; // paso unidad en X (15u = 255 mm dentro de bandeja de 262 mm)
const KEY_ORIGIN_X = -7.5 * KEY_U; // -127.5 mm
const KEY_TOP_Y = TRAY_CY + TRAY_D / 2 - 2.8; // +84.45 mm
const KEY_GAP = 1.9;

function buildKeyboardLayout() {
  const keys = [];
  const fnH = 10.2;
  const stdH = 14.6;
  const rowGap = 2.0;

  let yTop = KEY_TOP_Y;

  // Fila 0: Función (14 teclas)
  const r0 = [
    { w: 1.0, lbl: "esc", small: true },
    { w: 1.0, lbl: "F1", small: true },
    { w: 1.0, lbl: "F2", small: true },
    { w: 1.0, lbl: "F3", small: true },
    { w: 1.0, lbl: "F4", small: true },
    { w: 1.0, lbl: "F5", small: true },
    { w: 1.0, lbl: "F6", small: true },
    { w: 1.0, lbl: "F7", small: true },
    { w: 1.0, lbl: "F8", small: true },
    { w: 1.0, lbl: "F9", small: true },
    { w: 1.0, lbl: "F10", small: true },
    { w: 1.0, lbl: "F11", small: true },
    { w: 1.0, lbl: "F12", small: true },
    { w: 2.0, lbl: "O", power: true },
  ];
  let x = 0;
  for (const k of r0) {
    keys.push({
      x0: KEY_ORIGIN_X + x * KEY_U + KEY_GAP / 2,
      x1: KEY_ORIGIN_X + (x + k.w) * KEY_U - KEY_GAP / 2,
      y0: yTop - fnH,
      y1: yTop,
      ...k,
    });
    x += k.w;
  }
  yTop -= fnH + rowGap + 0.6;

  // Fila 1: Números ISO-ES (14 teclas, suma 15u)
  const r1 = [
    { w: 1.0, lbl: "º", sub: "a" },
    { w: 1.0, lbl: "1", sub: "!" },
    { w: 1.0, lbl: "2", sub: '"' },
    { w: 1.0, lbl: "3", sub: "·" },
    { w: 1.0, lbl: "4", sub: "$" },
    { w: 1.0, lbl: "5", sub: "%" },
    { w: 1.0, lbl: "6", sub: "&" },
    { w: 1.0, lbl: "7", sub: "/" },
    { w: 1.0, lbl: "8", sub: "(" },
    { w: 1.0, lbl: "9", sub: ")" },
    { w: 1.0, lbl: "0", sub: "=" },
    { w: 1.0, lbl: "'", sub: "?" },
    { w: 1.0, lbl: "¡", sub: "¿" },
    { w: 2.0, lbl: "←", small: true, align: "right" },
  ];
  x = 0;
  for (const k of r1) {
    keys.push({
      x0: KEY_ORIGIN_X + x * KEY_U + KEY_GAP / 2,
      x1: KEY_ORIGIN_X + (x + k.w) * KEY_U - KEY_GAP / 2,
      y0: yTop - stdH,
      y1: yTop,
      ...k,
    });
    x += k.w;
  }
  const enterTopY = yTop - stdH - rowGap;
  yTop = enterTopY;

  // Fila 2: QWERTY ISO-ES (13 teclas + parte superior del Intro en L invertida)
  const r2 = [
    { w: 1.5, lbl: "tab", small: true, align: "left" },
    { w: 1.0, lbl: "Q" },
    { w: 1.0, lbl: "W" },
    { w: 1.0, lbl: "E" },
    { w: 1.0, lbl: "R" },
    { w: 1.0, lbl: "T" },
    { w: 1.0, lbl: "Y" },
    { w: 1.0, lbl: "U" },
    { w: 1.0, lbl: "I" },
    { w: 1.0, lbl: "O" },
    { w: 1.0, lbl: "P" },
    { w: 1.0, lbl: "`", sub: "^" },
    { w: 1.0, lbl: "+", sub: "*" },
  ];
  x = 0;
  for (const k of r2) {
    keys.push({
      x0: KEY_ORIGIN_X + x * KEY_U + KEY_GAP / 2,
      x1: KEY_ORIGIN_X + (x + k.w) * KEY_U - KEY_GAP / 2,
      y0: yTop - stdH,
      y1: yTop,
      ...k,
    });
    x += k.w;
  }
  // Tecla Intro ISO: ocupa x=13.5..15 en fila 2 y x=13.75..15 en fila 3 (representada con bloque limpio en L invertida)
  const enterBotY = yTop - stdH - rowGap - stdH;
  keys.push({
    x0: KEY_ORIGIN_X + 13.5 * KEY_U + KEY_GAP / 2,
    x1: KEY_ORIGIN_X + 15.0 * KEY_U - KEY_GAP / 2,
    y0: enterBotY,
    y1: yTop,
    lbl: "intro",
    small: true,
    isoEnter: true,
    stepX: KEY_ORIGIN_X + 13.75 * KEY_U + KEY_GAP / 2,
    stepY: yTop - stdH - rowGap,
  });
  yTop -= stdH + rowGap;

  // Fila 3: Fila guía con Ñ y Ç (13 teclas, hasta x=13.75)
  const r3 = [
    { w: 1.75, lbl: "bloq", small: true, align: "left" },
    { w: 1.0, lbl: "A" },
    { w: 1.0, lbl: "S" },
    { w: 1.0, lbl: "D" },
    { w: 1.0, lbl: "F" },
    { w: 1.0, lbl: "G" },
    { w: 1.0, lbl: "H" },
    { w: 1.0, lbl: "J" },
    { w: 1.0, lbl: "K" },
    { w: 1.0, lbl: "L" },
    { w: 1.0, lbl: "Ñ", highlight: true },
    { w: 1.0, lbl: "´", sub: "{" },
    { w: 1.0, lbl: "Ç", sub: "}" },
  ];
  x = 0;
  for (const k of r3) {
    keys.push({
      x0: KEY_ORIGIN_X + x * KEY_U + KEY_GAP / 2,
      x1: KEY_ORIGIN_X + (x + k.w) * KEY_U - KEY_GAP / 2,
      y0: yTop - stdH,
      y1: yTop,
      ...k,
    });
    x += k.w;
  }
  yTop -= stdH + rowGap;

  // Fila 4: Inferior alfanumérica ISO-ES (13 teclas, suma 15u)
  const r4 = [
    { w: 1.25, lbl: "may", small: true, align: "left" },
    { w: 1.0, lbl: "<", sub: ">" },
    { w: 1.0, lbl: "Z" },
    { w: 1.0, lbl: "X" },
    { w: 1.0, lbl: "C" },
    { w: 1.0, lbl: "V" },
    { w: 1.0, lbl: "B" },
    { w: 1.0, lbl: "N" },
    { w: 1.0, lbl: "M" },
    { w: 1.0, lbl: ",", sub: ";" },
    { w: 1.0, lbl: ".", sub: ":" },
    { w: 1.0, lbl: "-", sub: "_" },
    { w: 2.75, lbl: "may", small: true, align: "right" },
  ];
  x = 0;
  for (const k of r4) {
    keys.push({
      x0: KEY_ORIGIN_X + x * KEY_U + KEY_GAP / 2,
      x1: KEY_ORIGIN_X + (x + k.w) * KEY_U - KEY_GAP / 2,
      y0: yTop - stdH,
      y1: yTop,
      ...k,
    });
    x += k.w;
  }
  yTop -= stdH + rowGap;

  // Fila 5: Modificadores, barra espaciadora y flechas en T invertida (11 teclas)
  const r5 = [
    { w: 1.0, lbl: "fn", small: true },
    { w: 1.0, lbl: "ctrl", small: true },
    { w: 1.0, lbl: "alt", small: true },
    { w: 1.25, lbl: "cmd", small: true },
    { w: 5.5, lbl: "" }, // Barra espaciadora
    { w: 1.25, lbl: "cmd", small: true },
    { w: 1.0, lbl: "alt gr", small: true },
  ];
  x = 0;
  for (const k of r5) {
    keys.push({
      x0: KEY_ORIGIN_X + x * KEY_U + KEY_GAP / 2,
      x1: KEY_ORIGIN_X + (x + k.w) * KEY_U - KEY_GAP / 2,
      y0: yTop - stdH,
      y1: yTop,
      ...k,
    });
    x += k.w;
  }
  // Flechas en T invertida (x=12..15)
  const halfH = (stdH - 1.4) / 2;
  keys.push({
    x0: KEY_ORIGIN_X + 12.0 * KEY_U + KEY_GAP / 2,
    x1: KEY_ORIGIN_X + 13.0 * KEY_U - KEY_GAP / 2,
    y0: yTop - stdH,
    y1: yTop - stdH + halfH,
    lbl: "<",
    arrow: "left",
  });
  keys.push({
    x0: KEY_ORIGIN_X + 13.0 * KEY_U + KEY_GAP / 2,
    x1: KEY_ORIGIN_X + 14.0 * KEY_U - KEY_GAP / 2,
    y0: yTop - halfH,
    y1: yTop,
    lbl: "^",
    arrow: "up",
  });
  keys.push({
    x0: KEY_ORIGIN_X + 13.0 * KEY_U + KEY_GAP / 2,
    x1: KEY_ORIGIN_X + 14.0 * KEY_U - KEY_GAP / 2,
    y0: yTop - stdH,
    y1: yTop - stdH + halfH,
    lbl: "v",
    arrow: "down",
  });
  keys.push({
    x0: KEY_ORIGIN_X + 14.0 * KEY_U + KEY_GAP / 2,
    x1: KEY_ORIGIN_X + 15.0 * KEY_U - KEY_GAP / 2,
    y0: yTop - stdH,
    y1: yTop - stdH + halfH,
    lbl: ">",
    arrow: "right",
  });

  return keys;
}

const KB_UV_X0 = -TRAY_W / 2;
const KB_UV_X1 = TRAY_W / 2;
const KB_UV_Y0 = TRAY_CY - TRAY_D / 2;
const KB_UV_Y1 = TRAY_CY + TRAY_D / 2;

function kbXYToUV(x, y) {
  const u = (x - KB_UV_X0) / (KB_UV_X1 - KB_UV_X0);
  // py=0 en textura es arriba (+Y); con flipY=false v=0 es arriba
  const v = (KB_UV_Y1 - y) / (KB_UV_Y1 - KB_UV_Y0);
  return [Math.max(0.01, Math.min(0.99, u)), Math.max(0.01, Math.min(0.99, v))];
}

function crearTexturaTeclado(keys) {
  const w = 1024;
  const h = 384;
  const c = new PixelCanvas(w, h);
  // Color base de las teclas: grafito oscuro mate (nunca negro puro)
  c.fill(36, 39, 45, 255);

  // Sutil textura micro-mate para que no sea plástico plano
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const g = (hash2(x >> 1, y >> 1) - 0.5) * 6;
      if (g !== 0) c.setPx(x, y, 36 + g, 39 + g, 45 + g, 255);
    }
  }

  for (const k of keys) {
    const [u0, v0] = kbXYToUV(k.x0, k.y1);
    const [u1, v1] = kbXYToUV(k.x1, k.y0);
    const px0 = u0 * w;
    const py0 = v0 * h;
    const px1 = u1 * w;
    const py1 = v1 * h;
    const cx = (px0 + px1) / 2;
    const cy = (py0 + py1) / 2;
    const kw = px1 - px0;
    const kh = py1 - py0;

    // Cara superior apenas más clara en cada tecla para dar volumen de producto
    if (k.isoEnter) {
      const [su0] = kbXYToUV(k.stepX, k.y1);
      const [, sv1] = kbXYToUV(k.x0, k.stepY);
      c.fillRoundRect(px0 + 1, py0 + 1, kw - 2, sv1 * h - py0 - 2, 4, 42, 46, 52, 255);
      c.fillRoundRect(su0 * w + 1, sv1 * h - 4, px1 - su0 * w - 2, py1 - sv1 * h + 3, 4, 42, 46, 52, 255);
      c.drawText("intro", (su0 * w + px1) / 2, py1 - 12, 1.3, 218, 222, 228, 255, "center");
      continue;
    }

    c.fillRoundRect(px0 + 1, py0 + 1, kw - 2, kh - 2, 5, 42, 46, 52, 255);

    if (k.power) {
      // Botón de encendido / sensor biométrico circular sutil
      c.strokeRoundRect(cx - 10, cy - 10, 20, 20, 10, 1.5, 130, 136, 145, 255);
      continue;
    }

    if (k.arrow) {
      const s = 5.5;
      if (k.arrow === "left") {
        c.drawLine(cx + 3, cy - s, cx - 3, cy, 2.0, 220, 224, 230, 255);
        c.drawLine(cx - 3, cy, cx + 3, cy + s, 2.0, 220, 224, 230, 255);
      } else if (k.arrow === "right") {
        c.drawLine(cx - 3, cy - s, cx + 3, cy, 2.0, 220, 224, 230, 255);
        c.drawLine(cx + 3, cy, cx - 3, cy + s, 2.0, 220, 224, 230, 255);
      } else if (k.arrow === "up") {
        c.drawLine(cx - s, cy + 2.5, cx, cy - 2.5, 2.0, 220, 224, 230, 255);
        c.drawLine(cx, cy - 2.5, cx + s, cy + 2.5, 2.0, 220, 224, 230, 255);
      } else {
        c.drawLine(cx - s, cy - 2.5, cx, cy + 2.5, 2.0, 220, 224, 230, 255);
        c.drawLine(cx, cy + 2.5, cx + s, cy - 2.5, 2.0, 220, 224, 230, 255);
      }
      continue;
    }

    if (!k.lbl) {
      // Marca táctil sutil en F/J no aplicable a barra espaciadora
      continue;
    }

    const colR = k.highlight ? 242 : 220;
    const colG = k.highlight ? 245 : 224;
    const colB = k.highlight ? 250 : 230;

    if (k.small) {
      const sc = k.lbl.length > 4 ? 1.15 : 1.35;
      if (k.align === "left") {
        c.drawText(k.lbl, px0 + 9, py1 - 12, sc, colR, colG, colB, 255, "left");
      } else if (k.align === "right") {
        c.drawText(k.lbl, px1 - 9, py1 - 12, sc, colR, colG, colB, 255, "right");
      } else {
        c.drawText(k.lbl, cx, cy, sc, colR, colG, colB, 255, "center");
      }
    } else if (k.sub) {
      c.drawText(k.sub, cx, py0 + 13, 1.3, 178, 184, 194, 255, "center");
      c.drawText(k.lbl, cx, py1 - 15, 2.0, colR, colG, colB, 255, "center");
    } else {
      c.drawText(k.lbl, cx, cy - 1, 2.35, colR, colG, colB, 255, "center");
    }

    // Guion táctil en F y J
    if (k.lbl === "F" || k.lbl === "J") {
      c.fillRect(cx - 7, py1 - 8, 14, 2, 165, 172, 182, 255);
    }
  }

  return c.toDataTexture({ srgb: true });
}

// ============================================================================
// 5. Textura de la pantalla (escritorio sobrio alpino + editor de código)
// ============================================================================
function crearTexturaPantalla() {
  const w = 1024;
  const h = 640;
  const c = new PixelCanvas(w, h);

  // Fondo: cielo alpino al atardecer con degradado suave y elegante
  const stops = [
    [0.0, [22, 34, 52]],
    [0.32, [44, 68, 94]],
    [0.54, [118, 110, 122]],
    [0.68, [196, 142, 112]],
    [0.78, [132, 98, 96]],
    [1.0, [28, 34, 44]],
  ];
  for (let y = 0; y < h; y++) {
    const t = y / (h - 1);
    let s0 = stops[0];
    let s1 = stops[stops.length - 1];
    for (let i = 0; i < stops.length - 1; i++) {
      if (t >= stops[i][0] && t <= stops[i + 1][0]) {
        s0 = stops[i];
        s1 = stops[i + 1];
        break;
      }
    }
    const lt = (t - s0[0]) / Math.max(1e-4, s1[0] - s0[0]);
    const r = s0[1][0] + (s1[1][0] - s0[1][0]) * lt;
    const g = s0[1][1] + (s1[1][1] - s0[1][1]) * lt;
    const b = s0[1][2] + (s1[1][2] - s0[1][2]) * lt;
    for (let x = 0; x < w; x++) {
      // Halo solar muy sutil hacia la izquierda
      const dx = (x - w * 0.24) / w;
      const dy = (y - h * 0.57) / h;
      const glow = Math.max(0, 1 - Math.hypot(dx * 1.4, dy * 2.1)) ** 2;
      c.setPx(x, y, Math.min(255, r + glow * 44), Math.min(255, g + glow * 28), Math.min(255, b + glow * 14), 255);
    }
  }

  // Tres cadenas de montañas con perspectiva atmosférica
  const drawRidge = (baseY, amp, freq, phase, colTop, colBot) => {
    for (let x = 0; x < w; x++) {
      const u = x / w;
      const ridge =
        baseY -
        amp *
          (0.45 * Math.sin(u * freq + phase) +
            0.3 * Math.sin(u * freq * 2.1 + phase * 1.7 + 0.8) +
            0.18 * Math.abs(Math.sin(u * freq * 3.8 + phase * 0.9)) +
            0.07 * Math.sin(u * freq * 7.5 + phase * 2.3));
      const yStart = Math.max(0, Math.floor(ridge));
      for (let y = yStart; y < h; y++) {
        const k = Math.min(1, (y - yStart) / 140);
        c.setPx(
          x,
          y,
          colTop[0] + (colBot[0] - colTop[0]) * k,
          colTop[1] + (colBot[1] - colTop[1]) * k,
          colTop[2] + (colBot[2] - colTop[2]) * k,
          255
        );
      }
    }
  };
  drawRidge(418, 92, 5.2, 0.4, [92, 86, 108], [58, 60, 82]);
  drawRidge(468, 78, 6.4, 2.1, [54, 60, 82], [32, 38, 56]);
  drawRidge(522, 62, 4.9, 4.2, [28, 34, 48], [18, 22, 32]);

  // Barra superior translúcida minimalista
  c.fillRect(0, 0, w, 26, 20, 24, 34, 210);
  c.fillCircle(20, 13, 4.5, 210, 216, 226, 255);
  c.drawText("Archivo", 46, 13, 1.4, 215, 220, 230, 255, "left");
  c.drawText("Edicion", 122, 13, 1.4, 190, 196, 208, 255, "left");
  c.drawText("Vista", 198, 13, 1.4, 190, 196, 208, 255, "left");
  // Batería y hora a la derecha
  c.strokeRoundRect(w - 118, 8, 22, 10, 2, 1, 205, 210, 220, 235);
  c.fillRect(w - 116, 10, 15, 6, 165, 210, 175, 255);
  c.fillRect(w - 95, 11, 2, 4, 205, 210, 220, 235);
  c.drawText("16:42", w - 22, 13, 1.5, 225, 229, 236, 255, "right");

  // Ventana de editor de código oscura (sobria, con sombra suave y texto real legible)
  const wx = 196;
  const wy = 90;
  const ww = 668;
  const wh = 434;
  c.fillRoundRect(wx + 8, wy + 14, ww, wh, 12, 8, 10, 16, 105);
  c.fillRoundRect(wx, wy, ww, wh, 12, 26, 30, 38, 248);
  c.strokeRoundRect(wx, wy, ww, wh, 12, 1.0, 68, 76, 92, 255);

  // Barra de título + botones de ventana
  c.fillRoundRect(wx, wy, ww, 34, 12, 33, 38, 48, 255);
  c.fillRect(wx, wy + 22, ww, 12, 33, 38, 48, 255);
  c.fillCircle(wx + 20, wy + 17, 5.5, 214, 108, 102, 255);
  c.fillCircle(wx + 38, wy + 17, 5.5, 224, 182, 98, 255);
  c.fillCircle(wx + 56, wy + 17, 5.5, 118, 186, 128, 255);
  c.drawText("modelo.mjs  -  portatil", wx + ww / 2, wy + 17, 1.55, 195, 202, 216, 255, "center");

  // Panel lateral izquierdo (árbol de archivos)
  const sideW = 148;
  c.fillRect(wx + 1, wy + 34, sideW, wh - 35 - 12, 22, 26, 33, 255);
  c.fillRect(wx + sideW, wy + 34, 1, wh - 35, 52, 59, 72, 255);
  c.drawText("ARCHIVOS", wx + 18, wy + 58, 1.25, 124, 134, 152, 255, "left");
  const files = [
    ["ficha.json", false],
    ["modelo.mjs", true],
    ["vistas.jpg", false],
    ["detalle.jpg", false],
    ["NOTAS.md", false],
  ];
  files.forEach(([name, active], idx) => {
    const fy = wy + 86 + idx * 28;
    if (active) c.fillRect(wx + 6, fy - 11, sideW - 12, 22, 44, 54, 72, 255);
    c.fillRect(wx + 16, fy - 3, 6, 6, active ? 116 : 92, active ? 174 : 102, active ? 232 : 120, 255);
    c.drawText(name, wx + 29, fy, 1.45, active ? 232 : 165, active ? 238 : 174, active ? 248 : 190, 255, "left");
  });

  // Barra de pestañas
  const ex = wx + sideW + 1;
  c.fillRect(ex, wy + 34, ww - sideW - 2, 28, 22, 26, 33, 255);
  c.fillRect(ex, wy + 34, 138, 28, 26, 30, 38, 255);
  c.fillRect(ex, wy + 34, 138, 2, 114, 168, 232, 255);
  c.drawText("modelo.mjs", ex + 69, wy + 48, 1.4, 222, 228, 238, 255, "center");

  // Código real con coloreado de sintaxis sobrio
  const codeLines = [
    [[ "// Portatil 14 pulgadas - aluminio", [112, 124, 144] ]],
    [[ "const ", [196, 132, 212] ], [ "base ", [220, 226, 236] ], [ "= [312, 221, 11];", [208, 170, 118] ]],
    [[ "const ", [196, 132, 212] ], [ "tapa ", [220, 226, 236] ], [ "= 4.5;", [208, 170, 118] ]],
    [[ "const ", [196, 132, 212] ], [ "angulo ", [220, 226, 236] ], [ "= 112;", [208, 170, 118] ]],
    [[ "", [220, 226, 236] ]],
    [[ "function ", [196, 132, 212] ], [ "crearTapa", [116, 176, 234] ], [ "(col, mats) {", [212, 218, 228] ]],
    [[ "  const ", [196, 132, 212] ], [ "marco ", [220, 226, 236] ], [ "= rect(302, 189);", [152, 198, 138] ]],
    [[ "  const ", [196, 132, 212] ], [ "vidrio ", [220, 226, 236] ], [ "= panel(marco);", [116, 176, 234] ]],
    [[ "  col.", [212, 218, 228] ], [ "add", [116, 176, 234] ], [ "(mats.aluminio, tapa);", [220, 226, 236] ]],
    [[ "  col.", [212, 218, 228] ], [ "add", [116, 176, 234] ], [ "(mats.pantalla, vidrio);", [220, 226, 236] ]],
    [[ "  return ", [196, 132, 212] ], [ "col;", [220, 226, 236] ]],
    [[ "}", [212, 218, 228] ]],
    [[ "", [220, 226, 236] ]],
    [[ "export ", [196, 132, 212] ], [ "const ", [196, 132, 212] ], [ "estado ", [220, 226, 236] ], [ "= 'listo';", [152, 198, 138] ]],
  ];
  codeLines.forEach((parts, li) => {
    const ly = wy + 84 + li * 23;
    const ln = String(li + 1).padStart(2, " ");
    c.drawText(ln, ex + 26, ly, 1.45, 92, 102, 120, 255, "right");
    let tx = ex + 44;
    for (const [str, col] of parts) {
      if (!str) continue;
      c.drawText(str, tx, ly, 1.45, col[0], col[1], col[2], 255, "left");
      tx += c.measureText(str, 1.45) + 1.45;
    }
  });
  // Cursor de editor sutil
  c.fillRect(ex + 296, wy + 84 + 13 * 23 - 7, 2, 14, 124, 184, 240, 255);

  // Barra inferior de estado dentro del editor
  c.fillRect(wx + 1, wy + wh - 22, ww - 2, 21, 30, 36, 46, 255);
  c.drawText("ES - UTF-8", ex + 16, wy + wh - 11, 1.2, 138, 148, 166, 255, "left");
  c.drawText("Ln 14, Col 24", wx + ww - 18, wy + wh - 11, 1.2, 138, 148, 166, 255, "right");

  // Dock flotante inferior compacto con 7 iconos minimalistas
  const dockW = 318;
  const dockH = 44;
  const dockX = (w - dockW) / 2;
  const dockY = h - 54;
  c.fillRoundRect(dockX, dockY, dockW, dockH, 12, 26, 30, 40, 200);
  c.strokeRoundRect(dockX, dockY, dockW, dockH, 12, 1.0, 120, 130, 148, 140);
  const iconCols = [
    [96, 148, 212],
    [206, 118, 98],
    [112, 174, 138],
    [196, 166, 102],
    [134, 128, 198],
    [116, 126, 142],
    [164, 172, 186],
  ];
  iconCols.forEach((ic, idx) => {
    const ix = dockX + 16 + idx * 42;
    const iy = dockY + 7;
    c.fillRoundRect(ix, iy, 30, 30, 8, ic[0], ic[1], ic[2], 255);
    c.fillRoundRect(ix + 7, iy + 7, 16, 16, 4, 240, 244, 248, 70);
  });

  return c.toDataTexture({ srgb: true });
}

// ============================================================================
// 6. Paleta de 12 materiales físicos (exacto al límite de ficha.json)
// ============================================================================
const kbKeys = buildKeyboardLayout();
const aluTex = crearTexturaAluminio(128);
const spkTex = crearTexturaRejillaAltavoz();
const kbTex = crearTexturaTeclado(kbKeys);
const scrTex = crearTexturaPantalla();

const mats = {
  aluminio: new THREE.MeshStandardMaterial({
    name: "aluminio",
    color: 0xffffff,
    map: aluTex.map,
    roughness: 1.0,
    roughnessMap: aluTex.roughnessMap,
    metalness: 0.78,
  }),
  aluminioOscuro: new THREE.MeshStandardMaterial({
    name: "aluminioOscuro",
    color: 0x26292e,
    roughness: 0.44,
    metalness: 0.58,
  }),
  bisagraMetal: new THREE.MeshStandardMaterial({
    name: "bisagraMetal",
    color: 0x353940,
    roughness: 0.34,
    metalness: 0.78,
  }),
  teclas: new THREE.MeshStandardMaterial({
    name: "teclas",
    color: 0xffffff,
    map: kbTex,
    roughness: 0.58,
    metalness: 0.04,
  }),
  trackpadVidrio: new THREE.MeshStandardMaterial({
    name: "trackpadVidrio",
    color: 0x898f98,
    roughness: 0.34,
    metalness: 0.14,
  }),
  rejillaAltavoz: new THREE.MeshStandardMaterial({
    name: "rejillaAltavoz",
    color: 0xffffff,
    map: spkTex.map,
    roughness: 1.0,
    roughnessMap: spkTex.roughnessMap,
    metalness: 0.74,
  }),
  marcoPantalla: new THREE.MeshStandardMaterial({
    name: "marcoPantalla",
    color: 0x1a1c20,
    roughness: 0.16,
    metalness: 0.12,
  }),
  pantalla: new THREE.MeshStandardMaterial({
    name: "pantalla",
    color: 0xd8dce4,
    map: scrTex,
    emissive: 0x90949c,
    emissiveMap: scrTex,
    emissiveIntensity: 0.85,
    roughness: 0.22,
    metalness: 0.0,
  }),
  vidrioPantalla: new THREE.MeshStandardMaterial({
    name: "vidrioPantalla",
    color: 0xd8e0ea,
    roughness: 0.06,
    metalness: 0.15,
    transparent: true,
    opacity: 0.1,
    depthWrite: false,
  }),
  goma: new THREE.MeshStandardMaterial({
    name: "goma",
    color: 0x1e2024,
    roughness: 0.9,
    metalness: 0.02,
  }),
  acero: new THREE.MeshStandardMaterial({
    name: "acero",
    color: 0xc2c8d0,
    roughness: 0.24,
    metalness: 0.9,
  }),
  puertoCobre: new THREE.MeshStandardMaterial({
    name: "puertoCobre",
    color: 0xc69848,
    roughness: 0.3,
    metalness: 0.86,
  }),
};

// ============================================================================
// 7. Helpers geométricos con UV exactos
// ============================================================================
// Cuadrilátero plano en XY con UVs explícitos (u0..u1 en X, vTop..vBot en +Y..-Y)
function crearQuadXY(x0, y0, x1, y1, z, u0 = 0, vBot = 1, u1 = 1, vTop = 0) {
  const g = new THREE.BufferGeometry();
  const pos = new Float32Array([
    x0, y0, z,
    x1, y0, z,
    x1, y1, z,
    x0, y1, z,
  ]);
  const nrm = new Float32Array([
    0, 0, 1,
    0, 0, 1,
    0, 0, 1,
    0, 0, 1,
  ]);
  const uv = new Float32Array([
    u0, vBot,
    u1, vBot,
    u1, vTop,
    u0, vTop,
  ]);
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  g.setAttribute("normal", new THREE.BufferAttribute(nrm, 3));
  g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  g.setIndex([0, 1, 2, 0, 2, 3]);
  return g;
}

// Crea una tecla con faldón inclinado y cara superior ligeramente cóncava (3x3 vértices)
function addKeycapRect(col, mat, x0, x1, y0, y1, zBase, h = 1.65) {
  const taper = 0.55;
  const tx0 = x0 + taper;
  const tx1 = x1 - taper;
  const ty0 = y0 + taper;
  const ty1 = y1 - taper;
  const zTop = zBase + h;
  const dip = 0.17; // concavidad ergonómica central

  const pos = [];
  const uv = [];
  const idx = [];
  const [darkU, darkV] = [0.004, 0.004]; // esquina oscura sólida en la textura

  const pushV = (px, py, pz, u, v) => {
    pos.push(px, py, pz);
    uv.push(u, v);
    return pos.length / 3 - 1;
  };

  // Tapa cóncava 3x3 (normales hacia +Z)
  const gx = [tx0, (tx0 + tx1) / 2, tx1];
  const gy = [ty0, (ty0 + ty1) / 2, ty1];
  const topIds = [];
  for (let iy = 0; iy < 3; iy++) {
    for (let ix = 0; ix < 3; ix++) {
      const isCenter = ix === 1 && iy === 1;
      const isEdgeMid = (ix === 1) !== (iy === 1);
      const z = zTop - (isCenter ? dip : isEdgeMid ? dip * 0.45 : 0);
      const [u, v] = kbXYToUV(gx[ix], gy[iy]);
      topIds.push(pushV(gx[ix], gy[iy], z, u, v));
    }
  }
  const T = (ix, iy) => topIds[iy * 3 + ix];
  for (let iy = 0; iy < 2; iy++) {
    for (let ix = 0; ix < 2; ix++) {
      const a = T(ix, iy);
      const b = T(ix + 1, iy);
      const c = T(ix + 1, iy + 1);
      const d = T(ix, iy + 1);
      idx.push(a, b, c, a, c, d);
    }
  }

  // 4 faldones inclinados (UV fijo en zona grafito mate para que no se estiren las letras)
  const addSkirt = (ax, ay, az, bx, by, bz, cx, cy, cz, dx, dy, dz) => {
    const i0 = pushV(ax, ay, az, darkU, darkV);
    const i1 = pushV(bx, by, bz, darkU, darkV);
    const i2 = pushV(cx, cy, cz, darkU, darkV);
    const i3 = pushV(dx, dy, dz, darkU, darkV);
    idx.push(i0, i1, i2, i0, i2, i3);
  };
  // Frente (-Y)
  addSkirt(x0, y0, zBase, x1, y0, zBase, tx1, ty0, zTop, tx0, ty0, zTop);
  // Derecha (+X)
  addSkirt(x1, y0, zBase, x1, y1, zBase, tx1, ty1, zTop, tx1, ty0, zTop);
  // Atrás (+Y)
  addSkirt(x1, y1, zBase, x0, y1, zBase, tx0, ty1, zTop, tx1, ty1, zTop);
  // Izquierda (-X)
  addSkirt(x0, y1, zBase, x0, y0, zBase, tx0, ty0, zTop, tx0, ty1, zTop);

  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  col.add(mat, g);
}

// Extrusión con bisel compensado para mantener cota exterior EXACTA w×h y radio r
function extruirZExacto(w, h, r, totalH, bevel, holes = [], bevelSegs = 3, curveSegs = 12) {
  const b = Math.min(bevel, totalH * 0.4);
  const s = rectRedondeado(w - 2 * b, h - 2 * b, Math.max(0.2, r - b));
  for (const hl of holes) {
    s.holes.push(
      huecoRectRedondeado(
        hl.cx,
        hl.cy,
        hl.w + 2 * b,
        hl.h + 2 * b,
        hl.r + b
      )
    );
  }
  return extruirZ(s, totalH, b, bevelSegs, curveSegs);
}

// ============================================================================
// 8. Construcción de la base, puertos con profundidad real, teclado, trackpad
// ============================================================================
const col = crearColector();

// --- 8.1 Cuerpo inferior macizo (z = 1.4 .. 9.55 mm) ---
const lowerBodyH = TRAY_FLOOR_Z - BASE_Z0; // 8.15 mm
const lowerGeo = extruirZExacto(BASE_W - 0.6, BASE_D - 0.6, CORNER_R - 0.3, lowerBodyH, 1.35, [], 4, 14);
lowerGeo.translate(0, 0, BASE_Z0);
col.add(mats.aluminio, lowerGeo);

// --- 8.2 Cubierta superior (z = 9.55 .. 11.0 mm) con huecos para teclado y trackpad ---
const deckH = BASE_Z1 - TRAY_FLOOR_Z; // 1.45 mm
const deckGeo = extruirZExacto(
  BASE_W,
  BASE_D,
  CORNER_R,
  deckH + 0.05,
  0.32,
  [
    { cx: 0, cy: TRAY_CY, w: TRAY_W, h: TRAY_D, r: TRAY_R },
    { cx: 0, cy: PAD_CY, w: PAD_W, h: PAD_D, r: PAD_R },
  ],
  2,
  14
);
deckGeo.translate(0, 0, TRAY_FLOOR_Z - 0.05);
col.add(mats.aluminio, deckGeo);

// Pequeña muesca frontal de apertura (thumb notch) enrasada en -Y (sin sobresalir de y=-110.5)
const notch = cajaRedondeada(42.0, 3.8, 2.0, 0.8, 2);
notch.translate(0, -BASE_D / 2 + 1.9, BASE_Z1 - 0.85);
col.add(mats.aluminioOscuro, notch);

// --- 8.3 Bandeja hundida del teclado y 79 teclas ISO-ES ---
const trayShape = rectRedondeado(TRAY_W + 0.4, TRAY_D + 0.4, TRAY_R);
const trayFloor = new THREE.ShapeGeometry(trayShape, 12);
trayFloor.translate(0, TRAY_CY, TRAY_FLOOR_Z + 0.02);
col.add(mats.aluminioOscuro, trayFloor);

for (const k of kbKeys) {
  if (k.isoEnter) {
    // Dos segmentos fusionados sin hueco formando la L invertida del Intro español
    addKeycapRect(col, mats.teclas, k.x0, k.x1, k.stepY, k.y1, TRAY_FLOOR_Z + 0.02, 1.65);
    addKeycapRect(col, mats.teclas, k.stepX, k.x1, k.y0, k.stepY + 1.4, TRAY_FLOOR_Z + 0.02, 1.65);
  } else {
    addKeycapRect(col, mats.teclas, k.x0, k.x1, k.y0, k.y1, TRAY_FLOOR_Z + 0.02, 1.65);
  }
}

// --- 8.4 Panel táctil grande de vidrio mate con junta fina oscura ---
const padJunta = new THREE.ShapeGeometry(rectRedondeado(PAD_W + 0.4, PAD_D + 0.4, PAD_R), 14);
padJunta.translate(0, PAD_CY, TRAY_FLOOR_Z + 0.02);
col.add(mats.aluminioOscuro, padJunta);

const padGlass = extruirZExacto(PAD_W - 1.5, PAD_D - 1.5, PAD_R - 0.75, deckH - 0.14, 0.2, [], 2, 14);
padGlass.translate(0, PAD_CY, TRAY_FLOOR_Z + 0.04);
col.add(mats.trackpadVidrio, padGlass);

// --- 8.5 Rejillas de altavoz CNC a izquierda y derecha del teclado ---
for (const side of [-1, 1]) {
  const cx = side * SPK_X;
  const g = crearQuadXY(
    cx - SPK_W / 2,
    SPK_CY - SPK_D / 2,
    cx + SPK_W / 2,
    SPK_CY + SPK_D / 2,
    BASE_Z1 + 0.03,
    0, 1, 1, 0
  );
  col.add(mats.rejillaAltavoz, g);
}

// --- 8.6 Puertos laterales con marco metálico y profundidad real (HORIZONTALES a lo largo de Y) ---
function addPortBay(sideX, y, z, pw, ph, pr, kind) {
  const dir = Math.sign(sideX);
  const outerX = sideX - dir * 0.38; // enrasado limpio dentro de ±156.3 mm (límite ±156.5)

  // Marco perimetral metálico biselado (hueco de puerto)
  // En XY: X = ancho horizontal del puerto (pw -> será Y), Y = alto vertical (ph -> será Z)
  const collar = new THREE.Shape();
  const hw = pw / 2 + 0.55;
  const hh = ph / 2 + 0.55;
  const cr = Math.min(pr + 0.5, hw - 0.05, hh - 0.05);
  collar.moveTo(-hw + cr, -hh);
  collar.lineTo(hw - cr, -hh);
  collar.absarc(hw - cr, -hh + cr, cr, -Math.PI / 2, 0, false);
  collar.lineTo(hw, hh - cr);
  collar.absarc(hw - cr, hh - cr, cr, 0, Math.PI / 2, false);
  collar.lineTo(-hw + cr, hh);
  collar.absarc(-hw + cr, hh - cr, cr, Math.PI / 2, Math.PI, false);
  collar.lineTo(-hw, -hh + cr);
  collar.absarc(-hw + cr, -hh + cr, cr, Math.PI, Math.PI * 1.5, false);
  collar.holes.push(huecoRectRedondeado(0, 0, pw, ph, pr));

  // Orientación exacta: shape.x -> Y, shape.y -> +Z, extrusion(+Z) -> normal exterior (±X)
  const collarGeo = extruirZ(collar, 0.45, 0.08, 1, 10);
  collarGeo.rotateX(Math.PI / 2);
  collarGeo.rotateZ(dir > 0 ? Math.PI / 2 : -Math.PI / 2);
  collarGeo.translate(outerX + dir * 0.25, y, z);
  col.add(mats.bisagraMetal, collarGeo);

  // Cavidad oscura interior hundida tras el marco
  const cavGeo = extruirZExacto(pw, ph, pr, 0.3, 0.04, [], 1, 10);
  cavGeo.rotateX(Math.PI / 2);
  cavGeo.rotateZ(dir > 0 ? Math.PI / 2 : -Math.PI / 2);
  cavGeo.translate(outerX + dir * 0.16, y, z);
  col.add(mats.aluminioOscuro, cavGeo);

  if (kind === "usbc") {
    const tongue = cajaRedondeada(0.24, pw * 0.68, 0.72, 0.1, 1);
    tongue.translate(outerX + dir * 0.24, y, z);
    col.add(mats.puertoCobre, tongue);
  } else if (kind === "magsafe") {
    for (let i = -2; i <= 2; i++) {
      const pin = cilindro(0.3, 0.3, 0.22, "x", 8);
      pin.translate(outerX + dir * 0.24, y + i * 2.1, z);
      col.add(mats.puertoCobre, pin);
    }
  } else if (kind === "hdmi") {
    const tongue = cajaRedondeada(0.24, pw * 0.74, 0.85, 0.12, 1);
    tongue.translate(outerX + dir * 0.24, y, z + 0.12);
    col.add(mats.acero, tongue);
  } else if (kind === "jack") {
    const ring = cilindro(2.2, 2.2, 0.36, "x", 16);
    ring.translate(outerX + dir * 0.16, y, z);
    col.add(mats.acero, ring);
    const bore = cilindro(1.5, 1.5, 0.42, "x", 14);
    bore.translate(outerX + dir * 0.2, y, z);
    col.add(mats.aluminioOscuro, bore);
  }
}

// Lado izquierdo (-X)
const PORT_Z = 5.7;
addPortBay(-BASE_W / 2, 74, PORT_Z, 13.8, 3.2, 1.5, "magsafe");
addPortBay(-BASE_W / 2, 49, PORT_Z, 8.8, 3.0, 1.4, "usbc");
addPortBay(-BASE_W / 2, 28, PORT_Z, 8.8, 3.0, 1.4, "usbc");
addPortBay(-BASE_W / 2, 7, PORT_Z, 4.2, 4.2, 2.0, "jack");

// Lado derecho (+X)
addPortBay(BASE_W / 2, 68, PORT_Z, 14.5, 4.4, 0.8, "hdmi");
addPortBay(BASE_W / 2, 42, PORT_Z, 8.8, 3.0, 1.4, "usbc");
addPortBay(BASE_W / 2, 14, PORT_Z, 24.5, 2.2, 0.9, "sd");

// --- 8.7 Patas de goma y tornillos inferiores (z = 0 exacto) ---
const FOOT_POS = [
  [-124, -84],
  [124, -84],
  [-124, 84],
  [124, 84],
];
for (const [fx, fy] of FOOT_POS) {
  // Anillo exterior de aluminio mecanizado
  const ring = cilindro(9.6, 9.2, 0.45, "z", 24);
  ring.translate(fx, fy, BASE_Z0 - 0.15);
  col.add(mats.aluminioOscuro, ring);
  // Almohadilla de goma mate asentada en z = 0.0
  const pad = cilindro(8.2, 8.6, FOOT_H, "z", 24);
  pad.translate(fx, fy, FOOT_H / 2);
  col.add(mats.goma, pad);
}

// 8 tornillos inferiores avellanados (acero satinado)
const SCREW_POS = [
  [-136, -96], [0, -98], [136, -96],
  [-136, 0], [136, 0],
  [-136, 94], [0, 96], [136, 94],
];
for (const [sx, sy] of SCREW_POS) {
  const sc = cilindro(1.45, 1.45, 0.24, "z", 12);
  sc.translate(sx, sy, BASE_Z0 - 0.04);
  col.add(mats.acero, sc);
  const slot = cajaRedondeada(1.3, 0.28, 0.14, 0.04, 1);
  slot.translate(sx, sy, BASE_Z0 - 0.12);
  col.add(mats.aluminioOscuro, slot);
}

// Rejillas traseras de ventilación (discretas bajo la bisagra)
const ventBar = cajaRedondeada(216, 4.2, 1.6, 0.6, 1);
ventBar.translate(0, 103.5, 9.2);
col.add(mats.aluminioOscuro, ventBar);

// --- 8.8 Bisagra cilíndrica continua (sin hueco a la vista) ---
const hingeBarrel = cilindro(HINGE_R, HINGE_R, HINGE_W, "x", 28);
hingeBarrel.translate(0, HINGE_Y, HINGE_Z);
col.add(mats.bisagraMetal, hingeBarrel);

for (const side of [-1, 1]) {
  const endCap = cilindro(HINGE_R + 0.18, HINGE_R + 0.18, 4.2, "x", 24);
  endCap.translate(side * (HINGE_W / 2 - 2.1), HINGE_Y, HINGE_Z);
  col.add(mats.aluminioOscuro, endCap);
}

// ============================================================================
// 9. Tapa de aluminio (4,5 mm) con marco negro, pantalla encendida, vidrio y cámara
// ============================================================================
function addLidMesh(mat, geom) {
  const g = geom.clone ? geom : geom;
  // Centro de la tapa justo alineado con la bisagra para que no haya holgura ni cruce
  g.translate(0, 2.0, -LID_T * 0.5 + 0.2);
  g.rotateX(LID_ROT_X);
  g.translate(0, HINGE_Y, HINGE_Z);
  col.add(mat, g);
}

// Carcasa trasera de aluminio arenado (4.5 mm espesor exacto)
const lidShell = extruirZExacto(LID_W, LID_H, LID_CORNER_R, LID_T, 0.95, [], 4, 14);
lidShell.translate(0, LID_H / 2, 0);
addLidMesh(mats.aluminio, lidShell);

// Marco negro fino de pantalla (vidrio perimetral oscuro, nunca negro absoluto)
const bezelGeo = extruirZExacto(LID_W - 6.0, LID_H - 6.0, LID_CORNER_R - 2.5, 0.38, 0.08, [], 2, 12);
bezelGeo.translate(0, LID_H / 2, LID_T - 0.18);
addLidMesh(mats.marcoPantalla, bezelGeo);

// Panel activo de pantalla: exacto 302×189 mm, material llamado "pantalla"
const scrGeo = crearQuadXY(
  -SCREEN_W / 2,
  SCREEN_Y_BOT,
  SCREEN_W / 2,
  SCREEN_Y_TOP,
  LID_T + 0.26,
  0, 1, 1, 0
);
addLidMesh(mats.pantalla, scrGeo);

// Cristal protector sutil con reflejo especular sobre la pantalla y el marco
const glassGeo = crearQuadXY(
  -(LID_W - 6.8) / 2,
  3.6,
  (LID_W - 6.8) / 2,
  LID_H - 3.6,
  LID_T + 0.42,
  0, 1, 1, 0
);
addLidMesh(mats.vidrioPantalla, glassGeo);

// Cámara diminuta centrada en el marco superior
const camY = (SCREEN_Y_TOP + LID_H - 3.0) / 2;
const camRing = cilindro(2.2, 2.2, 0.22, "z", 16);
camRing.translate(0, camY, LID_T + 0.21);
addLidMesh(mats.aluminioOscuro, camRing);
const camLens = cilindro(1.15, 1.15, 0.26, "z", 14);
camLens.translate(0, camY, LID_T + 0.23);
addLidMesh(mats.acero, camLens);

// ============================================================================
// 10. Escena, nodo body y exportación GLB (maxTextureSize 1024)
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 1024 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);
