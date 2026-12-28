// modelos/componentes/humedad-suelo-capacitivo/modelo.mjs
// Sensor capacitivo de humedad de suelo v1.2 (98 x 23 x 1,6 mm) con TL555C y conector JST-PH 2.0 3P.
// Unidades: mm, +Z arriba, punta hacia -Y, conector hacia +Y.

import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import * as THREE from "three";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPista,
  addVia,
  addSerigrafia,
  addMarcoSerigrafia,
  addSoldadura,
  addSOIC,
  addResistorSMD,
  addCapacitorSMD,
  addTransistorSOT23,
  cajaRedondeada,
  cilindro,
  rectRedondeado,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const T = 1.6;
const W = 23.0;
const L = 98.0;
const Y_TOP = L / 2;   // +49
const Y_BOT = -L / 2;  // -49

const base = crearMaterialesElectronica({
  pcbColor: 0x1a1e24,   // Máscara negra satinada clásica v1.2
  traceColor: 0x2a323d, // Cobre bajo máscara negra (placas capacitivas y pistas)
});
base.pcbMask.roughness = 0.54;
base.pcbTrace.roughness = 0.44;
const mats = {
  ...base,
  jstWhite: new THREE.MeshStandardMaterial({
    name: "jstWhite",
    color: 0xdcdbd4, // Nailon blanco hueso del conector JST-PH 2.0
    roughness: 0.62,
    metalness: 0.02,
  }),
};

function makeBladeShape(margin = 0) {
  const hw = W / 2 - margin;
  const top = Y_TOP - margin;
  const bot = Y_BOT + margin;
  const rTop = Math.max(0.4, 2.2 - margin);
  const yShoulder = -28.0 + margin * 0.4;
  const tipHalf = Math.max(1.2, 3.2 - margin * 0.4);
  const rTip = Math.min(tipHalf - 0.1, 2.4);

  const s = new THREE.Shape();
  s.moveTo(-hw + rTop, top);
  s.lineTo(hw - rTop, top);
  s.absarc(hw - rTop, top - rTop, rTop, Math.PI / 2, 0, true);
  s.lineTo(hw, yShoulder);
  s.lineTo(tipHalf, bot + rTip);
  s.absarc(tipHalf - rTip, bot + rTip, rTip, 0, -Math.PI / 2, true);
  s.lineTo(-tipHalf + rTip, bot);
  s.absarc(-tipHalf + rTip, bot + rTip, rTip, -Math.PI / 2, -Math.PI, true);
  s.lineTo(-hw, yShoulder);
  s.lineTo(-hw, top - rTop);
  s.absarc(-hw + rTop, top - rTop, rTop, Math.PI, Math.PI / 2, true);
  s.closePath();
  return s;
}

function addCaja(col, mat, dx, dy, dz, x, y, z) {
  const g = new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// Conector JST-PH 2.0 3P acodado, boca hacia +Y
function addJSTPH3(col, { cx = 0, yMouth = 48.5, zTop = T, pitch = 2.0 } = {}) {
  const cw = 7.9;
  const cd = 6.0;
  const ch = 4.5;
  const yBack = yMouth - cd;
  const wall = 0.72;

  // Base inferior y pared trasera
  addCaja(col, mats.jstWhite, cw, cd, wall, cx, yBack + cd / 2, zTop + wall / 2);
  addCaja(col, mats.jstWhite, cw, wall, ch, cx, yBack + wall / 2, zTop + ch / 2);
  // Paredes laterales
  addCaja(col, mats.jstWhite, wall, cd, ch, cx - cw / 2 + wall / 2, yBack + cd / 2, zTop + ch / 2);
  addCaja(col, mats.jstWhite, wall, cd, ch, cx + cw / 2 - wall / 2, yBack + cd / 2, zTop + ch / 2);
  // Techo con muescas/guías típicas del PH2.0
  addCaja(col, mats.jstWhite, cw, cd - 1.3, wall, cx, yBack + (cd - 1.3) / 2, zTop + ch - wall / 2);
  addCaja(col, mats.jstWhite, 1.3, 1.3, wall, cx - cw / 2 + 0.65, yMouth - 0.65, zTop + ch - wall / 2);
  addCaja(col, mats.jstWhite, 1.3, 1.3, wall, cx + cw / 2 - 0.65, yMouth - 0.65, zTop + ch - wall / 2);
  // Relieves laterales
  for (const sx of [-1, 1]) {
    addCaja(col, mats.jstWhite, 0.35, 1.8, 0.55, cx + sx * (cw / 2 + 0.17), yMouth - 2.0, zTop + ch - 0.6);
  }
  // Fondo oscuro de la cavidad
  addCaja(col, mats.cavityDark, cw - wall * 2 - 0.08, 0.35, ch - wall * 2 - 0.08, cx, yBack + wall + 0.18, zTop + ch / 2);

  // 3 pines metálicos cuadrados dentro de la boca + cola doblada hacia la PCB
  const zPin = zTop + 2.25;
  for (let i = 0; i < 3; i++) {
    const px = cx + (i - 1) * pitch;
    const pinLen = cd - 1.1;
    addCaja(col, mats.solderSilver, 0.52, pinLen, 0.52, px, yMouth - 0.5 - pinLen / 2, zPin);
    // Punta piramidal limpia en y = 48.0
    const tip = new THREE.CylinderGeometry(0.12, 0.36, 0.38, 4, 1, false);
    tip.rotateY(Math.PI / 4);
    tip.rotateX(Math.PI / 2);
    const tipNI = tip.toNonIndexed();
    tip.dispose();
    tipNI.computeVertexNormals();
    tipNI.translate(px, 48.0 - 0.19, zPin);
    col.add(mats.solderSilver, tipNI);

    // Bajada a pad pasante por detrás
    const yPad = yBack - 0.55;
    addCaja(col, mats.solderSilver, 0.52, 0.52, zPin + 0.6, px, yPad, zPin / 2 - 0.15);
    addCaja(col, mats.solderSilver, 0.52, (yBack + wall) - yPad + 0.4, 0.52, px, (yBack + wall + yPad) / 2, zPin);
    // Pad y menisco de estaño en el dorso (-Z)
    addSoldadura(col, mats.solderSilver, {
      x: px,
      y: yPad,
      z: 0,
      rBase: 0.72,
      rTop: 0.28,
      height: 0.68,
      face: "bot",
      segs: 10,
    });
  }
}

// Diodo SMD SOD-123 (rectificador de la salida capacitiva)
function addDiodoSOD123(col, { x, y, z = T, rotZ = 0 } = {}) {
  const gBody = cajaRedondeada(2.7, 1.6, 1.05, 0.14, 1);
  gBody.translate(0, 0, 0.58);
  if (rotZ) gBody.rotateZ(rotZ);
  gBody.translate(x, y, z);
  col.add(mats.icBlack, gBody);

  // Banda de cátodo
  const band = new THREE.BoxGeometry(0.32, 1.62, 0.08);
  band.translate(0.75, 0, 1.12);
  if (rotZ) band.rotateZ(rotZ);
  band.translate(x, y, z);
  col.add(mats.silkWhite, band);

  for (const s of [-1, 1]) {
    const leg = new THREE.BoxGeometry(0.75, 0.68, 0.22);
    leg.translate(s * 1.65, 0, 0.14);
    if (rotZ) leg.rotateZ(rotZ);
    leg.translate(x, y, z);
    col.add(mats.solderSilver, leg);
    const pad = new THREE.PlaneGeometry(0.95, 1.0);
    pad.translate(s * 1.75, 0, 0.024);
    if (rotZ) pad.rotateZ(rotZ);
    pad.translate(x, y, z);
    col.add(mats.solderSilver, pad);
  }
}

const body = crearColector();

// 1. Placa sándwich FR-4 + máscara negra en ambas caras
const maskT = 0.045;
const core = new THREE.ExtrudeGeometry(makeBladeShape(0), {
  depth: T - 2 * maskT,
  bevelEnabled: false,
  curveSegments: 14,
});
core.translate(0, 0, maskT);
body.add(mats.pcbEdge, core);

for (const z0 of [0, T - maskT]) {
  const m = new THREE.ExtrudeGeometry(makeBladeShape(0), {
    depth: maskT,
    bevelEnabled: false,
    curveSegments: 14,
  });
  m.translate(0, 0, z0);
  body.add(mats.pcbMask, m);
}

// 2. Armaduras capacitivas (cobre bajo máscara) en la hoja, cara frontal y trasera
function addCapacitiveElectrodes(face = "top") {
  const dir = face === "bot" ? -1 : 1;
  const zFace = face === "bot" ? -0.016 : T + 0.016;

  // Electrodo central ancho (de y = +16 a y = -44)
  const centerShape = new THREE.Shape();
  centerShape.moveTo(-4.6, 16.0);
  centerShape.lineTo(4.6, 16.0);
  centerShape.lineTo(4.6, -27.5);
  centerShape.lineTo(1.8, -44.2);
  centerShape.lineTo(-1.8, -44.2);
  centerShape.lineTo(-4.6, -27.5);
  centerShape.closePath();
  const cGeo = new THREE.ShapeGeometry(centerShape, 6);
  if (face === "bot") cGeo.rotateX(Math.PI);
  cGeo.translate(0, 0, zFace);
  body.add(mats.pcbTrace, cGeo);

  // Dos pistas laterales de guarda (guard ring) que rodean al electrodo central
  for (const sx of [-1, 1]) {
    addPista(
      body,
      mats.pcbTrace,
      [
        [sx * 7.8, 16.0],
        [sx * 7.8, -28.0],
        [sx * 3.1, -46.0],
      ],
      { z: face === "bot" ? 0 : T, width: 2.3, face }
    );
  }

  // Rayas blancas de la zona húmeda (estética reconocible de la v1.2)
  const line = new THREE.PlaneGeometry(W - 3.4, 0.38);
  if (face === "bot") line.rotateX(Math.PI);
  line.translate(0, 19.2, (face === "bot" ? 0 : T) + dir * 0.038);
  body.add(mats.silkWhite, line);

  // Marco blanco que sigue también el chaflán hasta la punta
  for (const sx of [-1, 1]) {
    addPista(
      body,
      mats.silkWhite,
      [
        [sx * 9.8, 19.2],
        [sx * 9.8, -27.8],
        [sx * 2.2, -46.8],
      ],
      { z: face === "bot" ? 0 : T, width: 0.32, thick: 0.04, face }
    );
  }
  const tipLine = new THREE.PlaneGeometry(4.4, 0.32);
  if (face === "bot") tipLine.rotateX(Math.PI);
  tipLine.translate(0, -46.8, (face === "bot" ? 0 : T) + dir * 0.038);
  body.add(mats.silkWhite, tipLine);
}
addCapacitiveElectrodes("top");
addCapacitiveElectrodes("bot");

// 3. Pistas y vías en la zona de electrónica
addPista(body, mats.pcbTrace, [[-2.0, 42.0], [-2.0, 39.5], [-6.5, 39.5], [-6.5, 34.0]], { z: T, width: 0.45, face: "top" });
addPista(body, mats.pcbTrace, [[0.0, 42.0], [0.0, 37.5], [1.9, 36.2]], { z: T, width: 0.45, face: "top" });
addPista(body, mats.pcbTrace, [[2.0, 42.0], [2.0, 40.0], [7.2, 40.0], [7.2, 31.0]], { z: T, width: 0.35, face: "top" });
addPista(body, mats.pcbTrace, [[-1.9, 29.0], [-1.9, 23.0], [0, 21.0], [0, 16.0]], { z: T, width: 0.45, face: "top" });
addPista(body, mats.pcbTrace, [[6.8, 28.0], [6.8, 22.0], [3.5, 22.0]], { z: T, width: 0.35, face: "top" });

for (const [vx, vy] of [
  [-8.6, 42.0], [8.6, 42.0], [-8.8, 23.5], [8.8, 23.5], [-8.0, 15.0], [8.0, 15.0],
  [-4.2, -30.0], [4.2, -30.0], [0, -41.0],
]) {
  addVia(body, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.38, rHole: 0.16 });
}

// 4. Conector JST-PH 2.0 3P en la parte superior
addJSTPH3(body, { cx: 0, yMouth: 48.5, zTop: T, pitch: 2.0 });

// 5. Componentes SMD en la cara superior
// Temporizador CMOS TL555C (SOIC-8)
addSOIC(body, mats, {
  pins: 8,
  x: 0.0,
  y: 32.5,
  z: T,
  face: "top",
  rotZ: Math.PI / 2,
});

// Regulador LDO SOT-23 (662K) a la izquierda
addTransistorSOT23(body, mats, { x: -7.0, y: 36.2, z: T, face: "top", rotZ: Math.PI / 2 });

// Diodo rectificador SOD-123 a la derecha
addDiodoSOD123(body, { x: 7.0, y: 29.8, z: T, rotZ: Math.PI / 2 });

// Resistencias SMD (0805 / 0603)
const resistencias = [
  [-6.8, 29.0, 0, "0805"],
  [-6.8, 25.6, 0, "0805"],
  [7.0, 35.8, 0, "0805"],
  [4.0, 23.6, Math.PI / 2, "0603"],
  [-3.2, 23.6, Math.PI / 2, "0603"],
];
for (const [rx, ry, rot, sz] of resistencias) {
  addResistorSMD(body, mats, { x: rx, y: ry, z: T, face: "top", rotZ: rot, size: sz });
}

// Condensadores MLCC SMD (0805)
const condensadores = [
  [-7.2, 41.2, Math.PI / 2, "0805"],
  [7.2, 41.2, Math.PI / 2, "0805"],
  [0.2, 23.8, Math.PI / 2, "0805"],
  [6.8, 24.4, 0, "0805"],
  [-4.8, 39.2, 0, "0603"],
];
for (const [cx, cy, rot, sz] of condensadores) {
  addCapacitorSMD(body, mats, { x: cx, y: cy, z: T, face: "top", rotZ: rot, size: sz });
}

// 6. Serigrafía blanca frontal y trasera
addSerigrafia(body, mats.silkWhite, "GND", { x: -7.8, y: 45.6, z: T, height: 1.15, stroke: 0.13 });
addSerigrafia(body, mats.silkWhite, "AOUT", { x: 7.7, y: 45.6, z: T, height: 1.1, stroke: 0.12 });
addSerigrafia(body, mats.silkWhite, "VCC", { x: 0.0, y: 40.3, z: T, height: 1.05, stroke: 0.12 });
addSerigrafia(body, mats.silkWhite, "TL555C", { x: 0.0, y: 27.6, z: T, height: 1.0, stroke: 0.12 });
addMarcoSerigrafia(body, mats.silkWhite, { x: 0.0, y: 32.5, w: 6.8, h: 5.8, z: T, r: 0.35, stroke: 0.11, face: "top" });
addSerigrafia(body, mats.silkWhite, "U1", { x: -4.6, y: 36.0, z: T, height: 0.85, stroke: 0.1 });
addSerigrafia(body, mats.silkWhite, "V1.2", { x: -6.8, y: 21.4, z: T, height: 1.25, stroke: 0.14 });
addSerigrafia(body, mats.silkWhite, "MAX", { x: 7.0, y: 21.2, z: T, height: 1.15, stroke: 0.13 });
addSerigrafia(body, mats.silkWhite, "WARNING LINE", { x: 0.0, y: 17.2, z: T, height: 1.08, stroke: 0.12 });
addSerigrafia(body, mats.silkWhite, "CAPACITIVE SOIL", { x: 0.0, y: -4.0, z: T, height: 1.25, stroke: 0.13, rotZ: Math.PI / 2 });
addSerigrafia(body, mats.silkWhite, "SOIL MOISTURE V1.2", { x: 0.0, y: 28.0, z: 0, height: 1.15, stroke: 0.13, face: "bot" });
addSerigrafia(body, mats.silkWhite, "WARNING LINE", { x: 0.0, y: 17.2, z: 0, height: 1.08, stroke: 0.12, face: "bot" });
addSerigrafia(body, mats.silkWhite, "GND VCC AOUT", { x: 0.0, y: 44.6, z: 0, height: 1.05, stroke: 0.12, face: "bot" });

// Pequeña guía circular de polaridad pin 1 junto al conector
const p1Dot = cilindro(0.32, 0.32, 0.03, "z", 10);
p1Dot.translate(-4.8, 45.6, T + 0.03);
body.add(mats.silkWhite, p1Dot);

// 7. Escena y exportación
const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
for (const [nombre, pos] of [
  ["GND", [-2.0, 48.0, T + 2.25]],
  ["VCC", [0.0, 48.0, T + 2.25]],
  ["AOUT", [2.0, 48.0, T + 2.25]],
]) {
  const n = new THREE.Object3D();
  n.name = `pin_${nombre}`;
  n.position.set(...pos);
  pines.add(n);
}
scene.add(pines);

const sonda = new THREE.Object3D();
sonda.name = "sonda";
sonda.position.set(0, -18.0, T);
scene.add(sonda);

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK humedad-suelo-capacitivo -> modelo.glb");
