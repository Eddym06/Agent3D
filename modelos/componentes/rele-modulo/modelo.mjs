// Módulo de relé de 1 canal de 5 V con borna de 3 tornillos, optoacoplador y LED.
// Uso: node modelos/componentes/rele-modulo/modelo.mjs

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPlacaPCB,
  addPista,
  addSerigrafia,
  addSoldadura,
  addResistorSMD,
  cajaRedondeada,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const outDir = dirname(fileURLToPath(import.meta.url));
const outPath = join(outDir, "modelo.glb");

// Exactamente 12 materiales = 12 mallas
const base = crearMaterialesElectronica({
  pcbColor: 0x114980,
  traceColor: 0x1e6ab0,
});
const mats = {
  pcbMask: base.pcbMask,
  pcbTrace: base.pcbTrace,
  pcbEdge: base.pcbEdge,
  silkWhite: base.silkWhite,
  solderSilver: base.solderSilver,
  icBlack: base.icBlack,
  darkPlastic: base.darkPlastic,
  relayBlue: new THREE.MeshStandardMaterial({
    name: "relayBlue",
    color: 0x1c7ed6,
    roughness: 0.36,
    metalness: 0.04,
  }),
  terminalGreen: new THREE.MeshStandardMaterial({
    name: "terminalGreen",
    color: 0x1b8749,
    roughness: 0.44,
    metalness: 0.03,
  }),
  brassScrew: new THREE.MeshStandardMaterial({
    name: "brassScrew",
    color: 0xc8a14c,
    roughness: 0.28,
    metalness: 0.88,
  }),
  led_pwr: new THREE.MeshStandardMaterial({
    name: "led_pwr",
    color: 0x26c24b,
    emissive: 0x020f04,
    emissiveIntensity: 1.0,
    roughness: 0.25,
    metalness: 0.05,
  }),
  led_on: new THREE.MeshStandardMaterial({
    name: "led_on",
    color: 0xe0322e,
    emissive: 0x0d0202,
    emissiveIntensity: 1.0,
    roughness: 0.25,
    metalness: 0.05,
  }),
};

const W = 50.0;
const H = 26.0;
const T = 1.6;
const zTop = T;
const col = crearColector();

// 1. Placa PCB azul 50 x 26 x 1.6 mm con 4 taladros Ø3.0 mm
const holes = [
  { x: -22.0, y: -10.0, r: 1.5 },
  { x: 22.0, y: -10.0, r: 1.5 },
  { x: 22.0, y: 10.0, r: 1.5 },
  { x: -22.0, y: 10.0, r: 1.5 },
];
addPlacaPCB(col, mats, {
  width: W,
  height: H,
  thick: T,
  zBack: 0,
  cornerR: 1.4,
  holes,
});

// Helper local para vías usando darkPlastic como núcleo oscuro
function addViaLocal(x, y, rOuter = 0.36, rHole = 0.16) {
  for (const [zBase, face] of [
    [0, "bot"],
    [zTop, "top"],
  ]) {
    const dir = face === "bot" ? -1 : 1;
    const ring = new THREE.RingGeometry(rHole, rOuter, 10);
    if (face === "bot") ring.rotateX(Math.PI);
    ring.translate(x, y, zBase + dir * 0.026);
    col.add(mats.solderSilver, ring);

    const core = new THREE.CircleGeometry(rHole * 1.02, 10);
    if (face === "bot") core.rotateX(Math.PI);
    core.translate(x, y, zBase + dir * 0.024);
    col.add(mats.darkPlastic, core);
  }
}

// 2. Relé azul de 5 V (19.0 x 15.2 x 15.0 mm) centrado en x = -2.8, y = 0
const rx = -2.8;
const ry = 0.0;
const rw = 19.0;
const rd = 15.2;
const rh = 15.0;

const relayBody = cajaRedondeada(rw, rd, rh, 0.35, 2);
relayBody.translate(rx, ry, zTop + rh / 2);
col.add(mats.relayBlue, relayBody);

// Pequeño faldón/junta inferior del relé
const relaySkirt = cajaRedondeada(rw + 0.25, rd + 0.25, 1.2, 0.18, 1);
relaySkirt.translate(rx, ry, zTop + 0.6);
col.add(mats.relayBlue, relaySkirt);

// Línea de junta oscura sutil en la base del relé
const relaySeam = new THREE.BoxGeometry(rw + 0.08, rd + 0.08, 0.16);
relaySeam.translate(rx, ry, zTop + 1.3);
col.add(mats.darkPlastic, relaySeam);

// Serigrafía técnica funcional en la parte superior del relé (sin marca comercial)
addSerigrafia(col, mats.silkWhite, "5VDC", {
  x: rx,
  y: 3.4,
  z: zTop + rh,
  height: 1.9,
  align: "center",
});
addSerigrafia(col, mats.silkWhite, "10A 250VAC", {
  x: rx,
  y: 0.2,
  z: zTop + rh,
  height: 1.4,
  align: "center",
});
addSerigrafia(col, mats.silkWhite, "10A 30VDC", {
  x: rx,
  y: -2.4,
  z: zTop + rh,
  height: 1.4,
  align: "center",
});
addSerigrafia(col, mats.silkWhite, "SPDT", {
  x: rx,
  y: -4.9,
  z: zTop + rh,
  height: 1.15,
  align: "center",
});

// 5 pines pasantes del relé en el dorso (soldaduras cóncavas)
for (const [px, py] of [
  [rx + 7.2, -6.0],
  [rx + 7.2, 6.0],
  [rx + 7.2, 0.0],
  [rx - 6.8, -6.0],
  [rx - 6.8, 6.0],
]) {
  addSoldadura(col, mats.solderSilver, {
    x: px,
    y: py,
    z: 0,
    face: "bot",
    rBase: 1.15,
    height: 1.25,
  });
}

// 3. Borna verde de 3 tornillos paso 5.08 mm en -X (NO, COM, NC)
const bx = -19.2;
const bw = 7.4;
const bl = 15.8;
const bh = 10.2;

const termBlock = cajaRedondeada(bw, bl, bh, 0.28, 1);
termBlock.translate(bx, 0, zTop + bh / 2);
col.add(mats.terminalGreen, termBlock);

// Reborde/aleta de refuerzo frontal en la parte superior
const termRim = cajaRedondeada(bw - 1.6, bl, 1.0, 0.16, 1);
termRim.translate(bx + 0.8, 0, zTop + bh - 0.2);
col.add(mats.terminalGreen, termRim);

// Dos ranuras verticales oscuras separando visualmente los 3 polos de la borna
for (const sy of [-2.54, 2.54]) {
  const sepTop = new THREE.BoxGeometry(bw + 0.08, 0.18, 0.22);
  sepTop.translate(bx, sy, zTop + bh + 0.1);
  col.add(mats.darkPlastic, sepTop);
  const sepFront = new THREE.BoxGeometry(0.18, 0.18, bh - 0.8);
  sepFront.translate(bx - bw / 2 - 0.02, sy, zTop + bh / 2);
  col.add(mats.darkPlastic, sepFront);
}

const termPins = [
  { name: "NO", y: 5.08 },
  { name: "COM", y: 0.0 },
  { name: "NC", y: -5.08 },
];

for (const tp of termPins) {
  // Cavidad de entrada de cable mirando a -X
  const cav = new THREE.BoxGeometry(0.65, 3.3, 3.6);
  cav.translate(bx - bw / 2 + 0.25, tp.y, 5.2);
  col.add(mats.darkPlastic, cav);

  // Pinza metálica interior / contacto exacto en pin_NOMBRE (x = -22.6, y = tp.y, z = 5.2)
  const clamp = new THREE.BoxGeometry(0.65, 2.2, 2.1);
  clamp.translate(-22.25, tp.y, 5.2);
  col.add(mats.solderSilver, clamp);
  const contact = new THREE.CylinderGeometry(0.28, 0.28, 0.5, 8);
  contact.rotateZ(Math.PI / 2);
  contact.translate(-22.6, tp.y, 5.2);
  col.add(mats.solderSilver, contact);

  // Pozo superior visible para el tornillo
  const well = cilindro(2.05, 2.05, 0.25, "z", 20);
  well.translate(bx + 0.1, tp.y, zTop + bh + 0.22);
  col.add(mats.darkPlastic, well);

  // Cabeza del tornillo de latón con ranura en cruz (sobre el pozo, bien visible)
  const screw = cilindro(1.7, 1.7, 0.65, "z", 20);
  screw.translate(bx + 0.1, tp.y, zTop + bh + 0.42);
  col.add(mats.brassScrew, screw);

  const slot1 = new THREE.BoxGeometry(2.35, 0.36, 0.18);
  slot1.translate(bx + 0.1, tp.y, zTop + bh + 0.72);
  col.add(mats.darkPlastic, slot1);
  const slot2 = new THREE.BoxGeometry(0.36, 2.35, 0.18);
  slot2.translate(bx + 0.1, tp.y, zTop + bh + 0.72);
  col.add(mats.darkPlastic, slot2);

  // Soldadura inferior del terminal
  addSoldadura(col, mats.solderSilver, {
    x: bx,
    y: tp.y,
    z: 0,
    face: "bot",
    rBase: 1.2,
    height: 1.3,
  });

  // Rótulo lateral NO / COM / NC
  addSerigrafia(col, mats.silkWhite, tp.name, {
    x: -14.2,
    y: tp.y,
    z: zTop,
    height: 1.0,
    align: "center",
    rotZ: Math.PI / 2,
  });
}

// 4. Optoacoplador (SOP-4) + transistor + diodo + resistencias SMD
const optoX = 11.4;
const optoY = 4.2;
const optoBody = cajaRedondeada(4.6, 6.2, 2.2, 0.16, 1);
optoBody.translate(optoX, optoY, zTop + 1.1);
col.add(mats.icBlack, optoBody);
// Punto pin 1 y referencia del optoacoplador
const pin1Dot = cilindro(0.32, 0.32, 0.06, "z", 10);
pin1Dot.translate(optoX - 1.3, optoY + 2.0, zTop + 2.23);
col.add(mats.silkWhite, pin1Dot);
addSerigrafia(col, mats.silkWhite, "817", {
  x: optoX,
  y: optoY - 0.5,
  z: zTop + 2.2,
  height: 1.0,
  align: "center",
});
for (const sx of [-1.27, 1.27]) {
  for (const sy of [-3.6, 3.6]) {
    const leg = new THREE.BoxGeometry(0.55, 1.1, 0.35);
    leg.translate(optoX + sx, optoY + sy, zTop + 0.25);
    col.add(mats.solderSilver, leg);
  }
}

// Diodo flyback SMA junto al relé
const dX = 11.4;
const dY = -3.8;
const dBody = new THREE.BoxGeometry(2.6, 4.4, 2.0);
dBody.translate(dX, dY, zTop + 1.0);
col.add(mats.icBlack, dBody);
const dBand = new THREE.BoxGeometry(2.66, 0.65, 2.06);
dBand.translate(dX, dY + 1.25, zTop + 1.0);
col.add(mats.silkWhite, dBand);
for (const dy of [-2.4, 2.4]) {
  const pad = new THREE.BoxGeometry(1.6, 1.1, 0.25);
  pad.translate(dX, dY + dy, zTop + 0.12);
  col.add(mats.solderSilver, pad);
}

// Transistor SOT-23
const qX = 11.4;
const qY = -8.8;
const qBody = new THREE.BoxGeometry(2.9, 1.35, 1.0);
qBody.translate(qX, qY, zTop + 0.5);
col.add(mats.icBlack, qBody);
for (const [dx, dy] of [[-0.95, -0.95], [0.95, -0.95], [0, 0.95]]) {
  const pad = new THREE.BoxGeometry(0.55, 0.65, 0.14);
  pad.translate(qX + dx, qY + dy, zTop + 0.08);
  col.add(mats.solderSilver, pad);
}

// Resistencias limitadoras 0805
for (const [rx2, ry2] of [
  [16.2, 1.2],
  [16.2, -1.2],
  [16.2, -9.2],
]) {
  addResistorSMD(col, mats, { x: rx2, y: ry2, z: zTop, face: "top" });
}

// 5. Dos LED SMD: PWR (verde) y RLY (rojo)
for (const l of [
  { x: 16.2, y: 6.2, label: "PWR", ly: 8.1, mat: mats.led_pwr },
  { x: 16.2, y: -5.4, label: "RLY", ly: -7.3, mat: mats.led_on },
]) {
  for (const dx of [-0.95, 0.95]) {
    const p = new THREE.BoxGeometry(0.55, 1.25, 0.08);
    p.translate(l.x + dx, l.y, zTop + 0.04);
    col.add(mats.solderSilver, p);
  }
  const baseLed = new THREE.BoxGeometry(1.8, 1.25, 0.32);
  baseLed.translate(l.x, l.y, zTop + 0.2);
  col.add(mats.silkWhite, baseLed);
  const lens = new THREE.BoxGeometry(1.15, 1.15, 0.55);
  lens.translate(l.x, l.y, zTop + 0.6);
  col.add(l.mat, lens);

  addSerigrafia(col, mats.silkWhite, l.label, {
    x: l.x,
    y: l.ly,
    z: zTop,
    height: 1.0,
    align: "center",
  });
}

// 6. Tira macho vertical de 3 pines (VCC, GND, IN) en +X (x = 21.6)
const hdrX = 21.6;
const hdrPins = [
  { name: "VCC", y: 2.54 },
  { name: "GND", y: 0.0 },
  { name: "IN", y: -2.54 },
];
for (const hp of hdrPins) {
  const blk = cajaRedondeada(2.46, 2.46, 2.5, 0.22, 1);
  blk.translate(hdrX, hp.y, zTop + 1.25);
  col.add(mats.darkPlastic, blk);

  const pin = new THREE.BoxGeometry(0.64, 0.64, 10.6);
  pin.translate(hdrX, hp.y, 4.8); // va de z = -0.5 a z = 10.1
  col.add(mats.solderSilver, pin);

  addSoldadura(col, mats.solderSilver, {
    x: hdrX,
    y: hp.y,
    z: 0,
    face: "bot",
    rBase: 0.9,
    height: 0.85,
  });

  addSerigrafia(col, mats.silkWhite, hp.name, {
    x: hdrX - 2.9,
    y: hp.y,
    z: zTop,
    height: 0.92,
    align: "center",
  });
}

// 7. Pistas de cobre y vías (top y bot)
for (const pts of [
  [[-19.2, 5.08], [-9.6, 6.0]],
  [[-19.2, 0.0], [4.4, 0.0]],
  [[-19.2, -5.08], [-9.6, -6.0]],
]) {
  addPista(col, mats.pcbTrace, pts, { z: 0, width: 1.4, face: "bot" });
}
for (const pts of [
  [[21.6, 2.54], [16.2, 6.2], [12.7, 7.8]],
  [[21.6, -2.54], [16.2, -5.4], [12.7, 0.6]],
  [[21.6, 0.0], [16.2, -9.2], [11.4, -8.8]],
]) {
  addPista(col, mats.pcbTrace, pts, { z: zTop, width: 0.36, face: "top" });
}
for (const [vx, vy] of [
  [9.0, 9.0],
  [9.0, -9.5],
  [18.2, 9.5],
  [18.2, -9.5],
]) {
  addViaLocal(vx, vy);
}

// Serigrafía en el dorso y línea de aislamiento galvánico sin pisar texto
addSerigrafia(col, mats.silkWhite, "5V 1CH RELAY", {
  x: -3.2,
  y: 9.2,
  z: 0,
  height: 1.65,
  align: "center",
  face: "bot",
});
for (let iy = -9.0; iy <= 6.5; iy += 3.0) {
  const dash = new THREE.BoxGeometry(0.28, 1.6, 0.04);
  dash.translate(7.4, iy, -0.02);
  col.add(mats.silkWhite, dash);
}

// Exportar GLB
const root = new THREE.Group();
root.name = "rele_modulo";
root.add(col.buildGroup("body", [0, 0, 0]));

// Nodos vacíos de pines
for (const [name, px, py, pz] of [
  ["NO", -22.6, 5.08, 5.2],
  ["COM", -22.6, 0.0, 5.2],
  ["NC", -22.6, -5.08, 5.2],
  ["VCC", 21.6, 2.54, 10.1],
  ["GND", 21.6, 0.0, 10.1],
  ["IN", 21.6, -2.54, 10.1],
]) {
  const n = new THREE.Object3D();
  n.name = "pin_" + name;
  n.position.set(px, py, pz);
  root.add(n);
}

// Marcas de tornillos
for (let i = 0; i < holes.length; i++) {
  const m = new THREE.Object3D();
  m.name = `tornillo_${i + 1}`;
  m.position.set(holes[i].x, holes[i].y, zTop);
  root.add(m);
}

await exportarGLB(root, outPath);
console.log("Exportado:", outPath);
