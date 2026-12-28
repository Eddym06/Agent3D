// modelos/componentes/ds18b20/modelo.mjs
// Sonda de temperatura estanca DS18B20 (tubo inox Ø6 × 50 mm + termorretráctil + 3 hilos).
// Unidades: mm. +Z arriba. Origen: inicio del tubo metálico en X=0, eje en Y=0, Z=3.0.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
  tuboCurvo,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const GLB_PATH = join(dir, "modelo.glb");

// Paleta sonda DS18B20 (7 materiales -> 7 mallas)
const mats = {
  steel: new THREE.MeshStandardMaterial({
    name: "steel",
    color: 0xc9cfd6, // acero inoxidable 304 satinado
    roughness: 0.26,
    metalness: 0.9,
  }),
  heatShrink: new THREE.MeshStandardMaterial({
    name: "heatShrink",
    color: 0x16191e, // funda termorretráctil negra mate
    roughness: 0.68,
    metalness: 0.04,
  }),
  cableJacket: new THREE.MeshStandardMaterial({
    name: "cableJacket",
    color: 0x20242b, // cubierta PVC negra semisatinada
    roughness: 0.56,
    metalness: 0.05,
  }),
  wireRed: new THREE.MeshStandardMaterial({
    name: "wireRed",
    color: 0xc92a2a,
    roughness: 0.5,
    metalness: 0.04,
  }),
  wireYellow: new THREE.MeshStandardMaterial({
    name: "wireYellow",
    color: 0xe6b800,
    roughness: 0.48,
    metalness: 0.04,
  }),
  wireBlack: new THREE.MeshStandardMaterial({
    name: "wireBlack",
    color: 0x1b1e24,
    roughness: 0.54,
    metalness: 0.04,
  }),
  solderSilver: new THREE.MeshStandardMaterial({
    name: "solderSilver",
    color: 0xd0d4da, // puntas estañadas de los 3 hilos
    roughness: 0.2,
    metalness: 0.92,
  }),
};

const TUBE_R = 3.0;
const TUBE_L = 50.0;
const AXIS_Z = 3.0;

const col = crearColector();

// 1. Tubo estanco de acero inoxidable (Ø6 × 50 mm) con dos engastes de crimpado y punta abombada
const tubeProfile = [
  [0.0, 0.0],
  [TUBE_R, 0.0],
  [TUBE_R, 5.2],
  [TUBE_R - 0.24, 5.55], // engaste 1 visible tras el termorretráctil
  [TUBE_R - 0.24, 6.45],
  [TUBE_R, 6.8],
  [TUBE_R, 8.9],
  [TUBE_R - 0.24, 9.25], // engaste 2 visible
  [TUBE_R - 0.24, 10.15],
  [TUBE_R, 10.5],
  [TUBE_R, TUBE_L - 2.6],
];
// Punta semiesférica/abombada limpia en el extremo +X
const domeSteps = 10;
for (let i = 1; i <= domeSteps; i++) {
  const a = (i / domeSteps) * (Math.PI / 2);
  const r = Math.max(0.0, Math.cos(a) * TUBE_R);
  const z = TUBE_L - 2.6 + Math.sin(a) * 2.6;
  tubeProfile.push([r, z]);
}
const gTube = revolucionZ(tubeProfile, 36);
gTube.rotateY(Math.PI / 2); // eje Z -> +X
gTube.translate(0, 0, AXIS_Z);
col.add(mats.steel, gTube);

// 2. Manguito termorretráctil negro sellando la unión tubo–cable (X = -14 .. +4 mm)
const bootProfile = [
  [0.0, -14.0],
  [2.32, -14.0],
  [2.42, -12.6],
  [2.42, -8.5],
  [3.08, -4.5],
  [3.38, -2.0],
  [3.38, 3.3],
  [3.12, 4.0],
  [3.02, 4.25],
  [2.98, 4.25],
  [2.98, 0.0],
  [0.0, 0.0],
];
const gBoot = revolucionZ(bootProfile, 32);
gBoot.rotateY(Math.PI / 2);
gBoot.translate(0, 0, AXIS_Z);
col.add(mats.heatShrink, gBoot);

// 3. Cubierta exterior del cable PVC (Ø4.0 mm, de X = -14 a -38 mm)
const cablePts = [
  [-13.5, 0.0, AXIS_Z],
  [-21.0, 0.0, AXIS_Z],
  [-29.5, 0.0, AXIS_Z],
  [-38.0, 0.0, AXIS_Z],
];
const gCable = tuboCurvo(cablePts, 2.0, 18, 20);
col.add(mats.cableJacket, gCable);

// Boquilla/hueco oscuro en el corte del forro PVC en X=-38
const gCap = new THREE.CylinderGeometry(1.98, 1.98, 0.3, 20);
gCap.rotateZ(Math.PI / 2);
gCap.translate(-38.0, 0.0, AXIS_Z);
col.add(mats.heatShrink, gCap);

// 4. Tres hilos interiores (Rojo VCC, Amarillo DQ, Negro GND) saliendo de X=-38 hasta X=-58
const wires = [
  { name: "VCC", mat: mats.wireRed, yEnd: 2.2 },
  { name: "DQ", mat: mats.wireYellow, yEnd: 0.0 },
  { name: "GND", mat: mats.wireBlack, yEnd: -2.2 },
];

for (let i = 0; i < wires.length; i++) {
  const w = wires[i];
  const yStart = (1 - i) * 0.85;
  const xStrip = -54.0;
  const xTip = -58.0;
  const pts = [
    [-37.5, yStart * 0.7, AXIS_Z],
    [-42.5, yStart, AXIS_Z],
    [-48.5, w.yEnd * 0.85, AXIS_Z],
    [xStrip, w.yEnd, AXIS_Z],
  ];
  const gWire = tuboCurvo(pts, 0.68, 16, 12);
  col.add(w.mat, gWire);

  // Punta metálica estañada con leve chaflán de corte en el extremo
  const gTip = new THREE.CylinderGeometry(0.4, 0.36, xStrip - xTip, 12);
  gTip.rotateZ(Math.PI / 2);
  gTip.translate((xStrip + xTip) / 2, w.yEnd, AXIS_Z);
  col.add(mats.solderSilver, gTip);
}

// Escena final
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

for (const w of wires) {
  const p = new THREE.Object3D();
  p.name = "pin_" + w.name;
  p.position.set(-58.0, w.yEnd, AXIS_Z);
  scene.add(p);
}

const bytes = await exportarGLB(scene, GLB_PATH);
console.log(`ds18b20: ${(bytes / 1024).toFixed(1)} kB`);
