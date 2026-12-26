// componentes/esp32-cam/modelo.mjs
// ESP32-CAM (40.5 × 27.0 mm): ranura microSD hueca en -X, cámara OV2640 con cinta FPC
// y barril de lente en +Z, flash LED blanco, antena PCB meander + conector u.FL,
// blindaje ESP32-S y botón RST en -Z, y 2×8 pines macho hacia -Z.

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
  rectRedondeado,
  revolucionZ,
  cajaRedondeada,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(dir, "ficha.json"), "utf8"));
const [PCB_W, PCB_H, PCB_T] = FICHA.medidas.placa; // [40.5, 27.0, 1.6]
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

const pcbTopTex = loadRgbaTexture("pcb_top.rgba", 768, 512);
const shieldTex = loadRgbaTexture("shield.rgba", 512, 512);

const baseMats = crearMaterialesElectronica({ pcbColor: 0x1e2128, traceColor: 0x353c48 });
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({ name: "pcbMask", color: 0x1e2128, roughness: 0.58, metalness: 0.06 }),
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
  ribbonCopper: new THREE.MeshStandardMaterial({ name: "ribbonCopper", color: 0xb87634, roughness: 0.45, metalness: 0.3 }),
  lensGlass: new THREE.MeshStandardMaterial({ name: "lensGlass", color: 0x14223a, roughness: 0.06, metalness: 0.4 }),
  led_on: new THREE.MeshStandardMaterial({ name: "led_on", color: 0xd93838, emissive: 0x2b0505, roughness: 0.24, metalness: 0.06 }),
  led_l: new THREE.MeshStandardMaterial({ name: "led_l", color: 0xf4f5f0, emissive: 0x2e2a1d, roughness: 0.22, metalness: 0.04 }),
};

function addBox(col, mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

const colBody = crearColector();

// 1. PCB principal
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

// 2. Dos tiras macho 1×8 hacia -Z (punta exacta en z = -8.5), empezando junto a la SD (x = -16.75)
const PIN_X0 = -16.75;
const PIN_CENTER_X = PIN_X0 + 3.5 * 2.54; // -7.86
for (const yRow of [11.43, -11.43]) {
  addBox(colBody, mats.darkPlastic, 7 * 2.54 + 2.42, 2.38, 2.5, PIN_CENTER_X, yRow, Z_BACK - 1.25, 0.12, 1);
  for (let i = 0; i < 8; i++) {
    const px = PIN_X0 + i * 2.54;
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

// 3. Ranura microSD hueca en -X (+Z)
{
  const sx = -12.8;
  const sw = 14.4; // X
  const sd = 14.6; // Y
  const sh = 1.95;
  // Base, techo y paredes laterales dejando boca abierta en -X
  addBox(colBody, mats.aluminumCap, sw, sd, 0.24, sx, 0, Z_TOP + sh - 0.12);
  addBox(colBody, mats.aluminumCap, sw, 0.4, sh, sx, sd / 2 - 0.2, Z_TOP + sh / 2);
  addBox(colBody, mats.aluminumCap, sw, 0.4, sh, sx, -sd / 2 + 0.2, Z_TOP + sh / 2);
  addBox(colBody, mats.aluminumCap, 0.4, sd, sh, sx + sw / 2 - 0.2, 0, Z_TOP + sh / 2);
  addBox(colBody, mats.cavityDark, sw - 0.8, sd - 0.9, sh - 0.35, sx + 0.2, 0, Z_TOP + (sh - 0.35) / 2 + 0.04);
  // Contactos dorados visibles en la entrada
  for (let i = 0; i < 8; i++) {
    addBox(colBody, mats.brass, 2.2, 0.55, 0.12, sx - sw / 2 + 2.5, -4.2 + i * 1.2, Z_TOP + 0.3);
  }
  // Ventanitas de anclaje superiores de la chapa
  for (const sy of [-sd / 2 - 0.12, sd / 2 + 0.12]) {
    addBox(colBody, mats.solderSilver, 1.8, 0.65, 0.4, sx - 4.0, sy, Z_TOP + 0.2);
    addBox(colBody, mats.solderSilver, 1.8, 0.65, 0.4, sx + 4.5, sy, Z_TOP + 0.2);
  }
  // Reborde oscuro de la ranura en -X
  addBox(colBody, mats.cavityDark, 0.5, sd - 1.2, 0.3, sx - sw / 2 + 0.2, 0, Z_TOP + sh - 0.36);
}

// 4. Conector FPC + cámara OV2640 con barril y lente de vidrio (+Z)
{
  // Conector FPC 24 pines
  addBox(colBody, mats.darkPlastic, 2.8, 12.6, 1.5, -3.2, 0, Z_TOP + 0.75, 0.1, 1);
  addBox(colBody, mats.silkWhite, 1.2, 12.2, 0.5, -4.1, 0, Z_TOP + 1.15);
  for (let i = -5; i <= 5; i++) {
    addBox(colBody, mats.brass, 0.45, 0.28, 0.12, -2.05, i * 0.9, Z_TOP + 0.68);
  }
  // Cinta FPC naranja-cobre
  addBox(colBody, mats.ribbonCopper, 7.6, 9.2, 0.16, 0.6, 0, Z_TOP + 0.55);

  // Cuerpo de la cámara OV2640 (8.5 × 8.5 mm)
  const cx = 3.5;
  addBox(colBody, mats.darkPlastic, 8.5, 8.5, 2.2, cx, 0, Z_TOP + 1.6, 0.2, 1);
  // Barril escalonado de la lente
  const barrel = revolucionZ(
    [
      [0.01, 0],
      [3.9, 0],
      [3.9, 1.6],
      [3.2, 1.9],
      [3.2, 3.0],
      [2.3, 3.2],
      [2.3, 2.6],
      [0.01, 2.6],
    ],
    28
  );
  barrel.translate(cx, 0, Z_TOP + 2.7);
  colBody.add(mats.darkPlastic, barrel);

  // Anillo metálico fino del objetivo
  const ring = new THREE.RingGeometry(2.3, 2.8, 28);
  ring.translate(cx, 0, Z_TOP + 5.75);
  colBody.add(mats.aluminumCap, ring);

  // Lente oscura brillante
  const lens = new THREE.CircleGeometry(2.25, 28);
  lens.translate(cx, 0, Z_TOP + 5.4);
  colBody.add(mats.lensGlass, lens);
}

// 5. Flash LED blanco de alta potencia (GPIO4, led_l) en esquina (+X, -Y) y conector u.FL en +X
// Sin antena en la cara delantera: la antena dorada pertenece al módulo del dorso (-Z)
{
  addBox(colBody, mats.silkWhite, 3.4, 3.4, 1.1, 15.8, -9.2, Z_TOP + 0.55, 0.15, 1);
  const flashLens = new THREE.CircleGeometry(1.25, 20);
  flashLens.translate(15.8, -9.2, Z_TOP + 1.12);
  colBody.add(mats.led_l, flashLens);

  // Conector coaxial u.FL/IPEX en +X, +Y
  addBox(colBody, mats.silkWhite, 2.6, 2.6, 0.7, 13.8, 8.2, Z_TOP + 0.35);
  const ufl = new THREE.CylinderGeometry(0.9, 0.9, 0.5, 16);
  ufl.rotateX(Math.PI / 2);
  ufl.translate(13.8, 8.2, Z_TOP + 0.9);
  colBody.add(mats.brass, ufl);
}

// 6. Cara trasera (-Z): módulo ESP32-S en el extremo contrario a la SD (+X) con su antena dorada
const colBotonRst = crearColector();
{
  const MOD_W = 20.5;
  const MOD_H = 16.0;
  const MOD_X = 9.4; // extremo +X, contrario a la SD (-X)
  addBox(colBody, mats.icBlack, MOD_W, MOD_H, 0.65, MOD_X, 0, Z_BACK - 0.325);

  const SH_W = 13.6;
  const SH_H = 14.2;
  const SH_T = 2.4;
  const SH_X = MOD_X - 2.6; // blindaje hacia el interior
  addBox(colBody, mats.aluminumCap, SH_W, SH_H, SH_T, SH_X, 0, Z_BACK - 0.65 - SH_T / 2, 0.25, 1);

  // Grabado láser shield.rgba mirando a -Z (con inversión V para Pillow -> Three.js)
  const shCap = new THREE.PlaneGeometry(SH_W - 0.8, SH_H - 0.8);
  {
    const uv = shCap.attributes.uv;
    for (let i = 0; i < uv.count; i++) uv.setY(i, 1.0 - uv.getY(i));
    uv.needsUpdate = true;
  }
  shCap.rotateX(Math.PI);
  shCap.rotateZ(Math.PI / 2);
  shCap.translate(SH_X, 0, Z_BACK - 0.65 - SH_T - 0.015);
  colBody.add(mats.shieldTex, shCap);

  // Antena dorada PCB del módulo en el borde +X del dorso (-Z)
  const antZ = Z_BACK - 0.68;
  for (const [dx, dy, x, y] of [
    [0.52, 11.6, 14.8, 0.0],
    [3.6, 0.52, 16.6, 5.5],
    [0.52, 4.8, 18.4, 3.35],
    [2.1, 0.52, 17.5, 1.2],
    [0.52, 3.6, 16.7, -0.35],
    [2.1, 0.52, 17.5, -1.9],
    [0.52, 3.8, 18.4, -3.55],
    [3.6, 0.52, 16.6, -5.2],
  ]) {
    addBox(colBody, mats.brass, dx, dy, 0.06, x, y, antZ);
  }

  // Botón RST trasero (móvil en +Z/-Z)
  addPulsadorSMD(colBody, mats, { x: -12.0, y: 0.0, z: Z_BACK, face: "bot", w: 3.2, d: 2.6, h: 1.2, r: 0.65, colBoton: colBotonRst, zBoton: 0.45 });

  // LED rojo trasero (GPIO33, led_on)
  addLedSMD(colBody, mats, { x: -12.0, y: 5.5, z: Z_BACK, size: "0603", matLens: mats.led_on, face: "bot" });
}

// SMD extra en +Z
for (const [rx, ry] of [[8.8, 1.5], [8.8, -1.5], [11.2, 2.2], [11.2, -2.2]]) {
  addResistorSMD(colBody, mats, { x: rx, y: ry, z: Z_TOP, size: "0603", face: "top" });
}
for (const [cx, cy] of [[11.2, 0.0], [8.8, 4.0], [8.8, -4.0]]) {
  addCapacitorSMD(colBody, mats, { x: cx, y: cy, z: Z_TOP, size: "0603", face: "top" });
}

// Pistas y vías en la cara trasera
for (let i = 0; i < 8; i += 2) {
  const px = PIN_X0 + i * 2.54;
  addPista(colBody, mats.pcbTrace, [[px, 11.43], [px, 8.2]], { z: Z_BACK, width: 0.24, face: "bot" });
  addPista(colBody, mats.pcbTrace, [[px, -11.43], [px, -8.2]], { z: Z_BACK, width: 0.24, face: "bot" });
  addVia(colBody, mats, { x: px, y: 7.4, zBack: Z_BACK, zFront: Z_TOP, rOuter: 0.34, rHole: 0.16 });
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
console.log(`esp32-cam: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
