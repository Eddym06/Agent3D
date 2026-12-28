// modelos/componentes/cargador-tp4056/modelo.mjs
// Módulo cargador de ion-litio/LiPo TP4056 con protección DW01A + FS8205A y conector Micro-USB.
// Placa 26.0 x 17.0 x 1.6 mm. Unidades: mm, +Z arriba, origen en el centro inferior (z = 0).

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
  addPadPlano,
  addSerigrafia,
  addMicroUSB,
  addSOIC,
  addResistorSMD,
  addCapacitorSMD,
  addLedSMD,
  cajaRedondeada,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const OUT = dirname(fileURLToPath(import.meta.url));

const W = 26.0;
const H = 17.0;
const T = 1.6;
const Z_TOP = T;

const baseMats = crearMaterialesElectronica();
const mats = {
  ...baseMats,
  darkPlastic: baseMats.icBlack,
  led_chrg: new THREE.MeshStandardMaterial({
    name: "led_chrg",
    color: 0xe03030,
    emissive: 0x260505,
    emissiveIntensity: 0.4,
    roughness: 0.25,
    metalness: 0.05,
  }),
  led_stdby: new THREE.MeshStandardMaterial({
    name: "led_stdby",
    color: 0x2578f0,
    emissive: 0x051530,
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

// 1. PCB azul 26 x 17 x 1.6 mm
addPlacaPCB(col, mats, { width: W, height: H, thick: T, cornerR: 0.8, holes: [] });

// 2. Micro-USB en el borde -X (sobresaliendo levemente para enchufar el cable)
addMicroUSB(col, mats, {
  x: -W / 2 + 1.6,
  y: 0,
  z: Z_TOP,
  rotZ: -Math.PI / 2,
  w: 7.5,
  d: 5.0,
  h: 2.5,
});

// 3. Seis pads pasantes: IN+/IN- en -X, OUT+/B+/B-/OUT- en +X
const pads = [
  { name: "IN+", x: -11.2, y: 6.2 },
  { name: "IN-", x: -11.2, y: -6.2 },
  { name: "OUT+", x: 11.2, y: 6.4 },
  { name: "B+", x: 11.2, y: 2.6 },
  { name: "B-", x: 11.2, y: -2.6 },
  { name: "OUT-", x: 11.2, y: -6.4 },
];
for (const p of pads) {
  addPadPlano(col, mats.solderSilver, { x: p.x, y: p.y, z: Z_TOP + 0.022, w: 2.4, h: 2.4 });
  addVia(col, mats, { x: p.x, y: p.y, z: Z_TOP, rOuter: 1.05, rHole: 0.52 });
  addPadPlano(col, mats.solderSilver, { x: p.x, y: p.y, z: -0.022, w: 2.4, h: 2.4 });
}

// Serigrafía de los pines (clara y sin solapes con chips ni SMD)
addSerigrafia(col, mats.silkWhite, "+", { x: -8.6, y: 6.2, z: Z_TOP + 0.04, height: 1.3, stroke: 0.18, align: "center" });
addSerigrafia(col, mats.silkWhite, "-", { x: -8.6, y: -6.2, z: Z_TOP + 0.04, height: 1.3, stroke: 0.18, align: "center" });
addSerigrafia(col, mats.silkWhite, "OUT+", { x: 9.4, y: 6.4, z: Z_TOP + 0.04, height: 0.95, stroke: 0.13, align: "right" });
addSerigrafia(col, mats.silkWhite, "B+", { x: 9.4, y: 2.6, z: Z_TOP + 0.04, height: 1.0, stroke: 0.14, align: "right" });
addSerigrafia(col, mats.silkWhite, "B-", { x: 9.4, y: -2.6, z: Z_TOP + 0.04, height: 1.0, stroke: 0.14, align: "right" });
addSerigrafia(col, mats.silkWhite, "OUT-", { x: 9.4, y: -6.4, z: Z_TOP + 0.04, height: 0.95, stroke: 0.13, align: "right" });

// Serigrafía trasera
addSerigrafia(col, mats.silkWhite, "TP4056", { x: 0, y: 1.8, z: -0.04, height: 2.0, stroke: 0.24, face: "bot", align: "center" });
addSerigrafia(col, mats.silkWhite, "5V 1A  4.2V", { x: 0, y: -2.2, z: -0.04, height: 1.25, stroke: 0.16, face: "bot", align: "center" });

// Pistas visibles
addPista(col, mats.pcbTrace, [[-11.2, 6.2], [-7.0, 6.2], [-2.5, 3.0]], 0.7, Z_TOP + 0.016);
addPista(col, mats.pcbTrace, [[-11.2, -6.2], [-7.0, -6.2], [-2.5, -3.0]], 0.7, Z_TOP + 0.016);
addPista(col, mats.pcbTrace, [[11.2, 6.4], [11.2, 2.6]], 0.9, Z_TOP + 0.016);
addPista(col, mats.pcbTrace, [[11.2, -2.6], [6.5, -2.6], [4.2, -2.6]], 0.7, Z_TOP + 0.016);
addPista(col, mats.pcbTrace, [[11.2, -6.4], [5.8, -6.4], [4.2, -4.5]], 0.7, Z_TOP + 0.016);
addPista(col, mats.pcbTrace, [[-11.2, -6.2], [-2.0, -6.2], [11.2, -6.4]], 0.65, -0.016);

// 4. Chip principal TP4056 (SOP-8 / ESOP-8)
addSOIC(col, mats, { x: -2.2, y: 0.4, z: Z_TOP, face: "top", pins: 8, bodyL: 4.9, bodyW: 3.9, bodyH: 1.45, pitch: 1.27, rotZ: Math.PI / 2 });
addSerigrafia(col, mats.silkWhite, "4056", { x: -2.2, y: 0.4, z: Z_TOP + 1.65, height: 1.0, stroke: 0.14, align: "center" });

// 5. Chip de protección DW01A (SOT-23-6 compacto)
const dwX = 4.2, dwY = 2.6;
addCaja(mats.icBlack, 2.9, 1.6, 1.1, dwX, dwY, Z_TOP + 0.55, 0.10, 1);
for (let i = -1; i <= 1; i++) {
  for (const sy of [-1, 1]) {
    addCaja(mats.solderSilver, 0.42, 0.75, 0.25, dwX + i * 0.95, dwY + sy * 1.15, Z_TOP + 0.16);
    addPadPlano(col, mats.solderSilver, { x: dwX + i * 0.95, y: dwY + sy * 1.35, z: Z_TOP + 0.022, w: 0.6, h: 0.85 });
  }
}

// 6. MOSFET doble FS8205A (TSSOP-8, desplazado a x=3.2 para dar margen a B-)
const mosX = 3.2, mosY = -2.8;
addSOIC(col, mats, { x: mosX, y: mosY, z: Z_TOP, face: "top", pins: 8, bodyL: 4.4, bodyW: 3.0, bodyH: 1.0, pitch: 0.65, rotZ: Math.PI / 2 });
addSerigrafia(col, mats.silkWhite, "8205", { x: mosX, y: mosY, z: Z_TOP + 1.65, height: 0.82, stroke: 0.12, align: "center" });

// 7. Dos LED de estado junto al borde USB: led_chrg (rojo) y led_stdby (azul)
addLedSMD(col, mats, { x: -6.2, y: 4.8, z: Z_TOP, len: 1.8, wid: 1.15, h: 0.75, matLens: mats.led_chrg, matBody: mats.silkWhite });
addLedSMD(col, mats, { x: -6.2, y: -4.8, z: Z_TOP, len: 1.8, wid: 1.15, h: 0.75, matLens: mats.led_stdby, matBody: mats.silkWhite });

// 8. Resistencias y condensadores SMD (incl. Rprog = 1.2 kΩ, sin solape con OUT+)
addResistorSMD(col, mats, { x: -6.2, y: 2.8, z: Z_TOP, len: 1.5, wid: 0.8, h: 0.45 });
addResistorSMD(col, mats, { x: -6.2, y: -2.8, z: Z_TOP, len: 1.5, wid: 0.8, h: 0.45 });
addResistorSMD(col, mats, { x: -2.2, y: -4.4, z: Z_TOP, len: 1.5, wid: 0.8, h: 0.45 }); // Rprog
addResistorSMD(col, mats, { x: 1.0, y: 5.2, z: Z_TOP, len: 1.5, wid: 0.8, h: 0.45 });
addResistorSMD(col, mats, { x: 3.2, y: 5.0, z: Z_TOP, len: 1.5, wid: 0.8, h: 0.45 });
addCapacitorSMD(col, mats, { x: -2.2, y: 5.2, z: Z_TOP, len: 1.9, wid: 1.2, h: 0.85 });
addCapacitorSMD(col, mats, { x: -0.2, y: -4.6, z: Z_TOP, len: 1.9, wid: 1.2, h: 0.85 });
addCapacitorSMD(col, mats, { x: 1.4, y: 1.2, z: Z_TOP, len: 1.5, wid: 0.85, h: 0.65 });

// Escena y nodos
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

function addEmpty(name, x, y, z) {
  const n = new THREE.Object3D();
  n.name = name;
  n.position.set(x, y, z);
  scene.add(n);
}

for (const p of pads) {
  addEmpty("pin_" + p.name, p.x, p.y, 1.65);
}

const bytes = await exportarGLB(scene, join(OUT, "modelo.glb"));
console.log(`cargador-tp4056: ${(bytes / 1024).toFixed(1)} kB`);
