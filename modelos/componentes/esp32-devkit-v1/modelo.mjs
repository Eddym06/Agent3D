// componentes/esp32-devkit-v1/modelo.mjs
// ESP32 DevKit V1 de 30 pines con módulo ESP-WROOM-32, antena de pista PCB,
// micro-USB hueco, CP2102 QFN-28, AMS1117 SOT-223, pulsadores EN/BOOT,
// 2 tiras macho 1x15 hacia -Z, 2 LED (led_on, led_l) y serigrafía por textura.
// Unidades: mm. Origen: centro de la placa, cara inferior z = 0. USB en -X, antena en +X.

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
  addTransistorSOT23,
  addMicroUSB,
  addPulsadorSMD,
  addQFN,
  addSOT223,
  rectRedondeado,
  cajaRedondeada,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(dir, "ficha.json"), "utf8"));

const [PCB_W, PCB_H, PCB_T] = FICHA.medidas.placa; // [51.5, 28.0, 1.6]
const Z_BACK = 0.0;
const Z_TOP = PCB_T; // 1.6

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

const pcbTopTex = loadRgbaTexture("pcb_top.rgba", 1024, 557);
const shieldTex = loadRgbaTexture("shield.rgba", 512, 512);

const baseMats = crearMaterialesElectronica({
  pcbColor: 0x22262e,
  traceColor: 0x3b4352,
});

const mats = {
  pcbMask: new THREE.MeshStandardMaterial({
    name: "pcbMask",
    color: 0x22262e,
    roughness: 0.58,
    metalness: 0.06,
  }),
  pcbTrace: baseMats.pcbTrace,
  pcbEdge: baseMats.pcbEdge,
  pcbTopTex: new THREE.MeshStandardMaterial({
    name: "pcbTopTex",
    map: pcbTopTex,
    roughness: 0.58,
    metalness: 0.06,
  }),
  shieldTex: new THREE.MeshStandardMaterial({
    name: "shieldTex",
    map: shieldTex,
    roughness: 0.3,
    metalness: 0.82,
  }),
  solderSilver: baseMats.solderSilver,
  aluminumCap: baseMats.aluminumCap,
  icBlack: baseMats.icBlack,
  darkPlastic: baseMats.darkPlastic,
  cavityDark: baseMats.cavityDark,
  smdCapTan: baseMats.smdCapTan,
  silkWhite: baseMats.silkWhite,
  brass: new THREE.MeshStandardMaterial({
    name: "brass",
    color: 0xc59a45,
    roughness: 0.28,
    metalness: 0.88,
  }),
  modPcb: new THREE.MeshStandardMaterial({
    name: "modPcb",
    color: 0x14171c,
    roughness: 0.62,
    metalness: 0.05,
  }),
  antKeepout: new THREE.MeshStandardMaterial({
    name: "antKeepout",
    color: 0x262b33,
    roughness: 0.68,
    metalness: 0.08,
  }),
  antennaDark: new THREE.MeshStandardMaterial({
    name: "antennaDark",
    color: 0x111317,
    roughness: 0.36,
    metalness: 0.35,
  }),
  led_on: new THREE.MeshStandardMaterial({
    name: "led_on",
    color: 0xd93838,
    emissive: 0x2b0505,
    roughness: 0.24,
    metalness: 0.06,
  }),
  led_l: new THREE.MeshStandardMaterial({
    name: "led_l",
    color: 0x2980f2,
    emissive: 0x031733,
    roughness: 0.24,
    metalness: 0.06,
  }),
};

function addBox(col, mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

const colBody = crearColector();

// ============================================================================
// 1. PCB principal (sándwich FR-4 + máscara negra mate + textura superior + 4 agujeros)
// ============================================================================
const HOLES = (FICHA.medidas.agujeros ?? []).map(([x, y]) => ({
  x,
  y,
  r: (FICHA.medidas.agujero_diametro ?? 2.0) / 2,
  padR: (FICHA.medidas.agujero_diametro ?? 2.0) / 2 + 0.55,
}));
const pcbShape = rectRedondeado(PCB_W, PCB_H, 1.2);
for (const h of HOLES) {
  const hole = new THREE.Path();
  hole.absarc(h.x, h.y, h.r, 0, Math.PI * 2, true);
  pcbShape.holes.push(hole);
}
const maskT = 0.05;

const coreG = new THREE.ExtrudeGeometry(pcbShape, { depth: PCB_T - 2 * maskT, bevelEnabled: false, curveSegments: 8 });
coreG.translate(0, 0, Z_BACK + maskT);
colBody.add(mats.pcbEdge, coreG);

const botG = new THREE.ExtrudeGeometry(pcbShape, { depth: maskT, bevelEnabled: false, curveSegments: 8 });
botG.translate(0, 0, Z_BACK);
colBody.add(mats.pcbMask, botG);

const topEdgeG = new THREE.ExtrudeGeometry(pcbShape, { depth: maskT, bevelEnabled: false, curveSegments: 8 });
topEdgeG.translate(0, 0, Z_TOP - maskT);
colBody.add(mats.pcbMask, topEdgeG);

const topCapG = new THREE.ShapeGeometry(pcbShape, 8);
{
  const pos = topCapG.attributes.position;
  const uv = topCapG.attributes.uv;
  for (let i = 0; i < pos.count; i++) {
    uv.setXY(i, (pos.getX(i) + PCB_W / 2) / PCB_W, (PCB_H / 2 - pos.getY(i)) / PCB_H);
  }
  uv.needsUpdate = true;
}
topCapG.translate(0, 0, Z_TOP + 0.008);
colBody.add(mats.pcbTopTex, topCapG);

for (const h of HOLES) {
  const padTop = new THREE.RingGeometry(h.r, h.padR, 18);
  padTop.translate(h.x, h.y, Z_TOP + 0.02);
  colBody.add(mats.solderSilver, padTop);
  const padBot = new THREE.RingGeometry(h.r, h.padR, 18);
  padBot.rotateX(Math.PI);
  padBot.translate(h.x, h.y, Z_BACK - 0.02);
  colBody.add(mats.solderSilver, padBot);
  const wall = new THREE.CylinderGeometry(h.r, h.r, PCB_T, 18, 1, true);
  wall.rotateX(Math.PI / 2);
  wall.setIndex(Array.from(wall.index.array).reverse());
  wall.computeVertexNormals();
  wall.translate(h.x, h.y, PCB_T / 2);
  colBody.add(mats.pcbEdge, wall);
}

// Pistas y vías en la cara inferior
for (let i = 0; i < 15; i++) {
  const px = 14.78 - i * 2.54;
  if (i % 2 === 0 && px < 10) {
    addPista(colBody, mats.pcbTrace, [[px, 12.7], [px, 7.5], [px - 1.5, 4.0]], { z: Z_BACK, width: 0.25, face: "bot" });
    addPista(colBody, mats.pcbTrace, [[px, -12.7], [px, -7.5], [px - 1.5, -4.0]], { z: Z_BACK, width: 0.25, face: "bot" });
  }
  if (i % 3 === 1) {
    addVia(colBody, mats, { x: px, y: 8.6, zBack: Z_BACK, zFront: Z_TOP, rOuter: 0.42, rHole: 0.22 });
    addVia(colBody, mats, { x: px, y: -8.6, zBack: Z_BACK, zFront: Z_TOP, rOuter: 0.42, rHole: 0.22 });
  }
}

// ============================================================================
// 2. Dos tiras macho 1×15 hacia -Z (punta exacta en z = -8.5)
// ============================================================================
// Nota: el plástico separador es continuo en cada fila de 15 pines para evitar caras internas
for (const yRow of [12.7, -12.7]) {
  addBox(colBody, mats.darkPlastic, 14 * 2.54 + 2.48, 2.44, 2.5, -3.0, yRow, Z_BACK - 1.25, 0.14, 1);
}

function addMalePinDown(x, y) {
  // Pad superior e inferior + soldadura en +Z
  const topPad = new THREE.RingGeometry(0.45, 0.84, 12);
  topPad.translate(x, y, Z_TOP + 0.02);
  colBody.add(mats.solderSilver, topPad);
  const botPad = new THREE.RingGeometry(0.45, 0.84, 12);
  botPad.rotateX(Math.PI);
  botPad.translate(x, y, Z_BACK - 0.015);
  colBody.add(mats.solderSilver, botPad);
  addSoldadura(colBody, mats.solderSilver, { x, y, z: Z_TOP, rBase: 0.78, rTop: 0.34, height: 0.68, face: "top" });

  // Vástago cuadrado del pin (0.64 mm) desde z = 2.0 hasta z = -8.15
  addBox(colBody, mats.solderSilver, 0.64, 0.64, 10.15, x, y, -3.075);

  // Punta piramidal hacia -Z que acaba exactamente en z = -8.5
  const tip = new THREE.ConeGeometry(0.45, 0.35, 4);
  tip.rotateX(-Math.PI / 2);
  tip.rotateZ(Math.PI / 4);
  tip.translate(x, y, -8.325);
  colBody.add(mats.solderSilver, tip.toNonIndexed());
}

for (const yRow of [12.7, -12.7]) {
  for (let i = 0; i < 15; i++) {
    const px = 14.78 - i * 2.54;
    addMalePinDown(px, yRow);
  }
}

// ============================================================================
// 3. Módulo ESP-WROOM-32 (25.5 × 18.0 mm, blindaje 16.2 × 18.0 × 2.0 + antena)
// ============================================================================
const MOD_X = 13.0; // de 0.25 a 25.75
const MOD_W = 25.5;
const MOD_H = 18.0;
const MOD_Z = Z_TOP + 0.04;
const MOD_T = 0.8;

// PCB del módulo
addBox(colBody, mats.modPcb, MOD_W, MOD_H, MOD_T, MOD_X, 0, MOD_Z + MOD_T / 2);

// Pads almenados (castellated) en 3 lados del módulo (-X, +Y, -Y)
for (let i = 0; i < 14; i++) {
  const py = -7.8 + i * 1.27;
  if (py <= 8.0) {
    addBox(colBody, mats.solderSilver, 0.85, 0.68, MOD_T + 0.14, MOD_X - MOD_W / 2 - 0.1, py, MOD_Z + MOD_T / 2 - 0.04);
  }
}
for (let i = 0; i < 12; i++) {
  const px = 1.6 + i * 1.27;
  addBox(colBody, mats.solderSilver, 0.68, 0.85, MOD_T + 0.14, px, MOD_H / 2 + 0.1, MOD_Z + MOD_T / 2 - 0.04);
  addBox(colBody, mats.solderSilver, 0.68, 0.85, MOD_T + 0.14, px, -MOD_H / 2 - 0.1, MOD_Z + MOD_T / 2 - 0.04);
}

// Blindaje metálico RF
const SH_X = 9.95; // de 1.85 a 18.05
const SH_W = 16.2;
const SH_H = 16.8;
const SH_T = 2.0;
const SH_Z = MOD_Z + MOD_T;
addBox(colBody, mats.aluminumCap, SH_W, SH_H, SH_T, SH_X, 0, SH_Z + SH_T / 2, 0.25, 1);

// Tapa superior del blindaje con grabado láser shield.rgba
const shCap = new THREE.PlaneGeometry(SH_W - 0.8, SH_H - 0.8);
{
  const uv = shCap.attributes.uv;
  for (let i = 0; i < uv.count; i++) uv.setY(i, 1.0 - uv.getY(i));
  uv.needsUpdate = true;
}
shCap.rotateZ(-Math.PI / 2);
shCap.translate(SH_X, 0, SH_Z + SH_T + 0.015);
colBody.add(mats.shieldTex, shCap);

// Antena PCB oscura en zigzag sobre la zona despejada del módulo (+X = 18.6..25.0)
const antZ = MOD_Z + MOD_T + 0.04;
addBox(colBody, mats.antKeepout, 6.2, 16.0, 0.03, 21.8, 0.0, MOD_Z + MOD_T + 0.015);
const antZig = [
  [0.6, 13.0, 19.3, 0.0],
  [5.0, 0.6, 21.5, 6.2],
  [0.6, 3.0, 23.7, 4.9],
  [3.0, 0.6, 22.5, 3.4],
  [0.6, 2.8, 21.3, 2.2],
  [3.0, 0.6, 22.5, 0.8],
  [0.6, 2.8, 23.7, -0.4],
  [3.0, 0.6, 22.5, -1.8],
  [0.6, 2.8, 21.3, -3.0],
  [3.0, 0.6, 22.5, -4.4],
  [0.6, 2.2, 23.7, -5.4],
  [5.0, 0.6, 21.5, -6.2],
];
for (const [dx, dy, x, y] of antZig) {
  addBox(colBody, mats.antennaDark, dx, dy, 0.08, x, y, antZ);
}
// Línea de alimentación corta entre blindaje y antena
addBox(colBody, mats.antennaDark, 1.4, 0.6, 0.08, 18.6, -6.2, antZ);

// ============================================================================
// 4. Puerto micro-USB hueco en -X (del kit, boca trapezoidal real)
// ============================================================================
addMicroUSB(colBody, mats, { x: -27.2, y: 0.0, z: Z_TOP, rotZ: -Math.PI / 2, w: 7.5, d: 5.2, h: 2.6 });

// ============================================================================
// 5. Pulsadores EN (móvil) y BOOT (del kit)
// ============================================================================
const colBotonEn = crearColector();
addPulsadorSMD(colBody, mats, { x: -22.2, y: 6.8, z: Z_TOP, w: 3.4, d: 2.8, h: 1.3, r: 0.7, colBoton: colBotonEn, zBoton: 0.5 });
addPulsadorSMD(colBody, mats, { x: -22.2, y: -6.8, z: Z_TOP, w: 3.4, d: 2.8, h: 1.3, r: 0.7, zBoton: 0.5 });

// ============================================================================
// 6. Chips y pasivos SMD (CP2102 QFN-28, AMS1117, transistores, diodo, LEDs)
// ============================================================================
// CP2102 USB-UART puente
addQFN(colBody, mats, { x: -11.8, y: 0.0, z: Z_TOP, size: 5.0, h: 0.85, perSide: 7, pitch: 0.5, rotZ: Math.PI / 2 });

// AMS1117-3.3 regulador SOT-223
addSOT223(colBody, mats, { x: -13.0, y: 6.2, z: Z_TOP, rotZ: Math.PI });

// Condensadores de desacoplo / tantalio
addBox(colBody, mats.icBlack, 3.2, 1.6, 1.3, -17.2, 0.0, Z_TOP + 0.65, 0.08, 1);
addBox(colBody, mats.solderSilver, 0.45, 1.2, 0.95, -18.7, 0.0, Z_TOP + 0.55);
addBox(colBody, mats.solderSilver, 0.45, 1.2, 0.95, -15.7, 0.0, Z_TOP + 0.55);

// Transistores auto-reset (dos SOT-23 del kit)
addTransistorSOT23(colBody, mats, { x: -10.8, y: -5.2, z: Z_TOP, face: "top", rotZ: 0 });
addTransistorSOT23(colBody, mats, { x: -10.8, y: -7.8, z: Z_TOP, face: "top", rotZ: Math.PI });

// Diodo Schottky cerca del USB
addBox(colBody, mats.icBlack, 3.6, 2.2, 1.4, -17.2, -4.6, Z_TOP + 0.7, 0.08, 1);
addBox(colBody, mats.solderSilver, 0.5, 1.4, 0.8, -19.05, -4.6, Z_TOP + 0.4);
addBox(colBody, mats.solderSilver, 0.5, 1.4, 0.8, -15.35, -4.6, Z_TOP + 0.4);

// Resistencias y MLCC SMD
for (const [rx, ry, rot] of [
  [-6.8, 3.2, 0], [-6.8, 1.4, 0], [-6.8, -0.4, 0], [-6.8, -2.2, 0],
  [-4.4, 5.2, Math.PI / 2], [-2.8, 5.2, Math.PI / 2], [-4.4, -5.2, Math.PI / 2],
  [-15.2, 3.6, 0], [-15.2, -2.6, 0],
]) {
  addResistorSMD(colBody, mats, { x: rx, y: ry, z: Z_TOP, size: "0603", face: "top", rotZ: rot });
}
for (const [cx, cy, rot] of [
  [-8.0, 5.2, 0], [-8.0, 6.8, 0], [-6.2, 6.8, 0],
  [-6.8, -4.2, 0], [-6.8, -6.0, 0], [-19.4, 3.2, Math.PI / 2],
]) {
  addCapacitorSMD(colBody, mats, { x: cx, y: cy, z: Z_TOP, size: "0603", face: "top", rotZ: rot });
}

// Dos LED SMD con material propio (led_on rojo, led_l azul GPIO2)
addLedSMD(colBody, mats, { x: -17.6, y: 8.6, z: Z_TOP, size: "0603", matLens: mats.led_on, face: "top", rotZ: 0 });
addLedSMD(colBody, mats, { x: -17.6, y: -8.6, z: Z_TOP, size: "0603", matLens: mats.led_l, face: "top", rotZ: 0 });

// ============================================================================
// 7. Exportar GLB
// ============================================================================
const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));
scene.add(colBotonEn.buildGroup("boton_en"));

for (const [name, info] of Object.entries(FICHA.pines)) {
  const n = new THREE.Object3D();
  n.name = "pin_" + name;
  n.position.set(...info.en);
  scene.add(n);
}
for (const [name, info] of Object.entries(FICHA.marcas ?? {})) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...info.en);
  scene.add(m);
}

const outPath = join(dir, "modelo.glb");
const bytes = await exportarGLB(scene, outPath);
console.log(`esp32-devkit-v1: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
