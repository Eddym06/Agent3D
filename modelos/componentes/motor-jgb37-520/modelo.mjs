// modelos/componentes/motor-jgb37-520/modelo.mjs
// Motorreductor JGB37-520 de 12 V con encoder magnético y mazo de 6 hilos (XH2.54).
// Unidades: mm, +Z arriba, origen en centro de la cara delantera de la reductora Ø37 mm.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
  cilindro,
  tuboCurvo,
  addTornilloPhillips,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

function cilindroZ(rTop, rBot, h, segs = 20) {
  const g = cilindro(rTop, rBot, h, segs);
  g.rotateX(Math.PI / 2);
  return g;
}

// ----------------------------------------------------------------------------
// Cotas (según ficha.json)
// ----------------------------------------------------------------------------
const GB_R = 18.5; // Ø37 mm
const GB_L = 24.0; // z: -24 a 0
const MOT_R = 16.5; // Ø33 mm
const MOT_L = 24.0; // z: -48 a -24

const BOSS_R = 6.0; // Ø12 mm
const BOSS_H = 5.0; // z: 0 a 5
const SHAFT_OFF_Y = 7.0;
const SHAFT_R = 3.0; // Ø6 mm
const SHAFT_FLAT_Y = 2.5; // 3.0 + 2.5 = 5.5 mm
const SHAFT_L = 16.0;
const BORE_R = SHAFT_R + 0.28;

const PCD_R = 15.5; // Ø31 mm
const HOLE_ANGLES_DEG = [30, 90, 150, 210, 270, 330];
const HOLE_PTS = HOLE_ANGLES_DEG.map((deg) => {
  const a = (deg * Math.PI) / 180;
  return [+(Math.cos(a) * PCD_R).toFixed(2), +(Math.sin(a) * PCD_R).toFixed(2)];
});

const ENC_Z0 = -58.0;
const ENC_Z1 = -48.0;

const PIN_XS = [-6.35, -3.81, -1.27, 1.27, 3.81, 6.35]; // paso 2.54 mm
const PIN_NAMES = ["M1", "GND", "A", "B", "VCC", "M2"];
const PIN_TIP_Y = -26.2;
const PIN_Z = -54.5;

// ----------------------------------------------------------------------------
// Materiales (12 exactos, <= 12)
// ----------------------------------------------------------------------------
const mats = {
  gearboxMetal: new THREE.MeshStandardMaterial({
    name: "gearboxMetal",
    color: 0xa4aab3,
    roughness: 0.34,
    metalness: 0.84,
  }),
  steelCan: new THREE.MeshStandardMaterial({
    name: "steelCan",
    color: 0xc2c8d0,
    roughness: 0.26,
    metalness: 0.88,
  }),
  shaftSteel: new THREE.MeshStandardMaterial({
    name: "shaftSteel",
    color: 0xd8dee6,
    roughness: 0.16,
    metalness: 0.94,
  }),
  darkPlastic: new THREE.MeshStandardMaterial({
    name: "darkPlastic",
    color: 0x1a1d22,
    roughness: 0.68,
    metalness: 0.04,
  }),
  pcbMask: new THREE.MeshStandardMaterial({
    name: "pcbMask",
    color: 0x0e5e46,
    roughness: 0.42,
    metalness: 0.08,
  }),
  capWhite: new THREE.MeshStandardMaterial({
    name: "capWhite",
    color: 0xe6e7e2,
    roughness: 0.56,
    metalness: 0.02,
  }),
  solderSilver: new THREE.MeshStandardMaterial({
    name: "solderSilver",
    color: 0xd0d4da,
    roughness: 0.2,
    metalness: 0.92,
  }),
  wireRed: new THREE.MeshStandardMaterial({
    name: "wireRed",
    color: 0xc8322c,
    roughness: 0.52,
    metalness: 0.04,
  }),
  wireYellow: new THREE.MeshStandardMaterial({
    name: "wireYellow",
    color: 0xdcb428,
    roughness: 0.52,
    metalness: 0.04,
  }),
  wireGreen: new THREE.MeshStandardMaterial({
    name: "wireGreen",
    color: 0x2c9448,
    roughness: 0.52,
    metalness: 0.04,
  }),
  wireBlue: new THREE.MeshStandardMaterial({
    name: "wireBlue",
    color: 0x2464b8,
    roughness: 0.52,
    metalness: 0.04,
  }),
};

function makeDShaftShape(r, flatY) {
  const s = new THREE.Shape();
  const halfX = Math.sqrt(Math.max(0.01, r * r - flatY * flatY));
  const aStart = Math.atan2(flatY, -halfX);
  const aEnd = Math.atan2(flatY, halfX);
  s.absarc(0, 0, r, aStart, aEnd + Math.PI * 2, false);
  s.lineTo(-halfX, flatY);
  s.closePath();
  return s;
}

// ----------------------------------------------------------------------------
// 1. Nodo fijo: body
// ----------------------------------------------------------------------------
const colBody = crearColector();

// --- 1a. Placa frontal de la reductora Ø37 mm con 6 agujeros M3 huecos + paso del eje ---
const faceShape = new THREE.Shape();
faceShape.absarc(0, 0, GB_R, 0, Math.PI * 2, false);
const bore = new THREE.Path();
bore.absarc(0, SHAFT_OFF_Y, BORE_R, 0, Math.PI * 2, true);
faceShape.holes.push(bore);
for (const [hx, hy] of HOLE_PTS) {
  const h = new THREE.Path();
  h.absarc(hx, hy, 1.5, 0, Math.PI * 2, true); // M3
  faceShape.holes.push(h);
}
const frontPlate = new THREE.ExtrudeGeometry(faceShape, {
  depth: 2.6,
  bevelEnabled: true,
  bevelSize: 0.2,
  bevelThickness: 0.2,
  bevelSegments: 1,
  curveSegments: 36,
});
frontPlate.translate(0, 0, -2.8);
colBody.add(mats.gearboxMetal, frontPlate);

// Cuerpo cilíndrico principal de la reductora Ø37 mm (z = -24.0 a -2.6)
const gbProf = [
  [MOT_R - 0.5, -GB_L],
  [GB_R - 0.4, -GB_L],
  [GB_R, -GB_L + 0.5],
  [GB_R, -2.4],
  [GB_R - 0.1, -2.4],
  [GB_R - 0.1, -2.7],
  [MOT_R - 0.5, -2.7],
];
colBody.add(mats.gearboxMetal, revolucionZ(gbProf, 40));

// Fondo oscuro interior detrás de la placa frontal para que los agujeros M3 tengan profundidad
const holeBack = cilindroZ(GB_R - 0.8, GB_R - 0.8, 0.8, 28);
holeBack.translate(0, 0, -3.5);
colBody.add(mats.darkPlastic, holeBack);

// 3 cabezas pequeñas de tornillo en el escalón trasero de la reductora (en Z)
for (const ang of [Math.PI * 0.2, Math.PI * 0.8, Math.PI * 1.5]) {
  const sx = Math.cos(ang) * (GB_R - 1.35);
  const sy = Math.sin(ang) * (GB_R - 1.35);
  const screw = cilindroZ(1.05, 1.05, 0.85, 12);
  screw.translate(sx, sy, -GB_L - 0.35);
  colBody.add(mats.shaftSteel, screw);
}

// Resalte excéntrico delantero Ø12 mm (en Y = +7.0, z = 0..5.0)
const bossProf = [
  [BORE_R, -0.2],
  [BOSS_R, -0.2],
  [BOSS_R, BOSS_H - 0.4],
  [BOSS_R - 0.4, BOSS_H],
  [BORE_R + 0.35, BOSS_H],
  [BORE_R, BOSS_H - 0.35],
  [BORE_R, -0.2],
];
const bossGeo = revolucionZ(bossProf, 32);
bossGeo.translate(0, SHAFT_OFF_Y, 0);
colBody.add(mats.gearboxMetal, bossGeo);

// Retén oscuro en la boca del resalte
const sealRing = revolucionZ(
  [
    [BORE_R + 0.05, BOSS_H - 0.6],
    [BORE_R + 0.8, BOSS_H - 0.6],
    [BORE_R + 0.8, BOSS_H - 0.08],
    [BORE_R + 0.05, BOSS_H - 0.08],
    [BORE_R + 0.05, BOSS_H - 0.6],
  ],
  24
);
sealRing.translate(0, SHAFT_OFF_Y, 0);
colBody.add(mats.darkPlastic, sealRing);

// --- 1b. Motor 520 Ø33 mm (z = -48.0 a -24.0) ---
const motProf = [
  [MOT_R - 1.0, -GB_L - MOT_L],
  [MOT_R, -GB_L - MOT_L + 0.8],
  [MOT_R, -GB_L - 1.0],
  [MOT_R - 0.6, -GB_L - 0.8],
  [MOT_R - 0.6, -GB_L],
];
colBody.add(mats.steelCan, revolucionZ(motProf, 40));

// Ranuras de ventilación oscuras en los costados del motor 520
for (const ang of [0, Math.PI, Math.PI * 0.5]) {
  const vent = new THREE.BoxGeometry(1.8, 0.35, 11.0);
  vent.rotateZ(ang + Math.PI / 2);
  vent.translate(Math.cos(ang) * (MOT_R - 0.04), Math.sin(ang) * (MOT_R - 0.04), -GB_L - MOT_L * 0.52);
  colBody.add(mats.darkPlastic, vent);
}

// --- 1c. Carcasa trasera del encoder magnético (anillo protector negro + PCB verde visible) ---
const encCap = revolucionZ(
  [
    [13.8, ENC_Z0],
    [MOT_R - 1.6, ENC_Z0],
    [MOT_R - 0.5, ENC_Z0 + 0.9],
    [MOT_R - 0.5, ENC_Z1],
    [MOT_R - 1.4, ENC_Z1],
    [MOT_R - 1.4, ENC_Z0 + 1.2],
    [13.8, ENC_Z0 + 1.2],
    [13.8, ENC_Z0],
  ],
  36
);
colBody.add(mats.darkPlastic, encCap);

// Placa verde circular del encoder visible al dorso (con ligera holgura respecto al aro)
const pcbDisk = cilindroZ(14.1, 14.1, 1.4, 36);
pcbDisk.translate(0, 0, ENC_Z0 + 1.5);
colBody.add(mats.pcbMask, pcbDisk);

// Dos pequeños tornillos Phillips en la placa trasera, bien adelantados para evitar Z-fighting
for (const tx of [-9.5, 9.5]) {
  addTornilloPhillips(colBody, { solderSilver: mats.shaftSteel, cavityDark: mats.darkPlastic }, {
    x: tx,
    y: 4.5,
    z: ENC_Z0 + 0.85,
    radius: 1.5,
    height: 0.75,
    face: "bot",
  });
}

// Detalle central en la PCB trasera: cubierta del sensor / resistencias SMD
const rearHub = cilindroZ(3.2, 3.2, 0.8, 20);
rearHub.translate(0, 0, ENC_Z0 + 0.7);
colBody.add(mats.darkPlastic, rearHub);
for (const [rx, ry] of [[-4.8, -4.2], [4.8, -4.2], [0, -6.2]]) {
  const smd = new THREE.BoxGeometry(2.6, 1.4, 0.7);
  smd.translate(rx, ry, ENC_Z0 + 0.65);
  colBody.add(mats.darkPlastic, smd);
}

// Pequeña salida/pasacables negro pegado a la carcasa del encoder
const connMount = new THREE.BoxGeometry(15.2, 2.2, 4.4);
connMount.translate(0, -15.6, PIN_Z);
colBody.add(mats.darkPlastic, connMount);

// Conector blanco XH2.54 de 6 pines al final del cable corto (hueco en -Y)
const xhW = 17.6;
const xhH = 4.6;
const xhD = 4.6;
const xhY = -24.2;
// Carcasa XH
const xhBack = new THREE.BoxGeometry(xhW, 1.0, xhD);
xhBack.translate(0, xhY + 1.8, PIN_Z);
colBody.add(mats.capWhite, xhBack);
for (const sx of [-1, 1]) {
  const sw = new THREE.BoxGeometry(0.9, xhH, xhD);
  sw.translate(sx * (xhW / 2 - 0.45), xhY, PIN_Z);
  colBody.add(mats.capWhite, sw);
}
for (const sz of [-1, 1]) {
  const sw = new THREE.BoxGeometry(xhW, xhH, 0.7);
  sw.translate(0, xhY, PIN_Z + sz * (xhD / 2 - 0.35));
  colBody.add(mats.capWhite, sw);
}
// Fondo oscuro interior
const xhFloor = new THREE.BoxGeometry(xhW - 1.8, 0.3, xhD - 1.4);
xhFloor.translate(0, xhY + 1.15, PIN_Z);
colBody.add(mats.darkPlastic, xhFloor);

// 6 cables de colores estándar bien visibles (Rojo=M1, Negro=GND, Amarillo=A, Verde=B, Azul=VCC, Blanco=M2)
const wireMats = [
  mats.wireRed,
  mats.darkPlastic,
  mats.wireYellow,
  mats.wireGreen,
  mats.wireBlue,
  mats.capWhite,
];
for (let i = 0; i < PIN_XS.length; i++) {
  const px = PIN_XS[i];
  const pts = [
    [px, -16.1, PIN_Z],
    [px, -18.6, PIN_Z + (i % 2 === 0 ? 0.55 : -0.55)],
    [px, -22.2, PIN_Z],
  ];
  const wire = tuboCurvo(pts, 0.64, 14, 10);
  colBody.add(wireMats[i], wire);

  // Pin metálico visible dentro del XH2.54 llegando justo a PIN_TIP_Y
  const pin = new THREE.BoxGeometry(0.55, 4.4, 0.55);
  pin.translate(px, PIN_TIP_Y + 2.2, PIN_Z);
  colBody.add(mats.solderSilver, pin);
}

// ----------------------------------------------------------------------------
// 2. Nodo móvil: eje (en [0, 7.0, 0], gira alrededor de +Z)
// ----------------------------------------------------------------------------
const colEje = crearColector();
const dShape = makeDShaftShape(SHAFT_R, SHAFT_FLAT_Y);
const shaftGeo = new THREE.ExtrudeGeometry(dShape, {
  depth: SHAFT_L - 0.36,
  bevelEnabled: true,
  bevelSize: 0.14,
  bevelThickness: 0.18,
  bevelSegments: 1,
  curveSegments: 28,
});
shaftGeo.translate(0, 0, 0.18);
colEje.add(mats.shaftSteel, shaftGeo);

// ----------------------------------------------------------------------------
// 3. Exportar GLB
// ----------------------------------------------------------------------------
const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));
const ejeGroup = colEje.buildGroup("eje");
ejeGroup.position.set(0, SHAFT_OFF_Y, 0);
scene.add(ejeGroup);

for (let i = 0; i < PIN_NAMES.length; i++) {
  const n = new THREE.Object3D();
  n.name = "pin_" + PIN_NAMES[i];
  n.position.set(PIN_XS[i], PIN_TIP_Y, PIN_Z);
  scene.add(n);
}

const salida = new THREE.Object3D();
salida.name = "salida";
salida.position.set(0, SHAFT_OFF_Y, SHAFT_L);
scene.add(salida);

for (let i = 0; i < HOLE_PTS.length; i++) {
  const [hx, hy] = HOLE_PTS[i];
  const mk = new THREE.Object3D();
  mk.name = "tornillo_" + (i + 1);
  mk.position.set(hx, hy, 0);
  scene.add(mk);
}

const bytes = await exportarGLB(scene, join(dir, "modelo.glb"));
console.log(`motor-jgb37-520: ${(bytes / 1024).toFixed(1)} kB`);
