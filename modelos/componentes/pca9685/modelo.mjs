// modelos/componentes/pca9685/modelo.mjs
// Módulo driver PWM de 16 canales y 12 bits PCA9685 (62.5 x 25.4 x 1.6 mm).
// Sin marcas comerciales. 12 materiales exactos = 12 mallas.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPlacaPCB,
  addPista,
  addVia,
  addPadPlano,
  addMarcoSerigrafia,
  addAroSerigrafia,
  addSerigrafia,
  addSoldadura,
  addResistorSMD,
  addCapacitorSMD,
  addLedSMD,
  addTransistorSOT23,
  addTornilloPhillips,
  cajaRedondeada,
  cilindro,
  revolucionZ,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const W = 62.5;
const H = 25.4;
const T = 1.6;
const PITCH = 2.54;

// Materiales: exactamente 12 para cumplir <= 12 mallas.
const base = crearMaterialesElectronica({
  pcbColor: 0x0a5866, // azul verdoso sobrio
  traceColor: 0x167485,
});

const mats = {
  pcbMask: base.pcbMask,
  pcbTrace: base.pcbTrace,
  pcbEdge: base.pcbEdge,
  silkWhite: base.silkWhite,
  aluminumCap: base.aluminumCap,
  solderSilver: base.solderSilver,
  icBlack: base.icBlack,
  darkPlastic: base.darkPlastic,
  cavityDark: base.cavityDark,
  smdCapTan: base.smdCapTan,
  terminalBlue: new THREE.MeshStandardMaterial({
    name: "terminalBlue",
    color: 0x1b5ec9,
    roughness: 0.44,
    metalness: 0.04,
  }),
  led_pwr: new THREE.MeshStandardMaterial({
    name: "led_pwr",
    color: 0x22c55e,
    emissive: 0x062812,
    roughness: 0.25,
    metalness: 0.05,
  }),
};

const col = crearColector();

// ============================================================================
// 1. Placa PCB con 4 agujeros M2.5 (55.88 x 19.05 mm)
// ============================================================================
const holes = [
  { x: -27.94, y: 9.525, r: 1.25 },
  { x: 27.94, y: 9.525, r: 1.25 },
  { x: -27.94, y: -9.525, r: 1.25 },
  { x: 27.94, y: -9.525, r: 1.25 },
];

addPlacaPCB(col, mats, {
  width: W,
  height: H,
  thick: T,
  zBack: 0,
  cornerR: 1.6,
  holes,
  padRingR: 2.35,
  holeSegs: 24,
});

// ============================================================================
// 2. Tiras acodadas de control (6 pines en -X y +X)
//    Orden de +Y a -Y: GND, OE, SCL, SDA, VCC, V+
// ============================================================================
const ctrlNames = ["GND", "OE", "SCL", "SDA", "VCC", "V+"];
const ctrlYs = [6.35, 3.81, 1.27, -1.27, -3.81, -6.35];

function addSideHeader(sideSign) {
  const xPad = sideSign * 29.2;
  const xTip = sideSign * 35.8;
  const zBend = 4.14;
  const pinW = 0.64;

  // Bloque plástico negro 6x1 apoyado sobre la PCB
  const block = cajaRedondeada(2.5, ctrlYs.length * PITCH + 0.2, 2.5, 0.14, 1);
  block.translate(xPad - sideSign * 0.4, 0, zBend);
  col.add(mats.darkPlastic, block);

  // Pines metálicos acodados
  for (const y of ctrlYs) {
    // Pads y menisco de soldadura
    addPadPlano(col, mats.solderSilver, { x: xPad, y, z: 0, w: 1.75, h: 1.75, face: "bot" });
    addPadPlano(col, mats.solderSilver, { x: xPad, y, z: T, w: 1.65, h: 1.65, face: "top" });
    addSoldadura(col, mats.solderSilver, { x: xPad, y, z: 0, rBase: 0.86, rTop: 0.34, h: 1.15, face: "bot", segs: 10 });

    // Segmento vertical desde -2.6 mm hasta zBend
    const vLen = zBend + 2.6;
    const vPin = new THREE.BoxGeometry(pinW, pinW, vLen);
    vPin.translate(xPad, y, -2.6 + vLen / 2);
    col.add(mats.solderSilver, vPin);

    // Codo
    const elbow = new THREE.BoxGeometry(pinW, pinW, pinW);
    elbow.translate(xPad, y, zBend);
    col.add(mats.solderSilver, elbow);

    // Segmento horizontal hacia afuera hasta xTip
    const hLen = Math.abs(xTip - xPad) - 0.32;
    const hPin = new THREE.BoxGeometry(hLen, pinW, pinW);
    hPin.translate(xPad + sideSign * (hLen / 2), y, zBend);
    col.add(mats.solderSilver, hPin);

    // Punta piramidal en xTip
    const tip = new THREE.ConeGeometry(pinW * 0.62, 0.45, 4);
    tip.rotateZ(sideSign > 0 ? -Math.PI / 2 : Math.PI / 2);
    tip.rotateX(Math.PI / 4);
    tip.translate(xTip - sideSign * 0.22, y, zBend);
    const tipNI = tip.toNonIndexed();
    tipNI.computeVertexNormals();
    col.add(mats.solderSilver, tipNI);
  }
}

addSideHeader(-1);
addSideHeader(1);

// ============================================================================
// 3. 4 grupos de tiras 3x4 para los 16 canales de servo (48 pines)
//    Filas: Y = -3.81 (PWM), Y = -6.35 (V+), Y = -8.89 (GND)
// ============================================================================
const groupCentersX = [-19.05, -6.35, 6.35, 19.05];
const rowYs = [-3.81, -6.35, -8.89];
const pinTipZ = 10.1;

for (let g = 0; g < 4; g++) {
  const cx = groupCentersX[g];
  // Base plástica 4x3 de 2.5 mm de altura
  const housing = cajaRedondeada(4 * PITCH, 3 * PITCH, 2.5, 0.16, 1);
  housing.translate(cx, -6.35, T + 1.25);
  col.add(mats.darkPlastic, housing);

  for (let c = 0; c < 4; c++) {
    const px = cx + (c - 1.5) * PITCH;
    for (let r = 0; r < 3; r++) {
      const py = rowYs[r];
      // Pin vertical pasante desde -2.6 hasta 10.1
      const pLen = pinTipZ + 2.6 - 0.35;
      const pGeo = new THREE.BoxGeometry(0.64, 0.64, pLen);
      pGeo.translate(px, py, -2.6 + pLen / 2);
      col.add(mats.solderSilver, pGeo);

      // Punta piramidal arriba (eje +Z)
      const tip = new THREE.ConeGeometry(0.4, 0.42, 4);
      tip.rotateX(Math.PI / 2);
      tip.rotateZ(Math.PI / 4);
      tip.translate(px, py, pinTipZ - 0.21);
      const tipNI = tip.toNonIndexed();
      tipNI.computeVertexNormals();
      col.add(mats.solderSilver, tipNI);

      // Soldadura en el dorso
      addSoldadura(col, mats.solderSilver, { x: px, y: py, z: 0, rBase: 0.84, rTop: 0.34, h: 1.15, face: "bot", segs: 8 });
    }
  }
}

// ============================================================================
// 4. Borna azul de 2 polos (V+ / GND) en top-center
// ============================================================================
{
  const bx = 1.25;
  const by = 7.2;
  const bw = 7.4;
  const bd = 6.8;
  const bh = 8.2;

  const body = cajaRedondeada(bw, bd, bh, 0.28, 1);
  body.translate(bx, by, T + bh / 2);
  col.add(mats.terminalBlue, body);

  for (const dx of [-1.75, 1.75]) {
    const px = bx + dx;
    // Cavidad frontal de entrada de cable
    const mouth = new THREE.BoxGeometry(2.3, 1.6, 2.8);
    mouth.translate(px, by + bd / 2 - 0.75, T + 3.6);
    col.add(mats.cavityDark, mouth);

    // Lengüeta metálica visible dentro de la boca (contacto exacto en pin_V+_TERM / pin_GND_TERM)
    const jaw = new THREE.BoxGeometry(1.9, 1.4, 0.55);
    jaw.translate(px, by + bd / 2 - 0.55, T + 3.4);
    col.add(mats.solderSilver, jaw);
    const contactDot = new THREE.BoxGeometry(0.45, 0.25, 0.25);
    contactDot.translate(px, 10.05, 5.0);
    col.add(mats.solderSilver, contactDot);

    // Pozo del tornillo arriba
    const well = cilindro(1.35, 1.35, 0.6, "z", 16);
    well.translate(px, by, T + bh - 0.2);
    col.add(mats.cavityDark, well);

    // Tornillo Phillips
    addTornilloPhillips(col, mats, {
      x: px,
      y: by,
      z: T + bh - 0.45,
      r: 1.15,
      h: 0.6,
      axis: "z",
      dir: 1,
    });

    // Pines pasantes al dorso
    addSoldadura(col, mats.solderSilver, { x: px, y: by, z: 0, rBase: 1.15, rTop: 0.42, h: 1.45, face: "bot", segs: 10 });
    const leg = new THREE.BoxGeometry(0.9, 0.9, 2.6);
    leg.translate(px, by, -1.3);
    col.add(mats.solderSilver, leg);
  }
}

// ============================================================================
// 5. Chip PCA9685 (TSSOP-28) en el centro-izquierda
// ============================================================================
{
  const cx = -10.0;
  const cy = 4.2;
  const cw = 9.7;
  const cd = 4.4;
  const ch = 1.05;

  const pkg = cajaRedondeada(cw, cd, ch, 0.14, 1);
  pkg.translate(cx, cy, T + 0.08 + ch / 2);
  col.add(mats.icBlack, pkg);

  // Marca de pin 1 (punto blanco en esquina inferior izquierda)
  const dot = cilindro(0.32, 0.32, 0.06, "z", 12);
  dot.translate(cx - cw / 2 + 0.85, cy - cd / 2 + 0.75, T + 0.08 + ch + 0.02);
  col.add(mats.silkWhite, dot);

  // 14 patas por lado (paso 0.65 mm)
  const pitch = 0.65;
  for (let i = 0; i < 14; i++) {
    const lx = cx + (i - 6.5) * pitch;
    for (const s of [-1, 1]) {
      const ly = cy + s * (cd / 2 + 0.52);
      const leg = new THREE.BoxGeometry(0.28, 1.05, 0.18);
      leg.translate(lx, ly, T + 0.25);
      col.add(mats.solderSilver, leg);
      addPadPlano(col, mats.solderSilver, { x: lx, y: cy + s * (cd / 2 + 0.72), z: T, w: 0.38, h: 1.1, face: "top" });
    }
  }
  addMarcoSerigrafia(col, mats.silkWhite, { x: cx, y: cy, w: cw + 0.9, h: cd + 1.8, z: T, r: 0.35, stroke: 0.12, face: "top" });
}

// ============================================================================
// 6. Condensador electrolítico radial (d=6.3 mm, h=9.5 mm)
// ============================================================================
{
  const cx = -19.8;
  const cy = 6.2;
  const r = 3.15;
  const h = 9.5;
  const prof = [
    [0.01, T],
    [r, T],
    [r, T + h - 0.5],
    [r - 0.2, T + h],
    [r - 0.45, T + h],
    [r - 0.45, T + h - 0.25],
    [0.01, T + h - 0.25],
  ];
  const can = revolucionZ(prof, 28);
  can.translate(cx, cy, 0);
  col.add(mats.aluminumCap, can);

  // Franja oscura de polaridad (-) en la cara lateral +X
  const band = new THREE.BoxGeometry(0.22, 1.6, h - 1.2);
  band.translate(cx + r - 0.04, cy, T + h / 2 - 0.1);
  col.add(mats.icBlack, band);

  // Cruz de alivio de presión en la tapa superior
  const bar1 = new THREE.BoxGeometry(r * 1.1, 0.22, 0.06);
  bar1.translate(cx, cy, T + h - 0.22);
  const bar2 = new THREE.BoxGeometry(0.22, r * 1.1, 0.06);
  bar2.translate(cx, cy, T + h - 0.22);
  col.add(mats.cavityDark, bar1);
  col.add(mats.cavityDark, bar2);

  addAroSerigrafia(col, mats.silkWhite, { x: cx, y: cy, r: r + 0.45, z: T, stroke: 0.15, face: "top", segs: 24 });
  addSoldadura(col, mats.solderSilver, { x: cx - 1.25, y: cy, z: 0, rBase: 0.9, rTop: 0.34, h: 1.2, face: "bot", segs: 10 });
  addSoldadura(col, mats.solderSilver, { x: cx + 1.25, y: cy, z: 0, rBase: 0.9, rTop: 0.34, h: 1.2, face: "bot", segs: 10 });
}

// ============================================================================
// 7. 6 Puentes de dirección I2C (A0..A5), MOSFET y SMD
// ============================================================================
for (let i = 0; i < 6; i++) {
  const jx = 9.0 + i * 2.54;
  const jy = 7.4;
  addPadPlano(col, mats.solderSilver, { x: jx, y: jy + 0.65, z: T, w: 1.2, h: 0.85, face: "top" });
  addPadPlano(col, mats.solderSilver, { x: jx, y: jy - 0.65, z: T, w: 1.2, h: 0.85, face: "top" });
}

addTransistorSOT23(col, mats, { x: -4.2, y: 8.6, z: T, face: "top", rotZ: 0 });
addCapacitorSMD(col, mats, { x: -15.4, y: 1.5, z: T, face: "top", rotZ: 0 });
addCapacitorSMD(col, mats, { x: -13.0, y: 9.2, z: T, face: "top", rotZ: Math.PI / 2 });
addResistorSMD(col, mats, { x: -23.0, y: 1.0, z: T, face: "top", rotZ: 0 });
addResistorSMD(col, mats, { x: -20.5, y: 1.0, z: T, face: "top", rotZ: 0 });
addResistorSMD(col, mats, { x: -18.0, y: 1.0, z: T, face: "top", rotZ: 0 });
addResistorSMD(col, mats, { x: -24.5, y: 3.6, z: T, face: "top", rotZ: Math.PI / 2 });

// 16 resistencias serie de 220 Ω frente a cada canal PWM
for (let g = 0; g < 4; g++) {
  const cx = groupCentersX[g];
  for (let c = 0; c < 4; c++) {
    const px = cx + (c - 1.5) * PITCH;
    addResistorSMD(col, mats, { x: px, y: -0.9, z: T, face: "top", rotZ: Math.PI / 2, pkg: "0603" });
  }
}

// LED verde de alimentación (led_pwr)
addLedSMD(col, mats, {
  x: -24.5,
  y: 1.0,
  z: T,
  face: "top",
  rotZ: 0,
  matLens: mats.led_pwr,
  matBody: mats.silkWhite,
});

// ============================================================================
// 8. Pistas de cobre bajo máscara y vías (cara superior e inferior)
// ============================================================================
for (let g = 0; g < 4; g++) {
  const cx = groupCentersX[g];
  for (let c = 0; c < 4; c++) {
    const px = cx + (c - 1.5) * PITCH;
    addPista(col, mats.pcbTrace, [[px, -3.81], [px, -0.9]], { z: T, width: 0.28, face: "top" });
    addPista(col, mats.pcbTrace, [[px, -0.9], [-10.0 + (g * 4 + c - 7.5) * 0.65, 2.2]], { z: T, width: 0.2, face: "top" });
  }
}
addPista(col, mats.pcbTrace, [[-29.2, 1.27], [-12.0, 1.27], [12.0, 1.27], [29.2, 1.27]], { z: 0, width: 0.34, face: "bot" });
addPista(col, mats.pcbTrace, [[-29.2, -1.27], [-12.0, -1.27], [12.0, -1.27], [29.2, -1.27]], { z: 0, width: 0.34, face: "bot" });
addPista(col, mats.pcbTrace, [[-29.2, -6.35], [29.2, -6.35]], { z: 0, width: 0.8, face: "bot" });
addPista(col, mats.pcbTrace, [[-29.2, -8.89], [29.2, -8.89]], { z: 0, width: 0.9, face: "bot" });

for (const [vx, vy] of [[-14.5, 5.5], [-4.8, 5.8], [5.8, 5.8], [13.5, 5.2], [21.5, 5.2], [-22.5, 2.2]]) {
  addVia(col, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.42, rHole: 0.2 });
}

// ============================================================================
// 9. Serigrafía clara y legible (sin solapes ni marcas comerciales)
// ============================================================================
for (let i = 0; i < ctrlNames.length; i++) {
  addSerigrafia(col, mats.silkWhite, ctrlNames[i], {
    x: -26.5, y: ctrlYs[i], z: T, height: 0.72, stroke: 0.09, face: "top", align: "left",
  });
  addSerigrafia(col, mats.silkWhite, ctrlNames[i], {
    x: 26.5, y: ctrlYs[i], z: T, height: 0.72, stroke: 0.09, face: "top", align: "right",
  });
}

addSerigrafia(col, mats.silkWhite, "PCA9685 16CH", { x: 14.5, y: 2.3, z: T, height: 1.15, stroke: 0.13, face: "top", align: "center" });
addSerigrafia(col, mats.silkWhite, "I2C 0X40", { x: 15.3, y: 4.5, z: T, height: 0.85, stroke: 0.1, face: "top", align: "center" });
addSerigrafia(col, mats.silkWhite, "A0 A1 A2 A3 A4 A5", { x: 15.35, y: 9.8, z: T, height: 0.72, stroke: 0.09, face: "top", align: "center" });
addSerigrafia(col, mats.silkWhite, "V+  GND", { x: 1.25, y: 2.4, z: T, height: 0.82, stroke: 0.1, face: "top", align: "center" });

// Leyenda lateral de las filas PWM / V+ / GND entre los grupos 0 y 1 (sin pisar encabezados)
addSerigrafia(col, mats.silkWhite, "PWM", { x: -12.7, y: -3.81, z: T, height: 0.65, stroke: 0.08, face: "top", align: "center" });
addSerigrafia(col, mats.silkWhite, "V+", { x: -12.7, y: -6.35, z: T, height: 0.65, stroke: 0.08, face: "top", align: "center" });
addSerigrafia(col, mats.silkWhite, "GND", { x: -12.7, y: -8.89, z: T, height: 0.65, stroke: 0.08, face: "top", align: "center" });

for (const [label, x] of [["0 1 2 3", -19.05], ["4 5 6 7", -6.35], ["8 9 10 11", 6.35], ["12 13 14 15", 19.05]]) {
  addSerigrafia(col, mats.silkWhite, label, { x, y: -11.4, z: T, height: 0.85, stroke: 0.1, face: "top", align: "center" });
}

// Dorso (libre de vías y soldaduras)
addSerigrafia(col, mats.silkWhite, "16-CH 12-BIT PWM I2C", { x: 0, y: 2.4, z: 0, height: 1.35, stroke: 0.15, face: "bot", align: "center" });
addSerigrafia(col, mats.silkWhite, "VCC 3-5V  V+ SERVO 5-6V", { x: 0, y: -0.2, z: 0, height: 0.9, stroke: 0.11, face: "bot", align: "center" });
addSerigrafia(col, mats.silkWhite, "0X40 - 0X7F", { x: 0, y: -11.55, z: 0, height: 0.78, stroke: 0.09, face: "bot", align: "center" });

// ============================================================================
// 10. Escena, nodos pin_*, marcas tornillo_* y exportación GLB
// ============================================================================
const scene = new THREE.Scene();
scene.name = "pca9685";

const body = col.buildGroup("body");
scene.add(body);

function addEmpty(name, x, y, z) {
  const obj = new THREE.Object3D();
  obj.name = name;
  obj.position.set(x, y, z);
  scene.add(obj);
}

for (let i = 0; i < ctrlNames.length; i++) {
  addEmpty("pin_" + ctrlNames[i], -35.8, ctrlYs[i], 4.14);
  addEmpty("pin_" + ctrlNames[i] + "2", 35.8, ctrlYs[i], 4.14);
}
addEmpty("pin_V+_TERM", -0.5, 10.05, 5.0);
addEmpty("pin_GND_TERM", 3.0, 10.05, 5.0);

for (let g = 0; g < 4; g++) {
  const cx = groupCentersX[g];
  for (let c = 0; c < 4; c++) {
    const ch = g * 4 + c;
    const px = cx + (c - 1.5) * PITCH;
    addEmpty("pin_PWM" + ch, px, -3.81, 10.1);
  }
}

holes.forEach((h, idx) => addEmpty(`tornillo_${idx + 1}`, h.x, h.y, T));

await exportarGLB(scene, join(dir, "modelo.glb"));
