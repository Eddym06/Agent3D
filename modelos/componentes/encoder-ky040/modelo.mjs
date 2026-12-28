// modelos/componentes/encoder-ky040/modelo.mjs
// Módulo de encoder rotativo incremental KY-040 (EC11 + pulsador + 5 pines acodados).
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
  addResistorSMD,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const GLB_PATH = join(dir, "modelo.glb");

// Paleta KY-040: PCB negra mate, metal EC11 brillante, casquillo níquel + collarín latón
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
    roughness: 0.26,
    metalness: 0.88,
  }),
  solderSilver: new THREE.MeshStandardMaterial({
    name: "solderSilver",
    color: 0xd0d4da,
    roughness: 0.2,
    metalness: 0.92,
  }),
  brass: new THREE.MeshStandardMaterial({
    name: "brass",
    color: 0xc49f4f,
    roughness: 0.28,
    metalness: 0.86,
  }),
  icBlack: new THREE.MeshStandardMaterial({
    name: "icBlack",
    color: 0x252930,
    roughness: 0.44,
    metalness: 0.08,
  }),
  darkPlastic: new THREE.MeshStandardMaterial({
    name: "darkPlastic",
    color: 0x16191e,
    roughness: 0.68,
    metalness: 0.03,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x101317,
    roughness: 0.88,
    metalness: 0.08,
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

// Parámetros principales (mm)
const PCB_W = 26.2;
const PCB_H = 18.5;
const PCB_T = 1.6;
const Z_TOP = PCB_T;
const ENC_X = 3.0;
const ENC_Y = 0.0;

const HOLES = [
  { x: 10.3, y: 6.4, r: 1.4, padR: 2.05 },
  { x: 10.3, y: -6.4, r: 1.4, padR: 2.05 },
];

const PIN_X = -10.8;
const PIN_YS = [5.08, 2.54, 0.0, -2.54, -5.08]; // CLK, DT, SW, +, GND
const PIN_LABELS = ["CLK", "DT", "SW", "+", "GND"];
const PIN_TIP_X = -19.6;
const PIN_CENTER_Z = 4.14; // 1.6 + 2.54

// Colector del cuerpo fijo
const colBody = crearColector();

// 1. PCB negra FR-4 con dos agujeros metalizados de montaje
addPlacaPCB(colBody, mats, {
  width: PCB_W,
  height: PCB_H,
  thick: PCB_T,
  zBack: 0,
  cornerR: 1.2,
  holes: HOLES,
});

// 2. Tira de 5 pines acodados saliendo hacia -X (con menisco de soldadura abajo)
const PIN_W = 0.64;
const BEND_R = 1.05;
for (let i = 0; i < 5; i++) {
  const py = PIN_YS[i];
  // Pads en ambas caras
  for (const [zP, face] of [[0, "bot"], [Z_TOP, "top"]]) {
    const pad = cilindroZ(0.95, 0.95, 0.04, 14);
    pad.translate(PIN_X, py, zP + (face === "bot" ? -0.02 : 0.02));
    colBody.add(mats.solderSilver, pad);
  }
  // Bloque plástico negro del cabezal (junto al borde -X, encima de la PCB)
  const blk = cajaRedondeada(2.54, 2.46, 2.54, 0.22, 1);
  blk.translate(PIN_X - 1.27, py, PIN_CENTER_Z);
  colBody.add(mats.darkPlastic, blk);

  // Tramo vertical a través de la PCB hasta el codo (alineado exactamente al borde del arco)
  const zVertTop = PIN_CENTER_Z - BEND_R;
  const zVertBot = -0.7;
  const vertLen = zVertTop - zVertBot;
  addCaja(colBody, mats.solderSilver, PIN_W, PIN_W, vertLen, PIN_X, py, zVertBot + vertLen / 2);

  // Soldadura cóncava superior limpia (baja para no tapar el codo)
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

  // Codo 90° suave en plano XZ: conecta (PIN_X, PIN_CENTER_Z - BEND_R) -> (PIN_X - BEND_R, PIN_CENTER_Z)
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

  // Tramo horizontal hacia -X hasta la punta
  const xEnd = PIN_X - BEND_R;
  const tipLen = 0.42;
  const xShaftStart = PIN_TIP_X + tipLen;
  const horizLen = xEnd - xShaftStart;
  addCaja(colBody, mats.solderSilver, horizLen, PIN_W, PIN_W, xShaftStart + horizLen / 2, py, PIN_CENTER_Z);

  // Punta piramidal del pin
  const tipGeo = new THREE.ConeGeometry(PIN_W * 0.62, tipLen, 4);
  tipGeo.rotateY(Math.PI / 4);
  tipGeo.rotateZ(Math.PI / 2);
  const tipNI = tipGeo.toNonIndexed();
  tipNI.computeVertexNormals();
  tipNI.translate(PIN_TIP_X + tipLen / 2, py, PIN_CENTER_Z);
  colBody.add(mats.solderSilver, tipNI);

  // Soldadura cóncava inferior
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

// 3. Pistas y vías realistas (cara superior e inferior)
for (let i = 0; i < 5; i++) {
  const py = PIN_YS[i];
  const bendX = i === 0 || i === 4 ? -7.2 : -6.6 + i * 0.2;
  const targetY = i === 0 ? 2.5 : i === 1 ? -2.5 : i === 2 ? -3.0 : i === 3 ? 0.5 : 0.0;
  addPista(
    colBody,
    mats.pcbTrace,
    [
      [PIN_X + 0.9, py],
      [bendX, py],
      [bendX + 2.2, targetY],
      [ENC_X - 3.5, targetY],
    ],
    { width: 0.35, z: Z_TOP, face: "top" }
  );
  addPista(
    colBody,
    mats.pcbTrace,
    [
      [PIN_X + 0.9, py],
      [PIN_X + 3.2, py],
      [ENC_X - 4.0, py * 0.7],
    ],
    { width: 0.32, z: 0, face: "bot" }
  );
}
const vias = [
  [-5.6, 5.2], [-5.2, -4.8], [-2.2, 6.9], [-3.6, -3.5],
  [0.2, 7.6], [7.8, 7.4], [8.2, -7.2], [5.8, -5.8],
];
for (const [vx, vy] of vias) {
  addVia(colBody, mats, { x: vx, y: vy, zBack: 0, zFront: Z_TOP });
}

// 4. Resistencias SMD pull-up (R2=10k CLK, R3=10k DT, R1 sin poblar para SW)
addResistorSMD(colBody, mats, { x: -4.9, y: 5.08, z: Z_TOP, len: 2.0, wid: 1.25, h: 0.55, rotZ: 0 });
addResistorSMD(colBody, mats, { x: -4.9, y: 2.54, z: Z_TOP, len: 2.0, wid: 1.25, h: 0.55, rotZ: 0 });
// R1 sin poblar (pads metálicos vacíos)
addPadPlano(colBody, mats.solderSilver, { x: -5.65, y: 0.0, z: Z_TOP, w: 0.85, h: 1.3, face: "top" });
addPadPlano(colBody, mats.solderSilver, { x: -4.15, y: 0.0, z: Z_TOP, w: 0.85, h: 1.3, face: "top" });

// Serigrafía frontal limpia (sin solapes con soldaduras, vías ni resistencias)
for (let i = 0; i < 5; i++) {
  addSerigrafia(colBody, mats.silkWhite, PIN_LABELS[i], {
    x: -9.15,
    y: PIN_YS[i],
    z: Z_TOP,
    height: 0.96,
    stroke: 0.12,
    align: "left",
    face: "top",
  });
}
addSerigrafia(colBody, mats.silkWhite, "R2", { x: -4.9, y: 6.95, z: Z_TOP, height: 0.88, stroke: 0.11, align: "center" });
addSerigrafia(colBody, mats.silkWhite, "R3", { x: -4.9, y: 1.35, z: Z_TOP, height: 0.82, stroke: 0.10, align: "center" });
addSerigrafia(colBody, mats.silkWhite, "R1", { x: -4.9, y: -1.45, z: Z_TOP, height: 0.85, stroke: 0.10, align: "center" });
addSerigrafia(colBody, mats.silkWhite, "10K", { x: -4.9, y: -6.95, z: Z_TOP, height: 0.88, stroke: 0.11, align: "center" });

// Serigrafía dorsal legible
addSerigrafia(colBody, mats.silkWhite, "CLK DT SW + GND", {
  x: -2.0,
  y: 0.0,
  z: 0.0,
  height: 1.05,
  stroke: 0.13,
  align: "center",
  face: "bot",
  rotZ: Math.PI / 2,
});

// 5. Cuerpo del encoder EC11 (base plástica + cubierta metálica + pestañas de anclaje)
addCaja(colBody, mats.darkPlastic, 11.7, 11.7, 2.2, ENC_X, ENC_Y, Z_TOP + 1.1, 0.25, 1);
addCaja(colBody, mats.aluminumCap, 11.8, 11.8, 4.3, ENC_X, ENC_Y, Z_TOP + 2.2 + 2.15, 0.35, 2);
addCaja(colBody, mats.cavityDark, 11.88, 11.88, 0.2, ENC_X, ENC_Y, Z_TOP + 2.2);

// Pestañas laterales de anclaje metálico (en ±Y)
for (const sy of [-1, 1]) {
  addCaja(colBody, mats.aluminumCap, 3.2, 0.65, 5.2, ENC_X, ENC_Y + sy * 6.08, Z_TOP + 2.6, 0.1, 1);
  // Pata que atraviesa la PCB con pad y soldadura inferior
  addPadPlano(colBody, mats.solderSilver, { x: ENC_X, y: ENC_Y + sy * 6.08, z: 0, w: 3.2, h: 1.9, face: "bot" });
  addCaja(colBody, mats.solderSilver, 2.4, 0.55, 2.6, ENC_X, ENC_Y + sy * 6.08, Z_TOP - 1.1);
  addSoldadura(colBody, mats.solderSilver, {
    x: ENC_X,
    y: ENC_Y + sy * 6.08,
    z: 0,
    rBase: 1.45,
    rTop: 0.6,
    height: 1.15,
    face: "bot",
  });
}

// 5 pines eléctricos THT del EC11 (3 de encoder en +X, 2 de pulsador en -X)
for (const ey of [2.5, 0.0, -2.5]) {
  addCaja(colBody, mats.solderSilver, 0.6, 0.85, 3.1, ENC_X + 6.9, ENC_Y + ey, Z_TOP - 0.75);
  addSoldadura(colBody, mats.solderSilver, { x: ENC_X + 6.9, y: ENC_Y + ey, z: 0, rBase: 1.0, rTop: 0.4, height: 0.95, face: "bot" });
  addPadPlano(colBody, mats.solderSilver, { x: ENC_X + 6.9, y: ENC_Y + ey, z: Z_TOP, w: 1.4, h: 1.5, face: "top" });
}
for (const sy of [2.5, -2.5]) {
  addCaja(colBody, mats.solderSilver, 0.6, 0.85, 3.1, ENC_X - 6.9, ENC_Y + sy, Z_TOP - 0.75);
  addSoldadura(colBody, mats.solderSilver, { x: ENC_X - 6.9, y: ENC_Y + sy, z: 0, rBase: 1.0, rTop: 0.4, height: 0.95, face: "bot" });
  addPadPlano(colBody, mats.solderSilver, { x: ENC_X - 6.9, y: ENC_Y + sy, z: Z_TOP, w: 1.4, h: 1.5, face: "top" });
}

// 6. Collarín / casquillo roscado M7 × 0.75
const Z_BODY_TOP = Z_TOP + 6.5; // 8.1 mm
const BUSH_H = 5.0; // llega a 13.1 mm
const bushProfile = [
  [0.0, 0.0],
  [4.8, 0.0],
  [4.8, 0.45],
  [3.55, 0.55],
];
for (let i = 0; i < 6; i++) {
  const z0 = 0.75 + i * 0.65;
  bushProfile.push([3.5, z0]);
  bushProfile.push([3.22, z0 + 0.3]);
  bushProfile.push([3.5, z0 + 0.55]);
}
bushProfile.push([3.5, BUSH_H - 0.25]);
bushProfile.push([3.25, BUSH_H]);
bushProfile.push([3.08, BUSH_H]);
bushProfile.push([3.08, BUSH_H - 0.7]);
bushProfile.push([0.0, BUSH_H - 0.7]);

const gBush = revolucionZ(bushProfile, 32);
gBush.translate(ENC_X, ENC_Y, Z_BODY_TOP);
colBody.add(mats.aluminumCap, gBush);

// Anillo oscuro de holgura entre casquillo y eje
const gGap = cilindroZ(3.06, 3.06, 0.25, 28);
gGap.translate(ENC_X, ENC_Y, Z_BODY_TOP + BUSH_H - 0.15);
colBody.add(mats.cavityDark, gGap);

// Anillo base de latón satinado en la unión con la carcasa
const gCollar = cilindroZ(4.2, 4.4, 0.35, 28);
gCollar.translate(ENC_X, ENC_Y, Z_BODY_TOP + 0.45);
colBody.add(mats.brass, gCollar);

// 7. Nodo móvil "eje": eje metálico en D Ø6.0 × 15.0 mm (gira en Z)
const colEje = crearColector();
const SHAFT_R = 3.0;
const SHAFT_H = 15.0;
const ROUND_H = 3.0;
const FLAT_H = SHAFT_H - ROUND_H;
const FLAT_Y = 1.5;

const gNeck = cilindroZ(SHAFT_R - 0.05, SHAFT_R - 0.05, ROUND_H, 28);
gNeck.translate(0, 0, ROUND_H / 2);
colEje.add(mats.solderSilver, gNeck);

const dShape = new THREE.Shape();
const angStart = Math.asin(FLAT_Y / SHAFT_R);
const angEnd = Math.PI - angStart;
const arcPts = 24;
for (let i = 0; i <= arcPts; i++) {
  const a = angEnd + ((2 * Math.PI + angStart - angEnd) * i) / arcPts;
  const px = Math.cos(a) * SHAFT_R;
  const py = Math.sin(a) * SHAFT_R;
  if (i === 0) dShape.moveTo(px, py);
  else dShape.lineTo(px, py);
}
dShape.closePath();

const gDShaft = new THREE.ExtrudeGeometry(dShape, {
  depth: FLAT_H - 0.35,
  bevelEnabled: true,
  bevelThickness: 0.35,
  bevelSize: 0.22,
  bevelSegments: 2,
  curveSegments: 24,
});
gDShaft.translate(0, 0, ROUND_H);
colEje.add(mats.solderSilver, gDShaft);

// Escena final
const scene = new THREE.Scene();
const bodyGroup = colBody.buildGroup("body");
const ejeGroup = colEje.buildGroup("eje");
ejeGroup.position.set(ENC_X, ENC_Y, Z_BODY_TOP + BUSH_H);
scene.add(bodyGroup, ejeGroup);

// Nodos vacíos de pines
const pinNames = ["CLK", "DT", "SW", "VCC", "GND"];
for (let i = 0; i < pinNames.length; i++) {
  const pNode = new THREE.Object3D();
  pNode.name = "pin_" + pinNames[i];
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
console.log(`encoder-ky040: ${(bytes / 1024).toFixed(1)} kB`);
