// modelos/componentes/color-tcs34725/modelo.mjs
// Módulo sensor de color RGB TCS34725 I2C (PCB 20,4 × 20,4 × 1,6 mm, 7 pines, LED blanco).
// Unidades: mm, +Z arriba, fila de 7 pines en -Y apuntando hacia +Z.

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
  addResistorSMD,
  addCapacitorSMD,
  cajaRedondeada,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const T = 1.6;
const S = 20.4;
const PINS = ["LED", "INT", "SDA", "SCL", "3V3", "GND", "VIN"];

const base = crearMaterialesElectronica({
  pcbColor: 0x0e3b6e,   // Azul oscuro clásico de breakout I2C
  traceColor: 0x1c5ea6,
});
base.pcbMask.roughness = 0.46;

const mats = {
  ...base,
  ledWhite: new THREE.MeshStandardMaterial({
    name: "led_white",
    color: 0xf4c43f, // Fósforo amarillo-cálido nítido en fondo claro
    emissive: 0xffe08a,
    emissiveIntensity: 0.28,
    roughness: 0.22,
    metalness: 0.05,
  }),
  optGlass: new THREE.MeshStandardMaterial({
    name: "optGlass",
    color: 0x264b68, // Ventana óptica con recubrimiento filtro IR azulado
    roughness: 0.1,
    metalness: 0.35,
  }),
};
// Unificar para mantener exactamente 12 mallas
mats.darkPlastic = mats.icBlack;
mats.grilleMetal = mats.aluminumCap;

function addCaja(col, mat, dx, dy, dz, x, y, z) {
  const g = new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// Encapsulado SOT-23 / SOT-23-5 local (no está exportado en el kit)
function addSOT23Local(col, mats, { x = 0, y = 0, z = 0, rotZ = 0, pins = 3 } = {}) {
  const g = new THREE.Group();
  const bodyGeo = cajaRedondeada(2.9, 1.35, 0.95, 0.08, 1);
  bodyGeo.translate(0, 0, 0.52);
  if (rotZ) bodyGeo.rotateZ(rotZ);
  bodyGeo.translate(x, y, z);
  col.add(mats.icBlack, bodyGeo);
  const posList = pins === 5
    ? [[-0.95, -0.95], [0, -0.95], [0.95, -0.95], [-0.95, 0.95], [0.95, 0.95]]
    : [[-0.95, -0.95], [0.95, -0.95], [0, 0.95]];
  for (const [lx, ly] of posList) {
    const leg = new THREE.BoxGeometry(0.42, 0.62, 0.24);
    leg.translate(lx, ly, 0.12);
    if (rotZ) leg.rotateZ(rotZ);
    leg.translate(x, y, z);
    col.add(mats.solderSilver, leg);
  }
}

const body = crearColector();

// 1. Placa PCB de 20,4 × 20,4 × 1,6 mm con 2 taladros M2 en las esquinas superiores
addPlacaPCB(body, mats, {
  width: S,
  height: S,
  thick: T,
  zBack: 0,
  cornerR: 2.0,
  holes: [
    { x: -7.62, y: 7.62, r: 1.1, padR: 1.9, plated: true },
    { x: 7.62, y: 7.62, r: 1.1, padR: 1.9, plated: true },
  ],
});

// 2. Sensor óptico TCS34725FN (DFN-6: 2,4 × 2,0 × 0,65 mm) en el centro
const SEN_X = 0.0;
const SEN_Y = 0.8;
const senBody = cajaRedondeada(2.4, 2.0, 0.62, 0.08, 1);
senBody.translate(SEN_X, SEN_Y, T + 0.31);
body.add(mats.icBlack, senBody);
// Ventana óptica superior con filtro IR
addCaja(body, mats.optGlass, 1.55, 1.25, 0.08, SEN_X, SEN_Y, T + 0.63);
// Pads laterales metálicos visibles (3 por lado)
for (const sy of [-0.65, 0, 0.65]) {
  addCaja(body, mats.solderSilver, 0.34, 0.32, 0.22, SEN_X - 1.22, SEN_Y + sy, T + 0.11);
  addCaja(body, mats.solderSilver, 0.34, 0.32, 0.22, SEN_X + 1.22, SEN_Y + sy, T + 0.11);
}
// Recuadro blanco de serigrafía alrededor del sensor óptico + marca pin 1
const p1Dot = cilindro(0.24, 0.24, 0.03, "z", 10);
p1Dot.translate(SEN_X - 1.75, SEN_Y + 1.55, T + 0.036);
body.add(mats.silkWhite, p1Dot);
const boxZ = T + 0.036;
for (const [bx, by, bw, bh] of [
  [SEN_X, SEN_Y + 2.0, 4.4, 0.14],
  [SEN_X, SEN_Y - 2.0, 4.4, 0.14],
  [SEN_X - 2.2, SEN_Y, 0.14, 4.14],
  [SEN_X + 2.2, SEN_Y, 0.14, 4.14],
]) {
  addCaja(body, mats.silkWhite, bw, bh, 0.02, bx, by, boxZ);
}

// 3. LED blanco SMD de iluminación (3528) junto al sensor óptico
const LED_X = -4.8;
const LED_Y = 0.8;
addSerigrafia(body, mats.silkWhite, "LED", { x: LED_X, y: LED_Y - 2.05, z: T, height: 0.56, stroke: 0.068 });
const ledCase = cajaRedondeada(3.5, 2.8, 1.35, 0.18, 1);
ledCase.translate(LED_X, LED_Y, T + 0.68);
body.add(mats.silkWhite, ledCase);
// Cavidad emisora con fósforo cálido (material propio led_white)
const ledCup = cilindro(1.02, 1.02, 0.18, "z", 16);
ledCup.translate(LED_X, LED_Y, T + 1.32);
body.add(mats.ledWhite, ledCup);
// Terminales laterales estañados del LED 3528
for (const sx of [-1.8, 1.8]) {
  addCaja(body, mats.solderSilver, 0.45, 1.9, 0.52, LED_X + sx, LED_Y, T + 0.26);
}

// 4. Regulador 3,3 V SOT-23-5 y 2 MOSFET de adaptación de nivel SOT-23
addSOT23Local(body, mats, { x: 4.8, y: 1.8, z: T, rotZ: Math.PI / 2, pins: 5 });
addSOT23Local(body, mats, { x: -2.2, y: -3.2, z: T, rotZ: 0, pins: 3 });
addSOT23Local(body, mats, { x: 2.2, y: -3.2, z: T, rotZ: 0, pins: 3 });

// 5. Pasivos SMD (resistencias pull-up I2C, limitadora LED y condensadores desacoplo)
for (const [rx, ry, rot] of [
  [-5.2, 4.4, 0],
  [-2.6, 4.4, 0],
  [0.0, 4.4, 0],
  [2.6, 4.4, 0],
  [5.2, 4.4, 0],
  [-6.2, -3.2, Math.PI / 2],
  [6.2, -3.2, Math.PI / 2],
]) {
  addResistorSMD(body, mats, { x: rx, y: ry, z: T, face: "top", rotZ: rot, size: "0603" });
}
for (const [cx, cy, rot] of [
  [4.8, -1.2, 0],
  [7.2, 1.8, Math.PI / 2],
  [-7.2, 1.8, Math.PI / 2],
]) {
  addCapacitorSMD(body, mats, { x: cx, y: cy, z: T, face: "top", rotZ: rot, size: "0805" });
}

// 6. Pistas de cobre visibles en +Z y -Z
for (const [pts, w] of [
  [[[-7.62, -7.62], [-7.62, -3.2], [-6.2, -3.2], [-4.8, 0.8]], 0.3],
  [[[-5.08, -7.62], [-5.08, -4.8], [-2.2, -3.2]], 0.28],
  [[[-2.54, -7.62], [-2.54, -5.0], [-2.2, -3.2], [-1.2, 0.8]], 0.28],
  [[[0.0, -7.62], [0.0, -5.0], [2.2, -3.2], [1.2, 0.8]], 0.28],
  [[[2.54, -7.62], [2.54, -4.8], [4.8, -1.2], [4.8, 1.8]], 0.32],
  [[[5.08, -7.62], [5.08, -5.2], [6.2, -3.2], [7.2, 1.8]], 0.32],
  [[[7.62, -7.62], [7.62, -4.6], [8.2, -1.5], [7.2, 1.8]], 0.34],
]) {
  addPista(body, mats.pcbTrace, pts, { width: w, z: T, face: "top" });
}
for (const [pts, w] of [
  [[[-7.62, -7.62], [-7.62, 1.5], [-4.8, 4.2]], 0.3],
  [[[-2.54, -7.62], [-2.54, -2.0], [0.0, 0.8]], 0.28],
  [[[0.0, -7.62], [0.0, -2.2], [2.2, 0.0], [2.2, 4.2]], 0.28],
  [[[5.08, -7.62], [5.08, 3.8], [7.62, 7.62]], 0.34],
]) {
  addPista(body, mats.pcbTrace, pts, { width: w, z: 0, face: "bot" });
}

// Vías (sin pisar la serigrafía del dorso)
for (const [vx, vy] of [
  [-8.2, 4.0], [8.2, 4.0], [-4.8, 5.8], [4.8, 5.8],
  [-8.2, -4.2], [8.2, -4.2], [-6.2, -0.5],
]) {
  addVia(body, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.3, rHole: 0.14 });
}

// 7. Tira de 7 pines macho rectos en -Y (y = -7,62 mm)
const PIN_Y = -7.62;
const TIP_Z = 9.1;
for (let i = 0; i < PINS.length; i++) {
  const px = (i - 3) * 2.54;
  // Bloque plástico negro 2,54 mm
  const blk = cajaRedondeada(2.46, 2.54, 2.54, 0.22, 1);
  blk.translate(px, PIN_Y, T + 1.27);
  body.add(mats.darkPlastic, blk);
  // Pin metálico cuadrado 0,64 mm desde z = -0,6 hasta punta en 9,1
  const pinLen = TIP_Z - 0.38 + 0.6;
  addCaja(body, mats.solderSilver, 0.64, 0.64, pinLen, px, PIN_Y, -0.6 + pinLen / 2);
  // Punta piramidal simétrica hacia +Z
  const tip = new THREE.CylinderGeometry(0.14, 0.44, 0.4, 4, 1, false);
  tip.rotateY(Math.PI / 4);
  tip.rotateX(Math.PI / 2);
  const tipNI = tip.toNonIndexed();
  tip.dispose();
  tipNI.computeVertexNormals();
  tipNI.translate(px, PIN_Y, TIP_Z - 0.2);
  body.add(mats.solderSilver, tipNI);
  // Pad superior y menisco inferior
  const hPad = cilindro(0.75, 0.75, 0.06, "z", 12);
  hPad.translate(px, PIN_Y, T + 0.025);
  body.add(mats.solderSilver, hPad);
  addSoldadura(body, mats.solderSilver, { x: px, y: PIN_Y, z: 0, rBase: 0.85, rTop: 0.32, height: 0.72, face: "bot", segs: 10 });
}

// 8. Serigrafía frontal y trasera
addSerigrafia(body, mats.silkWhite, "TCS34725", { x: 0, y: 7.62, z: T, height: 1.05, stroke: 0.12 });
addSerigrafia(body, mats.silkWhite, "LED INT SDA SCL 3V3 GND VIN", { x: 0, y: -5.45, z: T, height: 0.62, stroke: 0.072 });
addSerigrafia(body, mats.silkWhite, "RGB COLOR", { x: 0, y: 3.1, z: 0, height: 1.05, stroke: 0.12, face: "bot" });
addSerigrafia(body, mats.silkWhite, "TCS34725", { x: 0, y: 0.3, z: 0, height: 1.15, stroke: 0.13, face: "bot" });
addSerigrafia(body, mats.silkWhite, "I2C 0x29", { x: 0, y: -2.4, z: 0, height: 0.9, stroke: 0.1, face: "bot" });
addSerigrafia(body, mats.silkWhite, "3.3-5V", { x: 0, y: -4.5, z: 0, height: 0.85, stroke: 0.095, face: "bot" });

// Escena
const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
for (let i = 0; i < PINS.length; i++) {
  const n = new THREE.Object3D();
  n.name = `pin_${PINS[i]}`;
  n.position.set((i - 3) * 2.54, PIN_Y, TIP_Z);
  pines.add(n);
}
scene.add(pines);

for (const [name, pos] of [
  ["tornillo_1", [-7.62, 7.62, T]],
  ["tornillo_2", [7.62, 7.62, T]],
  ["sensor", [SEN_X, SEN_Y, T + 0.65]],
]) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...pos);
  scene.add(m);
}

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK color-tcs34725 -> modelo.glb");
