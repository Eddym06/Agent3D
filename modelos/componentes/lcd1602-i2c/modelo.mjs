// componentes/lcd1602-i2c/modelo.mjs
// Pantalla LCD 1602 (16×2) con adaptador I2C PCF8574 en la espalda.
// Unidades: mm, +Z arriba. Origen en el centro de la placa principal, cara trasera (z = 0).

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  rectRedondeado,
  cilindro,
  cajaRedondeada,
  addPlacaPCB,
  addSOIC,
  addSerigrafia,
  addResistorSMD,
  addCapacitorSMD,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

// ----------------------------------------------------------------------------
// Cotas (según ficha.json)
// ----------------------------------------------------------------------------
const PCB_W = 80.0;
const PCB_H = 36.0;
const PCB_T = 1.6;
const PCB_R = 1.5;

const HOLE_X = 37.5;
const HOLE_Y = 15.5;
const HOLE_R = 1.6; // diámetro 3.2 mm

const BEZEL_W = 71.3;
const BEZEL_H = 26.4;
const BEZEL_Z0 = PCB_T; // 1.6
const BEZEL_Z1 = 8.6; // altura 7.0 mm
const VIEW_W = 64.5;
const VIEW_H = 16.4;
const GLASS_Z = 7.6; // plano del nodo `pantalla`

// 16 pines de la pantalla (fila superior +Y, paso 2.54 mm)
const LCD_PIN_Y = 15.5;
const LCD_PIN_X0 = -31.8;
const LCD_PIN_PITCH = 2.54;

// Adaptador I2C PCF8574 en la cara trasera (-Z)
const BP_W = 41.5;
const BP_H = 19.0;
const BP_T = 1.6;
const BP_CX = -16.5; // de -37.25 a +4.25
const BP_CY = 6.5; // de -3.0 a +16.0 (alineado con fila de 16 pines)
const BP_Z1 = -4.2; // cara hacia la PCB principal
const BP_Z0 = BP_Z1 - BP_T; // -5.8 (centro z = -5.0)

const PINS = [
  { name: "GND", y: 12.5 },
  { name: "VCC", y: 10.0 },
  { name: "SDA", y: 7.5 },
  { name: "SCL", y: 5.0 },
];
const PIN_X = -41.0;
const PIN_Z = -5.0;

// ----------------------------------------------------------------------------
// Materiales
// ----------------------------------------------------------------------------
const base = crearMaterialesElectronica({ pcbColor: 0x1e6b35, traceColor: 0x2a8244 });
const mats = {
  pcbMask: base.pcbMask,
  pcbEdge: base.pcbEdge,
  silkWhite: base.silkWhite,
  solderSilver: base.solderSilver,
  icBlack: base.icBlack,
  darkPlastic: base.darkPlastic,
  smdCapTan: base.smdCapTan,
  bezelMetal: new THREE.MeshStandardMaterial({
    name: "bezelMetal",
    color: 0x1c1f24,
    roughness: 0.36,
    metalness: 0.62,
  }),
  backpackBlack: new THREE.MeshStandardMaterial({
    name: "backpackBlack",
    color: 0x1a1d21,
    roughness: 0.44,
    metalness: 0.08,
  }),
  potBlue: new THREE.MeshStandardMaterial({
    name: "potBlue",
    color: 0x1a61b5,
    roughness: 0.42,
    metalness: 0.06,
  }),
  brassPin: new THREE.MeshStandardMaterial({
    name: "brassPin",
    color: 0xd8ba63,
    roughness: 0.28,
    metalness: 0.9,
  }),
  backlightWhite: new THREE.MeshStandardMaterial({
    name: "backlightWhite",
    color: 0xe3e5de,
    roughness: 0.56,
    metalness: 0.02,
  }),
  lcdGlass: new THREE.MeshStandardMaterial({
    name: "lcdGlass",
    color: 0x58662f,
    roughness: 0.22,
    metalness: 0.05,
  }),
};

// ----------------------------------------------------------------------------
// Utilidades
// ----------------------------------------------------------------------------
function addBox(col, mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// ----------------------------------------------------------------------------
// 1. Nodo principal: body
// ----------------------------------------------------------------------------
const col = crearColector();

// Placa verde principal con 4 taladros de esquina y 16 agujeros superiores
const holes = [
  { x: -HOLE_X, y: -HOLE_Y, r: HOLE_R, padR: 2.65, plated: true },
  { x: HOLE_X, y: -HOLE_Y, r: HOLE_R, padR: 2.65, plated: true },
  { x: -HOLE_X, y: HOLE_Y, r: HOLE_R, padR: 2.65, plated: true },
  { x: HOLE_X, y: HOLE_Y, r: HOLE_R, padR: 2.65, plated: true },
];
for (let i = 0; i < 16; i++) {
  holes.push({
    x: LCD_PIN_X0 + i * LCD_PIN_PITCH,
    y: LCD_PIN_Y,
    r: 0.48,
    padR: 0.88,
    plated: true,
  });
}

addPlacaPCB(col, mats, {
  width: PCB_W,
  height: PCB_H,
  thick: PCB_T,
  zBack: 0,
  cornerR: PCB_R,
  holes,
  curveSegs: 8,
});

// Bloque blanco lateral de la retroiluminación LED (lado +X, entre PCB y marco)
addBox(col, mats.backlightWhite, 2.8, 21.8, 3.6, BEZEL_W / 2 + 1.1, 0, PCB_T + 1.8, 0.2, 1);

// Marco metálico negro con ventana real de 64.5 × 16.4 mm (cara superior +Z)
const bezelShape = rectRedondeado(BEZEL_W, BEZEL_H, 0.8);
const viewHole = rectRedondeado(VIEW_W, VIEW_H, 0.35);
// Invertimos el camino interior para que sea agujero
const holePath = new THREE.Path(viewHole.getPoints(12).reverse());
bezelShape.holes.push(holePath);

const bezelGeo = new THREE.ExtrudeGeometry(bezelShape, {
  depth: BEZEL_Z1 - BEZEL_Z0 - 0.15,
  bevelEnabled: true,
  bevelThickness: 0.15,
  bevelSize: 0.12,
  bevelSegments: 1,
  curveSegments: 8,
});
bezelGeo.translate(0, 0, BEZEL_Z0);
col.add(mats.bezelMetal, bezelGeo);

// Fondo oscuro bajo el plano `pantalla` para evitar cualquier hueco en los bordes
addBox(col, mats.icBlack, VIEW_W + 2.0, VIEW_H + 2.0, 0.4, 0, 0, GLASS_Z - 0.35);

// Pestañas metálicas dobladas del marco negro que atraviesan la placa hacia atrás
const tabPositions = [
  { x: -24.0, y: BEZEL_H / 2 + 0.55, w: 4.8, h: 1.0 },
  { x: 24.0, y: BEZEL_H / 2 + 0.55, w: 4.8, h: 1.0 },
  { x: -24.0, y: -(BEZEL_H / 2 + 0.55), w: 4.8, h: 1.0 },
  { x: 24.0, y: -(BEZEL_H / 2 + 0.55), w: 4.8, h: 1.0 },
  { x: -(BEZEL_W / 2 + 0.55), y: 0, w: 1.0, h: 5.0 },
  { x: BEZEL_W / 2 + 0.55, y: 0, w: 1.0, h: 5.0 },
];
for (const tab of tabPositions) {
  // Cuerpo que atraviesa la placa
  addBox(col, mats.bezelMetal, tab.w, tab.h, PCB_T + 1.0, tab.x, tab.y, PCB_T / 2 - 0.3);
  // Solapa doblada en la cara trasera
  const bendX = tab.h > tab.w ? (tab.x < 0 ? 0.55 : -0.55) : 0;
  const bendY = tab.w > tab.h ? (tab.y < 0 ? 0.55 : -0.55) : 0;
  addBox(col, mats.bezelMetal, tab.w + (tab.h > tab.w ? 1.1 : 0), tab.h + (tab.w > tab.h ? 1.1 : 0), 0.42, tab.x + bendX, tab.y + bendY, -0.58);
}

// Dos gotas epoxi negras (COB) en la cara trasera de la PCB principal (controladores HD44780)
for (const cx of [14.5, -10.5]) {
  const cob = cilindro(6.2, 6.9, 1.6, "z", 18);
  cob.translate(cx, -4.8, -0.8);
  col.add(mats.icBlack, cob);
}

// Serigrafía mínima en la cara frontal (fuera de los pads y del marco metálico)
addSerigrafia(col, mats.silkWhite, "1", { x: LCD_PIN_X0 - 1.55, y: LCD_PIN_Y, z: PCB_T, h: 1.05, face: "top" });
addSerigrafia(col, mats.silkWhite, "16", { x: LCD_PIN_X0 + 15 * LCD_PIN_PITCH + 2.1, y: LCD_PIN_Y, z: PCB_T, h: 1.05, face: "top" });

// ----------------------------------------------------------------------------
// Adaptador I2C negro en la cara trasera (PCF8574) — nodo aparte `adaptador`
// ----------------------------------------------------------------------------
const colAdap = crearColector();

// Tira de 16 pines uniendo la LCD con el adaptador I2C (los postes quedan en `body`)
for (let i = 0; i < 16; i++) {
  const px = LCD_PIN_X0 + i * LCD_PIN_PITCH;
  addBox(col, mats.solderSilver, 0.64, 0.64, 5.4, px, LCD_PIN_Y, -1.8);
  const joint = cilindro(0.75, 0.4, 0.55, "z", 8);
  joint.translate(px, LCD_PIN_Y, BP_Z0 - 0.25);
  colAdap.add(mats.solderSilver, joint);
}
// Cuerpo plástico negro separador entre PCB y adaptador (16 pines)
addBox(colAdap, mats.darkPlastic, 16 * LCD_PIN_PITCH, 2.4, 2.5, LCD_PIN_X0 + 7.5 * LCD_PIN_PITCH, LCD_PIN_Y, -2.95);

// Placa del adaptador I2C (sin taladros, esquinas suaves)
const bpShape = rectRedondeado(BP_W, BP_H, 0.9);
const bpGeo = new THREE.ExtrudeGeometry(bpShape, {
  depth: BP_T,
  bevelEnabled: false,
  curveSegments: 6,
});
bpGeo.translate(BP_CX, BP_CY, BP_Z0);
colAdap.add(mats.backpackBlack, bpGeo);

// Chip PCF8574 (SOIC-16) en el centro del adaptador, mirando a -Z
addSOIC(colAdap, mats, {
  x: BP_CX - 1.5,
  y: BP_CY - 1.6,
  z: BP_Z0,
  pins: 16,
  pitch: 1.27,
  bodyW: 9.9,
  bodyH: 3.9,
  bodyZ: 1.5,
  face: "bot",
});

// Potenciómetro azul de contraste con cruceta blanca/plata (lado derecho del adaptador)
const potX = BP_CX + 12.2;
const potY = BP_CY - 1.4;
addBox(colAdap, mats.potBlue, 6.8, 6.8, 4.6, potX, potY, BP_Z0 - 2.3, 0.25, 1);
const potDial = cilindro(2.2, 2.2, 0.45, "z", 14);
potDial.translate(potX, potY, BP_Z0 - 4.72);
colAdap.add(mats.backlightWhite, potDial);
addBox(colAdap, mats.solderSilver, 2.6, 0.55, 0.25, potX, potY, BP_Z0 - 4.92);
addBox(colAdap, mats.solderSilver, 0.55, 2.6, 0.25, potX, potY, BP_Z0 - 4.92);

// Puente de la retroiluminación (2 pines con capuchón negro) en el borde derecho del adaptador
const jmpX = BP_CX + 17.8;
const jmpY = BP_CY + 1.2;
addBox(colAdap, mats.darkPlastic, 2.5, 5.0, 2.0, jmpX, jmpY, BP_Z0 - 1.0);
addBox(colAdap, mats.darkPlastic, 2.5, 5.1, 3.8, jmpX, jmpY, BP_Z0 - 2.9, 0.18, 1);
for (const dy of [-1.27, 1.27]) {
  addBox(colAdap, mats.brassPin, 0.64, 0.64, 0.45, jmpX, jmpY + dy, BP_Z0 - 5.02);
}

// Pads de dirección A0 / A1 / A2 y pequeños SMD en el adaptador
for (let i = 0; i < 3; i++) {
  const ax = BP_CX - 12.2 + i * 2.5;
  addBox(colAdap, mats.solderSilver, 1.3, 0.85, 0.08, ax, BP_CY - 6.6, BP_Z0 - 0.04);
  addBox(colAdap, mats.solderSilver, 1.3, 0.85, 0.08, ax, BP_CY - 8.0, BP_Z0 - 0.04);
}
addSerigrafia(colAdap, mats.silkWhite, "A0", { x: BP_CX - 12.2, y: BP_CY - 5.0, z: BP_Z0, h: 0.72, face: "bot" });
addResistorSMD(colAdap, mats, { x: BP_CX + 4.8, y: BP_CY - 5.2, z: BP_Z0, face: "bot" });
addResistorSMD(colAdap, mats, { x: BP_CX + 4.8, y: BP_CY - 6.9, z: BP_Z0, face: "bot" });
addResistorSMD(colAdap, mats, { x: BP_CX + 14.2, y: BP_CY + 5.0, z: BP_Z0, face: "bot" });
addCapacitorSMD(colAdap, mats, { x: BP_CX - 1.5, y: BP_CY + 4.2, z: BP_Z0, face: "bot" });

// Cabezal acodado de 4 pines I2C en el borde izquierdo (-X), saliendo hasta x = -41, z = -5
const hdrX = -36.5;
addBox(colAdap, mats.darkPlastic, 2.5, 10.6, 2.5, hdrX, 8.75, PIN_Z);
for (const p of PINS) {
  const pinLen = Math.abs(PIN_X - (hdrX + 1.25));
  addBox(colAdap, mats.brassPin, pinLen, 0.64, 0.64, (PIN_X + hdrX + 1.25) / 2, p.y, PIN_Z);
  const solderTop = cilindro(0.75, 0.42, 0.5, "z", 8);
  solderTop.translate(hdrX + 1.4, p.y, BP_Z0 - 0.25);
  colAdap.add(mats.solderSilver, solderTop);
}

// Serigrafía de pines I2C en el dorso del adaptador (holgada respecto a las soldaduras)
addSerigrafia(colAdap, mats.silkWhite, "GND", { x: -30.8, y: 12.5, z: BP_Z0, h: 1.05, face: "bot" });
addSerigrafia(colAdap, mats.silkWhite, "VCC", { x: -30.8, y: 10.0, z: BP_Z0, h: 1.05, face: "bot" });
addSerigrafia(colAdap, mats.silkWhite, "SDA", { x: -30.8, y: 7.5, z: BP_Z0, h: 1.05, face: "bot" });
addSerigrafia(colAdap, mats.silkWhite, "SCL", { x: -30.8, y: 5.0, z: BP_Z0, h: 1.05, face: "bot" });

// ----------------------------------------------------------------------------
// 2. Nodo aparte: pantalla (plano de 64.5 × 16.4 mm, UV 0..1, texto al derecho)
// ----------------------------------------------------------------------------
const glassGeo = new THREE.PlaneGeometry(VIEW_W, VIEW_H);
glassGeo.translate(0, 0, GLASS_Z);
const glassMesh = new THREE.Mesh(glassGeo, mats.lcdGlass);
glassMesh.name = "pantalla_mesh";
const pantallaNode = new THREE.Group();
pantallaNode.name = "pantalla";
pantallaNode.add(glassMesh);

// ----------------------------------------------------------------------------
// Escena y nodos según ficha.json
// ----------------------------------------------------------------------------
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"), colAdap.buildGroup("adaptador"), pantallaNode);

for (const p of PINS) {
  const n = new THREE.Object3D();
  n.name = "pin_" + p.name;
  n.position.set(PIN_X, p.y, PIN_Z);
  scene.add(n);
}

const marcas = [
  ["taladro_1", [-HOLE_X, -HOLE_Y, PCB_T]],
  ["taladro_2", [HOLE_X, -HOLE_Y, PCB_T]],
  ["taladro_3", [-HOLE_X, HOLE_Y, PCB_T]],
  ["taladro_4", [HOLE_X, HOLE_Y, PCB_T]],
];
for (const [name, [x, y, z]] of marcas) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(x, y, z);
  scene.add(m);
}

const outPath = join(dir, "modelo.glb");
const bytes = await exportarGLB(scene, outPath);
console.log(`lcd1602-i2c: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
