// modelos/componentes/joystick-ky023/modelo.mjs
// Módulo de joystick analógico de dos ejes KY-023 con pulsador (tipo PS2 / RKJXV).
// Unidades: mm. +Z arriba. Origen: centro de la PCB en planta, cara inferior en Z=0.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
  cajaRedondeada,
  addPlacaPCB,
  addPista,
  addVia,
  addPadPlano,
  addSerigrafia,
  addSoldadura,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const GLB_PATH = join(dir, "modelo.glb");

// Paleta KY-023 (10 materiales exactos -> 10 mallas)
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({
    name: "pcbMask",
    color: 0x1b1f25,
    roughness: 0.48,
    metalness: 0.08,
  }),
  pcbTrace: new THREE.MeshStandardMaterial({
    name: "pcbTrace",
    color: 0x2c3440,
    roughness: 0.34,
    metalness: 0.22,
  }),
  pcbEdge: new THREE.MeshStandardMaterial({
    name: "pcbEdge",
    color: 0x9b8f64,
    roughness: 0.78,
    metalness: 0.02,
  }),
  silkWhite: new THREE.MeshStandardMaterial({
    name: "silkWhite",
    color: 0xe6e8eb,
    roughness: 0.58,
    metalness: 0.02,
  }),
  aluminumCap: new THREE.MeshStandardMaterial({
    name: "aluminumCap",
    color: 0xc2c7ce,
    roughness: 0.28,
    metalness: 0.85,
  }),
  solderSilver: new THREE.MeshStandardMaterial({
    name: "solderSilver",
    color: 0xd0d4da,
    roughness: 0.2,
    metalness: 0.92,
  }),
  potGreen: new THREE.MeshStandardMaterial({
    name: "potGreen",
    color: 0x3b6e49, // verde característico de potenciómetros Alps/PS2
    roughness: 0.5,
    metalness: 0.05,
  }),
  darkPlastic: new THREE.MeshStandardMaterial({
    name: "darkPlastic",
    color: 0x171a1f,
    roughness: 0.68,
    metalness: 0.03,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x101317,
    roughness: 0.88,
    metalness: 0.08,
  }),
  rubberCap: new THREE.MeshStandardMaterial({
    name: "rubberCap",
    color: 0x262930,
    roughness: 0.78,
    metalness: 0.02,
  }),
};

function cilindroZ(rTop, rBot, h, segs = 24) {
  const g = new THREE.CylinderGeometry(rTop, rBot, h, segs);
  g.rotateX(Math.PI / 2);
  return g;
}

function addCaja(col, mat, w, d, h, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(w, d, h, r, segs) : new THREE.BoxGeometry(w, d, h);
  g.translate(x, y, z);
  col.add(mat, g);
}

// Dimensiones principales (mm)
const PCB_W = 34.0;
const PCB_H = 26.0;
const PCB_T = 1.6;
const Z_TOP = PCB_T;

const JOY_X = 1.5;
const JOY_Y = 0.0;
const PIVOT_Z = 12.2;

const HOLES = [
  { x: 13.5, y: 9.5, r: 1.5, padR: 2.35 },
  { x: 13.5, y: -9.5, r: 1.5, padR: 2.35 },
  { x: -10.5, y: 9.5, r: 1.5, padR: 2.35 },
  { x: -10.5, y: -9.5, r: 1.5, padR: 2.35 },
];

const PIN_X = -14.6;
const PIN_YS = [5.08, 2.54, 0.0, -2.54, -5.08]; // GND, +5V, VRx, VRy, SW
const PIN_LABELS = ["GND", "+5V", "VRX", "VRY", "SW"];
const PIN_NAMES = ["GND", "VCC", "VRx", "VRy", "SW"];
const PIN_TIP_X = -23.4;
const PIN_CENTER_Z = 4.14; // 1.6 + 2.54

// ============================================================================
// Cuerpo fijo (PCB, pines acodados, jaula metálica, potenciómetros, pulsador)
// ============================================================================
const colBody = crearColector();

addPlacaPCB(colBody, mats, {
  width: PCB_W,
  height: PCB_H,
  thick: PCB_T,
  zBack: 0,
  cornerR: 1.4,
  holes: HOLES,
});

// Tira de 5 pines acodados saliendo hacia -X
const PIN_W = 0.64;
const BEND_R = 1.05;
for (let i = 0; i < 5; i++) {
  const py = PIN_YS[i];
  for (const [zP, face] of [[0, "bot"], [Z_TOP, "top"]]) {
    const pad = cilindroZ(0.95, 0.95, 0.04, 14);
    pad.translate(PIN_X, py, zP + (face === "bot" ? -0.02 : 0.02));
    colBody.add(mats.solderSilver, pad);
  }
  const blk = cajaRedondeada(2.54, 2.46, 2.54, 0.22, 1);
  blk.translate(PIN_X - 1.27, py, PIN_CENTER_Z);
  colBody.add(mats.darkPlastic, blk);

  const zVertTop = PIN_CENTER_Z - BEND_R;
  const zVertBot = -0.7;
  const vertLen = zVertTop - zVertBot;
  addCaja(colBody, mats.solderSilver, PIN_W, PIN_W, vertLen, PIN_X, py, zVertBot + vertLen / 2);

  addSoldadura(colBody, mats.solderSilver, {
    x: PIN_X,
    y: py,
    z: Z_TOP,
    rBase: 0.8,
    rTop: 0.35,
    height: 0.42,
    face: "top",
    segs: 12,
  });

  const bendShape = new THREE.Shape();
  bendShape.absarc(0, 0, BEND_R + PIN_W / 2, 0, Math.PI / 2, false);
  bendShape.absarc(0, 0, BEND_R - PIN_W / 2, Math.PI / 2, 0, true);
  bendShape.closePath();
  const gBend = new THREE.ExtrudeGeometry(bendShape, {
    depth: PIN_W,
    bevelEnabled: false,
    curveSegments: 10,
  });
  gBend.translate(0, 0, -PIN_W / 2);
  gBend.rotateX(Math.PI / 2);
  gBend.translate(PIN_X - BEND_R, py, PIN_CENTER_Z - BEND_R);
  colBody.add(mats.solderSilver, gBend);

  const xEnd = PIN_X - BEND_R;
  const tipLen = 0.42;
  const xShaftStart = PIN_TIP_X + tipLen;
  const horizLen = xEnd - xShaftStart;
  addCaja(colBody, mats.solderSilver, horizLen, PIN_W, PIN_W, xShaftStart + horizLen / 2, py, PIN_CENTER_Z);

  const tipGeo = new THREE.ConeGeometry(PIN_W * 0.62, tipLen, 4);
  tipGeo.rotateY(Math.PI / 4);
  tipGeo.rotateZ(Math.PI / 2);
  const tipNI = tipGeo.toNonIndexed();
  tipNI.computeVertexNormals();
  tipNI.translate(PIN_TIP_X + tipLen / 2, py, PIN_CENTER_Z);
  colBody.add(mats.solderSilver, tipNI);

  addSoldadura(colBody, mats.solderSilver, {
    x: PIN_X,
    y: py,
    z: 0,
    rBase: 0.92,
    rTop: 0.36,
    height: 0.9,
    face: "bot",
    segs: 12,
  });
}

// Pistas y vías decorativas
for (let i = 0; i < 5; i++) {
  const py = PIN_YS[i];
  addPista(
    colBody,
    mats.pcbTrace,
    [
      [PIN_X + 0.9, py],
      [-10.2, py],
      [JOY_X - 6.0, py * 0.85],
    ],
    { width: 0.35, z: Z_TOP, face: "top" }
  );
  addPista(
    colBody,
    mats.pcbTrace,
    [
      [PIN_X + 0.9, py],
      [-9.2, py],
      [JOY_X - 4.0, py * 1.15],
    ],
    { width: 0.35, z: 0, face: "bot" }
  );
}
for (const [vx, vy] of [[-10.0, 7.2], [-10.0, -7.2], [11.8, 6.2], [11.8, -6.2], [2.0, 10.6], [2.0, -10.6]]) {
  addVia(colBody, mats, { x: vx, y: vy, zBack: 0, zFront: Z_TOP });
}

// Serigrafía superior (ordenada y sin solapes)
for (let i = 0; i < 5; i++) {
  addSerigrafia(colBody, mats.silkWhite, PIN_LABELS[i], {
    x: -13.0,
    y: PIN_YS[i],
    z: Z_TOP,
    height: 0.95,
    stroke: 0.12,
    align: "left",
    face: "top",
  });
}
addSerigrafia(colBody, mats.silkWhite, "GND +5V VRX VRY SW", {
  x: -10.4,
  y: 0.0,
  z: 0.0,
  height: 0.86,
  stroke: 0.11,
  align: "center",
  face: "bot",
  rotZ: Math.PI / 2,
});

// Carcasa metálica principal del joystick PS2 (base plástica + jaula metálica con boca circular)
const BOX_W = 16.0;
const BOX_D = 16.0;
const BASE_H = 2.0;
addCaja(colBody, mats.darkPlastic, BOX_W - 0.3, BOX_D - 0.3, BASE_H, JOY_X, JOY_Y, Z_TOP + BASE_H / 2, 0.25, 1);

// Jaula metálica superior (con hueco visual oscuro)
const CAGE_H = 9.0; // desde Z=3.6 hasta Z=12.6
const cageTopZ = Z_TOP + BASE_H + CAGE_H; // 12.6 mm
// 4 paredes para que la parte superior quede realmente hueca
const WT = 1.0;
addCaja(colBody, mats.aluminumCap, BOX_W, WT, CAGE_H, JOY_X, JOY_Y + BOX_D / 2 - WT / 2, Z_TOP + BASE_H + CAGE_H / 2, 0.18, 1);
addCaja(colBody, mats.aluminumCap, BOX_W, WT, CAGE_H, JOY_X, JOY_Y - BOX_D / 2 + WT / 2, Z_TOP + BASE_H + CAGE_H / 2, 0.18, 1);
addCaja(colBody, mats.aluminumCap, WT, BOX_D - 2 * WT, CAGE_H, JOY_X + BOX_W / 2 - WT / 2, JOY_Y, Z_TOP + BASE_H + CAGE_H / 2, 0.12, 1);
addCaja(colBody, mats.aluminumCap, WT, BOX_D - 2 * WT, CAGE_H, JOY_X - BOX_W / 2 + WT / 2, JOY_Y, Z_TOP + BASE_H + CAGE_H / 2, 0.12, 1);

// Fondo oscuro interior para dar profundidad (bajo para holgura al inclinar 23°)
addCaja(colBody, mats.cavityDark, BOX_W - 2.2, BOX_D - 2.2, 4.4, JOY_X, JOY_Y, Z_TOP + BASE_H + 2.2);

// Marco superior con abertura circular real
const rimShape = new THREE.Shape();
rimShape.moveTo(-BOX_W / 2, -BOX_D / 2);
rimShape.lineTo(BOX_W / 2, -BOX_D / 2);
rimShape.lineTo(BOX_W / 2, BOX_D / 2);
rimShape.lineTo(-BOX_W / 2, BOX_D / 2);
rimShape.closePath();
const rimHole = new THREE.Path();
rimHole.absarc(0, 0, 6.95, 0, Math.PI * 2, true);
rimShape.holes.push(rimHole);
const gRim = new THREE.ExtrudeGeometry(rimShape, {
  depth: 0.7,
  bevelEnabled: true,
  bevelThickness: 0.12,
  bevelSize: 0.12,
  bevelSegments: 1,
  curveSegments: 28,
});
gRim.translate(JOY_X, JOY_Y, cageTopZ - 0.5);
colBody.add(mats.aluminumCap, gRim);

// 4 patas de anclaje metálicas de la jaula con pad y soldadura en la cara inferior
for (const [sx, sy] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) {
  const fx = JOY_X + sx * 7.6;
  const fy = JOY_Y + sy * 6.5;
  addPadPlano(colBody, mats.solderSilver, { x: fx, y: fy, z: 0, w: 2.2, h: 2.8, face: "bot" });
  addCaja(colBody, mats.solderSilver, 1.0, 1.6, 3.0, fx, fy, 0.4);
  addSoldadura(colBody, mats.solderSilver, { x: fx, y: fy, z: 0, rBase: 1.35, rTop: 0.52, height: 1.05, face: "bot" });
}

// Dos potenciómetros verdes característicos (uno en +X para eje Y, otro en -Y para eje X)
// Potenciómetro 1 (+X)
addCaja(colBody, mats.potGreen, 3.4, 9.6, 9.6, JOY_X + BOX_W / 2 + 1.55, JOY_Y, Z_TOP + 5.8, 0.35, 1);
const gPotRim1 = cilindroZ(2.55, 2.55, 0.55, 20);
gPotRim1.rotateY(Math.PI / 2);
gPotRim1.translate(JOY_X + BOX_W / 2 + 3.25, JOY_Y, Z_TOP + 5.8);
colBody.add(mats.darkPlastic, gPotRim1);
const gPotHub1 = cilindroZ(1.05, 1.05, 0.72, 16);
gPotHub1.rotateY(Math.PI / 2);
gPotHub1.translate(JOY_X + BOX_W / 2 + 3.28, JOY_Y, Z_TOP + 5.8);
colBody.add(mats.solderSilver, gPotHub1);
// 3 pines del potenciómetro 1
for (const pyOff of [-2.54, 0, 2.54]) {
  const px = JOY_X + BOX_W / 2 + 1.9;
  const py = JOY_Y + pyOff;
  addCaja(colBody, mats.solderSilver, 0.6, 0.85, 3.0, px, py, 0.3);
  addSoldadura(colBody, mats.solderSilver, { x: px, y: py, z: 0, rBase: 0.9, rTop: 0.38, height: 0.9, face: "bot" });
}

// Potenciómetro 2 (-Y)
addCaja(colBody, mats.potGreen, 9.6, 3.4, 9.6, JOY_X, JOY_Y - BOX_D / 2 - 1.55, Z_TOP + 5.8, 0.35, 1);
const gPotRim2 = cilindroZ(2.55, 2.55, 0.55, 20);
gPotRim2.rotateX(Math.PI / 2);
gPotRim2.translate(JOY_X, JOY_Y - BOX_D / 2 - 3.25, Z_TOP + 5.8);
colBody.add(mats.darkPlastic, gPotRim2);
const gPotHub2 = cilindroZ(1.05, 1.05, 0.72, 16);
gPotHub2.rotateX(Math.PI / 2);
gPotHub2.translate(JOY_X, JOY_Y - BOX_D / 2 - 3.28, Z_TOP + 5.8);
colBody.add(mats.solderSilver, gPotHub2);
// 3 pines del potenciómetro 2
for (const pxOff of [-2.54, 0, 2.54]) {
  const px = JOY_X + pxOff;
  const py = JOY_Y - BOX_D / 2 - 1.9;
  addCaja(colBody, mats.solderSilver, 0.85, 0.6, 3.0, px, py, 0.3);
  addSoldadura(colBody, mats.solderSilver, { x: px, y: py, z: 0, rBase: 0.9, rTop: 0.38, height: 0.9, face: "bot" });
}

// Pulsador táctil SW lateral en +Y (con 4 pines soldados abajo)
addCaja(colBody, mats.darkPlastic, 6.0, 4.0, 5.2, JOY_X, JOY_Y + BOX_D / 2 + 1.8, Z_TOP + 2.6, 0.25, 1);
addCaja(colBody, mats.aluminumCap, 6.1, 1.2, 2.2, JOY_X, JOY_Y + BOX_D / 2 + 3.4, Z_TOP + 3.4, 0.15, 1);
for (const [dx, dy] of [[-2.2, 1.5], [2.2, 1.5], [-2.2, 3.0], [2.2, 3.0]]) {
  const px = JOY_X + dx;
  const py = JOY_Y + BOX_D / 2 + dy;
  addSoldadura(colBody, mats.solderSilver, { x: px, y: py, z: 0, rBase: 0.85, rTop: 0.35, height: 0.85, face: "bot" });
}

// Etiquetas serigrafiadas de los potenciómetros
addSerigrafia(colBody, mats.silkWhite, "SW", { x: JOY_X, y: 11.4, z: Z_TOP, height: 0.9, stroke: 0.12, align: "center" });

// ============================================================================
// Nodos móviles anidados: eje_x (X) -> eje_y (Y) -> palanca y capuchón
// ============================================================================
const colStick = crearColector();

// Cúpula guardapolvo que pivota dentro de la abertura circular con holgura real (±23°)
const domeProfile = [
  [0.0, -0.3],
  [4.5, -0.3],
  [5.45, 1.45],
  [5.05, 3.35],
  [2.7, 5.0],
  [2.7, 9.8],
  [0.0, 9.8],
];
const gDome = revolucionZ(domeProfile, 28);
colStick.add(mats.darkPlastic, gDome);

// Tallo superior + capuchón ergonómico cóncavo de goma (Ø25 mm)
const capProfile = [
  [0.0, 9.2],
  [2.9, 9.2],
  [3.6, 12.6],
  [8.4, 13.8],
  [11.4, 15.6],
  [12.5, 17.6],
  [12.5, 19.6],
  [11.5, 20.6],
  [9.2, 20.4],
  [6.0, 19.2],
  [0.0, 18.6],
];
const gCap = revolucionZ(capProfile, 36);
colStick.add(mats.rubberCap, gCap);

// Anillo de agarre elevado en el borde de la copa del pulgar
const gGrip = new THREE.TorusGeometry(10.8, 0.45, 8, 36);
gGrip.translate(0, 0, 20.3);
colStick.add(mats.rubberCap, gGrip);

// Escena final
const scene = new THREE.Scene();
const bodyGroup = colBody.buildGroup("body");
const ejeXGroup = new THREE.Group();
ejeXGroup.name = "eje_x";
ejeXGroup.position.set(JOY_X, JOY_Y, PIVOT_Z);

const ejeYGroup = colStick.buildGroup("eje_y");
ejeYGroup.position.set(0, 0, 0);
ejeXGroup.add(ejeYGroup);
scene.add(bodyGroup, ejeXGroup);

// Nodos vacíos de pines
for (let i = 0; i < PIN_NAMES.length; i++) {
  const pNode = new THREE.Object3D();
  pNode.name = "pin_" + PIN_NAMES[i];
  pNode.position.set(PIN_TIP_X, PIN_YS[i], PIN_CENTER_Z);
  scene.add(pNode);
}

// Marcas de tornillos de montaje
for (let i = 0; i < HOLES.length; i++) {
  const mNode = new THREE.Object3D();
  mNode.name = "tornillo_" + (i + 1);
  mNode.position.set(HOLES[i].x, HOLES[i].y, Z_TOP);
  scene.add(mNode);
}

const bytes = await exportarGLB(scene, GLB_PATH);
console.log(`joystick-ky023: ${(bytes / 1024).toFixed(1)} kB`);
