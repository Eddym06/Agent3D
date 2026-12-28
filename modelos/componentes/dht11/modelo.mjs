// modelos/componentes/dht11/modelo.mjs
// Módulo DHT11 de humedad y temperatura (PCB 28 x 16 mm + carcasa azul calada 12 x 15,5 x 5,5 mm).
// Unidades: mm, +Z arriba, pines hacia -Y.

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
  addLedSMD,
  addTiraPinesAcodada,
  rectRedondeado,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const T = 1.6;
const W = 16.0;
const L = 28.0;

const base = crearMaterialesElectronica({
  pcbColor: 0x0f477d,   // Azul oscuro clásico de módulo sensor
  traceColor: 0x1e6ab0,
});
base.pcbMask.roughness = 0.48;

const mats = {
  ...base,
  dhtBlue: new THREE.MeshStandardMaterial({
    name: "dhtBlue",
    color: 0x268cd6, // Azul celeste icónico de la carcasa DHT11
    roughness: 0.38,
    metalness: 0.03,
  }),
  sensorPad: new THREE.MeshStandardMaterial({
    name: "sensorPad",
    color: 0xc8a363, // Elemento capacitivo interior visible tras la rejilla
    roughness: 0.4,
    metalness: 0.2,
  }),
  ledPwr: new THREE.MeshStandardMaterial({
    name: "led_pwr",
    color: 0xdc382c,
    emissive: 0x450b07,
    emissiveIntensity: 0.35,
    roughness: 0.25,
    metalness: 0.05,
  }),
};

function addCaja(col, mat, dx, dy, dz, x, y, z) {
  const g = new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

const body = crearColector();

// 1. Placa PCB de 16 x 28 x 1,6 mm con taladro superior Ø3 mm
addPlacaPCB(body, mats, {
  width: W,
  height: L,
  thick: T,
  zBack: 0,
  cornerR: 1.0,
  holes: [{ x: 0, y: 10.6, r: 1.5, padR: 2.3, plated: true }],
});

// 2. Carcasa azul DHT11 (12,0 x 15,5 x 5,5 mm) centrada en y = +0,9
const HC_W = 12.0;
const HC_L = 15.5;
const HC_H = 5.5;
const HC_CY = 0.9;
const WALL = 0.9;

// Interior visible: PCB interna + elemento de humedad + fondo oscuro
addCaja(body, mats.cavityDark, HC_W - WALL * 2, HC_L - WALL * 2, 1.2, 0, HC_CY, T + 0.6);
addCaja(body, mats.pcbTrace, HC_W - WALL * 2 - 0.8, HC_L - WALL * 2 - 0.8, 0.8, 0, HC_CY, T + 2.0);
addCaja(body, mats.sensorPad, 5.2, 6.2, 0.7, 0, HC_CY + 1.0, T + 2.75);
addCaja(body, mats.icBlack, 3.0, 3.0, 0.7, 0, HC_CY - 3.6, T + 2.75);

// Paredes laterales y base perimetral de la carcasa azul
const rimShape = rectRedondeado(HC_W, HC_L, 0.75);
const innerHole = rectRedondeado(HC_W - WALL * 2, HC_L - WALL * 2, 0.35);
rimShape.holes.push(innerHole);
const rimGeo = new THREE.ExtrudeGeometry(rimShape, {
  depth: HC_H - 0.9,
  bevelEnabled: false,
  curveSegments: 10,
});
rimGeo.translate(0, HC_CY, T);
body.add(mats.dhtBlue, rimGeo);

// Tapa frontal con rejilla real calada (4 columnas x 5 filas de ventanas)
const faceShape = rectRedondeado(HC_W, HC_L, 0.75);
const cols = 4;
const rows = 5;
const winW = 1.65;
const winH = 1.75;
const pitchX = 2.4;
const pitchY = 2.55;
for (let r = 0; r < rows; r++) {
  for (let c = 0; c < cols; c++) {
    const wx = (c - (cols - 1) / 2) * pitchX;
    const wy = HC_CY + (r - (rows - 1) / 2) * pitchY;
    const p = new THREE.Path();
    const hw = winW / 2;
    const hh = winH / 2;
    p.moveTo(wx - hw, wy - hh);
    p.lineTo(wx + hw, wy - hh);
    p.lineTo(wx + hw, wy + hh);
    p.lineTo(wx - hw, wy + hh);
    p.closePath();
    faceShape.holes.push(p);
  }
}
const faceGeo = new THREE.ExtrudeGeometry(faceShape, {
  depth: 0.9,
  bevelEnabled: true,
  bevelThickness: 0.1,
  bevelSize: 0.08,
  bevelSegments: 1,
  curveSegments: 10,
});
faceGeo.translate(0, 0, T + HC_H - 0.9);
body.add(mats.dhtBlue, faceGeo);

// 4 patas del sensor DHT11 entrando en la PCB (visibles al pie de la carcasa y soldadas detrás)
for (const px of [-3.81, -1.27, 1.27, 3.81]) {
  addCaja(body, mats.solderSilver, 0.56, 1.0, 0.5, px, HC_CY - HC_L / 2 - 0.35, T + 0.65);
  addCaja(body, mats.solderSilver, 0.56, 0.5, T + 0.9, px, HC_CY - HC_L / 2 - 0.8, T / 2);
  addSoldadura(body, mats.solderSilver, {
    x: px,
    y: HC_CY - HC_L / 2 - 0.8,
    z: 0,
    rBase: 0.72,
    rTop: 0.28,
    height: 0.62,
    face: "bot",
    segs: 10,
  });
}

// 3. SMD: pull-up 10K, condensador de desacoplo, resistencia de LED y LED de encendido
addResistorSMD(body, mats, { x: -4.8, y: -9.8, z: T, face: "top", rotZ: 0, size: "0805" });
addCapacitorSMD(body, mats, { x: 0.0, y: -9.8, z: T, face: "top", rotZ: 0, size: "0805" });
addResistorSMD(body, mats, { x: 4.8, y: -9.8, z: T, face: "top", rotZ: 0, size: "0603" });
addLedSMD(body, mats, { x: 5.5, y: 10.6, z: T, face: "top", rotZ: Math.PI / 2, size: "0805", matLens: mats.ledPwr });

// Pistas y vías
addPista(body, mats.pcbTrace, [[-2.54, -12.4], [-2.54, -9.8], [-3.81, -8.25]], { z: T, width: 0.35, face: "top" });
addPista(body, mats.pcbTrace, [[0.0, -12.4], [0.0, -9.8], [-1.27, -8.25]], { z: T, width: 0.35, face: "top" });
addPista(body, mats.pcbTrace, [[2.54, -12.4], [2.54, -9.8], [3.81, -8.25]], { z: T, width: 0.35, face: "top" });
for (const [vx, vy] of [[-5.6, 10.6], [-5.8, -11.4], [5.8, -11.4]]) {
  addVia(body, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.32, rHole: 0.14 });
}

// 4. Tira de 3 pines acodada hacia -Y (VCC, DATA, GND)
addTiraPinesAcodada(body, mats, {
  count: 3,
  pitch: 2.54,
  x: 0,
  padY: -12.4,
  zBoardBack: 0,
  zBoardFront: T,
  pinCenterZ: T + 1.27,
  pinTipY: -21.0,
  housingBackY: -16.1,
  housingDepth: 2.54,
  housingH: 2.54,
  solderFront: false,
});
for (const px of [-2.54, 0, 2.54]) {
  addSoldadura(body, mats.solderSilver, { x: px, y: -12.4, z: 0, rBase: 0.85, rTop: 0.32, height: 0.72, face: "bot", segs: 10 });
}

// 5. Serigrafía blanca
addSerigrafia(body, mats.silkWhite, "DHT11", { x: 0, y: 1.5, z: 0, height: 2.2, stroke: 0.22, face: "bot" });
addSerigrafia(body, mats.silkWhite, "TEMP/HUM", { x: 0, y: -2.2, z: 0, height: 1.15, stroke: 0.13, face: "bot" });
addSerigrafia(body, mats.silkWhite, "VCC  DAT  GND", { x: 0, y: -10.8, z: 0, height: 0.88, stroke: 0.1, face: "bot" });
addSerigrafia(body, mats.silkWhite, "+", { x: -5.4, y: -12.4, z: T, height: 1.05, stroke: 0.13 });
addSerigrafia(body, mats.silkWhite, "-", { x: 5.4, y: -12.4, z: T, height: 1.05, stroke: 0.13 });
addSerigrafia(body, mats.silkWhite, "PWR", { x: 5.5, y: 12.6, z: T, height: 0.78, stroke: 0.1 });

// Escena
const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
for (const [nombre, px] of [
  ["VCC", -2.54],
  ["DATA", 0.0],
  ["GND", 2.54],
]) {
  const n = new THREE.Object3D();
  n.name = `pin_${nombre}`;
  n.position.set(px, -21.0, T + 1.27);
  pines.add(n);
}
scene.add(pines);

const t1 = new THREE.Object3D();
t1.name = "tornillo_1";
t1.position.set(0, 10.6, T);
scene.add(t1);

const ojo = new THREE.Object3D();
ojo.name = "ojo";
ojo.position.set(0, HC_CY, T + HC_H);
scene.add(ojo);

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK dht11 -> modelo.glb");
