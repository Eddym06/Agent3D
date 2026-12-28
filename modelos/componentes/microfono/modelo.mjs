// modelos/componentes/microfono/modelo.mjs
// Módulo de sonido con micrófono electret (tipo KY-037/KY-038, PCB roja 15 x 35 x 1,6 mm, LM393, 3296W, 4 pines).
// Unidades: mm, +Z arriba, micrófono electret mirando hacia -Y, pines hacia +Y.

import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import * as THREE from "three";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPlacaPCB,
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
const W = 15.0;
const L = 35.0;
const PINS = ["AO", "GND", "VCC", "DO"];

const base = crearMaterialesElectronica({
  pcbColor: 0x9e1b18,   // Rojo clásico de los módulos KY-037/KY-038
  traceColor: 0xbf2824,
});
base.pcbMask.roughness = 0.48;

const mats = {
  ...base,
  potBlue: new THREE.MeshStandardMaterial({
    name: "potBlue",
    color: 0x1e62b5, // Potenciómetro multivuelta azul 3296W
    roughness: 0.46,
    metalness: 0.04,
  }),
  brass: new THREE.MeshStandardMaterial({
    name: "brass",
    color: 0xc59a45, // Tornillo de latón del potenciómetro multivuelta
    roughness: 0.28,
    metalness: 0.88,
  }),
  ledPwr: new THREE.MeshStandardMaterial({
    name: "led_pwr",
    color: 0xff3b2f,
    emissive: 0x5c0c07,
    emissiveIntensity: 0.4,
    roughness: 0.24,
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
// Mantener <= 12 mallas exactas
mats.darkPlastic = mats.icBlack;
mats.pcbTrace = mats.pcbMask;

function addCaja(col, mat, dx, dy, dz, x, y, z) {
  const g = new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

const body = crearColector();

// 1. Placa roja de 15 x 35 x 1,6 mm con taladro Ø3,0 mm
addPlacaPCB(body, mats, {
  width: W,
  height: L,
  thick: T,
  zBack: 0,
  cornerR: 0.9,
  holes: [{ x: 0, y: 9.2, r: 1.5, padR: 2.25, plated: true }],
});

// 2. Cápsula de micrófono electret Ø9,7 x 6,7 mm mirando hacia -Y
const MIC_Z = T + 4.85;
const MIC_Y_BACK = -15.5;
const MIC_R = 4.85;
const MIC_LEN = 6.7;

const micBody = revolucionZ(
  [
    [0.01, 0.0],
    [MIC_R - 0.15, 0.0],
    [MIC_R, 0.3],
    [MIC_R, MIC_LEN - 0.35],
    [MIC_R - 0.3, MIC_LEN],
    [MIC_R - 0.72, MIC_LEN],
    [MIC_R - 0.72, MIC_LEN - 0.22],
    [0.01, MIC_LEN - 0.22],
  ],
  28
);
micBody.rotateX(Math.PI / 2); // Cara frontal acústica hacia -Y
micBody.translate(0, MIC_Y_BACK, MIC_Z);
body.add(mats.aluminumCap, micBody);

// Disco frontal de fieltro acústico negro en la cara -Y de la cápsula
const felt = new THREE.CircleGeometry(MIC_R - 0.75, 24);
felt.rotateX(Math.PI / 2);
felt.translate(0, MIC_Y_BACK - MIC_LEN + 0.16, MIC_Z);
body.add(mats.cavityDark, felt);

// Anillo sutil de relieve del borde frontal
const rim = new THREE.RingGeometry(MIC_R - 0.78, MIC_R - 0.3, 28);
rim.rotateX(Math.PI / 2);
rim.translate(0, MIC_Y_BACK - MIC_LEN - 0.01, MIC_Z);
body.add(mats.aluminumCap, rim);

// 2 patas metálicas dobladas desde la PCB hasta la trasera de la cápsula electret
for (const sx of [-1.27, 1.27]) {
  const yPad = -12.6;
  addCaja(body, mats.solderSilver, 0.56, 0.56, MIC_Z + 0.5, sx, yPad, (MIC_Z - 0.5) / 2);
  addCaja(body, mats.solderSilver, 0.56, 3.2, 0.56, sx, yPad - 1.6, MIC_Z);
  addSoldadura(body, mats.solderSilver, { x: sx, y: yPad, z: 0, rBase: 0.82, rTop: 0.3, height: 0.68, face: "bot", segs: 10 });
}

// 3. Potenciómetro multivuelta azul 3296W (9,5 x 4,8 x 10,0 mm) con tornillo de latón
const POT_Y = -6.8;
const potBody = cajaRedondeada(9.5, 4.8, 10.0, 0.25, 1);
potBody.translate(0, POT_Y, T + 5.0);
body.add(mats.potBlue, potBody);
// Tornillo de ajuste de latón arriba a la derecha
const screw = cilindro(1.12, 1.12, 1.35, "z", 16);
screw.translate(3.0, POT_Y, T + 10.65);
body.add(mats.brass, screw);
addCaja(body, mats.cavityDark, 1.75, 0.38, 0.16, 3.0, POT_Y, T + 11.3);
// 3 pines soldados detrás del potenciómetro
for (const px of [-2.54, 0, 2.54]) {
  addSoldadura(body, mats.solderSilver, { x: px, y: POT_Y, z: 0, rBase: 0.72, rTop: 0.28, height: 0.64, face: "bot", segs: 8 });
}

// 4. Chip LM393 SOIC-8
addSOIC(body, mats, { pins: 8, x: 0, y: 1.4, z: T, face: "top", rotZ: Math.PI / 2 });

// 5. 2 LED indicadores (PWR rojo, DO verde) y SMD
addLedSMD(body, mats, { x: -4.2, y: 9.2, z: T, face: "top", size: "0805", matLens: mats.ledPwr });
addLedSMD(body, mats, { x: 4.2, y: 9.2, z: T, face: "top", size: "0805", matLens: mats.ledDo });
for (const [rx, ry, rot] of [
  [-4.6, 3.5, Math.PI / 2],
  [4.6, 3.5, Math.PI / 2],
  [-4.6, -0.5, Math.PI / 2],
  [4.6, -0.5, Math.PI / 2],
  [-4.8, -11.2, 0],
  [4.8, -11.2, 0],
]) {
  addResistorSMD(body, mats, { x: rx, y: ry, z: T, face: "top", rotZ: rot, size: "0603" });
}
addCapacitorSMD(body, mats, { x: -4.6, y: -13.5, z: T, face: "top", rotZ: 0, size: "0805" });
addCapacitorSMD(body, mats, { x: 4.6, y: -13.5, z: T, face: "top", rotZ: 0, size: "0805" });

// Vías
for (const [vx, vy] of [[-5.8, 11.8], [5.8, 11.8], [-5.6, -3.5], [5.6, -3.5]]) {
  addVia(body, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.32, rHole: 0.14 });
}

// 6. Cabecera de 4 pines acodada hacia +Y (AO, GND, VCC, DO)
const PAD_Y = 15.5;
const TIP_Y = 26.5;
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
addSerigrafia(body, mats.silkWhite, "AO GND VCC DO", { x: 0, y: 13.0, z: T, height: 0.78, stroke: 0.092 });
addSerigrafia(body, mats.silkWhite, "PWR", { x: -4.2, y: 7.0, z: T, height: 0.7, stroke: 0.085 });
addSerigrafia(body, mats.silkWhite, "DO", { x: 4.2, y: 7.0, z: T, height: 0.7, stroke: 0.085 });
addSerigrafia(body, mats.silkWhite, "LM393", { x: 0, y: 5.5, z: T, height: 0.78, stroke: 0.092 });
addSerigrafia(body, mats.silkWhite, "MIC", { x: 0, y: -10.8, z: T, height: 0.72, stroke: 0.088 });
addSerigrafia(body, mats.silkWhite, "SOUND SENSOR", { x: 0, y: -1.2, z: 0, height: 0.95, stroke: 0.11, face: "bot" });
addSerigrafia(body, mats.silkWhite, "MIC LM393", { x: 0, y: -4.2, z: 0, height: 0.95, stroke: 0.11, face: "bot" });
addSerigrafia(body, mats.silkWhite, "3.3-5V", { x: 0, y: -9.8, z: 0, height: 0.9, stroke: 0.1, face: "bot" });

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
  ["tornillo_1", [0, 9.2, T]],
  ["ojo", [0, MIC_Y_BACK - MIC_LEN, MIC_Z]],
]) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...pos);
  scene.add(m);
}

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK microfono -> modelo.glb");
