// componentes/motor-130/modelo.mjs
// Motor DC tipo 130 (carcasa de acero estampado con lados planos y tapa trasera blanca).
// Unidades: mm, +Z arriba, origen en el centro de la cara delantera; eje hacia +Z, cuerpo hacia -Z.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
  cilindro,
  cajaRedondeada,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

// ----------------------------------------------------------------------------
// Cotas (según ficha.json)
// ----------------------------------------------------------------------------
const BODY_R = 20.1 / 2; // 10.05 mm
const HALF_Y = 15.1 / 2; // 7.55 mm
const BODY_L = 25.0; // z de -25.0 a 0.0
const CAN_Z0 = -22.2; // extremo trasero del acero antes de la tapa blanca
const WALL = 0.72;

const BOSS_R = 6.1 / 2; // 3.05 mm
const BOSS_H = 1.6; // z de 0.0 a 1.6

const SHAFT_R = 2.0 / 2; // 1.00 mm
const SHAFT_Z0 = -27.5;
const SHAFT_Z1 = 10.0;
const BORE_R = SHAFT_R + 0.16; // 1.16 mm para giro 360° sin choques

const TAB_Z_TOP = -24.2;
const TAB_Z_BOT = -29.2; // pasa por pines en z = -28.5
const TAB_XS = [-7.0, 7.0]; // M1 y M2

// ----------------------------------------------------------------------------
// Materiales (6 mallas <= 10)
// ----------------------------------------------------------------------------
const mats = {
  steelCan: new THREE.MeshStandardMaterial({
    name: "steelCan",
    color: 0xc2c8d0,
    roughness: 0.28,
    metalness: 0.88,
  }),
  brassBushing: new THREE.MeshStandardMaterial({
    name: "brassBushing",
    color: 0xb88f42,
    roughness: 0.3,
    metalness: 0.86,
  }),
  capWhite: new THREE.MeshStandardMaterial({
    name: "capWhite",
    color: 0xe2e3dc,
    roughness: 0.52,
    metalness: 0.02,
  }),
  copperTab: new THREE.MeshStandardMaterial({
    name: "copperTab",
    color: 0xc87f3e,
    roughness: 0.28,
    metalness: 0.88,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x16191e,
    roughness: 0.84,
    metalness: 0.15,
  }),
  shaftSteel: new THREE.MeshStandardMaterial({
    name: "shaftSteel",
    color: 0xd8dde4,
    roughness: 0.16,
    metalness: 0.94,
  }),
};

// Perfil de cilindro con dos lados planos en Y = +-halfY
function makeFlatCanShape(r, halfY) {
  const s = new THREE.Shape();
  const sinA = THREE.MathUtils.clamp(halfY / r, -1, 1);
  const a = Math.asin(sinA);
  // Arco derecho (+X): de -a a +a
  s.absarc(0, 0, r, -a, a, false);
  // Arco izquierdo (-X): de PI - a a PI + a
  s.absarc(0, 0, r, Math.PI - a, Math.PI + a, false);
  s.closePath();
  return s;
}

// ----------------------------------------------------------------------------
// 1. Nodo fijo: body
// ----------------------------------------------------------------------------
const colBody = crearColector();

// Carcasa exterior hueca de acero estampado (z = CAN_Z0 a -0.72)
const canOuter = makeFlatCanShape(BODY_R, HALF_Y);
const canInnerPath = new THREE.Path(makeFlatCanShape(BODY_R - WALL, HALF_Y - WALL).getPoints(28).reverse());
canOuter.holes.push(canInnerPath);
const shellGeo = new THREE.ExtrudeGeometry(canOuter, {
  depth: Math.abs(CAN_Z0) - WALL,
  bevelEnabled: false,
  curveSegments: 48,
});
shellGeo.translate(0, 0, CAN_Z0);
colBody.add(mats.steelCan, shellGeo);

// Cara delantera con dos ventanas arqueadas de ventilación y hueco central para cojinete
const frontShape = makeFlatCanShape(BODY_R, HALF_Y);
// Hueco central
const fCenter = new THREE.Path();
fCenter.absarc(0, 0, BORE_R, 0, Math.PI * 2, true);
frontShape.holes.push(fCenter);
// Dos ventanas curvas en la cara frontal (-X y +X)
for (const side of [-1, 1]) {
  const wPath = new THREE.Path();
  const aStart = side > 0 ? -0.45 : Math.PI - 0.45;
  const aEnd = side > 0 ? 0.45 : Math.PI + 0.45;
  wPath.absarc(0, 0, 5.2, aStart, aEnd, false);
  wPath.absarc(0, 0, 7.6, aEnd, aStart, true);
  wPath.closePath();
  frontShape.holes.push(wPath);
}
const frontGeo = new THREE.ExtrudeGeometry(frontShape, {
  depth: WALL - 0.14,
  bevelEnabled: true,
  bevelThickness: 0.14,
  bevelSize: 0.1,
  bevelSegments: 1,
  curveSegments: 24,
});
frontGeo.translate(0, 0, -WALL);
colBody.add(mats.steelCan, frontGeo);

// Ajuste exacto de la cara delantera a z = 0 (el bevelSize solo expande 0.1 en XY, compensamos)
// Dos ventanas laterales estampadas (hendiduras limpias sobre los dos planos Y = +-HALF_Y)
for (const sy of [-1, 1]) {
  const frame = cajaRedondeada(6.6, 0.14, 2.0, 0.08, 1);
  frame.translate(0, sy * (HALF_Y - 0.05), -12.0);
  colBody.add(mats.steelCan, frame);
  const slot = new THREE.BoxGeometry(5.6, 0.14, 1.3);
  slot.translate(0, sy * (HALF_Y - 0.02), -12.0);
  colBody.add(mats.cavityDark, slot);
}

// Pestañas de engaste del acero sobre la tapa blanca en z = -22.2
for (const sy of [-1, 1]) {
  const crimp = cajaRedondeada(4.8, 0.9, 1.3, 0.15, 1);
  crimp.translate(0, sy * (HALF_Y - 0.35), CAN_Z0 - 0.3);
  colBody.add(mats.steelCan, crimp);
}

// Núcleo oscuro interior (hueco en el centro para que el eje no choque)
const innerDarkShape = makeFlatCanShape(BODY_R - WALL - 0.25, HALF_Y - WALL - 0.25);
const innerHole = new THREE.Path();
innerHole.absarc(0, 0, BORE_R + 0.3, 0, Math.PI * 2, true);
innerDarkShape.holes.push(innerHole);
const innerDark = new THREE.ExtrudeGeometry(innerDarkShape, {
  depth: 19.2,
  bevelEnabled: false,
  curveSegments: 18,
});
innerDark.translate(0, 0, CAN_Z0 + 0.6);
colBody.add(mats.cavityDark, innerDark);

// Resalte delantero del cojinete (diámetro 6.1, alto 1.6 mm -> z = 0 a 1.6)
const bossGeo = revolucionZ(
  [
    [BOSS_R, 0.0],
    [BOSS_R, BOSS_H - 0.25],
    [BOSS_R - 0.25, BOSS_H],
    [BORE_R + 0.55, BOSS_H],
    [BORE_R + 0.55, 0.0],
  ],
  28
);
colBody.add(mats.steelCan, bossGeo);

// Casquillo de bronce del cojinete delantero (visible alrededor del eje)
const bushFront = revolucionZ(
  [
    [BORE_R + 0.52, 0.05],
    [BORE_R + 0.52, BOSS_H + 0.02],
    [BORE_R, BOSS_H + 0.02],
    [BORE_R, 0.05],
  ],
  24
);
colBody.add(mats.brassBushing, bushFront);

// Tapa trasera de plástico blanco (z = -25.0 a -21.8, encajada en la carcasa)
const capShape = makeFlatCanShape(BODY_R - WALL + 0.08, HALF_Y - WALL + 0.08);
const capHole = new THREE.Path();
capHole.absarc(0, 0, BORE_R, 0, Math.PI * 2, true);
capShape.holes.push(capHole);
const capGeo = new THREE.ExtrudeGeometry(capShape, {
  depth: 2.8,
  bevelEnabled: true,
  bevelThickness: 0.22,
  bevelSize: 0.14,
  bevelSegments: 1,
  curveSegments: 22,
});
capGeo.translate(0, 0, -BODY_L + 0.22);
colBody.add(mats.capWhite, capGeo);

// Borde perimetral escalonado de la tapa blanca
const capRim = makeFlatCanShape(BODY_R - 0.35, HALF_Y - 0.35);
const capRimHole = new THREE.Path();
capRimHole.absarc(0, 0, BORE_R + 0.4, 0, Math.PI * 2, true);
capRim.holes.push(capRimHole);
const capRimGeo = new THREE.ExtrudeGeometry(capRim, {
  depth: 1.5,
  bevelEnabled: true,
  bevelThickness: 0.12,
  bevelSize: 0.08,
  bevelSegments: 1,
  curveSegments: 22,
});
capRimGeo.translate(0, 0, -BODY_L + 0.12);
colBody.add(mats.capWhite, capRimGeo);

// Resalte trasero del cojinete en la tapa blanca (hasta z = -26.8)
const rearBoss = revolucionZ(
  [
    [BORE_R, -26.8],
    [2.55, -26.8],
    [2.85, -26.45],
    [2.85, -BODY_L + 0.2],
    [BORE_R, -BODY_L + 0.2],
  ],
  24
);
colBody.add(mats.capWhite, rearBoss);

// Pequeño casquillo de bronce trasero
const bushRear = revolucionZ(
  [
    [BORE_R, -26.85],
    [BORE_R + 0.45, -26.85],
    [BORE_R + 0.45, -25.4],
    [BORE_R, -25.4],
  ],
  20
);
colBody.add(mats.brassBushing, bushRear);

// Ranuras de ventilación moldeadas en la tapa trasera blanca + marca "+" junto a M2
for (const sy of [-4.2, 4.2]) {
  const vent = new THREE.BoxGeometry(4.8, 0.95, 0.18);
  vent.translate(0, sy, -BODY_L + 0.06);
  colBody.add(mats.cavityDark, vent);
}
const plusH = new THREE.BoxGeometry(1.8, 0.36, 0.22);
plusH.translate(6.6, -2.5, -BODY_L - 0.02);
colBody.add(mats.capWhite, plusH);
const plusV = new THREE.BoxGeometry(0.36, 1.8, 0.22);
plusV.translate(6.6, -2.5, -BODY_L - 0.02);
colBody.add(mats.capWhite, plusV);

// Dos lengüetas de cobre con agujero real en M1 (-7) y M2 (+7)
for (const tx of TAB_XS) {
  const tabW = 2.6;
  const tabH = TAB_Z_TOP - TAB_Z_BOT; // 5.0 mm
  const tabShape = new THREE.Shape();
  tabShape.moveTo(-tabW / 2, 0);
  tabShape.lineTo(tabW / 2, 0);
  tabShape.lineTo(tabW / 2, -tabH + 0.55);
  tabShape.lineTo(tabW / 2 - 0.55, -tabH);
  tabShape.lineTo(-tabW / 2 + 0.55, -tabH);
  tabShape.lineTo(-tabW / 2, -tabH + 0.55);
  tabShape.closePath();

  // Agujero pasante real para soldar cable
  const hole = new THREE.Path();
  hole.absarc(0, -3.55, 0.58, 0, Math.PI * 2, true);
  tabShape.holes.push(hole);

  const tabGeo = new THREE.ExtrudeGeometry(tabShape, {
    depth: 0.44,
    bevelEnabled: false,
    curveSegments: 12,
  });
  // Orientación: ancho en X, espesor en Y, largo en -Z
  tabGeo.rotateX(Math.PI / 2);
  tabGeo.translate(tx, 0.22, TAB_Z_TOP);
  colBody.add(mats.copperTab, tabGeo);
}

// ----------------------------------------------------------------------------
// 2. Nodo móvil: eje (eje entero z = -27.5 a +10.0, gira 360° en Z)
// ----------------------------------------------------------------------------
const colEje = crearColector();
const shaftGeo = revolucionZ(
  [
    [0.01, SHAFT_Z0],
    [SHAFT_R - 0.18, SHAFT_Z0],
    [SHAFT_R, SHAFT_Z0 + 0.22],
    [SHAFT_R, SHAFT_Z1 - 0.22],
    [SHAFT_R - 0.18, SHAFT_Z1],
    [0.01, SHAFT_Z1],
  ],
  24
);
colEje.add(mats.shaftSteel, shaftGeo);

// ----------------------------------------------------------------------------
// Escena y nodos según ficha.json
// ----------------------------------------------------------------------------
const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));
scene.add(colEje.buildGroup("eje"));

for (const [name, x] of [
  ["pin_M1", -7.0],
  ["pin_M2", 7.0],
]) {
  const n = new THREE.Object3D();
  n.name = name;
  n.position.set(x, 0, -28.5);
  scene.add(n);
}

const salida = new THREE.Object3D();
salida.name = "salida";
salida.position.set(0, 0, 10.0);
scene.add(salida);

const outPath = join(dir, "modelo.glb");
const bytes = await exportarGLB(scene, outPath);
console.log(`motor-130: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
