// modelos/componentes/tm1637/modelo.mjs
// Módulo de 4 dígitos de 7 segmentos con controlador TM1637 (42.0 x 24.0 x 1.6 mm PCB azul).
// Display 0.36" hacia +Z, tira acodada de 4 pines (GND, VCC, DIO, CLK) saliendo por -X.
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
  addSerigrafia,
  addSoldadura,
  addTiraPinesAcodada,
  addSOIC,
  addResistorSMD,
  addCapacitorSMD,
  cajaRedondeada,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const OUT = dirname(fileURLToPath(import.meta.url));

const W = 42.0;
const H = 24.0;
const T = 1.6;
const Z_TOP = T;

const baseMats = crearMaterialesElectronica();
const mats = {
  ...baseMats,
  darkPlastic: baseMats.icBlack,
  displayFace: new THREE.MeshStandardMaterial({
    name: "displayFace",
    color: 0x22252a,
    roughness: 0.42,
    metalness: 0.05,
  }),
  pantalla: new THREE.MeshStandardMaterial({
    name: "pantalla",
    color: 0xe62929,
    emissive: 0x3b0505,
    emissiveIntensity: 0.5,
    roughness: 0.25,
    metalness: 0.04,
  }),
};

const col = crearColector();

function addCaja(mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// 1. PCB azul 42 x 24 x 1.6 mm con 4 taladros M2 en las esquinas
const holes = [
  { x: -18.5, y: 9.0, r: 1.1, padR: 1.7, plated: true },
  { x: 18.5, y: 9.0, r: 1.1, padR: 1.7, plated: true },
  { x: -18.5, y: -9.0, r: 1.1, padR: 1.7, plated: true },
  { x: 18.5, y: -9.0, r: 1.1, padR: 1.7, plated: true },
];
addPlacaPCB(col, mats, { width: W, height: H, thick: T, cornerR: 1.2, holes });

// 2. Display de 4 dígitos de 7 segmentos 0.36" (30.0 x 14.0 x 7.2 mm, desplazado a x = +2.6)
const dX = 2.6, dY = 0, dW = 30.0, dH = 14.0, dZ = 7.2;
// Carcasa blanca lateral clásica del display LED
addCaja(mats.silkWhite, dW, dH, dZ, dX, dY, Z_TOP + dZ / 2, 0.25, 1);
// Carátula frontal oscura
addCaja(mats.displayFace, dW - 0.5, dH - 0.5, 0.25, dX, dY, Z_TOP + dZ - 0.08);

// Segmentos de los 4 dígitos "88:88" con inclinación clásica (~8°)
const segZ = Z_TOP + dZ + 0.07;
const digitXs = [dX - 10.6, dX - 4.2, dX + 4.2, dX + 10.6];
function addSegH(cx, cy, len = 3.2, thick = 0.72) {
  const g = new THREE.BoxGeometry(len, thick, 0.08);
  g.translate(cx, cy, segZ);
  col.add(mats.pantalla, g);
}
function addSegV(cx, cy, len = 3.1, thick = 0.72) {
  const g = new THREE.BoxGeometry(thick, len, 0.08);
  g.translate(cx, cy, segZ);
  col.add(mats.pantalla, g);
}
for (const dx of digitXs) {
  addSegH(dx, 3.8);   // a
  addSegH(dx, 0.0);   // g
  addSegH(dx, -3.8);  // d
  addSegV(dx - 1.75, 1.9);   // f
  addSegV(dx + 1.75, 1.9);   // b
  addSegV(dx - 1.75, -1.9);  // e
  addSegV(dx + 1.75, -1.9);  // c
}
// Dos puntos centrales (:) de reloj
for (const cy of [1.65, -1.65]) {
  const dot = cilindro(0.55, 0.55, 0.09, "z", 12);
  dot.translate(dX, cy, segZ);
  col.add(mats.pantalla, dot);
}

// 3. Tira acodada de 4 pines en -X (GND, VCC, DIO, CLK de +Y a -Y) apoyada a ras de la PCB
const hdrX = -18.6;
const pinYList = [3.81, 1.27, -1.27, -3.81];
const pinZ = 2.87;
// Bloque plástico negro (4 módulos con bisel, base en z = 1.6)
for (const py of pinYList) {
  addCaja(mats.icBlack, 2.54, 2.48, 2.54, hdrX - 0.15, py, pinZ, 0.14, 1);
  // Tramo vertical del pin desde el dorso (z = -0.3) hasta pinZ
  addCaja(mats.solderSilver, 0.64, 0.64, pinZ + 0.5, hdrX, py, (pinZ - 0.3) / 2);
  // Soldadura cóncava en la cara inferior
  addSoldadura(col, mats.solderSilver, { x: hdrX, y: py, z: 0.0, face: "bot", r: 0.78, h: 0.62 });
  // Tramo horizontal saliendo hacia -X hasta la punta exacta x = -26.5
  const hLen = Math.abs(-26.5 - hdrX);
  addCaja(mats.solderSilver, hLen, 0.64, 0.64, hdrX - hLen / 2, py, pinZ);
}

// Serigrafía de pines arriba junto al borde -X (holgada respecto a tira y display)
const pinNames = [
  { name: "GND", y: 3.81 },
  { name: "VCC", y: 1.27 },
  { name: "DIO", y: -1.27 },
  { name: "CLK", y: -3.81 },
];
for (const p of pinNames) {
  addSerigrafia(col, mats.silkWhite, p.name, {
    x: -16.4,
    y: p.y,
    z: Z_TOP + 0.04,
    height: 0.88,
    stroke: 0.12,
    align: "left",
  });
}

// 4. Cara trasera (-Z): chip controlador TM1637 (SOP-20)
addSOIC(col, mats, {
  x: dX,
  y: 0,
  z: 0.0,
  face: "bot",
  pins: 20,
  bodyL: 12.6,
  bodyW: 7.4,
  bodyH: 2.2,
  pitch: 1.27,
  rotZ: 0,
});
addSerigrafia(col, mats.silkWhite, "TM1637", {
  x: dX,
  y: 0,
  z: -2.42,
  height: 1.6,
  stroke: 0.2,
  face: "bot",
  align: "center",
});

// 12 soldaduras pasantes del display (2 filas de 6)
for (const sy of [-5.08, 5.08]) {
  for (let i = 0; i < 6; i++) {
    const sx = dX - 6.35 + i * 2.54;
    addSoldadura(col, mats.solderSilver, { x: sx, y: sy, z: 0.0, face: "bot", r: 0.72, h: 0.6 });
  }
}

// 4 SMD en la cara trasera (2 resistencias pull-up + 2 condensadores de desacoplo)
addResistorSMD(col, mats, { x: -11.5, y: 1.8, z: 0.0, face: "bot", len: 1.6, wid: 0.85, h: 0.5 });
addResistorSMD(col, mats, { x: -11.5, y: -1.8, z: 0.0, face: "bot", len: 1.6, wid: 0.85, h: 0.5 });
addCapacitorSMD(col, mats, { x: -8.6, y: 2.2, z: 0.0, face: "bot", len: 1.9, wid: 1.2, h: 0.85 });
addCapacitorSMD(col, mats, { x: -8.6, y: -2.2, z: 0.0, face: "bot", len: 1.9, wid: 1.2, h: 0.85 });

// Pistas visibles en la cara trasera
addPista(col, mats.pcbTrace, [[hdrX, 3.81], [-12.0, 3.81], [-6.0, 3.81]], 0.5, -0.016);
addPista(col, mats.pcbTrace, [[hdrX, 1.27], [-12.0, 1.27], [-6.0, 1.27]], 0.5, -0.016);
addPista(col, mats.pcbTrace, [[hdrX, -1.27], [-12.0, -1.27], [-6.0, -1.27]], 0.5, -0.016);
addPista(col, mats.pcbTrace, [[hdrX, -3.81], [-12.0, -3.81], [-6.0, -3.81]], 0.5, -0.016);

// Escena y nodos
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

function addEmpty(name, x, y, z) {
  const n = new THREE.Object3D();
  n.name = name;
  n.position.set(x, y, z);
  scene.add(n);
}

for (const p of pinNames) {
  addEmpty("pin_" + p.name, -26.5, p.y, 2.87);
}
for (let i = 0; i < holes.length; i++) {
  addEmpty(`tornillo_${i + 1}`, holes[i].x, holes[i].y, Z_TOP);
}

const bytes = await exportarGLB(scene, join(OUT, "modelo.glb"));
console.log(`tm1637: ${(bytes / 1024).toFixed(1)} kB`);
