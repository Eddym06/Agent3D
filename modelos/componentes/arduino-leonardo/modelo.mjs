// componentes/arduino-leonardo/modelo.mjs
// Arduino Leonardo procedural: contorno Uno R3 (68.6x53.3x1.6 mm), Micro-USB hueco,
// jack DC hueco, ATMEGA32U4-AU TQFP-44 a 45° con etiqueta láser, 31 tiras hembra huecas,
// un ICSP 2x3, pulsador RESET móvil, 4 LEDs y serigrafía nítida.
// Unidades: mm. Origen: centro de la placa, cara inferior z = 0. Componentes en +Z, Micro-USB en -X.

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
  addSOIC,
  addSOT223,
  addCristalHC49,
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

const baseMats = crearMaterialesElectronica({
  pcbColor: 0x0a5866,
  traceColor: 0x167485,
});
baseMats.pcbMask.roughness = 0.55;

const mats = {
  ...baseMats,
  pcbTopTex: new THREE.MeshStandardMaterial({ name: "pcbTopTex", map: pcbTopTex, roughness: 0.55, metalness: 0.08 }),
  chipTex: new THREE.MeshStandardMaterial({ name: "chipTex", map: chipTex, roughness: 0.48, metalness: 0.06 }),
  brass: new THREE.MeshStandardMaterial({ name: "brass", color: 0xc59a45, roughness: 0.28, metalness: 0.88 }),
  fuseGreen: new THREE.MeshStandardMaterial({ name: "fuseGreen", color: 0x2a7a48, roughness: 0.42, metalness: 0.08 }),
  resetRed: new THREE.MeshStandardMaterial({ name: "resetRed", color: 0xd9483b, roughness: 0.42, metalness: 0.05 }),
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

// Contorno real del Uno/Leonardo con escalón en el lado +X
function unoShape() {
  const hw = PCB_W / 2; // 34.3
  const hh = PCB_H / 2; // 26.65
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
  bot.translate(0, 0, 0.0);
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

// Micro-USB hueco en -X, y = 11.4 (sobresale ~1.5 mm)
function buildMicroUSB() {
  const cx = -32.0;
  const cy = 11.4;
  const len = 7.5;
  const wid = 8.0;
  const h = 3.0;
  const t = 0.36;
  const xMin = cx - len / 2;
  const z0 = Z_TOP;
  const z1 = z0 + h;

  boxAt(colBody, mats.aluminumCap, len, wid, t, cx, cy, z1 - t / 2);
  boxAt(colBody, mats.aluminumCap, len, wid, t, cx, cy, z0 + t / 2);
  boxAt(colBody, mats.aluminumCap, len, t, h - t * 2, cx, cy + wid / 2 - t / 2, z0 + h / 2);
  boxAt(colBody, mats.aluminumCap, len, t, h - t * 2, cx, cy - wid / 2 + t / 2, z0 + h / 2);
  boxAt(colBody, mats.aluminumCap, t, wid, h, cx + len / 2 - t / 2, cy, z0 + h / 2);

  // Labio frontal
  boxAt(colBody, mats.aluminumCap, 0.32, wid + 0.4, 0.28, xMin + 0.14, cy, z1 + 0.08);
  boxAt(colBody, mats.aluminumCap, 0.32, wid + 0.4, 0.28, xMin + 0.14, cy, z0 + 0.08);
  boxAt(colBody, mats.aluminumCap, 0.32, 0.28, h + 0.18, xMin + 0.14, cy + wid / 2 + 0.05, z0 + h / 2);
  boxAt(colBody, mats.aluminumCap, 0.32, 0.28, h + 0.18, xMin + 0.14, cy - wid / 2 - 0.05, z0 + h / 2);

  // Cavidad oscura + lengüeta con 5 contactos dorados
  boxAt(colBody, mats.cavityDark, len - 0.8, wid - t * 2 - 0.1, h - t * 2 - 0.1, cx + 0.35, cy, z0 + h / 2);
  boxAt(colBody, mats.darkPlastic, 4.8, 5.2, 0.65, cx - 0.3, cy, z0 + h * 0.54);
  for (let i = -2; i <= 2; i++) {
    boxAt(colBody, mats.brass, 4.0, 0.32, 0.16, cx - 0.6, cy + i * 0.82, z0 + h * 0.54 + 0.36);
  }
  // Anclajes soldados
  for (const sy of [-wid / 2 - 0.35, wid / 2 + 0.35]) {
    boxAt(colBody, mats.solderSilver, 1.8, 0.8, 0.26, cx + 0.8, cy + sy, z0 + 0.13);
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

// ATMEGA32U4-AU TQFP-44 recto (0°) en x=47, y=17 sobre foto -> (12.7, -9.65)
function buildATmega32U4() {
  const cx = 12.7;
  const cy = -9.65;
  const body = 9.8;
  const h = 1.08;
  const pitch = 0.8;
  const angle = 0;

  const bGeo = cajaRedondeada(body, body, h, 0.14, 1);
  bGeo.rotateZ(angle);
  bGeo.translate(cx, cy, Z_TOP + 0.12 + h / 2);
  colBody.add(mats.icBlack, bGeo);

  const lblSize = body - 0.7;
  const lblGeo = new THREE.PlaneGeometry(lblSize, lblSize);
  const uvAttr = lblGeo.attributes.uv;
  for (let i = 0; i < uvAttr.count; i++) uvAttr.setY(i, 1.0 - uvAttr.getY(i));
  lblGeo.rotateZ(angle);
  lblGeo.translate(cx, cy, Z_TOP + 0.12 + h + 0.015);
  colBody.add(mats.chipTex, lblGeo);

  const cosA = Math.cos(angle);
  const sinA = Math.sin(angle);
  const rot = (lx, ly) => [cx + lx * cosA - ly * sinA, cy + lx * sinA + ly * cosA];

  for (let side = 0; side < 4; side++) {
    const a = side * (Math.PI / 2);
    const sc = Math.cos(a);
    const ss = Math.sin(a);
    for (let i = 0; i < 11; i++) {
      const along = (i - 5) * pitch;
      const lx = body / 2 + 0.5;
      const [px, py] = rot(lx * sc - along * ss, lx * ss + along * sc);
      const pad = new THREE.BoxGeometry(1.0, 0.36, 0.04);
      pad.rotateZ(angle + a);
      pad.translate(px, py, Z_TOP + 0.02);
      colBody.add(mats.solderSilver, pad);

      const foot = new THREE.BoxGeometry(0.68, 0.28, 0.14);
      foot.rotateZ(angle + a);
      foot.translate(px, py, Z_TOP + 0.1);
      colBody.add(mats.solderSilver, foot);

      const kneeLx = body / 2 + 0.14;
      const [kx, ky] = rot(kneeLx * sc - along * ss, kneeLx * ss + along * sc);
      const knee = new THREE.BoxGeometry(0.22, 0.28, 0.44);
      knee.rotateZ(angle + a);
      knee.translate(kx, ky, Z_TOP + 0.32);
      colBody.add(mats.solderSilver, knee);
    }
  }
}

function buildHeaders() {
  const pins = Object.entries(FICHA.pines).map(([, info]) => [info.en[0], info.en[1], true]);
  pins.push([-6.3, -24.1, false]); // NC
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

function buildElectrolytic(cx, cy, r = 3.2, h = 5.4) {
  boxAt(colBody, mats.darkPlastic, r * 2.06, r * 2.06, 0.85, cx, cy, Z_TOP + 0.425);
  const can = cilindro(r, r, h - 0.85, "z", 22);
  can.translate(cx, cy, Z_TOP + 0.85 + (h - 0.85) / 2);
  colBody.add(mats.aluminumCap, can);
  const stripe = new THREE.Shape();
  stripe.absarc(0, 0, r - 0.12, Math.PI * 0.68, Math.PI * 1.32, false);
  stripe.lineTo(0, 0);
  stripe.closePath();
  const sg = new THREE.ExtrudeGeometry(stripe, { depth: 0.06, bevelEnabled: false, curveSegments: 14 });
  sg.translate(cx, cy, Z_TOP + h);
  colBody.add(mats.cavityDark, sg);
}

function buildResetButton() {
  const rx = -29.6;
  const ry = 21.8;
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
  colReset.add(mats.resetRed, plunger);
}

function buildDiscreteAndBottom() {
  // Cuatro LED en columna, x=9 (cx=-25.3), y de 17 a 29 (-9.65 a +2.35)
  addLedSMD(colBody, mats, { x: -25.3, y: 2.35, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_l });
  addLedSMD(colBody, mats, { x: -25.3, y: -1.65, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_tx });
  addLedSMD(colBody, mats, { x: -25.3, y: -5.65, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_rx });
  addLedSMD(colBody, mats, { x: -25.3, y: -9.65, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_on });

  // Un solo condensador redondo en x=24, y=9 (-10.3, -17.65)
  buildElectrolytic(-10.3, -17.65);

  // Regulador en x=16, y=17 (-18.3, -9.65)
  addSOT223(colBody, mats, { x: -18.3, y: -9.65, z: Z_TOP, face: "top", rotZ: Math.PI / 2 });
  boxAt(colBody, mats.fuseGreen, 4.6, 3.2, 0.9, -22.2, 18.0, Z_TOP + 0.45);
  boxAt(colBody, mats.solderSilver, 0.65, 3.2, 0.92, -24.5, 18.0, Z_TOP + 0.45);
  boxAt(colBody, mats.solderSilver, 0.65, 3.2, 0.92, -19.9, 18.0, Z_TOP + 0.45);

  // Cristal pequeño SMD en x=48, y=28 (13.7, 1.35) — sin cristal HC-49 grande
  boxAt(colBody, mats.aluminumCap, 3.6, 2.0, 0.95, 13.7, 1.35, Z_TOP + 0.475);
  boxAt(colBody, mats.solderSilver, 0.6, 2.08, 0.28, 11.9, 1.35, Z_TOP + 0.14);
  boxAt(colBody, mats.solderSilver, 0.6, 2.08, 0.28, 15.5, 1.35, Z_TOP + 0.14);

  // Chip pequeño (SOIC-8) en x=21, y=34 (-13.3, 7.35)
  addSOIC(colBody, mats, { pins: 8, x: -13.3, y: 7.35, z: Z_TOP, face: "top", rotZ: Math.PI / 2 });

  boxAt(colBody, mats.icBlack, 4.4, 2.6, 1.6, -18.5, -22.5, Z_TOP + 0.8);
  boxAt(colBody, mats.silkWhite, 0.45, 2.55, 0.08, -20.1, -22.5, Z_TOP + 1.62);

  // ICSP 2x3 vertical en x=65, y=28 (30.7, 1.35)
  buildICSP(30.7, 1.35);
  // Punto pin 1 junto al ICSP
  const dot1 = new THREE.CircleGeometry(0.45, 10);
  dot1.translate(27.0, -1.19, Z_TOP + 0.032);
  colBody.add(mats.silkWhite, dot1);
  // Punto de orientación en la esquina pin 1 del ATMEGA32U4
  const dotMcu = new THREE.CircleGeometry(0.35, 10);
  dotMcu.translate(12.7 - 5.9, -9.65 + 5.9, Z_TOP + 0.032);
  colBody.add(mats.silkWhite, dotMcu);

  for (const [sx, sy, r] of [
    [-2.5, 10.0, 0], [-2.5, 6.0, 0], [3.5, -6.0, 0],
    [16.0, 10.0, 0], [21.5, -9.0, 0], [21.5, 5.5, Math.PI / 2], [21.5, -4.5, Math.PI / 2],
  ]) {
    addCapacitorSMD(colBody, mats, { x: sx, y: sy, z: Z_TOP, face: "top", rotZ: r, size: "0805" });
  }
  for (const [sx, sy, r] of [
    [-22.2, 2.35, 0], [-22.2, -1.65, 0], [-22.2, -5.65, 0], [-22.2, -9.65, 0],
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
buildMicroUSB();
buildDcJack();
buildATmega32U4();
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
console.log(`arduino-leonardo: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
