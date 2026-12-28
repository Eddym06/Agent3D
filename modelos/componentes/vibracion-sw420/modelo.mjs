// modelos/componentes/vibracion-sw420/modelo.mjs
// Módulo sensor de vibración SW-420 con comparador LM393 (PCB 14 × 32 × 1,6 mm, 3 pines).
// Unidades: mm, +Z arriba, cápsula SW-420 en -Y, cabecera de 3 pines hacia +Y.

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
const PINS = ["VCC", "GND", "DO"];

const base = crearMaterialesElectronica({
  pcbColor: 0x0f4c85,
  traceColor: 0x1e6bb5,
});
base.pcbMask.roughness = 0.48;

const mats = {
  ...base,
  potBlue: new THREE.MeshStandardMaterial({
    name: "potBlue",
    color: 0x1e62b5,
    roughness: 0.46,
    metalness: 0.04,
  }),
  swBody: new THREE.MeshStandardMaterial({
    name: "swBody",
    color: 0x1d88d0, // Funda termorretráctil azul brillante característica del SW-420
    roughness: 0.24,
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
// Unificar solo darkPlastic para mantener 12 mallas exactas (con smdCapTan ocre real)
mats.darkPlastic = mats.icBlack;

function addCaja(col, mat, dx, dy, dz, x, y, z) {
  const g = new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

const body = crearColector();

// 1. Placa PCB de 14 × 32 × 1,6 mm con taladro Ø3 mm
addPlacaPCB(body, mats, {
  width: W,
  height: L,
  thick: T,
  zBack: 0,
  cornerR: 0.9,
  holes: [{ x: 0, y: 7.5, r: 1.5, padR: 2.25, plated: true }],
});

// 2. Cápsula cilíndrica SW-420 montada transversalmente en el extremo -Y
const SW_Y = -13.6;
const SW_Z = T + 2.25;
const swPts = [
  [0.01, -4.95],
  [2.10, -4.95],
  [2.25, -4.65],
  [2.25, 4.65],
  [2.10, 4.95],
  [0.01, 4.95],
];
const swCyl = revolucionZ(swPts, 24);
swCyl.rotateY(Math.PI / 2); // Orientar eje del cilindro a lo largo de X
swCyl.translate(0, SW_Y, SW_Z);
body.add(mats.swBody, swCyl);

// Anillos de epoxi oscuro en los dos extremos sellados de la cápsula
for (const sx of [-4.98, 4.98]) {
  const cap = cilindro(2.08, 2.08, 0.34, "x", 20);
  cap.translate(sx, SW_Y, SW_Z);
  body.add(mats.icBlack, cap);
}

// Dos terminales axiales doblados hacia abajo a pads interiores de la PCB
for (const side of [-1, 1]) {
  const xPad = side * 5.75;
  const yPad = -11.4;
  // Sale axialmente del cilindro, dobla hacia +Y con codo continuo y baja al pad
  addCaja(body, mats.solderSilver, 0.85, 0.52, 0.52, side * 5.38, SW_Y, SW_Z);
  addCaja(body, mats.solderSilver, 0.52, Math.abs(yPad - SW_Y) + 0.52, 0.52, xPad, (SW_Y + yPad) / 2, SW_Z);
  addCaja(body, mats.solderSilver, 0.52, 0.52, SW_Z + 0.76, xPad, yPad, (SW_Z - 0.24) / 2);
  // Pad superior
  const pad = cilindro(0.72, 0.72, 0.06, "z", 12);
  pad.translate(xPad, yPad, T + 0.025);
  body.add(mats.solderSilver, pad);
  // Menisco inferior
  addSoldadura(body, mats.solderSilver, { x: xPad, y: yPad, z: 0, rBase: 0.78, rTop: 0.28, height: 0.65, face: "bot", segs: 10 });
}

// 3. Pistas de cobre bajo máscara
for (const [pts, w] of [
  [[[-5.75, -11.4], [-4.8, -11.4], [-4.8, -2.5], [-2.5, -1.0]], 0.32],
  [[[5.75, -11.4], [4.8, -11.4], [4.8, 2.5], [2.5, 2.5]], 0.32],
  [[[-2.54, 14.0], [-2.54, 11.0], [-5.2, 9.6], [-5.2, 2.5], [-2.5, 2.5]], 0.34],
  [[[0.0, 14.0], [0.0, 11.4], [-3.8, 10.2]], 0.32],
  [[[2.54, 14.0], [2.54, 10.8], [3.8, 9.8], [3.8, 7.5]], 0.32],
  [[[-3.8, 7.5], [-3.8, 4.4], [-4.4, 2.6]], 0.26],
  [[[3.8, 7.5], [3.8, 4.4], [4.4, 2.6]], 0.26],
]) {
  addPista(body, mats.pcbTrace, pts, { width: w, z: T, face: "top" });
}
for (const [pts, w] of [
  [[[-2.54, 14.0], [-2.54, 6.2], [-5.2, 4.2], [-5.2, -10.5], [-5.75, -11.4]], 0.34],
  [[[2.54, 14.0], [2.54, 5.8], [5.2, 4.0], [5.2, -10.5], [5.75, -11.4]], 0.32],
]) {
  addPista(body, mats.pcbTrace, pts, { width: w, z: 0, face: "bot" });
}

// 4. Chip LM393 SOIC-8 con texto superior y punto de pin 1
addSOIC(body, mats, { pins: 8, x: 0, y: 0.4, z: T, face: "top", rotZ: Math.PI / 2 });
addSerigrafia(body, mats.silkWhite, "LM393", { x: 0, y: 0.4, z: T + 1.66, height: 0.72, stroke: 0.085, rotZ: Math.PI / 2 });
const pin1Dot = cilindro(0.26, 0.26, 0.04, "z", 10);
pin1Dot.translate(1.25, -1.45, T + 1.65);
body.add(mats.silkWhite, pin1Dot);

// 5. Potenciómetro trimmer azul (3362P)
const POT_Y = -6.8;
const pot = cajaRedondeada(6.8, 6.8, 4.8, 0.25, 1);
pot.translate(0, POT_Y, T + 2.4);
body.add(mats.potBlue, pot);
const dial = cilindro(2.05, 2.05, 0.35, "z", 16);
dial.translate(0, POT_Y, T + 4.9);
body.add(mats.silkWhite, dial);
addCaja(body, mats.cavityDark, 2.6, 0.55, 0.25, 0, POT_Y, T + 5.08);
addCaja(body, mats.cavityDark, 0.55, 2.6, 0.25, 0, POT_Y, T + 5.08);

// 6. Dos LED indicadores (PWR rojo, DO verde) y pasivos SMD
addLedSMD(body, mats, { x: -3.8, y: 7.5, z: T, face: "top", size: "0805", matLens: mats.ledPwr });
addLedSMD(body, mats, { x: 3.8, y: 7.5, z: T, face: "top", size: "0805", matLens: mats.ledDo });
for (const [rx, ry, rot] of [
  [-4.4, 2.6, Math.PI / 2],
  [4.4, 2.6, Math.PI / 2],
  [-4.4, -1.2, Math.PI / 2],
  [4.4, -1.2, Math.PI / 2],
]) {
  addResistorSMD(body, mats, { x: rx, y: ry, z: T, face: "top", rotZ: rot, size: "0603" });
}
addCapacitorSMD(body, mats, { x: -4.4, y: -4.4, z: T, face: "top", rotZ: Math.PI / 2, size: "0805" });
addCapacitorSMD(body, mats, { x: 4.4, y: -4.4, z: T, face: "top", rotZ: Math.PI / 2, size: "0805" });

// Vías
for (const [vx, vy] of [[-5.4, 9.6], [5.4, 9.6], [-5.2, -3.2], [5.2, -3.2]]) {
  addVia(body, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.32, rHole: 0.14 });
}

// 7. Cabecera de 3 pines acodada hacia +Y (VCC, GND, DO)
const PAD_Y = 14.0;
const TIP_Y = 25.0;
const PIN_Z = T + 1.27;
for (let i = 0; i < PINS.length; i++) {
  const px = (i - 1) * 2.54;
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

  const hPad = cilindro(0.75, 0.75, 0.06, "z", 12);
  hPad.translate(px, PAD_Y, T + 0.025);
  body.add(mats.solderSilver, hPad);
  addSoldadura(body, mats.solderSilver, { x: px, y: PAD_Y, z: 0, rBase: 0.85, rTop: 0.32, height: 0.72, face: "bot", segs: 10 });
}

// 8. Serigrafía frontal y trasera
addSerigrafia(body, mats.silkWhite, "VCC GND DO", { x: 0, y: 11.6, z: T, height: 0.8, stroke: 0.095 });
addSerigrafia(body, mats.silkWhite, "PWR", { x: -3.8, y: 5.7, z: T, height: 0.7, stroke: 0.085 });
addSerigrafia(body, mats.silkWhite, "DO", { x: 3.8, y: 5.7, z: T, height: 0.7, stroke: 0.085 });
addSerigrafia(body, mats.silkWhite, "U1", { x: 0, y: 4.65, z: T, height: 0.72, stroke: 0.085 });
addSerigrafia(body, mats.silkWhite, "SW-420", { x: 0, y: -13.6, z: SW_Z + 2.27, height: 0.85, stroke: 0.1 });
addSerigrafia(body, mats.silkWhite, "VIBRATION", { x: 0, y: -1.2, z: 0, height: 0.95, stroke: 0.11, face: "bot" });
addSerigrafia(body, mats.silkWhite, "SW-420", { x: 0, y: -4.2, z: 0, height: 1.0, stroke: 0.11, face: "bot" });
addSerigrafia(body, mats.silkWhite, "3.3-5V", { x: 0, y: -7.2, z: 0, height: 0.9, stroke: 0.1, face: "bot" });

// Escena
const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
for (let i = 0; i < PINS.length; i++) {
  const n = new THREE.Object3D();
  n.name = `pin_${PINS[i]}`;
  n.position.set((i - 1) * 2.54, TIP_Y, PIN_Z);
  pines.add(n);
}
scene.add(pines);

for (const [name, pos] of [
  ["tornillo_1", [0, 7.5, T]],
  ["sensor", [0, SW_Y, SW_Z]],
]) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...pos);
  scene.add(m);
}

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK vibracion-sw420 -> modelo.glb");
