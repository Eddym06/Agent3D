// modelos/componentes/sht31/modelo.mjs
// Módulo sensor I2C de temperatura y humedad SHT31 (PCB 20 x 13 x 1,6 mm, DFN-8 con filtro PTFE).
// Unidades: mm, +Z arriba, tira recta de 7 pines hacia -Z.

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
  addMarcoSerigrafia,
  addResistorSMD,
  addCapacitorSMD,
  addTiraPinesRecta,
  cajaRedondeada,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const T = 1.6;
const W = 20.0;
const H = 13.0;
const PIN_Y = -4.5;
const PINS = ["VIN", "GND", "SCL", "SDA", "ADR", "RST", "ALR"];

const mats = crearMaterialesElectronica({
  pcbColor: 0x0e5b72,   // Verde azulado mate distintivo
  traceColor: 0x1a7f9c,
});
mats.pcbMask.roughness = 0.5;

const body = crearColector();

// 1. Placa PCB de 20 x 13 x 1,6 mm con 2 taladros M2 (Ø2,2 mm)
addPlacaPCB(body, mats, {
  width: W,
  height: H,
  thick: T,
  zBack: 0,
  cornerR: 1.4,
  holes: [
    { x: -7.2, y: 3.8, r: 1.1, padR: 1.85, plated: true },
    { x: 7.2, y: 3.8, r: 1.1, padR: 1.85, plated: true },
  ],
});

// 2. Chip SHT31 (DFN-8, 2,5 x 2,5 x 0,9 mm) con membrana blanca PTFE arriba
const SX = 0.0;
const SY = 1.8;
const icBody = cajaRedondeada(2.5, 2.5, 0.85, 0.08, 1);
icBody.translate(SX, SY, T + 0.48);
body.add(mats.icBlack, icBody);

// Membrana blanca PTFE característica sobre el encapsulado
const ptfe = new THREE.BoxGeometry(1.75, 1.75, 0.12);
ptfe.translate(SX, SY, T + 0.94);
body.add(mats.silkWhite, ptfe);
// Orificio/relieve circular central
const aperture = cilindro(0.58, 0.58, 0.06, "z", 14);
aperture.translate(SX, SY, T + 0.99);
body.add(mats.aluminumCap, aperture);

// Contactos laterales DFN-8
for (let i = 0; i < 4; i++) {
  const py = SY + (i - 1.5) * 0.5;
  for (const sx of [-1, 1]) {
    const pad = new THREE.BoxGeometry(0.42, 0.26, 0.22);
    pad.translate(SX + sx * 1.25, py, T + 0.12);
    body.add(mats.solderSilver, pad);
  }
}

// Marco de aislamiento serigrafiado alrededor del sensor
addMarcoSerigrafia(body, mats.silkWhite, { x: SX, y: SY, w: 4.4, h: 4.4, z: T, r: 0.35, stroke: 0.11, face: "top" });

// 3. SMD: pull-ups I2C (SCL/SDA), pull-down ADR, pull-up RST y condensador de desacoplo
addCapacitorSMD(body, mats, { x: -3.8, y: 2.0, z: T, face: "top", rotZ: Math.PI / 2, size: "0805" });
addResistorSMD(body, mats, { x: 3.8, y: 3.0, z: T, face: "top", rotZ: 0, size: "0603" });
addResistorSMD(body, mats, { x: 3.8, y: 1.4, z: T, face: "top", rotZ: 0, size: "0603" });
addResistorSMD(body, mats, { x: -3.8, y: -0.6, z: T, face: "top", rotZ: 0, size: "0603" });
addResistorSMD(body, mats, { x: 3.8, y: -0.6, z: T, face: "top", rotZ: 0, size: "0603" });

// Pistas y vías
addPista(body, mats.pcbTrace, [[-2.54, PIN_Y], [-2.54, -1.2], [-1.3, 1.3]], { z: T, width: 0.26, face: "top" });
addPista(body, mats.pcbTrace, [[0.0, PIN_Y], [0.0, -0.5], [1.3, 1.3]], { z: T, width: 0.26, face: "top" });
addPista(body, mats.pcbTrace, [[-7.62, PIN_Y], [-7.62, -1.0], [-4.8, 2.0]], { z: T, width: 0.32, face: "top" });
addPista(body, mats.pcbTrace, [[-5.08, PIN_Y], [-5.08, 0.2], [-1.3, 2.2]], { z: T, width: 0.3, face: "top" });
for (const [vx, vy] of [[-8.6, -0.8], [8.6, -0.8], [-8.6, 1.2], [8.6, 1.2]]) {
  addVia(body, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.28, rHole: 0.12 });
}
const p1Dot = cilindro(0.28, 0.28, 0.03, "z", 10);
p1Dot.translate(-9.0, -4.5, T + 0.03);
body.add(mats.silkWhite, p1Dot);

// 4. Tira recta de 7 pines hacia -Z (paso 2,54 mm)
addTiraPinesRecta(body, mats, {
  count: 7,
  pitch: 2.54,
  x: 0,
  y: PIN_Y,
  zBoardBack: 0,
  zBoardFront: T,
  pinLen: 6.0,
  pinW: 0.64,
  housingH: 2.5,
  side: "bot",
});

// 5. Serigrafía frontal y trasera (sin marcas comerciales)
addSerigrafia(body, mats.silkWhite, "SHT31", { x: 0, y: 5.05, z: T, height: 1.15, stroke: 0.13 });
for (let i = 0; i < PINS.length; i++) {
  const px = (i - 3) * 2.54;
  addSerigrafia(body, mats.silkWhite, PINS[i], { x: px, y: -2.4, z: T, height: 0.66, stroke: 0.085 });
}
addSerigrafia(body, mats.silkWhite, "SHT31 I2C", { x: 0, y: 4.1, z: 0, height: 1.12, stroke: 0.13, face: "bot" });
addSerigrafia(body, mats.silkWhite, "ADDR 0X44/45", { x: 0, y: 1.9, z: 0, height: 0.85, stroke: 0.1, face: "bot" });
addSerigrafia(body, mats.silkWhite, "2.5-5.5V", { x: 0, y: -0.2, z: 0, height: 0.85, stroke: 0.1, face: "bot" });

// Escena
const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
for (let i = 0; i < PINS.length; i++) {
  const n = new THREE.Object3D();
  n.name = `pin_${PINS[i]}`;
  n.position.set((i - 3) * 2.54, PIN_Y, -6.0);
  pines.add(n);
}
scene.add(pines);

for (const [name, pos] of [
  ["tornillo_1", [-7.2, 3.8, T]],
  ["tornillo_2", [7.2, 3.8, T]],
  ["ojo", [SX, SY, T + 0.95]],
]) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...pos);
  scene.add(m);
}

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK sht31 -> modelo.glb");
