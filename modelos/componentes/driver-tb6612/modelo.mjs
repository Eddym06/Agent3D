// modelos/componentes/driver-tb6612/modelo.mjs
// Módulo driver doble de motor DC TB6612FNG (placa roja 20.32 x 20.32 mm, 2×8 pines, SSOP-24).
// Unidades: mm, +Z arriba, origen en centro de la cara inferior de la PCB.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  addPlacaPCB,
  addPista,
  addVia,
  addSerigrafia,
  addTiraPinesColumna,
  addSOIC,
  addCapacitorSMD,
  addResistorSMD,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const PCB_W = 20.32;
const PCB_H = 20.32;
const PCB_T = 1.6;
const ROW_X = 7.62;
const PITCH = 2.54;
const Y_TOP = 8.89;
const PIN_LEN = 8.5;

const LEFT_PINS = ["VM", "VCC", "GND", "AO1", "AO2", "BO2", "BO1", "GND2"];
const LEFT_LABELS = ["VM", "VCC", "GND", "AO1", "AO2", "BO2", "BO1", "GND"];
const RIGHT_PINS = ["PWMA", "AIN2", "AIN1", "STBY", "BIN1", "BIN2", "PWMB", "GND3"];
const RIGHT_LABELS = ["PWMA", "AIN2", "AIN1", "STBY", "BIN1", "BIN2", "PWMB", "GND"];

// Materiales (9 en total <= 12)
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({
    name: "pcbMask",
    color: 0xa11e1b, // rojo clásico breakout TB6612FNG
    roughness: 0.44,
    metalness: 0.08,
  }),
  pcbTrace: new THREE.MeshStandardMaterial({
    name: "pcbTrace",
    color: 0xc22f2b,
    roughness: 0.30,
    metalness: 0.20,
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
    roughness: 0.20,
    metalness: 0.92,
  }),
  icBlack: new THREE.MeshStandardMaterial({
    name: "icBlack",
    color: 0x24282f,
    roughness: 0.42,
    metalness: 0.08,
  }),
  darkPlastic: new THREE.MeshStandardMaterial({
    name: "darkPlastic",
    color: 0x171a1f,
    roughness: 0.68,
    metalness: 0.03,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x101317,
    roughness: 0.88,
    metalness: 0.10,
  }),
  smdCapTan: new THREE.MeshStandardMaterial({
    name: "smdCapTan",
    color: 0xb8864d,
    roughness: 0.36,
    metalness: 0.08,
  }),
};

const col = crearColector();

// 1. PCB 20.32 x 20.32 x 1.6 mm con 2 agujeros de montaje + 16 taladros de pin
const holes = [
  { x: 0, y: 8.0, r: 1.0, padR: 1.65, plated: false },
  { x: 0, y: -8.0, r: 1.0, padR: 1.65, plated: false },
];
for (let i = 0; i < 8; i++) {
  const py = Y_TOP - i * PITCH;
  holes.push({ x: -ROW_X, y: py, r: 0.52, padR: 0.84, plated: false });
  holes.push({ x: ROW_X, y: py, r: 0.52, padR: 0.84, plated: false });
}
addPlacaPCB(col, mats, {
  width: PCB_W,
  height: PCB_H,
  thick: PCB_T,
  zBack: 0,
  cornerR: 0.7,
  holes,
  curveSegs: 4,
});

// 2. Tiras macho 2x8 hacia -Z
addTiraPinesColumna(col, mats, {
  count: 8, pitch: PITCH, x: -ROW_X, yTop: Y_TOP,
  zBoardBack: 0, zBoardFront: PCB_T, pinLen: PIN_LEN, padR: 0.82, solderSegs: 8,
});
addTiraPinesColumna(col, mats, {
  count: 8, pitch: PITCH, x: ROW_X, yTop: Y_TOP,
  zBoardBack: 0, zBoardFront: PCB_T, pinLen: PIN_LEN, padR: 0.82, solderSegs: 8,
});

// 3. Chip TB6612FNG en encapsulado SSOP-24 (centro, cara superior)
addSOIC(col, mats, {
  x: 0, y: 0, z: PCB_T, face: "top", rotZ: Math.PI / 2,
  pins: 24, pitch: 0.65, bodyLen: 8.3, bodyWid: 5.6, bodyH: 1.45, span: 7.6,
});
// Referencia del chip (permitida por reglas; z elevado sobre la altura real del encapsulado SSOP-24)
addSerigrafia(col, mats.silkWhite, "TB6612FNG", {
  x: 0, y: 0, z: PCB_T + 1.68, height: 0.72, stroke: 0.09, rotZ: Math.PI / 2,
});

// 4. Condensadores de desacoplo MLCC (grandes 1206 para VM + 0603 para VCC) y resistencias
addCapacitorSMD(col, mats, { x: -4.2, y: 6.2, z: PCB_T, rotZ: 0, size: "1206" });
addCapacitorSMD(col, mats, { x: -4.2, y: 4.0, z: PCB_T, rotZ: 0, size: "0805" });
addCapacitorSMD(col, mats, { x: 4.2, y: 6.2, z: PCB_T, rotZ: 0, size: "0805" });
addCapacitorSMD(col, mats, { x: -4.2, y: -5.8, z: PCB_T, rotZ: 0, size: "1206" });
for (const [rx, ry] of [[4.7, 1.3], [4.7, -1.3], [4.7, -3.8], [4.7, -6.3]]) {
  addResistorSMD(col, mats, { x: rx, y: ry, z: PCB_T, rotZ: 0, size: "0603" });
}

// 5. Pistas de potencia y control (cara superior e inferior) + vías
for (let i = 0; i < 8; i++) {
  const py = Y_TOP - i * PITCH;
  addPista(col, mats.pcbTrace, [[-6.5, py], [-3.6, py * 0.65]], { z: PCB_T, width: 0.36, face: "top" });
  addPista(col, mats.pcbTrace, [[6.5, py], [3.6, py * 0.65]], { z: PCB_T, width: 0.24, face: "top" });
}
for (const [vx, vy] of [[-5.0, 2.5], [5.0, 2.5], [-5.0, -2.5], [5.0, -2.5], [-2.5, 5.2], [2.5, -5.2]]) {
  addVia(col, mats, { x: vx, y: vy, zBack: 0, zFront: PCB_T, rOuter: 0.32, rHole: 0.14, segs: 8 });
}
// Pistas gruesas de masa en el dorso
addPista(col, mats.pcbTrace, [[-6.6, 3.81], [0, 3.81], [0, -8.89], [6.6, -8.89]], { z: 0, width: 0.55, face: "bot" });
addPista(col, mats.pcbTrace, [[-6.6, -8.89], [0, -8.89]], { z: 0, width: 0.55, face: "bot" });

// 6. Serigrafía funcional de los 16 pines en la cara inferior (totalmente libre y legible)
for (let i = 0; i < 8; i++) {
  const py = Y_TOP - i * PITCH;
  addSerigrafia(col, mats.silkWhite, LEFT_LABELS[i], {
    x: -4.9, y: py, z: 0, height: 0.85, stroke: 0.10, face: "bot", align: "right",
  });
  addSerigrafia(col, mats.silkWhite, RIGHT_LABELS[i], {
    x: 4.9, y: py, z: 0, height: 0.85, stroke: 0.10, face: "bot", align: "left",
  });
}
addSerigrafia(col, mats.silkWhite, "TB6612", {
  x: 0, y: 0, z: 0, height: 1.25, stroke: 0.15, rotZ: Math.PI / 2, face: "bot",
});

// 7. Escena, nodos y exportación
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

for (let i = 0; i < 8; i++) {
  const py = Y_TOP - i * PITCH;
  const nL = new THREE.Object3D();
  nL.name = `pin_${LEFT_PINS[i]}`;
  nL.position.set(-ROW_X, py, -PIN_LEN);
  scene.add(nL);

  const nR = new THREE.Object3D();
  nR.name = `pin_${RIGHT_PINS[i]}`;
  nR.position.set(ROW_X, py, -PIN_LEN);
  scene.add(nR);
}
for (const [i, [hx, hy]] of [[0, 8.0], [0, -8.0]].entries()) {
  const m = new THREE.Object3D();
  m.name = `tornillo_${i + 1}`;
  m.position.set(hx, hy, PCB_T);
  scene.add(m);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
