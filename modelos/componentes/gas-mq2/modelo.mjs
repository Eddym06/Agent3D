// modelos/componentes/gas-mq2/modelo.mjs
// Módulo sensor de gas y humo MQ-2 (32 x 20 x 1,6 mm, cápsula con malla metálica, LM393, potenciómetro y 4 pines).
// Unidades: mm, +Z arriba, cabecera de 4 pines hacia +X.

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
  addRejillaMetalica,
  cajaRedondeada,
  cilindro,
  revolucionZ,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const T = 1.6;
const W = 32.0;
const H = 20.0;
const PINS = ["VCC", "GND", "DO", "AO"];

const base = crearMaterialesElectronica({
  pcbColor: 0x0f4c85,   // Azul clásico módulo MQ-2
  traceColor: 0x1e6bb5,
});
base.pcbMask.roughness = 0.48;

const mats = {
  ...base,
  bakelite: new THREE.MeshStandardMaterial({
    name: "bakelite",
    color: 0x3b2a22, // Base fenólica marrón oscuro clásica del sensor MQ-2
    roughness: 0.56,
    metalness: 0.04,
  }),
  potBlue: new THREE.MeshStandardMaterial({
    name: "potBlue",
    color: 0x1e62b5, // Potenciómetro trimmer azul
    roughness: 0.46,
    metalness: 0.04,
  }),
  ledPwr: new THREE.MeshStandardMaterial({
    name: "led_pwr",
    color: 0xd9382c,
    emissive: 0x450b07,
    emissiveIntensity: 0.35,
    roughness: 0.25,
    metalness: 0.05,
  }),
  ledDo: new THREE.MeshStandardMaterial({
    name: "led_do",
    color: 0x35c452,
    emissive: 0x0b3a14,
    emissiveIntensity: 0.35,
    roughness: 0.25,
    metalness: 0.05,
  }),
};
// Mantener <= 12 mallas exactas conservando bakelite, potBlue, led_pwr y led_do
mats.grilleMetal = mats.aluminumCap;
mats.darkPlastic = mats.icBlack;
mats.pcbTrace = mats.pcbMask;

function addCaja(col, mat, dx, dy, dz, x, y, z) {
  const g = new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

const body = crearColector();

// 1. Placa PCB de 32 x 20 x 1,6 mm con 4 taladros de esquina Ø2,4 mm
addPlacaPCB(body, mats, {
  width: W,
  height: H,
  thick: T,
  zBack: 0,
  cornerR: 1.4,
  holes: [
    { x: -13.6, y: 7.6, r: 1.2, padR: 1.9, plated: true },
    { x: -13.6, y: -7.6, r: 1.2, padR: 1.9, plated: true },
    { x: 13.6, y: 7.6, r: 1.2, padR: 1.9, plated: true },
    { x: 13.6, y: -7.6, r: 1.2, padR: 1.9, plated: true },
  ],
});

// 2. Cápsula sensora MQ-2 centrada en (-5.2, 0)
const MX = -5.2;
const MY = 0.0;

// Base fenólica escalonada (z de 1,6 a 8,2 mm)
const baseProfile = revolucionZ(
  [
    [0.01, 0.0],
    [8.2, 0.0],
    [8.35, 0.5],
    [8.35, 4.9],
    [8.1, 5.2],
    [7.75, 5.2],
    [7.75, 6.6],
    [7.3, 6.6],
    [0.01, 6.6],
  ],
  28
);
baseProfile.translate(MX, MY, T);
body.add(mats.bakelite, baseProfile);

// Collar metálico inferior brillante (z de 8,2 a 12,4 mm)
const collar = revolucionZ(
  [
    [7.15, 0.0],
    [7.95, 0.0],
    [8.05, 0.4],
    [8.05, 3.8],
    [7.75, 4.2],
    [7.15, 4.2],
  ],
  28
);
collar.translate(MX, MY, T + 6.4);
body.add(mats.aluminumCap, collar);

// Cavidad oscura interior con un cilindro cerámico central (tubo Al2O3) visible tras la rejilla
const cav = cilindro(6.45, 6.45, 7.6, "z", 24);
cav.translate(MX, MY, T + 13.2);
body.add(mats.cavityDark, cav);

const ceramic = cilindro(2.2, 2.2, 5.2, "z", 16);
ceramic.translate(MX, MY, T + 13.5);
body.add(mats.smdCapTan, ceramic);

// Pared cilíndrica calada de malla metálica (aros horizontales + varillas verticales)
const meshR = 7.35;
const meshZ0 = T + 10.6;
const meshZ1 = T + 19.6;
for (let k = 0; k < 6; k++) {
  const zRing = meshZ0 + 0.8 + k * 1.45;
  const band = new THREE.TorusGeometry(meshR, 0.14, 6, 28);
  band.translate(MX, MY, zRing);
  body.add(mats.grilleMetal, band);
}
for (let i = 0; i < 20; i++) {
  const ang = (i / 20) * Math.PI * 2;
  const bar = cilindro(0.14, 0.14, meshZ1 - meshZ0, "z", 6);
  bar.translate(MX + Math.cos(ang) * meshR, MY + Math.sin(ang) * meshR, (meshZ0 + meshZ1) / 2);
  body.add(mats.grilleMetal, bar);
}

// Aro superior cromado de engarce (z ≈ 21,2 a 21,8 mm)
const topRim = revolucionZ(
  [
    [6.55, 0.0],
    [7.65, 0.0],
    [7.75, 0.6],
    [7.75, 1.5],
    [7.35, 1.9],
    [6.55, 1.9],
  ],
  28
);
topRim.translate(MX, MY, T + 18.4);
body.add(mats.aluminumCap, topRim);

// Rejilla tejida superior real con addRejillaMetalica
addRejillaMetalica(body, mats, {
  x: MX,
  y: MY,
  z: T + 19.8,
  radius: 6.72,
  pitch: 0.9,
  wireW: 0.18,
  wireH: 0.14,
  ring: true,
});

// 6 patas pasantes de la cápsula soldadas en la cara trasera (-Z)
for (let i = 0; i < 6; i++) {
  const ang = (i / 6) * Math.PI * 2 + Math.PI / 6;
  const px = MX + Math.cos(ang) * 5.2;
  const py = MY + Math.sin(ang) * 5.2;
  addCaja(body, mats.solderSilver, 0.65, 0.65, 2.0, px, py, 0.8);
  addSoldadura(body, mats.solderSilver, { x: px, y: py, z: 0, rBase: 0.92, rTop: 0.36, height: 0.82, face: "bot", segs: 10 });
}

// 3. Potenciómetro trimmer azul + 2 LED en la cara frontal derecha
const POT_X = 7.4;
const POT_Y = -2.8;
const pot = cajaRedondeada(6.6, 6.6, 4.8, 0.25, 1);
pot.translate(POT_X, POT_Y, T + 2.4);
body.add(mats.potBlue, pot);
const dial = cilindro(2.0, 2.0, 0.35, "z", 16);
dial.translate(POT_X, POT_Y, T + 4.9);
body.add(mats.silkWhite, dial);
addCaja(body, mats.cavityDark, 2.5, 0.55, 0.25, POT_X, POT_Y, T + 5.08);
addCaja(body, mats.cavityDark, 0.55, 2.5, 0.25, POT_X, POT_Y, T + 5.08);

// 2 LED indicadores (rojo PWR, verde DO)
addLedSMD(body, mats, { x: 6.2, y: 5.4, z: T, face: "top", size: "0805", matLens: mats.ledPwr });
addLedSMD(body, mats, { x: 9.8, y: 5.4, z: T, face: "top", size: "0805", matLens: mats.ledDo });
addResistorSMD(body, mats, { x: 6.2, y: 3.1, z: T, face: "top", rotZ: 0, size: "0603" });
addResistorSMD(body, mats, { x: 8.6, y: 3.1, z: T, face: "top", rotZ: 0, size: "0603" });

// 4. Cara trasera (-Z): chip LM393 SOIC-8, resistencias y condensadores SMD
addSOIC(body, mats, { pins: 8, x: 7.4, y: 0.0, z: 0, face: "bot", rotZ: Math.PI / 2 });
addResistorSMD(body, mats, { x: 7.4, y: 5.6, z: 0, face: "bot", rotZ: 0, size: "0805" });
addResistorSMD(body, mats, { x: 7.4, y: -5.6, z: 0, face: "bot", rotZ: 0, size: "0805" });
addCapacitorSMD(body, mats, { x: 3.4, y: -4.2, z: 0, face: "bot", rotZ: Math.PI / 2, size: "0805" });
addCapacitorSMD(body, mats, { x: 3.4, y: 4.2, z: 0, face: "bot", rotZ: Math.PI / 2, size: "0805" });

// Pistas y vías
addPista(body, mats.pcbTrace, [[14.0, 3.81], [10.2, 3.81], [6.2, 5.4]], { z: T, width: 0.35, face: "top" });
addPista(body, mats.pcbTrace, [[14.0, -1.27], [10.2, -1.27], [10.2, 5.4]], { z: T, width: 0.3, face: "top" });
for (const [vx, vy] of [[2.8, 7.6], [2.8, -7.6], [11.6, 0.2]]) {
  addVia(body, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.32, rHole: 0.14 });
}

// 5. Cabecera de 4 pines acodada hacia +X (VCC, GND, DO, AO)
const PAD_X = 14.2;
const PIN_Z = T + 1.27;
const TIP_X = 24.5;
for (let i = 0; i < PINS.length; i++) {
  const py = (1.5 - i) * 2.54; // VCC (+3.81), GND (+1.27), DO (-1.27), AO (-3.81)
  const blk = cajaRedondeada(2.54, 2.46, 2.54, 0.22, 1);
  blk.translate(PAD_X + 2.1, py, PIN_Z);
  body.add(mats.darkPlastic, blk);

  // Pin vertical + tramo horizontal hacia +X + punta piramidal
  addCaja(body, mats.solderSilver, 0.64, 0.64, PIN_Z + 0.5, PAD_X, py, (PIN_Z - 0.5) / 2);
  const hLen = TIP_X - PAD_X - 0.38;
  addCaja(body, mats.solderSilver, hLen, 0.64, 0.64, PAD_X + hLen / 2, py, PIN_Z);
  const tip = new THREE.CylinderGeometry(0.14, 0.44, 0.4, 4, 1, false);
  tip.rotateY(Math.PI / 4);
  tip.rotateZ(-Math.PI / 2);
  const tipNI = tip.toNonIndexed();
  tip.dispose();
  tipNI.computeVertexNormals();
  tipNI.translate(TIP_X - 0.2, py, PIN_Z);
  body.add(mats.solderSilver, tipNI);

  addSoldadura(body, mats.solderSilver, { x: PAD_X, y: py, z: 0, rBase: 0.85, rTop: 0.32, height: 0.72, face: "bot", segs: 10 });
}

// 6. Serigrafía frontal y trasera
addSerigrafia(body, mats.silkWhite, "PWR", { x: 6.2, y: 7.4, z: T, height: 0.82, stroke: 0.1 });
addSerigrafia(body, mats.silkWhite, "DO", { x: 9.8, y: 7.4, z: T, height: 0.82, stroke: 0.1 });
for (let i = 0; i < PINS.length; i++) {
  const py = (1.5 - i) * 2.54;
  addSerigrafia(body, mats.silkWhite, PINS[i], { x: 12.1, y: py, z: T, height: 0.72, stroke: 0.09, align: "right" });
}
addSerigrafia(body, mats.silkWhite, "MQ-2", { x: -5.2, y: 7.6, z: 0, height: 1.8, stroke: 0.18, face: "bot" });
addSerigrafia(body, mats.silkWhite, "GAS SENSOR", { x: -5.2, y: -7.6, z: 0, height: 1.1, stroke: 0.12, face: "bot" });
addSerigrafia(body, mats.silkWhite, "LM393", { x: 7.4, y: 3.4, z: 0, height: 0.88, stroke: 0.1, face: "bot" });

// Escena
const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
for (let i = 0; i < PINS.length; i++) {
  const py = (1.5 - i) * 2.54;
  const n = new THREE.Object3D();
  n.name = `pin_${PINS[i]}`;
  n.position.set(TIP_X, py, PIN_Z);
  pines.add(n);
}
scene.add(pines);

for (const [name, pos] of [
  ["tornillo_1", [-13.6, 7.6, T]],
  ["tornillo_2", [-13.6, -7.6, T]],
  ["tornillo_3", [13.6, 7.6, T]],
  ["tornillo_4", [13.6, -7.6, T]],
  ["ojo", [MX, MY, T + 20.2]],
]) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...pos);
  scene.add(m);
}

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK gas-mq2 -> modelo.glb");
