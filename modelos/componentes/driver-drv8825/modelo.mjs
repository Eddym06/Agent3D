// modelos/componentes/driver-drv8825/modelo.mjs
// Módulo driver paso a paso DRV8825 (StepStick 15.24 x 20.32 mm, PCB morada) con potenciómetro VREF, 2×8 pines y disipador.
// Unidades: mm, +Z arriba, origen en centro de la cara inferior de la PCB.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  cajaRedondeada,
  cilindro,
  addPlacaPCB,
  addPista,
  addSerigrafia,
  addTiraPinesColumna,
  addResistorSMD,
  addCapacitorSMD,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const PCB_W = 15.24;
const PCB_H = 20.32;
const PCB_T = 1.6;

const ROW_X = 6.35;
const PIN_YS = [8.89, 6.35, 3.81, 1.27, -1.27, -3.81, -6.35, -8.89];
const LEFT_PINS = ["EN", "M0", "M1", "M2", "RST", "SLP", "STEP", "DIR"];
const RIGHT_PINS = ["VMOT", "GND", "B2", "B1", "A1", "A2", "FLT", "GND2"];
const RIGHT_LABELS = ["VMOT", "GND", "B2", "B1", "A1", "A2", "FLT", "GND"];
const PIN_TIP_Z = -8.5;

// Materiales (10 en total <= 12)
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({
    name: "pcbMask",
    color: 0x4b1d6e, // morado clásico DRV8825
    roughness: 0.44,
    metalness: 0.08,
  }),
  pcbTrace: new THREE.MeshStandardMaterial({
    name: "pcbTrace",
    color: 0x6b2f99,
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
    color: 0xc8ced6, // disipador de aluminio anodizado plateado que contrasta con PCB morada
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

// 1. PCB sándwich FR-4 + máscara morada con 16 taladros de pin
const holes = [];
for (const py of PIN_YS) {
  holes.push({ x: -ROW_X, y: py, r: 0.52, padR: 0.82, plated: false });
  holes.push({ x: ROW_X, y: py, r: 0.52, padR: 0.82, plated: false });
}
addPlacaPCB(col, mats, {
  width: PCB_W,
  height: PCB_H,
  thick: PCB_T,
  zBack: 0,
  cornerR: 0.4,
  holes,
  curveSegs: 4,
});

// 2. Tiras macho 2x8 hacia -Z
addTiraPinesColumna(col, mats, {
  count: 8, pitch: 2.54, x: -ROW_X, yTop: 8.89,
  zBoardBack: 0, zBoardFront: PCB_T, pinLen: Math.abs(PIN_TIP_Z), padR: 0.8, solderSegs: 8,
});
addTiraPinesColumna(col, mats, {
  count: 8, pitch: 2.54, x: ROW_X, yTop: 8.89,
  zBoardBack: 0, zBoardFront: PCB_T, pinLen: Math.abs(PIN_TIP_Z), padR: 0.8, solderSegs: 8,
});

// 3. Chip DRV8825 HTSSOP-28 bajo el disipador (centro desplazado ligeramente hacia +Y)
const CHIP_Y = 1.6;
const chip = cajaRedondeada(4.6, 9.7, 0.9, 0.12, 1);
chip.translate(0, CHIP_Y, PCB_T + 0.45);
col.add(mats.icBlack, chip);

// 4. Disipador de aluminio de aletas (9.0 x 9.0 x 5.2 mm) sobre cinta térmica
const padTermico = new THREE.BoxGeometry(8.8, 8.8, 0.25);
padTermico.translate(0, CHIP_Y, PCB_T + 1.025);
col.add(mats.darkPlastic, padTermico);

const hsBase = new THREE.BoxGeometry(9.0, 9.0, 1.35);
hsBase.translate(0, CHIP_Y, PCB_T + 1.15 + 0.675);
col.add(mats.aluminumCap, hsBase);

const FIN_COUNT = 5;
const FIN_W = 0.85;
const FIN_H = 3.85;
const finSpan = 9.0 - FIN_W;
for (let i = 0; i < FIN_COUNT; i++) {
  const fx = -finSpan / 2 + (i * finSpan) / (FIN_COUNT - 1);
  const fin = cajaRedondeada(FIN_W, 9.0, FIN_H, 0.08, 1);
  fin.translate(fx, CHIP_Y, PCB_T + 2.5 + FIN_H / 2);
  col.add(mats.aluminumCap, fin);
}

// 5. Potenciómetro VREF (situado hacia el extremo -Y en el DRV8825, distinto del A4988)
const POT_Y = -6.6;
const potBase = cajaRedondeada(3.6, 3.6, 1.2, 0.14, 1);
potBase.translate(0, POT_Y, PCB_T + 0.6);
col.add(mats.darkPlastic, potBase);

const potCollar = cilindro(1.35, 1.35, 0.55, 16);
potCollar.rotateX(Math.PI / 2);
potCollar.translate(0, POT_Y, PCB_T + 1.2 + 0.275);
col.add(mats.solderSilver, potCollar);

// Ranura Phillips en el tornillo del potenciómetro
const slot1 = new THREE.BoxGeometry(1.75, 0.34, 0.16);
slot1.translate(0, POT_Y, PCB_T + 1.78);
col.add(mats.cavityDark, slot1);
const slot2 = new THREE.BoxGeometry(0.34, 1.75, 0.16);
slot2.translate(0, POT_Y, PCB_T + 1.78);
col.add(mats.cavityDark, slot2);

// 6. Resistencias de sensado R100 (0.100 ohm) y condensadores MLCC de desacoplo
addResistorSMD(col, mats, { x: 4.0, y: 7.4, z: PCB_T, rotZ: Math.PI / 2, size: "1206" });
addResistorSMD(col, mats, { x: -4.0, y: 7.4, z: PCB_T, rotZ: Math.PI / 2, size: "1206" });
for (const [cx, cy] of [[-4.0, -4.6], [4.0, -4.6], [-2.2, 8.2], [2.2, 8.2]]) {
  addCapacitorSMD(col, mats, { x: cx, y: cy, z: PCB_T, rotZ: 0, size: "0805" });
}
for (const [rx, ry] of [[-3.6, -7.8], [3.6, -7.8]]) {
  addResistorSMD(col, mats, { x: rx, y: ry, z: PCB_T, rotZ: 0, size: "0603" });
}

// 7. Pistas visibles bajo máscara
for (let i = 0; i < 8; i++) {
  const py = PIN_YS[i];
  addPista(col, mats.pcbTrace, [[-5.2, py], [-2.5, py * 0.55]], { z: PCB_T, width: 0.24, face: "top" });
  addPista(col, mats.pcbTrace, [[5.2, py], [2.5, py * 0.55]], { z: PCB_T, width: 0.28, face: "top" });
}
addPista(col, mats.pcbTrace, [[-5.2, -3.81], [0, -3.81], [0, 6.35], [5.2, 6.35]], { z: 0, width: 0.42, face: "bot" });

// 8. Serigrafía funcional (cara superior: VREF; cara inferior: los 16 pines + DRV8825)
addSerigrafia(col, mats.silkWhite, "VREF", {
  x: 0, y: -9.1, z: PCB_T, height: 0.78, stroke: 0.10, face: "top",
});

for (let i = 0; i < 8; i++) {
  addSerigrafia(col, mats.silkWhite, LEFT_PINS[i], {
    x: -3.2, y: PIN_YS[i], z: 0, height: 0.78, stroke: 0.10, align: "center", face: "bot",
  });
  addSerigrafia(col, mats.silkWhite, RIGHT_LABELS[i], {
    x: 3.0, y: PIN_YS[i], z: 0, height: 0.78, stroke: 0.10, align: "center", face: "bot",
  });
}
addSerigrafia(col, mats.silkWhite, "DRV8825", {
  x: 0, y: 0, z: 0, height: 1.15, stroke: 0.14, rotZ: Math.PI / 2, face: "bot",
});

// 9. Escena, nodos y exportación
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

for (let i = 0; i < 8; i++) {
  const nL = new THREE.Object3D();
  nL.name = `pin_${LEFT_PINS[i]}`;
  nL.position.set(-ROW_X, PIN_YS[i], PIN_TIP_Z);
  scene.add(nL);

  const nR = new THREE.Object3D();
  nR.name = `pin_${RIGHT_PINS[i]}`;
  nR.position.set(ROW_X, PIN_YS[i], PIN_TIP_Z);
  scene.add(nR);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
