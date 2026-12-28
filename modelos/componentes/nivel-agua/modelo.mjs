// modelos/componentes/nivel-agua/modelo.mjs
// Sensor de nivel de agua / lluvia de pistas paralelas (PCB roja 20 x 62 x 1,6 mm, 10 pistas, 3 pines S/+/-).
// Unidades: mm, +Z arriba, pistas hacia -Y, cabecera de 3 pines hacia +Y.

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
  addResistorSMD,
  addTransistorSOT23,
  addLedSMD,
  cajaRedondeada,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const T = 1.6;
const W = 20.0;
const L = 62.0;

const base = crearMaterialesElectronica({
  pcbColor: 0xa11c1a,   // Rojo clásico del sensor de nivel de agua
  traceColor: 0xc22a27,
});
base.pcbMask.roughness = 0.48;

const mats = {
  ...base,
  ledPwr: new THREE.MeshStandardMaterial({
    name: "led_pwr",
    color: 0xff3b2f,
    emissive: 0x5c0c07,
    emissiveIntensity: 0.4,
    roughness: 0.24,
    metalness: 0.05,
  }),
};

function addCaja(col, mat, dx, dy, dz, x, y, z) {
  const g = new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

const body = crearColector();

// 1. Placa roja de 20 x 62 x 1,6 mm con 2 taladros Ø3,0 mm en los hombros superiores
addPlacaPCB(body, mats, {
  width: W,
  height: L,
  thick: T,
  zBack: 0,
  cornerR: 1.5,
  holes: [
    { x: -7.0, y: 24.5, r: 1.5, padR: 2.25, plated: true },
    { x: 7.0, y: 24.5, r: 1.5, padR: 2.25, plated: true },
  ],
});

// 2. 10 pistas paralelas expuestas (40 x 16 mm, y = -28,5 a +11,5), intercaladas como peine
const Y_TR_TOP = 11.5;
const Y_TR_BOT = -28.5;
const TR_LEN = Y_TR_TOP - Y_TR_BOT;
const TR_W = 0.85;
const TR_PITCH = 1.68; // 9 * 1.68 + 0.85 = 15.97 mm (~16 mm)

// Barras colectoras superior (alimentación) e inferior (señal)
const busW = 16.0;
for (let i = 0; i < 10; i++) {
  const tx = (i - 4.5) * TR_PITCH;
  const isUpper = i % 2 === 0;
  const yStart = isUpper ? Y_TR_TOP : Y_TR_TOP - 2.6;
  const yEnd = isUpper ? Y_TR_BOT + 2.6 : Y_TR_BOT;
  const len = yStart - yEnd;
  const strip = new THREE.PlaneGeometry(TR_W, len);
  strip.translate(tx, (yStart + yEnd) / 2, T + 0.028);
  body.add(mats.solderSilver, strip);
}
// Uniones horizontales de peine
const topBus = new THREE.PlaneGeometry(busW - 1.4, 0.9);
topBus.translate(-0.7, Y_TR_TOP + 0.45, T + 0.028);
body.add(mats.solderSilver, topBus);
const botBus = new THREE.PlaneGeometry(busW - 1.4, 0.9);
botBus.translate(0.7, Y_TR_BOT - 0.45, T + 0.028);
body.add(mats.solderSilver, botBus);

// Subida lateral de la señal desde el peine inferior hasta la zona de electrónica
addPista(body, mats.solderSilver, [[7.7, Y_TR_BOT - 0.45], [8.85, Y_TR_BOT - 0.45], [8.85, 13.9], [3.5, 15.5]], {
  z: T,
  width: 0.48,
  face: "top",
});

// 3. Zona superior de electrónica: transistor NPN SOT-23, 3 resistencias SMD y LED de encendido
addTransistorSOT23(body, mats, { x: -3.2, y: 17.5, z: T, face: "top", rotZ: 0 });
addResistorSMD(body, mats, { x: 2.8, y: 18.0, z: T, face: "top", rotZ: 0, size: "0805" });
addResistorSMD(body, mats, { x: 2.8, y: 15.5, z: T, face: "top", rotZ: 0, size: "0805" });
addResistorSMD(body, mats, { x: -3.2, y: 14.5, z: T, face: "top", rotZ: 0, size: "0603" });
addLedSMD(body, mats, { x: -6.8, y: 16.5, z: T, face: "top", rotZ: Math.PI / 2, size: "0805", matLens: mats.ledPwr });

// Pistas y vías
addPista(body, mats.pcbTrace, [[-2.54, 28.5], [-2.54, 20.5], [-3.2, 18.5]], { z: T, width: 0.35, face: "top" });
addPista(body, mats.pcbTrace, [[0.0, 28.5], [0.0, 21.0], [2.8, 18.0]], { z: T, width: 0.35, face: "top" });
addPista(body, mats.pcbTrace, [[2.54, 28.5], [2.54, 21.0], [7.7, 15.5]], { z: T, width: 0.35, face: "top" });
for (const [vx, vy] of [[-7.2, 20.6], [7.2, 20.6], [-7.2, 13.0]]) {
  addVia(body, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.34, rHole: 0.15 });
}

// 4. Cabecera de 3 pines acodada hacia +Y (S, +, -)
const PAD_Y = 28.8;
const TIP_Y = 40.0;
const PIN_Z = T + 1.27;
const PINS = ["S", "+", "-"];
for (let i = 0; i < PINS.length; i++) {
  const px = (i - 1) * 2.54;
  const blk = cajaRedondeada(2.46, 2.54, 2.54, 0.22, 1);
  blk.translate(px, PAD_Y + 2.2, PIN_Z);
  body.add(mats.darkPlastic, blk);

  addCaja(body, mats.solderSilver, 0.64, 0.64, PIN_Z + 0.5, px, PAD_Y, (PIN_Z - 0.5) / 2);
  const hLen = TIP_Y - PAD_Y - 0.38;
  addCaja(body, mats.solderSilver, 0.64, hLen, 0.64, px, PAD_Y + hLen / 2, PIN_Z);
  const tip = new THREE.CylinderGeometry(0.14, 0.44, 0.4, 4, 1, false);
  tip.rotateY(Math.PI / 4);
  tip.rotateX(Math.PI / 2);
  const tipNI = tip.toNonIndexed();
  tip.dispose();
  tipNI.computeVertexNormals();
  tipNI.translate(px, TIP_Y - 0.2, PIN_Z);
  body.add(mats.solderSilver, tipNI);

  addSoldadura(body, mats.solderSilver, { x: px, y: PAD_Y, z: 0, rBase: 0.85, rTop: 0.32, height: 0.72, face: "bot", segs: 10 });
}

// 5. Serigrafía frontal y trasera
addSerigrafia(body, mats.silkWhite, "S", { x: -2.54, y: 25.4, z: T, height: 1.35, stroke: 0.15 });
addSerigrafia(body, mats.silkWhite, "+", { x: 0.0, y: 25.4, z: T, height: 1.35, stroke: 0.15 });
addSerigrafia(body, mats.silkWhite, "-", { x: 2.54, y: 25.4, z: T, height: 1.35, stroke: 0.15 });
addSerigrafia(body, mats.silkWhite, "WATER SENSOR", { x: 0.0, y: 21.8, z: T, height: 1.0, stroke: 0.12 });
addSerigrafia(body, mats.silkWhite, "PWR", { x: -6.8, y: 14.0, z: T, height: 0.82, stroke: 0.1 });
addSerigrafia(body, mats.silkWhite, "WATER LEVEL", { x: 0.0, y: 0.0, z: 0, height: 1.5, stroke: 0.16, rotZ: Math.PI / 2, face: "bot" });
addSerigrafia(body, mats.silkWhite, "3-5V DC", { x: 0.0, y: 18.0, z: 0, height: 1.15, stroke: 0.13, face: "bot" });

// Marca horizontal de nivel máximo en la cara frontal y marcas de graduación laterales
const maxLine = new THREE.PlaneGeometry(17.6, 0.32);
maxLine.translate(0, 12.6, T + 0.038);
body.add(mats.silkWhite, maxLine);
for (let yTick = -25; yTick <= 10; yTick += 5) {
  const tick = new THREE.PlaneGeometry(yTick % 10 === 0 ? 1.15 : 0.72, 0.22);
  tick.translate(-9.05, yTick, T + 0.038);
  body.add(mats.silkWhite, tick);
}

// Punto pin 1 junto a S
const p1Dot = cilindro(0.28, 0.28, 0.03, "z", 10);
p1Dot.translate(-4.6, 28.8, T + 0.03);
body.add(mats.silkWhite, p1Dot);

// Escena
const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
for (let i = 0; i < PINS.length; i++) {
  const n = new THREE.Object3D();
  n.name = `pin_${{ "+": "VCC", "-": "GND" }[PINS[i]] ?? PINS[i]}`;
  n.position.set((i - 1) * 2.54, TIP_Y, PIN_Z);
  pines.add(n);
}
scene.add(pines);

for (const [name, pos] of [
  ["tornillo_1", [-7.0, 24.5, T]],
  ["tornillo_2", [7.0, 24.5, T]],
  ["sonda", [0, -8.5, T]],
]) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...pos);
  scene.add(m);
}

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK nivel-agua -> modelo.glb");
