// componentes/arduino-uno-r4-wifi/modelo.mjs
// Arduino Uno R4 WiFi procedural: contorno Uno R3 (68.6x53.3x1.6 mm), USB-C hueco,
// jack DC hueco, módulo ESP32-S3-MINI-1 con blindaje grabado y antena de pista,
// matriz LED 12x8 real, Renesas RA4M1 LQFP-64, conector Qwiic 4 pines,
// 31 tiras hembra huecas, ICSP 2x3, botón RESET móvil y 4 LEDs.
// Unidades: mm. Origen: centro de la placa, cara inferior z = 0. Componentes en +Z, USB-C en -X.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPista,
  addVia,
  addSoldadura,
  addResistorSMD,
  addCapacitorSMD,
  addLedSMD,
  addSOT223,
  rectRedondeado,
  revolucionZ,
  cilindro,
  cajaRedondeada,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(dir, "ficha.json"), "utf8"));

const [PCB_W, PCB_H, PCB_T] = FICHA.medidas.placa; // [68.6, 53.3, 1.6]
const Z_BACK = 0.0;
const Z_TOP = PCB_T;
const HEADER_H = 8.5;

const HOLES = FICHA.medidas.agujeros.map(([x, y]) => ({
  x,
  y,
  r: FICHA.medidas.agujero_diametro / 2,
  padR: 2.45,
}));

function loadRgbaTexture(fileName, width, height) {
  const buf = readFileSync(join(dir, fileName));
  const data = new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength);
  const tex = new THREE.DataTexture(data, width, height, THREE.RGBAFormat);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.flipY = false;
  tex.wrapS = THREE.ClampToEdgeWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  return tex;
}

const pcbTopTex = loadRgbaTexture("pcb_top.rgba", 896, 696);
const chipTex = loadRgbaTexture("chip.rgba", 256, 256);
const espTex = loadRgbaTexture("esp.rgba", 256, 256);

const baseMats = crearMaterialesElectronica({
  pcbColor: 0x0a5866,
  traceColor: 0x167485,
});
baseMats.pcbMask.roughness = 0.55;

// Limitar mallas totales <= 24 (exactamente 20 con boton_reset incluido)
const mats = {
  ...baseMats,
  pcbTopTex: new THREE.MeshStandardMaterial({ name: "pcbTopTex", map: pcbTopTex, roughness: 0.55, metalness: 0.08 }),
  chipTex: new THREE.MeshStandardMaterial({ name: "chipTex", map: chipTex, roughness: 0.48, metalness: 0.06 }),
  espTex: new THREE.MeshStandardMaterial({ name: "espTex", map: espTex, roughness: 0.32, metalness: 0.72 }),
  brass: new THREE.MeshStandardMaterial({ name: "brass", color: 0xc59a45, roughness: 0.28, metalness: 0.88 }),
  matrixRed: new THREE.MeshStandardMaterial({
    name: "matrixRed",
    color: 0xb91c1c,
    emissive: 0x991b1b,
    emissiveIntensity: 0.18,
    roughness: 0.28,
    metalness: 0.05,
  }),
  resetWhite: new THREE.MeshStandardMaterial({ name: "resetWhite", color: 0xe6e8eb, roughness: 0.44, metalness: 0.04 }),
  inductorGrey: new THREE.MeshStandardMaterial({ name: "inductorGrey", color: 0x626a73, roughness: 0.62, metalness: 0.25 }),
  led_on: new THREE.MeshStandardMaterial({ name: "led_on", color: 0x22c55e, emissive: 0x16a34a, emissiveIntensity: 0.35, roughness: 0.25, metalness: 0.05 }),
  led_l: new THREE.MeshStandardMaterial({ name: "led_l", color: 0xf59e0b, emissive: 0xd97706, emissiveIntensity: 0.35, roughness: 0.25, metalness: 0.05 }),
  led_tx: new THREE.MeshStandardMaterial({ name: "led_tx", color: 0xf59e0b, emissive: 0xd97706, emissiveIntensity: 0.2, roughness: 0.25, metalness: 0.05 }),
  led_rx: new THREE.MeshStandardMaterial({ name: "led_rx", color: 0xf59e0b, emissive: 0xd97706, emissiveIntensity: 0.2, roughness: 0.25, metalness: 0.05 }),
};

const colBody = crearColector();
const colReset = crearColector();

function boxAt(col, mat, w, d, h, x, y, zCenter) {
  const g = new THREE.BoxGeometry(w, d, h);
  g.translate(x, y, zCenter);
  col.add(mat, g);
}

function unoShape() {
  const hw = PCB_W / 2;
  const hh = PCB_H / 2;
  const s = new THREE.Shape();
  s.moveTo(-hw, -hh);
  s.lineTo(hw - 2.5, -hh);
  s.lineTo(hw, -hh + 2.5);
  s.lineTo(hw, 10.5);
  s.lineTo(hw - 2.5, 13.0);
  s.lineTo(hw - 2.5, hh - 1.5);
  s.lineTo(hw - 4.0, hh);
  s.lineTo(-hw, hh);
  s.closePath();
  return s;
}

function buildPcb() {
  const shape = unoShape();
  for (const h of HOLES) {
    const hole = new THREE.Path();
    hole.absarc(h.x, h.y, h.r, 0, Math.PI * 2, true);
    shape.holes.push(hole);
  }
  const core = new THREE.ExtrudeGeometry(shape, { depth: PCB_T - 0.1, bevelEnabled: false, curveSegments: 8 });
  core.translate(0, 0, 0.05);
  colBody.add(mats.pcbEdge, core);

  const bot = new THREE.ExtrudeGeometry(shape, { depth: 0.05, bevelEnabled: false, curveSegments: 8 });
  colBody.add(mats.pcbMask, bot);

  const topEdge = new THREE.ExtrudeGeometry(shape, { depth: 0.048, bevelEnabled: false, curveSegments: 8 });
  topEdge.translate(0, 0, Z_TOP - 0.05);
  colBody.add(mats.pcbMask, topEdge);

  const topGeo = new THREE.ShapeGeometry(shape, 8);
  const pos = topGeo.attributes.position;
  const uv = new Float32Array(pos.count * 2);
  for (let i = 0; i < pos.count; i++) {
    uv[i * 2] = (pos.getX(i) + PCB_W / 2) / PCB_W;
    uv[i * 2 + 1] = (PCB_H / 2 - pos.getY(i)) / PCB_H;
  }
  topGeo.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  topGeo.translate(0, 0, Z_TOP);
  colBody.add(mats.pcbTopTex, topGeo);

  for (const h of HOLES) {
    const padTop = new THREE.RingGeometry(h.r, h.padR, 20);
    padTop.translate(h.x, h.y, Z_TOP + 0.022);
    colBody.add(mats.solderSilver, padTop);

    const padBot = new THREE.RingGeometry(h.r, h.padR, 20);
    padBot.rotateX(Math.PI);
    padBot.translate(h.x, h.y, Z_BACK - 0.022);
    colBody.add(mats.solderSilver, padBot);

    const wall = new THREE.CylinderGeometry(h.r, h.r, PCB_T, 20, 1, true);
    wall.rotateX(Math.PI / 2);
    wall.setIndex(Array.from(wall.index.array).reverse());
    wall.computeVertexNormals();
    wall.translate(h.x, h.y, PCB_T / 2);
    colBody.add(mats.pcbEdge, wall);
  }
}

// USB-C hueco con carcasa ovalada real y lengüeta horizontal
function buildUsbC() {
  const cx = -32.0;
  const cy = 11.4;
  const len = 7.5;
  const wid = 9.0;
  const h = 3.2;
  const xMin = cx - len / 2;
  const zMid = Z_TOP + h / 2;

  // Carcasa exterior estadio extruida a lo largo de X
  const outer = rectRedondeado(wid, h, 1.35);
  const inner = rectRedondeado(wid - 0.72, h - 0.72, 1.0);
  outer.holes.push(inner);
  const shell = new THREE.ExtrudeGeometry(outer, { depth: len, bevelEnabled: false, curveSegments: 10 });
  shell.rotateY(Math.PI / 2);
  shell.rotateX(Math.PI / 2);
  shell.translate(xMin, cy, zMid);
  colBody.add(mats.aluminumCap, shell);

  // Tapa trasera y fondo oscuro interior
  boxAt(colBody, mats.aluminumCap, 0.4, wid - 0.4, h - 0.4, xMin + len - 0.2, cy, zMid);
  boxAt(colBody, mats.cavityDark, len - 1.2, wid - 1.1, h - 1.1, cx + 0.35, cy, zMid);

  // Lengüeta interior negra con contactos dorados
  boxAt(colBody, mats.darkPlastic, 5.2, 6.4, 0.65, cx - 0.2, cy, zMid);
  for (let i = -3; i <= 3; i++) {
    boxAt(colBody, mats.brass, 4.2, 0.32, 0.14, cx - 0.5, cy + i * 0.75, zMid + 0.38);
  }
  // Anclajes soldados
  for (const sy of [-wid / 2 - 0.25, wid / 2 + 0.25]) {
    boxAt(colBody, mats.solderSilver, 2.0, 0.7, 0.28, cx + 0.8, cy + sy, Z_TOP + 0.14);
  }
}

function buildDcJack() {
  const cx = -29.4;
  const cy = -19.0;
  const len = 13.5;
  const wid = 9.0;
  const h = 10.9;
  const xMin = cx - len / 2;

  boxAt(colBody, mats.darkPlastic, len - 3.6, wid, h, cx + 1.8, cy, Z_TOP + h / 2);
  const faceShape = rectRedondeado(wid, h, 0.4);
  const bore = new THREE.Path();
  bore.absarc(0, -0.2, 3.25, 0, Math.PI * 2, true);
  faceShape.holes.push(bore);
  const collar = new THREE.ExtrudeGeometry(faceShape, { depth: 3.8, bevelEnabled: false, curveSegments: 20 });
  collar.rotateY(Math.PI / 2);
  collar.rotateX(Math.PI / 2);
  collar.translate(xMin, cy, Z_TOP + h / 2);
  colBody.add(mats.darkPlastic, collar);

  const backDisc = new THREE.CircleGeometry(3.2, 20);
  backDisc.rotateY(-Math.PI / 2);
  backDisc.translate(xMin + 3.6, cy, Z_TOP + h / 2 - 0.2);
  colBody.add(mats.cavityDark, backDisc);

  const pin = cilindro(0.95, 0.95, 6.2, "x", 16);
  pin.translate(xMin + 4.3, cy, Z_TOP + h / 2 - 0.2);
  colBody.add(mats.solderSilver, pin);
  const pinTip = new THREE.SphereGeometry(0.95, 14, 10);
  pinTip.translate(xMin + 1.2, cy, Z_TOP + h / 2 - 0.2);
  colBody.add(mats.solderSilver, pinTip);

  for (const [px, py] of [[cx + 5.8, cy], [cx - 0.5, cy], [cx + 2.0, cy - 3.8]]) {
    addSoldadura(colBody, mats.solderSilver, { x: px, y: py, z: Z_BACK, rBase: 1.05, rTop: 0.45, height: 0.8, face: "bot", segs: 10 });
  }
}

// Módulo ESP32-S3-MINI-1 abajo a la izquierda, junto al jack (x 0..20, y 13..29 -> cx=-24.3, cy=-5.65)
// Con la antena negra hacia el borde izquierdo (-X)
function buildEsp32S3Module() {
  const cx = -24.3;
  const cy = -5.65;
  const modW = 19.6; // X (-34.1 .. -14.5)
  const modD = 15.6; // Y (-13.45 .. 2.15)
  const pcbH = 0.85;
  const shieldW = 12.6;
  const shieldH = 1.75;

  // PCB base oscura del módulo
  boxAt(colBody, mats.icBlack, modW, modD, pcbH, cx, cy, Z_TOP + pcbH / 2);

  // Blindaje metálico satinado (parte derecha)
  const shX = cx + (modW - shieldW) / 2 - 0.2;
  const shGeo = cajaRedondeada(shieldW - 0.4, modD - 0.6, shieldH, 0.16, 1);
  shGeo.translate(shX, cy, Z_TOP + pcbH + shieldH / 2);
  colBody.add(mats.aluminumCap, shGeo);

  // Etiqueta láser superior del blindaje (esp.rgba, flipV)
  const lblGeo = new THREE.PlaneGeometry(shieldW - 1.2, modD - 1.6);
  const uv = lblGeo.attributes.uv;
  for (let i = 0; i < uv.count; i++) uv.setY(i, 1.0 - uv.getY(i));
  lblGeo.translate(shX, cy, Z_TOP + pcbH + shieldH + 0.02);
  colBody.add(mats.espTex, lblGeo);

  // Antena negra en la zona izquierda del módulo, hacia el borde -X
  const antX = cx - modW / 2 + 3.2;
  boxAt(colBody, mats.cavityDark, 5.4, modD - 1.0, 0.35, antX, cy, Z_TOP + pcbH + 0.175);
  for (let i = 0; i < 4; i++) {
    const ay = cy - 4.8 + i * 3.2;
    boxAt(colBody, mats.darkPlastic, 3.8, 0.55, 0.12, antX - 0.2, ay, Z_TOP + pcbH + 0.4);
  }

  // Pads / castellations metálicos arriba y abajo del módulo
  for (let i = 0; i < 7; i++) {
    const px = shX - shieldW / 2 + 1.1 + i * 1.7;
    boxAt(colBody, mats.solderSilver, 0.6, 0.45, 0.72, px, cy - modD / 2 - 0.08, Z_TOP + 0.36);
    boxAt(colBody, mats.solderSilver, 0.6, 0.45, 0.72, px, cy + modD / 2 + 0.08, Z_TOP + 0.36);
  }
}

// Matriz 12 x 8 LED roja inclinada (centro x=47, y=19 -> cx=12.7, cy=-7.65, ~28x18 mm)
function buildLedMatrix12x8() {
  const cx = 12.7;
  const cy = -7.65;
  const cols = 12;
  const rows = 8;
  const px = 2.28;
  const py = 2.12;
  const tilt = Math.PI / 4; // LEDs SMD inclinados a 45°

  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const x = cx + (c - (cols - 1) / 2) * px;
      const y = cy + ((rows - 1) / 2 - r) * py;
      const base = new THREE.BoxGeometry(1.45, 0.96, 0.38);
      base.rotateZ(tilt);
      base.translate(x, y, Z_TOP + 0.19);
      colBody.add(mats.silkWhite, base);
      const lens = new THREE.BoxGeometry(0.95, 0.76, 0.28);
      lens.rotateZ(tilt);
      lens.translate(x, y, Z_TOP + 0.48);
      colBody.add(mats.matrixRed, lens);
    }
  }
}

// Renesas RA4M1 LQFP-64 recto arriba a la derecha (x=54, y=36 -> cx=19.7, cy=9.35)
function buildRenesasRA4M1() {
  const cx = 19.7;
  const cy = 9.35;
  const body = 8.0;
  const h = 1.05;
  const pitch = 0.44;

  const bGeo = cajaRedondeada(body, body, h, 0.14, 1);
  bGeo.translate(cx, cy, Z_TOP + 0.12 + h / 2);
  colBody.add(mats.icBlack, bGeo);

  const lblGeo = new THREE.PlaneGeometry(body - 0.7, body - 0.7);
  const uv = lblGeo.attributes.uv;
  for (let i = 0; i < uv.count; i++) uv.setY(i, 1.0 - uv.getY(i));
  lblGeo.translate(cx, cy, Z_TOP + 0.12 + h + 0.015);
  colBody.add(mats.chipTex, lblGeo);

  for (let side = 0; side < 4; side++) {
    const a = side * (Math.PI / 2);
    const cos = Math.cos(a);
    const sin = Math.sin(a);
    for (let i = 0; i < 16; i++) {
      const along = (i - 7.5) * pitch;
      const lx = body / 2 + 0.45;
      const px = cx + lx * cos - along * sin;
      const py = cy + lx * sin + along * cos;
      const leg = new THREE.BoxGeometry(0.9, 0.22, 0.14);
      leg.rotateZ(a);
      leg.translate(px, py, Z_TOP + 0.1);
      colBody.add(mats.solderSilver, leg);
    }
  }
}

// Conector Qwiic JST-SH de 4 pines blanco hueco en +X (x=66, y=14 -> cx=31.7, cy=-12.65)
function buildQwiic() {
  const cx = 31.7;
  const cy = -12.65;
  const w = 4.6;
  const d = 6.2;
  const h = 3.0;
  // Base y paredes (boca mira a +X)
  boxAt(colBody, mats.silkWhite, w, d, 0.65, cx, cy, Z_TOP + 0.325);
  boxAt(colBody, mats.silkWhite, w, d, 0.65, cx, cy, Z_TOP + h - 0.325);
  boxAt(colBody, mats.silkWhite, w, 0.7, h, cx, cy + d / 2 - 0.35, Z_TOP + h / 2);
  boxAt(colBody, mats.silkWhite, w, 0.7, h, cx, cy - d / 2 + 0.35, Z_TOP + h / 2);
  boxAt(colBody, mats.silkWhite, 0.8, d, h, cx - w / 2 + 0.4, cy, Z_TOP + h / 2);
  boxAt(colBody, mats.cavityDark, w - 1.2, d - 1.6, h - 1.4, cx + 0.2, cy, Z_TOP + h / 2);
  for (let i = 0; i < 4; i++) {
    boxAt(colBody, mats.brass, 2.8, 0.26, 0.26, cx + 0.4, cy + (i - 1.5) * 1.0, Z_TOP + 1.2);
  }
}

function buildHeaders() {
  const pins = Object.entries(FICHA.pines).map(([, info]) => [info.en[0], info.en[1], true]);
  pins.push([-6.3, -24.1, false]);
  const cellW = 2.5;
  const mouthHole = 1.18;
  const wallT = (cellW - mouthHole) / 2;
  const shroudH = HEADER_H - 2.4;
  const zMouth = Z_TOP + HEADER_H;
  const zShroudMid = Z_TOP + 2.4 + shroudH / 2;
  const off = mouthHole / 2 + wallT / 2;

  for (const [px, py, hasPin] of pins) {
    boxAt(colBody, mats.darkPlastic, cellW, cellW, 2.4, px, py, Z_TOP + 1.2);
    boxAt(colBody, mats.darkPlastic, cellW, wallT, shroudH, px, py + off, zShroudMid);
    boxAt(colBody, mats.darkPlastic, cellW, wallT, shroudH, px, py - off, zShroudMid);
    boxAt(colBody, mats.darkPlastic, wallT, mouthHole, shroudH, px - off, py, zShroudMid);
    boxAt(colBody, mats.darkPlastic, wallT, mouthHole, shroudH, px + off, py, zShroudMid);
    boxAt(colBody, mats.cavityDark, mouthHole - 0.08, mouthHole - 0.08, 0.35, px, py, zMouth - 4.2);
    boxAt(colBody, mats.solderSilver, 0.66, 0.16, 4.6, px, py + 0.34, zMouth - 2.45);
    boxAt(colBody, mats.solderSilver, 0.66, 0.16, 4.6, px, py - 0.34, zMouth - 2.45);
    if (hasPin) {
      boxAt(colBody, mats.solderSilver, 0.62, 0.34, 3.6, px, py, Z_BACK - 0.3);
      addSoldadura(colBody, mats.solderSilver, { x: px, y: py, z: Z_BACK, rBase: 0.88, rTop: 0.34, height: 0.76, face: "bot", segs: 8 });
    }
  }
}

function buildICSP(cx, cy) {
  const strip = cajaRedondeada(5.0, 7.5, 2.5, 0.16, 1);
  strip.translate(cx, cy, Z_TOP + 1.25);
  colBody.add(mats.darkPlastic, strip);
  for (const dx of [-1.27, 1.27]) {
    for (const dy of [-2.54, 0, 2.54]) {
      const px = cx + dx;
      const py = cy + dy;
      boxAt(colBody, mats.solderSilver, 0.64, 0.64, 5.8, px, py, Z_TOP + 2.6);
      const tip = new THREE.ConeGeometry(0.45, 0.55, 4);
      tip.rotateX(Math.PI / 2);
      tip.rotateZ(Math.PI / 4);
      tip.translate(px, py, Z_TOP + 5.75);
      const nonIdx = tip.toNonIndexed();
      nonIdx.computeVertexNormals();
      colBody.add(mats.solderSilver, nonIdx);
      addSoldadura(colBody, mats.solderSilver, { x: px, y: py, z: Z_BACK, rBase: 0.85, rTop: 0.4, height: 0.68, face: "bot", segs: 10 });
    }
  }
}

function buildResetButton() {
  // Botón blanco en x=6, y=50 -> cx=-28.3, cy=23.35
  const rx = -28.3;
  const ry = 23.35;
  const rw = 5.0;
  const rd = 4.0;
  const baseH = 1.65;
  const btnR = 1.32;
  boxAt(colBody, mats.darkPlastic, rw, rd, baseH * 0.55, rx, ry, Z_TOP + baseH * 0.275);
  const s = rectRedondeado(rw - 0.1, rd - 0.1, 0.22);
  const h = new THREE.Path();
  h.absarc(0, 0, btnR + 0.22, 0, Math.PI * 2, true);
  s.holes.push(h);
  const cap = new THREE.ExtrudeGeometry(s, { depth: 0.78, bevelEnabled: false, curveSegments: 18 });
  cap.translate(rx, ry, Z_TOP + baseH * 0.55 - 0.04);
  colBody.add(mats.aluminumCap, cap);

  const plunger = revolucionZ([
    [0.01, Z_TOP + baseH + 0.2],
    [btnR, Z_TOP + baseH + 0.2],
    [btnR, Z_TOP + baseH + 2.05],
    [btnR - 0.2, Z_TOP + baseH + 2.25],
    [0.01, Z_TOP + baseH + 2.25],
  ], 20);
  plunger.translate(rx, ry, 0);
  colReset.add(mats.resetWhite, plunger);
}

// Tira 2x3 tumbada (acodada) en x=18, y=41 -> cx=-16.3, cy=14.35 (pines mirando a -Y para despejar SCL/SDA)
function buildESPDebugHeader(cx, cy) {
  const strip = cajaRedondeada(7.5, 2.5, 5.0, 0.14, 1);
  strip.translate(cx, cy, Z_TOP + 2.5);
  colBody.add(mats.darkPlastic, strip);
  for (const dx of [-2.54, 0, 2.54]) {
    for (const dz of [1.27, 3.81]) {
      boxAt(colBody, mats.solderSilver, 0.64, 5.8, 0.64, cx + dx, cy - 2.6, Z_TOP + dz);
      addSoldadura(colBody, mats.solderSilver, { x: cx + dx, y: cy, z: Z_BACK, rBase: 0.8, rTop: 0.36, height: 0.65, face: "bot", segs: 8 });
    }
  }
}

// Tira de 3 pines en x=19, y=3 -> cx=-15.3, cy=-23.65 (visual, sin alterar ficha.pines)
function buildStrip3(cx, cy) {
  const strip = cajaRedondeada(7.6, 2.5, 2.5, 0.14, 1);
  strip.translate(cx, cy, Z_TOP + 1.25);
  colBody.add(mats.darkPlastic, strip);
  for (const dx of [-2.54, 0, 2.54]) {
    boxAt(colBody, mats.solderSilver, 0.64, 0.64, 5.8, cx + dx, cy, Z_TOP + 2.6);
    addSoldadura(colBody, mats.solderSilver, { x: cx + dx, y: cy, z: Z_BACK, rBase: 0.8, rTop: 0.36, height: 0.65, face: "bot", segs: 8 });
  }
}

function buildDiscreteAndBottom() {
  addLedSMD(colBody, mats, { x: -4.2, y: 12.2, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_l });
  addLedSMD(colBody, mats, { x: -4.2, y: 9.2, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_tx });
  addLedSMD(colBody, mats, { x: -4.2, y: 6.2, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_rx });
  addLedSMD(colBody, mats, { x: -4.2, y: 3.2, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_on });

  // Bobina gris en x=29, y=17 -> cx=-5.3, cy=-9.65
  const bob = cajaRedondeada(6.6, 6.6, 3.0, 0.3, 1);
  bob.translate(-5.3, -9.65, Z_TOP + 1.5);
  colBody.add(mats.inductorGrey, bob);
  boxAt(colBody, mats.solderSilver, 6.7, 1.2, 0.45, -5.3, -6.95, Z_TOP + 0.22);
  boxAt(colBody, mats.solderSilver, 6.7, 1.2, 0.45, -5.3, -12.35, Z_TOP + 0.22);

  // Buck / regulador SOT-223 cerca del jack y la bobina
  addSOT223(colBody, mats, { x: -13.5, y: -17.8, z: Z_TOP, face: "top", rotZ: Math.PI / 2 });

  // ICSP derecho en x=65, y=28 -> cx=30.7, cy=1.35
  buildICSP(30.7, 1.35);
  // Tira 2x3 tumbada en x=18, y=41 -> cx=-16.3, cy=14.35
  buildESPDebugHeader(-16.3, 14.35);
  // Tira de 3 pines en x=19, y=3 -> cx=-15.3, cy=-23.65
  buildStrip3(-15.3, -23.65);

  // Punto pin 1 junto al ICSP y junto al RA4M1
  const dotIcsp = new THREE.CircleGeometry(0.45, 10);
  dotIcsp.translate(27.0, -1.19, Z_TOP + 0.032);
  colBody.add(mats.silkWhite, dotIcsp);
  const dotMcu = new THREE.CircleGeometry(0.32, 10);
  dotMcu.translate(14.8, 14.2, Z_TOP + 0.032);
  colBody.add(mats.silkWhite, dotMcu);
  buildQwiic();

  for (const [sx, sy, r] of [
    [-25.5, 4.5, 0], [-25.5, 9.5, 0],
    [1.0, 9.0, 0], [5.5, 9.0, 0], [10.0, 9.0, 0], [-5.3, -15.5, 0],
  ]) {
    addCapacitorSMD(colBody, mats, { x: sx, y: sy, z: Z_TOP, face: "top", rotZ: r, size: "0805" });
  }
  for (const [sx, sy, r] of [
    [-1.2, 12.2, 0], [-1.2, 9.2, 0], [-1.2, 6.2, 0], [-1.2, 3.2, 0],
  ]) {
    addResistorSMD(colBody, mats, { x: sx, y: sy, z: Z_TOP, face: "top", rotZ: r, size: "0805" });
  }

  for (let i = 0; i < 8; i++) {
    const x = -14.0 + i * 5.8;
    addPista(colBody, mats.pcbTrace, [[x, 22.0], [x, 8.0], [x + 2.5, 1.5]], { z: Z_BACK, width: 0.3, face: "bot" });
    addPista(colBody, mats.pcbTrace, [[x, -22.0], [x, -9.0], [x - 2.0, -2.5]], { z: Z_BACK, width: 0.3, face: "bot" });
  }
  for (const [vx, vy] of [
    [-12, 14], [0, 14], [12, 14], [22, 12],
    [-8, -12], [6, -12], [18, -12], [24, -10],
  ]) {
    addVia(colBody, mats, { x: vx, y: vy, zBack: Z_BACK, zFront: Z_TOP });
  }
}

buildPcb();
buildUsbC();
buildDcJack();
buildEsp32S3Module();
buildLedMatrix12x8();
buildRenesasRA4M1();
buildHeaders();
buildResetButton();
buildDiscreteAndBottom();

const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));
scene.add(colReset.buildGroup("boton_reset"));

for (const [name, info] of Object.entries(FICHA.pines)) {
  const n = new THREE.Object3D();
  n.name = `pin_${name}`;
  n.position.set(...info.en);
  scene.add(n);
}
for (const [name, info] of Object.entries(FICHA.marcas)) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...info.en);
  scene.add(m);
}

const outPath = join(dir, "modelo.glb");
const bytes = await exportarGLB(scene, outPath);
console.log(`arduino-uno-r4-wifi: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
