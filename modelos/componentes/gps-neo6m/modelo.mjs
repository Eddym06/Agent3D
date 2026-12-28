// modelos/componentes/gps-neo6m/modelo.mjs
// Módulo GPS NEO-6M (PCB 25 × 35 × 1,6 mm, blindaje NEO-6M, pila respaldo, EEPROM,
// conector U.FL, cable coaxial y antena patch cerámica 25 × 25 mm).
// Unidades: mm, +Z arriba, pines verticales en -Y, antena cerámica en +X.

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
  tuboCurvo,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const T = 1.6;
const W = 25.0;
const L = 35.0;
const PINS = ["VCC", "RX", "TX", "GND"];

const base = crearMaterialesElectronica({
  pcbColor: 0x0e4d8c,
  traceColor: 0x1d70bd,
});
base.pcbMask.roughness = 0.48;

const mats = {
  ...base,
  ceramic: new THREE.MeshStandardMaterial({
    name: "ceramic",
    color: 0xdccbb0, // Bloque cerámico beige característico de antena GPS patch
    roughness: 0.48,
    metalness: 0.04,
  }),
  patchSilver: new THREE.MeshStandardMaterial({
    name: "patchSilver",
    color: 0xc8ccd2, // Electrodo superior plateado de la antena patch
    roughness: 0.24,
    metalness: 0.88,
  }),
  ledPps: new THREE.MeshStandardMaterial({
    name: "led_pps",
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
mats.piezoCone = mats.smdCapTan;

function addCaja(col, mat, dx, dy, dz, x, y, z) {
  const g = new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

const body = crearColector();

// 1. Placa PCB principal de 25 × 35 × 1,6 mm con 4 taladros de montaje Ø3 mm
addPlacaPCB(body, mats, {
  width: W,
  height: L,
  thick: T,
  zBack: 0,
  cornerR: 1.5,
  holes: [
    { x: -9.6, y: 14.6, r: 1.5, padR: 2.3, plated: true },
    { x: 9.6, y: 14.6, r: 1.5, padR: 2.3, plated: true },
    { x: -9.6, y: -14.6, r: 1.5, padR: 2.3, plated: true },
    { x: 9.6, y: -14.6, r: 1.5, padR: 2.3, plated: true },
  ],
});

// 2. Módulo receptor u-blox NEO-6M (12,2 × 16,0 × 2,4 mm) en el centro superior
const MOD_X = 0.0;
const MOD_Y = 3.5;
// Sustrato verde oscuro / negro bajo el blindaje
addCaja(body, mats.icBlack, 12.2, 16.0, 0.72, MOD_X, MOD_Y, T + 0.36);
// Lata de blindaje RF de aluminio cepillado
const shield = cajaRedondeada(11.4, 14.8, 1.85, 0.25, 1);
shield.translate(MOD_X, MOD_Y, T + 1.62);
body.add(mats.aluminumCap, shield);
// Pads almenados (castellated) laterales del NEO-6M (12 por lado)
for (let i = 0; i < 12; i++) {
  const py = MOD_Y - 6.6 + i * 1.2;
  for (const side of [-1, 1]) {
    addCaja(body, mats.solderSilver, 0.65, 0.62, 0.6, MOD_X + side * 6.2, py, T + 0.28);
  }
}
// Grabado láser en la lata de blindaje RF
addSerigrafia(body, mats.icBlack, "NEO-6M", { x: MOD_X, y: MOD_Y + 1.2, z: T + 2.57, height: 1.45, stroke: 0.16 });
addSerigrafia(body, mats.icBlack, "GPS", { x: MOD_X, y: MOD_Y - 1.6, z: T + 2.57, height: 1.15, stroke: 0.13 });

// 3. Pila botón recargable de respaldo (MS621FE Ø6,8 × 2,1 mm) en la esquina inferior izquierda
const BAT_X = -7.6;
const BAT_Y = -7.8;
const batCell = cilindro(3.4, 3.4, 1.85, "z", 22);
batCell.translate(BAT_X, BAT_Y, T + 1.05);
body.add(mats.aluminumCap, batCell);
// Grabado + en la pila botón de respaldo
addSerigrafia(body, mats.icBlack, "+", { x: BAT_X, y: BAT_Y, z: T + 1.98, height: 2.2, stroke: 0.25 });
addCaja(body, mats.solderSilver, 1.4, 2.8, 0.25, BAT_X - 3.0, BAT_Y, T + 0.14);
addCaja(body, mats.solderSilver, 1.4, 2.8, 0.25, BAT_X + 3.0, BAT_Y, T + 0.14);

// 4. EEPROM SOIC-8 (24C32) + LED PPS rojo + SMD
addSOIC(body, mats, { pins: 8, x: 1.8, y: -8.2, z: T, face: "top", rotZ: 0 });
addSerigrafia(body, mats.silkWhite, "24C32", { x: 1.8, y: -8.2, z: T + 1.66, height: 0.58, stroke: 0.068 });
addLedSMD(body, mats, { x: 8.6, y: -8.2, z: T, face: "top", size: "0805", matLens: mats.ledPps });
addSerigrafia(body, mats.silkWhite, "PPS", { x: 8.6, y: -10.1, z: T, height: 0.65, stroke: 0.08 });

// SMD pasivos
for (const [rx, ry, rot] of [
  [-8.6, 8.0, Math.PI / 2],
  [-8.6, 4.0, Math.PI / 2],
  [-8.6, 0.0, Math.PI / 2],
  [8.6, 8.0, Math.PI / 2],
  [8.6, 4.0, Math.PI / 2],
  [8.6, -4.5, 0],
]) {
  addResistorSMD(body, mats, { x: rx, y: ry, z: T, face: "top", rotZ: rot, size: "0603" });
}
for (const [cx, cy, rot] of [
  [-8.6, 10.6, Math.PI / 2],
  [8.6, 10.6, Math.PI / 2],
  [-2.6, -11.0, 0],
  [2.6, -11.0, 0],
]) {
  addCapacitorSMD(body, mats, { x: cx, y: cy, z: T, face: "top", rotZ: rot, size: "0603" });
}

// 5. Conector coaxial U.FL (IPEX) en el borde derecho (+X) + cable coaxial curvo
const UFL_X = 9.5;
const UFL_Y = 0.2;
const uflBase = cajaRedondeada(2.8, 2.8, 0.85, 0.15, 1);
uflBase.translate(UFL_X, UFL_Y, T + 0.42);
body.add(mats.solderSilver, uflBase);
const uflRing = cilindro(1.05, 1.05, 0.9, "z", 14);
uflRing.translate(UFL_X, UFL_Y, T + 1.05);
body.add(mats.solderSilver, uflRing);
const uflPlug = cilindro(1.15, 1.15, 1.25, "z", 14);
uflPlug.translate(UFL_X, UFL_Y, T + 1.45);
body.add(mats.aluminumCap, uflPlug);

// Cable coaxial fino negro desde el U.FL entrando horizontalmente al canto de la antena cerámica
const ANT_X = 30.5;
const ANT_Y = 0.0;
const coaxPts = [
  [UFL_X + 0.8, UFL_Y, T + 1.6],
  [14.5, 0.15, T + 1.35],
  [16.2, 0.0, 0.9],
  [ANT_X - 12.2, 0.0, 0.72],
];
const coaxGeo = tuboCurvo(coaxPts, 0.56, 20, 8);
body.add(mats.icBlack, coaxGeo);
// Pasacables / alivio de tensión en el borde de la antena cerámica
addCaja(body, mats.icBlack, 1.8, 1.8, 1.25, ANT_X - 12.1, ANT_Y, 0.8);

// 6. Antena cerámica patch externa (25 × 25 × 4,8 mm) situada en x = +30,5
// Plano de masa metálico inferior (25 × 25 × 0,8 mm)
const gndPlate = cajaRedondeada(25.0, 25.0, 0.8, 0.8, 1);
gndPlate.translate(ANT_X, ANT_Y, 0.4);
body.add(mats.solderSilver, gndPlate);
// Bloque cerámico beige (24,6 × 24,6 × 3,8 mm)
const patchBody = cajaRedondeada(24.6, 24.6, 3.8, 0.9, 2);
patchBody.translate(ANT_X, ANT_Y, 2.7);
body.add(mats.ceramic, patchBody);
// Electrodo superior plateado (18,6 × 18,6 mm) con 2 esquinas opuestas achaflanadas (polarización circular RHCP)
const pH = 9.3;
const pCh = 1.9;
const pShape = new THREE.Shape();
pShape.moveTo(-pH + pCh, -pH);
pShape.lineTo(pH, -pH);
pShape.lineTo(pH, pH - pCh);
pShape.lineTo(pH - pCh, pH);
pShape.lineTo(-pH, pH);
pShape.lineTo(-pH, -pH + pCh);
pShape.closePath();
const topPatch = new THREE.ExtrudeGeometry(pShape, { depth: 0.14, bevelEnabled: false });
topPatch.translate(ANT_X, ANT_Y, 4.6);
body.add(mats.patchSilver, topPatch);
// Punto central plateado de alimentación coaxial (feed pin)
const feedDot = cilindro(1.05, 1.05, 0.14, "z", 14);
feedDot.translate(ANT_X, ANT_Y - 2.6, 4.72);
body.add(mats.solderSilver, feedDot);

// 7. Pistas de cobre y vías
for (let i = 0; i < PINS.length; i++) {
  const px = (i - 1.5) * 2.54;
  addPista(body, mats.pcbTrace, [[px, -14.8], [px, -11.5], [px * 0.7, -8.2]], { width: 0.34, z: T, face: "top" });
}
for (const [vx, vy] of [[-10.8, 11.2], [10.8, 11.2], [-10.8, -11.2], [10.8, -11.2], [-6.8, -3.5], [6.8, -3.5]]) {
  addVia(body, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.34, rHole: 0.16 });
}

// 8. Tira de 4 pines macho rectos en -Y (y = -14,8 mm)
const PIN_Y = -14.8;
const TIP_Z = 9.1;
for (let i = 0; i < PINS.length; i++) {
  const px = (i - 1.5) * 2.54;
  const blk = cajaRedondeada(2.46, 2.54, 2.54, 0.22, 1);
  blk.translate(px, PIN_Y, T + 1.27);
  body.add(mats.darkPlastic, blk);
  const pinLen = TIP_Z - 0.38 + 0.6;
  addCaja(body, mats.solderSilver, 0.64, 0.64, pinLen, px, PIN_Y, -0.6 + pinLen / 2);
  const tip = new THREE.CylinderGeometry(0.14, 0.44, 0.4, 4, 1, false);
  tip.rotateY(Math.PI / 4);
  tip.rotateX(Math.PI / 2);
  const tipNI = tip.toNonIndexed();
  tip.dispose();
  tipNI.computeVertexNormals();
  tipNI.translate(px, PIN_Y, TIP_Z - 0.2);
  body.add(mats.solderSilver, tipNI);
  const hPad = cilindro(0.75, 0.75, 0.06, "z", 12);
  hPad.translate(px, PIN_Y, T + 0.025);
  body.add(mats.solderSilver, hPad);
  addSoldadura(body, mats.solderSilver, { x: px, y: PIN_Y, z: 0, rBase: 0.85, rTop: 0.32, height: 0.72, face: "bot", segs: 10 });
}

// 9. Serigrafía frontal y trasera
addSerigrafia(body, mats.silkWhite, "GPS NEO-6M", { x: 0, y: 14.3, z: T, height: 1.05, stroke: 0.12 });
addSerigrafia(body, mats.silkWhite, "VCC RX TX GND", { x: 0, y: -12.4, z: T, height: 0.76, stroke: 0.088 });
addSerigrafia(body, mats.silkWhite, "GY-NEO6MV2", { x: 0, y: 2.5, z: 0, height: 1.35, stroke: 0.15, face: "bot" });
addSerigrafia(body, mats.silkWhite, "3.3-5V UART", { x: 0, y: -1.5, z: 0, height: 1.05, stroke: 0.12, face: "bot" });
addSerigrafia(body, mats.silkWhite, "9600 BPS", { x: 0, y: -4.8, z: 0, height: 0.95, stroke: 0.11, face: "bot" });

// Escena
const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
for (let i = 0; i < PINS.length; i++) {
  const n = new THREE.Object3D();
  n.name = `pin_${PINS[i]}`;
  n.position.set((i - 1.5) * 2.54, PIN_Y, TIP_Z);
  pines.add(n);
}
scene.add(pines);

for (const [name, pos] of [
  ["tornillo_1", [-9.6, 14.6, T]],
  ["tornillo_2", [9.6, 14.6, T]],
  ["tornillo_3", [-9.6, -14.6, T]],
  ["tornillo_4", [9.6, -14.6, T]],
  ["antena", [ANT_X, ANT_Y, 4.8]],
]) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...pos);
  scene.add(m);
}

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK gps-neo6m -> modelo.glb");
