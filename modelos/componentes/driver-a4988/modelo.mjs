// modelos/componentes/driver-a4988/modelo.mjs
// Módulo driver paso a paso A4988 (StepStick 15.24 x 20.32 mm) con potenciómetro, 2×8 pines y disipador.
// Unidades: mm, +Z arriba, origen en centro de la cara inferior de la PCB.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  cilindro,
  cajaRedondeada,
  addSerigrafia,
  addSoldadura,
  addPlacaPCB,
  addResistorSMD,
  addCapacitorSMD,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const PCB_W = 15.24;
const PCB_H = 20.32;
const PCB_T = 1.6;

const ROW_X = 6.35;
const PIN_YS = [8.89, 6.35, 3.81, 1.27, -1.27, -3.81, -6.35, -8.89];
const LEFT_PINS = ["EN", "MS1", "MS2", "MS3", "RST", "SLP", "STEP", "DIR"];
const RIGHT_PINS = ["VMOT", "GND", "2B", "2A", "1A", "1B", "VDD", "GND2"];
const RIGHT_LABELS = ["VMOT", "GND", "2B", "2A", "1A", "1B", "VDD", "GND"];
const PIN_TIP_Z = -8.5;

// ----------------------------------------------------------------------------
// Materiales (10 en total, <= 12)
// ----------------------------------------------------------------------------
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({
    name: "pcbMask",
    color: 0x9c1e1b, // rojo clásico de StepStick A4988
    roughness: 0.44,
    metalness: 0.08,
  }),
  pcbTrace: new THREE.MeshStandardMaterial({
    name: "pcbTrace",
    color: 0xb82e2a,
    roughness: 0.3,
    metalness: 0.2,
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
    color: 0xc2c8d0,
    roughness: 0.26,
    metalness: 0.88,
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
    metalness: 0.1,
  }),
  smdCapTan: new THREE.MeshStandardMaterial({
    name: "smdCapTan",
    color: 0xb8864d,
    roughness: 0.36,
    metalness: 0.08,
  }),
};

const col = crearColector();

// 1. PCB sándwich FR-4 + máscara roja con 16 taladros pasantes
const holes = [];
for (const py of PIN_YS) {
  holes.push({ x: -ROW_X, y: py, r: 0.52 });
  holes.push({ x: ROW_X, y: py, r: 0.52 });
}
addPlacaPCB(col, mats, {
  width: PCB_W,
  height: PCB_H,
  thick: PCB_T,
  zBack: 0,
  cornerR: 0.4,
  holes,
});

// Pistas finas bajo máscara (cara superior e inferior)
const traces = [
  [-5.0, 3.81, -2.2, 1.5],
  [-5.0, 1.27, -2.2, 0.2],
  [-5.0, -1.27, -2.2, -1.0],
  [5.0, 3.81, 2.2, 1.2],
  [5.0, 1.27, 2.2, 0.0],
  [5.0, -1.27, 2.2, -1.4],
  [5.0, 8.89, 2.4, 6.2],
  [-5.0, 8.89, -2.4, 6.4],
];
for (const [x1, y1, x2, y2] of traces) {
  const dx = x2 - x1, dy = y2 - y1;
  const len = Math.hypot(dx, dy);
  const tr = new THREE.BoxGeometry(len, 0.35, 0.04);
  tr.rotateZ(Math.atan2(dy, dx));
  tr.translate((x1 + x2) / 2, (y1 + y2) / 2, PCB_T + 0.015);
  col.add(mats.pcbTrace, tr);
}

// 2. Dos tiras macho de 8 pines (salen hacia -Z, plástico negro debajo y pines hasta -8.5 mm)
for (const rx of [-ROW_X, ROW_X]) {
  // Bloque plástico negro de la tira 1×8 (z: -2.5 a 0)
  for (let i = 0; i < PIN_YS.length; i++) {
    const py = PIN_YS[i];
    const blk = cajaRedondeada(2.4, 2.4, 2.5, 0.14, 1);
    blk.translate(rx, py, -1.25);
    col.add(mats.darkPlastic, blk);

    // Pin metálico cuadrado desde z = +2.3 hasta z = -8.5
    const pinH = 2.3 - PIN_TIP_Z;
    const pin = new THREE.BoxGeometry(0.64, 0.64, pinH - 0.3);
    pin.translate(rx, py, (2.3 + PIN_TIP_Z + 0.3) / 2);
    col.add(mats.solderSilver, pin);

    // Punta piramidal cerrada en -Z (no indexada para normales nítidas)
    const tip = new THREE.ConeGeometry(0.42, 0.36, 4).toNonIndexed();
    tip.rotateX(-Math.PI / 2);
    tip.rotateZ(Math.PI / 4);
    tip.computeVertexNormals();
    tip.translate(rx, py, PIN_TIP_Z + 0.16);
    col.add(mats.solderSilver, tip);

    // Pad + menisco de soldadura en la cara superior (+Z)
    addSoldadura(col, mats.solderSilver, {
      x: rx,
      y: py,
      z: PCB_T,
      rBase: 0.92,
      face: "top",
    });
  }
}

// 3. Chip A4988 QFN-28 bajo el disipador
const chip = cajaRedondeada(5.0, 5.0, 0.9, 0.08, 1);
chip.translate(0, -1.2, PCB_T + 0.45);
col.add(mats.icBlack, chip);

// 4. Pad térmico oscuro + disipador de aluminio con aletas (9 × 9 × 5.2 mm)
const padTherm = new THREE.BoxGeometry(8.5, 8.5, 0.35);
padTherm.translate(0, -1.2, PCB_T + 1.07);
col.add(mats.darkPlastic, padTherm);

// Base biselada y aletas del disipador de aluminio anodizado natural
const hsBase = cajaRedondeada(9.0, 9.0, 1.4, 0.14, 1);
hsBase.translate(0, -1.2, PCB_T + 1.25 + 0.7);
col.add(mats.aluminumCap, hsBase);
const finCount = 6;
const finThick = 0.62;
const finH = 3.8;
for (let i = 0; i < finCount; i++) {
  const fx = -3.85 + (i * 7.7) / (finCount - 1);
  const fin = new THREE.BoxGeometry(finThick, 9.0, finH);
  fin.translate(fx, -1.2, PCB_T + 2.65 + finH / 2);
  col.add(mats.aluminumCap, fin);
}

// Vías metalizadas y pistas discretas en el dorso (-Z)
for (const [vx, vy] of [[-1.6, 5.2], [1.6, 5.2], [-1.6, -5.0], [1.6, -5.0], [0, 7.6], [0, -7.6]]) {
  const via = cilindro(0.32, 0.32, 0.08, 10);
  via.rotateX(Math.PI / 2);
  via.translate(vx, vy, -0.02);
  col.add(mats.solderSilver, via);
}
for (const [bx, by, bw, bh] of [[0, 6.2, 0.35, 3.2], [0, -6.2, 0.35, 3.2]]) {
  const bt = new THREE.BoxGeometry(bw, bh, 0.04);
  bt.translate(bx, by, -0.015);
  col.add(mats.pcbTrace, bt);
}

// 5. Potenciómetro miniatura de ajuste VREF (lado +Y)
const potX = -0.2, potY = 6.35;
const potBody = cajaRedondeada(3.4, 3.4, 1.15, 0.14, 1);
potBody.translate(potX, potY, PCB_T + 0.575);
col.add(mats.icBlack, potBody);
// Anillo / dial metálico giratorio
const potDial = cilindro(1.38, 1.38, 0.75, 20);
potDial.rotateX(Math.PI / 2);
potDial.translate(potX, potY, PCB_T + 1.42);
col.add(mats.aluminumCap, potDial);
// Ranura en cruz Phillips en el rotor del potenciómetro
const slot1 = new THREE.BoxGeometry(1.9, 0.36, 0.25);
slot1.translate(potX, potY, PCB_T + 1.72);
col.add(mats.cavityDark, slot1);
const slot2 = new THREE.BoxGeometry(0.36, 1.9, 0.25);
slot2.translate(potX, potY, PCB_T + 1.72);
col.add(mats.cavityDark, slot2);
// 3 terminales SMD del potenciómetro
for (const dx of [-1.0, 1.0]) {
  const leg = new THREE.BoxGeometry(0.65, 0.7, 0.35);
  leg.translate(potX + dx, potY - 1.95, PCB_T + 0.17);
  col.add(mats.solderSilver, leg);
}
const legTop = new THREE.BoxGeometry(0.75, 0.7, 0.35);
legTop.translate(potX, potY + 1.95, PCB_T + 0.17);
col.add(mats.solderSilver, legTop);

// 6. Resistencias de derivación R100 (1206) y condensadores MLCC SMD (sin solapes)
for (const [sx, sy, isCap, rot] of [
  [-3.8, -6.9, false, 0],
  [3.8, -6.9, false, 0],
  [-3.4, 5.2, true, Math.PI / 2],
  [3.4, 5.2, true, Math.PI / 2],
  [3.4, 7.6, true, Math.PI / 2],
  [-3.4, 7.8, false, Math.PI / 2],
  [-1.3, -8.2, true, 0],
  [1.3, -8.2, false, 0],
]) {
  if (isCap) {
    addCapacitorSMD(col, mats, {
      x: sx,
      y: sy,
      z: PCB_T,
      length: 1.6,
      width: 0.85,
      height: 0.7,
      rotZ: rot,
      face: "top",
    });
  } else {
    addResistorSMD(col, mats, {
      x: sx,
      y: sy,
      z: PCB_T,
      length: 2.0,
      width: 1.15,
      height: 0.55,
      rotZ: rot,
      face: "top",
    });
  }
}

// 7. Serigrafía clara y legible en cara inferior (-Z, con margen limpio respecto a las tiras)
for (let i = 0; i < PIN_YS.length; i++) {
  addSerigrafia(col, mats.silkWhite, LEFT_PINS[i], {
    x: -2.95,
    y: PIN_YS[i],
    z: -0.04,
    height: 0.78,
    stroke: 0.11,
    align: "center",
    face: "bot",
  });
  addSerigrafia(col, mats.silkWhite, RIGHT_LABELS[i], {
    x: 2.8,
    y: PIN_YS[i],
    z: -0.04,
    height: 0.78,
    stroke: 0.11,
    align: "center",
    face: "bot",
  });
}
addSerigrafia(col, mats.silkWhite, "A4988", {
  x: 0,
  y: 0.0,
  z: -0.04,
  height: 1.35,
  stroke: 0.18,
  rotZ: Math.PI / 2,
  face: "bot",
});
// Etiqueta pequeña en cara superior (+Z) junto al potenciómetro
addSerigrafia(col, mats.silkWhite, "VREF", {
  x: 0,
  y: 9.15,
  z: PCB_T + 0.04,
  height: 0.9,
  stroke: 0.12,
  face: "top",
});

// ----------------------------------------------------------------------------
// Exportar GLB
// ----------------------------------------------------------------------------
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

for (let i = 0; i < PIN_YS.length; i++) {
  const nL = new THREE.Object3D();
  nL.name = "pin_" + LEFT_PINS[i];
  nL.position.set(-ROW_X, PIN_YS[i], PIN_TIP_Z);
  scene.add(nL);

  const nR = new THREE.Object3D();
  nR.name = "pin_" + RIGHT_PINS[i];
  nR.position.set(ROW_X, PIN_YS[i], PIN_TIP_Z);
  scene.add(nR);
}

const bytes = await exportarGLB(scene, join(dir, "modelo.glb"));
console.log(`driver-a4988: ${(bytes / 1024).toFixed(1)} kB`);
