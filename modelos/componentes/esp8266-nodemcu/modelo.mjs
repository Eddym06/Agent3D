// modelos/componentes/esp8266-nodemcu/modelo.mjs
// Placa NodeMCU v2 (Amica, 25.4 x 49.0 mm) con módulo ESP-12E, CP2102, AMS1117-3.3, Micro-USB, RST y FLASH.
// Unidades: mm, +Z arriba, antena Wi-Fi en +Y, Micro-USB en -Y.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  cajaRedondeada,
  addPlacaPCB,
  addPista,
  addSerigrafia,
  addTiraPinesColumna,
  addMicroUSB,
  addPulsadorSMD,
  addQFN,
  addSOT223,
  addTransistorSOT23,
  addResistorSMD,
  addCapacitorSMD,
  addLedSMD,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const PCB_W = 25.4;
const PCB_H = 49.0;
const PCB_T = 1.6;
const ROW_X = 11.43; // 0.9" típico de NodeMCU v2 Amica
const PITCH = 2.54;
const Y_TOP = 17.78;
const PIN_LEN = 8.5;

// Materiales (10 únicos en body + 2 botones = 12 mallas exactas <= 12)
const solderSilver = new THREE.MeshStandardMaterial({
  name: "solderSilver",
  color: 0xcccfd5,
  roughness: 0.24,
  metalness: 0.90,
});
const icBlack = new THREE.MeshStandardMaterial({
  name: "icBlack",
  color: 0x22262d,
  roughness: 0.44,
  metalness: 0.08,
});
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({
    name: "pcbMask",
    color: 0x1e2228, // gris carbón / negro mate típico NodeMCU v2
    roughness: 0.56,
    metalness: 0.06,
  }),
  pcbTrace: new THREE.MeshStandardMaterial({
    name: "pcbTrace",
    color: 0x2c323b,
    roughness: 0.34,
    metalness: 0.18,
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
  solderSilver,
  aluminumCap: solderSilver,
  brass: new THREE.MeshStandardMaterial({
    name: "brass",
    color: 0xd4a942, // antena de pista dorada del ESP-12E
    roughness: 0.28,
    metalness: 0.86,
  }),
  icBlack,
  darkPlastic: new THREE.MeshStandardMaterial({
    name: "darkPlastic",
    color: 0x14161a,
    roughness: 0.68,
    metalness: 0.03,
  }),
  cavityDark: icBlack,
  smdCapTan: new THREE.MeshStandardMaterial({
    name: "smdCapTan",
    color: 0xb8864d,
    roughness: 0.36,
    metalness: 0.08,
  }),
  ledEsp: new THREE.MeshStandardMaterial({
    name: "led_esp",
    color: 0x2e8eff,
    emissive: 0x0a2e66,
    emissiveIntensity: 0.9,
    roughness: 0.22,
    metalness: 0.05,
  }),
};

const col = crearColector();
const colRst = crearColector();
const colFlash = crearColector();

// 1. PCB 25.4 x 49.0 x 1.6 mm con 4 agujeros + 30 pads de pines
const holes = [
  { x: -10.2, y: 22.0, r: 1.1, padR: 1.7, plated: false },
  { x: 10.2, y: 22.0, r: 1.1, padR: 1.7, plated: false },
  { x: -10.2, y: -22.0, r: 1.1, padR: 1.7, plated: false },
  { x: 10.2, y: -22.0, r: 1.1, padR: 1.7, plated: false },
];
for (let i = 0; i < 15; i++) {
  const py = Y_TOP - i * PITCH;
  holes.push({ x: -ROW_X, y: py, r: 0.5, padR: 0.82, plated: false });
  holes.push({ x: ROW_X, y: py, r: 0.5, padR: 0.82, plated: false });
}
addPlacaPCB(col, mats, {
  width: PCB_W,
  height: PCB_H,
  thick: PCB_T,
  zBack: 0,
  cornerR: 1.1,
  holes,
  curveSegs: 3,
});

// 2. Tiras macho 2x15 hacia -Z
addTiraPinesColumna(col, mats, {
  count: 15, pitch: PITCH, x: -ROW_X, yTop: Y_TOP,
  zBoardBack: 0, zBoardFront: PCB_T, pinLen: PIN_LEN, padR: 0.78, solderSegs: 4,
});
addTiraPinesColumna(col, mats, {
  count: 15, pitch: PITCH, x: ROW_X, yTop: Y_TOP,
  zBoardBack: 0, zBoardFront: PCB_T, pinLen: PIN_LEN, padR: 0.78, solderSegs: 4,
});

// 3. Módulo ESP-12E en la parte superior (+Y)
const ESP_W = 16.0;
const ESP_H = 24.0;
const ESP_Y = 10.2;
const ESP_Z = PCB_T;
const espPcb = new THREE.BoxGeometry(ESP_W, ESP_H, 0.8);
espPcb.translate(0, ESP_Y, ESP_Z + 0.4);
col.add(mats.darkPlastic, espPcb);

// Blindaje metálico RF del ESP-12E
const shield = cajaRedondeada(14.8, 15.8, 2.35, 0.25, 1);
shield.translate(0, ESP_Y - 3.6, ESP_Z + 0.8 + 1.175);
col.add(mats.aluminumCap, shield);

// Pequeña etiqueta funcional sobre el blindaje (sin marca comercial)
addSerigrafia(col, mats.cavityDark, "ESP8266", {
  x: 0, y: ESP_Y - 3.6, z: ESP_Z + 3.16, height: 1.1, stroke: 0.14,
});

// Pads almenados del ESP-12E (8 a cada lado + 6 abajo)
for (let i = 0; i < 8; i++) {
  const py = ESP_Y - 9.0 + i * 2.0;
  for (const sx of [-1, 1]) {
    const pad = new THREE.BoxGeometry(0.95, 1.0, 0.88);
    pad.translate(sx * (ESP_W / 2 - 0.15), py, ESP_Z + 0.44);
    col.add(mats.solderSilver, pad);
  }
}
for (let i = 0; i < 6; i++) {
  const px = -5.0 + i * 2.0;
  const pad = new THREE.BoxGeometry(1.0, 0.95, 0.88);
  pad.translate(px, ESP_Y - ESP_H / 2 + 0.15, ESP_Z + 0.44);
  col.add(mats.solderSilver, pad);
}

// Antena de pista meandro dorada en la parte superior del ESP-12E
const antZ = ESP_Z + 0.82;
const antPts = [
  [-6.2, 16.6], [-6.2, 20.6], [-4.4, 20.6], [-4.4, 17.6],
  [-2.6, 17.6], [-2.6, 20.6], [-0.8, 20.6], [-0.8, 17.6],
  [1.0, 17.6], [1.0, 20.6], [2.8, 20.6], [2.8, 17.6],
  [4.6, 17.6], [4.6, 20.6], [6.4, 20.6],
];
addPista(col, mats.brass, antPts, { z: antZ, width: 0.62, thick: 0.05, face: "top" });

// LED azul integrado (GPIO2 / D4) en esquina superior derecha de la zona de antena
addLedSMD(col, mats, {
  x: 6.4, y: 16.3, z: ESP_Z + 0.8, matLens: mats.ledEsp, size: "0805",
});

// 4. Regulador AMS1117-3.3 (SOT-223)
addSOT223(col, mats, {
  x: -5.4, y: -8.6, z: PCB_T, rotZ: Math.PI / 2, h: 1.6,
});

// 5. Puente USB-UART CP2102 (QFN-28)
addQFN(col, mats, {
  x: 1.6, y: -13.0, z: PCB_T, size: 5.0, h: 0.8, perSide: 7, pitch: 0.5,
});

// 6. Transistores auto-reset (SOT-23) + condensadores/resistencias SMD
addTransistorSOT23(col, mats, { x: 6.6, y: -9.8, z: PCB_T, face: "top" });
addTransistorSOT23(col, mats, { x: 6.6, y: -13.2, z: PCB_T, face: "top" });

for (const [cx, cy, rot] of [
  [-5.2, -13.8, 0], [-5.2, -15.6, 0], [-2.2, -5.8, Math.PI / 2],
  [3.0, -5.8, Math.PI / 2], [5.8, -5.8, 0],
]) {
  addCapacitorSMD(col, mats, { x: cx, y: cy, z: PCB_T, rotZ: rot, size: "0603" });
}
for (const [rx, ry, rot] of [
  [-1.8, -8.5, 0], [0.8, -8.5, 0], [4.5, -16.8, 0], [-2.4, -17.0, 0],
]) {
  addResistorSMD(col, mats, { x: rx, y: ry, z: PCB_T, rotZ: rot, size: "0603" });
}

// 7. Micro-USB en el borde -Y (boca mira hacia -Y por defecto)
addMicroUSB(col, mats, {
  x: 0, y: -26.0, z: PCB_T, w: 7.5, d: 5.2, h: 2.6,
});

// 8. Botones móviles RST y FLASH flanqueando el Micro-USB
addPulsadorSMD(col, mats, {
  x: -6.4, y: -21.2, z: PCB_T, w: 3.6, d: 2.9, h: 1.45, r: 0.85,
  colBoton: colRst, zBoton: 0.72,
});
addPulsadorSMD(col, mats, {
  x: 6.4, y: -21.2, z: PCB_T, w: 3.6, d: 2.9, h: 1.45, r: 0.85,
  colBoton: colFlash, zBoton: 0.72,
});

// 9. Pistas visibles en la cara inferior
addPista(col, mats.pcbTrace, [[-9.8, 17.78], [-5.2, 12.0], [-5.2, -5.0]], { z: 0, width: 0.28, face: "bot" });
addPista(col, mats.pcbTrace, [[9.8, 17.78], [5.4, 12.0], [5.4, -10.0]], { z: 0, width: 0.28, face: "bot" });
addPista(col, mats.pcbTrace, [[-9.8, -17.78], [-4.0, -17.78], [-4.0, -10.0]], { z: 0, width: 0.34, face: "bot" });

// 10. Serigrafía funcional (cara superior: RST / FLASH; cara inferior: los 30 pines)
addSerigrafia(col, mats.silkWhite, "RST", { x: -6.4, y: -18.2, z: PCB_T, height: 0.85, stroke: 0.10 });
addSerigrafia(col, mats.silkWhite, "FLASH", { x: 6.4, y: -18.2, z: PCB_T, height: 0.85, stroke: 0.10 });

const leftLabels = [
  "A0", "RSV", "RSV", "SD3", "SD2", "SD1", "CMD", "SD0", "CLK",
  "GND", "3V3", "EN", "RST", "GND", "VIN",
];
const rightLabels = [
  "D0", "D1", "D2", "D3", "D4", "3V3", "GND", "D5", "D6",
  "D7", "D8", "RX", "TX", "GND", "3V3",
];
for (let i = 0; i < 15; i++) {
  const py = Y_TOP - i * PITCH;
  addSerigrafia(col, mats.silkWhite, leftLabels[i], {
    x: -8.6, y: py, z: 0, height: 0.82, stroke: 0.095, face: "bot", align: "right",
  });
  addSerigrafia(col, mats.silkWhite, rightLabels[i], {
    x: 8.6, y: py, z: 0, height: 0.82, stroke: 0.095, face: "bot", align: "left",
  });
}

// 11. Escena, nodos y exportación
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));
scene.add(colRst.buildGroup("boton_rst"));
scene.add(colFlash.buildGroup("boton_flash"));

const leftNames = [
  "A0", "RSV", "RSV2", "SD3", "SD2", "SD1", "CMD", "SD0", "CLK",
  "GND", "3V3", "EN", "RST", "GND2", "VIN",
];
const rightNames = [
  "D0", "D1", "D2", "D3", "D4", "3V32", "GND3", "D5", "D6",
  "D7", "D8", "RX", "TX", "GND4", "3V33",
];
for (let i = 0; i < 15; i++) {
  const py = Y_TOP - i * PITCH;
  const pL = new THREE.Object3D();
  pL.name = `pin_${leftNames[i]}`;
  pL.position.set(-ROW_X, py, -PIN_LEN);
  scene.add(pL);

  const pR = new THREE.Object3D();
  pR.name = `pin_${rightNames[i]}`;
  pR.position.set(ROW_X, py, -PIN_LEN);
  scene.add(pR);
}
for (const [i, [hx, hy]] of [[-10.2, 22.0], [10.2, 22.0], [-10.2, -22.0], [10.2, -22.0]].entries()) {
  const m = new THREE.Object3D();
  m.name = `tornillo_${i + 1}`;
  m.position.set(hx, hy, PCB_T);
  scene.add(m);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
