// modelos/componentes/ventilador-4010/modelo.mjs
// Ventilador axial de 40 x 40 x 10 mm (5 V DC) con marco hueco, 4 agujeros M3,
// 4 soportes del cubo, 7 aspas curvas móviles y cable de 2 hilos con conector.
// Unidades: mm, +Z arriba, origen en centro de la cara inferior del marco.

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

function cilindroZ(rTop, rBot, h, segs = 24) {
  const g = cilindro(rTop, rBot, h, segs);
  g.rotateX(Math.PI / 2);
  return g;
}

// ----------------------------------------------------------------------------
// Cotas (según ficha.json)
// ----------------------------------------------------------------------------
const FRAME_S = 40.0;
const FRAME_H = 10.0;
const CORNER_R = 3.2;
const BORE_R = 18.6; // Ø37.2 mm
const HOLE_POS = 16.0; // paso 32.0 mm
const HOLE_R = 1.75; // Ø3.5 mm

const HUB_FIXED_R = 9.0;
const STRUT_H = 2.0; // z: 0 a 2.0

const IMP_HUB_R = 8.4;
const IMP_Z0 = 2.7; // holgura 0.7 mm sobre soportes
const IMP_Z1 = 9.3;
const BLADE_OUTER_R = 17.5; // holgura 1.1 mm contra túnel
const BLADE_COUNT = 7;

// ----------------------------------------------------------------------------
// Materiales (7 en total, <= 12)
// ----------------------------------------------------------------------------
const mats = {
  frameBlack: new THREE.MeshStandardMaterial({
    name: "frameBlack",
    color: 0x1b1e23, // PBT negro mate
    roughness: 0.64,
    metalness: 0.05,
  }),
  bladeDark: new THREE.MeshStandardMaterial({
    name: "bladeDark",
    color: 0x262b33, // ligero contraste satinado en el rotor
    roughness: 0.44,
    metalness: 0.08,
  }),
  labelSilver: new THREE.MeshStandardMaterial({
    name: "labelSilver",
    color: 0xd4d8de,
    roughness: 0.48,
    metalness: 0.12,
  }),
  wireRed: new THREE.MeshStandardMaterial({
    name: "wireRed",
    color: 0xc8322c,
    roughness: 0.54,
    metalness: 0.04,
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
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x101317,
    roughness: 0.88,
    metalness: 0.1,
  }),
};

function makeRoundedRectShape(w, h, r) {
  const s = new THREE.Shape();
  const hw = w / 2, hh = h / 2;
  s.moveTo(-hw + r, -hh);
  s.lineTo(hw - r, -hh);
  s.quadraticCurveTo(hw, -hh, hw, -hh + r);
  s.lineTo(hw, hh - r);
  s.quadraticCurveTo(hw, hh, hw - r, hh);
  s.lineTo(-hw + r, hh);
  s.quadraticCurveTo(-hw, hh, -hw, hh - r);
  s.lineTo(-hw, -hh + r);
  s.quadraticCurveTo(-hw, -hh, -hw + r, -hh);
  return s;
}

// ----------------------------------------------------------------------------
// 1. Nodo fijo: body (marco 40x40x10 + soportes del cubo + cable 2 hilos)
// ----------------------------------------------------------------------------
const colBody = crearColector();

// Marco exterior cuadrado con túnel central Ø37.2 mm y 4 agujeros M3 reales
// Se resta 2*bevelSize (0.5 mm) para mantener exactamente 40.0 × 40.0 mm
const frameShape = makeRoundedRectShape(FRAME_S - 0.5, FRAME_S - 0.5, CORNER_R - 0.25);
const boreHole = new THREE.Path();
boreHole.absarc(0, 0, BORE_R + 0.25, 0, Math.PI * 2, true);
frameShape.holes.push(boreHole);
for (const [hx, hy] of [
  [HOLE_POS, HOLE_POS],
  [-HOLE_POS, HOLE_POS],
  [-HOLE_POS, -HOLE_POS],
  [HOLE_POS, -HOLE_POS],
]) {
  const hole = new THREE.Path();
  hole.absarc(hx, hy, HOLE_R + 0.25, 0, Math.PI * 2, true);
  frameShape.holes.push(hole);
}
const frameGeo = new THREE.ExtrudeGeometry(frameShape, {
  depth: FRAME_H - 0.5,
  bevelEnabled: true,
  bevelSize: 0.25,
  bevelThickness: 0.25,
  bevelSegments: 2,
  curveSegments: 32,
});
frameGeo.translate(0, 0, 0.25);
colBody.add(mats.frameBlack, frameGeo);

// Cubo estator central fijo (en la cara de salida z = 0..2.0)
const fixedHub = cilindroZ(HUB_FIXED_R, HUB_FIXED_R, STRUT_H, 32);
fixedHub.translate(0, 0, STRUT_H / 2);
colBody.add(mats.frameBlack, fixedHub);

// 4 soportes curvos que unen el cubo estator con el marco
for (let i = 0; i < 4; i++) {
  const a = (i * Math.PI) / 2 + (i === 3 ? 0 : 0.14);
  const strutW = i === 3 ? 3.2 : 2.1; // el soporte inferior (-Y) es más ancho para guiar los cables
  const strut = cajaRedondeada(strutW, BORE_R - HUB_FIXED_R + 2.4, STRUT_H - 0.1, 0.25, 1);
  strut.translate(0, (HUB_FIXED_R + BORE_R) / 2, STRUT_H / 2);
  strut.rotateZ(a - Math.PI / 2);
  colBody.add(mats.frameBlack, strut);
}

// Etiqueta trasera circular (sin marca, con tensión/corriente)
const backLabel = cilindroZ(7.6, 7.6, 0.08, 28);
backLabel.translate(0, 0, 0.02);
colBody.add(mats.labelSilver, backLabel);
addSerigrafia(colBody, mats.cavityDark, "5V", {
  x: 0,
  y: 1.8,
  z: -0.04,
  height: 2.3,
  stroke: 0.28,
  face: "bot",
});
addSerigrafia(colBody, mats.cavityDark, "0.15A", {
  x: 0,
  y: -1.8,
  z: -0.04,
  height: 1.55,
  stroke: 0.2,
  face: "bot",
});

// Flecha discreta de dirección de giro / flujo de aire en el borde lateral +X del marco
const arrowShaft = new THREE.BoxGeometry(0.1, 4.4, 0.7);
arrowShaft.translate(FRAME_S / 2 + 0.04, 0, 5.0);
colBody.add(mats.bladeDark, arrowShaft);
const ahShape = new THREE.Shape();
ahShape.moveTo(0, -1.0);
ahShape.lineTo(1.7, 0);
ahShape.lineTo(0, 1.0);
ahShape.closePath();
const arrowHead = new THREE.ExtrudeGeometry(ahShape, { depth: 0.1, bevelEnabled: false });
arrowHead.rotateY(Math.PI / 2);
arrowHead.rotateX(Math.PI / 2);
arrowHead.translate(FRAME_S / 2 + 0.01, 2.2, 5.0);
colBody.add(mats.bladeDark, arrowHead);

// Salida de cables en -Y y conector blanco XH2.54 de 2 pines
const wirePts = [
  { xStart: -1.4, xEnd: -1.27, mat: mats.wireRed },
  { xStart: 1.4, xEnd: 1.27, mat: mats.frameBlack },
];
for (const w of wirePts) {
  const pts = [
    [w.xStart, -19.2, 2.2],
    [w.xStart, -22.5, 2.6],
    [w.xEnd, -26.8, 2.8],
  ];
  colBody.add(w.mat, tuboCurvo(pts, 0.68, 12, 10));
}

// Carcasa blanca XH2.54 de 2 pines hueca en -Y
const xhW = 7.4, xhH = 4.6, xhD = 4.4;
const xhY = -28.6, xhZ = 2.8;
const xhBack = new THREE.BoxGeometry(xhW, 1.0, xhD);
xhBack.translate(0, xhY + 1.8, xhZ);
colBody.add(mats.capWhite, xhBack);
for (const sx of [-1, 1]) {
  const sw = new THREE.BoxGeometry(0.85, xhH, xhD);
  sw.translate(sx * (xhW / 2 - 0.425), xhY, xhZ);
  colBody.add(mats.capWhite, sw);
}
for (const sz of [-1, 1]) {
  const sw = new THREE.BoxGeometry(xhW, xhH, 0.65);
  sw.translate(0, xhY, xhZ + sz * (xhD / 2 - 0.325));
  colBody.add(mats.capWhite, sw);
}
const xhFloor = new THREE.BoxGeometry(xhW - 1.7, 0.3, xhD - 1.3);
xhFloor.translate(0, xhY + 1.15, xhZ);
colBody.add(mats.cavityDark, xhFloor);

for (const px of [-1.27, 1.27]) {
  const pin = new THREE.BoxGeometry(0.58, 3.8, 0.58);
  pin.translate(px, -28.6, xhZ);
  colBody.add(mats.solderSilver, pin);
}

// ----------------------------------------------------------------------------
// 2. Nodo móvil: aspas (cubo rotor + 7 aspas curvas alabeadas)
// ----------------------------------------------------------------------------
const colAspas = crearColector();

// Cubo del impulsor (z = 2.7 a 9.3)
const impProf = [
  [0.01, IMP_Z0],
  [IMP_HUB_R, IMP_Z0],
  [IMP_HUB_R, IMP_Z1 - 0.8],
  [IMP_HUB_R - 0.8, IMP_Z1],
  [0.01, IMP_Z1],
];
colAspas.add(mats.bladeDark, revolucionZ(impProf, 36));

// Rebaje sutil y pequeño tapón central en el cubo superior (+Z)
const frontRing = cilindroZ(6.2, 6.2, 0.14, 28);
frontRing.translate(0, 0, IMP_Z1 + 0.02);
colAspas.add(mats.frameBlack, frontRing);
const frontDot = cilindroZ(1.9, 1.9, 0.18, 20);
frontDot.translate(0, 0, IMP_Z1 + 0.05);
colAspas.add(mats.labelSilver, frontDot);

// 7 aspas axiales curvas con mayor cuerda e inclinación real (~32°)
for (let i = 0; i < BLADE_COUNT; i++) {
  const a = (i * Math.PI * 2) / BLADE_COUNT;
  const bShape = new THREE.Shape();
  bShape.moveTo(IMP_HUB_R - 1.1, -2.9);
  bShape.quadraticCurveTo(12.2, -4.1, BLADE_OUTER_R, -4.6);
  bShape.quadraticCurveTo(BLADE_OUTER_R + 0.3, 0.3, BLADE_OUTER_R - 0.5, 4.4);
  bShape.quadraticCurveTo(12.6, 3.6, IMP_HUB_R - 1.1, 2.7);
  bShape.closePath();

  const bladeGeo = new THREE.ExtrudeGeometry(bShape, {
    depth: 0.72,
    bevelEnabled: true,
    bevelSize: 0.12,
    bevelThickness: 0.12,
    bevelSegments: 1,
    curveSegments: 16,
  });
  bladeGeo.translate(0, 0, -0.36);
  bladeGeo.rotateX(0.56);
  bladeGeo.translate(0, 0, (IMP_Z0 + IMP_Z1) / 2);
  bladeGeo.rotateZ(a);
  colAspas.add(mats.bladeDark, bladeGeo);
}

// ----------------------------------------------------------------------------
// 3. Exportar GLB
// ----------------------------------------------------------------------------
const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));
scene.add(colAspas.buildGroup("eje"));

for (const [name, pos] of [
  ["pin_M1", [-1.27, -30.5, 2.8]],
  ["pin_M2", [1.27, -30.5, 2.8]],
]) {
  const n = new THREE.Object3D();
  n.name = name;
  n.position.set(...pos);
  scene.add(n);
}

const holes = [
  [HOLE_POS, HOLE_POS],
  [-HOLE_POS, HOLE_POS],
  [-HOLE_POS, -HOLE_POS],
  [HOLE_POS, -HOLE_POS],
];
for (let i = 0; i < holes.length; i++) {
  const mk = new THREE.Object3D();
  mk.name = "tornillo_" + (i + 1);
  mk.position.set(holes[i][0], holes[i][1], FRAME_H);
  scene.add(mk);
}

const bytes = await exportarGLB(scene, join(dir, "modelo.glb"));
console.log(`ventilador-4010: ${(bytes / 1024).toFixed(1)} kB`);
