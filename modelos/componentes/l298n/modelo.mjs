// componentes/l298n/modelo.mjs
// Módulo controlador de dos motores con L298N y disipador de aletas.
// Unidades: mm, +Z arriba, origen en el centro de la placa (cara inferior z = 0).

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPlacaPCB,
  addPista,
  addSoldadura,
  addSerigrafia,
  addResistorSMD,
  addCapacitorSMD,
  addLedSMD,
  addSOT223,
  cilindro,
  cajaRedondeada,
  revolucionZ,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

// ----------------------------------------------------------------------------
// Cotas (según ficha.json)
// ----------------------------------------------------------------------------
const PCB_W = 43.5; // x de -21.75 a +21.75
const PCB_H = 43.2; // y de -21.60 a +21.60
const PCB_T = 1.6;
const Z_BACK = 0.0;
const Z_TOP = PCB_T; // 1.6

const HOLES = [
  { x: -18.5, y: -18.5, r: 1.6, padR: 2.8, plated: true },
  { x: 18.5, y: -18.5, r: 1.6, padR: 2.8, plated: true },
  { x: -18.5, y: 18.5, r: 1.6, padR: 2.8, plated: true },
  { x: 18.5, y: 18.5, r: 1.6, padR: 2.8, plated: true },
];

const BORNA_PASO = 5.0;
const BORNA_ALTO = 10.0; // z de 1.6 a 11.6

// ----------------------------------------------------------------------------
// Materiales (<= 20 mallas totales incluyendo los 3 nodos de puente)
// ----------------------------------------------------------------------------
const mats = crearMaterialesElectronica({ pcbColor: 0x9b181c, traceColor: 0xc2282d });
mats.terminalBlue = new THREE.MeshStandardMaterial({
  name: "terminalBlue",
  color: 0x1261a8,
  roughness: 0.42,
  metalness: 0.05,
});
mats.heatsinkBlack = new THREE.MeshStandardMaterial({
  name: "heatsinkBlack",
  color: 0x1b1e23,
  roughness: 0.46,
  metalness: 0.72,
});
mats.led_encendido = new THREE.MeshStandardMaterial({
  name: "led_encendido",
  color: 0xee2e2e,
  emissive: 0x220404,
  roughness: 0.25,
  metalness: 0.08,
});
mats.jumperBlack = new THREE.MeshStandardMaterial({
  name: "jumperBlack",
  color: 0x16191e,
  roughness: 0.58,
  metalness: 0.05,
});

function addCaja(col, mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// ----------------------------------------------------------------------------
// Borna azul de tornillo (2 o 3 polos) con bocas huecas y tornillos reales
// orientation: "negY" (mira a -Y), "negX" (mira a -X), "posX" (mira a +X)
// ----------------------------------------------------------------------------
function addBorna(col, { count = 2, cx = 0, cy = 0, orientation = "negY" }) {
  const len = count * BORNA_PASO;
  const depth = 7.6;
  const h = BORNA_ALTO; // z de 1.6 a 11.6
  const grpRot =
    orientation === "negY" ? 0 : orientation === "negX" ? -Math.PI / 2 : Math.PI / 2;

  const place = (g) => {
    if (grpRot) g.rotateZ(grpRot);
    g.translate(cx, cy, Z_TOP);
    return g;
  };

  // Cuerpo trasero y paredes de la borna azul dejando huecas las bocas frontales
  // En local: boca mira a -Y (y = -depth/2), largo en X
  const bodyCore = cajaRedondeada(len, depth - 2.0, h, 0.25, 1);
  bodyCore.translate(0, 1.0, h / 2);
  col.add(mats.terminalBlue, place(bodyCore));

  // Techo y piso frontales alrededor de cada boca
  const lipBot = new THREE.BoxGeometry(len, 2.2, 1.5);
  lipBot.translate(0, -depth / 2 + 1.1, 0.75);
  col.add(mats.terminalBlue, place(lipBot));

  const lipTop = new THREE.BoxGeometry(len, 2.2, 2.6);
  lipTop.translate(0, -depth / 2 + 1.1, h - 1.3);
  col.add(mats.terminalBlue, place(lipTop));

  // Tabiques laterales entre bocas
  for (let i = 0; i <= count; i++) {
    const px = -len / 2 + i * BORNA_PASO;
    const wallW = i === 0 || i === count ? 0.65 : 0.9;
    const wx = i === 0 ? px + wallW / 2 : i === count ? px - wallW / 2 : px;
    const div = new THREE.BoxGeometry(wallW, 2.2, h - 4.1);
    div.translate(wx, -depth / 2 + 1.1, 1.5 + (h - 4.1) / 2);
    col.add(mats.terminalBlue, place(div));
  }

  // Cada polo: boca oscura, jaula metálica interna, tornillo superior y pata soldada debajo
  for (let i = 0; i < count; i++) {
    const px = -((count - 1) * BORNA_PASO) / 2 + i * BORNA_PASO;

    // Fondo oscuro de la boca (profundidad real)
    const back = new THREE.BoxGeometry(3.4, 0.5, 4.6);
    back.translate(px, -depth / 2 + 2.2, 3.8);
    col.add(mats.cavityDark, place(back));

    // Jaula/contacto metálico en la boca (alcanza la coordenada exacta del pin: -depth/2, z=3.0)
    const clamp = new THREE.BoxGeometry(3.0, 2.0, 0.9);
    clamp.translate(px, -depth / 2 + 1.1, 3.0);
    col.add(mats.solderSilver, place(clamp));
    const pinBar = new THREE.BoxGeometry(0.18, 1.4, 0.18);
    pinBar.translate(px, -depth / 2 + 0.7, 3.0);
    col.add(mats.solderSilver, place(pinBar));

    // Aro oscuro del pozo superior (no tapa la cabeza del tornillo!)
    const recessRing = new THREE.RingGeometry(1.48, 1.92, 16);
    recessRing.translate(px, 0.2, h + 0.02);
    col.add(mats.cavityDark, place(recessRing));

    // Cabeza ranurada del tornillo metálico claramente visible en la parte superior
    const screw = cilindro(1.42, 1.42, 0.65, "z", 16);
    screw.translate(px, 0.2, h - 0.3);
    col.add(mats.solderSilver, place(screw));

    const slot = new THREE.BoxGeometry(2.35, 0.42, 0.12);
    slot.translate(px, 0.2, h + 0.04);
    col.add(mats.cavityDark, place(slot));

    // Pata soldada atravesando la PCB
    const leg = new THREE.BoxGeometry(1.0, 0.6, 2.6);
    leg.translate(px, 0.0, -0.5);
    col.add(mats.solderSilver, place(leg));

    // Menisco de soldadura en la cara inferior
    const worldPt = new THREE.Vector3(px, 0, 0);
    if (grpRot) worldPt.applyAxisAngle(new THREE.Vector3(0, 0, 1), grpRot);
    addSoldadura(col, mats.solderSilver, {
      x: cx + worldPt.x,
      y: cy + worldPt.y,
      z: Z_BACK,
      rBase: 1.05,
      rTop: 0.45,
      height: 0.85,
      face: "bot",
      segs: 12,
    });
  }
}

// Condensador electrolítico vertical (tipo radial de aluminio)
function addCapElectrolitico(col, { x, y, r = 3.2, h = 7.2 }) {
  const sleeve = revolucionZ(
    [
      [0.01, Z_TOP],
      [r - 0.3, Z_TOP],
      [r, Z_TOP + 0.3],
      [r, Z_TOP + h - 0.4],
      [r - 0.35, Z_TOP + h],
      [r - 0.8, Z_TOP + h],
      [r - 0.8, Z_TOP + h - 0.15],
    ],
    20
  );
  sleeve.translate(x, y, 0);
  col.add(mats.darkPlastic, sleeve);

  // Tapa superior de aluminio brillante
  const capTop = cilindro(r - 0.78, r - 0.78, 0.2, "z", 20);
  capTop.translate(x, y, Z_TOP + h - 0.16);
  col.add(mats.solderSilver, capTop);

  // Patas bajo la PCB
  for (const dx of [-1.25, 1.25]) {
    const leg = cilindro(0.28, 0.28, 1.2, "z", 8);
    leg.translate(x + dx, y, Z_BACK - 0.4);
    col.add(mats.solderSilver, leg);
    addSoldadura(col, mats.solderSilver, { x: x + dx, y, z: Z_BACK, rBase: 0.7, rTop: 0.3, height: 0.65, face: "bot", segs: 10 });
  }
}

// Diodo SMD tipo SMA/SS34 (cuerpo negro + banda plateada de cátodo)
function addDiodoSMD(col, { x, y, rotZ = 0 }) {
  const put = (mat, g) => {
    if (rotZ) g.rotateZ(rotZ);
    g.translate(x, y, Z_TOP);
    col.add(mat, g);
  };
  const body = cajaRedondeada(4.2, 2.4, 1.75, 0.18, 1);
  body.translate(0, 0, 0.95);
  put(mats.icBlack, body);

  // Banda plateada de cátodo en +X
  const band = new THREE.BoxGeometry(0.65, 2.44, 0.08);
  band.translate(1.25, 0, 1.84);
  put(mats.solderSilver, band);

  // Terminaciones laterales
  for (const sx of [-1, 1]) {
    const pad = new THREE.BoxGeometry(1.15, 1.55, 0.22);
    pad.translate(sx * 2.25, 0, 0.12);
    put(mats.solderSilver, pad);
  }
}

// ----------------------------------------------------------------------------
// 1. Nodo fijo: body
// ----------------------------------------------------------------------------
const colBody = crearColector();

// PCB roja con 4 taladros metalizados en las esquinas
addPlacaPCB(colBody, mats, {
  width: PCB_W,
  height: PCB_H,
  thick: PCB_T,
  zBack: Z_BACK,
  cornerR: 1.5,
  holes: HOLES,
});

// Algunas pistas rojas visibles en la cara superior e inferior (para textura realista de PCB)
for (const [pts, face] of [
  [[[-14, -16], [-14, -11], [-8, -6]], "top"],
  [[[-9, -16], [-9, -11], [-4, -8]], "top"],
  [[[-17, 2.5], [-12, 2.5], [-8, 5]], "top"],
  [[[-17, -2.5], [-12, -2.5], [-7, 2]], "top"],
  [[[17, 2.5], [12, 2.5], [8, 5]], "top"],
  [[[17, -2.5], [12, -2.5], [7, 2]], "top"],
  [[[2.5, -16], [2.5, -6], [-2, 2]], "bot"],
  [[[5.04, -16], [5.04, -4], [0, 3]], "bot"],
  [[[7.58, -16], [7.58, -3], [2, 3]], "bot"],
  [[[10.12, -16], [10.12, -4], [4, 3]], "bot"],
  [[[12.66, -16], [12.66, -5], [6, 3]], "bot"],
  [[[15.2, -16], [15.2, -6], [8, 3]], "bot"],
]) {
  addPista(colBody, mats.pcbTrace, pts, { z: face === "top" ? Z_TOP : Z_BACK, width: 0.55, face });
}

// Disipador negro de aletas en +Y (23 × 16 × 25 mm, y de 4.4 a 20.4, z de 1.6 a 26.6)
const HS_W = 23.0;
const HS_D = 16.0;
const HS_H = 25.0;
const HS_Y_FRONT = 4.4;
const HS_Z0 = Z_TOP;
// Placa base frontal donde se atornilla el L298N
addCaja(colBody, mats.heatsinkBlack, HS_W, 3.6, HS_H, 0, HS_Y_FRONT + 1.8, HS_Z0 + HS_H / 2, 0.25, 1);
// 7 aletas verticales hacia +Y
const FIN_COUNT = 7;
const FIN_T = 1.6;
const FIN_SPAN = HS_W - FIN_T;
for (let i = 0; i < FIN_COUNT; i++) {
  const fx = -FIN_SPAN / 2 + (i * FIN_SPAN) / (FIN_COUNT - 1);
  addCaja(colBody, mats.heatsinkBlack, FIN_T, HS_D - 3.2, HS_H, fx, HS_Y_FRONT + 3.4 + (HS_D - 3.2) / 2, HS_Z0 + HS_H / 2, 0.15, 1);
}

// Integrado vertical L298N (Multiwatt-15) montado en la cara frontal (-Y) del disipador
const IC_W = 20.0;
const IC_T = 4.8;
const IC_H = 11.4;
const IC_Y = HS_Y_FRONT - IC_T / 2; // toca la cara frontal del disipador
const IC_Z_BOT = Z_TOP + 5.2;
// Cuerpo epoxi negro del L298N
addCaja(colBody, mats.icBlack, IC_W, IC_T, IC_H, 0, IC_Y, IC_Z_BOT + IC_H / 2, 0.3, 1);
// Aleta metálica superior del L298N con tornillo M3 hacia el disipador
addCaja(colBody, mats.solderSilver, 18.8, 1.3, 6.4, 0, HS_Y_FRONT - 0.65, IC_Z_BOT + IC_H + 2.8, 0.15, 1);
const hsScrew = cilindro(2.2, 2.2, 1.5, "y", 14);
hsScrew.translate(0, HS_Y_FRONT - 1.9, IC_Z_BOT + IC_H + 3.3);
colBody.add(mats.solderSilver, hsScrew);
const hsScrewSlot = new THREE.BoxGeometry(2.8, 0.35, 0.5);
hsScrewSlot.translate(0, HS_Y_FRONT - 2.6, IC_Z_BOT + IC_H + 3.3);
colBody.add(mats.cavityDark, hsScrewSlot);

// Serigrafía "L298N" en la cara frontal (-Y) del integrado (mirando a -Y)
const icText = crearColector();
addSerigrafia(icText, mats.silkWhite, "L298N", {
  x: 0,
  y: 0,
  z: 0,
  height: 2.3,
  stroke: 0.28,
  face: "top",
});
const icTextGrp = icText.buildGroup("tmp_ic");
icTextGrp.traverse((o) => {
  if (!o.isMesh) return;
  const g = o.geometry.clone();
  g.rotateX(Math.PI / 2); // plano XY -> XZ mirando a -Y
  g.translate(0, IC_Y - IC_T / 2 - 0.04, IC_Z_BOT + IC_H * 0.54);
  colBody.add(mats.silkWhite, g);
});

// 15 patas escalonadas del L298N (alternando fila delantera y trasera)
for (let i = 0; i < 15; i++) {
  const lx = -((14 * 1.27) / 2) + i * 1.27;
  const rowY = i % 2 === 0 ? IC_Y - 1.15 : IC_Y + 0.95;
  const leg = new THREE.BoxGeometry(0.68, 0.34, IC_Z_BOT - Z_BACK + 1.4);
  leg.translate(lx, rowY, (IC_Z_BOT + Z_BACK - 1.4) / 2 + 0.4);
  colBody.add(mats.solderSilver, leg);
  addSoldadura(colBody, mats.solderSilver, { x: lx, y: rowY, z: Z_BACK, rBase: 0.62, rTop: 0.28, height: 0.55, face: "bot", segs: 8 });
}

// Tres bornas azules de tornillo (centradas exactamente en sus pines!)
// 12V (-14), GND (-9), 5V (-4) en y = -20 (boca mira a -Y)
addBorna(colBody, { count: 3, cx: -9.0, cy: -16.2, orientation: "negY" });
// OUT1 (-20, 2.5), OUT2 (-20, -2.5) en x = -20 (boca mira a -X)
addBorna(colBody, { count: 2, cx: -16.2, cy: 0.0, orientation: "negX" });
// OUT3 (20, -2.5), OUT4 (20, 2.5) en x = 20 (boca mira a +X)
addBorna(colBody, { count: 2, cx: 16.2, cy: 0.0, orientation: "posX" });

// Dos condensadores electrolíticos grandes (Ø8.4 mm, h=10.5 mm) entre el chip y las bornas
addCapElectrolitico(colBody, { x: -10.4, y: -6.4, r: 4.2, h: 10.5 });
addCapElectrolitico(colBody, { x: -0.6, y: -6.4, r: 4.2, h: 10.5 });

// Regulador de tensión 5V (SOT-223 / 78M05)
addSOT223(colBody, mats, { x: 8.6, y: -6.8, z: Z_TOP, face: "top", rotZ: 0, h: 1.6 });

// Ocho diodos de rueda libre: cuatro a cada lado del chip/disipador L298N
for (let i = 0; i < 4; i++) {
  const dy = 6.6 + i * 2.8;
  addDiodoSMD(colBody, { x: -15.4, y: dy, rotZ: 0 });
}
for (let i = 0; i < 4; i++) {
  const dy = 6.6 + i * 2.8;
  addDiodoSMD(colBody, { x: 15.4, y: dy, rotZ: 0 });
}

// Resistencias y condensadores SMD auxiliares + LED de encendido (led_encendido)
addResistorSMD(colBody, mats, { x: 15.2, y: -7.2, z: Z_TOP, face: "top", size: "0805" });
addResistorSMD(colBody, mats, { x: 15.2, y: -9.4, z: Z_TOP, face: "top", size: "0805" });
addCapacitorSMD(colBody, mats, { x: 13.0, y: -7.2, z: Z_TOP, face: "top", size: "0805" });
addCapacitorSMD(colBody, mats, { x: 13.0, y: -9.4, z: Z_TOP, face: "top", size: "0805" });
addLedSMD(colBody, mats, { x: 18.2, y: -12.6, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_encendido });

// Tira de pines de control en -Y (ENA, IN1, IN2, IN3, IN4, ENB) apuntando a +Z hasta z = 10.0
const CTRL_PINS = [
  ["ENA", 2.5],
  ["IN1", 5.04],
  ["IN2", 7.58],
  ["IN3", 10.12],
  ["IN4", 12.66],
  ["ENB", 15.2],
];
const PIN_Y = -19.0;
const PIN_TIP_Z = 10.0;
const HOUSING_H = 2.5;
const PIN_W = 0.64;

for (const [, px] of CTRL_PINS) {
  // Base plástica negra
  const blk = cajaRedondeada(2.44, 2.44, HOUSING_H, 0.2, 1);
  blk.translate(px, PIN_Y, Z_TOP + HOUSING_H / 2);
  colBody.add(mats.darkPlastic, blk);
  // Pin metálico recto hasta z = 10.0 exacto
  const shaft = new THREE.BoxGeometry(PIN_W, PIN_W, PIN_TIP_Z - (Z_BACK - 0.6));
  shaft.translate(px, PIN_Y, (PIN_TIP_Z + Z_BACK - 0.6) / 2);
  colBody.add(mats.solderSilver, shaft);
  // Soldadura trasera
  addSoldadura(colBody, mats.solderSilver, { x: px, y: PIN_Y, z: Z_BACK, rBase: 0.85, rTop: 0.34, height: 0.72, face: "bot", segs: 10 });
}

// Pines compañeros traseros (para los puentes ENA y ENB) en y = -16.46
for (const px of [2.5, 15.2]) {
  const py = PIN_Y + 2.54;
  const blk = cajaRedondeada(2.44, 2.44, HOUSING_H, 0.2, 1);
  blk.translate(px, py, Z_TOP + HOUSING_H / 2);
  colBody.add(mats.darkPlastic, blk);
  const shaft = new THREE.BoxGeometry(PIN_W, PIN_W, 8.8 - (Z_BACK - 0.6));
  shaft.translate(px, py, (8.8 + Z_BACK - 0.6) / 2);
  colBody.add(mats.solderSilver, shaft);
  addSoldadura(colBody, mats.solderSilver, { x: px, y: py, z: Z_BACK, rBase: 0.85, rTop: 0.34, height: 0.72, face: "bot", segs: 10 });
}

// Par de pines del puente de 5V (junto al regulador)
const P5V_X = -1.2;
const P5V_Y0 = -11.4;
for (const py of [P5V_Y0, P5V_Y0 + 2.54]) {
  const blk = cajaRedondeada(2.44, 2.44, HOUSING_H, 0.2, 1);
  blk.translate(P5V_X, py, Z_TOP + HOUSING_H / 2);
  colBody.add(mats.darkPlastic, blk);
  const shaft = new THREE.BoxGeometry(PIN_W, PIN_W, 8.8 - (Z_BACK - 0.6));
  shaft.translate(P5V_X, py, (8.8 + Z_BACK - 0.6) / 2);
  colBody.add(mats.solderSilver, shaft);
  addSoldadura(colBody, mats.solderSilver, { x: P5V_X, y: py, z: Z_BACK, rBase: 0.85, rTop: 0.34, height: 0.72, face: "bot", segs: 10 });
}

// Serigrafía funcional legible junto a cada pin y borna
const silk = (txt, x, y, opts = {}) =>
  addSerigrafia(colBody, mats.silkWhite, txt, {
    x,
    y,
    z: Z_TOP,
    height: opts.h ?? 1.4,
    stroke: opts.stroke ?? 0.17,
    rotZ: opts.rotZ ?? 0,
    face: "top",
    align: opts.align ?? "center",
  });

// Bornas de alimentación (claramente visibles entre la borna azul y el regulador)
silk("12V", -13.0, -11.8, { h: 0.9, stroke: 0.12 });
silk("GND", -9.0, -11.8, { h: 0.9, stroke: 0.12 });
silk("5V", -4.8, -11.8, { h: 0.9, stroke: 0.12 });

// Bornas de motor (centradas en el canal rojo libre entre la borna azul y el L298N, sin quedar tapadas por el disipador ni el condensador)
silk("OUT1", -11.3, 2.05, { h: 0.64, stroke: 0.085, rotZ: Math.PI / 2 });
silk("OUT2", -11.3, -1.45, { h: 0.64, stroke: 0.085, rotZ: Math.PI / 2 });
silk("OUT3", 11.3, -1.45, { h: 0.64, stroke: 0.085, rotZ: -Math.PI / 2 });
silk("OUT4", 11.3, 2.05, { h: 0.64, stroke: 0.085, rotZ: -Math.PI / 2 });

// Pines de control (legibles de frente entre los pines y los SMD)
silk("ENA", 2.5, -13.2, { h: 0.95, stroke: 0.13, rotZ: Math.PI / 2 });
silk("IN1", 5.04, -14.2, { h: 0.95, stroke: 0.13, rotZ: Math.PI / 2 });
silk("IN2", 7.58, -14.2, { h: 0.95, stroke: 0.13, rotZ: Math.PI / 2 });
silk("IN3", 10.12, -14.2, { h: 0.95, stroke: 0.13, rotZ: Math.PI / 2 });
silk("IN4", 12.66, -14.2, { h: 0.95, stroke: 0.13, rotZ: Math.PI / 2 });
silk("ENB", 15.2, -13.2, { h: 0.95, stroke: 0.13, rotZ: Math.PI / 2 });

// ----------------------------------------------------------------------------
// 2. Tres nodos de puente desmontables (puente_5v, puente_ena, puente_enb)
// ----------------------------------------------------------------------------
function buildJumper(name, x, yMid, zBot = Z_TOP + HOUSING_H + 0.15) {
  const col = crearColector();
  const cap = cajaRedondeada(2.4, 4.95, 5.4, 0.25, 1);
  cap.translate(x, yMid, zBot + 2.7);
  col.add(mats.jumperBlack, cap);
  return col.buildGroup(name);
}

const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));
scene.add(buildJumper("puente_5v", P5V_X, P5V_Y0 + 1.27));
scene.add(buildJumper("puente_ena", 2.5, PIN_Y + 1.27));
scene.add(buildJumper("puente_enb", 15.2, PIN_Y + 1.27));

// Pines vacíos exactos según ficha.json
const pines = {
  "12V": [-14, -20, 4.6],
  GND: [-9, -20, 4.6],
  "5V": [-4, -20, 4.6],
  OUT1: [-20, 2.5, 4.6],
  OUT2: [-20, -2.5, 4.6],
  OUT3: [20, -2.5, 4.6],
  OUT4: [20, 2.5, 4.6],
  ENA: [2.5, -19, 10],
  IN1: [5.04, -19, 10],
  IN2: [7.58, -19, 10],
  IN3: [10.12, -19, 10],
  IN4: [12.66, -19, 10],
  ENB: [15.2, -19, 10],
};
for (const [name, pos] of Object.entries(pines)) {
  const n = new THREE.Object3D();
  n.name = "pin_" + name;
  n.position.set(...pos);
  scene.add(n);
}

// Marcas vacías (4 agujeros de montaje)
for (let i = 0; i < HOLES.length; i++) {
  const m = new THREE.Object3D();
  m.name = "tornillo_" + (i + 1);
  m.position.set(HOLES[i].x, HOLES[i].y, Z_TOP);
  scene.add(m);
}

const outPath = join(dir, "modelo.glb");
const bytes = await exportarGLB(scene, outPath);
console.log(`l298n: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
