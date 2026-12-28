// modelos/componentes/regulador-lm2596/modelo.mjs
// Módulo reductor de tensión DC-DC LM2596 ajustable (43.0 x 21.0 x 1.6 mm PCB azul).
// Unidades: mm, +Z arriba, origen en el centro de la base de la PCB (z = 0).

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
  addElectroliticoSMD,
  addResistorSMD,
  addCapacitorSMD,
  addLedSMD,
  cajaRedondeada,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const OUT = dirname(fileURLToPath(import.meta.url));

const W = 43.0;
const H = 21.0;
const T = 1.6;
const Z_TOP = T;

const baseMats = crearMaterialesElectronica();
const mats = {
  ...baseMats,
  darkPlastic: baseMats.icBlack,
  brass: new THREE.MeshStandardMaterial({
    name: "brass",
    color: 0xc59a45,
    roughness: 0.28,
    metalness: 0.88,
  }),
  trimBlue: new THREE.MeshStandardMaterial({
    name: "trimBlue",
    color: 0x1663b8,
    roughness: 0.44,
    metalness: 0.04,
  }),
  led_pwr: new THREE.MeshStandardMaterial({
    name: "led_pwr",
    color: 0xdc2f2f,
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

// 1. PCB azul 43 x 21 x 1.6 mm con 2 taladros M3 diagonales
const holes = [
  { x: -13.5, y: -7.5, r: 1.6, padR: 2.3, plated: true },
  { x: 13.5, y: 7.5, r: 1.6, padR: 2.3, plated: true },
];
addPlacaPCB(col, mats, { width: W, height: H, thick: T, cornerR: 1.0, holes });

// 2. Cuatro pads grandes de entrada/salida en las esquinas (con taladro metalizado)
const pads = [
  { name: "IN+", x: -19.5, y: 7.8 },
  { name: "IN-", x: -19.5, y: -7.8 },
  { name: "OUT+", x: 19.5, y: 7.8 },
  { name: "OUT-", x: 19.5, y: -7.8 },
];
for (const p of pads) {
  addPadPlano(col, mats.solderSilver, { x: p.x, y: p.y, z: Z_TOP + 0.022, w: 4.0, h: 4.0 });
  addVia(col, mats, { x: p.x, y: p.y, z: Z_TOP, rOuter: 1.5, rHole: 0.72 });
  addPadPlano(col, mats.solderSilver, { x: p.x, y: p.y, z: -0.022, w: 4.0, h: 4.0 });
}

// Serigrafía de los 4 bornes y rótulo técnico (sin solape con condensadores ni LED)
addSerigrafia(col, mats.silkWhite, "IN+", { x: -19.1, y: 4.4, z: Z_TOP + 0.04, height: 1.25, stroke: 0.17, align: "center" });
addSerigrafia(col, mats.silkWhite, "IN-", { x: -19.1, y: -4.4, z: Z_TOP + 0.04, height: 1.25, stroke: 0.17, align: "center" });
addSerigrafia(col, mats.silkWhite, "OUT+", { x: 18.7, y: 4.4, z: Z_TOP + 0.04, height: 1.15, stroke: 0.16, align: "center" });
addSerigrafia(col, mats.silkWhite, "OUT-", { x: 18.7, y: -4.4, z: Z_TOP + 0.04, height: 1.15, stroke: 0.16, align: "center" });

// Serigrafía en el dorso
addSerigrafia(col, mats.silkWhite, "LM2596S DC-DC", { x: 0, y: 2.2, z: -0.04, height: 2.2, stroke: 0.26, face: "bot", align: "center" });
addSerigrafia(col, mats.silkWhite, "IN 4-40V  OUT 1.25-37V", { x: 0, y: -2.2, z: -0.04, height: 1.45, stroke: 0.18, face: "bot", align: "center" });

// Pistas visibles arriba y abajo
addPista(col, mats.pcbTrace, [[-19.5, 7.8], [-15.2, 7.8], [-12.0, 2.0]], 1.4, Z_TOP + 0.016);
addPista(col, mats.pcbTrace, [[-19.5, -7.8], [-15.0, -7.8], [-8.0, -4.0]], 1.4, Z_TOP + 0.016);
addPista(col, mats.pcbTrace, [[19.5, 7.8], [15.5, 7.8], [11.0, 2.0]], 1.4, Z_TOP + 0.016);
addPista(col, mats.pcbTrace, [[19.5, -7.8], [14.5, -7.8], [6.0, -6.0]], 1.4, Z_TOP + 0.016);
addPista(col, mats.pcbTrace, [[-12.0, -2.0], [0.0, -2.0], [8.0, -2.0]], 1.0, -0.016);

// 3. Dos condensadores electrolíticos SMD de aluminio (entrada y salida)
addElectroliticoSMD(col, mats, { x: -11.6, y: 1.6, zTop: Z_TOP, r: 3.25, h: 10.0, rotZ: Math.PI });
addElectroliticoSMD(col, mats, { x: 11.4, y: -2.4, zTop: Z_TOP, r: 3.25, h: 10.0, rotZ: 0 });

// 4. Inductor de potencia blindado (330 -> 33 uH)
addCaja(mats.icBlack, 10.6, 10.6, 6.4, 2.4, -3.5, Z_TOP + 3.2, 0.55, 2);
addPadPlano(col, mats.solderSilver, { x: -3.1, y: -3.5, z: Z_TOP + 0.04, w: 1.5, h: 4.0 });
addPadPlano(col, mats.solderSilver, { x: 7.9, y: -3.5, z: Z_TOP + 0.04, w: 1.5, h: 4.0 });
addSerigrafia(col, mats.silkWhite, "330", { x: 2.4, y: -3.5, z: Z_TOP + 6.44, height: 3.0, stroke: 0.40, thick: 0.05, align: "center" });

// 5. Chip LM2596S-ADJ en encapsulado TO-263 (D²PAK)
const chipX = -2.2, chipY = 5.4;
// Gran pad térmico/tab trasero
addPadPlano(col, mats.solderSilver, { x: chipX, y: chipY + 1.8, z: Z_TOP + 0.028, w: 10.4, h: 8.2 });
// Cuerpo epoxi negro del TO-263
addCaja(mats.icBlack, 9.8, 7.8, 4.0, chipX, chipY + 0.5, Z_TOP + 2.0, 0.25, 1);
// Pestaña metálica superior asomando en +Y
addCaja(mats.solderSilver, 9.6, 1.8, 1.2, chipX, chipY + 4.8, Z_TOP + 0.65, 0.12, 1);
// 5 patas dobladas en -Y
for (let i = 0; i < 5; i++) {
  const lx = chipX + (i - 2) * 1.7;
  addCaja(mats.solderSilver, 0.72, 2.2, 0.42, lx, chipY - 4.1, Z_TOP + 0.28, 0.06, 1);
  addCaja(mats.solderSilver, 0.72, 0.52, 1.5, lx, chipY - 3.2, Z_TOP + 0.9, 0.06, 1);
  addPadPlano(col, mats.solderSilver, { x: lx, y: chipY - 4.6, z: Z_TOP + 0.025, w: 1.05, h: 1.8 });
}
addSerigrafia(col, mats.silkWhite, "LM2596S", { x: chipX, y: chipY + 0.6, z: Z_TOP + 4.04, height: 1.5, stroke: 0.18, align: "center" });

// Vías térmicas bajo el tab en el dorso
for (let ix = -1; ix <= 1; ix++) {
  for (let iy = -1; iy <= 1; iy++) {
    addVia(col, mats, { x: chipX + ix * 2.5, y: chipY + 1.5 + iy * 2.0, z: 0, rOuter: 0.48, rHole: 0.22, face: "bot" });
  }
}

// 6. Diodo Schottky SS34 junto al inductor
const dX = -6.2, dY = -6.0;
addCaja(mats.icBlack, 4.4, 2.6, 2.1, dX, dY, Z_TOP + 1.05, 0.18, 1);
// Banda de cátodo plateada
addCaja(mats.solderSilver, 0.55, 2.5, 2.14, dX - 1.4, dY, Z_TOP + 1.05);
// Terminaciones metálicas
for (const sx of [-1, 1]) {
  addCaja(mats.solderSilver, 0.9, 1.4, 0.6, dX + sx * 2.35, dY, Z_TOP + 0.35);
}

// 7. Potenciómetro multivuelta azul 3296W con tornillo de latón ranurado
const pX = 7.4, pY = 5.6;
addCaja(mats.trimBlue, 9.5, 4.8, 10.0, pX, pY, Z_TOP + 5.0, 0.25, 1);
// Tornillo de ajuste de latón con ranura oscura
const screw = cilindro(1.25, 1.25, 1.5, "z", 16);
screw.translate(pX + 3.0, pY, Z_TOP + 10.7);
col.add(mats.brass, screw);
addCaja(mats.icBlack, 2.1, 0.42, 0.55, pX + 3.0, pY, Z_TOP + 11.35);
// 3 pines metálicos del potenciómetro hacia la placa y soldaduras recortadas en el dorso
for (const dx of [-2.54, 0, 2.54]) {
  const pin = cilindro(0.28, 0.28, 1.8, "z", 8);
  pin.translate(pX + dx, pY, 0.7);
  col.add(mats.solderSilver, pin);
}

// 8. LED indicador de encendido + resistencias y condensadores SMD (holgados respecto a OUT+)
addLedSMD(col, mats, { x: 15.8, y: 1.6, z: Z_TOP, len: 2.0, wid: 1.25, h: 0.85, matLens: mats.led_pwr, matBody: mats.silkWhite });
addResistorSMD(col, mats, { x: 15.8, y: -0.3, z: Z_TOP, len: 1.6, wid: 0.85, h: 0.5 });
addResistorSMD(col, mats, { x: 13.4, y: 3.0, z: Z_TOP, len: 1.6, wid: 0.85, h: 0.5 });
addCapacitorSMD(col, mats, { x: -8.4, y: -2.0, z: Z_TOP, len: 2.0, wid: 1.25, h: 0.9 });
addCapacitorSMD(col, mats, { x: 11.2, y: 2.2, z: Z_TOP, len: 2.0, wid: 1.25, h: 0.9 });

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
addEmpty("tornillo_1", holes[0].x, holes[0].y, Z_TOP);
addEmpty("tornillo_2", holes[1].x, holes[1].y, Z_TOP);

const bytes = await exportarGLB(scene, join(OUT, "modelo.glb"));
console.log(`regulador-lm2596: ${(bytes / 1024).toFixed(1)} kB`);
