// modelos/componentes/esc-30a/modelo.mjs
// Controlador ESC de 30 A para brushless: funda termorretráctil amarilla, disipador bajo funda,
// cables de batería con XT60, 3 cables de motor con conectores bala y cable de señal de 3 pines.
// Unidades: mm, +Z arriba, origen en centro de la cara inferior del cuerpo.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  cilindro,
  cajaRedondeada,
  tuboCurvo,
  addSerigrafia,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

// ----------------------------------------------------------------------------
// Cotas (según ficha.json)
// ----------------------------------------------------------------------------
const BODY_W = 25.0; // X
const BODY_L = 50.0; // Y: -25 a +25
const BODY_H = 8.5;  // Z: 0 a 8.5

// ----------------------------------------------------------------------------
// Materiales (11 en total, <= 12)
// ----------------------------------------------------------------------------
const mats = {
  shrinkYellow: new THREE.MeshStandardMaterial({
    name: "shrinkYellow",
    color: 0xdcb424, // funda termorretráctil amarilla clásica
    roughness: 0.32,
    metalness: 0.04,
  }),
  xtYellow: new THREE.MeshStandardMaterial({
    name: "xtYellow",
    color: 0xe69f1a, // nailon XT60 ligeramente más cálido
    roughness: 0.44,
    metalness: 0.03,
  }),
  labelDark: new THREE.MeshStandardMaterial({
    name: "labelDark",
    color: 0x1a1d22,
    roughness: 0.62,
    metalness: 0.05,
  }),
  aluminumPlate: new THREE.MeshStandardMaterial({
    name: "aluminumPlate",
    color: 0xc2c8d0,
    roughness: 0.28,
    metalness: 0.86,
  }),
  pcbMask: new THREE.MeshStandardMaterial({
    name: "pcbMask",
    color: 0x0e5e46,
    roughness: 0.42,
    metalness: 0.08,
  }),
  wireRed: new THREE.MeshStandardMaterial({
    name: "wireRed",
    color: 0xc8322c,
    roughness: 0.54,
    metalness: 0.04,
  }),
  wireBlack: new THREE.MeshStandardMaterial({
    name: "wireBlack",
    color: 0x1a1d22,
    roughness: 0.66,
    metalness: 0.03,
  }),
  wireWhite: new THREE.MeshStandardMaterial({
    name: "wireWhite",
    color: 0xe6e7e2,
    roughness: 0.56,
    metalness: 0.02,
  }),
  brassBullet: new THREE.MeshStandardMaterial({
    name: "brassBullet",
    color: 0xdcb040,
    roughness: 0.22,
    metalness: 0.92,
  }),
  solderSilver: new THREE.MeshStandardMaterial({
    name: "solderSilver",
    color: 0xd0d4da,
    roughness: 0.2,
    metalness: 0.92,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x101317,
    roughness: 0.88,
    metalness: 0.1,
  }),
};

const col = crearColector();

// 1. Cuerpo principal con funda amarilla termorretráctil
const shell = cajaRedondeada(BODY_W, BODY_L, BODY_H, 1.4, 3);
shell.translate(0, 0, BODY_H / 2);
col.add(mats.shrinkYellow, shell);

// Ligero resalte rectangular superior simulando el disipador plano bajo la funda
const plateRidge = cajaRedondeada(18.5, 34.0, 1.15, 0.45, 2);
plateRidge.translate(0, 1.5, BODY_H + 0.15);
col.add(mats.shrinkYellow, plateRidge);

// Dos condensadores electrolíticos visibles asomando en la abertura -Y
for (const cx of [-6.0, -1.6]) {
  const cap = cilindro(2.8, 2.8, 4.4, 16);
  cap.translate(cx, -23.0, 4.2);
  col.add(mats.labelDark, cap);
}

// Boca oscura + canto de PCB verde y placa de aluminio en ambos extremos (±Y)
for (const sy of [-1, 1]) {
  const cav = new THREE.BoxGeometry(BODY_W - 3.6, 1.2, BODY_H - 2.6);
  cav.translate(0, sy * (BODY_L / 2 - 0.35), BODY_H / 2);
  col.add(mats.cavityDark, cav);

  const pcb = new THREE.BoxGeometry(BODY_W - 4.4, 1.6, 1.5);
  pcb.translate(0, sy * (BODY_L / 2 - 0.25), 2.8);
  col.add(mats.pcbMask, pcb);

  const hs = new THREE.BoxGeometry(17.2, 1.4, 1.2);
  hs.translate(0, sy * (BODY_L / 2 - 0.25), 6.2);
  col.add(mats.aluminumPlate, hs);
}

// Etiqueta/banda negra y serigrafía funcional legible en la cara superior (sin marcas)
const labelPlate = new THREE.BoxGeometry(16.0, 22.0, 0.12);
labelPlate.translate(0, 1.5, BODY_H + 0.72);
col.add(mats.labelDark, labelPlate);
addSerigrafia(col, mats.wireWhite, "30A", {
  x: 0,
  y: 6.2,
  z: BODY_H + 0.8,
  height: 4.4,
  stroke: 0.45,
  face: "top",
});
addSerigrafia(col, mats.wireWhite, "2-3S", {
  x: 0,
  y: 0.2,
  z: BODY_H + 0.8,
  height: 2.3,
  stroke: 0.26,
  face: "top",
});
addSerigrafia(col, mats.wireWhite, "BEC 5V", {
  x: 0,
  y: -4.8,
  z: BODY_H + 0.8,
  height: 1.85,
  stroke: 0.22,
  face: "top",
});

// Etiquetas en los extremos de la funda
addSerigrafia(col, mats.labelDark, "U V W", {
  x: 0,
  y: 21.8,
  z: BODY_H + 0.04,
  height: 1.8,
  stroke: 0.22,
  face: "top",
});
addSerigrafia(col, mats.labelDark, "+ - S", {
  x: 1.2,
  y: -21.8,
  z: BODY_H + 0.04,
  height: 1.75,
  stroke: 0.22,
  face: "top",
});

// 2. Tres cables de motor (+Y) con conectores bala dorados hembra de 3.5 mm
const phaseXs = [-7.0, 0.0, 7.0];
for (let i = 0; i < 3; i++) {
  const px = phaseXs[i];
  const pts = [
    [px * 0.85, 24.4, 4.2],
    [px * 0.95, 31.5, 4.5],
    [px, 38.0, 4.2],
    [px, 41.0, 4.2],
  ];
  col.add(mats.wireBlack, tuboCurvo(pts, 1.35, 14, 12));

  // Funda termorretráctil en la base del conector bala
  const shrink = cilindro(1.85, 1.85, 4.2, 16);
  shrink.translate(px, 40.6, 4.2);
  col.add(mats.labelDark, shrink);

  // Casquillo dorado hueco llegando exactamente a y = 45.5
  const bullet = cilindro(1.9, 1.9, 4.4, 16);
  bullet.translate(px, 43.3, 4.2);
  col.add(mats.brassBullet, bullet);
  const hole = cilindro(1.15, 1.15, 0.4, 14);
  hole.translate(px, 45.38, 4.2);
  col.add(mats.cavityDark, hole);
}

// 3. Cables de potencia (-Y) terminando en conector XT60 amarillo
const batSpecs = [
  { xStart: -7.5, xEnd: -8.6, mat: mats.wireRed },
  { xStart: -1.5, xEnd: -1.4, mat: mats.wireBlack },
];
for (const b of batSpecs) {
  const pts = [
    [b.xStart, -24.4, 4.2],
    [(b.xStart + b.xEnd) / 2, -31.5, 4.6],
    [b.xEnd, -38.5, 4.2],
  ];
  col.add(b.mat, tuboCurvo(pts, 1.85, 14, 12));
}

// Cuerpo del conector XT60 (chaflán característico + boca hueca real mirando hacia -Y)
const xtOuter = new THREE.Shape();
xtOuter.moveTo(-7.6, -4.0);
xtOuter.lineTo(5.8, -4.0);
xtOuter.lineTo(7.8, -2.0);
xtOuter.lineTo(7.8, 2.0);
xtOuter.lineTo(5.8, 4.0);
xtOuter.lineTo(-7.6, 4.0);
xtOuter.closePath();

// Base trasera maciza (donde entran los cables rojo y negro)
const xtBackGeo = new THREE.ExtrudeGeometry(xtOuter, {
  depth: 3.6,
  bevelEnabled: true,
  bevelSize: 0.2,
  bevelThickness: 0.2,
  bevelSegments: 1,
});
xtBackGeo.rotateX(Math.PI / 2);
xtBackGeo.translate(-5.0, -37.8, 4.2);
col.add(mats.xtYellow, xtBackGeo);

// Faldón frontal hueco (deja ver los 2 pines bala dorados reales dentro)
const xtSkirt = xtOuter.clone();
const xtHole = new THREE.Path();
xtHole.moveTo(-6.2, -2.7);
xtHole.lineTo(4.9, -2.7);
xtHole.lineTo(6.3, -1.3);
xtHole.lineTo(6.3, 1.3);
xtHole.lineTo(4.9, 2.7);
xtHole.lineTo(-6.2, 2.7);
xtHole.closePath();
xtSkirt.holes.push(xtHole);
const xtSkirtGeo = new THREE.ExtrudeGeometry(xtSkirt, {
  depth: 5.0,
  bevelEnabled: true,
  bevelSize: 0.14,
  bevelThickness: 0.14,
  bevelSegments: 1,
});
xtSkirtGeo.rotateX(Math.PI / 2);
xtSkirtGeo.translate(-5.0, -41.4, 4.2);
col.add(mats.xtYellow, xtSkirtGeo);

// Fondo oscuro en el interior de la cavidad + 2 pines bala dorados reales (VBAT=-8.6, GBAT=-1.4)
const xtFloor = new THREE.BoxGeometry(12.2, 0.5, 5.2);
xtFloor.translate(-5.0, -41.65, 4.2);
col.add(mats.cavityDark, xtFloor);
for (const bx of [-8.6, -1.4]) {
  const contact = cilindro(1.55, 1.55, 4.4, 18);
  contact.translate(bx, -43.9, 4.2);
  col.add(mats.brassBullet, contact);
  const bore = cilindro(0.88, 0.88, 0.4, 14);
  bore.translate(bx, -45.98, 4.2);
  col.add(mats.cavityDark, bore);
}

// 4. Cable plano de señal de 3 hilos (GND, 5V, SIG) + conector servo JR negro
const sigXs = [6.46, 9.0, 11.54];
const sigMats = [mats.wireBlack, mats.wireRed, mats.wireWhite];
for (let i = 0; i < 3; i++) {
  const sx = sigXs[i];
  const pts = [
    [4.6 + i * 1.45, -24.4, 2.6],
    [sx - 0.6, -30.5, 2.8],
    [sx, -35.8, 2.5],
  ];
  col.add(sigMats[i], tuboCurvo(pts, 0.56, 12, 8));
}

// Carcasa negra de 3 pines JR/Dupont hembra (hueca hacia -Y)
const jrW = 8.4, jrH = 9.0, jrD = 3.2;
const jrCenterY = -40.0, jrZ = 2.5;
const jrBody = cajaRedondeada(jrW, jrH - 1.2, jrD, 0.16, 1);
jrBody.translate(9.0, jrCenterY + 0.6, jrZ);
col.add(mats.labelDark, jrBody);
// Reborde frontal hueco con cavidades metálicas
const jrFront = new THREE.BoxGeometry(jrW, 1.6, jrD);
jrFront.translate(9.0, -43.4, jrZ);
col.add(mats.labelDark, jrFront);
for (let i = 0; i < 3; i++) {
  const sx = sigXs[i];
  const socketHole = new THREE.BoxGeometry(1.3, 0.9, 1.3);
  socketHole.translate(sx, -44.0, jrZ);
  col.add(mats.cavityDark, socketHole);

  const metalPin = new THREE.BoxGeometry(0.56, 1.2, 0.56);
  metalPin.translate(sx, -43.4, jrZ);
  col.add(mats.solderSilver, metalPin);
}

// ----------------------------------------------------------------------------
// Exportar GLB
// ----------------------------------------------------------------------------
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

const pinMap = {
  U: [-7.0, 45.5, 4.2],
  V: [0.0, 45.5, 4.2],
  W: [7.0, 45.5, 4.2],
  VBAT: [-8.6, -46.5, 4.2],
  GBAT: [-1.4, -46.5, 4.2],
  GND: [6.46, -44.0, 2.5],
  "5V": [9.0, -44.0, 2.5],
  SIG: [11.54, -44.0, 2.5],
};
for (const [name, pos] of Object.entries(pinMap)) {
  const n = new THREE.Object3D();
  n.name = "pin_" + name;
  n.position.set(...pos);
  scene.add(n);
}

const bytes = await exportarGLB(scene, join(dir, "modelo.glb"));
console.log(`esc-30a: ${(bytes / 1024).toFixed(1)} kB`);
