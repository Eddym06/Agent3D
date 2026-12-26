// componentes/esp32-s3-devkitc/modelo.mjs
// ESP32-S3-DevKitC-1 de 44 pines con módulo ESP32-S3-WROOM-1, doble USB-C hueco,
// CP2102N QFN-28, AMS1117 SOT-223, pulsadores RST/BOOT, LED RGB 5050 y LED PWR.
// Unidades: mm. Origen: centro de la placa, cara inferior z = 0. USB-C en -X, antena en +X.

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
  addLed5050,
  addPulsadorSMD,
  addQFN,
  addSOT223,
  addTransistorSOT23,
  rectRedondeado,
  cajaRedondeada,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(dir, "ficha.json"), "utf8"));
const [PCB_W, PCB_H, PCB_T] = FICHA.medidas.placa; // [62.74, 25.4, 1.6]
const Z_BACK = 0.0;
const Z_TOP = PCB_T;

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

const pcbTopTex = loadRgbaTexture("pcb_top.rgba", 1024, 415);
const shieldTex = loadRgbaTexture("shield.rgba", 512, 512);

const baseMats = crearMaterialesElectronica({ pcbColor: 0x20242b, traceColor: 0x37404e });
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({ name: "pcbMask", color: 0x20242b, roughness: 0.58, metalness: 0.06 }),
  pcbTrace: baseMats.pcbTrace,
  pcbEdge: baseMats.pcbEdge,
  pcbTopTex: new THREE.MeshStandardMaterial({ name: "pcbTopTex", map: pcbTopTex, roughness: 0.58, metalness: 0.06 }),
  shieldTex: new THREE.MeshStandardMaterial({ name: "shieldTex", map: shieldTex, roughness: 0.3, metalness: 0.82 }),
  solderSilver: baseMats.solderSilver,
  aluminumCap: baseMats.aluminumCap,
  icBlack: baseMats.icBlack,
  darkPlastic: baseMats.darkPlastic,
  cavityDark: baseMats.cavityDark,
  smdCapTan: baseMats.smdCapTan,
  silkWhite: baseMats.silkWhite,
  brass: new THREE.MeshStandardMaterial({ name: "brass", color: 0xc59a45, roughness: 0.28, metalness: 0.88 }),
  modPcb: new THREE.MeshStandardMaterial({ name: "modPcb", color: 0x14171c, roughness: 0.62, metalness: 0.05 }),
  antKeepout: new THREE.MeshStandardMaterial({ name: "antKeepout", color: 0x262b33, roughness: 0.68, metalness: 0.08 }),
  antennaDark: new THREE.MeshStandardMaterial({ name: "antennaDark", color: 0x111317, roughness: 0.36, metalness: 0.35 }),
  led_on: new THREE.MeshStandardMaterial({ name: "led_on", color: 0xd93838, emissive: 0x2b0505, roughness: 0.24, metalness: 0.06 }),
  led_l: new THREE.MeshStandardMaterial({ name: "led_l", color: 0x29c76f, emissive: 0x032612, roughness: 0.24, metalness: 0.06 }),
};

function addBox(col, mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// Conector USB-C hembra hueco (estadio redondeado, boca mirando a -X)
function addUSBC(col, xFront, yCenter, zBase) {
  const d = 7.3; // profundidad en +X
  const w = 8.4; // ancho en Y (margen limpio junto a los pines)
  const h = 3.2; // alto en Z
  const rOut = 1.45;
  const wall = 0.3;

  const s = rectRedondeado(w, h, rOut);
  const hole = new THREE.Path();
  const iw = w - 2 * wall;
  const ih = h - 2 * wall;
  const ir = Math.max(0.4, rOut - wall);
  const hs = rectRedondeado(iw, ih, ir);
  hole.setFromPoints(hs.getPoints(12).reverse());
  s.holes.push(hole);

  const shell = new THREE.ExtrudeGeometry(s, { depth: d, bevelEnabled: false, curveSegments: 10 });
  shell.rotateY(Math.PI / 2);
  shell.rotateX(Math.PI / 2);
  shell.translate(xFront, yCenter, zBase + h / 2);
  col.add(mats.aluminumCap, shell);

  // Fondo oscuro
  addBox(col, mats.cavityDark, 0.4, w - 0.8, h - 0.8, xFront + d - 0.3, yCenter, zBase + h / 2);
  // Lengüeta central con contactos dorados
  addBox(col, mats.darkPlastic, d - 1.4, w - 2.6, 0.65, xFront + d / 2 + 0.35, yCenter, zBase + h / 2);
  for (let i = -3; i <= 3; i++) {
    addBox(col, mats.brass, d - 2.0, 0.28, 0.14, xFront + d / 2 + 0.2, yCenter + i * 0.6, zBase + h / 2 + 0.34);
  }
  // Patas SMD
  for (const sy of [-w / 2 - 0.15, w / 2 + 0.15]) {
    addBox(col, mats.solderSilver, 1.4, 0.7, 0.35, xFront + 2.1, yCenter + sy, zBase + 0.18);
    addBox(col, mats.solderSilver, 1.4, 0.7, 0.35, xFront + 5.6, yCenter + sy, zBase + 0.18);
  }
}

const colBody = crearColector();

// 1. PCB sándwich FR-4 + máscara negra mate + textura superior
const pcbShape = rectRedondeado(PCB_W, PCB_H, 1.0);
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

// Pistas y vías en la cara inferior
for (let i = 0; i < 22; i += 2) {
  const px = 24.13 - i * 2.54;
  addPista(colBody, mats.pcbTrace, [[px, 11.43], [px, 7.6], [px - 1.2, 4.5]], { z: Z_BACK, width: 0.22, face: "bot" });
  addPista(colBody, mats.pcbTrace, [[px, -11.43], [px, -7.6], [px - 1.2, -4.5]], { z: Z_BACK, width: 0.22, face: "bot" });
  if (i % 4 === 0) {
    addVia(colBody, mats, { x: px, y: 7.4, zBack: Z_BACK, zFront: Z_TOP, rOuter: 0.34, rHole: 0.16 });
    addVia(colBody, mats, { x: px, y: -7.4, zBack: Z_BACK, zFront: Z_TOP, rOuter: 0.34, rHole: 0.16 });
  }
}

// 2. Dos tiras macho 1×22 hacia -Z (punta exacta en z = -8.5)
const X_MID = (24.13 - 29.21) / 2; // -2.54
for (const yRow of [11.43, -11.43]) {
  addBox(colBody, mats.darkPlastic, 21 * 2.54 + 2.48, 2.38, 2.5, X_MID, yRow, Z_BACK - 1.25, 0.12, 1);
  for (let i = 0; i < 22; i++) {
    const px = 24.13 - i * 2.54;
    const topPad = new THREE.RingGeometry(0.42, 0.78, 10);
    topPad.translate(px, yRow, Z_TOP + 0.02);
    colBody.add(mats.solderSilver, topPad);
    addSoldadura(colBody, mats.solderSilver, { x: px, y: yRow, z: Z_TOP, rBase: 0.72, rTop: 0.32, height: 0.62, face: "top", segs: 10 });
    addBox(colBody, mats.solderSilver, 0.64, 0.64, 10.15, px, yRow, -3.075);
    const tip = new THREE.ConeGeometry(0.45, 0.35, 4);
    tip.rotateX(-Math.PI / 2);
    tip.rotateZ(Math.PI / 4);
    tip.translate(px, yRow, -8.325);
    colBody.add(mats.solderSilver, tip.toNonIndexed());
  }
}

// 3. Módulo ESP32-S3-WROOM-1 (25.5 × 18.0 mm en +X)
const MOD_X = 18.62; // 5.87..31.37
const MOD_W = 25.5;
const MOD_H = 18.0;
const MOD_Z = Z_TOP + 0.04;
const MOD_T = 0.8;
addBox(colBody, mats.modPcb, MOD_W, MOD_H, MOD_T, MOD_X, 0, MOD_Z + MOD_T / 2);

for (let i = 0; i < 14; i++) {
  const px = 7.2 + i * 1.27;
  addBox(colBody, mats.solderSilver, 0.66, 0.85, MOD_T + 0.14, px, MOD_H / 2 + 0.1, MOD_Z + MOD_T / 2 - 0.04);
  addBox(colBody, mats.solderSilver, 0.66, 0.85, MOD_T + 0.14, px, -MOD_H / 2 - 0.1, MOD_Z + MOD_T / 2 - 0.04);
}
for (let i = 0; i < 12; i++) {
  const py = -7.0 + i * 1.27;
  addBox(colBody, mats.solderSilver, 0.85, 0.66, MOD_T + 0.14, MOD_X - MOD_W / 2 - 0.1, py, MOD_Z + MOD_T / 2 - 0.04);
}

const SH_X = 15.55;
const SH_W = 16.2;
const SH_H = 16.8;
const SH_T = 2.0;
const SH_Z = MOD_Z + MOD_T;
addBox(colBody, mats.aluminumCap, SH_W, SH_H, SH_T, SH_X, 0, SH_Z + SH_T / 2, 0.25, 1);

const shCap = new THREE.PlaneGeometry(SH_W - 0.8, SH_H - 0.8);
{
  const uv = shCap.attributes.uv;
  for (let i = 0; i < uv.count; i++) uv.setY(i, 1.0 - uv.getY(i));
  uv.needsUpdate = true;
}
shCap.rotateZ(-Math.PI / 2);
shCap.translate(SH_X, 0, SH_Z + SH_T + 0.015);
colBody.add(mats.shieldTex, shCap);

// Antena PCB oscura en zigzag sobre la zona despejada del módulo (+X = 24.4..30.6)
const antZ = MOD_Z + MOD_T + 0.04;
addBox(colBody, mats.antKeepout, 6.2, 16.0, 0.03, 27.4, 0.0, MOD_Z + MOD_T + 0.015);
for (const [dx, dy, x, y] of [
  [0.6, 13.0, 24.9, 0.0],
  [5.0, 0.6, 27.1, 6.2],
  [0.6, 3.0, 29.3, 4.9],
  [3.0, 0.6, 28.1, 3.4],
  [0.6, 2.8, 26.9, 2.2],
  [3.0, 0.6, 28.1, 0.8],
  [0.6, 2.8, 29.3, -0.4],
  [3.0, 0.6, 28.1, -1.8],
  [0.6, 2.8, 26.9, -3.0],
  [3.0, 0.6, 28.1, -4.4],
  [0.6, 2.2, 29.3, -5.4],
  [5.0, 0.6, 27.1, -6.2],
  [1.4, 0.6, 24.2, -6.2],
]) {
  addBox(colBody, mats.antennaDark, dx, dy, 0.08, x, y, antZ);
}

// 4. Doble conector USB-C hueco en -X
addUSBC(colBody, -32.7, 4.75, Z_TOP);
addUSBC(colBody, -32.7, -4.75, Z_TOP);

// 5. Pulsadores RST (móvil) y BOOT
const colBotonRst = crearColector();
addPulsadorSMD(colBody, mats, { x: -19.2, y: 5.5, z: Z_TOP, w: 3.4, d: 2.8, h: 1.3, r: 0.7, colBoton: colBotonRst, zBoton: 0.5 });
addPulsadorSMD(colBody, mats, { x: -19.2, y: -5.5, z: Z_TOP, w: 3.4, d: 2.8, h: 1.3, r: 0.7, zBoton: 0.5 });

// 6. Chips y pasivos (CP2102N, AMS1117, transistores, LED RGB 5050, LED PWR)
addQFN(colBody, mats, { x: -11.5, y: -4.2, z: Z_TOP, size: 5.0, h: 0.85, perSide: 7, pitch: 0.5, rotZ: Math.PI / 2 });
addSOT223(colBody, mats, { x: -6.8, y: 4.5, z: Z_TOP, rotZ: Math.PI });
addTransistorSOT23(colBody, mats, { x: -1.2, y: 4.8, z: Z_TOP, face: "top", rotZ: 0 });
addTransistorSOT23(colBody, mats, { x: -1.2, y: 1.8, z: Z_TOP, face: "top", rotZ: Math.PI });

// LED RGB direccionable 5050 (led_l) + LED PWR (led_on)
addLed5050(colBody, mats, { x: -12.0, y: 4.4, z: Z_TOP, size: 4.6, h: 1.45, matLuz: mats.led_l });
addLedSMD(colBody, mats, { x: -2.0, y: -5.2, z: Z_TOP, size: "0603", matLens: mats.led_on, face: "top" });

for (const [rx, ry, rot] of [
  [1.8, 5.2, 0], [1.8, 3.4, 0], [1.8, -3.4, 0], [1.8, -5.2, 0],
  [-5.2, -3.8, Math.PI / 2], [-3.6, -3.8, Math.PI / 2], [-15.8, -2.5, 0],
]) {
  addResistorSMD(colBody, mats, { x: rx, y: ry, z: Z_TOP, size: "0603", face: "top", rotZ: rot });
}
for (const [cx, cy, rot] of [
  [-15.8, 0.2, 0], [-15.8, 1.8, 0], [4.2, 1.5, Math.PI / 2], [4.2, -1.5, Math.PI / 2],
  [-3.8, 0.4, 0], [-6.8, -0.8, 0],
]) {
  addCapacitorSMD(colBody, mats, { x: cx, y: cy, z: Z_TOP, size: "0603", face: "top", rotZ: rot });
}

// 7. Exportar escena
const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));
scene.add(colBotonRst.buildGroup("boton_rst"));
for (const [name, info] of Object.entries(FICHA.pines)) {
  const n = new THREE.Object3D();
  n.name = "pin_" + name;
  n.position.set(...info.en);
  scene.add(n);
}

const outPath = join(dir, "modelo.glb");
const bytes = await exportarGLB(scene, outPath);
console.log(`esp32-s3-devkitc: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
