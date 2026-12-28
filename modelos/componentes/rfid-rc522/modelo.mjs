// modelos/componentes/rfid-rc522/modelo.mjs
// Lector RFID 13,56 MHz RC522 (PCB 40 × 60 × 1,6 mm, antena bucle, MFRC522 QFN-32 a 45°,
// cristal 27,12 MHz, LED rojo PWR y cabecera acodada de 8 pines SPI).
// Unidades: mm, +Z arriba, antena en +Y, cabecera de 8 pines hacia -Y.

import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import * as THREE from "three";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPlacaPCB,
  addPista,
  addVia,
  addSerigrafia,
  addSoldadura,
  addQFN,
  addResistorSMD,
  addCapacitorSMD,
  addLedSMD,
  cajaRedondeada,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const T = 1.6;
const W = 40.0;
const L = 60.0;
const PINS = ["SDA", "SCK", "MOSI", "MISO", "IRQ", "GND", "RST", "3V3"];

const base = crearMaterialesElectronica({
  pcbColor: 0x0b4c8c,   // Azul clásico del lector RC522
  traceColor: 0x1d70bd,
});
base.pcbMask.roughness = 0.48;

const mats = {
  ...base,
  ledPwr: new THREE.MeshStandardMaterial({
    name: "led_pwr",
    color: 0xd9382c,
    emissive: 0x450b07,
    emissiveIntensity: 0.35,
    roughness: 0.25,
    metalness: 0.05,
  }),
};
// Unificar no críticos para mantener <= 12 mallas exactas
mats.darkPlastic = mats.icBlack;
mats.grilleMetal = mats.aluminumCap;
mats.piezoCone = mats.smdCapTan;

function addCaja(col, mat, dx, dy, dz, x, y, z) {
  const g = new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

const body = crearColector();

// 1. Placa PCB de 40 × 60 × 1,6 mm con 4 taladros de montaje Ø3 mm
addPlacaPCB(body, mats, {
  width: W,
  height: L,
  thick: T,
  zBack: 0,
  cornerR: 2.0,
  holes: [
    { x: -16.0, y: 26.0, r: 1.5, padR: 2.4, plated: true },
    { x: 16.0, y: 26.0, r: 1.5, padR: 2.4, plated: true },
    { x: -16.0, y: -25.0, r: 1.5, padR: 2.4, plated: true },
    { x: 16.0, y: -25.0, r: 1.5, padR: 2.4, plated: true },
  ],
});

// 2. Antena de bucle PCB de 4 espiras (13,56 MHz) ocupando la mitad +Y
const ANT_YC = 11.5;
for (let k = 0; k < 4; k++) {
  const hw = 17.6 - k * 1.35;
  const hh = 12.2 - k * 1.35;
  const pts = [
    [-hw, ANT_YC - hh],
    [-hw, ANT_YC + hh],
    [hw, ANT_YC + hh],
    [hw, ANT_YC - hh],
    [-(hw - 0.6), ANT_YC - hh],
  ];
  addPista(body, mats.pcbTrace, pts, { width: 0.72, z: T, face: "top" });
  // Replica en la cara inferior para simular bucle resonante real
  addPista(body, mats.pcbTrace, pts, { width: 0.65, z: 0, face: "bot" });
}

// Conexiones RF desde el bucle interior de antena hacia las dos bobinas L1/L2
for (const side of [-1, 1]) {
  addPista(body, mats.pcbTrace, [[side * 6.0, 3.3], [side * 6.0, -4.6]], { width: 0.55, z: T, face: "top" });
}
for (const side of [-1, 1]) {
  for (const r of [2.6, 4.4, 6.2]) {
    const segs = 14;
    const pts = [];
    for (let i = 0; i <= segs; i++) {
      const a = -Math.PI / 4 + (i / segs) * (Math.PI / 2);
      pts.push([side * Math.cos(a) * r, ANT_YC + Math.sin(a) * r]);
    }
    addPista(body, mats.silkWhite, pts, { width: 0.42, z: T + 0.02, face: "top" });
  }
}
const centerDot = cilindro(1.05, 1.05, 0.04, "z", 14);
centerDot.translate(0, ANT_YC, T + 0.036);
body.add(mats.silkWhite, centerDot);

// 3. Chip MFRC522 QFN-32 (5 × 5 mm) rotado 45° (sello visual del RC522)
const IC_X = 0.0;
const IC_Y = -11.0;
addQFN(body, mats, {
  x: IC_X,
  y: IC_Y,
  z: T,
  face: "top",
  rotZ: Math.PI / 4,
  bodyW: 5.0,
  bodyL: 5.0,
  bodyH: 0.85,
  pinsPerSide: 8,
  pitch: 0.5,
});
// Punto de pin 1 y grabado láser sobre el QFN-32
const p1Dot = cilindro(0.28, 0.28, 0.04, "z", 10);
p1Dot.translate(IC_X - 1.9, IC_Y, T + 0.87);
body.add(mats.silkWhite, p1Dot);
addSerigrafia(body, mats.silkWhite, "522", { x: IC_X, y: IC_Y, z: T + 0.87, height: 0.9, stroke: 0.1, rotZ: Math.PI / 4 });

// 4. Cristal metálico de 27,12 MHz junto al chip MFRC522
const XT_X = 10.5;
const XT_Y = -11.0;
const xtalBase = cajaRedondeada(4.8, 10.2, 0.5, 0.8, 1);
xtalBase.translate(XT_X, XT_Y, T + 0.25);
body.add(mats.solderSilver, xtalBase);
const xtalCan = cajaRedondeada(4.1, 9.2, 2.75, 1.1, 2);
xtalCan.translate(XT_X, XT_Y, T + 1.8);
body.add(mats.aluminumCap, xtalCan);
addSerigrafia(body, mats.icBlack, "27.12", { x: XT_X, y: XT_Y, z: T + 3.16, height: 0.9, stroke: 0.1, rotZ: Math.PI / 2 });

// 5. Red de adaptación LC de antena (2 bobinas SMD + condensadores + resistencias)
for (const ix of [-6.0, 6.0]) {
  const ind = cajaRedondeada(3.2, 2.6, 1.35, 0.2, 1);
  ind.translate(ix, -4.6, T + 0.68);
  body.add(mats.icBlack, ind);
  for (const sx of [-1.45, 1.45]) {
    addCaja(body, mats.solderSilver, 0.55, 2.2, 0.9, ix + sx, -4.6, T + 0.45);
  }
}

// LED indicador de encendido PWR (rojo)
addLedSMD(body, mats, { x: -13.5, y: -11.0, z: T, face: "top", size: "0805", matLens: mats.ledPwr });
addSerigrafia(body, mats.silkWhite, "PWR", { x: -13.5, y: -13.1, z: T, height: 0.72, stroke: 0.085 });

// Resistencias y condensadores SMD alrededor del QFN-32
for (const [rx, ry, rot] of [
  [-9.5, -11.0, Math.PI / 2],
  [-8.0, -15.5, 0],
  [-4.5, -17.2, 0],
  [0.0, -17.5, Math.PI / 2],
  [4.5, -17.2, 0],
  [8.0, -15.5, 0],
  [-10.2, -5.0, Math.PI / 2],
  [10.2, -5.0, Math.PI / 2],
]) {
  addResistorSMD(body, mats, { x: rx, y: ry, z: T, face: "top", rotZ: rot, size: "0603" });
}
for (const [cx, cy, rot] of [
  [-2.4, -4.8, Math.PI / 2],
  [2.4, -4.8, Math.PI / 2],
  [-5.6, -11.0, Math.PI / 2],
  [5.6, -11.0, Math.PI / 2],
  [-2.4, -15.2, Math.PI / 2],
  [2.4, -15.2, Math.PI / 2],
  [14.2, -16.2, Math.PI / 2],
  [-14.2, -16.2, Math.PI / 2],
]) {
  addCapacitorSMD(body, mats, { x: cx, y: cy, z: T, face: "top", rotZ: rot, size: "0805" });
}

// Pistas de cobre desde la cabecera hacia el QFN-32 y la red de antena
for (let i = 0; i < PINS.length; i++) {
  const px = (i - 3.5) * 2.54;
  addPista(body, mats.pcbTrace, [[px, -27.5], [px, -22.5], [px * 0.45, -16.5], [px * 0.3, -13.8]], {
    width: 0.34,
    z: T,
    face: "top",
  });
}

// Vías repartidas
for (const [vx, vy] of [
  [-12.0, -3.5], [12.0, -3.5], [-12.0, -18.5], [12.0, -18.5],
  [-7.5, -1.0], [7.5, -1.0], [0, -2.5], [-6.0, 3.3], [6.0, 3.3],
  [-18.4, 11.5], [18.4, 11.5],
]) {
  addVia(body, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.34, rHole: 0.16 });
}

// 6. Cabecera acodada de 8 pines en el borde -Y (SDA, SCK, MOSI, MISO, IRQ, GND, RST, 3.3V)
const PAD_Y = -27.5;
const TIP_Y = -38.8;
const PIN_Z = T + 1.27;
for (let i = 0; i < PINS.length; i++) {
  const px = (i - 3.5) * 2.54;
  const blk = cajaRedondeada(2.46, 2.54, 2.54, 0.22, 1);
  blk.translate(px, PAD_Y - 2.1, PIN_Z);
  body.add(mats.darkPlastic, blk);

  addCaja(body, mats.solderSilver, 0.64, 0.64, PIN_Z + 0.5, px, PAD_Y, (PIN_Z - 0.5) / 2);
  const hLen = Math.abs(TIP_Y - PAD_Y) - 0.38;
  addCaja(body, mats.solderSilver, 0.64, hLen, 0.64, px, PAD_Y - hLen / 2, PIN_Z);

  const tip = new THREE.CylinderGeometry(0.14, 0.44, 0.4, 4, 1, false);
  tip.rotateY(Math.PI / 4);
  tip.rotateX(-Math.PI / 2);
  const tipNI = tip.toNonIndexed();
  tip.dispose();
  tipNI.computeVertexNormals();
  tipNI.translate(px, TIP_Y + 0.2, PIN_Z);
  body.add(mats.solderSilver, tipNI);

  const hPad = cilindro(0.76, 0.76, 0.06, "z", 12);
  hPad.translate(px, PAD_Y, T + 0.025);
  body.add(mats.solderSilver, hPad);
  addSoldadura(body, mats.solderSilver, { x: px, y: PAD_Y, z: 0, rBase: 0.85, rTop: 0.32, height: 0.72, face: "bot", segs: 10 });
}

// 7. Serigrafía frontal y trasera
addSerigrafia(body, mats.silkWhite, "RFID-RC522", { x: 0, y: 26.2, z: T, height: 1.5, stroke: 0.16 });
// Rótulo 13.56MHZ ligeramente por encima de las dos conexiones RF
addSerigrafia(body, mats.silkWhite, "13.56MHZ", { x: 0, y: 2.8, z: T, height: 0.95, stroke: 0.11 });

// Etiquetas individuales de los 8 pines en vertical (para máxima legibilidad sin solaparse)
const pinLabels = ["SDA", "SCK", "MOSI", "MISO", "IRQ", "GND", "RST", "3.3V"];
for (let i = 0; i < pinLabels.length; i++) {
  const px = (i - 3.5) * 2.54;
  addSerigrafia(body, mats.silkWhite, pinLabels[i], {
    x: px,
    y: -22.2,
    z: T,
    height: 0.72,
    stroke: 0.085,
    rotZ: Math.PI / 2,
  });
}

// Dorso
addSerigrafia(body, mats.silkWhite, "MFRC522", { x: 0, y: 11.5, z: 0, height: 2.2, stroke: 0.24, face: "bot" });
addSerigrafia(body, mats.silkWhite, "RFID READER", { x: 0, y: -11.0, z: 0, height: 1.4, stroke: 0.15, face: "bot" });
addSerigrafia(body, mats.silkWhite, "SPI 3.3V ONLY", { x: 0, y: -14.8, z: 0, height: 1.15, stroke: 0.12, face: "bot" });

// Escena
const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
for (let i = 0; i < PINS.length; i++) {
  const n = new THREE.Object3D();
  n.name = `pin_${PINS[i]}`;
  n.position.set((i - 3.5) * 2.54, TIP_Y, PIN_Z);
  pines.add(n);
}
scene.add(pines);

for (const [name, pos] of [
  ["tornillo_1", [-16.0, 26.0, T]],
  ["tornillo_2", [16.0, 26.0, T]],
  ["tornillo_3", [-16.0, -25.0, T]],
  ["tornillo_4", [16.0, -25.0, T]],
  ["antena", [0.0, ANT_YC, T + 0.04]],
]) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...pos);
  scene.add(m);
}

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK rfid-rc522 -> modelo.glb");
