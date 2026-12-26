// componentes/esp32-c3-supermini/modelo.mjs
// ESP32-C3 SuperMini (22.52 × 18.0 mm): USB-C hueco, ESP32-C3 QFN-32 expuesto,
// antena cerámica roja, cristal SMD, pulsadores RST/BOOT, 2 LED y 2×8 pines hacia -Z.
// Unidades: mm. Origen: centro de la placa, cara inferior z = 0.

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
  rectRedondeado,
  cajaRedondeada,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(dir, "ficha.json"), "utf8"));
const [PCB_W, PCB_H, PCB_T] = FICHA.medidas.placa; // [22.52, 18.0, 1.6]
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

const pcbTopTex = loadRgbaTexture("pcb_top.rgba", 512, 409);
const baseMats = crearMaterialesElectronica({ pcbColor: 0x1e222a, traceColor: 0x353d4b });
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({ name: "pcbMask", color: 0x1e222a, roughness: 0.56, metalness: 0.06 }),
  pcbTrace: baseMats.pcbTrace,
  pcbEdge: baseMats.pcbEdge,
  pcbTopTex: new THREE.MeshStandardMaterial({ name: "pcbTopTex", map: pcbTopTex, roughness: 0.56, metalness: 0.06 }),
  solderSilver: baseMats.solderSilver,
  aluminumCap: baseMats.aluminumCap,
  icBlack: baseMats.icBlack,
  darkPlastic: baseMats.darkPlastic,
  cavityDark: baseMats.cavityDark,
  smdCapTan: baseMats.smdCapTan,
  silkWhite: baseMats.silkWhite,
  brass: new THREE.MeshStandardMaterial({ name: "brass", color: 0xc59a45, roughness: 0.28, metalness: 0.88 }),
  goldPad: new THREE.MeshStandardMaterial({ name: "goldPad", color: 0xd4a948, roughness: 0.24, metalness: 0.9 }),
  ceramicAnt: new THREE.MeshStandardMaterial({ name: "ceramicAnt", color: 0x9c2c2c, roughness: 0.34, metalness: 0.08 }),
  led_on: new THREE.MeshStandardMaterial({ name: "led_on", color: 0xd93838, emissive: 0x2b0505, roughness: 0.24, metalness: 0.06 }),
  led_l: new THREE.MeshStandardMaterial({ name: "led_l", color: 0x2980f2, emissive: 0x031733, roughness: 0.24, metalness: 0.06 }),
};

function addBox(col, mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

function addUSBC(col, xFront, yCenter, zBase) {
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
  shell.rotateY(Math.PI / 2);
  shell.rotateX(Math.PI / 2);
  shell.translate(xFront, yCenter, zBase + h / 2);
  col.add(mats.aluminumCap, shell);
  addBox(col, mats.cavityDark, 0.4, w - 0.8, h - 0.8, xFront + d - 0.3, yCenter, zBase + h / 2);
  addBox(col, mats.darkPlastic, d - 1.4, w - 2.6, 0.65, xFront + d / 2 + 0.35, yCenter, zBase + h / 2);
  for (let i = -3; i <= 3; i++) {
    addBox(col, mats.brass, d - 2.0, 0.28, 0.14, xFront + d / 2 + 0.2, yCenter + i * 0.6, zBase + h / 2 + 0.34);
  }
  // Pestañas SMD de soldadura del conector USB-C
  for (const sy of [-w / 2 - 0.15, w / 2 + 0.15]) {
    addBox(col, mats.solderSilver, 1.3, 0.65, 0.34, xFront + 2.2, yCenter + sy, zBase + 0.17);
    addBox(col, mats.solderSilver, 1.3, 0.65, 0.34, xFront + 5.6, yCenter + sy, zBase + 0.17);
  }
}

const colBody = crearColector();
const pcbShape = rectRedondeado(PCB_W, PCB_H, 0.9);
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

// Pistas y vías inferiores
for (let i = 0; i < 8; i += 2) {
  const px = -8.89 + i * 2.54;
  addPista(colBody, mats.pcbTrace, [[px, 7.62], [px, 4.0], [px + 1.0, 2.0]], { z: Z_BACK, width: 0.22, face: "bot" });
  addPista(colBody, mats.pcbTrace, [[px, -7.62], [px, -4.0], [px + 1.0, -2.0]], { z: Z_BACK, width: 0.22, face: "bot" });
  addVia(colBody, mats, { x: px, y: 3.2, zBack: Z_BACK, zFront: Z_TOP, rOuter: 0.3, rHole: 0.14 });
}

// Dos tiras macho 1×8 hacia -Z (punta exacta en z = -8.5) + medias lunas doradas en el canto
for (const yRow of [7.62, -7.62]) {
  const edgeY = yRow > 0 ? PCB_H / 2 : -PCB_H / 2;
  addBox(colBody, mats.darkPlastic, 7 * 2.54 + 2.42, 2.34, 2.5, 0, yRow, Z_BACK - 1.25, 0.12, 1);
  for (let i = 0; i < 8; i++) {
    const px = -8.89 + i * 2.54;
    const topPad = new THREE.RingGeometry(0.4, 0.76, 10);
    topPad.translate(px, yRow, Z_TOP + 0.02);
    colBody.add(mats.solderSilver, topPad);
    // Media luna dorada (castellation) al ras del canto exterior del PCB (sin salirse de y = ±9.0)
    const castShape = new THREE.Shape();
    const sgn = yRow > 0 ? -1 : 1;
    castShape.absarc(0, 0, 0.72, yRow > 0 ? Math.PI : 0, yRow > 0 ? Math.PI * 2 : Math.PI, false);
    castShape.closePath();
    const castHole = new THREE.Path();
    castHole.absarc(0, sgn * 0.04, 0.36, 0, Math.PI * 2, true);
    const castGeo = new THREE.ExtrudeGeometry(castShape, { depth: PCB_T + 0.04, bevelEnabled: false, curveSegments: 10 });
    castGeo.translate(px, edgeY - (yRow > 0 ? 0.02 : -0.02), -0.02);
    colBody.add(mats.goldPad, castGeo);
    addSoldadura(colBody, mats.solderSilver, { x: px, y: yRow, z: Z_TOP, rBase: 0.7, rTop: 0.32, height: 0.6, face: "top", segs: 10 });
    addBox(colBody, mats.solderSilver, 0.64, 0.64, 10.15, px, yRow, -3.075);
    const tip = new THREE.ConeGeometry(0.45, 0.35, 4);
    tip.rotateX(-Math.PI / 2);
    tip.rotateZ(Math.PI / 4);
    tip.translate(px, yRow, -8.325);
    colBody.add(mats.solderSilver, tip.toNonIndexed());
  }
}

// USB-C en -X
addUSBC(colBody, -12.7, 0.0, Z_TOP);

// Chip principal ESP32-C3 QFN-32 expuesto (5 × 5 mm), girado 45° a ~16 mm del borde USB (-11.26 + 16 = 4.74)
addQFN(colBody, mats, { x: 4.5, y: 0.0, z: Z_TOP, size: 5.0, h: 0.85, perSide: 8, pitch: 0.5, rotZ: Math.PI / 4 });

// Cristal dorado SMD 40 MHz junto al chip, por el lado del pin 21 (-Y), despejando el rótulo 10
addBox(colBody, mats.goldPad, 2.5, 1.9, 0.78, 5.15, -4.45, Z_TOP + 0.39, 0.1, 1);
addBox(colBody, mats.solderSilver, 0.5, 1.96, 0.22, 4.05, -4.45, Z_TOP + 0.11);
addBox(colBody, mats.solderSilver, 0.5, 1.96, 0.22, 6.25, -4.45, Z_TOP + 0.11);

// Antena cerámica roja centrada en el extremo (+X)
addBox(colBody, mats.ceramicAnt, 2.0, 7.8, 1.35, 9.75, 0.0, Z_TOP + 0.675, 0.12, 1);
addBox(colBody, mats.solderSilver, 2.05, 0.9, 1.4, 9.75, 3.65, Z_TOP + 0.675);
addBox(colBody, mats.solderSilver, 2.05, 0.9, 1.4, 9.75, -3.65, Z_TOP + 0.675);

// Pulsadores RST (móvil) y BOOT a ~9 mm del borde USB (-11.26 + 9 = -2.26), uno a cada lado
const colBotonRst = crearColector();
addPulsadorSMD(colBody, mats, { x: -2.26, y: 4.2, z: Z_TOP, w: 2.2, d: 1.6, h: 0.95, r: 0.45, colBoton: colBotonRst, zBoton: 0.35 });
addPulsadorSMD(colBody, mats, { x: -2.26, y: -4.2, z: Z_TOP, w: 2.2, d: 1.6, h: 0.95, r: 0.45, zBoton: 0.35 });

// LED PWR (rojo) y LED usuario GPIO8 (azul)
addLedSMD(colBody, mats, { x: -2.26, y: 1.6, z: Z_TOP, size: "0603", matLens: mats.led_on, face: "top" });
addLedSMD(colBody, mats, { x: -2.26, y: -1.6, z: Z_TOP, size: "0603", matLens: mats.led_l, face: "top" });

// Resistencias y MLCC
for (const [rx, ry, rot] of [[0.6, 4.2, 0], [2.6, 4.2, 0], [0.6, -4.2, 0], [2.6, -4.2, 0]]) {
  addResistorSMD(colBody, mats, { x: rx, y: ry, z: Z_TOP, size: "0603", face: "top", rotZ: rot });
}
for (const [cx, cy, rot] of [[7.6, 3.6, Math.PI / 2], [7.6, -3.6, Math.PI / 2], [-0.4, 2.6, 0], [-0.4, -2.6, 0]]) {
  addCapacitorSMD(colBody, mats, { x: cx, y: cy, z: Z_TOP, size: "0603", face: "top", rotZ: rot });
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

const outPath = join(dir, "modelo.glb");
const bytes = await exportarGLB(scene, outPath);
console.log(`esp32-c3-supermini: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
