// modelos/componentes/llama/modelo.mjs
// Módulo detector de llama infrarrojo (PCB 14 x 32 x 1,6 mm, YG1006 Ø5 mm negro, LM393, potenciómetro, 4 pines).
// Unidades: mm, +Z arriba, fototransistor IR hacia -Y, pines hacia +Y.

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
  revolucionZ,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const T = 1.6;
const W = 14.0;
const L = 32.0;
const PINS = ["VCC", "GND", "DO", "AO"];

const base = crearMaterialesElectronica({
  pcbColor: 0x0f4c85,   // Azul clásico módulo comparador LM393
  traceColor: 0x1e6bb5,
});
base.pcbMask.roughness = 0.48;

const mats = {
  ...base,
  potBlue: new THREE.MeshStandardMaterial({
    name: "potBlue",
    color: 0x1e62b5, // Potenciómetro trimmer azul
    roughness: 0.46,
    metalness: 0.04,
  }),
  irEpoxy: new THREE.MeshStandardMaterial({
    name: "irEpoxy",
    color: 0x191622, // Epoxi negro-violáceo brillante típico de fotodiodo IR 940 nm
    roughness: 0.16,
    metalness: 0.08,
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
// Unificar materiales no críticos para mantener <= 12 mallas exactas
mats.darkPlastic = mats.icBlack;
mats.pcbTrace = mats.pcbMask;

function addCaja(col, mat, dx, dy, dz, x, y, z) {
  const g = new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

const body = crearColector();

// 1. Placa PCB de 14 x 32 x 1,6 mm con taladro Ø3 mm
addPlacaPCB(body, mats, {
  width: W,
  height: L,
  thick: T,
  zBack: 0,
  cornerR: 0.9,
  holes: [{ x: 0, y: 7.5, r: 1.5, padR: 2.25, plated: true }],
});

// 2. Fototransistor / fotodiodo IR negro de 5 mm (YG1006) tumbado hacia -Y
const IR_Z = T + 2.5;
const irPts = [
  [0.01, 0.0],
  [2.85, 0.0],
  [2.85, 0.95],
  [2.5, 0.95],
  [2.5, 5.8],
  [2.35, 6.6],
  [1.95, 7.4],
  [1.3, 8.0],
  [0.55, 8.35],
  [0.01, 8.45],
];
const irBulb = revolucionZ(irPts, 24);
irBulb.rotateX(Math.PI / 2); // Punta hacia -Y
irBulb.translate(0, -16.8, IR_Z);
body.add(mats.irEpoxy, irBulb);

// 2 patas metálicas dobladas desde la PCB hasta la cápsula IR
for (const sx of [-1.27, 1.27]) {
  const yPad = -13.0;
  // Tramo vertical desde la cara inferior hasta IR_Z
  addCaja(body, mats.solderSilver, 0.52, 0.52, IR_Z + 0.5, sx, yPad, (IR_Z - 0.5) / 2);
  // Tramo horizontal hasta la base de la cápsula
  addCaja(body, mats.solderSilver, 0.52, 3.85, 0.52, sx, yPad - 1.92, IR_Z);
  // Menisco de soldadura en el dorso
  addSoldadura(body, mats.solderSilver, { x: sx, y: yPad, z: 0, rBase: 0.8, rTop: 0.3, height: 0.68, face: "bot", segs: 10 });
}

// 3. Chip LM393 SOIC-8
addSOIC(body, mats, { pins: 8, x: 0, y: 0.2, z: T, face: "top", rotZ: Math.PI / 2 });

// 4. Potenciómetro trimmer azul (3362/3296)
const POT_Y = -7.4;
const pot = cajaRedondeada(6.8, 6.8, 4.8, 0.25, 1);
pot.translate(0, POT_Y, T + 2.4);
body.add(mats.potBlue, pot);
const dial = cilindro(2.05, 2.05, 0.35, "z", 16);
dial.translate(0, POT_Y, T + 4.9);
body.add(mats.silkWhite, dial);
addCaja(body, mats.cavityDark, 2.6, 0.55, 0.25, 0, POT_Y, T + 5.08);
addCaja(body, mats.cavityDark, 0.55, 2.6, 0.25, 0, POT_Y, T + 5.08);

// 5. 2 LED indicadores (PWR rojo, DO verde) y SMD
addLedSMD(body, mats, { x: -3.8, y: 7.5, z: T, face: "top", size: "0805", matLens: mats.ledPwr });
addLedSMD(body, mats, { x: 3.8, y: 7.5, z: T, face: "top", size: "0805", matLens: mats.ledDo });
for (const [rx, ry, rot] of [
  [-4.4, 2.5, Math.PI / 2],
  [4.4, 2.5, Math.PI / 2],
  [-4.4, -1.2, Math.PI / 2],
  [4.4, -1.2, Math.PI / 2],
  [-4.6, -11.5, 0],
  [4.6, -11.5, 0],
]) {
  addResistorSMD(body, mats, { x: rx, y: ry, z: T, face: "top", rotZ: rot, size: "0603" });
}
addCapacitorSMD(body, mats, { x: -4.6, y: -13.8, z: T, face: "top", rotZ: 0, size: "0805" });
addCapacitorSMD(body, mats, { x: 4.6, y: -13.8, z: T, face: "top", rotZ: 0, size: "0805" });

// Vías
for (const [vx, vy] of [[-5.4, 9.6], [5.4, 9.6], [-5.2, -4.0], [5.2, -4.0]]) {
  addVia(body, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.32, rHole: 0.14 });
}

// 6. Cabecera de 4 pines acodada hacia +Y (VCC, GND, DO, AO)
const PAD_Y = 14.0;
const TIP_Y = 25.0;
const PIN_Z = T + 1.27;
for (let i = 0; i < PINS.length; i++) {
  const px = (i - 1.5) * 2.54;
  const blk = cajaRedondeada(2.46, 2.54, 2.54, 0.22, 1);
  blk.translate(px, PAD_Y + 2.1, PIN_Z);
  body.add(mats.darkPlastic, blk);

  addCaja(body, mats.solderSilver, 0.64, 0.64, PIN_Z + 0.5, px, PAD_Y, (PIN_Z - 0.5) / 2);
  const hLen = TIP_Y - PAD_Y - 0.38;
  addCaja(body, mats.solderSilver, 0.64, hLen, 0.64, px, PAD_Y + hLen / 2, PIN_Z);
  const tip = new THREE.CylinderGeometry(0.14, 0.44, 0.4, 4, 1, false);
  tip.rotateY(Math.PI / 4);
  tip.rotateX(Math.PI / 2);
  const tipNI = tip.toNonIndexed();
  tip.dispose();
  tipNI.computeVertexNormals();
  tipNI.translate(px, TIP_Y - 0.2, PIN_Z);
  body.add(mats.solderSilver, tipNI);

  addSoldadura(body, mats.solderSilver, { x: px, y: PAD_Y, z: 0, rBase: 0.85, rTop: 0.32, height: 0.72, face: "bot", segs: 10 });
}

// 7. Serigrafía frontal y trasera
addSerigrafia(body, mats.silkWhite, "VCC GND DO AO", { x: 0, y: 11.6, z: T, height: 0.8, stroke: 0.095 });
addSerigrafia(body, mats.silkWhite, "PWR", { x: -3.8, y: 5.7, z: T, height: 0.7, stroke: 0.085 });
addSerigrafia(body, mats.silkWhite, "DO", { x: 3.8, y: 5.7, z: T, height: 0.7, stroke: 0.085 });
addSerigrafia(body, mats.silkWhite, "LM393", { x: 0, y: 3.8, z: T, height: 0.76, stroke: 0.09 });
addSerigrafia(body, mats.silkWhite, "FLAME SENSOR", { x: 0, y: -1.2, z: 0, height: 0.95, stroke: 0.11, face: "bot" });
addSerigrafia(body, mats.silkWhite, "YG1006", { x: 0, y: -4.2, z: 0, height: 1.0, stroke: 0.11, face: "bot" });
addSerigrafia(body, mats.silkWhite, "3.3-5V", { x: 0, y: -7.2, z: 0, height: 0.9, stroke: 0.1, face: "bot" });

// Escena
const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
for (let i = 0; i < PINS.length; i++) {
  const n = new THREE.Object3D();
  n.name = `pin_${PINS[i]}`;
  n.position.set((i - 1.5) * 2.54, TIP_Y, PIN_Z);
  pines.add(n);
}
scene.add(pines);

for (const [name, pos] of [
  ["tornillo_1", [0, 7.5, T]],
  ["ojo", [0, -25.2, IR_Z]],
]) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...pos);
  scene.add(m);
}

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK llama -> modelo.glb");
