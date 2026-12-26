// componentes/esp32-p4-function-ev/modelo.mjs
// ESP32-P4-Function-EV-Board (88 × 74 mm): SoC ESP32-P4 QFN-104, módulo auxiliar
// ESP32-C6-MINI-1 (Wi-Fi 6) con blindaje y antena, RJ45 Ethernet hueco, USB-A hueco,
// doble USB-C, MIPI-DSI, MIPI-CSI, microSD, jack audio 3.5 mm, J1 2×20 macho +Z.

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
  addPulsadorSMD,
  addQFN,
  addElectroliticoSMD,
  rectRedondeado,
  cajaRedondeada,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(dir, "ficha.json"), "utf8"));
const [PCB_W, PCB_H, PCB_T] = FICHA.medidas.placa; // [88.0, 74.0, 1.6]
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

const pcbTopTex = loadRgbaTexture("pcb_top.rgba", 1024, 861);
const shieldTex = loadRgbaTexture("shield.rgba", 512, 512);

const baseMats = crearMaterialesElectronica({ pcbColor: 0x20242c, traceColor: 0x363e4c });
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({ name: "pcbMask", color: 0x20242c, roughness: 0.58, metalness: 0.06 }),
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
  led_on: new THREE.MeshStandardMaterial({ name: "led_on", color: 0xd93838, emissive: 0x2b0505, roughness: 0.24, metalness: 0.06 }),
  led_l: new THREE.MeshStandardMaterial({ name: "led_l", color: 0x28c76f, emissive: 0x042611, roughness: 0.24, metalness: 0.06 }),
};

function addBox(col, mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// USB-C hueco mirando a -Y
function addUSBCNegY(col, xCenter, yFront, zBase) {
  const d = 7.3;
  const w = 8.4;
  const h = 3.2;
  const rOut = 1.45;
  const wall = 0.3;
  const s = rectRedondeado(w, h, rOut);
  const hs = rectRedondeado(w - 2 * wall, h - 2 * wall, Math.max(0.4, rOut - wall));
  const hole = new THREE.Path();
  hole.setFromPoints(hs.getPoints(12).reverse());
  s.holes.push(hole);
  const shell = new THREE.ExtrudeGeometry(s, { depth: d, bevelEnabled: false, curveSegments: 10 });
  shell.rotateX(-Math.PI / 2);
  shell.translate(xCenter, yFront, zBase + h / 2);
  col.add(mats.aluminumCap, shell);
  addBox(col, mats.cavityDark, w - 0.8, 0.4, h - 0.8, xCenter, yFront + d - 0.3, zBase + h / 2);
  addBox(col, mats.darkPlastic, w - 2.6, d - 1.4, 0.65, xCenter, yFront + d / 2 + 0.35, zBase + h / 2);
}

const HOLES = FICHA.medidas.agujeros.map(([x, y]) => ({ x, y, r: 1.6, padR: 2.6 }));
function crearContorno() {
  const s = rectRedondeado(PCB_W, PCB_H, 2.5);
  for (const h of HOLES) {
    const p = new THREE.Path();
    p.absarc(h.x, h.y, h.r, 0, Math.PI * 2, true);
    s.holes.push(p);
  }
  return s;
}

const colBody = crearColector();
const maskT = 0.05;
const coreG = new THREE.ExtrudeGeometry(crearContorno(), { depth: PCB_T - 2 * maskT, bevelEnabled: false, curveSegments: 8 });
coreG.translate(0, 0, Z_BACK + maskT);
colBody.add(mats.pcbEdge, coreG);

const botG = new THREE.ExtrudeGeometry(crearContorno(), { depth: maskT, bevelEnabled: false, curveSegments: 8 });
botG.translate(0, 0, Z_BACK);
colBody.add(mats.pcbMask, botG);

const topEdgeG = new THREE.ExtrudeGeometry(crearContorno(), { depth: maskT, bevelEnabled: false, curveSegments: 8 });
topEdgeG.translate(0, 0, Z_TOP - maskT);
colBody.add(mats.pcbMask, topEdgeG);

const topCapG = new THREE.ShapeGeometry(crearContorno(), 8);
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

// Taladros metalizados PTH
for (const h of HOLES) {
  const wall = new THREE.CylinderGeometry(h.r - 0.04, h.r - 0.04, PCB_T + 0.04, 16, 1, true);
  wall.rotateX(Math.PI / 2);
  wall.index?.array.reverse?.();
  wall.computeVertexNormals();
  wall.translate(h.x, h.y, Z_TOP / 2);
  colBody.add(mats.solderSilver, wall);
  const topPad = new THREE.RingGeometry(h.r - 0.04, h.padR, 18);
  topPad.translate(h.x, h.y, Z_TOP + 0.02);
  colBody.add(mats.solderSilver, topPad);
}

// 1. Cabecera J1 2×20 macho hacia +Z (punta en z = 10.1)
addBox(colBody, mats.darkPlastic, 20 * 2.54 + 0.4, 5.08, 2.5, 0, 30.27, Z_TOP + 1.25, 0.14, 1);
for (let i = 0; i < 20; i++) {
  const px = -24.13 + i * 2.54;
  for (const py of [29.0, 31.54]) {
    addBox(colBody, mats.solderSilver, 0.64, 0.64, 9.0, px, py, Z_TOP + 4.0);
    const tip = new THREE.ConeGeometry(0.45, 0.35, 4);
    tip.rotateX(Math.PI / 2);
    tip.rotateZ(Math.PI / 4);
    tip.translate(px, py, 9.925);
    colBody.add(mats.solderSilver, tip.toNonIndexed());
    addSoldadura(colBody, mats.solderSilver, { x: px, y: py, z: Z_BACK, rBase: 0.72, rTop: 0.32, height: 0.55, face: "bot", segs: 8 });
  }
}

// 2. SoC principal ESP32-P4 (QFN-104 10 × 10 mm)
addQFN(colBody, mats, { x: -4.0, y: 2.0, z: Z_TOP, size: 10.0, h: 1.0, perSide: 14, pitch: 0.62 });

// 3. Módulo auxiliar ESP32-C6-MINI-1 (Wi-Fi 6) en +X, +Y
{
  const mx = 26.5;
  const my = 12.0;
  addBox(colBody, mats.modPcb, 16.6, 13.2, 0.8, mx, my, Z_TOP + 0.44);
  addBox(colBody, mats.aluminumCap, 11.4, 12.4, 1.8, mx - 2.0, my, Z_TOP + 1.74, 0.2, 1);
  const shCap = new THREE.PlaneGeometry(10.6, 11.6);
  {
    const uv = shCap.attributes.uv;
    for (let i = 0; i < uv.count; i++) uv.setY(i, 1.0 - uv.getY(i));
    uv.needsUpdate = true;
  }
  shCap.rotateZ(-Math.PI / 2);
  shCap.translate(mx - 2.0, my, Z_TOP + 2.66);
  colBody.add(mats.shieldTex, shCap);
  // Antena PCB
  for (const [dx, dy, x, y] of [
    [0.45, 9.0, mx + 4.4, my],
    [2.6, 0.45, mx + 5.7, my + 4.3],
    [0.45, 3.6, mx + 7.0, my + 2.7],
    [2.6, 0.45, mx + 5.7, my - 4.3],
  ]) {
    addBox(colBody, mats.brass, dx, dy, 0.06, x, y, Z_TOP + 0.88);
  }
}

// 4. Puerto RJ45 Ethernet hueco en -X, -Y
{
  const rx = -34.5;
  const ry = -18.0;
  const rl = 21.0;
  const rw = 16.0;
  const rh = 13.5;
  addBox(colBody, mats.aluminumCap, rl, rw, 0.5, rx, ry, Z_TOP + rh - 0.25);
  addBox(colBody, mats.aluminumCap, rl, 0.5, rh, rx, ry + rw / 2 - 0.25, Z_TOP + rh / 2);
  addBox(colBody, mats.aluminumCap, rl, 0.5, rh, rx, ry - rw / 2 + 0.25, Z_TOP + rh / 2);
  addBox(colBody, mats.aluminumCap, 0.5, rw, rh, rx + rl / 2 - 0.25, ry, Z_TOP + rh / 2);
  addBox(colBody, mats.cavityDark, rl - 1.2, rw - 1.4, rh - 1.2, rx + 0.6, ry, Z_TOP + rh / 2 - 0.1);
  // Pines dorados interiores
  for (let i = 0; i < 8; i++) {
    addBox(colBody, mats.brass, 3.8, 0.45, 0.2, rx - rl / 2 + 4.0, ry - 4.2 + i * 1.2, Z_TOP + 8.5);
  }
  // Ventanas LED de enlace en la boca del RJ45 (-X)
  addBox(colBody, mats.led_l, 0.35, 2.2, 1.3, rx - rl / 2 + 0.2, ry + 5.2, Z_TOP + rh - 1.6);
  addBox(colBody, mats.brass, 0.35, 2.2, 1.3, rx - rl / 2 + 0.2, ry - 5.2, Z_TOP + rh - 1.6);
}

// 5. Puerto USB-A host hueco en -X, +Y
{
  const ux = -38.0;
  const uy = 6.0;
  const ul = 14.0;
  const uw = 14.2;
  const uh = 6.8;
  addBox(colBody, mats.aluminumCap, ul, uw, 0.45, ux, uy, Z_TOP + uh - 0.22);
  addBox(colBody, mats.aluminumCap, ul, uw, 0.45, ux, uy, Z_TOP + 0.22);
  addBox(colBody, mats.aluminumCap, ul, 0.45, uh, ux, uy + uw / 2 - 0.22, Z_TOP + uh / 2);
  addBox(colBody, mats.aluminumCap, ul, 0.45, uh, ux, uy - uw / 2 + 0.22, Z_TOP + uh / 2);
  addBox(colBody, mats.cavityDark, 0.5, uw - 1.0, uh - 1.0, ux + ul / 2 - 0.3, uy, Z_TOP + uh / 2);
  addBox(colBody, mats.silkWhite, 9.0, uw - 2.6, 1.8, ux - 1.5, uy, Z_TOP + 1.8);
}

// 6. Doble USB-C en -Y
addUSBCNegY(colBody, -12.0, -37.8, Z_TOP);
addUSBCNegY(colBody, 4.0, -37.8, Z_TOP);

// 7. Conectores MIPI-DSI, MIPI-CSI, microSD y audio 3.5 mm
// MIPI-DSI
addBox(colBody, mats.darkPlastic, 18.0, 3.6, 2.0, 20.0, -28.0, Z_TOP + 1.0, 0.1, 1);
addBox(colBody, mats.silkWhite, 17.2, 1.4, 0.6, 20.0, -29.4, Z_TOP + 1.5);
// MIPI-CSI
addBox(colBody, mats.darkPlastic, 3.6, 18.0, 2.0, 37.5, -10.0, Z_TOP + 1.0, 0.1, 1);
addBox(colBody, mats.silkWhite, 1.4, 17.2, 0.6, 39.0, -10.0, Z_TOP + 1.5);
// microSD
addBox(colBody, mats.aluminumCap, 14.0, 14.0, 1.9, -35.0, 23.0, Z_TOP + 0.95);
// Jack audio 3.5 mm
addBox(colBody, mats.darkPlastic, 10.5, 6.2, 5.2, 36.0, -28.0, Z_TOP + 2.6, 0.2, 1);
const jackBarrel = new THREE.CylinderGeometry(2.4, 2.4, 2.2, 18);
jackBarrel.rotateZ(Math.PI / 2);
jackBarrel.translate(42.2, -28.0, Z_TOP + 2.6);
colBody.add(mats.aluminumCap, jackBarrel);

// 8. Condensadores electrolíticos, botones, LEDs y SMD
addElectroliticoSMD(colBody, mats, { x: -18.0, y: 12.0, zTop: Z_TOP, r: 3.1, h: 5.5 });
addElectroliticoSMD(colBody, mats, { x: -18.0, y: 2.0, zTop: Z_TOP, r: 3.1, h: 5.5 });

const colBotonRst = crearColector();
addPulsadorSMD(colBody, mats, { x: 14.0, y: -10.0, z: Z_TOP, w: 3.4, d: 2.8, h: 1.3, r: 0.7, colBoton: colBotonRst, zBoton: 0.5 });
addPulsadorSMD(colBody, mats, { x: 22.0, y: -10.0, z: Z_TOP, w: 3.4, d: 2.8, h: 1.3, r: 0.7, zBoton: 0.5 });

addLedSMD(colBody, mats, { x: 14.0, y: -19.0, z: Z_TOP, size: "0603", matLens: mats.led_on, face: "top" });
addLedSMD(colBody, mats, { x: 19.0, y: -19.0, z: Z_TOP, size: "0603", matLens: mats.led_l, face: "top" });

for (const [rx, ry] of [[-12, 12], [-12, 9], [8, 12], [8, 9], [8, -2], [8, -5]]) {
  addResistorSMD(colBody, mats, { x: rx, y: ry, z: Z_TOP, size: "0603", face: "top" });
}
for (const [cx, cy] of [[-4, 10], [-1, 10], [2, 10], [-4, -6], [-1, -6], [2, -6]]) {
  addCapacitorSMD(colBody, mats, { x: cx, y: cy, z: Z_TOP, size: "0603", face: "top" });
}
// Cristal principal 40 MHz junto al ESP32-P4
addBox(colBody, mats.aluminumCap, 3.2, 2.5, 0.8, 5.5, 4.5, Z_TOP + 0.4, 0.1, 1);

// Pistas y vías en la cara inferior
for (let i = 0; i < 20; i += 4) {
  const px = -24.13 + i * 2.54;
  addPista(colBody, mats.pcbTrace, [[px, 29.0], [px, 14.0], [-4.0, 2.0]], { z: Z_BACK, width: 0.3, face: "bot" });
  addVia(colBody, mats, { x: px, y: 20.0, zBack: Z_BACK, zFront: Z_TOP, rOuter: 0.42, rHole: 0.2 });
}

const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));
scene.add(colBotonRst.buildGroup("boton_rst"));
for (const [name, info] of Object.entries(FICHA.pines)) {
  const n = new THREE.Object3D();
  n.name = "pin_" + name;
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
console.log(`esp32-p4-function-ev: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
