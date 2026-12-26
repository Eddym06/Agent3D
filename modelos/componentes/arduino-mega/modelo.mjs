// componentes/arduino-mega/modelo.mjs
// Arduino Mega 2560 R3 procedural: PCB sándwich 101.52x53.3x1.6 mm con 4 taladros M3,
// USB tipo B hueco, jack DC hueco, ATMEGA2560-16AU TQFP-100 con etiqueta láser,
// todas las tiras hembra con bocas cuadradas huecas (incluyendo doble fila 2x18),
// dos ICSP 2x3, pulsador RESET móvil, 4 LEDs y serigrafía nítida.
// Unidades: mm. Origen: centro de la placa, cara inferior z = 0. Componentes en +Z, USB en -X.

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
  addQFN,
  addSOT223,
  addCristalHC49,
  addTiraHembra,
  rectRedondeado,
  revolucionZ,
  cilindro,
  cajaRedondeada,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(dir, "ficha.json"), "utf8"));

const [PCB_W, PCB_H, PCB_T] = FICHA.medidas.placa; // [101.52, 53.3, 1.6]
const Z_BACK = 0.0;
const Z_TOP = PCB_T; // 1.6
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

const pcbTopTex = loadRgbaTexture("pcb_top.rgba", 896, 470);
const chipTex = loadRgbaTexture("chip.rgba", 256, 256);

const baseMats = crearMaterialesElectronica({
  pcbColor: 0x0a5866,
  traceColor: 0x167485,
});
baseMats.pcbMask.roughness = 0.55;

const mats = {
  ...baseMats,
  pcbTopTex: new THREE.MeshStandardMaterial({
    name: "pcbTopTex",
    map: pcbTopTex,
    roughness: 0.55,
    metalness: 0.08,
  }),
  chipTex: new THREE.MeshStandardMaterial({
    name: "chipTex",
    map: chipTex,
    roughness: 0.48,
    metalness: 0.06,
  }),
  brass: new THREE.MeshStandardMaterial({
    name: "brass",
    color: 0xc59a45,
    roughness: 0.28,
    metalness: 0.88,
  }),
  fuseGreen: new THREE.MeshStandardMaterial({
    name: "fuseGreen",
    color: 0x2a7a48,
    roughness: 0.42,
    metalness: 0.08,
  }),
  resetRed: new THREE.MeshStandardMaterial({
    name: "resetRed",
    color: 0xd9483b,
    roughness: 0.42,
    metalness: 0.05,
  }),
  led_on: new THREE.MeshStandardMaterial({
    name: "led_on",
    color: 0x22c55e,
    emissive: 0x16a34a,
    emissiveIntensity: 0.35,
    roughness: 0.25,
    metalness: 0.05,
  }),
  led_l: new THREE.MeshStandardMaterial({
    name: "led_l",
    color: 0xf59e0b,
    emissive: 0xd97706,
    emissiveIntensity: 0.35,
    roughness: 0.25,
    metalness: 0.05,
  }),
  led_tx: new THREE.MeshStandardMaterial({
    name: "led_tx",
    color: 0xf59e0b,
    emissive: 0xd97706,
    emissiveIntensity: 0.2,
    roughness: 0.25,
    metalness: 0.05,
  }),
  led_rx: new THREE.MeshStandardMaterial({
    name: "led_rx",
    color: 0xf59e0b,
    emissive: 0xd97706,
    emissiveIntensity: 0.2,
    roughness: 0.25,
    metalness: 0.05,
  }),
};

const colBody = crearColector();
const colReset = crearColector();

function boxAt(col, mat, w, d, h, x, y, zCenter) {
  const g = new THREE.BoxGeometry(w, d, h);
  g.translate(x, y, zCenter);
  col.add(mat, g);
}

// Contorno Arduino Mega 2560 R3 con escalón en el borde derecho (+X)
function megaShape() {
  const hw = PCB_W / 2; // 50.76
  const hh = PCB_H / 2; // 26.65
  const s = new THREE.Shape();
  s.moveTo(-hw, -hh);
  s.lineTo(hw - 2.5, -hh);
  s.lineTo(hw, -hh + 2.5);
  s.lineTo(hw, 21.8);
  s.lineTo(hw - 1.6, 23.4);
  s.lineTo(hw - 1.6, hh - 1.5);
  s.lineTo(hw - 3.1, hh);
  s.lineTo(-hw, hh);
  s.closePath();
  return s;
}

// ============================================================================
// 1. PCB sándwich con 6 taladros metalizados (4 exteriores + 2 interiores)
// ============================================================================
function buildPcb() {
  const shape = megaShape();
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

  // Pads y paredes metalizadas de los 4 agujeros M3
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
    const idx = wall.index;
    const arr = Array.from(idx.array).reverse();
    wall.setIndex(arr);
    wall.computeVertexNormals();
    wall.translate(h.x, h.y, PCB_T / 2);
    colBody.add(mats.pcbEdge, wall);
  }
}

// ============================================================================
// 2. USB tipo B hueco en -X
// ============================================================================
function buildUsbB() {
  const cx = -48.8;
  const cy = 11.4;
  const len = 16.0;
  const wid = 12.0;
  const h = 10.9;
  const t = 0.45;
  const xMin = cx - len / 2;
  const z0 = Z_TOP;
  const z1 = z0 + h;

  boxAt(colBody, mats.aluminumCap, len, wid, t, cx, cy, z1 - t / 2);
  boxAt(colBody, mats.aluminumCap, len, wid, t, cx, cy, z0 + t / 2);
  boxAt(colBody, mats.aluminumCap, len, t, h - t * 2, cx, cy + wid / 2 - t / 2, z0 + h / 2);
  boxAt(colBody, mats.aluminumCap, len, t, h - t * 2, cx, cy - wid / 2 + t / 2, z0 + h / 2);
  boxAt(colBody, mats.aluminumCap, t, wid, h, cx + len / 2 - t / 2, cy, z0 + h / 2);

  // Labio frontal enrollado
  boxAt(colBody, mats.aluminumCap, 0.45, wid + 0.5, 0.45, xMin + 0.2, cy, z1 + 0.12);
  boxAt(colBody, mats.aluminumCap, 0.45, wid + 0.5, 0.45, xMin + 0.2, cy, z0 + 0.12);
  boxAt(colBody, mats.aluminumCap, 0.45, 0.45, h + 0.3, xMin + 0.2, cy + wid / 2 + 0.08, z0 + h / 2);
  boxAt(colBody, mats.aluminumCap, 0.45, 0.45, h + 0.3, xMin + 0.2, cy - wid / 2 - 0.08, z0 + h / 2);

  // Cavidad oscura interior
  boxAt(colBody, mats.cavityDark, len - 1.2, wid - t * 2 - 0.1, h - t * 2 - 0.1, cx + 0.5, cy, z0 + h / 2);

  // Lengüeta blanca con 4 contactos dorados
  boxAt(colBody, mats.silkWhite, 10.2, 6.2, 2.2, cx - 0.8, cy, z0 + h * 0.5);
  for (const dy of [-1.2, 1.2]) {
    for (const dz of [-1.15, 1.15]) {
      boxAt(colBody, mats.brass, 8.8, 0.75, 0.22, cx - 1.2, cy + dy, z0 + h * 0.5 + dz);
    }
  }
  // Anclajes soldados bajo placa
  for (const sy of [-wid / 2, wid / 2]) {
    boxAt(colBody, mats.solderSilver, 1.8, 0.5, 2.8, cx - 2.0, cy + sy, Z_BACK - 0.5);
    addSoldadura(colBody, mats.solderSilver, { x: cx - 2.0, y: cy + sy, z: Z_BACK, rBase: 1.0, rTop: 0.45, height: 0.75, face: "bot", segs: 10 });
  }
}

// ============================================================================
// 3. Jack DC negro con boca cilíndrica hueca y pin central
// ============================================================================
function buildDcJack() {
  const cx = -45.6;
  const cy = -19.0;
  const len = 13.5;
  const wid = 9.0;
  const h = 10.9;
  const xMin = cx - len / 2;

  // Bloque trasero sólido
  boxAt(colBody, mats.darkPlastic, len - 3.6, wid, h, cx + 1.8, cy, Z_TOP + h / 2);
  // Collar frontal con agujero cilíndrico
  const faceShape = rectRedondeado(wid, h, 0.4);
  const bore = new THREE.Path();
  bore.absarc(0, -0.2, 3.25, 0, Math.PI * 2, true);
  faceShape.holes.push(bore);
  const collar = new THREE.ExtrudeGeometry(faceShape, { depth: 3.8, bevelEnabled: false, curveSegments: 20 });
  collar.rotateY(Math.PI / 2);
  collar.rotateX(Math.PI / 2);
  collar.translate(xMin, cy, Z_TOP + h / 2);
  colBody.add(mats.darkPlastic, collar);

  // Interior oscuro + pin central metálico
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

  // 3 terminales soldados debajo
  for (const [px, py] of [[cx + 5.8, cy], [cx - 0.5, cy], [cx + 2.0, cy - 3.8]]) {
    addSoldadura(colBody, mats.solderSilver, { x: px, y: py, z: Z_BACK, rBase: 1.05, rTop: 0.45, height: 0.8, face: "bot", segs: 10 });
  }
}

// ============================================================================
// 4. ATMEGA2560-16AU TQFP-100 con etiqueta láser
// ============================================================================
function buildATmega2560() {
  const cx = 0.24; // 51.0 mm desde el borde del USB (-50.76)
  const cy = 2.0;
  const body = 13.8;
  const h = 1.15;

  const bGeo = cajaRedondeada(body, body, h, 0.16, 1);
  bGeo.translate(cx, cy, Z_TOP + 0.12 + h / 2);
  colBody.add(mats.icBlack, bGeo);

  const lblSize = body - 0.9;
  const lblGeo = new THREE.PlaneGeometry(lblSize, lblSize);
  const uvAttr = lblGeo.attributes.uv;
  for (let i = 0; i < uvAttr.count; i++) uvAttr.setY(i, 1.0 - uvAttr.getY(i));
  lblGeo.translate(cx, cy, Z_TOP + 0.12 + h + 0.015);
  colBody.add(mats.chipTex, lblGeo);

  // 100 patas gull-wing (25 por lado, paso 0.5 mm)
  for (let side = 0; side < 4; side++) {
    const a = side * (Math.PI / 2);
    const cos = Math.cos(a);
    const sin = Math.sin(a);
    for (let i = 0; i < 25; i++) {
      const along = (i - 12) * 0.5;
      const lx = body / 2 + 0.48;
      const px = cx + lx * cos - along * sin;
      const py = cy + lx * sin + along * cos;
      const leg = new THREE.BoxGeometry(0.95, 0.24, 0.14);
      leg.rotateZ(a);
      leg.translate(px, py, Z_TOP + 0.10);
      colBody.add(mats.solderSilver, leg);
    }
  }
}

// ============================================================================
// 5. Todas las tiras hembra desde ficha.json (+ socket NC junto a IOREF)
//    Bocas cuadradas huecas con 4 paredes BoxGeometry (ahorra ~22k tris vs ExtrudeGeometry).
// ============================================================================
function buildHeaders() {
  const pins = Object.entries(FICHA.pines).map(([, info]) => [info.en[0], info.en[1], true]);
  pins.push([-22.8, -24.13, false]); // casilla NC junto a IOREF
  const cellW = 2.5;
  const mouthHole = 1.18;
  const wallT = (cellW - mouthHole) / 2;
  const shroudH = HEADER_H - 2.4;
  const zMouth = Z_TOP + HEADER_H;
  const zShroudMid = Z_TOP + 2.4 + shroudH / 2;
  const off = mouthHole / 2 + wallT / 2;

  for (const [px, py, hasPin] of pins) {
    // Base inferior maciza
    boxAt(colBody, mats.darkPlastic, cellW, cellW, 2.4, px, py, Z_TOP + 1.2);
    // 4 paredes formando boca cuadrada hueca real
    boxAt(colBody, mats.darkPlastic, cellW, wallT, shroudH, px, py + off, zShroudMid);
    boxAt(colBody, mats.darkPlastic, cellW, wallT, shroudH, px, py - off, zShroudMid);
    boxAt(colBody, mats.darkPlastic, wallT, mouthHole, shroudH, px - off, py, zShroudMid);
    boxAt(colBody, mats.darkPlastic, wallT, mouthHole, shroudH, px + off, py, zShroudMid);
    // Fondo oscuro y pinzas metálicas interiores
    boxAt(colBody, mats.cavityDark, mouthHole - 0.08, mouthHole - 0.08, 0.35, px, py, zMouth - 4.2);
    boxAt(colBody, mats.solderSilver, 0.66, 0.16, 4.6, px, py + 0.34, zMouth - 2.45);
    boxAt(colBody, mats.solderSilver, 0.66, 0.16, 4.6, px, py - 0.34, zMouth - 2.45);
    if (hasPin) {
      boxAt(colBody, mats.solderSilver, 0.62, 0.34, 3.6, px, py, Z_BACK - 0.3);
      addSoldadura(colBody, mats.solderSilver, { x: px, y: py, z: Z_BACK, rBase: 0.88, rTop: 0.34, height: 0.76, face: "bot", segs: 8 });
    }
  }
}

// ============================================================================
// 6. Dos ICSP macho 2x3
// ============================================================================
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

// ============================================================================
// 7. Electrolíticos, regulador, cristales, QFN, SOIC, fusible, LEDs y botón RESET
// ============================================================================
function buildElectrolytic(cx, cy, r = 3.2, h = 5.4) {
  // Base plástica negra
  boxAt(colBody, mats.darkPlastic, r * 2.06, r * 2.06, 0.85, cx, cy, Z_TOP + 0.425);
  const can = cilindro(r, r, h - 0.85, "z", 22);
  can.translate(cx, cy, Z_TOP + 0.85 + (h - 0.85) / 2);
  colBody.add(mats.aluminumCap, can);
  // Media luna negra de polaridad (espesor real 0.06 mm)
  const stripe = new THREE.Shape();
  stripe.absarc(0, 0, r - 0.12, Math.PI * 0.68, Math.PI * 1.32, false);
  stripe.lineTo(0, 0);
  stripe.closePath();
  const sg = new THREE.ExtrudeGeometry(stripe, { depth: 0.06, bevelEnabled: false, curveSegments: 14 });
  sg.translate(cx, cy, Z_TOP + h);
  colBody.add(mats.cavityDark, sg);
}

function buildResetButton() {
  const rx = -45.5;
  const ry = 22.8;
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
  // 4 LEDs 0805 junto a sus rótulos (no tapan texto)
  addLedSMD(colBody, mats, { x: -20.2, y: 11.6, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_l });
  addLedSMD(colBody, mats, { x: -20.2, y: 8.6, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_tx });
  addLedSMD(colBody, mats, { x: -20.2, y: 5.6, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_rx });
  addLedSMD(colBody, mats, { x: -20.2, y: -2.0, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_on });

  // Dos electrolíticos SMD cerca del jack
  buildElectrolytic(-32.2, -16.8);
  buildElectrolytic(-24.2, -16.8);

  // Regulador SOT-223
  addSOT223(colBody, mats, { x: -33.2, y: -7.5, z: Z_TOP, face: "top", rotZ: Math.PI / 2 });

  // Fusible rearmable verde cerca del USB
  boxAt(colBody, mats.fuseGreen, 4.6, 3.2, 0.9, -37.2, 20.4, Z_TOP + 0.45);
  boxAt(colBody, mats.solderSilver, 0.65, 3.2, 0.92, -39.5, 20.4, Z_TOP + 0.45);
  boxAt(colBody, mats.solderSilver, 0.65, 3.2, 0.92, -34.9, 20.4, Z_TOP + 0.45);

  // Chip USB ATmega16U2 QFN-32 + cristal HC-49S
  addQFN(colBody, mats, { x: -31.8, y: 10.6, z: Z_TOP, pins: 32, bodySize: 5.0, face: "top" });
  addCristalHC49(colBody, mats, { x: -30.5, y: 3.0, z: Z_TOP, zBack: Z_BACK, rotZ: 0 });

  // Comparador SOIC-8 y resonador cerámico cerca del ATmega2560
  addSOIC(colBody, mats, { pins: 8, x: -23.0, y: 0.5, z: Z_TOP, face: "top", rotZ: Math.PI / 2 });
  boxAt(colBody, mats.aluminumCap, 3.2, 1.3, 0.85, -11.8, 2.0, Z_TOP + 0.425);

  // Diodo SMA
  boxAt(colBody, mats.icBlack, 4.4, 2.6, 1.6, -32.2, -23.0, Z_TOP + 0.8);
  boxAt(colBody, mats.silkWhite, 0.45, 2.55, 0.08, -33.8, -23.0, Z_TOP + 1.62);

  // Dos ICSP 2x3
  buildICSP(-37.8, 13.8);
  buildICSP(25.8, 2.0);

  // SMD de desacoplo repartidos
  for (const [sx, sy, r] of [
    [-14.5, 9.0, 0], [-14.5, 5.5, 0], [-14.5, -5.5, 0],
    [-8.5, 12.2, 0], [10.2, 11.2, Math.PI / 2], [10.2, -7.2, Math.PI / 2],
    [29.0, -7.5, 0], [34.0, 9.5, 0], [34.0, -4.5, 0],
  ]) {
    addCapacitorSMD(colBody, mats, { x: sx, y: sy, z: Z_TOP, face: "top", rotZ: r, size: "0805" });
  }
  for (const [sx, sy, r] of [
    [-16.8, 11.6, 0], [-16.8, 8.6, 0], [-16.8, 5.6, 0], [-16.8, -2.0, 0],
    [29.0, 11.2, 0], [29.0, -11.0, 0],
  ]) {
    addResistorSMD(colBody, mats, { x: sx, y: sy, z: Z_TOP, face: "top", rotZ: r, size: "0805" });
  }

  // Pistas y vías en la cara inferior (-Z)
  for (let i = 0; i < 12; i++) {
    const x = -28.0 + i * 5.2;
    addPista(colBody, mats.pcbTrace, [[x, 22.0], [x, 8.0], [x + 3.0, 2.0]], { z: Z_BACK, width: 0.3, face: "bot" });
    addPista(colBody, mats.pcbTrace, [[x, -22.0], [x, -9.0], [x - 2.0, -3.0]], { z: Z_BACK, width: 0.3, face: "bot" });
  }
  for (const [vx, vy] of [
    [-22, 12], [-10, 14], [4, 15], [18, 14], [32, 12],
    [-18, -12], [-4, -14], [12, -14], [26, -12], [38, -10],
  ]) {
    addVia(colBody, mats, { x: vx, y: vy, zBack: Z_BACK, zFront: Z_TOP });
  }
}

// ============================================================================
// 8. Exportación
// ============================================================================
buildPcb();
buildUsbB();
buildDcJack();
buildATmega2560();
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
console.log(`arduino-mega: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
