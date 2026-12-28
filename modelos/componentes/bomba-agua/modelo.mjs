// modelos/componentes/bomba-agua/modelo.mjs
// Minibomba de agua sumergible horizontal de corriente continua (3–6 V DC).
// Unidades: mm, +Z arriba, origen en centro de la base inferior; entrada en +X, salida en +Z, cables en -X.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
  cilindro,
  cajaRedondeada,
  tuboCurvo,
  addSerigrafia,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

function cilindroX(rTop, rBot, h, segs = 28) {
  const g = cilindro(rTop, rBot, h, segs);
  g.rotateZ(Math.PI / 2);
  return g;
}
function cilindroZ(rTop, rBot, h, segs = 24) {
  const g = cilindro(rTop, rBot, h, segs);
  g.rotateX(Math.PI / 2);
  return g;
}

// ----------------------------------------------------------------------------
// Cotas (según ficha.json)
// ----------------------------------------------------------------------------
const BODY_R = 11.8; // Ø23.6 mm
const CENTER_Z = 12.0;
const NOZ_OUT_R = 3.75; // Ø7.5 mm
const NOZ_IN_R = 2.35; // Ø4.7 mm

// ----------------------------------------------------------------------------
// Materiales (7 en total, <= 12)
// ----------------------------------------------------------------------------
const mats = {
  absWhite: new THREE.MeshStandardMaterial({
    name: "absWhite",
    color: 0xe6e4dc, // plástico ABS blanco roto típico de la minibomba
    roughness: 0.42,
    metalness: 0.02,
  }),
  seamDark: new THREE.MeshStandardMaterial({
    name: "seamDark",
    color: 0x2a2e35, // junta/resina trasera oscura
    roughness: 0.72,
    metalness: 0.04,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x101317,
    roughness: 0.88,
    metalness: 0.1,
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
  solderSilver: new THREE.MeshStandardMaterial({
    name: "solderSilver",
    color: 0xd0d4da,
    roughness: 0.22,
    metalness: 0.92,
  }),
  labelGray: new THREE.MeshStandardMaterial({
    name: "labelGray",
    color: 0x4b525c,
    roughness: 0.62,
    metalness: 0.05,
  }),
};

const col = crearColector();

// 1. Base de apoyo plana (z: 0 a 2.8) con nervios de refuerzo y ranura inferior
const base = cajaRedondeada(28.0, 20.0, 2.8, 0.7, 2);
base.translate(-1.5, 0, 1.4);
col.add(mats.absWhite, base);

// Patas/almohadillas antideslizantes y canal central en la cara inferior
for (const sy of [-6.8, 6.8]) {
  const pad = cajaRedondeada(24.0, 3.2, 0.28, 0.2, 1);
  pad.translate(-1.5, sy, 0.08);
  col.add(mats.seamDark, pad);
}
const botRib = new THREE.BoxGeometry(18.0, 1.2, 0.2);
botRib.translate(-1.5, 0, 0.06);
col.add(mats.seamDark, botRib);

// 2. Cuerpo cilíndrico principal del motor (x: -18.5 a +8.5, Ø23.6 mm)
const bodyProf = [
  [0.01, -18.5],
  [BODY_R - 1.2, -18.5],
  [BODY_R, -17.0],
  [BODY_R, 8.2],
  [BODY_R - 0.5, 8.6],
  [0.01, 8.6],
];
const bodyGeo = revolucionZ(bodyProf, 36);
bodyGeo.rotateY(Math.PI / 2);
bodyGeo.translate(0, 0, CENTER_Z);
col.add(mats.absWhite, bodyGeo);

// Junta oscura de estanqueidad en la unión cuerpo/cámara voluta
const seamRing = cilindroX(BODY_R + 0.12, BODY_R + 0.12, 0.9, 36);
seamRing.translate(8.8, 0, CENTER_Z);
col.add(mats.seamDark, seamRing);

// 3. Cámara voluta delantera (x: 9.2 a 18.5) ligeramente abombada
const voluteProf = [
  [0.01, 9.2],
  [BODY_R + 0.2, 9.2],
  [BODY_R + 0.2, 16.5],
  [BODY_R - 1.4, 18.4],
  [NOZ_OUT_R + 0.8, 18.6],
  [0.01, 18.6],
];
const voluteGeo = revolucionZ(voluteProf, 36);
voluteGeo.rotateY(Math.PI / 2);
voluteGeo.translate(0, 0, CENTER_Z);
col.add(mats.absWhite, voluteGeo);

// 4. Boquilla horizontal de ENTRADA (+X: x = 18.0 a 28.0, hueca de verdad)
const inProf = [
  [NOZ_IN_R, 17.5],
  [NOZ_OUT_R + 0.6, 17.5],
  [NOZ_OUT_R + 0.6, 19.2],
  [NOZ_OUT_R, 19.2],
  [NOZ_OUT_R, 26.2],
  [NOZ_OUT_R + 0.35, 26.5],
  [NOZ_OUT_R, 27.9],
  [NOZ_IN_R + 0.15, 28.0],
  [NOZ_IN_R, 27.8],
  [NOZ_IN_R, 17.5],
];
const inGeo = revolucionZ(inProf, 28);
inGeo.rotateY(Math.PI / 2);
inGeo.translate(0, 0, CENTER_Z);
col.add(mats.absWhite, inGeo);

// Fondo oscuro en el interior del conducto de entrada (más profundo y visible)
const inPlug = cilindroX(NOZ_IN_R - 0.04, NOZ_IN_R - 0.04, 1.2, 24);
inPlug.translate(22.2, 0, CENTER_Z);
col.add(mats.cavityDark, inPlug);

// Nervio triangular de unión entre la boquilla vertical de salida y la voluta
const gusset = cajaRedondeada(3.8, 1.6, 5.0, 0.35, 1);
gusset.translate(10.0, 4.2, 22.8);
col.add(mats.absWhite, gusset);

// 5. Boquilla vertical de SALIDA (+Z: z = 19.0 a 33.0, desplazada tangencialmente a x=13.5, y=4.2)
const outX = 13.5, outY = 4.2;
const outBoss = cilindroZ(NOZ_OUT_R + 1.4, NOZ_OUT_R + 1.4, 5.2, 24);
outBoss.translate(outX, outY, 20.4);
col.add(mats.absWhite, outBoss);

const outProf = [
  [NOZ_IN_R, 21.0],
  [NOZ_OUT_R + 0.4, 21.0],
  [NOZ_OUT_R, 22.0],
  [NOZ_OUT_R, 30.8],
  [NOZ_OUT_R + 0.35, 31.2],
  [NOZ_OUT_R, 32.8],
  [NOZ_IN_R + 0.15, 33.0],
  [NOZ_IN_R, 32.8],
  [NOZ_IN_R, 21.0],
];
const outGeo = revolucionZ(outProf, 28);
outGeo.translate(outX, outY, 0);
col.add(mats.absWhite, outGeo);

const outPlug = cilindroZ(NOZ_IN_R - 0.04, NOZ_IN_R - 0.04, 1.2, 24);
outPlug.translate(outX, outY, 27.6);
col.add(mats.cavityDark, outPlug);

// 6. Tapa trasera sellada con resina epoxi + pasacables + 2 hilos con puntas estañadas
const rearPotting = cilindroX(BODY_R - 1.6, BODY_R - 1.6, 1.4, 30);
rearPotting.translate(-18.6, 0, CENTER_Z);
col.add(mats.seamDark, rearPotting);

const grommet = cajaRedondeada(3.2, 8.2, 4.4, 0.5, 1);
grommet.translate(-19.5, 0, 9.5);
col.add(mats.seamDark, grommet);

const wireSpecs = [
  { y0: -2.0, y1: -2.6, mat: mats.wireRed },
  { y0: 2.0, y1: 2.6, mat: mats.wireBlack },
];
for (const w of wireSpecs) {
  const pts = [
    [-20.2, w.y0, 9.5],
    [-24.0, w.y0 * 1.15, 8.0],
    [-27.5, w.y1, 6.0],
    [-30.2, w.y1, 5.5],
  ];
  col.add(w.mat, tuboCurvo(pts, 0.85, 14, 10));

  // Punta metálica estañada llegando exactamente a x = -32.5
  const tip = cilindroX(0.48, 0.48, 2.6, 12);
  tip.translate(-31.2, w.y1, 5.5);
  col.add(mats.solderSilver, tip);
}

// Indicación funcional centrada en el lomo superior (sin cortes contra la curvatura)
addSerigrafia(col, mats.labelGray, "3-6V DC", {
  x: -4.5,
  y: 0,
  z: CENTER_Z + BODY_R + 0.04,
  height: 2.8,
  stroke: 0.3,
  face: "top",
});

// ----------------------------------------------------------------------------
// Exportar GLB
// ----------------------------------------------------------------------------
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));
const eje = new THREE.Group(); eje.name = "eje"; scene.add(eje); // El rodete va dentro: no se ve

for (const [name, pos] of [
  ["pin_M1", [-32.5, -2.6, 5.5]],
  ["pin_M2", [-32.5, 2.6, 5.5]],
  ["entrada", [28.0, 0.0, CENTER_Z]],
  ["salida", [outX, outY, 33.0]],
]) {
  const n = new THREE.Object3D();
  n.name = name;
  n.position.set(...pos);
  scene.add(n);
}

const bytes = await exportarGLB(scene, join(dir, "modelo.glb"));
console.log(`bomba-agua: ${(bytes / 1024).toFixed(1)} kB`);
