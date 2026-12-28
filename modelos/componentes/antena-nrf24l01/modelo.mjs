// modelos/componentes/antena-nrf24l01/modelo.mjs
// Módulo de radio 2,4 GHz nRF24L01+ PA+LNA con conector 2x4 macho y antena látigo RP-SMA.
// Unidades: mm. +Z arriba. Origen: centro cara inferior de la PCB (z = 0).

import * as THREE from "three";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPlacaPCB,
  addPista,
  addVia,
  addPadPlano,
  addSerigrafia,
  addSoldadura,
  addQFN,
  addResistorSMD,
  addCapacitorSMD,
  addMarcoSerigrafia,
  revolucionZ,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const HERE = dirname(fileURLToPath(import.meta.url));
const SALIDA = resolve(HERE, "modelo.glb");

// Dimensiones principales (mm)
const W = 41.0;
const H = 15.5;
const T = 1.6;
const Z_BACK = 0;
const Z_TOP = T;

// Materiales: PCB negra mate RF, metal latón RP-SMA, plástico antena goma negra
const baseMats = crearMaterialesElectronica({
  pcbColor: 0x1e2228,
  traceColor: 0x2f3640,
});

const brassMat = new THREE.MeshStandardMaterial({
  name: "brass",
  color: 0xc89d46,
  roughness: 0.26,
  metalness: 0.88,
});

const antennaRubberMat = new THREE.MeshStandardMaterial({
  name: "antennaRubber",
  color: 0x1a1c20,
  roughness: 0.78,
  metalness: 0.04,
});

// Mantener <= 12 mallas totales en el GLB: reutilizar materiales base donde aplique
const mats = {
  ...baseMats,
  brass: brassMat,
  antennaRubber: antennaRubberMat,
};

const col = crearColector();
const colPines = crearColector();

// ============================================================================
// 1. PCB negra RF 41 × 15.5 × 1.6 mm (canto FR-4 + máscara negra en sándwich)
// ============================================================================
addPlacaPCB(col, mats, {
  width: W,
  height: H,
  thick: T,
  zBack: Z_BACK,
  cornerR: 0.8,
  maskThick: 0.045,
  holes: [],
  curveSegs: 6,
});

// Vías de costura de masa perimetrales (dejando huecos donde va la serigrafía)
for (let x = -12.0; x <= 18.0; x += 2.5) {
  const skipTop = x >= 2.0 && x <= 12.5;
  const skipBot = x >= -11.0 && x <= 12.5;
  if (!skipTop) {
    addVia(col, mats, { x, y: 6.7, zBack: Z_BACK, zFront: Z_TOP, rOuter: 0.30, rHole: 0.14, segs: 8 });
  }
  if (!skipBot) {
    addVia(col, mats, { x, y: -6.7, zBack: Z_BACK, zFront: Z_TOP, rOuter: 0.30, rHole: 0.14, segs: 8 });
  }
}
for (const [vx, vy] of [
  [-11.5, 4.2], [-11.5, 0.0], [-11.5, -4.2],
  [2.2, 4.2], [2.2, -4.2],
  [12.5, 4.0], [12.5, -4.0],
  [15.8, 2.5], [15.8, -2.5],
]) {
  addVia(col, mats, { x: vx, y: vy, zBack: Z_BACK, zFront: Z_TOP, rOuter: 0.28, rHole: 0.13, segs: 8 });
}

// ============================================================================
// 2. Cabecera 2×4 macho (2.54 mm pitch) en -X, pines hacia -Z
//    Fila exterior (x=-17.50): GND, CE, SCK, MISO
//    Fila interior (x=-14.96): VCC, CSN, MOSI, IRQ
// ============================================================================
const X_OUT = -17.50;
const X_IN = -14.96;
const Y_ROWS = [3.81, 1.27, -1.27, -3.81];
const PIN_NAMES = [
  ["GND", X_OUT, 3.81, true],
  ["VCC", X_IN, 3.81, false],
  ["CE", X_OUT, 1.27, false],
  ["CSN", X_IN, 1.27, false],
  ["SCK", X_OUT, -1.27, false],
  ["MOSI", X_IN, -1.27, false],
  ["MISO", X_OUT, -3.81, false],
  ["IRQ", X_IN, -3.81, false],
];

// Bloque plástico 2×4 bajo la PCB (z = -2.5..0)
{
  const housing = new THREE.BoxGeometry(5.08, 10.16, 2.5);
  housing.translate((X_OUT + X_IN) / 2, 0, -1.25);
  col.add(mats.darkPlastic, housing);
}

// Pines cuadrados 0.64 mm hacia -Z hasta z = -8.5 mm + menisco soldadura en +Z
for (const [name, px, py, isSquare] of PIN_NAMES) {
  const pinH = 10.4; // desde -8.5 hasta +1.9
  const pin = new THREE.BoxGeometry(0.64, 0.64, pinH);
  pin.translate(px, py, -8.5 + pinH / 2);
  col.add(mats.solderSilver, pin);

  // Pad superior (pad cuadrado en GND pin 1 para orientación inequívoca)
  if (isSquare) {
    addPadPlano(col, mats.solderSilver, { x: px, y: py, z: Z_TOP, w: 1.85, h: 1.85, face: "top" });
    addPadPlano(col, mats.solderSilver, { x: px, y: py, z: Z_BACK, w: 1.85, h: 1.85, face: "bot" });
  } else {
    const padTop = new THREE.CircleGeometry(0.92, 12);
    padTop.translate(px, py, Z_TOP + 0.024);
    col.add(mats.solderSilver, padTop);
    const padBot = new THREE.CircleGeometry(0.92, 12);
    padBot.rotateX(Math.PI);
    padBot.translate(px, py, Z_BACK - 0.024);
    col.add(mats.solderSilver, padBot);
  }

  // Soldadura cóncava en cara superior (+Z)
  addSoldadura(col, mats.solderSilver, { x: px, y: py, z: Z_TOP, face: "top", rBase: 0.72, rTop: 0.36, height: 0.62, segs: 10 });
}

// Marco serigrafía del conector 2×4 y rótulo pin 1
addMarcoSerigrafia(col, mats.silkWhite, {
  x: (X_OUT + X_IN) / 2,
  y: 0,
  w: 5.5,
  h: 10.6,
  z: Z_TOP,
  r: 0.3,
  stroke: 0.14,
  face: "top",
});

// ============================================================================
// 3. Chip principal nRF24L01+ (QFN-20, 4 × 4 mm) + Cristal SMD 16.000 MHz
// ============================================================================
addQFN(col, mats, {
  x: -4.2,
  y: -1.4,
  z: Z_TOP,
  size: 4.0,
  h: 0.85,
  perSide: 5,
  pitch: 0.5,
  face: "top",
});
// Punto blanco de pin 1 sobre el chip nRF24L01+
{
  const dot = new THREE.CircleGeometry(0.28, 10);
  dot.translate(-4.2 - 1.35, -1.4 + 1.35, Z_TOP + 0.87);
  col.add(mats.silkWhite, dot);
}

// Cristal SMD 16.000 MHz (caja metálica 3.2 × 2.5 × 0.75 mm)
{
  const xtalX = -4.2;
  const xtalY = 3.3;
  const xtalBase = new THREE.BoxGeometry(3.3, 2.6, 0.25);
  xtalBase.translate(xtalX, xtalY, Z_TOP + 0.125);
  col.add(mats.darkPlastic, xtalBase);

  const xtalCan = new THREE.BoxGeometry(3.1, 2.4, 0.52);
  xtalCan.translate(xtalX, xtalY, Z_TOP + 0.51);
  col.add(mats.aluminumCap, xtalCan);

  for (const [dx, dy] of [[-1.1, -0.9], [1.1, -0.9], [-1.1, 0.9], [1.1, 0.9]]) {
    addPadPlano(col, mats.solderSilver, { x: xtalX + dx, y: xtalY + dy, z: Z_TOP, w: 0.9, h: 0.65, face: "top" });
  }
}

// ============================================================================
// 4. Front-End RFX2401C (PA+LNA, QFN-16, 3 × 3 mm) + Red de adaptación LC
// ============================================================================
addQFN(col, mats, {
  x: 7.4,
  y: -0.4,
  z: Z_TOP,
  size: 3.0,
  h: 0.75,
  perSide: 4,
  pitch: 0.5,
  face: "top",
});
{
  const dot = new THREE.CircleGeometry(0.24, 10);
  dot.translate(7.4 - 1.0, -0.4 + 1.0, Z_TOP + 0.77);
  col.add(mats.silkWhite, dot);
}

// Inductores / condensadores SMD (0603 y 0402)
const smdCaps = [
  [-9.8, 4.2, 0], [-9.8, 2.2, 0], [-9.8, -1.8, 0], [-9.8, -4.0, 0],
  [-0.5, -4.2, Math.PI / 2], [0.8, -2.5, Math.PI / 2], [1.2, 1.5, 0],
  [3.6, -1.2, 0], [3.6, 0.8, 0], [7.4, 3.3, 0], [7.4, -3.5, 0],
  [11.6, 0.0, 0], [13.2, 1.4, Math.PI / 2], [13.2, -1.4, Math.PI / 2],
];
for (const [cx, cy, rot] of smdCaps) {
  addCapacitorSMD(col, mats, { x: cx, y: cy, z: Z_TOP, l: 1.6, w: 0.8, h: 0.7, rotZ: rot, face: "top" });
}

const smdRes = [
  [-8.0, 1.4, Math.PI / 2], [-8.0, -2.2, Math.PI / 2],
  [4.8, 2.8, 0], [4.8, -3.0, 0], [10.4, 2.8, Math.PI / 2],
];
for (const [rx, ry, rot] of smdRes) {
  addResistorSMD(col, mats, { x: rx, y: ry, z: Z_TOP, l: 1.6, w: 0.8, h: 0.5, rotZ: rot, face: "top" });
}

// Pista microstrip RF de 50 Ω hacia el conector RP-SMA + pistas SPI
addPista(col, mats.pcbTrace, [[-14.96, 3.81], [-11.5, 3.81], [-10.0, 3.2], [-6.5, 3.2]], { z: Z_TOP, width: 0.35, face: "top" });
addPista(col, mats.pcbTrace, [[-14.96, 1.27], [-11.5, 1.27], [-7.5, 0.0], [-6.2, -0.5]], { z: Z_TOP, width: 0.24, face: "top" });
addPista(col, mats.pcbTrace, [[-14.96, -1.27], [-11.5, -1.27], [-6.2, -1.4]], { z: Z_TOP, width: 0.24, face: "top" });
addPista(col, mats.pcbTrace, [[-14.96, -3.81], [-11.5, -3.81], [-6.2, -2.8]], { z: Z_TOP, width: 0.24, face: "top" });
addPista(col, mats.pcbTrace, [[-2.2, -1.4], [1.2, -1.4], [3.6, -1.2], [5.9, -0.8]], { z: Z_TOP, width: 0.38, face: "top" });
addPista(col, mats.pcbTrace, [[8.9, -0.4], [11.6, 0.0], [14.5, 0.0], [19.8, 0.0]], { z: Z_TOP, width: 0.65, face: "top" });

// Pistas cara inferior (-Z)
addPista(col, mats.pcbTrace, [[-17.5, 3.81], [-12.5, 3.81], [-10.0, 5.2], [10.0, 5.2]], { z: Z_BACK, width: 0.45, face: "bot" });
addPista(col, mats.pcbTrace, [[-17.5, -1.27], [-12.0, -1.27], [-6.5, -3.5]], { z: Z_BACK, width: 0.26, face: "bot" });
addPista(col, mats.pcbTrace, [[-17.5, -3.81], [-12.0, -3.81], [-5.5, -4.8]], { z: Z_BACK, width: 0.26, face: "bot" });

// ============================================================================
// 5. Conector RP-SMA hembra de borde en +X + Codo articulado + Antena látigo
// ============================================================================
const SMA_BASE_X = W / 2; // 20.5 mm
const SMA_Z = T / 2;      // 0.8 mm

// Patas de montaje de borde (4 dedos de latón abrazando la PCB)
for (const sy of [-2.4, 2.4]) {
  for (const sz of [Z_TOP + 0.48, Z_BACK - 0.48]) {
    const leg = new THREE.BoxGeometry(4.2, 1.35, 0.96);
    leg.translate(SMA_BASE_X - 2.1, sy, sz);
    col.add(mats.brass, leg);
  }
}

// Brida cuadrada de latón en el borde x = 20.5..22.1
{
  const flange = new THREE.BoxGeometry(1.6, 6.3, 6.3);
  flange.translate(SMA_BASE_X + 0.8, 0, SMA_Z);
  col.add(mats.brass, flange);
}

// Barril cilíndrico horizontal RP-SMA (eje X)
{
  const barrel = new THREE.CylinderGeometry(3.15, 3.15, 7.6, 20);
  barrel.rotateZ(Math.PI / 2);
  barrel.translate(SMA_BASE_X + 5.4, 0, SMA_Z);
  col.add(mats.brass, barrel);

  // Tuerca hexagonal de la antena acoplada
  const nut = new THREE.CylinderGeometry(4.5, 4.5, 5.2, 6);
  nut.rotateZ(Math.PI / 2);
  nut.translate(SMA_BASE_X + 8.6, 0, SMA_Z);
  col.add(mats.brass, nut);
}

// Base articulada de goma negra (eje X -> codo 90° -> antena vertical +Z)
{
  const swivelX = SMA_BASE_X + 12.2;
  const collarProfile = [
    [0.01, -2.6],
    [4.0, -2.6],
    [4.35, -2.1],
    [4.35, -1.3],
    [4.02, -1.0],
    [4.35, -0.7],
    [4.35, 0.7],
    [4.02, 1.0],
    [4.35, 1.3],
    [4.35, 2.2],
    [4.0, 2.6],
    [0.01, 2.6],
  ];
  const collar = revolucionZ(collarProfile, 20);
  collar.rotateY(Math.PI / 2);
  collar.translate(swivelX, 0, SMA_Z);
  col.add(mats.antennaRubber, collar);

  const jointX = swivelX + 2.8; // x = 35.5 (Wait: 20.5 + 12.2 + 2.8 = 35.5)
  const knuckle = new THREE.SphereGeometry(4.1, 16, 12);
  knuckle.translate(jointX, 0, SMA_Z + 1.2);
  col.add(mats.antennaRubber, knuckle);

  // Antena látigo vertical (+Z) con perfil torneado suave (revolucionZ)
  const antProfile = [
    [0.01, 0.0],
    [4.4, 0.0],
    [4.6, 1.5],
    [4.6, 14.0],
    [4.2, 16.0],
    [4.1, 30.0],
    [3.8, 52.0],
    [3.2, 74.0],
    [2.6, 86.0],
    [2.2, 89.5],
    [1.3, 91.2],
    [0.01, 92.0],
  ];
  const antGeom = revolucionZ(antProfile, 22);
  antGeom.translate(jointX, 0, SMA_Z + 8.0);
  col.add(mats.antennaRubber, antGeom);

  // Anillo de unión metálico en la base del látigo
  const ring = cilindro(4.5, 4.5, 1.4, "z", 18);
  ring.translate(jointX, 0, SMA_Z + 7.2);
  col.add(mats.brass, ring);

  // Tramo corto entre rótula y anillo
  const stem = cilindro(4.0, 4.1, 6.2, "z", 16);
  stem.translate(jointX, 0, SMA_Z + 4.1);
  col.add(mats.antennaRubber, stem);
}

// ============================================================================
// 6. Serigrafía clara y sin solapes
// ============================================================================
addSerigrafia(col, mats.silkWhite, "NRF24L01+", { x: -4.2, y: -5.9, z: Z_TOP, height: 1.25, stroke: 0.14, face: "top" });
addSerigrafia(col, mats.silkWhite, "PA+LNA", { x: 7.4, y: 5.9, z: Z_TOP, height: 1.25, stroke: 0.14, face: "top" });
addSerigrafia(col, mats.silkWhite, "2.4GHZ", { x: 7.4, y: -5.9, z: Z_TOP, height: 1.15, stroke: 0.13, face: "top" });
addSerigrafia(col, mats.silkWhite, "16M", { x: -4.2, y: 3.3, z: Z_TOP + 0.78, height: 0.85, stroke: 0.10, face: "top" });
addSerigrafia(col, mats.silkWhite, "2401", { x: 7.4, y: -0.4, z: Z_TOP + 0.76, height: 0.62, stroke: 0.08, face: "top" });

// Serigrafía cara inferior: nombres de pines del conector 2×4 y aviso 3.3V
addSerigrafia(col, mats.silkWhite, "GND VCC", { x: -9.5, y: 3.81, z: Z_BACK, height: 0.82, stroke: 0.095, face: "bot" });
addSerigrafia(col, mats.silkWhite, "CE  CSN", { x: -9.5, y: 1.27, z: Z_BACK, height: 0.82, stroke: 0.095, face: "bot" });
addSerigrafia(col, mats.silkWhite, "SCK MOSI", { x: -9.2, y: -1.27, z: Z_BACK, height: 0.82, stroke: 0.095, face: "bot" });
addSerigrafia(col, mats.silkWhite, "MISO IRQ", { x: -9.2, y: -3.81, z: Z_BACK, height: 0.82, stroke: 0.095, face: "bot" });

addSerigrafia(col, mats.silkWhite, "VCC 3.3V", { x: 5.5, y: 3.0, z: Z_BACK, height: 1.15, stroke: 0.13, face: "bot" });
addSerigrafia(col, mats.silkWhite, "RF24 PA+LNA", { x: 5.5, y: 0.0, z: Z_BACK, height: 1.20, stroke: 0.13, face: "bot" });
addSerigrafia(col, mats.silkWhite, "NO 5V VCC", { x: 5.5, y: -3.0, z: Z_BACK, height: 1.05, stroke: 0.11, face: "bot" });

// ============================================================================
// 7. Montaje del grafo Three.js + nodos vacíos pin_NOMBRE + marca
// ============================================================================
const scene = new THREE.Scene();
scene.add(col.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
for (const [name, px, py] of PIN_NAMES) {
  const n = new THREE.Object3D();
  n.name = `pin_${name}`;
  n.position.set(px, py, -8.5);
  pines.add(n);
}
scene.add(pines);

const mAnt = new THREE.Object3D();
mAnt.name = "antena_sma";
mAnt.position.set(SMA_BASE_X, 0, SMA_Z);
scene.add(mAnt);

await exportarGLB(scene, SALIDA);
console.log("OK antena-nrf24l01 -> modelo.glb");
