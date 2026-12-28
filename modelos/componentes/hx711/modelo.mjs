// modelos/componentes/hx711/modelo.mjs
// Módulo amplificador y ADC de 24 bits HX711 (PCB verde 34 × 21 mm).
// Unidades: mm. +Z arriba. Origen: centro de la PCB en planta, cara inferior en Z=0.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  addPlacaPCB,
  addPista,
  addVia,
  addPadPlano,
  addSerigrafia,
  addSoldadura,
  addSOIC,
  addResistorSMD,
  addCapacitorSMD,
  addTransistorSOT23,
  cajaRedondeada,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const GLB_PATH = join(dir, "modelo.glb");

// Paleta PCB verde clásica HX711 (9 materiales -> 9 mallas)
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({
    name: "pcbMask",
    color: 0x1d6b38,
    roughness: 0.44,
    metalness: 0.08,
  }),
  pcbTrace: new THREE.MeshStandardMaterial({
    name: "pcbTrace",
    color: 0x2b8c4c,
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
  icBlack: new THREE.MeshStandardMaterial({
    name: "icBlack",
    color: 0x23272e,
    roughness: 0.42,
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

const PCB_W = 34.0;
const PCB_H = 21.0;
const PCB_T = 1.6;
const Z_TOP = PCB_T;
const PIN_TIP_Z = -8.5;

const HOLES = [
  { x: 14.8, y: 8.2, r: 1.1, padR: 1.8 },
  { x: 14.8, y: -8.2, r: 1.1, padR: 1.8 },
];

const LEFT_X = -14.8;
const LEFT_PINS = ["E+", "E-", "A-", "A+", "B-", "B+"];
const LEFT_YS = [6.35, 3.81, 1.27, -1.27, -3.81, -6.35];

const RIGHT_X = 14.8;
const RIGHT_PINS = ["GND", "DT", "SCK", "VCC"];
const RIGHT_YS = [3.81, 1.27, -1.27, -3.81];

const col = crearColector();

// 1. PCB verde FR-4 con 2 agujeros de montaje
addPlacaPCB(col, mats, {
  width: PCB_W,
  height: PCB_H,
  thick: PCB_T,
  zBack: 0,
  cornerR: 1.1,
  holes: HOLES,
});

// Auxiliar para tirar pines rectos verticales hacia -Z (a lo largo de Y)
function addPinVertical(x, y) {
  // Pads en ambas caras
  for (const [zP, face] of [[0, "bot"], [Z_TOP, "top"]]) {
    const pad = new THREE.CylinderGeometry(0.95, 0.95, 0.04, 14);
    pad.rotateX(Math.PI / 2);
    pad.translate(x, y, zP + (face === "bot" ? -0.02 : 0.02));
    col.add(mats.solderSilver, pad);
  }
  // Bloque plástico negro inferior
  const blk = cajaRedondeada(2.5, 2.46, 2.5, 0.22, 1);
  blk.translate(x, y, -1.25);
  col.add(mats.darkPlastic, blk);

  // Vástago cuadrado de 0.64 mm desde Z=+0.55 hasta la punta piramidal en -8.5
  const tipLen = 0.42;
  const shaftTop = 0.58;
  const shaftBot = PIN_TIP_Z + tipLen;
  const shaftH = shaftTop - shaftBot;
  const shaft = new THREE.BoxGeometry(0.64, 0.64, shaftH);
  shaft.translate(x, y, shaftBot + shaftH / 2);
  col.add(mats.solderSilver, shaft);

  // Punta piramidal
  const tip = new THREE.ConeGeometry(0.4, tipLen, 4);
  tip.rotateY(Math.PI / 4);
  tip.rotateX(-Math.PI / 2);
  const tipNI = tip.toNonIndexed();
  tipNI.computeVertexNormals();
  tipNI.translate(x, y, PIN_TIP_Z + tipLen / 2);
  col.add(mats.solderSilver, tipNI);

  // Soldadura cóncava superior
  addSoldadura(col, mats.solderSilver, {
    x,
    y,
    z: Z_TOP,
    rBase: 0.88,
    rTop: 0.35,
    height: 0.72,
    face: "top",
    segs: 12,
  });
}

for (const py of LEFT_YS) addPinVertical(LEFT_X, py);
for (const py of RIGHT_YS) addPinVertical(RIGHT_X, py);

// 2. Chip principal HX711 (SOP-16) centrado en (0.5, 0.0) sobre la cara superior
addSOIC(col, mats, {
  x: 0.5,
  y: 0.0,
  z: Z_TOP,
  face: "top",
  pins: 16,
  bodyLen: 9.9,
  bodyWid: 3.9,
  bodyH: 1.5,
  span: 6.0,
  pitch: 1.27,
  rotZ: Math.PI / 2,
});
// Etiqueta láser "HX711" sobre la cara superior del encapsulado SOP-16
addSerigrafia(col, mats.silkWhite, "HX711", {
  x: 0.5,
  y: 0.0,
  z: Z_TOP + 1.67,
  height: 1.15,
  stroke: 0.14,
  align: "center",
  rotZ: Math.PI / 2,
});

// 3. Transistor PNP S8550 (SOT-23) regulador analógico (Q1) en la cara superior
addTransistorSOT23(col, mats, { x: -7.2, y: 5.5, z: Z_TOP, face: "top", rotZ: 0 });
addSerigrafia(col, mats.silkWhite, "Q1", { x: -9.5, y: 7.4, z: Z_TOP, height: 0.82, stroke: 0.1, align: "center" });

// 4. Resistencias y condensadores SMD (filtro analógico, divisor VBG, desacoplo)
const resistors = [
  [-7.2, 1.5, 0],
  [-7.2, -1.2, 0],
  [-7.2, -3.9, 0],
  [7.8, 5.2, Math.PI / 2],
  [7.8, -5.2, Math.PI / 2],
  [-4.4, -7.2, 0],
];
for (const [rx, ry, rz] of resistors) {
  addResistorSMD(col, mats, { x: rx, y: ry, z: Z_TOP, len: 2.0, wid: 1.25, h: 0.55, rotZ: rz });
}

const caps = [
  [-4.2, 6.2, 0],
  [-4.2, 3.2, 0],
  [-7.2, -6.5, 0],
  [7.8, 1.5, 0],
  [7.8, -1.5, 0],
  [4.8, 7.2, 0],
  [4.8, -7.2, 0],
];
for (const [cx, cy, cz] of caps) {
  addCapacitorSMD(col, mats, { x: cx, y: cy, z: Z_TOP, len: 2.0, wid: 1.25, h: 0.85, rotZ: cz });
}

// 5. Pistas de cobre y vías (ambas caras)
for (let i = 0; i < LEFT_YS.length; i++) {
  const py = LEFT_YS[i];
  addPista(col, mats.pcbTrace, [[LEFT_X + 0.9, py], [-9.8, py], [-4.5, py * 0.62]], { width: 0.34, z: Z_TOP, face: "top" });
  addPista(col, mats.pcbTrace, [[LEFT_X + 0.9, py], [-10.5, py], [-6.0, py * 0.45]], { width: 0.32, z: 0, face: "bot" });
}
for (let i = 0; i < RIGHT_YS.length; i++) {
  const py = RIGHT_YS[i];
  addPista(col, mats.pcbTrace, [[RIGHT_X - 0.9, py], [10.2, py], [4.2, py * 0.6]], { width: 0.34, z: Z_TOP, face: "top" });
  addPista(col, mats.pcbTrace, [[RIGHT_X - 0.9, py], [10.5, py], [5.8, py * 0.5]], { width: 0.32, z: 0, face: "bot" });
}
for (const [vx, vy] of [[-10.4, 8.2], [-10.4, -8.2], [-2.2, 8.4], [1.2, -6.5], [10.8, 7.2], [10.8, -7.2], [6.2, 3.8], [6.2, -3.8]]) {
  addVia(col, mats, { x: vx, y: vy, zBack: 0, zFront: Z_TOP });
}

// 6. Pads del puente de soldadura RATE (10/80 SPS) en el dorso
addPadPlano(col, mats.solderSilver, { x: 0.0, y: -3.5, z: 0, w: 1.5, h: 1.2, face: "bot" });
addPadPlano(col, mats.solderSilver, { x: 2.2, y: -3.5, z: 0, w: 1.5, h: 1.2, face: "bot" });
addSerigrafia(col, mats.silkWhite, "RATE", { x: 1.1, y: -5.6, z: 0, height: 0.95, stroke: 0.12, align: "center", face: "bot" });

// 7. Serigrafía frontal de todos los pines
for (let i = 0; i < LEFT_PINS.length; i++) {
  addSerigrafia(col, mats.silkWhite, LEFT_PINS[i], {
    x: -12.6,
    y: LEFT_YS[i],
    z: Z_TOP,
    height: 1.0,
    stroke: 0.13,
    align: "left",
    face: "top",
  });
}
for (let i = 0; i < RIGHT_PINS.length; i++) {
  addSerigrafia(col, mats.silkWhite, RIGHT_PINS[i], {
    x: 12.6,
    y: RIGHT_YS[i],
    z: Z_TOP,
    height: 1.0,
    stroke: 0.13,
    align: "right",
    face: "top",
  });
}
addSerigrafia(col, mats.silkWhite, "24-BIT ADC", {
  x: 0.5,
  y: -8.6,
  z: Z_TOP,
  height: 0.82,
  stroke: 0.11,
  align: "center",
  face: "top",
});

// Serigrafía dorsal clara
addSerigrafia(col, mats.silkWhite, "HX711", {
  x: 0.5,
  y: 2.2,
  z: 0,
  height: 1.9,
  stroke: 0.22,
  align: "center",
  face: "bot",
});

// Escena final
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

for (let i = 0; i < LEFT_PINS.length; i++) {
  const n = new THREE.Object3D();
  n.name = "pin_" + LEFT_PINS[i];
  n.position.set(LEFT_X, LEFT_YS[i], PIN_TIP_Z);
  scene.add(n);
}
for (let i = 0; i < RIGHT_PINS.length; i++) {
  const n = new THREE.Object3D();
  n.name = "pin_" + RIGHT_PINS[i];
  n.position.set(RIGHT_X, RIGHT_YS[i], PIN_TIP_Z);
  scene.add(n);
}
for (let i = 0; i < HOLES.length; i++) {
  const m = new THREE.Object3D();
  m.name = "tornillo_" + (i + 1);
  m.position.set(HOLES[i].x, HOLES[i].y, Z_TOP);
  scene.add(m);
}

const bytes = await exportarGLB(scene, GLB_PATH);
console.log(`hx711: ${(bytes / 1024).toFixed(1)} kB`);
