// modelos/componentes/hall-a3144/modelo.mjs
// Módulo sensor de efecto Hall A3144 con comparador LM393 (PCB 14 × 32 × 1,6 mm, 4 pines).
// Unidades: mm, +Z arriba, sensor Hall TO-92S hacia -Y, pines hacia +Y.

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
    color: 0x1e62b5,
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
// Unificar solo darkPlastic para mantener <= 12 mallas exactas (con pcbTrace propio: 11 mallas)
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

// 2. Sensor de efecto Hall A3144 en encapsulado TO-92S (UA) achaflanado hacia -Y
const HALL_Z = T + 1.1; // centro Z del cuerpo del sensor
const HALL_Y = -20.5;   // centro Y del cuerpo saliendo de la PCB (borde en -16)
const hw = 2.05;        // ancho total 4,1 mm
const hh = 1.50;        // largo total 3,0 mm
const ch = 0.72;        // chaflán característico de las 2 esquinas del extremo libre
const sShape = new THREE.Shape();
sShape.moveTo(-hw, 0);
sShape.lineTo(hw, 0);
sShape.lineTo(hw, hh * 2 - ch);
sShape.lineTo(hw - ch, hh * 2);
sShape.lineTo(-hw + ch, hh * 2);
sShape.lineTo(-hw, hh * 2 - ch);
sShape.closePath();

const hallGeo = new THREE.ExtrudeGeometry(sShape, {
  depth: 1.48,
  bevelEnabled: true,
  bevelThickness: 0.08,
  bevelSize: 0.06,
  bevelSegments: 1,
});
hallGeo.rotateX(Math.PI);
hallGeo.translate(0, -19.0, HALL_Z + 0.74);
body.add(mats.icBlack, hallGeo);

// Grabado láser del sensor en su cara activa (+Z)
addSerigrafia(body, mats.silkWhite, "3144", { x: 0, y: -20.4, z: HALL_Z + 0.83, height: 0.72, stroke: 0.088 });

// 3 patas del sensor (paso 1,27 mm: VCC, GND, OUT) con pads superiores y meniscos inferiores
for (const sx of [-1.27, 0, 1.27]) {
  const yPad = -13.5;
  addCaja(body, mats.solderSilver, 0.44, 0.44, HALL_Z + 0.55, sx, yPad, (HALL_Z - 0.55) / 2);
  const hLen = Math.abs(-19.0 - yPad) + 0.25;
  addCaja(body, mats.solderSilver, 0.44, hLen, 0.34, sx, yPad - hLen / 2, HALL_Z);
  // Pad superior en +Z
  const pad = cilindro(0.62, 0.62, 0.06, "z", 12);
  pad.translate(sx, yPad, T + 0.025);
  body.add(mats.solderSilver, pad);
  // Menisco inferior en -Z
  addSoldadura(body, mats.solderSilver, { x: sx, y: yPad, z: 0, rBase: 0.72, rTop: 0.26, height: 0.62, face: "bot", segs: 10 });
}

// Pistas de cobre bajo máscara en +Z y -Z
for (const [pts, w] of [
  [[[-1.27, -13.5], [-1.27, -11.5], [-4.6, -11.5], [-4.6, -2.5], [-2.5, -1.0]], 0.32],
  [[[0, -13.5], [0, -12.0], [3.8, -12.0], [3.8, -1.2], [2.5, -1.2]], 0.32],
  [[[1.27, -13.5], [1.27, -11.2], [4.6, -11.2], [4.6, 2.5], [2.5, 2.5]], 0.28],
  [[[-3.81, 14.0], [-3.81, 10.5], [-5.4, 9.6], [-5.4, 2.5], [-2.5, 2.5]], 0.34],
  [[[-1.27, 14.0], [-1.27, 11.2], [-3.8, 10.2]], 0.32],
  [[[1.27, 14.0], [1.27, 10.8], [3.8, 9.8], [3.8, 7.5]], 0.32],
  [[[3.81, 14.0], [3.81, 10.5], [5.4, 9.6], [5.4, 2.5]], 0.28],
]) {
  addPista(body, mats.pcbTrace, pts, { width: w, z: T, face: "top" });
}
for (const [pts, w] of [
  [[[-3.81, 14.0], [-3.81, 6.0], [-5.4, 4.0], [-5.4, -12.0], [-1.27, -13.5]], 0.36],
  [[[-1.27, 14.0], [-1.27, 11.5], [0, 10.8], [0, 7.5]], 0.34],
  [[[3.81, 14.0], [3.81, 5.5], [5.2, 4.0], [5.2, -12.2], [1.27, -13.5]], 0.32],
]) {
  addPista(body, mats.pcbTrace, pts, { width: w, z: 0, face: "bot" });
}

// 3. Chip comparador LM393 SOIC-8 con marca superior y punto de pin 1 legible
addSOIC(body, mats, { pins: 8, x: 0, y: 0.2, z: T, face: "top", rotZ: Math.PI / 2 });
addSerigrafia(body, mats.silkWhite, "LM393", { x: 0, y: 0.2, z: T + 1.66, height: 0.72, stroke: 0.085, rotZ: Math.PI / 2 });
const pin1Dot = cilindro(0.26, 0.26, 0.04, "z", 10);
pin1Dot.translate(1.25, -1.65, T + 1.65);
body.add(mats.silkWhite, pin1Dot);

// 4. Potenciómetro trimmer azul (3362P)
const POT_Y = -7.4;
const pot = cajaRedondeada(6.8, 6.8, 4.8, 0.25, 1);
pot.translate(0, POT_Y, T + 2.4);
body.add(mats.potBlue, pot);
const dial = cilindro(2.05, 2.05, 0.35, "z", 16);
dial.translate(0, POT_Y, T + 4.9);
body.add(mats.silkWhite, dial);
addCaja(body, mats.cavityDark, 2.6, 0.55, 0.25, 0, POT_Y, T + 5.08);
addCaja(body, mats.cavityDark, 0.55, 2.6, 0.25, 0, POT_Y, T + 5.08);

// 5. Dos LED SMD indicadores (PWR rojo, DO verde) y pasivos SMD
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

  // Pad superior en +Z
  const hPad = cilindro(0.75, 0.75, 0.06, "z", 12);
  hPad.translate(px, PAD_Y, T + 0.025);
  body.add(mats.solderSilver, hPad);

  addSoldadura(body, mats.solderSilver, { x: px, y: PAD_Y, z: 0, rBase: 0.85, rTop: 0.32, height: 0.72, face: "bot", segs: 10 });
}

// 7. Serigrafía frontal y trasera
addSerigrafia(body, mats.silkWhite, "VCC GND DO AO", { x: 0, y: 11.6, z: T, height: 0.8, stroke: 0.095 });
addSerigrafia(body, mats.silkWhite, "PWR", { x: -3.8, y: 5.7, z: T, height: 0.7, stroke: 0.085 });
addSerigrafia(body, mats.silkWhite, "DO", { x: 3.8, y: 5.7, z: T, height: 0.7, stroke: 0.085 });
addSerigrafia(body, mats.silkWhite, "U1", { x: 0, y: 4.35, z: T, height: 0.72, stroke: 0.085 });
addSerigrafia(body, mats.silkWhite, "HALL SENSOR", { x: 0, y: -1.2, z: 0, height: 0.95, stroke: 0.11, face: "bot" });
addSerigrafia(body, mats.silkWhite, "A3144", { x: 0, y: -4.2, z: 0, height: 1.0, stroke: 0.11, face: "bot" });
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
  ["sensor", [0, HALL_Y, HALL_Z + 0.75]],
]) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...pos);
  scene.add(m);
}

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK hall-a3144 -> modelo.glb");
