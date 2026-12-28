// modelos/componentes/humedad-suelo-resistivo/modelo.mjs
// Sensor resistivo de humedad de suelo (sonda de horquilla YL-69 + placa comparadora LM393).
// Unidades: mm, +Z arriba, puntas de horquilla hacia -Y, salida 4 pines hacia +Y.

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
  addSOIC,
  addResistorSMD,
  addCapacitorSMD,
  addLedSMD,
  addTiraPinesAcodada,
  cajaRedondeada,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const T = 1.6;

const base = crearMaterialesElectronica({
  pcbColor: 0x104c8a,   // Azul clásico FC-28 / YL-69
  traceColor: 0x1e6bb8,
});
base.pcbMask.roughness = 0.48;

const mats = {
  ...base,
  potBlue: new THREE.MeshStandardMaterial({
    name: "potBlue",
    color: 0x1e62b5, // Potenciómetro trimmer azul 3296/3362
    roughness: 0.48,
    metalness: 0.04,
  }),
  ledPwr: new THREE.MeshStandardMaterial({
    name: "led_pwr",
    color: 0xd9382c,
    emissive: 0x450b07,
    emissiveIntensity: 0.35,
    roughness: 0.25,
    metalness: 0.05,
  }),
  ledDo: new THREE.MeshStandardMaterial({
    name: "led_do",
    color: 0x35c452,
    emissive: 0x0b3a14,
    emissiveIntensity: 0.35,
    roughness: 0.25,
    metalness: 0.05,
  }),
};

function addCaja(col, mat, dx, dy, dz, x, y, z) {
  const g = new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// Forma de horquilla (sonda YL-69, 20 x 60 mm) centrada en x = PX, y de -40 a +20
const PX = -12.0;
const P_Y_TOP = 20.0;
const P_Y_BOT = -40.0;
const P_W = 20.0;
const PRONG_W = 6.2;
const GAP_W = 7.6; // separación central entre las dos puntas (2 * 6.2 + 7.6 = 20.0)

function makeForkShape() {
  const hw = P_W / 2;
  const gh = GAP_W / 2;
  const rTop = 1.6;
  const yCrotch = -6.0;
  const yTaper = -30.0;

  const s = new THREE.Shape();
  s.moveTo(-hw + rTop, P_Y_TOP);
  s.lineTo(hw - rTop, P_Y_TOP);
  s.absarc(hw - rTop, P_Y_TOP - rTop, rTop, Math.PI / 2, 0, true);
  // Pata derecha exterior
  s.lineTo(hw, yTaper);
  s.lineTo(gh + PRONG_W * 0.55, P_Y_BOT + 1.0);
  s.lineTo(gh + PRONG_W * 0.32, P_Y_BOT);
  s.lineTo(gh, yTaper);
  // Interior de la horquilla
  s.lineTo(gh, yCrotch - 2.0);
  s.absarc(0, yCrotch - 2.0, gh, 0, Math.PI, false);
  // Pata izquierda interior y punta
  s.lineTo(-gh, yTaper);
  s.lineTo(-(gh + PRONG_W * 0.32), P_Y_BOT);
  s.lineTo(-(gh + PRONG_W * 0.55), P_Y_BOT + 1.0);
  s.lineTo(-hw, yTaper);
  s.lineTo(-hw, P_Y_TOP - rTop);
  s.absarc(-hw + rTop, P_Y_TOP - rTop, rTop, Math.PI, Math.PI / 2, true);
  s.closePath();

  // Agujero de montaje superior Ø3.0 mm
  const hole = new THREE.Path();
  hole.absarc(0, 8.0, 1.5, 0, Math.PI * 2, true);
  s.holes.push(hole);
  return s;
}

const body = crearColector();

// 1. Sonda de horquilla YL-69 (en x = PX)
const maskT = 0.045;
const forkCore = new THREE.ExtrudeGeometry(makeForkShape(), {
  depth: T - 2 * maskT,
  bevelEnabled: false,
  curveSegments: 14,
});
forkCore.translate(PX, 0, maskT);
body.add(mats.pcbEdge, forkCore);

for (const z0 of [0, T - maskT]) {
  const fm = new THREE.ExtrudeGeometry(makeForkShape(), {
    depth: maskT,
    bevelEnabled: false,
    curveSegments: 14,
  });
  fm.translate(PX, 0, z0);
  body.add(mats.pcbMask, fm);
}

// Revestimiento metálico (estaño/níquel) expuesto en ambas caras de cada punta
for (const side of [-1, 1]) {
  const cx = PX + side * (GAP_W / 2 + PRONG_W / 2);
  const sw = PRONG_W - 1.2;
  for (const face of ["top", "bot"]) {
    const zF = face === "bot" ? -0.025 : T + 0.025;
    const strip = new THREE.Shape();
    strip.moveTo(-sw / 2, -2.5);
    strip.lineTo(sw / 2, -2.5);
    strip.lineTo(sw / 2, -29.6);
    strip.lineTo(sw * 0.22, -38.6);
    strip.lineTo(-sw * 0.22, -38.6);
    strip.lineTo(-sw / 2, -29.6);
    strip.closePath();
    const sg = new THREE.ShapeGeometry(strip, 4);
    if (face === "bot") sg.rotateY(Math.PI); // Invierte la normal hacia -Z sin voltear Y
    sg.translate(cx, 0, zF);
    body.add(mats.solderSilver, sg);
  }
  // Pistas de conexión desde el conector de 2 pines hasta la zona metálica
  addPista(body, mats.pcbTrace, [[PX + side * 1.27, 16.0], [PX + side * 5.2, 11.0], [cx, -2.5]], { z: T, width: 0.7, face: "top" });
}

// Aro metalizado alrededor del agujero de la sonda
const forkRing = new THREE.CylinderGeometry(1.44, 1.44, T + 0.04, 14, 1, true);
forkRing.rotateX(Math.PI / 2);
forkRing.index?.array.reverse?.();
forkRing.computeVertexNormals();
forkRing.translate(PX, 8.0, T / 2);
body.add(mats.solderSilver, forkRing);
for (const [zP, face] of [[0 - 0.025, "bot"], [T + 0.025, "top"]]) {
  const pad = new THREE.RingGeometry(1.44, 2.2, 16);
  if (face === "bot") pad.rotateX(Math.PI);
  pad.translate(PX, 8.0, zP);
  body.add(mats.solderSilver, pad);
}

// Tira de 2 pines acodada en la parte superior (+Y) de la sonda
function addHeaderPosY(col, { cx, count, pitch = 2.54, padY, pinTipY, pinZ = T + 1.27, solderBot = true } = {}) {
  const startX = -((count - 1) * pitch) / 2;
  const housingDepth = 2.54;
  const housingBackY = padY + 0.9;
  for (let i = 0; i < count; i++) {
    const px = cx + startX + i * pitch;
    const blk = cajaRedondeada(pitch - 0.08, housingDepth, 2.54, 0.22, 1);
    blk.translate(px, housingBackY + housingDepth / 2, pinZ);
    col.add(mats.darkPlastic, blk);

    const pinW = 0.64;
    addCaja(col, mats.solderSilver, pinW, pinW, pinZ + 0.5, px, padY, (pinZ - 0.5) / 2);
    const hLen = pinTipY - padY - 0.38;
    addCaja(col, mats.solderSilver, pinW, hLen, pinW, px, padY + hLen / 2, pinZ);
    const tip = new THREE.CylinderGeometry(0.14, 0.44, 0.4, 4, 1, false);
    tip.rotateY(Math.PI / 4);
    tip.rotateX(Math.PI / 2);
    const tipNI = tip.toNonIndexed();
    tip.dispose();
    tipNI.computeVertexNormals();
    tipNI.translate(px, pinTipY - 0.2, pinZ);
    col.add(mats.solderSilver, tipNI);

    if (solderBot) {
      addSoldadura(col, mats.solderSilver, { x: px, y: padY, z: 0, rBase: 0.85, rTop: 0.32, height: 0.72, face: "bot", segs: 10 });
    }
  }
}

addHeaderPosY(body, { cx: PX, count: 2, padY: 16.5, pinTipY: 25.5, pinZ: T + 1.27 });

// Serigrafía de la sonda
addSerigrafia(body, mats.silkWhite, "YL-69", { x: PX, y: 2.8, z: T, height: 1.45, stroke: 0.16 });
addSerigrafia(body, mats.silkWhite, "SOIL PROBE", { x: PX, y: 2.8, z: 0, height: 1.1, stroke: 0.12, face: "bot" });
addSerigrafia(body, mats.silkWhite, "+ -", { x: PX, y: 12.6, z: T, height: 1.4, stroke: 0.16 });
for (const [vx, vy] of [[PX - 7.2, 16.0], [PX + 7.2, 16.0], [PX - 7.2, 1.5], [PX + 7.2, 1.5]]) {
  addVia(body, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.34, rHole: 0.15 });
}

// 2. Placa comparadora LM393 (14 x 30 mm) en x = CX, y de -10 a +20
const CX = 12.0;
const C_Y_CENTER = 5.0;
const C_W = 14.0;
const C_H = 30.0;

// Construir la PCB de la placa comparadora trasladada a (CX, C_Y_CENTER)
const compTmp = crearColector();
addPlacaPCB(compTmp, mats, {
  width: C_W,
  height: C_H,
  thick: T,
  zBack: 0,
  cornerR: 0.8,
  holes: [{ x: 0, y: 7.5, r: 1.5, padR: 2.25, plated: true }],
});
const compGrp = compTmp.buildGroup("comp_tmp", [CX, C_Y_CENTER, 0]);
compGrp.traverse((o) => {
  if (o.isMesh) {
    const g = o.geometry.clone();
    g.translate(CX, C_Y_CENTER, 0);
    body.add(o.material, g);
  }
});

// Componentes en la placa comparadora
// Chip LM393 SOIC-8
addSOIC(body, mats, { pins: 8, x: CX, y: 2.8, z: T, face: "top", rotZ: Math.PI / 2 });

// Potenciómetro trimmer azul (tipo 3362/3296 cuadrado de ajuste superior)
const pot = cajaRedondeada(6.8, 6.8, 4.8, 0.28, 1);
pot.translate(CX, -4.6, T + 2.4);
body.add(mats.potBlue, pot);
// Dial y ranura en cruz metálica
const dial = cilindro(2.05, 2.05, 0.35, "z", 18);
dial.translate(CX, -4.6, T + 4.9);
body.add(mats.silkWhite, dial);
addCaja(body, mats.cavityDark, 2.6, 0.55, 0.25, CX, -4.6, T + 5.08);
addCaja(body, mats.cavityDark, 0.55, 2.6, 0.25, CX, -4.6, T + 5.08);

// 2 LED SMD (encendido rojo, disparo DO verde)
addLedSMD(body, mats, { x: CX - 3.6, y: 12.2, z: T, face: "top", size: "0805", matLens: mats.ledPwr });
addLedSMD(body, mats, { x: CX + 3.6, y: 12.2, z: T, face: "top", size: "0805", matLens: mats.ledDo });

// Resistencias y condensadores SMD alrededor del LM393
for (const [rx, ry, rot] of [
  [CX - 4.4, 6.2, Math.PI / 2],
  [CX - 4.4, 2.5, Math.PI / 2],
  [CX + 4.4, 6.2, Math.PI / 2],
  [CX + 4.4, 2.5, Math.PI / 2],
  [CX - 3.6, 9.2, 0],
  [CX + 3.6, 9.2, 0],
]) {
  addResistorSMD(body, mats, { x: rx, y: ry, z: T, face: "top", rotZ: rot, size: "0603" });
}
addCapacitorSMD(body, mats, { x: CX - 4.6, y: -1.4, z: T, face: "top", rotZ: Math.PI / 2, size: "0805" });
addCapacitorSMD(body, mats, { x: CX + 4.6, y: -1.4, z: T, face: "top", rotZ: Math.PI / 2, size: "0805" });

// Vías y pistas en la placa comparadora
addPista(body, mats.pcbTrace, [[CX - 3.81, 18.0], [CX - 3.81, 14.5], [CX - 3.6, 12.2]], { z: T, width: 0.35, face: "top" });
addPista(body, mats.pcbTrace, [[CX + 3.81, 18.0], [CX + 3.81, 10.0], [CX + 2.2, 5.2]], { z: T, width: 0.3, face: "top" });
for (const [vx, vy] of [[CX - 5.4, 13.8], [CX + 5.4, 13.8], [CX - 5.0, -7.8], [CX + 5.0, -7.8]]) {
  addVia(body, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.32, rHole: 0.14 });
}

// Cabecera de 4 pines acodada hacia +Y (VCC, GND, DO, AO)
addHeaderPosY(body, { cx: CX, count: 4, padY: 18.0, pinTipY: 28.0, pinZ: T + 1.27 });

// Cabecera de 2 pines acodada hacia -Y (entrada de la sonda)
addTiraPinesAcodada(body, mats, {
  count: 2,
  pitch: 2.54,
  x: CX,
  padY: -8.6,
  zBoardBack: 0,
  zBoardFront: T,
  pinCenterZ: T + 1.27,
  pinTipY: -16.0,
  housingBackY: -12.14,
  housingDepth: 2.54,
  housingH: 2.54,
  solderFront: false,
});
for (const sx of [-1.27, 1.27]) {
  addSoldadura(body, mats.solderSilver, { x: CX + sx, y: -8.6, z: 0, rBase: 0.85, rTop: 0.32, height: 0.72, face: "bot", segs: 10 });
}

// Serigrafía de la placa comparadora
addSerigrafia(body, mats.silkWhite, "VCC GND DO AO", { x: CX, y: 15.8, z: T, height: 0.82, stroke: 0.1 });
addSerigrafia(body, mats.silkWhite, "PWR", { x: CX - 3.6, y: 10.6, z: T, height: 0.72, stroke: 0.09 });
addSerigrafia(body, mats.silkWhite, "DO", { x: CX + 3.6, y: 10.6, z: T, height: 0.72, stroke: 0.09 });
addSerigrafia(body, mats.silkWhite, "LM393", { x: CX, y: 7.4, z: T, height: 0.88, stroke: 0.11 });
addSerigrafia(body, mats.silkWhite, "FC-28", { x: CX, y: -1.5, z: 0, height: 1.2, stroke: 0.13, face: "bot" });
addSerigrafia(body, mats.silkWhite, "SOIL SENSOR", { x: CX, y: 5.5, z: 0, height: 0.95, stroke: 0.11, face: "bot" });

// Escena
const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
for (const [nombre, px] of [
  ["VCC", CX - 3.81],
  ["GND", CX - 1.27],
  ["DO", CX + 1.27],
  ["AO", CX + 3.81],
]) {
  const n = new THREE.Object3D();
  n.name = `pin_${nombre}`;
  n.position.set(px, 28.0, T + 1.27);
  pines.add(n);
}
scene.add(pines);

for (const [name, pos] of [
  ["tornillo_1", [PX, 8.0, T]],
  ["tornillo_2", [CX, 12.5, T]],
]) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...pos);
  scene.add(m);
}

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK humedad-suelo-resistivo -> modelo.glb");
