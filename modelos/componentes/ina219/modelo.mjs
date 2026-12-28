// modelos/componentes/ina219/modelo.mjs
// Módulo sensor de corriente y tensión I2C INA219 con shunt R100 y borna de 2 vías.
// Unidades: mm. +Z arriba. Origen: centro de la PCB en planta, cara inferior en Z=0.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  cajaRedondeada,
  addPlacaPCB,
  addPista,
  addVia,
  addPadPlano,
  addSerigrafia,
  addSoldadura,
  addSOIC,
  addResistorSMD,
  addCapacitorSMD,
  addTornilloPhillips,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const GLB_PATH = join(dir, "modelo.glb");

// Paleta INA219: PCB azul + borna verde (10 materiales -> 10 mallas)
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({
    name: "pcbMask",
    color: 0x114d94,
    roughness: 0.42,
    metalness: 0.08,
  }),
  pcbTrace: new THREE.MeshStandardMaterial({
    name: "pcbTrace",
    color: 0x1f76cc,
    roughness: 0.3,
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
  solderSilver: new THREE.MeshStandardMaterial({
    name: "solderSilver",
    color: 0xd0d4da,
    roughness: 0.2,
    metalness: 0.92,
  }),
  icBlack: new THREE.MeshStandardMaterial({
    name: "icBlack",
    color: 0x22262d,
    roughness: 0.42,
    metalness: 0.08,
  }),
  darkPlastic: new THREE.MeshStandardMaterial({
    name: "darkPlastic",
    color: 0x171a1f,
    roughness: 0.68,
    metalness: 0.03,
  }),
  smdCapTan: new THREE.MeshStandardMaterial({
    name: "smdCapTan",
    color: 0xb8864d,
    roughness: 0.36,
    metalness: 0.08,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x101317,
    roughness: 0.88,
    metalness: 0.1,
  }),
  terminalGreen: new THREE.MeshStandardMaterial({
    name: "terminalGreen",
    color: 0x278048,
    roughness: 0.46,
    metalness: 0.04,
  }),
};

const PCB_W = 25.5;
const PCB_H = 22.3;
const PCB_T = 1.6;
const Z_TOP = PCB_T;
const PIN_TIP_Z = -8.5;

const HOLES = [
  { x: -9.5, y: 7.6, r: 1.4, padR: 2.2 },
  { x: 9.5, y: 7.6, r: 1.4, padR: 2.2 },
];

const PIN_Y = -8.4;
const PIN_XS = [-6.35, -3.81, -1.27, 1.27, 3.81, 6.35];
const PIN_NAMES = ["VCC", "GND", "SCL", "SDA", "VIN-", "VIN+"];

const col = crearColector();

// 1. PCB azul FR-4 con 2 agujeros de montaje
addPlacaPCB(col, mats, {
  width: PCB_W,
  height: PCB_H,
  thick: PCB_T,
  zBack: 0,
  cornerR: 1.2,
  holes: HOLES,
});

// 2. Tira de 6 pines rectos macho saliendo hacia -Z
for (const px of PIN_XS) {
  for (const [zP, face] of [[0, "bot"], [Z_TOP, "top"]]) {
    const pad = new THREE.CylinderGeometry(0.95, 0.95, 0.04, 14);
    pad.rotateX(Math.PI / 2);
    pad.translate(px, PIN_Y, zP + (face === "bot" ? -0.02 : 0.02));
    col.add(mats.solderSilver, pad);
  }
  const blk = cajaRedondeada(2.46, 2.5, 2.5, 0.22, 1);
  blk.translate(px, PIN_Y, -1.25);
  col.add(mats.darkPlastic, blk);

  const tipLen = 0.42;
  const shaftTop = 0.58;
  const shaftBot = PIN_TIP_Z + tipLen;
  const shaftH = shaftTop - shaftBot;
  const shaft = new THREE.BoxGeometry(0.64, 0.64, shaftH);
  shaft.translate(px, PIN_Y, shaftBot + shaftH / 2);
  col.add(mats.solderSilver, shaft);

  const tip = new THREE.ConeGeometry(0.4, tipLen, 4);
  tip.rotateY(Math.PI / 4);
  tip.rotateX(-Math.PI / 2);
  const tipNI = tip.toNonIndexed();
  tipNI.computeVertexNormals();
  tipNI.translate(px, PIN_Y, PIN_TIP_Z + tipLen / 2);
  col.add(mats.solderSilver, tipNI);

  addSoldadura(col, mats.solderSilver, {
    x: px,
    y: PIN_Y,
    z: Z_TOP,
    rBase: 0.88,
    rTop: 0.35,
    height: 0.72,
    face: "top",
    segs: 12,
  });
}

// 3. Borna verde de tornillo de 2 vías (paso 3.5 mm) en +Y con bocas huecas hacia +Y
const TERM_Y = 7.4;
const TERM_W = 7.6;
const TERM_D = 6.8;
const TERM_H = 8.2;
const tBody = cajaRedondeada(TERM_W, TERM_D, TERM_H, 0.28, 1);
tBody.translate(0, TERM_Y, Z_TOP + TERM_H / 2);
col.add(mats.terminalGreen, tBody);

// Bocas cuadradas oscuras hacia +Y + contactos metálicos dentro + tornillos Phillips arriba
for (const tx of [-1.75, 1.75]) {
  const mouth = new THREE.BoxGeometry(2.3, 0.5, 3.0);
  mouth.translate(tx, TERM_Y + TERM_D / 2 - 0.16, Z_TOP + 2.8);
  col.add(mats.cavityDark, mouth);

  const clamp = new THREE.BoxGeometry(1.9, 0.4, 1.0);
  clamp.translate(tx, TERM_Y + TERM_D / 2 - 0.3, Z_TOP + 2.4);
  col.add(mats.solderSilver, clamp);

  // Pozo oscuro circular para el tornillo superior
  const well = new THREE.CylinderGeometry(1.4, 1.4, 0.35, 16);
  well.rotateX(Math.PI / 2);
  well.translate(tx, TERM_Y - 0.3, Z_TOP + TERM_H - 0.12);
  col.add(mats.cavityDark, well);

  addTornilloPhillips(col, mats, {
    x: tx,
    y: TERM_Y - 0.3,
    z: Z_TOP + TERM_H + 0.02,
    r: 1.25,
    h: 0.6,
    axis: "z",
    dir: 1,
  });

  // Ranura fina divisoria entre las dos vías de la borna
  const divider = new THREE.BoxGeometry(0.18, TERM_D + 0.08, 0.32);
  divider.translate(0, TERM_Y, Z_TOP + TERM_H - 0.14);
  col.add(mats.cavityDark, divider);

  // Pin THT inferior con pad y soldadura
  addPadPlano(col, mats.solderSilver, { x: tx, y: TERM_Y, z: 0, w: 2.8, h: 2.4, face: "bot" });
  const leg = new THREE.BoxGeometry(0.85, 0.6, 3.0);
  leg.translate(tx, TERM_Y, 0.4);
  col.add(mats.solderSilver, leg);
  addSoldadura(col, mats.solderSilver, { x: tx, y: TERM_Y, z: 0, rBase: 1.35, rTop: 0.52, height: 1.05, face: "bot" });
}

// 4. Resistencia de derivación (shunt) R100 (0.1 Ω, encapsulado 2512)
const SHUNT_Y = 0.9;
const shuntPadW = 1.65;
const shuntH = 0.72;
for (const sx of [-2.45, 2.45]) {
  addPadPlano(col, mats.solderSilver, { x: sx, y: SHUNT_Y, z: Z_TOP, w: shuntPadW + 0.4, h: 3.6, face: "top" });
  const cap = cajaRedondeada(shuntPadW, 3.25, shuntH, 0.08, 1);
  cap.translate(sx, SHUNT_Y, Z_TOP + shuntH / 2);
  col.add(mats.solderSilver, cap);
}
const shuntBody = new THREE.BoxGeometry(3.4, 3.2, shuntH - 0.04);
shuntBody.translate(0, SHUNT_Y, Z_TOP + shuntH / 2);
col.add(mats.icBlack, shuntBody);
addSerigrafia(col, mats.silkWhite, "R100", {
  x: 0,
  y: SHUNT_Y,
  z: Z_TOP + shuntH + 0.03,
  height: 0.85,
  stroke: 0.12,
  align: "center",
});

// 5. Chip INA219 (SOIC-8 en cara superior) con grabado láser
addSOIC(col, mats, {
  x: 0,
  y: -3.5,
  z: Z_TOP,
  face: "top",
  pins: 8,
  bodyLen: 4.9,
  bodyWid: 3.9,
  bodyH: 1.5,
  span: 6.0,
  pitch: 1.27,
  rotZ: 0,
});
addSerigrafia(col, mats.silkWhite, "INA219", {
  x: 0,
  y: -3.5,
  z: Z_TOP + 1.67,
  height: 0.72,
  stroke: 0.1,
  align: "center",
});

// 6. Resistencias pull-up I2C (10k), condensadores MLCC y puentes de dirección A0 / A1
addResistorSMD(col, mats, { x: -6.8, y: -2.4, z: Z_TOP, len: 2.0, wid: 1.25, h: 0.55, rotZ: Math.PI / 2 });
addResistorSMD(col, mats, { x: -4.6, y: -2.4, z: Z_TOP, len: 2.0, wid: 1.25, h: 0.55, rotZ: Math.PI / 2 });
addCapacitorSMD(col, mats, { x: -6.8, y: 1.2, z: Z_TOP, len: 2.0, wid: 1.25, h: 0.85, rotZ: 0 });
addCapacitorSMD(col, mats, { x: -6.8, y: 3.4, z: Z_TOP, len: 2.0, wid: 1.25, h: 0.85, rotZ: 0 });

// Puentes de dirección I2C A0 y A1 en la derecha (+X)
for (const [label, jy] of [["A0", 2.2], ["A1", -0.8]]) {
  addPadPlano(col, mats.solderSilver, { x: 6.6, y: jy, z: Z_TOP, w: 1.3, h: 1.2, face: "top" });
  addPadPlano(col, mats.solderSilver, { x: 8.6, y: jy, z: Z_TOP, w: 1.3, h: 1.2, face: "top" });
  addSerigrafia(col, mats.silkWhite, label, { x: 7.6, y: jy + 1.55, z: Z_TOP, height: 0.82, stroke: 0.1, align: "center" });
}

// 7. Pistas y vías (gruesas para VIN+/VIN- del shunt)
addPista(col, mats.pcbTrace, [[-1.75, TERM_Y], [-1.75, 4.2], [-2.45, SHUNT_Y]], { width: 1.4, z: Z_TOP, face: "top" });
addPista(col, mats.pcbTrace, [[1.75, TERM_Y], [1.75, 4.2], [2.45, SHUNT_Y]], { width: 1.4, z: Z_TOP, face: "top" });
for (let i = 0; i < PIN_XS.length; i++) {
  const px = PIN_XS[i];
  addPista(col, mats.pcbTrace, [[px, PIN_Y + 0.9], [px, -5.8], [px * 0.4, -3.8]], { width: 0.34, z: Z_TOP, face: "top" });
  addPista(col, mats.pcbTrace, [[px, PIN_Y + 0.9], [px, -4.5], [px * 0.5, 0.5]], { width: 0.32, z: 0, face: "bot" });
}
for (const [vx, vy] of [[-10.2, 1.2], [-10.2, -4.2], [10.2, 2.8], [10.2, -4.2], [-5.2, 5.2], [5.2, 5.2]]) {
  addVia(col, mats, { x: vx, y: vy, zBack: 0, zFront: Z_TOP });
}

// 8. Serigrafía frontal de pines (compacta y separada para lectura limpia) y dorso
for (let i = 0; i < PIN_NAMES.length; i++) {
  addSerigrafia(col, mats.silkWhite, PIN_NAMES[i], {
    x: PIN_XS[i],
    y: PIN_Y - 2.05,
    z: Z_TOP,
    height: 0.6,
    stroke: 0.09,
    align: "center",
    face: "top",
  });
}
addSerigrafia(col, mats.silkWhite, "IN-", { x: -5.4, y: 8.6, z: Z_TOP, height: 0.85, stroke: 0.11, align: "center" });
addSerigrafia(col, mats.silkWhite, "IN+", { x: 5.4, y: 8.6, z: Z_TOP, height: 0.85, stroke: 0.11, align: "center" });
addSerigrafia(col, mats.silkWhite, "INA219", { x: 0, y: 2.8, z: 0, height: 1.8, stroke: 0.2, align: "center", face: "bot" });
addSerigrafia(col, mats.silkWhite, "ADDR 0X40", { x: 0, y: -1.6, z: 0, height: 0.95, stroke: 0.12, align: "center", face: "bot" });

// Escena final
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

for (let i = 0; i < PIN_NAMES.length; i++) {
  const n = new THREE.Object3D();
  n.name = "pin_" + PIN_NAMES[i];
  n.position.set(PIN_XS[i], PIN_Y, PIN_TIP_Z);
  scene.add(n);
}
for (let i = 0; i < HOLES.length; i++) {
  const m = new THREE.Object3D();
  m.name = "tornillo_" + (i + 1);
  m.position.set(HOLES[i].x, HOLES[i].y, Z_TOP);
  scene.add(m);
}

const bytes = await exportarGLB(scene, GLB_PATH);
console.log(`ina219: ${(bytes / 1024).toFixed(1)} kB`);
