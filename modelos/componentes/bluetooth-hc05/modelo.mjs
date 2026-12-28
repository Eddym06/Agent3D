// modelos/componentes/bluetooth-hc05/modelo.mjs
// Módulo Bluetooth HC-05 sobre placa base ZS-040 (PCB azul 15,8 × 37,3 mm + subplaca verde 12,7 × 27 mm).
// Unidades: mm, +Z arriba, antena meandro 2,4 GHz en +Y, cabecera de 6 pines acodada hacia -Y.

import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import * as THREE from "three";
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

const HERE = dirname(fileURLToPath(import.meta.url));
const T = 1.6;
const W = 15.8;
const L = 37.3;
const PINS = ["STATE", "RXD", "TXD", "GND", "VCC", "EN"];

const base = crearMaterialesElectronica({
  pcbColor: 0x0c4c8e,   // Placa base ZS-040 azul
  traceColor: 0x1d70bd,
});
base.pcbMask.roughness = 0.48;

const mats = {
  ...base,
  greenPcb: new THREE.MeshStandardMaterial({
    name: "greenPcb",
    color: 0x1d6b3b, // Subplaca núcleo HC-05 verde clásica
    roughness: 0.46,
    metalness: 0.06,
  }),
  goldAnt: new THREE.MeshStandardMaterial({
    name: "goldAnt",
    color: 0xc99c42, // Antena de meandro 2,4 GHz dorada/cobre ENIG
    roughness: 0.26,
    metalness: 0.88,
  }),
  ledState: new THREE.MeshStandardMaterial({
    name: "led_state",
    color: 0xd9382c,
    emissive: 0x450b07,
    emissiveIntensity: 0.35,
    roughness: 0.25,
    metalness: 0.05,
  }),
};
// Unificar para mantener <= 12 mallas exactas
mats.darkPlastic = mats.icBlack;
mats.grilleMetal = mats.aluminumCap;
mats.piezoCone = mats.goldAnt;

function addCaja(col, mat, dx, dy, dz, x, y, z) {
  const g = new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

const body = crearColector();

// 1. Placa base ZS-040 azul (15,8 × 37,3 × 1,6 mm)
addPlacaPCB(body, mats, {
  width: W,
  height: L,
  thick: T,
  zBack: 0,
  cornerR: 1.0,
  holes: [],
});

// 2. Subplaca verde del módulo HC-05 (12,7 × 27,0 × 0,95 mm) soldada encima en +Y
const SUB_W = 12.7;
const SUB_L = 27.0;
const SUB_Y = 3.8;
const SUB_Z = T + 0.18;
const subBoard = cajaRedondeada(SUB_W, SUB_L, 0.95, 0.2, 1);
subBoard.translate(0, SUB_Y, SUB_Z + 0.475);
body.add(mats.greenPcb, subBoard);
const SUB_TOP = SUB_Z + 0.95;

// Filetes / pads almenados (castellated) laterales de la subplaca HC-05 (13 por lado)
for (let i = 0; i < 13; i++) {
  const py = SUB_Y - 11.2 + i * 1.5;
  for (const side of [-1, 1]) {
    addCaja(body, mats.solderSilver, 0.8, 0.72, 0.92, side * (SUB_W / 2 + 0.18), py, SUB_Z + 0.34);
  }
}
// Pads inferiores (7)
for (let i = 0; i < 7; i++) {
  const px = (i - 3) * 1.5;
  addCaja(body, mats.solderSilver, 0.72, 0.8, 0.92, px, SUB_Y - SUB_L / 2 - 0.18, SUB_Z + 0.34);
}

// 3. Antena PCB de meandro 2,4 GHz (cobre dorado) en la parte +Y de la subplaca verde
const ANT_Y0 = 11.2;
const meanderPts = [
  [-5.2, ANT_Y0],
  [-5.2, ANT_Y0 + 4.8],
  [-3.5, ANT_Y0 + 4.8],
  [-3.5, ANT_Y0 + 1.0],
  [-1.7, ANT_Y0 + 1.0],
  [-1.7, ANT_Y0 + 4.8],
  [0.0, ANT_Y0 + 4.8],
  [0.0, ANT_Y0 + 1.0],
  [1.7, ANT_Y0 + 1.0],
  [1.7, ANT_Y0 + 4.8],
  [3.5, ANT_Y0 + 4.8],
  [3.5, ANT_Y0 + 1.0],
  [5.2, ANT_Y0 + 1.0],
  [5.2, ANT_Y0 + 4.8],
];
addPista(body, mats.goldAnt, meanderPts, { width: 0.65, z: SUB_TOP, face: "top" });

// 4. Componentes sobre la subplaca verde HC-05
// Chip Bluetooth BC417 (BGA/QFN 6 × 6 mm) con marca y punto de pin 1
const icMain = cajaRedondeada(5.8, 5.8, 0.88, 0.12, 1);
icMain.translate(-1.8, 2.2, SUB_TOP + 0.44);
body.add(mats.icBlack, icMain);
addSerigrafia(body, mats.silkWhite, "BC417", { x: -1.8, y: 2.2, z: SUB_TOP + 0.9, height: 0.72, stroke: 0.085 });
const bcDot = cilindro(0.24, 0.24, 0.04, "z", 10);
bcDot.translate(-4.1, 4.5, SUB_TOP + 0.9);
body.add(mats.silkWhite, bcDot);

// Memoria Flash SOIC-8 junto al BC417
addSOIC(body, mats, { pins: 8, x: 2.8, y: -4.2, z: SUB_TOP, face: "top", rotZ: Math.PI / 2, bodyWid: 3.4, span: 5.2 });

// Cristal metálico de 26 MHz (3,2 × 2,5 mm) con marca
const xtal = cajaRedondeada(3.2, 2.5, 0.75, 0.1, 1);
xtal.translate(3.4, 2.2, SUB_TOP + 0.38);
body.add(mats.aluminumCap, xtal);
addSerigrafia(body, mats.icBlack, "26M", { x: 3.4, y: 2.2, z: SUB_TOP + 0.78, height: 0.62, stroke: 0.07 });

// SMD pasivos en la subplaca verde
for (const [rx, ry, rot] of [
  [-3.8, -3.5, Math.PI / 2],
  [-3.8, -5.8, Math.PI / 2],
  [-3.8, -7.8, 0],
  [0.2, 7.6, 0],
  [2.6, 7.6, 0],
]) {
  addResistorSMD(body, mats, { x: rx, y: ry, z: SUB_TOP, face: "top", rotZ: rot, size: "0603" });
}
for (const [cx, cy, rot] of [
  [-2.6, 7.6, 0],
  [3.4, 5.0, Math.PI / 2],
  [-1.8, -2.6, 0],
  [-1.8, -6.2, 0],
]) {
  addCapacitorSMD(body, mats, { x: cx, y: cy, z: SUB_TOP, face: "top", rotZ: rot, size: "0603" });
}

// 5. Componentes en la parte inferior de la placa base azul ZS-040
// Pulsador táctil AT / EN (mini SMD 3 × 4 mm) en la esquina inferior derecha
const btnBase = cajaRedondeada(3.6, 2.8, 1.35, 0.15, 1);
btnBase.translate(5.2, -13.0, T + 0.68);
body.add(mats.aluminumCap, btnBase);
const btnCap = cajaRedondeada(2.0, 1.4, 0.62, 0.1, 1);
btnCap.translate(5.2, -13.0, T + 1.55);
body.add(mats.icBlack, btnCap);
addSerigrafia(body, mats.silkWhite, "AT", { x: 5.2, y: -10.7, z: T, height: 0.68, stroke: 0.08 });

// LED rojo de estado (STATE) en la esquina inferior izquierda
addLedSMD(body, mats, { x: -5.4, y: -12.6, z: T, face: "top", size: "0805", matLens: mats.ledState });
addSerigrafia(body, mats.silkWhite, "LED", { x: -5.4, y: -10.5, z: T, height: 0.6, stroke: 0.072 });

// Resistencias SMD en placa base azul
for (const [rx, ry, rot] of [
  [-2.2, -12.4, Math.PI / 2],
  [0.2, -12.4, Math.PI / 2],
  [2.2, -12.4, Math.PI / 2],
]) {
  addResistorSMD(body, mats, { x: rx, y: ry, z: T, face: "top", rotZ: rot, size: "0603" });
}

// Regulador 3,3 V SOT-23 y pistas en el dorso de la placa base azul
for (const [pts, w] of [
  [[[-6.35, -16.6], [-6.35, -11.0], [-4.8, -8.0]], 0.3],
  [[[-3.81, -16.6], [-3.81, -11.5], [-2.5, -8.5]], 0.3],
  [[[-1.27, -16.6], [-1.27, -12.0], [0, -8.5]], 0.3],
  [[[1.27, -16.6], [1.27, -12.0], [2.5, -8.5]], 0.32],
  [[[3.81, -16.6], [3.81, -11.5], [4.5, -8.5]], 0.34],
  [[[6.35, -16.6], [6.35, -11.0], [5.2, -9.0]], 0.3],
]) {
  addPista(body, mats.pcbTrace, pts, { width: w, z: 0, face: "bot" });
}
for (const [vx, vy] of [[-6.5, -8.5], [6.5, -8.5], [-6.5, 4.0], [6.5, 4.0], [0, -9.2]]) {
  addVia(body, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.3, rHole: 0.14 });
}

// 6. Cabecera de 6 pines acodada hacia -Y (STATE, RXD, TXD, GND, VCC, EN)
const PAD_Y = -16.6;
const TIP_Y = -27.2;
const PIN_Z = T + 1.27;
for (let i = 0; i < PINS.length; i++) {
  const px = (i - 2.5) * 2.54;
  const blk = cajaRedondeada(2.46, 2.54, 2.54, 0.22, 1);
  blk.translate(px, PAD_Y - 2.1, PIN_Z);
  body.add(mats.darkPlastic, blk);

  addCaja(body, mats.solderSilver, 0.64, 0.64, PIN_Z + 0.5, px, PAD_Y, (PIN_Z - 0.5) / 2);
  const hLen = Math.abs(TIP_Y - PAD_Y) - 0.38;
  addCaja(body, mats.solderSilver, 0.64, hLen, 0.64, px, PAD_Y - hLen / 2, PIN_Z);

  const tip = new THREE.CylinderGeometry(0.14, 0.44, 0.4, 4, 1, false);
  tip.rotateY(Math.PI / 4);
  tip.rotateX(-Math.PI / 2);
  const tipNI = tip.toNonIndexed();
  tip.dispose();
  tipNI.computeVertexNormals();
  tipNI.translate(px, TIP_Y + 0.2, PIN_Z);
  body.add(mats.solderSilver, tipNI);

  const hPad = cilindro(0.74, 0.74, 0.06, "z", 12);
  hPad.translate(px, PAD_Y, T + 0.025);
  body.add(mats.solderSilver, hPad);
  addSoldadura(body, mats.solderSilver, { x: px, y: PAD_Y, z: 0, rBase: 0.82, rTop: 0.3, height: 0.68, face: "bot", segs: 10 });
}

// 7. Serigrafía trasera completa (como en el ZS-040 real)
addSerigrafia(body, mats.silkWhite, "ZS-040", { x: 0, y: 12.2, z: 0, height: 1.5, stroke: 0.16, face: "bot" });
addSerigrafia(body, mats.silkWhite, "HC-05", { x: 0, y: 8.6, z: 0, height: 1.8, stroke: 0.2, face: "bot" });
addSerigrafia(body, mats.silkWhite, "3.6-6V", { x: 0, y: 5.2, z: 0, height: 1.15, stroke: 0.13, face: "bot" });
for (let i = 0; i < PINS.length; i++) {
  const px = (i - 2.5) * 2.54;
  addSerigrafia(body, mats.silkWhite, PINS[i], {
    x: px,
    y: -12.4,
    z: 0,
    height: 0.76,
    stroke: 0.088,
    rotZ: Math.PI / 2,
    face: "bot",
  });
}

// Escena
const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
for (let i = 0; i < PINS.length; i++) {
  const n = new THREE.Object3D();
  n.name = `pin_${PINS[i]}`;
  n.position.set((i - 2.5) * 2.54, TIP_Y, PIN_Z);
  pines.add(n);
}
scene.add(pines);

const ant = new THREE.Object3D();
ant.name = "antena";
ant.position.set(0.0, 13.8, SUB_TOP);
scene.add(ant);

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK bluetooth-hc05 -> modelo.glb");
