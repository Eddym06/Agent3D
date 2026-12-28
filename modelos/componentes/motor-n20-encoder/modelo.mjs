// modelos/componentes/motor-n20-encoder/modelo.mjs
// Micromotor reductor N20 con encoder magnético de efecto Hall (6 pines).
// Unidades: mm, +Z arriba, origen en el centro de la cara delantera de la caja reductora;
// eje en D hacia +Z, cuerpo del motor y encoder hacia -Z.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
  cilindro,
  cajaRedondeada,
  addSerigrafia,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

// ----------------------------------------------------------------------------
// Cotas (según ficha.json)
// ----------------------------------------------------------------------------
const GB_W = 12.0; // X: -6.0 a +6.0
const GB_H = 10.0; // Y: -5.0 a +5.0
const GB_L = 9.0;  // Z: -9.0 a 0.0
const PLATE_T = 1.2;

const HOLE_XS = [-4.5, 4.5];
const HOLE_R = 0.8; // M1.6

const BOSS_R = 2.0; // Ø4.0 mm
const BOSS_H = 0.8;

const SHAFT_R = 1.5; // Ø3.0 mm
const SHAFT_FLAT_Y = 1.0; // plano en Y=+1.0 -> 1.5 + 1.0 = 2.5 mm entre plano y arco
const SHAFT_L = 10.0;
const BORE_R = SHAFT_R + 0.16;

const CAN_Z0 = -24.1;
const CAN_Z1 = -GB_L; // -9.0
const CAN_R = 6.0;
const CAN_HALF_Y = 5.0;

const CAP_Z0 = -26.0;
const MAG_Z0 = -27.6;
const MAG_Z1 = -26.1;

const PCB_W = 13.2;
const PCB_Y0 = -8.8; // extensión inferior para el conector de 6 pines
const PCB_Y1 = 5.0;
const PCB_H = PCB_Y1 - PCB_Y0; // 13.8
const PCB_CY = (PCB_Y0 + PCB_Y1) / 2; // -1.9
const PCB_Z0 = -29.3;
const PCB_Z1 = -28.1; // espesor 1.2 mm

const PIN_XS = [-5, -3, -1, 1, 3, 5]; // paso 2.0 mm (JST PH 6P)
const PIN_NAMES = ["M1", "GND", "A", "B", "VCC", "M2"];
const PIN_TIP_Y = -9.6;
const PIN_Z = -29.6;

// ----------------------------------------------------------------------------
// Materiales (11 en total, <= 12)
// ----------------------------------------------------------------------------
const mats = {
  brass: new THREE.MeshStandardMaterial({
    name: "brass",
    color: 0xc99f44,
    roughness: 0.28,
    metalness: 0.88,
  }),
  steelCan: new THREE.MeshStandardMaterial({
    name: "steelCan",
    color: 0xc0c6ce,
    roughness: 0.28,
    metalness: 0.88,
  }),
  shaftSteel: new THREE.MeshStandardMaterial({
    name: "shaftSteel",
    color: 0xd6dce4,
    roughness: 0.16,
    metalness: 0.94,
  }),
  capWhite: new THREE.MeshStandardMaterial({
    name: "capWhite",
    color: 0xe2e3dc,
    roughness: 0.56,
    metalness: 0.02,
  }),
  magnetDark: new THREE.MeshStandardMaterial({
    name: "magnetDark",
    color: 0x2a2d33,
    roughness: 0.48,
    metalness: 0.25,
  }),
  pcbMask: new THREE.MeshStandardMaterial({
    name: "pcbMask",
    color: 0x0e5e46, // verde clásico de placa encoder N20
    roughness: 0.42,
    metalness: 0.08,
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
  icBlack: new THREE.MeshStandardMaterial({
    name: "icBlack",
    color: 0x24282f,
    roughness: 0.42,
    metalness: 0.08,
  }),
  darkPlastic: new THREE.MeshStandardMaterial({
    name: "darkPlastic",
    color: 0x171a1f,
    roughness: 0.68,
    metalness: 0.03,
  }),
  solderSilver: new THREE.MeshStandardMaterial({
    name: "solderSilver",
    color: 0xd0d4da,
    roughness: 0.2,
    metalness: 0.92,
  }),
};

// ----------------------------------------------------------------------------
// Utilidades de geometría
// ----------------------------------------------------------------------------
function cilindroZ(rTop, rBot, h, segs = 16) {
  const g = cilindro(rTop, rBot, h, segs);
  g.rotateX(Math.PI / 2);
  return g;
}

function makeRoundedRectShape(w, h, r = 0.8) {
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

function makeFlatCanShape(r, halfY) {
  const s = new THREE.Shape();
  const a = Math.asin(THREE.MathUtils.clamp(halfY / r, -1, 1));
  s.absarc(0, 0, r, -a, a, false);
  s.absarc(0, 0, r, Math.PI - a, Math.PI + a, false);
  s.closePath();
  return s;
}

function makeSpurGear(outerR, rootR, teeth, thick) {
  const s = new THREE.Shape();
  const step = (Math.PI * 2) / teeth;
  for (let i = 0; i < teeth; i++) {
    const a0 = i * step;
    const a1 = a0 + step * 0.18;
    const a2 = a0 + step * 0.34;
    const a3 = a0 + step * 0.62;
    const a4 = a0 + step * 0.78;
    if (i === 0) s.moveTo(Math.cos(a0) * rootR, Math.sin(a0) * rootR);
    else s.lineTo(Math.cos(a0) * rootR, Math.sin(a0) * rootR);
    s.lineTo(Math.cos(a1) * rootR, Math.sin(a1) * rootR);
    s.lineTo(Math.cos(a2) * outerR, Math.sin(a2) * outerR);
    s.lineTo(Math.cos(a3) * outerR, Math.sin(a3) * outerR);
    s.lineTo(Math.cos(a4) * rootR, Math.sin(a4) * rootR);
  }
  s.closePath();
  const g = new THREE.ExtrudeGeometry(s, {
    depth: thick,
    bevelEnabled: false,
    curveSegments: 1,
  });
  return g;
}

function makeDShaftShape(r, flatY) {
  const s = new THREE.Shape();
  const halfX = Math.sqrt(Math.max(0.01, r * r - flatY * flatY));
  const aStart = Math.atan2(flatY, -halfX);
  const aEnd = Math.atan2(flatY, halfX);
  // Arco largo desde aStart pasando por -Y hasta aEnd (en sentido antihorario)
  s.absarc(0, 0, r, aStart, aEnd + Math.PI * 2, false);
  s.lineTo(-halfX, flatY);
  s.closePath();
  return s;
}

// ----------------------------------------------------------------------------
// 1. Nodo fijo: body
// ----------------------------------------------------------------------------
const colBody = crearColector();

// --- 1a. Caja reductora de latón (abierta por los lados para ver engranajes) ---
const frontPlateShape = makeRoundedRectShape(GB_W, GB_H, 0.7);
const boreHole = new THREE.Path();
boreHole.absarc(0, 0, BORE_R, 0, Math.PI * 2, true);
frontPlateShape.holes.push(boreHole);
for (const hx of HOLE_XS) {
  const h = new THREE.Path();
  h.absarc(hx, 0, HOLE_R, 0, Math.PI * 2, true);
  frontPlateShape.holes.push(h);
}
const frontPlate = new THREE.ExtrudeGeometry(frontPlateShape, {
  depth: PLATE_T,
  bevelEnabled: true,
  bevelSize: 0.08,
  bevelThickness: 0.08,
  bevelSegments: 1,
  curveSegments: 16,
});
// Mantener cara delantera exacta en z = 0
frontPlate.translate(0, 0, -PLATE_T - 0.08);
colBody.add(mats.brass, frontPlate);

// Resalte cilíndrico delantero hueco (buje del eje)
const bossProf = [
  [BORE_R, 0.0],
  [BOSS_R, 0.0],
  [BOSS_R, BOSS_H - 0.14],
  [BOSS_R - 0.14, BOSS_H],
  [BORE_R + 0.08, BOSS_H],
  [BORE_R, BOSS_H - 0.08],
  [BORE_R, 0.0],
];
colBody.add(mats.brass, revolucionZ(bossProf, 24));

// Placa trasera de la reductora (z = -9.0 a -7.8)
const backPlateShape = makeRoundedRectShape(GB_W, GB_H, 0.7);
const backPlate = new THREE.ExtrudeGeometry(backPlateShape, {
  depth: PLATE_T,
  bevelEnabled: true,
  bevelSize: 0.06,
  bevelThickness: 0.06,
  bevelSegments: 1,
  curveSegments: 12,
});
backPlate.translate(0, 0, -GB_L + 0.06);
colBody.add(mats.brass, backPlate);

// Dos paredes cortas / pilares de esquina de la reductora (deja ventana grande a ambos lados)
const pillarPositions = [
  [-5.25, 4.15],
  [5.25, 4.15],
  [-5.25, -4.15],
  [5.25, -4.15],
];
for (const [px, py] of pillarPositions) {
  const p = cajaRedondeada(1.3, 1.5, GB_L - 2 * PLATE_T + 0.2, 0.15, 1);
  p.translate(px, py, -GB_L / 2);
  colBody.add(mats.brass, p);
}

// Placas delgadas de unión superior e inferior con ranura para dejar entrever los engranajes
const topBridge = new THREE.BoxGeometry(5.6, 0.9, GB_L - 2 * PLATE_T + 0.2);
topBridge.translate(0, 4.55, -GB_L / 2);
colBody.add(mats.brass, topBridge);
const botBridge = new THREE.BoxGeometry(5.6, 0.9, GB_L - 2 * PLATE_T + 0.2);
botBridge.translate(0, -4.55, -GB_L / 2);
colBody.add(mats.brass, botBridge);

// Tornillos / pasadores frontales pequeños de sujeción de la placa
for (const [sx, sy] of [[-5.1, 3.8], [5.1, -3.8]]) {
  const rivet = cilindroZ(0.55, 0.55, 0.25, 10);
  rivet.translate(sx, sy, 0.05);
  colBody.add(mats.shaftSteel, rivet);
}

// Tren de engranajes visibles en el interior (latón y acero alternados)
const gears = [
  { x: 0.0, y: 0.0, r: 4.5, root: 3.7, t: 16, z: -3.2, thick: 1.2, mat: mats.brass },
  { x: 3.0, y: 1.4, r: 2.9, root: 2.3, t: 12, z: -4.5, thick: 1.1, mat: mats.shaftSteel },
  { x: -2.9, y: -1.5, r: 3.1, root: 2.5, t: 12, z: -5.7, thick: 1.1, mat: mats.brass },
  { x: 2.1, y: -2.0, r: 3.0, root: 2.4, t: 12, z: -6.9, thick: 1.1, mat: mats.shaftSteel },
  { x: -1.7, y: 1.8, r: 3.2, root: 2.6, t: 13, z: -4.4, thick: 1.0, mat: mats.brass },
  { x: 0.0, y: 0.0, r: 2.4, root: 1.8, t: 10, z: -7.5, thick: 1.0, mat: mats.shaftSteel },
];
for (const gr of gears) {
  const g = makeSpurGear(gr.r, gr.root, gr.t, gr.thick);
  g.translate(gr.x, gr.y, gr.z);
  colBody.add(gr.mat, g);
}
// Ejes internos de los engranajes (a lo largo de Z entre placa trasera y delantera)
for (const [ax, ay] of [[3.0, 1.4], [-2.9, -1.5], [2.1, -2.0], [-1.7, 1.8]]) {
  const pin = cilindroZ(0.55, 0.55, GB_L - 1.0, 10);
  pin.translate(ax, ay, -GB_L / 2);
  colBody.add(mats.shaftSteel, pin);
}

// --- 1b. Carcasa metálica del motor N20 ---
const canShape = makeFlatCanShape(CAN_R, CAN_HALF_Y);
const canGeo = new THREE.ExtrudeGeometry(canShape, {
  depth: CAN_Z1 - CAN_Z0 - 0.16,
  bevelEnabled: true,
  bevelSize: 0.1,
  bevelThickness: 0.08,
  bevelSegments: 1,
  curveSegments: 36,
});
canGeo.translate(0, 0, CAN_Z0 + 0.08);
colBody.add(mats.steelCan, canGeo);

// Ranuras / hendiduras de ventilación y estampado en las caras planas del motor
for (const side of [-1, 1]) {
  const slot1 = new THREE.BoxGeometry(3.2, 0.16, 1.2);
  slot1.translate(0, side * CAN_HALF_Y, -11.4);
  colBody.add(mats.icBlack, slot1);
  const slot2 = new THREE.BoxGeometry(3.2, 0.16, 1.2);
  slot2.translate(0, side * CAN_HALF_Y, -21.8);
  colBody.add(mats.icBlack, slot2);
}

// --- 1c. Tapa trasera plástica blanca del motor ---
const capShape = makeFlatCanShape(CAN_R - 0.18, CAN_HALF_Y - 0.18);
const capGeo = new THREE.ExtrudeGeometry(capShape, {
  depth: CAN_Z0 - CAP_Z0,
  bevelEnabled: false,
  curveSegments: 32,
});
capGeo.translate(0, 0, CAP_Z0);
colBody.add(mats.capWhite, capGeo);

// Pestañas laterales de cobre/latón del motor saliendo hacia la placa del encoder
for (const tx of [-4.6, 4.6]) {
  const tab = new THREE.BoxGeometry(1.1, 0.35, 3.0);
  tab.translate(tx, -3.5, -26.8);
  colBody.add(mats.brass, tab);
}

// --- 1d. Disco magnético trasero (ferrita oscura con marcas de polos, normal en Z) ---
const magDisk = cilindroZ(4.4, 4.4, MAG_Z1 - MAG_Z0, 32);
magDisk.translate(0, 0, (MAG_Z0 + MAG_Z1) / 2);
colBody.add(mats.magnetDark, magDisk);

// Aro/casquillo central metálico del disco magnético
const magHub = cilindroZ(1.3, 1.3, 2.0, 16);
magHub.translate(0, 0, (MAG_Z0 + MAG_Z1) / 2 - 0.05);
colBody.add(mats.shaftSteel, magHub);

// Ligeras estrías para simular los polos del anillo magnético
for (let i = 0; i < 6; i++) {
  const a = (i * Math.PI) / 3;
  const mark = new THREE.BoxGeometry(1.4, 0.35, 0.08);
  mark.rotateZ(a);
  mark.translate(Math.cos(a) * 3.1, Math.sin(a) * 3.1, MAG_Z1 + 0.02);
  colBody.add(mats.pcbEdge, mark);
}

// --- 1e. Placa PCB trasera del encoder (sándwich FR-4 + máscara verde) ---
const pcbShape = makeRoundedRectShape(PCB_W, PCB_H, 0.8);
// Núcleo FR-4 visible en el canto
const pcbCore = new THREE.ExtrudeGeometry(pcbShape, {
  depth: 1.04,
  bevelEnabled: false,
  curveSegments: 10,
});
pcbCore.translate(0, PCB_CY, PCB_Z0 + 0.08);
colBody.add(mats.pcbEdge, pcbCore);

// Máscara delantera y trasera (sándwich)
const maskFront = new THREE.ExtrudeGeometry(pcbShape, {
  depth: 0.09,
  bevelEnabled: false,
  curveSegments: 10,
});
maskFront.translate(0, PCB_CY, PCB_Z1 - 0.09);
colBody.add(mats.pcbMask, maskFront);

const maskBack = new THREE.ExtrudeGeometry(pcbShape, {
  depth: 0.09,
  bevelEnabled: false,
  curveSegments: 10,
});
maskBack.translate(0, PCB_CY, PCB_Z0);
colBody.add(mats.pcbMask, maskBack);

// Sensores Hall (dos SOT-23) en la cara que mira al disco magnético (+Z de la PCB)
for (const hx of [-2.4, 2.4]) {
  const hall = cajaRedondeada(2.0, 1.3, 0.75, 0.08, 1);
  hall.translate(hx, 1.8, PCB_Z1 + 0.36);
  colBody.add(mats.icBlack, hall);
  // 3 terminales
  for (const dx of [-0.65, 0, 0.65]) {
    const leg = new THREE.BoxGeometry(0.32, 0.45, 0.2);
    leg.translate(hx + dx, 1.05, PCB_Z1 + 0.1);
    colBody.add(mats.solderSilver, leg);
  }
}

// Pequeños SMD (resistencias/condensadores pull-up) en la cara trasera (-Z de la PCB)
for (const [sx, sy] of [[-4.0, 2.7], [-1.5, 2.7], [1.5, 2.7], [4.0, 2.7], [0, 3.9]]) {
  const smd = new THREE.BoxGeometry(1.4, 0.75, 0.45);
  smd.translate(sx, sy, PCB_Z0 - 0.22);
  colBody.add(mats.icBlack, smd);
  for (const end of [-0.65, 0.65]) {
    const pad = new THREE.BoxGeometry(0.32, 0.8, 0.48);
    pad.translate(sx + end, sy, PCB_Z0 - 0.22);
    colBody.add(mats.solderSilver, pad);
  }
}

// Soldaduras de los dos terminales del motor en la cara trasera
for (const tx of [-4.6, 4.6]) {
  const pad = cilindroZ(0.65, 0.65, 0.18, 14);
  pad.translate(tx, -3.7, PCB_Z0 - 0.08);
  colBody.add(mats.solderSilver, pad);
}

// --- 1f. Conector de 6 pines JST PH 2.0 mm (en borde -Y de la PCB, salida hueca hacia -Y) ---
const connW = 12.6;
const connH = 4.6; // a lo largo de Y
const connD = 3.4; // a lo largo de Z
const connZ = PIN_Z; // centrado en Z=-29.6
const connTopY = -5.6;
const connBotY = connTopY - connH; // -10.2

// Base posterior maciza (hacia +Y)
const connBack = new THREE.BoxGeometry(connW, 1.0, connD);
connBack.translate(0, connTopY - 0.5, connZ);
colBody.add(mats.capWhite, connBack);

// Paredes laterales (izquierda / derecha)
for (const sx of [-1, 1]) {
  const sideW = new THREE.BoxGeometry(0.65, connH, connD);
  sideW.translate(sx * (connW / 2 - 0.325), (connTopY + connBotY) / 2, connZ);
  colBody.add(mats.capWhite, sideW);
}
// Paredes superior e inferior en Z (boca hueca real mirando hacia -Y)
for (const sz of [-1, 1]) {
  const wall = new THREE.BoxGeometry(connW, connH, 0.55);
  wall.translate(0, (connTopY + connBotY) / 2, connZ + sz * (connD / 2 - 0.275));
  colBody.add(mats.capWhite, wall);
}
// Fondo oscuro al final de la cavidad (no en la boca)
const connFloor = new THREE.BoxGeometry(connW - 1.3, 0.3, connD - 1.1);
connFloor.translate(0, connTopY - 1.15, connZ);
colBody.add(mats.darkPlastic, connFloor);

// Pequeñas muescas guía en el labio superior del conector JST
for (const gx of [-4.2, 4.2]) {
  const guide = new THREE.BoxGeometry(0.9, 1.2, 0.35);
  guide.translate(gx, connBotY + 0.6, connZ + connD / 2 - 0.72);
  colBody.add(mats.capWhite, guide);
}

// 6 pines metálicos reales visibles DENTRO de la cavidad + soldaduras en la PCB
for (let i = 0; i < PIN_XS.length; i++) {
  const px = PIN_XS[i];
  const pin = new THREE.BoxGeometry(0.48, 3.8, 0.48);
  pin.translate(px, PIN_TIP_Y + 2.0, PIN_Z);
  colBody.add(mats.solderSilver, pin);

  // Punta biselada/visible del pin en PIN_TIP_Y
  const tip = new THREE.BoxGeometry(0.36, 0.4, 0.36);
  tip.translate(px, PIN_TIP_Y + 0.1, PIN_Z);
  colBody.add(mats.solderSilver, tip);

  // Soldadura en la cara delantera (+Z) de la PCB
  const solder = cilindroZ(0.55, 0.55, 0.36, 12);
  solder.translate(px, -7.2, PCB_Z1 + 0.14);
  colBody.add(mats.solderSilver, solder);
}

// Serigrafía trasera legible: pines + etiquetas funcionales (cara -Z, sin solapar soldaduras)
const shortLabels = ["M1", "G", "A", "B", "V", "M2"];
for (let i = 0; i < shortLabels.length; i++) {
  addSerigrafia(colBody, mats.silkWhite, shortLabels[i], {
    x: PIN_XS[i],
    y: -1.9,
    z: PCB_Z0 - 0.04,
    height: 1.0,
    stroke: 0.14,
    face: "bot",
  });
}
addSerigrafia(colBody, mats.silkWhite, "ENC", {
  x: 0,
  y: 0.55,
  z: PCB_Z0 - 0.04,
  height: 1.35,
  stroke: 0.18,
  face: "bot",
});

// ----------------------------------------------------------------------------
// 2. Nodo móvil: eje (en [0,0,0], gira alrededor de +Z)
// ----------------------------------------------------------------------------
const colEje = crearColector();
const dShape = makeDShaftShape(SHAFT_R, SHAFT_FLAT_Y);
const shaftGeo = new THREE.ExtrudeGeometry(dShape, {
  depth: SHAFT_L - 0.18,
  bevelEnabled: true,
  bevelSize: 0.09,
  bevelThickness: 0.09,
  bevelSegments: 1,
  curveSegments: 22,
});
shaftGeo.translate(0, 0, -0.05);
colEje.add(mats.shaftSteel, shaftGeo);

// Muñón interior que atraviesa el buje sin chocar con los engranajes
const innerShaft = cilindroZ(SHAFT_R - 0.06, SHAFT_R - 0.06, 1.4, 16);
innerShaft.translate(0, 0, -0.5);
colEje.add(mats.shaftSteel, innerShaft);

// ----------------------------------------------------------------------------
// 3. Exportar GLB
// ----------------------------------------------------------------------------
const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));
scene.add(colEje.buildGroup("eje"));

for (let i = 0; i < PIN_NAMES.length; i++) {
  const pinNode = new THREE.Object3D();
  pinNode.name = "pin_" + PIN_NAMES[i];
  pinNode.position.set(PIN_XS[i], PIN_TIP_Y, PIN_Z);
  scene.add(pinNode);
}

const salida = new THREE.Object3D();
salida.name = "salida";
salida.position.set(0, 0, SHAFT_L);
scene.add(salida);

for (let i = 0; i < HOLE_XS.length; i++) {
  const mk = new THREE.Object3D();
  mk.name = "tornillo_" + (i + 1);
  mk.position.set(HOLE_XS[i], 0, 0);
  scene.add(mk);
}

const bytes = await exportarGLB(scene, join(dir, "modelo.glb"));
console.log(`motor-n20-encoder: ${(bytes / 1024).toFixed(1)} kB`);
