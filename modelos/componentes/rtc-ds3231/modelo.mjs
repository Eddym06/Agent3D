// modelos/componentes/rtc-ds3231/modelo.mjs
// Módulo RTC DS3231 (ZS-042) 38.0 x 22.0 x 1.6 mm PCB azul, con EEPROM AT24C32,
// tira acodada de 6 pines (32K, SQW, SCL, SDA, VCC, GND) en -X y portapila CR2032 en -Z.
// Unidades: mm, +Z arriba, origen en el centro inferior de la PCB (z = 0).

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPlacaPCB,
  addPista,
  addVia,
  addSerigrafia,
  addSoldadura,
  addSOIC,
  addResistorSMD,
  addCapacitorSMD,
  addLedSMD,
  cajaRedondeada,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const OUT = dirname(fileURLToPath(import.meta.url));

const W = 38.0;
const H = 22.0;
const T = 1.6;
const Z_TOP = T;

const baseMats = crearMaterialesElectronica();
const mats = {
  ...baseMats,
  darkPlastic: baseMats.icBlack,
  led_pwr: new THREE.MeshStandardMaterial({
    name: "led_pwr",
    color: 0xe03030,
    emissive: 0x260505,
    emissiveIntensity: 0.4,
    roughness: 0.25,
    metalness: 0.05,
  }),
};

const col = crearColector();

function addCaja(mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// 1. PCB azul 38 x 22 x 1.6 mm con 2 taladros M3 en el extremo +X
const holes = [
  { x: 15.5, y: 8.2, r: 1.5, padR: 2.1, plated: true },
  { x: 15.5, y: -8.2, r: 1.5, padR: 2.1, plated: true },
];
addPlacaPCB(col, mats, { width: W, height: H, thick: T, cornerR: 1.0, holes });

// 2. Tira acodada de 6 pines en -X (32K, SQW, SCL, SDA, VCC, GND de +Y a -Y) a ras de la PCB
const hdrX = -16.6;
const pinDefs = [
  { name: "32K", y: 6.35 },
  { name: "SQW", y: 3.81 },
  { name: "SCL", y: 1.27 },
  { name: "SDA", y: -1.27 },
  { name: "VCC", y: -3.81 },
  { name: "GND", y: -6.35 },
];
const pinZ = 2.87;
for (const p of pinDefs) {
  addCaja(mats.icBlack, 2.54, 2.48, 2.54, hdrX - 0.15, p.y, pinZ, 0.14, 1);
  addCaja(mats.solderSilver, 0.64, 0.64, pinZ + 0.5, hdrX, p.y, (pinZ - 0.3) / 2);
  addSoldadura(col, mats.solderSilver, { x: hdrX, y: p.y, z: 0.0, face: "bot", r: 0.72, h: 0.55 });
  const hLen = Math.abs(-25.5 - hdrX);
  addCaja(mats.solderSilver, hLen, 0.64, 0.64, hdrX - hLen / 2, p.y, pinZ);
  addSerigrafia(col, mats.silkWhite, p.name, {
    x: hdrX + 2.0,
    y: p.y,
    z: Z_TOP + 0.04,
    height: 0.92,
    stroke: 0.12,
    align: "left",
  });
}

// 4 pads pasantes sin poblar en el borde +X (SCL, SDA, VCC, GND en cascada)
for (const y of [3.81, 1.27, -1.27, -3.81]) {
  addVia(col, mats, { x: 16.4, y, z: Z_TOP, rOuter: 0.95, rHole: 0.48 });
  addVia(col, mats, { x: 16.4, y, z: 0.0, rOuter: 0.95, rHole: 0.48, face: "bot" });
}

// 3. Chip principal DS3231SN (SOIC-16W) en el centro-izquierda
const rtcX = -3.8, rtcY = 0.0;
addSOIC(col, mats, {
  x: rtcX,
  y: rtcY,
  z: Z_TOP,
  face: "top",
  pins: 16,
  bodyL: 10.3,
  bodyW: 7.5,
  bodyH: 2.3,
  pitch: 1.27,
  rotZ: 0,
});
addSerigrafia(col, mats.silkWhite, "DS3231", {
  x: rtcX,
  y: rtcY,
  z: Z_TOP + 2.52,
  height: 1.45,
  stroke: 0.18,
  align: "center",
});

// 4. Chip EEPROM AT24C32 (SOIC-8) junto al DS3231 hacia +X
const eeX = 7.4, eeY = 1.6;
addSOIC(col, mats, {
  x: eeX,
  y: eeY,
  z: Z_TOP,
  face: "top",
  pins: 8,
  bodyL: 4.9,
  bodyW: 3.9,
  bodyH: 1.45,
  pitch: 1.27,
  rotZ: Math.PI / 2,
});
addSerigrafia(col, mats.silkWhite, "24C32", {
  x: eeX,
  y: eeY,
  z: Z_TOP + 1.66,
  height: 0.78,
  stroke: 0.11,
  align: "center",
});

// Punto pin 1 junto al AT24C32
addVia(col, mats, { x: eeX - 2.6, y: eeY + 1.8, z: Z_TOP, rOuter: 0.35, rHole: 0.08 });

// 5. LED rojo indicador de encendido + resistencias, diodo de carga y MLCC SMD
addLedSMD(col, mats, { x: 11.4, y: -5.4, z: Z_TOP, len: 1.8, wid: 1.15, h: 0.75, matLens: mats.led_pwr, matBody: mats.silkWhite });
addResistorSMD(col, mats, { x: 11.4, y: -3.2, z: Z_TOP, len: 1.5, wid: 0.8, h: 0.45 });
addResistorSMD(col, mats, { x: 7.4, y: -3.8, z: Z_TOP, len: 1.5, wid: 0.8, h: 0.45 });
addResistorSMD(col, mats, { x: 7.4, y: -5.6, z: Z_TOP, len: 1.5, wid: 0.8, h: 0.45 });
addCapacitorSMD(col, mats, { x: 1.6, y: 7.2, z: Z_TOP, len: 1.9, wid: 1.2, h: 0.85 });
addCapacitorSMD(col, mats, { x: -3.8, y: 7.2, z: Z_TOP, len: 1.9, wid: 1.2, h: 0.85 });
addCapacitorSMD(col, mats, { x: -3.8, y: -7.2, z: Z_TOP, len: 1.9, wid: 1.2, h: 0.85 });
// Diodo pequeño de circuito de carga (junto al borde +Y)
addCaja(mats.icBlack, 2.6, 1.4, 1.1, 11.2, 5.2, Z_TOP + 0.55, 0.1, 1);
addCaja(mats.solderSilver, 0.4, 1.42, 1.12, 10.4, 5.2, Z_TOP + 0.55);

// Rótulo ZS-042 arriba (holgado respecto al condensador SMD)
addSerigrafia(col, mats.silkWhite, "ZS-042", { x: 8.4, y: 8.8, z: Z_TOP + 0.04, height: 1.25, stroke: 0.16, align: "center" });

// Pistas visibles arriba
addPista(col, mats.pcbTrace, [[-16.6, 1.27], [-11.5, 1.27], [-8.8, 1.27]], 0.45, Z_TOP + 0.016);
addPista(col, mats.pcbTrace, [[-16.6, -1.27], [-11.5, -1.27], [-8.8, -1.27]], 0.45, Z_TOP + 0.016);
addPista(col, mats.pcbTrace, [[1.2, 1.6], [5.0, 1.6]], 0.45, Z_TOP + 0.016);

// 6. Cara inferior (-Z): portapila negro CR2032 + pila de botón plateada Ø20x3.2 mm + clip metálico
const batX = 1.6, batY = 0.0;
const batBase = cilindro(11.0, 11.0, 1.2, "z", 32);
batBase.translate(batX, batY, -0.6);
col.add(mats.icBlack, batBase);

const rimShape = new THREE.Shape();
rimShape.absarc(0, 0, 11.2, 0, Math.PI * 2, false);
const rimHole = new THREE.Path();
rimHole.absarc(0, 0, 10.1, 0, Math.PI * 2, true);
rimShape.holes.push(rimHole);
const rimGeo = new THREE.ExtrudeGeometry(rimShape, { depth: 3.4, bevelEnabled: false, curveSegments: 44 });
rimGeo.translate(batX, batY, -4.6);
col.add(mats.icBlack, rimGeo);

// Pila de botón CR2032 plateada (Ø 20.0 x 3.2 mm)
const cell = cilindro(9.95, 9.95, 3.2, "z", 44);
cell.translate(batX, batY, -2.85);
col.add(mats.aluminumCap, cell);

// Clip metálico elástico que abraza el centro de la pila
addCaja(mats.solderSilver, 22.8, 3.6, 0.55, batX, batY, -4.85, 0.12, 1);
for (const sx of [-1, 1]) {
  addCaja(mats.solderSilver, 0.65, 3.6, 4.9, batX + sx * 11.4, batY, -2.4, 0.1, 1);
}
// Grabado CR2032 3V en la pila (visible desde -Z)
addSerigrafia(col, mats.icBlack, "CR2032", { x: batX, y: 3.4, z: -4.48, height: 1.85, stroke: 0.22, face: "bot", align: "center" });
addSerigrafia(col, mats.icBlack, "+ 3V", { x: batX, y: -3.6, z: -4.48, height: 1.65, stroke: 0.20, face: "bot", align: "center" });

// Escena y nodos
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

function addEmpty(name, x, y, z) {
  const n = new THREE.Object3D();
  n.name = name;
  n.position.set(x, y, z);
  scene.add(n);
}

for (const p of pinDefs) {
  addEmpty("pin_" + p.name, -25.5, p.y, pinZ);
}
addEmpty("tornillo_1", holes[0].x, holes[0].y, Z_TOP);
addEmpty("tornillo_2", holes[1].x, holes[1].y, Z_TOP);

const bytes = await exportarGLB(scene, join(OUT, "modelo.glb"));
console.log(`rtc-ds3231: ${(bytes / 1024).toFixed(1)} kB`);
