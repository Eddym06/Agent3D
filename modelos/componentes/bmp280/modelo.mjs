// modelos/componentes/bmp280/modelo.mjs
// Módulo sensor barométrico BMP280 (PCB morada 15,2 × 11,5 mm, LGA-8 con tapa metálica).
// Unidades: mm. +Z arriba. Origen: centro de la PCB en planta, cara inferior en Z=0.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  cajaRedondeada,
  addPlacaPCB,
  addPista,
  addVia,
  addPadPlano,
  addSerigrafia,
  addSoldadura,
  addResistorSMD,
  addCapacitorSMD,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const GLB_PATH = join(dir, "modelo.glb");

// Paleta GY-BMP280 clásica morada (10 materiales -> 10 mallas)
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({
    name: "pcbMask",
    color: 0x4b2278,
    roughness: 0.44,
    metalness: 0.08,
  }),
  pcbTrace: new THREE.MeshStandardMaterial({
    name: "pcbTrace",
    color: 0x6f39ad,
    roughness: 0.3,
    metalness: 0.22,
  }),
  pcbEdge: new THREE.MeshStandardMaterial({
    name: "pcbEdge",
    color: 0x9b8f64,
    roughness: 0.78,
    metalness: 0.02,
  }),
  silkWhite: new THREE.MeshStandardMaterial({
    name: "silkWhite",
    color: 0xe6e8eb,
    roughness: 0.58,
    metalness: 0.02,
  }),
  solderSilver: new THREE.MeshStandardMaterial({
    name: "solderSilver",
    color: 0xd0d4da,
    roughness: 0.2,
    metalness: 0.92,
  }),
  aluminumCap: new THREE.MeshStandardMaterial({
    name: "aluminumCap",
    color: 0xc8cdd4,
    roughness: 0.22,
    metalness: 0.9,
  }),
  icBlack: new THREE.MeshStandardMaterial({
    name: "icBlack",
    color: 0x22262d,
    roughness: 0.44,
    metalness: 0.08,
  }),
  darkPlastic: new THREE.MeshStandardMaterial({
    name: "darkPlastic",
    color: 0x171a1f,
    roughness: 0.68,
    metalness: 0.03,
  }),
  smdCapTan: new THREE.MeshStandardMaterial({
    name: "smdCapTan",
    color: 0xb8864d,
    roughness: 0.36,
    metalness: 0.08,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x101317,
    roughness: 0.88,
    metalness: 0.1,
  }),
};

const PCB_W = 15.2;
const PCB_H = 11.5;
const PCB_T = 1.6;
const Z_TOP = PCB_T;
const PIN_TIP_Z = -8.5;

const HOLES = [{ x: -4.8, y: 2.8, r: 1.5, padR: 2.05 }];

const PIN_Y = -3.8;
const PIN_XS = [-6.35, -3.81, -1.27, 1.27, 3.81, 6.35];
const PIN_NAMES = ["VCC", "GND", "SCL", "SDA", "CSB", "SDO"];

const col = crearColector();

// 1. PCB morada FR-4 con 1 agujero de montaje Ø3.0 mm
addPlacaPCB(col, mats, {
  width: PCB_W,
  height: PCB_H,
  thick: PCB_T,
  zBack: 0,
  cornerR: 1.0,
  holes: HOLES,
});

// 2. Tira de 6 pines rectos macho saliendo hacia -Z
for (const px of PIN_XS) {
  for (const [zP, face] of [[0, "bot"], [Z_TOP, "top"]]) {
    const pad = new THREE.CylinderGeometry(0.95, 0.95, 0.04, 14);
    pad.rotateX(Math.PI / 2);
    pad.translate(px, PIN_Y, zP + (face === "bot" ? -0.02 : 0.02));
    col.add(mats.solderSilver, pad);
  }
  const blk = cajaRedondeada(2.46, 2.5, 2.5, 0.22, 1);
  blk.translate(px, PIN_Y, -1.25);
  col.add(mats.darkPlastic, blk);

  const tipLen = 0.42;
  const shaftTop = 0.58;
  const shaftBot = PIN_TIP_Z + tipLen;
  const shaftH = shaftTop - shaftBot;
  const shaft = new THREE.BoxGeometry(0.64, 0.64, shaftH);
  shaft.translate(px, PIN_Y, shaftBot + shaftH / 2);
  col.add(mats.solderSilver, shaft);

  const tip = new THREE.ConeGeometry(0.4, tipLen, 4);
  tip.rotateY(Math.PI / 4);
  tip.rotateX(-Math.PI / 2);
  const tipNI = tip.toNonIndexed();
  tipNI.computeVertexNormals();
  tipNI.translate(px, PIN_Y, PIN_TIP_Z + tipLen / 2);
  col.add(mats.solderSilver, tipNI);

  addSoldadura(col, mats.solderSilver, {
    x: px,
    y: PIN_Y,
    z: Z_TOP,
    rBase: 0.85,
    rTop: 0.34,
    height: 0.65,
    face: "top",
    segs: 12,
  });
}

// 3. Sensor BMP280 (encapsulado metálico LGA-8: 2.5 × 2.0 × 0.95 mm)
const SX = 2.6;
const SY = 2.1;
// Sustrato inferior oscuro + pads LGA visibles en los lados
const sub = new THREE.BoxGeometry(2.6, 2.1, 0.22);
sub.translate(SX, SY, Z_TOP + 0.11);
col.add(mats.icBlack, sub);
for (const pyOff of [-0.65, -0.22, 0.22, 0.65]) {
  for (const sxOff of [-1.25, 1.25]) {
    addPadPlano(col, mats.solderSilver, { x: SX + sxOff, y: SY + pyOff, z: Z_TOP, w: 0.45, h: 0.26, face: "top" });
  }
}
// Tapa metálica superior de aluminio/níquel con ligero bisel
const lid = cajaRedondeada(2.5, 2.0, 0.78, 0.08, 1);
lid.translate(SX, SY, Z_TOP + 0.22 + 0.39);
col.add(mats.aluminumCap, lid);

// Característico orificio barométrico circular oscuro en una esquina de la tapa
const port = new THREE.CylinderGeometry(0.22, 0.22, 0.12, 16);
port.rotateX(Math.PI / 2);
port.translate(SX + 0.68, SY - 0.45, Z_TOP + 0.99);
col.add(mats.cavityDark, port);

// Aro biselado sutil alrededor del puerto barométrico
const portRim = new THREE.TorusGeometry(0.24, 0.04, 6, 16);
portRim.translate(SX + 0.68, SY - 0.45, Z_TOP + 1.02);
col.add(mats.solderSilver, portRim);

// Punto indicador de pin 1 junto al sensor LGA-8
const pin1Dot = new THREE.CircleGeometry(0.18, 12);
pin1Dot.translate(SX - 1.68, SY - 0.95, Z_TOP + 0.036);
col.add(mats.silkWhite, pin1Dot);

// 4. Resistencias pull-up (2× 10k 0603) y condensadores de desacoplo (2× 100nF 0603)
addResistorSMD(col, mats, { x: -0.7, y: 3.1, z: Z_TOP, len: 1.6, wid: 0.85, h: 0.45, rotZ: Math.PI / 2 });
addResistorSMD(col, mats, { x: -0.7, y: 1.0, z: Z_TOP, len: 1.6, wid: 0.85, h: 0.45, rotZ: Math.PI / 2 });
addCapacitorSMD(col, mats, { x: 5.7, y: 3.1, z: Z_TOP, len: 1.6, wid: 0.85, h: 0.65, rotZ: 0 });
addCapacitorSMD(col, mats, { x: 5.7, y: 1.1, z: Z_TOP, len: 1.6, wid: 0.85, h: 0.65, rotZ: 0 });

// 5. Pistas y vías decorativas
for (let i = 0; i < PIN_XS.length; i++) {
  const px = PIN_XS[i];
  addPista(col, mats.pcbTrace, [[px, PIN_Y + 0.8], [px, -1.2], [SX + (i - 2.5) * 0.4, SY - 1.1]], { width: 0.26, z: Z_TOP, face: "top" });
  addPista(col, mats.pcbTrace, [[px, PIN_Y + 0.8], [px, -0.5], [px * 0.45, 2.2]], { width: 0.25, z: 0, face: "bot" });
}
for (const [vx, vy] of [[-1.6, 4.6], [6.5, 4.6], [6.4, -0.8], [-6.2, -0.8]]) {
  addVia(col, mats, { x: vx, y: vy, zBack: 0, zFront: Z_TOP });
}

// 6. Serigrafía frontal de pines (compacta) + título
for (let i = 0; i < PIN_NAMES.length; i++) {
  addSerigrafia(col, mats.silkWhite, PIN_NAMES[i], {
    x: PIN_XS[i],
    y: PIN_Y + 1.9,
    z: Z_TOP,
    height: 0.56,
    stroke: 0.085,
    align: "center",
    face: "top",
  });
}
addSerigrafia(col, mats.silkWhite, "BMP280", {
  x: 2.5,
  y: 4.55,
  z: Z_TOP,
  height: 0.82,
  stroke: 0.11,
  align: "center",
});

// Serigrafía dorsal legible
addSerigrafia(col, mats.silkWhite, "BMP280", { x: 1.4, y: 2.8, z: 0, height: 1.15, stroke: 0.14, align: "center", face: "bot" });
addSerigrafia(col, mats.silkWhite, "3.3V I2C 0X76", { x: 0.8, y: 0.6, z: 0, height: 0.72, stroke: 0.1, align: "center", face: "bot" });

// Escena final
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

for (let i = 0; i < PIN_NAMES.length; i++) {
  const n = new THREE.Object3D();
  n.name = "pin_" + PIN_NAMES[i];
  n.position.set(PIN_XS[i], PIN_Y, PIN_TIP_Z);
  scene.add(n);
}
const m = new THREE.Object3D();
m.name = "tornillo_1";
m.position.set(HOLES[0].x, HOLES[0].y, Z_TOP);
scene.add(m);

const bytes = await exportarGLB(scene, GLB_PATH);
console.log(`bmp280: ${(bytes / 1024).toFixed(1)} kB`);
