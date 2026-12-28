// modelos/componentes/nfc-pn532/modelo.mjs
// Módulo NFC 13,56 MHz PN532 V3 (PCB roja 42,7 × 40,4 mm, antena integrada de 4 espiras,
// interruptor DIP de 2 canales HSU/I2C/SPI, cabecera 4 pines I2C/HSU y pads SPI/control).
// Unidades: mm. +Z arriba. Origen: centro cara inferior de la PCB (z = 0).

import * as THREE from "three";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPlacaPCB,
  addPista,
  addVia,
  addPadPlano,
  addSerigrafia,
  addSoldadura,
  addQFN,
  addResistorSMD,
  addCapacitorSMD,
  addLedSMD,
  addMarcoSerigrafia,
  cajaRedondeada,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const SALIDA = resolve(HERE, "modelo.glb");

const W = 42.7;
const H = 40.4;
const T = 1.6;
const Z_BACK = 0;
const Z_TOP = T;

// PCB roja carmesí clásica del módulo PN532 V3 (roughness calibrado para no lavarse en vista clara)
const baseMats = crearMaterialesElectronica({
  pcbColor: 0x9e1d22,
  traceColor: 0xc93b42,
});
baseMats.pcbMask.roughness = 0.50;
baseMats.pcbTrace.roughness = 0.36;

// Material luminoso para el LED de encendido (<= 12 mallas totales: no usamos piezoCone ni grilleMetal)
const ledPwrMat = new THREE.MeshStandardMaterial({
  name: "led_pwr",
  color: 0xff2b2b,
  emissive: 0xcc1111,
  emissiveIntensity: 0.75,
  roughness: 0.22,
  metalness: 0.05,
});

const mats = {
  ...baseMats,
  led_pwr: ledPwrMat,
};

const col = crearColector();

// ============================================================================
// 1. PCB roja 42.7 × 40.4 × 1.6 mm con 4 taladros Ø3.0 mm
// ============================================================================
const HOLES = [
  { x: -17.8, y: 16.7, r: 1.5, padR: 2.35, plated: true },
  { x: 17.8, y: 16.7, r: 1.5, padR: 2.35, plated: true },
  { x: -17.8, y: -16.7, r: 1.5, padR: 2.35, plated: true },
  { x: 17.8, y: -16.7, r: 1.5, padR: 2.35, plated: true },
];

addPlacaPCB(col, mats, {
  width: W,
  height: H,
  thick: T,
  zBack: Z_BACK,
  cornerR: 1.6,
  maskThick: 0.045,
  holes: HOLES,
  curveSegs: 8,
});

// ============================================================================
// 2. Antena de bucle PCB de 4 espiras (cara superior e inferior)
// ============================================================================
for (let i = 0; i < 4; i++) {
  const inset = i * 1.15;
  const xL = -18.8 + inset;
  const xR = 14.2 - inset;
  const yB = -13.0 + inset;
  const yT = 17.5 - inset;
  const loopPts = [
    [-2.5, yB],
    [xL, yB],
    [xL, yT],
    [xR, yT],
    [xR, yB],
    [2.5, yB],
  ];
  addPista(col, mats.pcbTrace, loopPts, { z: Z_TOP, width: 0.68, face: "top" });
  addPista(col, mats.pcbTrace, loopPts, { z: Z_BACK, width: 0.68, face: "bot" });
}
// Vías de cruce/alimentación de antena
for (const [vx, vy] of [[-2.5, -13.0], [2.5, -13.0], [-2.5, -9.55], [2.5, -9.55]]) {
  addVia(col, mats, { x: vx, y: vy, zBack: Z_BACK, zFront: Z_TOP, rOuter: 0.34, rHole: 0.16, segs: 8 });
}

// ============================================================================
// 3. Chip principal PN532 (QFN-40, 6 × 6 mm) y cristal SMD 27.12 MHz
// ============================================================================
addQFN(col, mats, {
  x: -2.5,
  y: 1.8,
  z: Z_TOP,
  size: 6.0,
  h: 0.85,
  perSide: 10,
  pitch: 0.5,
  face: "top",
});
// Punto blanco pin 1
{
  const dot = new THREE.CircleGeometry(0.32, 10);
  dot.translate(-2.5 - 2.1, 1.8 + 2.1, Z_TOP + 0.87);
  col.add(mats.silkWhite, dot);
}

// Cristal SMD 27.12 MHz (5.0 × 3.2 mm metálico satinado)
{
  const xx = -10.2;
  const xy = 2.0;
  const base = new THREE.BoxGeometry(3.4, 5.2, 0.25);
  base.translate(xx, xy, Z_TOP + 0.125);
  col.add(mats.darkPlastic, base);
  const can = new THREE.BoxGeometry(3.1, 4.9, 0.65);
  can.translate(xx, xy, Z_TOP + 0.575);
  col.add(mats.aluminumCap, can);
  for (const [dx, dy] of [[-1.1, -1.9], [1.1, -1.9], [-1.1, 1.9], [1.1, 1.9]]) {
    addPadPlano(col, mats.solderSilver, { x: xx + dx, y: xy + dy, z: Z_TOP, w: 0.9, h: 0.9, face: "top" });
  }
}

// ============================================================================
// 4. Interruptor DIP de 2 canales (selector HSU / I2C / SPI)
// ============================================================================
{
  const sx = 6.2;
  const sy = 5.4;
  // Cuerpo blanco del interruptor DIP (5.2 × 4.6 × 1.6 mm)
  const swBody = new THREE.BoxGeometry(5.2, 4.6, 1.6);
  swBody.translate(sx, sy, Z_TOP + 0.8);
  col.add(mats.silkWhite, swBody);

  // Dos ranuras oscuras + correderas
  for (const dx of [-1.2, 1.2]) {
    const slot = new THREE.BoxGeometry(1.1, 2.8, 0.35);
    slot.translate(sx + dx, sy, Z_TOP + 1.5);
    col.add(mats.cavityDark, slot);

    // Corredera en posición OFF (por defecto HSU: ambos OFF)
    const slider = new THREE.BoxGeometry(0.95, 1.0, 0.72);
    slider.translate(sx + dx, sy - 0.7, Z_TOP + 1.82);
    col.add(mats.darkPlastic, slider);

    for (const dy of [-2.4, 2.4]) {
      addPadPlano(col, mats.solderSilver, { x: sx + dx, y: sy + dy, z: Z_TOP, w: 0.85, h: 0.95, face: "top" });
    }
  }
}

// ============================================================================
// 5. Red de adaptación RF, SMD pasivos y LED PWR
// ============================================================================
const smdCaps = [
  [-5.5, -5.0, 0], [-3.5, -5.0, 0], [-1.5, -5.0, 0], [0.5, -5.0, 0],
  [-4.2, -8.0, Math.PI / 2], [0.8, -8.0, Math.PI / 2],
  [-9.5, -4.5, 0], [-9.5, -6.5, 0], [-2.5, 7.2, 0], [0.2, 7.2, 0],
  [5.8, -1.8, Math.PI / 2], [7.8, -1.8, Math.PI / 2],
];
for (const [cx, cy, rot] of smdCaps) {
  addCapacitorSMD(col, mats, { x: cx, y: cy, z: Z_TOP, l: 1.6, w: 0.8, h: 0.7, rotZ: rot, face: "top" });
}

const smdRes = [
  [5.2, -5.5, 0], [7.4, -5.5, 0], [5.2, -7.8, 0], [7.4, -7.8, 0],
  [-11.2, 7.2, Math.PI / 2], [-9.2, 7.2, Math.PI / 2],
  [2.5, 1.8, Math.PI / 2], [2.5, 3.8, Math.PI / 2],
];
for (const [rx, ry, rot] of smdRes) {
  addResistorSMD(col, mats, { x: rx, y: ry, z: Z_TOP, l: 1.6, w: 0.8, h: 0.5, rotZ: rot, face: "top" });
}

// LED de encendido PWR (rojo)
addLedSMD(col, mats, {
  x: -11.4,
  y: -14.8,
  z: Z_TOP,
  l: 2.0,
  w: 1.25,
  h: 0.8,
  rotZ: 0,
  face: "top",
  matLens: mats.led_pwr,
  matBody: mats.silkWhite,
});

// Pistas internas hacia cabecera I2C/HSU y fila SPI
addPista(col, mats.pcbTrace, [[-2.5, -1.2], [-2.5, -5.0], [-2.5, -9.55]], { z: Z_TOP, width: 0.35, face: "top" });
addPista(col, mats.pcbTrace, [[0.5, -1.2], [0.5, -5.0], [2.5, -9.55]], { z: Z_TOP, width: 0.35, face: "top" });
addPista(col, mats.pcbTrace, [[0.5, 4.8], [6.2, 4.8]], { z: Z_TOP, width: 0.25, face: "top" });

// ============================================================================
// 6. Cabecera acodada de 4 pines en borde -Y (GND, VCC, SDA, SCL)
// ============================================================================
const I2C_PINS = ["GND", "VCC", "SDA", "SCL"];
const PAD_Y = -17.6;
const TIP_Y = -30.5;
const PIN_Z = Z_TOP + 1.27;

for (let i = 0; i < I2C_PINS.length; i++) {
  const px = (i - 1.5) * 2.54;

  // Bloque plástico negro
  const blk = cajaRedondeada(2.48, 2.54, 2.54, 0.2, 1);
  blk.translate(px, PAD_Y - 1.8, PIN_Z);
  col.add(mats.darkPlastic, blk);

  // Tramo vertical por el taladro
  const vPin = new THREE.BoxGeometry(0.64, 0.64, PIN_Z + 0.5);
  vPin.translate(px, PAD_Y, (PIN_Z - 0.5) / 2);
  col.add(mats.solderSilver, vPin);

  // Tramo horizontal hacia -Y
  const hLen = Math.abs(TIP_Y - PAD_Y) - 0.38;
  const hPin = new THREE.BoxGeometry(0.64, hLen, 0.64);
  hPin.translate(px, PAD_Y - hLen / 2, PIN_Z);
  col.add(mats.solderSilver, hPin);

  // Punta piramidal
  const tip = new THREE.CylinderGeometry(0.14, 0.44, 0.4, 4, 1, false);
  tip.rotateY(Math.PI / 4);
  tip.rotateX(-Math.PI / 2);
  const tipNI = tip.toNonIndexed();
  tip.dispose();
  tipNI.computeVertexNormals();
  tipNI.translate(px, TIP_Y + 0.2, PIN_Z);
  col.add(mats.solderSilver, tipNI);

  // Pad superior y soldadura cóncava inferior
  const hPad = cilindro(0.8, 0.8, 0.06, "z", 12);
  hPad.translate(px, PAD_Y, Z_TOP + 0.025);
  col.add(mats.solderSilver, hPad);
  addSoldadura(col, mats.solderSilver, { x: px, y: PAD_Y, z: Z_BACK, rBase: 0.85, rTop: 0.32, height: 0.72, face: "bot", segs: 10 });
}

// ============================================================================
// 7. Fila lateral derecha de 8 pads metalizados SPI / Control (+X)
//    SCK, MISO, MOSI, SS, VCC2, GND2, IRQ, RSTO
// ============================================================================
const SPI_PINS = [
  ["SCK", 8.89],
  ["MISO", 6.35],
  ["MOSI", 3.81],
  ["SS", 1.27],
  ["VCC2", -1.27],
  ["GND2", -3.81],
  ["IRQ", -6.35],
  ["RSTO", -8.89],
];
const SPI_X = 18.5;

for (const [name, py] of SPI_PINS) {
  for (const [zp, face] of [[Z_TOP + 0.026, "top"], [Z_BACK - 0.026, "bot"]]) {
    const ring = new THREE.RingGeometry(0.45, 0.92, 12);
    if (face === "bot") ring.rotateX(Math.PI);
    ring.translate(SPI_X, py, zp);
    col.add(mats.solderSilver, ring);

    const hole = new THREE.CircleGeometry(0.46, 10);
    if (face === "bot") hole.rotateX(Math.PI);
    hole.translate(SPI_X, py, zp - (face === "bot" ? -0.002 : 0.002));
    col.add(mats.cavityDark, hole);
  }
}

// ============================================================================
// 8. Serigrafía clara (sin marcas comerciales)
// ============================================================================
addSerigrafia(col, mats.silkWhite, "PN532 NFC", { x: -2.5, y: 12.1, z: Z_TOP, height: 1.5, stroke: 0.165, face: "top" });
addSerigrafia(col, mats.silkWhite, "13.56MHZ", { x: -2.5, y: 10.1, z: Z_TOP, height: 0.92, stroke: 0.105, face: "top" });
addSerigrafia(col, mats.silkWhite, "532", { x: -2.5, y: 1.8, z: Z_TOP + 0.87, height: 1.15, stroke: 0.13, face: "top" });
addSerigrafia(col, mats.silkWhite, "27.12", { x: -10.2, y: 2.0, z: Z_TOP + 0.92, height: 0.72, stroke: 0.085, rotZ: Math.PI / 2, face: "top" });
addSerigrafia(col, mats.silkWhite, "PWR", { x: -11.4, y: -16.8, z: Z_TOP, height: 0.85, stroke: 0.10, face: "top" });

// Tabla de selector de modo junto al interruptor DIP
addSerigrafia(col, mats.silkWhite, "1  2", { x: 6.2, y: 9.0, z: Z_TOP, height: 0.80, stroke: 0.092, face: "top" });
addSerigrafia(col, mats.silkWhite, "ON", { x: 10.5, y: 6.8, z: Z_TOP, height: 0.65, stroke: 0.078, face: "top" });
addSerigrafia(col, mats.silkWhite, "OFF", { x: 10.8, y: 4.1, z: Z_TOP, height: 0.65, stroke: 0.078, face: "top" });
addSerigrafia(col, mats.silkWhite, "CH1 CH2", { x: 6.2, y: 1.8, z: Z_TOP, height: 0.60, stroke: 0.072, face: "top" });

// Etiquetas cabecera frontal I2C
for (let i = 0; i < I2C_PINS.length; i++) {
  const px = (i - 1.5) * 2.54;
  addSerigrafia(col, mats.silkWhite, I2C_PINS[i], {
    x: px,
    y: -14.2,
    z: Z_TOP,
    height: 0.62,
    stroke: 0.075,
    rotZ: Math.PI / 2,
    face: "top",
  });
}

// Etiquetas fila lateral SPI/Control (evitar colisión con los pads)
for (const [name, py] of SPI_PINS) {
  const lbl = name.replace("2", "");
  addSerigrafia(col, mats.silkWhite, lbl, {
    x: 15.8,
    y: py,
    z: Z_TOP,
    height: 0.66,
    stroke: 0.078,
    face: "top",
  });
}

// Serigrafía cara inferior (HSU en pines compartidos + tabla de modos)
addSerigrafia(col, mats.silkWhite, "GND VCC TXD RXD", { x: 0.0, y: -14.8, z: Z_BACK, height: 0.85, stroke: 0.095, face: "bot" });
addSerigrafia(col, mats.silkWhite, "HSU: 0 0", { x: 0.0, y: 6.0, z: Z_BACK, height: 1.25, stroke: 0.14, face: "bot" });
addSerigrafia(col, mats.silkWhite, "I2C: 1 0", { x: 0.0, y: 2.5, z: Z_BACK, height: 1.25, stroke: 0.14, face: "bot" });
addSerigrafia(col, mats.silkWhite, "SPI: 0 1", { x: 0.0, y: -1.0, z: Z_BACK, height: 1.25, stroke: 0.14, face: "bot" });
addSerigrafia(col, mats.silkWhite, "PN532 NFC V3", { x: 0.0, y: -5.5, z: Z_BACK, height: 1.35, stroke: 0.15, face: "bot" });

// ============================================================================
// 9. Escena Three.js y nodos pin_NOMBRE / marcas
// ============================================================================
const scene = new THREE.Scene();
scene.add(col.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
for (let i = 0; i < I2C_PINS.length; i++) {
  const n = new THREE.Object3D();
  n.name = `pin_${I2C_PINS[i]}`;
  n.position.set((i - 1.5) * 2.54, TIP_Y, PIN_Z);
  pines.add(n);
}
for (const [name, py] of SPI_PINS) {
  const n = new THREE.Object3D();
  n.name = `pin_${name}`;
  n.position.set(SPI_X, py, Z_TOP);
  pines.add(n);
}
scene.add(pines);

for (const [name, pos] of [
  ["tornillo_1", [-17.8, 16.7, Z_TOP]],
  ["tornillo_2", [17.8, 16.7, Z_TOP]],
  ["tornillo_3", [-17.8, -16.7, Z_TOP]],
  ["tornillo_4", [17.8, -16.7, Z_TOP]],
  ["antena", [0.0, 4.5, Z_TOP + 0.04]],
]) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...pos);
  scene.add(m);
}

await exportarGLB(scene, SALIDA);
console.log("OK nfc-pn532 -> modelo.glb");
