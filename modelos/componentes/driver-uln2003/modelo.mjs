// Módulo controlador paso a paso ULN2003 con 4 LED indicadores, puente ON/OFF y conector XH-5A.
// Uso: node modelos/componentes/driver-uln2003/modelo.mjs

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPlacaPCB,
  addPista,
  addMarcoSerigrafia,
  addSerigrafia,
  addSoldadura,
  addTiraPinesRecta,
  addResistorSMD,
  cajaRedondeada,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const outDir = dirname(fileURLToPath(import.meta.url));
const outPath = join(outDir, "modelo.glb");

// Paleta green PCB + 4 materiales propios para los LED (total exacto = 12 mallas)
const base = crearMaterialesElectronica({
  pcbColor: 0x166b3a,
  traceColor: 0x228c4d,
});

const mats = {
  pcbMask: base.pcbMask,
  pcbTrace: base.pcbTrace,
  pcbEdge: base.pcbEdge,
  silkWhite: base.silkWhite,
  solderSilver: base.solderSilver,
  icBlack: base.icBlack,
  darkPlastic: base.darkPlastic,
  plugWhite: new THREE.MeshStandardMaterial({
    name: "plugWhite",
    color: 0xe6e7e4,
    roughness: 0.56,
    metalness: 0.02,
  }),
  led_a: new THREE.MeshStandardMaterial({
    name: "led_a",
    color: 0xd82a26,
    emissive: 0x0a0101,
    emissiveIntensity: 1.0,
    roughness: 0.25,
    metalness: 0.05,
  }),
  led_b: new THREE.MeshStandardMaterial({
    name: "led_b",
    color: 0xd82a26,
    emissive: 0x0a0101,
    emissiveIntensity: 1.0,
    roughness: 0.25,
    metalness: 0.05,
  }),
  led_c: new THREE.MeshStandardMaterial({
    name: "led_c",
    color: 0xd82a26,
    emissive: 0x0a0101,
    emissiveIntensity: 1.0,
    roughness: 0.25,
    metalness: 0.05,
  }),
  led_d: new THREE.MeshStandardMaterial({
    name: "led_d",
    color: 0xd82a26,
    emissive: 0x0a0101,
    emissiveIntensity: 1.0,
    roughness: 0.25,
    metalness: 0.05,
  }),
};

const W = 35.0;
const H = 32.0;
const T = 1.6;
const zTop = T;
const col = crearColector();

// 1. Placa PCB verde 35 x 32 x 1.6 mm con 4 taladros de montaje Ø3.0 mm
const holes = [
  { x: -14.5, y: -13.0, r: 1.5 },
  { x: 14.5, y: -13.0, r: 1.5 },
  { x: 14.5, y: 13.0, r: 1.5 },
  { x: -14.5, y: 13.0, r: 1.5 },
];
addPlacaPCB(col, mats, {
  width: W,
  height: H,
  thick: T,
  zBack: 0,
  cornerR: 1.4,
  holes,
});

// Helper local para vías usando icBlack como núcleo oscuro (sin añadir una 13.ª malla)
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

// 2. Chip DIP-16 ULN2003A (centrado en x = -1.5, y = -1.8)
const icX = -1.5;
const icY = -1.8;
const icL = 19.4;
const icW = 6.4;
const icH = 3.3;

const icBody = cajaRedondeada(icL, icW, icH, 0.2, 1);
icBody.translate(icX, icY, zTop + 0.4 + icH / 2);
col.add(mats.icBlack, icBody);

// Muesca semicircular pin 1 en el extremo -X (al ras del cuerpo)
const notch = cilindro(1.0, 1.0, 0.25, "z", 16);
notch.translate(icX - icL / 2 + 0.12, icY, zTop + 0.4 + icH - 0.12);
col.add(mats.darkPlastic, notch);

// Marco serigrafiado alrededor del DIP-16
addMarcoSerigrafia(col, mats.silkWhite, { x: icX, y: icY, z: zTop, w: icL + 1.0, h: icW + 2.4 });

// 16 patas metálicas (8 arriba, 8 abajo) con paso 2.54 mm + soldaduras en cara inferior
for (let i = 0; i < 8; i++) {
  const px = icX - 3.5 * 2.54 + i * 2.54;
  for (const side of [-1, 1]) {
    const py = icY + side * 3.81;
    const shoulder = new THREE.BoxGeometry(0.55, 0.85, 0.25);
    shoulder.translate(px, icY + side * (icW / 2 + 0.35), zTop + 1.9);
    col.add(mats.solderSilver, shoulder);

    const leg = new THREE.BoxGeometry(0.45, 0.28, 3.2);
    leg.translate(px, py, zTop + 0.35);
    col.add(mats.solderSilver, leg);

    addSoldadura(col, mats.solderSilver, { x: px, y: py, z: 0, face: "bot", rBase: 0.72, height: 0.95 });

    const padTop = cilindro(0.65, 0.65, 0.06, "z", 12);
    padTop.translate(px, py, zTop + 0.03);
    col.add(mats.solderSilver, padTop);
  }
}

// 3. Cuatro LED indicadores (A, B, C, D) + resistencias limitadoras 0805
const ledDefs = [
  { label: "A", x: -6.0, mat: mats.led_a },
  { label: "B", x: -2.0, mat: mats.led_b },
  { label: "C", x: 2.0, mat: mats.led_c },
  { label: "D", x: 6.0, mat: mats.led_d },
];
for (const l of ledDefs) {
  const ly = 5.4;
  for (const dy of [-0.95, 0.95]) {
    const p = new THREE.BoxGeometry(1.25, 0.55, 0.08);
    p.translate(l.x, ly + dy, zTop + 0.04);
    col.add(mats.solderSilver, p);
  }
  const baseLed = new THREE.BoxGeometry(1.25, 1.8, 0.35);
  baseLed.translate(l.x, ly, zTop + 0.22);
  col.add(mats.plugWhite, baseLed);

  const lens = new THREE.BoxGeometry(1.15, 1.1, 0.55);
  lens.translate(l.x, ly, zTop + 0.62);
  col.add(l.mat, lens);

  addResistorSMD(col, mats, {
    x: l.x,
    y: 7.45,
    z: zTop,
    face: "top",
    rotZ: Math.PI / 2,
  });

  // Rótulo A / B / C / D a la izquierda de cada LED para no pisar el marco del DIP-16
  addSerigrafia(col, mats.silkWhite, l.label, {
    x: l.x - 1.55,
    y: ly,
    z: zTop,
    height: 1.25,
    align: "center",
  });
}

// 4. Tira macho de 4 pines (IN1..IN4) en -Y izquierda
addTiraPinesRecta(col, mats, {
  count: 4,
  pitch: 2.54,
  x: -6.19, // pines en -10.0, -7.46, -4.92, -2.38
  y: -13.0,
  zBoardBack: 0,
  zBoardFront: zTop,
  pinLen: 8.5,
  side: "top",
});
for (const [label, px] of [
  ["IN1", -10.0],
  ["IN2", -7.46],
  ["IN3", -4.92],
  ["IN4", -2.38],
]) {
  addSerigrafia(col, mats.silkWhite, label, {
    x: px,
    y: -10.2,
    z: zTop,
    height: 0.78,
    align: "center",
  });
}

// 5. Tira macho de 2 pines (- / +) para alimentación 5-12V en -Y derecha
addTiraPinesRecta(col, mats, {
  count: 2,
  pitch: 2.54,
  x: 5.27, // pines en 4.0, 6.54
  y: -13.0,
  zBoardBack: 0,
  zBoardFront: zTop,
  pinLen: 8.5,
  side: "top",
});
addSerigrafia(col, mats.silkWhite, "-", {
  x: 4.0,
  y: -10.2,
  z: zTop,
  height: 1.25,
  align: "center",
});
addSerigrafia(col, mats.silkWhite, "+", {
  x: 6.54,
  y: -10.2,
  z: zTop,
  height: 1.25,
  align: "center",
});
addSerigrafia(col, mats.silkWhite, "5-12V", {
  x: 5.27,
  y: -8.3,
  z: zTop,
  height: 1.05,
  align: "center",
});

// 6. Puente (jumper) ON/OFF en +X, orientado verticalmente
const jpX = 12.2;
const jpY = -4.0;
for (const dy of [-1.27, 1.27]) {
  const py = jpY + dy;
  const blk = cajaRedondeada(2.46, 2.46, 2.5, 0.22, 1);
  blk.translate(jpX, py, zTop + 1.25);
  col.add(mats.darkPlastic, blk);
  const pin = new THREE.BoxGeometry(0.64, 0.64, 9.2);
  pin.translate(jpX, py, zTop + 3.0);
  col.add(mats.solderSilver, pin);
  addSoldadura(col, mats.solderSilver, { x: jpX, y: py, z: 0, face: "bot", rBase: 0.85, height: 0.85 });
}
const jpCap = cajaRedondeada(2.6, 5.1, 6.0, 0.2, 1);
jpCap.translate(jpX, jpY, zTop + 5.5);
col.add(mats.darkPlastic, jpCap);
// Reborde superior de extracción del capuchón
const jpLip = cajaRedondeada(3.1, 5.5, 0.9, 0.14, 1);
jpLip.translate(jpX, jpY, zTop + 8.35);
col.add(mats.darkPlastic, jpLip);
const jpMetal = new THREE.BoxGeometry(1.1, 3.0, 0.14);
jpMetal.translate(jpX, jpY, zTop + 8.76);
col.add(mats.solderSilver, jpMetal);
addSerigrafia(col, mats.silkWhite, "ON/OFF", {
  x: jpX,
  y: jpY + 4.4,
  z: zTop,
  height: 1.05,
  align: "center",
});

// 7. Conector blanco JST-XH de 5 pines (XH-5A) vertical en +Y
const sockX = 0.0;
const sockY = 11.4;
const sockW = 15.0;
const sockD = 5.8;
const sockH = 7.0;

const sockBase = cajaRedondeada(sockW, sockD, 1.4, 0.18, 1);
sockBase.translate(sockX, sockY, zTop + 0.7);
col.add(mats.plugWhite, sockBase);

const wallT = 0.9;
const leftW = new THREE.BoxGeometry(wallT, sockD, sockH - 1.2);
leftW.translate(sockX - sockW / 2 + wallT / 2, sockY, zTop + 1.4 + (sockH - 1.2) / 2);
col.add(mats.plugWhite, leftW);

const rightW = new THREE.BoxGeometry(wallT, sockD, sockH - 1.2);
rightW.translate(sockX + sockW / 2 - wallT / 2, sockY, zTop + 1.4 + (sockH - 1.2) / 2);
col.add(mats.plugWhite, rightW);

const backW = new THREE.BoxGeometry(sockW, wallT, sockH - 1.2);
backW.translate(sockX, sockY + sockD / 2 - wallT / 2, zTop + 1.4 + (sockH - 1.2) / 2);
col.add(mats.plugWhite, backW);

for (const side of [-1, 1]) {
  const fSeg = new THREE.BoxGeometry(4.4, wallT, sockH - 1.2);
  fSeg.translate(sockX + side * (sockW / 2 - 2.2), sockY - sockD / 2 + wallT / 2, zTop + 1.4 + (sockH - 1.2) / 2);
  col.add(mats.plugWhite, fSeg);
}

// Fondo oscuro interior del conector para profundidad
const sockFloor = new THREE.BoxGeometry(sockW - wallT * 2, sockD - wallT * 2, 0.12);
sockFloor.translate(sockX, sockY, zTop + 1.46);
col.add(mats.darkPlastic, sockFloor);

// 5 pines metálicos verticales dentro del conector XH-5A (puntas exactas en z = 7.2)
const motorPins = [
  { name: "OUT4", x: -5.08 },
  { name: "OUT3", x: -2.54 },
  { name: "OUT2", x: 0.0 },
  { name: "OUT1", x: 2.54 },
  { name: "COM", x: 5.08 },
];
for (const p of motorPins) {
  const pinGeo = new THREE.BoxGeometry(0.64, 0.64, 7.6);
  pinGeo.translate(p.x, sockY, 3.4); // va de z = -0.4 a z = 7.2
  col.add(mats.solderSilver, pinGeo);
  addSoldadura(col, mats.solderSilver, { x: p.x, y: sockY, z: 0, face: "bot", rBase: 0.78, height: 1.0 });
}

// 8. Pistas de cobre y vías (cara superior e inferior)
const trackRoutes = [
  [[-10.0, -13.0], [-10.0, -8.0], [icX - 3.5 * 2.54, -5.61]],
  [[-7.46, -13.0], [-7.46, -8.5], [icX - 2.5 * 2.54, -5.61]],
  [[-4.92, -13.0], [-4.92, -8.5], [icX - 1.5 * 2.54, -5.61]],
  [[-2.38, -13.0], [-2.38, -8.5], [icX - 0.5 * 2.54, -5.61]],
  [[icX - 3.5 * 2.54, 2.01], [-6.0, 5.4], [-5.08, 11.4]],
  [[icX - 2.5 * 2.54, 2.01], [-2.0, 5.4], [-2.54, 11.4]],
  [[icX - 1.5 * 2.54, 2.01], [2.0, 5.4], [0.0, 11.4]],
  [[icX - 0.5 * 2.54, 2.01], [6.0, 5.4], [2.54, 11.4]],
  [[6.54, -13.0], [12.2, -5.27]],
  [[12.2, -2.73], [12.2, 8.8], [5.08, 11.4]],
];
for (const pts of trackRoutes) {
  addPista(col, mats.pcbTrace, pts, { z: zTop, width: 0.36, face: "top" });
}
for (const pts of [
  [[4.0, -13.0], [4.0, -6.5], [icX + 3.5 * 2.54, -5.61]],
  [[-5.08, 11.4], [-10.0, 11.4], [-10.0, 3.0]],
  [[5.08, 11.4], [10.0, 11.4], [10.0, -5.0]],
]) {
  addPista(col, mats.pcbTrace, pts, { z: 0, width: 0.42, face: "bot" });
}
for (const [vx, vy] of [
  [-11.5, 4.0],
  [10.2, 4.0],
  [-11.8, -5.0],
  [9.2, -7.8],
  [-8.0, 8.2],
]) {
  addViaLocal(vx, vy);
}

// 9. Serigrafía funcional del chip y dorso
addSerigrafia(col, mats.silkWhite, "ULN2003A", {
  x: icX,
  y: icY,
  z: zTop + 0.4 + icH,
  height: 1.85,
  align: "center",
});
addSerigrafia(col, mats.silkWhite, "ULN2003", {
  x: 0,
  y: 5.6,
  z: 0,
  height: 1.9,
  align: "center",
  face: "bot",
});

// Construir y exportar
const root = new THREE.Group();
root.name = "driver_uln2003";
root.add(col.buildGroup("body", [0, 0, 0]));

// Nodos vacíos de pines
const pinDefs = [
  ["IN1", -10.0, -13.0, 10.1],
  ["IN2", -7.46, -13.0, 10.1],
  ["IN3", -4.92, -13.0, 10.1],
  ["IN4", -2.38, -13.0, 10.1],
  ["GND", 4.0, -13.0, 10.1],
  ["VCC", 6.54, -13.0, 10.1],
  ["OUT4", -5.08, 11.4, 7.2],
  ["OUT3", -2.54, 11.4, 7.2],
  ["OUT2", 0.0, 11.4, 7.2],
  ["OUT1", 2.54, 11.4, 7.2],
  ["COM", 5.08, 11.4, 7.2],
];
for (const [name, px, py, pz] of pinDefs) {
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
