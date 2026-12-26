// componentes/esp32-p4-wifi6/modelo.mjs
// Waveshare ESP32-P4-WIFI6 (versión M): negra, alargada, 71.05 × 21.0 mm,
// bordes con media luna en los 40 pines, 4 agujeros y recorte para antena.
// Arriba (-X a +X): USB-C, PWR, MIC, bobina 4R7, BOOT/RESET, DISPLAY,
// memoria Flash, CAMERA, 4 agujeros IO9/GND/RXD/TXD, conector blanco USB de 4
// y módulo ESP32-C6-MINI-1 con antena al borde.
// Abajo (-Z): SoC ESP32-P4, ranura microSD, conector blanco SPK y dos tiras 1×20 hacia -Z.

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
const [PCB_W, PCB_H, PCB_T] = FICHA.medidas.placa; // [71.05, 21.0, 1.6]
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

const pcbTopTex = loadRgbaTexture("pcb_top.rgba", 1024, 303);
const shieldTex = loadRgbaTexture("shield.rgba", 512, 512);
const inductorTex = loadRgbaTexture("inductor.rgba", 128, 128);

const baseMats = crearMaterialesElectronica({ pcbColor: 0x16181c, traceColor: 0x282c34 });
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({ name: "pcbMask", color: 0x16181c, roughness: 0.56, metalness: 0.06 }),
  pcbTrace: baseMats.pcbTrace,
  pcbEdge: baseMats.pcbEdge,
  pcbTopTex: new THREE.MeshStandardMaterial({ name: "pcbTopTex", map: pcbTopTex, roughness: 0.56, metalness: 0.06 }),
  shieldTex: new THREE.MeshStandardMaterial({ name: "shieldTex", map: shieldTex, roughness: 0.3, metalness: 0.82 }),
  solderSilver: baseMats.solderSilver,
  aluminumCap: baseMats.aluminumCap,
  icBlack: baseMats.icBlack,
  darkPlastic: baseMats.darkPlastic,
  cavityDark: baseMats.cavityDark,
  smdCapTan: baseMats.smdCapTan,
  silkWhite: new THREE.MeshStandardMaterial({ name: "silkWhite", color: 0xe6e4dc, roughness: 0.45, metalness: 0.02 }),
  brass: new THREE.MeshStandardMaterial({ name: "brass", color: 0xc8a048, roughness: 0.28, metalness: 0.88 }),
  inductorGrey: new THREE.MeshStandardMaterial({ name: "inductorGrey", color: 0x3b3d42, roughness: 0.62, metalness: 0.12 }),
  inductorTex: new THREE.MeshStandardMaterial({ name: "inductorTex", map: inductorTex, roughness: 0.6, metalness: 0.1 }),
  modPcb: new THREE.MeshStandardMaterial({ name: "modPcb", color: 0x1a1c20, roughness: 0.62, metalness: 0.06 }),
  led_on: new THREE.MeshStandardMaterial({ name: "led_on", color: 0xd93838, emissive: 0x2b0505, roughness: 0.24, metalness: 0.06 }),
  led_l: new THREE.MeshStandardMaterial({ name: "led_l", color: 0x28c76f, emissive: 0x042611, roughness: 0.24, metalness: 0.06 }),
};

function addBox(col, mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// USB-C hueco mirando a -X
function addUSBCNegX(col, xFront, yCenter, zBase) {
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
}

// Contorno PCB con recorte para antena del C6 en +X y los 4 agujeros de montaje + 4 agujeros UART
const HOLES = FICHA.medidas.agujeros.map(([x, y]) => ({ x, y, r: 1.0, padR: 1.65 }));
const UART_HOLES = [-3.81, -1.27, 1.27, 3.81].map((y) => ({ x: 8.8, y, r: 0.45, padR: 0.8 }));

function crearContorno() {
  const hw = PCB_W / 2;
  const hh = PCB_H / 2;
  const s = new THREE.Shape();
  // Empieza esquina inferior izquierda (-X, -Y)
  const r = 1.0;
  s.moveTo(-hw + r, -hh);
  s.lineTo(hw - r, -hh);
  s.quadraticCurveTo(hw, -hh, hw, -hh + r);
  s.lineTo(hw, -6.9);
  s.lineTo(hw - 5.2, -6.9);
  s.lineTo(hw - 5.2, 6.9);
  s.lineTo(hw, 6.9);
  s.lineTo(hw, hh - r);
  s.quadraticCurveTo(hw, hh, hw - r, hh);
  s.lineTo(-hw + r, hh);
  s.quadraticCurveTo(-hw, hh, -hw, hh - r);
  s.lineTo(-hw, -hh + r);
  s.quadraticCurveTo(-hw, -hh, -hw + r, -hh);

  for (const h of [...HOLES, ...UART_HOLES]) {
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

// Anillos dorados para agujeros de montaje y 4 agujeros UART
for (const h of [...HOLES, ...UART_HOLES]) {
  const wall = new THREE.CylinderGeometry(h.r - 0.02, h.r - 0.02, PCB_T + 0.04, 14, 1, true);
  wall.rotateX(Math.PI / 2);
  wall.index?.array.reverse?.();
  wall.computeVertexNormals();
  wall.translate(h.x, h.y, Z_TOP / 2);
  colBody.add(mats.brass, wall);
  const topPad = new THREE.RingGeometry(h.r - 0.02, h.padR, 14);
  topPad.translate(h.x, h.y, Z_TOP + 0.02);
  colBody.add(mats.brass, topPad);
}

// 1. Dos tiras macho 1×20 hacia -Z (versión M, punta en z = -8.5) + almenado dorado en los bordes
for (const yRow of [8.89, -8.89]) {
  const yEdge = yRow > 0 ? PCB_H / 2 : -PCB_H / 2;
  addBox(colBody, mats.darkPlastic, 19 * 2.54 + 2.4, 2.4, 2.5, -6.875, yRow, Z_BACK - 1.25, 0.12, 1);
  for (let i = 0; i < 20; i++) {
    const px = -31.005 + i * 2.54;
    // Pad almenado dorado (media luna al ras del borde y <= ±10.65)
    const cast = new THREE.CylinderGeometry(0.68, 0.68, PCB_T + 0.04, 10);
    cast.rotateX(Math.PI / 2);
    cast.translate(px, yEdge - (yRow > 0 ? 0.55 : -0.55), Z_TOP / 2);
    colBody.add(mats.brass, cast);
    const padTop = new THREE.BoxGeometry(1.5, 2.0, 0.04);
    padTop.translate(px, yRow + (yRow > 0 ? 0.45 : -0.45), Z_TOP + 0.02);
    colBody.add(mats.brass, padTop);

    // Pin macho hacia abajo (-Z)
    addSoldadura(colBody, mats.solderSilver, { x: px, y: yRow, z: Z_TOP, rBase: 0.68, rTop: 0.32, height: 0.55, face: "top", segs: 8 });
    addBox(colBody, mats.solderSilver, 0.64, 0.64, 10.15, px, yRow, -3.075);
    const tip = new THREE.ConeGeometry(0.45, 0.35, 4);
    tip.rotateX(-Math.PI / 2);
    tip.rotateZ(Math.PI / 4);
    tip.translate(px, yRow, -8.325);
    colBody.add(mats.solderSilver, tip.toNonIndexed());
  }
}

// 2. Cara superior (+Z): USB-C, PWR, MIC, bobina 4R7, BOOT/RESET, DISPLAY, Flash, CAMERA, UART, USB 4p, C6
addUSBCNegX(colBody, -36.5, 0.0, Z_TOP);
addLedSMD(colBody, mats, { x: -31.8, y: 5.8, z: Z_TOP, size: "0603", matLens: mats.led_on, face: "top" });
// Micrófono MEMS
addBox(colBody, mats.aluminumCap, 3.0, 2.2, 1.0, -29.0, -5.6, Z_TOP + 0.5, 0.1, 1);
const micHole = new THREE.CylinderGeometry(0.42, 0.42, 0.1, 12);
micHole.rotateX(Math.PI / 2);
micHole.translate(-29.0, -5.6, Z_TOP + 1.02);
colBody.add(mats.cavityDark, micHole);

// Bobina 4R7 con grabado superior
addBox(colBody, mats.inductorGrey, 5.2, 5.2, 2.8, -25.4, 0.0, Z_TOP + 1.4, 0.28, 1);
{
  const indCap = new THREE.PlaneGeometry(4.6, 4.6);
  const uv = indCap.attributes.uv;
  for (let i = 0; i < uv.count; i++) uv.setY(i, 1.0 - uv.getY(i));
  uv.needsUpdate = true;
  indCap.translate(-25.4, 0.0, Z_TOP + 2.82);
  colBody.add(mats.inductorTex, indCap);
}
addBox(colBody, mats.solderSilver, 0.9, 3.8, 0.45, -27.9, 0.0, Z_TOP + 0.22);
addBox(colBody, mats.solderSilver, 0.9, 3.8, 0.45, -22.9, 0.0, Z_TOP + 0.22);

// Botones BOOT y RESET (RESET animado en boton_rst)
const colBotonRst = crearColector();
addPulsadorSMD(colBody, mats, { x: -19.8, y: -2.8, z: Z_TOP, w: 3.0, d: 2.5, h: 1.25, r: 0.65, zBoton: 0.45 });
addPulsadorSMD(colBody, mats, { x: -19.8, y: 2.8, z: Z_TOP, w: 3.0, d: 2.5, h: 1.25, r: 0.65, colBoton: colBotonRst, zBoton: 0.45 });
addLedSMD(colBody, mats, { x: -16.5, y: 3.8, z: Z_TOP, size: "0603", matLens: mats.led_l, face: "top" });

// Conector DISPLAY FPC (vertical en Y)
addBox(colBody, mats.darkPlastic, 3.4, 14.0, 1.9, -11.5, 0.0, Z_TOP + 0.95, 0.08, 1);
addBox(colBody, mats.silkWhite, 1.2, 13.4, 0.55, -12.7, 0.0, Z_TOP + 1.45);
// Memoria Flash (32 MB NOR)
addBox(colBody, mats.icBlack, 5.6, 6.8, 1.1, -5.0, 0.0, Z_TOP + 0.55, 0.14, 1);
// Conector CAMERA FPC (vertical en Y)
addBox(colBody, mats.darkPlastic, 3.4, 14.0, 1.9, 1.8, 0.0, Z_TOP + 0.95, 0.08, 1);
addBox(colBody, mats.silkWhite, 1.2, 13.4, 0.55, 3.0, 0.0, Z_TOP + 1.45);

// Conector blanco USB 4 pines (MX1.25) con cavidad hueca real hacia -X y +Z
{
  const ux = 15.0;
  const uh = 3.1;
  addBox(colBody, mats.silkWhite, 4.2, 7.6, 0.65, ux, 0.0, Z_TOP + 0.325);
  addBox(colBody, mats.silkWhite, 0.7, 7.6, uh, ux + 1.75, 0.0, Z_TOP + uh / 2);
  addBox(colBody, mats.silkWhite, 4.2, 0.7, uh, ux, 3.45, Z_TOP + uh / 2);
  addBox(colBody, mats.silkWhite, 4.2, 0.7, uh, ux, -3.45, Z_TOP + uh / 2);
  addBox(colBody, mats.silkWhite, 0.65, 1.8, uh, ux - 1.75, 2.9, Z_TOP + uh / 2);
  addBox(colBody, mats.silkWhite, 0.65, 1.8, uh, ux - 1.75, -2.9, Z_TOP + uh / 2);
  addBox(colBody, mats.cavityDark, 2.8, 5.9, 0.12, ux - 0.1, 0.0, Z_TOP + 0.7);
  for (const py of [-1.875, -0.625, 0.625, 1.875]) {
    addBox(colBody, mats.brass, 2.1, 0.38, 0.55, ux - 0.2, py, Z_TOP + 1.45);
  }
}

// Módulo ESP32-C6-MINI-1 con antena al borde (+X)
{
  const mx = 27.6;
  addBox(colBody, mats.modPcb, 16.2, 13.2, 0.8, mx, 0.0, Z_TOP + 0.42);
  addBox(colBody, mats.aluminumCap, 11.2, 12.2, 1.75, mx - 2.2, 0.0, Z_TOP + 1.68, 0.2, 1);
  const shCap = new THREE.PlaneGeometry(10.4, 11.4);
  {
    const uv = shCap.attributes.uv;
    for (let i = 0; i < uv.count; i++) uv.setY(i, 1.0 - uv.getY(i));
    uv.needsUpdate = true;
  }
  shCap.rotateZ(-Math.PI / 2);
  shCap.translate(mx - 2.2, 0.0, Z_TOP + 2.58);
  colBody.add(mats.shieldTex, shCap);
  // Antena PCB meander en el borde +X
  for (const [dx, dy, x, y] of [
    [0.45, 9.0, 31.6, 0.0],
    [2.6, 0.45, 32.9, 4.3],
    [0.45, 3.6, 34.2, 2.7],
    [2.6, 0.45, 32.9, -4.3],
  ]) {
    addBox(colBody, mats.brass, dx, dy, 0.06, x, y, Z_TOP + 0.85);
  }
}

// Pequeños SMD repartidos
for (const [rx, ry] of [[-16.5, -2.5], [-16.5, 0.5], [5.2, 4.0], [5.2, -4.0]]) {
  addResistorSMD(colBody, mats, { x: rx, y: ry, z: Z_TOP, size: "0603", face: "top" });
}
for (const [cx, cy] of [[-28.8, 3.5], [-21.5, 0.0], [5.2, 1.5], [5.2, -1.5]]) {
  addCapacitorSMD(colBody, mats, { x: cx, y: cy, z: Z_TOP, size: "0603", face: "top" });
}

// 3. Cara inferior (-Z): ESP32-P4, ranura microSD y conector blanco SPK
addQFN(colBody, mats, { x: -12.0, y: 0.0, z: Z_BACK, size: 10.0, h: 1.0, perSide: 14, pitch: 0.62, face: "bot" });
// Ranura microSD hueca en -Z
addBox(colBody, mats.aluminumCap, 12.2, 13.6, 0.28, 6.0, 0.0, Z_BACK - 1.66);
addBox(colBody, mats.aluminumCap, 12.2, 0.5, 1.8, 6.0, 6.55, Z_BACK - 0.9);
addBox(colBody, mats.aluminumCap, 12.2, 0.5, 1.8, 6.0, -6.55, Z_BACK - 0.9);
addBox(colBody, mats.aluminumCap, 0.5, 13.6, 1.8, 0.15, 0.0, Z_BACK - 0.9);
addBox(colBody, mats.cavityDark, 10.8, 12.2, 1.35, 6.5, 0.0, Z_BACK - 0.78);
// Conector blanco SPK 2 pines en -Z con cavidad y 2 pines metálicos
addBox(colBody, mats.silkWhite, 4.2, 4.8, 0.55, 16.5, 0.0, Z_BACK - 0.275);
addBox(colBody, mats.silkWhite, 0.65, 4.8, 2.8, 18.25, 0.0, Z_BACK - 1.4);
addBox(colBody, mats.silkWhite, 4.2, 0.65, 2.8, 16.5, 2.075, Z_BACK - 1.4);
addBox(colBody, mats.silkWhite, 4.2, 0.65, 2.8, 16.5, -2.075, Z_BACK - 1.4);
addBox(colBody, mats.cavityDark, 2.8, 3.2, 0.12, 16.3, 0.0, Z_BACK - 0.62);
addBox(colBody, mats.brass, 1.9, 0.36, 0.55, 16.2, -0.75, Z_BACK - 1.35);
addBox(colBody, mats.brass, 1.9, 0.36, 0.55, 16.2, 0.75, Z_BACK - 1.35);

for (let i = 0; i < 20; i += 4) {
  const px = -31.005 + i * 2.54;
  addPista(colBody, mats.pcbTrace, [[px, 8.89], [px, 5.0], [-12.0, 0.0]], { z: Z_BACK, width: 0.24, face: "bot" });
  addVia(colBody, mats, { x: px, y: 5.8, zBack: Z_BACK, zFront: Z_TOP, rOuter: 0.34, rHole: 0.16 });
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
console.log(`esp32-p4-wifi6: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
