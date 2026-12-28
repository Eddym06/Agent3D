// modelos/componentes/raspberry-pi-pico/modelo.mjs
// Placa Raspberry Pi Pico (RP2040): 21 x 51 x 1.0 mm, 40 pines + SWD, Micro-USB, BOOTSEL, LED GP25.
// Unidades: mm, +Z arriba, Micro-USB en +Y.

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
  addMicroUSB,
  addPulsadorSMD,
  addQFN,
  addSOIC,
  addResistorSMD,
  addCapacitorSMD,
  addLedSMD,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const PCB_W = 21.0;
const PCB_H = 51.0;
const PCB_T = 1.0;
const ROW_X = 8.89;
const PITCH = 2.54;
const Y_TOP = 24.13;
const PIN_LEN = 8.5;

// Materiales (11 en total <= 12)
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({
    name: "pcbMask",
    color: 0x0c5e2c, // verde clásico Raspberry Pi Pico
    roughness: 0.48,
    metalness: 0.08,
  }),
  pcbTrace: new THREE.MeshStandardMaterial({
    name: "pcbTrace",
    color: 0x167d3d,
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
  aluminumCap: new THREE.MeshStandardMaterial({
    name: "aluminumCap",
    color: 0xc2c7ce,
    roughness: 0.28,
    metalness: 0.86,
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
  ledGp25: new THREE.MeshStandardMaterial({
    name: "led_gp25",
    color: 0x35d45b,
    emissive: 0x0a3816,
    emissiveIntensity: 0.8,
    roughness: 0.24,
    metalness: 0.05,
  }),
};

const col = crearColector();
const colBoton = crearColector();

// 1. PCB 21 x 51 x 1.0 mm con 4 agujeros de montaje + 40 taladros de pin + 3 SWD
const holes = [
  { x: -5.7, y: 23.5, r: 1.05, padR: 1.7, plated: false },
  { x: 5.7, y: 23.5, r: 1.05, padR: 1.7, plated: false },
  { x: -5.7, y: -23.5, r: 1.05, padR: 1.7, plated: false },
  { x: 5.7, y: -23.5, r: 1.05, padR: 1.7, plated: false },
];
for (let i = 0; i < 20; i++) {
  const py = Y_TOP - i * PITCH;
  holes.push({ x: -ROW_X, y: py, r: 0.50, padR: 0.82, plated: false });
  holes.push({ x: ROW_X, y: py, r: 0.50, padR: 0.82, plated: false });
}
for (const sx of [-2.54, 0, 2.54]) {
  holes.push({ x: sx, y: -23.5, r: 0.50, padR: 0.82, plated: false });
}
addPlacaPCB(col, mats, {
  width: PCB_W,
  height: PCB_H,
  thick: PCB_T,
  zBack: 0,
  cornerR: 0.9,
  maskThick: 0.04,
  holes,
  curveSegs: 2,
});

// Semicilindros de borde almenado (castellated pads) en los 40 pines
for (let i = 0; i < 20; i++) {
  const py = Y_TOP - i * PITCH;
  for (const sx of [-1, 1]) {
    const cast = new THREE.BoxGeometry(0.6, 1.35, PCB_T + 0.03);
    cast.translate(sx * (PCB_W / 2 - 0.15), py, PCB_T / 2);
    col.add(mats.solderSilver, cast);
  }
}

// 2. Pistas y vías bajo máscara
const topTraces = [
  [[-7.8, 24.13], [-5.2, 22.0], [-4.8, 20.5]],
  [[-7.8, 16.51], [-4.6, 16.51], [-2.5, 5.2]],
  [[-7.8, 3.81], [-4.5, 3.81], [-3.8, 1.2]],
  [[7.8, 21.59], [4.5, 20.5], [3.6, 18.0]],
  [[7.8, 13.97], [4.5, 13.97], [3.5, 11.0]],
  [[7.8, -3.81], [4.2, -3.81], [2.4, -3.2]],
];
for (const pts of topTraces) {
  addPista(col, mats.pcbTrace, pts, { z: PCB_T, width: 0.24, face: "top" });
}
const vias = [
  [-5.2, 15.0], [5.2, 15.0], [0, -14.5],
];
for (const [vx, vy] of vias) {
  addVia(col, mats, { x: vx, y: vy, zBack: 0, zFront: PCB_T, rOuter: 0.30, rHole: 0.13, segs: 6 });
}

// 3. Tiras macho 2x20 hacia -Z + cabecera SWD 1x3 hacia -Z
addTiraPinesColumna(col, mats, {
  count: 20, pitch: PITCH, x: -ROW_X, yTop: Y_TOP,
  zBoardBack: 0, zBoardFront: PCB_T, pinLen: PIN_LEN, padR: 0.78, solderSegs: 4,
});
addTiraPinesColumna(col, mats, {
  count: 20, pitch: PITCH, x: ROW_X, yTop: Y_TOP,
  zBoardBack: 0, zBoardFront: PCB_T, pinLen: PIN_LEN, padR: 0.78, solderSegs: 4,
});
for (const sx of [-2.54, 0, 2.54]) {
  addTiraPinesColumna(col, mats, {
    count: 1, pitch: PITCH, x: sx, yTop: -23.5,
    zBoardBack: 0, zBoardFront: PCB_T, pinLen: PIN_LEN, padR: 0.78, solderSegs: 4,
  });
}

// 4. Micro-USB en el borde +Y (la boca mira hacia +Y, sobresaliendo ~1.6 mm)
addMicroUSB(col, mats, {
  x: 0, y: 26.8, z: PCB_T, rotZ: Math.PI, w: 7.5, d: 5.2, h: 2.6,
});

// 5. RP2040 QFN-56 rotado 45 grados en el centro
addQFN(col, mats, {
  x: 0, y: 0.0, z: PCB_T, rotZ: Math.PI / 4, size: 7.0, h: 0.85, perSide: 14, pitch: 0.4,
});
// Etiqueta RP2040 muy sutil en serigrafía encima del chip
addSerigrafia(col, mats.silkWhite, "RP2040", {
  x: 0, y: 0.0, z: PCB_T + 0.86, height: 0.95, stroke: 0.11, rotZ: 0,
});

// 6. Pulsador BOOTSEL móvil (nodo propio boton_bootsel)
addPulsadorSMD(col, mats, {
  x: -2.8, y: 13.0, z: PCB_T, w: 4.0, d: 3.2, h: 1.5, r: 0.95,
  colBoton: colBoton, zBoton: 0.75,
});

// 7. Flash QSPI SOIC-8 (2 MB) en cara superior (+Z)
addSOIC(col, mats, {
  x: 3.5, y: 10.6, z: PCB_T, face: "top", pins: 8, bodyLen: 5.0, bodyWid: 3.9, bodyH: 1.4, pitch: 1.27,
});

// 8. Regulador buck-boost SMPS + inductor + diodo Schottky
addQFN(col, mats, {
  x: 4.0, y: 18.2, z: PCB_T, size: 2.6, h: 0.75, perSide: 3, pitch: 0.65,
});
// Inductor SMPS (bloque oscuro de ferrita con extremos metálicos)
const indBody = new THREE.BoxGeometry(2.5, 2.0, 1.2);
indBody.translate(1.2, 16.5, PCB_T + 0.6);
col.add(mats.icBlack, indBody);
for (const dx of [-1.15, 1.15]) {
  const cap = new THREE.BoxGeometry(0.35, 2.02, 1.22);
  cap.translate(1.2 + dx, 16.5, PCB_T + 0.6);
  col.add(mats.solderSilver, cap);
}

// 9. Cristal 12 MHz metálico
const xtal = new THREE.BoxGeometry(3.2, 2.5, 0.75);
xtal.translate(0.0, -9.2, PCB_T + 0.375);
col.add(mats.aluminumCap, xtal);
const xtalBase = new THREE.BoxGeometry(3.3, 2.6, 0.12);
xtalBase.translate(0.0, -9.2, PCB_T + 0.06);
col.add(mats.icBlack, xtalBase);

// 10. LED GP25 con material propio led_gp25
addLedSMD(col, mats, {
  x: -4.8, y: 20.5, z: PCB_T, matLens: mats.ledGp25, size: "0805",
});

// 11. Condensadores MLCC y resistencias SMD de desacoplo
const caps = [
  [-5.0, 17.5, 0], [5.0, 14.5, 0], [-4.8, 7.2, Math.PI / 2], [4.8, 6.0, Math.PI / 2],
  [-4.6, -5.5, 0], [4.6, -5.5, 0], [-2.5, -10.5, 0], [2.5, -10.5, 0],
];
for (const [cx, cy, rot] of caps) {
  addCapacitorSMD(col, mats, { x: cx, y: cy, z: PCB_T, rotZ: rot, size: "0603" });
}
const ress = [
  [-4.8, 19.0, 0], [-3.2, 16.5, Math.PI / 2], [2.5, 7.2, 0],
  [-2.2, -13.5, 0], [2.2, -13.5, 0],
];
for (const [rx, ry, rot] of ress) {
  addResistorSMD(col, mats, { x: rx, y: ry, z: PCB_T, rotZ: rot, size: "0603" });
}

// 12. Serigrafía funcional (cara superior: etiquetas clave; cara inferior: los 40 pines legibles)
addSerigrafia(col, mats.silkWhite, "BOOTSEL", { x: -2.8, y: 10.0, z: PCB_T, height: 0.80, stroke: 0.095 });
addSerigrafia(col, mats.silkWhite, "SWD", { x: 0, y: -20.8, z: PCB_T, height: 0.9, stroke: 0.11 });

const leftLabels = [
  "GP0", "GP1", "GND", "GP2", "GP3", "GP4", "GP5", "GND", "GP6", "GP7",
  "GP8", "GP9", "GND", "GP10", "GP11", "GP12", "GP13", "GND", "GP14", "GP15",
];
const rightLabels = [
  "VBUS", "VSYS", "GND", "3V3EN", "3V3", "VREF", "GP28", "AGND", "GP27", "GP26",
  "RUN", "GP22", "GND", "GP21", "GP20", "GP19", "GP18", "GND", "GP17", "GP16",
];
for (let i = 0; i < 20; i++) {
  const py = Y_TOP - i * PITCH;
  addSerigrafia(col, mats.silkWhite, leftLabels[i], {
    x: -6.2, y: py, z: 0, height: 0.85, stroke: 0.095, face: "bot", align: "right",
  });
  addSerigrafia(col, mats.silkWhite, rightLabels[i], {
    x: 6.2, y: py, z: 0, height: 0.85, stroke: 0.095, face: "bot", align: "left",
  });
}

// 13. Escena, nodos pin_*, marcas y exportación
const scene = new THREE.Scene();
const bodyGroup = col.buildGroup("body");
scene.add(bodyGroup);

const botonGroup = colBoton.buildGroup("boton_bootsel");
scene.add(botonGroup);

const leftNames = [
  "GP0", "GP1", "GND", "GP2", "GP3", "GP4", "GP5", "GND2", "GP6", "GP7",
  "GP8", "GP9", "GND3", "GP10", "GP11", "GP12", "GP13", "GND4", "GP14", "GP15",
];
const rightNames = [
  "VBUS", "VSYS", "GND7", "3V3_EN", "3V3", "ADC_VREF", "GP28", "AGND", "GP27", "GP26",
  "RUN", "GP22", "GND6", "GP21", "GP20", "GP19", "GP18", "GND5", "GP17", "GP16",
];
for (let i = 0; i < 20; i++) {
  const py = Y_TOP - i * PITCH;
  const pL = new THREE.Object3D();
  pL.name = `pin_${leftNames[i]}`;
  pL.position.set(-ROW_X, py, -PIN_LEN);
  scene.add(pL);

  const pR = new THREE.Object3D();
  pR.name = `pin_${rightNames[i]}`;
  pR.position.set(ROW_X, py, -PIN_LEN);
  scene.add(pR);
}
for (const [name, sx] of [["SWCLK", -2.54], ["GND_SWD", 0], ["SWDIO", 2.54]]) {
  const pS = new THREE.Object3D();
  pS.name = `pin_${name}`;
  pS.position.set(sx, -23.5, -PIN_LEN);
  scene.add(pS);
}
for (const [i, [hx, hy]] of [[-5.7, 23.5], [5.7, 23.5], [-5.7, -23.5], [5.7, -23.5]].entries()) {
  const m = new THREE.Object3D();
  m.name = `tornillo_${i + 1}`;
  m.position.set(hx, hy, PCB_T);
  scene.add(m);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
