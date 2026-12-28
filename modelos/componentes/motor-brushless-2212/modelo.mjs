// modelos/componentes/motor-brushless-2212/modelo.mjs
// Motor brushless A2212 de rotor exterior con bobinas de cobre visibles, cruceta X y tres cables.
// Unidades: mm, +Z arriba, origen en centro de la cara inferior de la cruceta de montaje.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
  cilindro,
  cajaRedondeada,
  tuboCurvo,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

function cilindroZ(rTop, rBot, h, segs = 20) {
  const g = cilindro(rTop, rBot, h, segs);
  g.rotateX(Math.PI / 2);
  return g;
}

// ----------------------------------------------------------------------------
// Cotas (según ficha.json)
// ----------------------------------------------------------------------------
const BELL_R = 13.9; // Ø27.8 mm
const CROSS_T = 2.0; // z: 0 a 2
const BASE_Z0 = CROSS_T;
const BASE_Z1 = 7.4;
const STATOR_Z0 = 8.4;
const STATOR_Z1 = 20.4;
const BELL_Z0 = 7.8;
const BELL_Z1 = 27.0;
const SHAFT_R = 3.17 / 2; // 1.585 mm
const SHAFT_Z1 = 41.5;

const PIN_XS = [-6.5, 0.0, 6.5];
const PIN_NAMES = ["U", "V", "W"];
const PIN_TIP_Y = -35.0;
const PIN_Z = 4.0;

// ----------------------------------------------------------------------------
// Materiales (10 en total, <= 12)
// ----------------------------------------------------------------------------
const mats = {
  goldBell: new THREE.MeshStandardMaterial({
    name: "goldBell",
    color: 0xd49b2c, // anodizado oro clásico del 2212
    roughness: 0.28,
    metalness: 0.86,
  }),
  statorDark: new THREE.MeshStandardMaterial({
    name: "statorDark",
    color: 0x262a31, // base anodizada oscura y núcleo laminado
    roughness: 0.44,
    metalness: 0.65,
  }),
  copperCoil: new THREE.MeshStandardMaterial({
    name: "copperCoil",
    color: 0xc86428, // hilo de cobre esmaltado
    roughness: 0.26,
    metalness: 0.9,
  }),
  shaftSteel: new THREE.MeshStandardMaterial({
    name: "shaftSteel",
    color: 0xd8dee6,
    roughness: 0.16,
    metalness: 0.94,
  }),
  aluminumCross: new THREE.MeshStandardMaterial({
    name: "aluminumCross",
    color: 0xc4cad2,
    roughness: 0.3,
    metalness: 0.86,
  }),
  brassBullet: new THREE.MeshStandardMaterial({
    name: "brassBullet",
    color: 0xdcb040,
    roughness: 0.22,
    metalness: 0.92,
  }),
  wireRed: new THREE.MeshStandardMaterial({
    name: "wireRed",
    color: 0xc8322c,
    roughness: 0.56,
    metalness: 0.04,
  }),
  wireYellow: new THREE.MeshStandardMaterial({
    name: "wireYellow",
    color: 0xdcb428,
    roughness: 0.56,
    metalness: 0.04,
  }),
  wireBlack: new THREE.MeshStandardMaterial({
    name: "wireBlack",
    color: 0x1a1d22,
    roughness: 0.66,
    metalness: 0.03,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x101317,
    roughness: 0.88,
    metalness: 0.12,
  }),
};

// ----------------------------------------------------------------------------
// 1. Nodo fijo: body (cruceta X + base + estator + 12 bobinas + 3 cables)
// ----------------------------------------------------------------------------
const colBody = crearColector();

// --- 1a. Cruceta de montaje X (4 brazos a 45° con agujeros M3 reales en r = 15 mm) ---
const centerDisc = cilindroZ(11.0, 11.0, CROSS_T, 28);
centerDisc.translate(0, 0, CROSS_T / 2);
colBody.add(mats.aluminumCross, centerDisc);

const holeAngles = [Math.PI / 4, (3 * Math.PI) / 4, (5 * Math.PI) / 4, (7 * Math.PI) / 4];
for (const a of holeAngles) {
  // Brazo con ranura/agujero real en extremo
  const arm = new THREE.Shape();
  arm.moveTo(4.0, -4.4);
  arm.lineTo(15.2, -3.6);
  arm.absarc(15.0, 0, 3.6, -Math.PI / 2, Math.PI / 2, false);
  arm.lineTo(4.0, 4.4);
  arm.closePath();

  const h = new THREE.Path();
  h.absarc(15.0, 0, 1.65, 0, Math.PI * 2, true); // M3
  arm.holes.push(h);

  const armGeo = new THREE.ExtrudeGeometry(arm, {
    depth: CROSS_T - 0.18,
    bevelEnabled: true,
    bevelSize: 0.09,
    bevelThickness: 0.09,
    bevelSegments: 1,
    curveSegments: 18,
  });
  armGeo.translate(0, 0, 0.09);
  armGeo.rotateZ(a);
  colBody.add(mats.aluminumCross, armGeo);
}

// --- 1b. Base fija del estator (z = 2.0 a 7.4) ---
const baseProf = [
  [0.01, BASE_Z0],
  [BELL_R - 0.8, BASE_Z0],
  [BELL_R - 0.4, BASE_Z0 + 1.2],
  [BELL_R - 0.4, BASE_Z1 - 0.4],
  [BELL_R - 1.2, BASE_Z1],
  [9.8, BASE_Z1],
  [9.8, BASE_Z1 + 1.4],
  [0.01, BASE_Z1 + 1.4],
];
colBody.add(mats.statorDark, revolucionZ(baseProf, 36));

// 4 tornillos de anclaje del motor a la cruceta visibles en el escalón
for (const a of [0, Math.PI / 2, Math.PI, (3 * Math.PI) / 2]) {
  const sc = cilindroZ(1.3, 1.3, 0.6, 12);
  sc.translate(Math.cos(a) * 8.2, Math.sin(a) * 8.2, BASE_Z0 + 0.3);
  colBody.add(mats.shaftSteel, sc);
}

// --- 1c. Estator de 12 polos con bobinas de cobre esmaltado visibles ---
const statorCore = cilindroZ(7.2, 7.2, STATOR_Z1 - STATOR_Z0, 24);
statorCore.translate(0, 0, (STATOR_Z0 + STATOR_Z1) / 2);
colBody.add(mats.statorDark, statorCore);

// 12 bobinas radiales de cobre (algo más salientes para leerse mejor de lado y desde arriba)
const poles = 12;
for (let i = 0; i < poles; i++) {
  const a = (i * Math.PI * 2) / poles;
  const coil = cajaRedondeada(4.5, 3.05, 10.6, 0.45, 2);
  coil.translate(8.7, 0, (STATOR_Z0 + STATOR_Z1) / 2);
  coil.rotateZ(a);
  colBody.add(mats.copperCoil, coil);

  // Cabeza de polo de hierro laminado en el extremo radial de cada bobina
  const tip = new THREE.BoxGeometry(0.9, 3.4, 9.6);
  tip.translate(10.95, 0, (STATOR_Z0 + STATOR_Z1) / 2);
  tip.rotateZ(a);
  colBody.add(mats.statorDark, tip);
}

// Detalle en la cara inferior de la cruceta: rebaje central + 4 cabezas de tornillo de anclaje (al ras z=0)
const botRecess = cilindroZ(3.4, 3.4, 0.08, 20);
botRecess.translate(0, 0, 0.02);
colBody.add(mats.cavityDark, botRecess);
const botClip = cilindroZ(1.6, 1.6, 0.12, 14);
botClip.translate(0, 0, 0.04);
colBody.add(mats.shaftSteel, botClip);
for (const a of [0, Math.PI / 2, Math.PI, (3 * Math.PI) / 2]) {
  const bs = cilindroZ(1.45, 1.45, 0.08, 12);
  bs.translate(Math.cos(a) * 8.2, Math.sin(a) * 8.2, 0.02);
  colBody.add(mats.shaftSteel, bs);
}

// --- 1d. Salida de cables en -Y + 3 cables de silicona con conector bala de 3,5 mm ---
const grommet = cajaRedondeada(10.4, 4.2, 3.6, 0.4, 1);
grommet.translate(0, -12.6, 4.2);
colBody.add(mats.statorDark, grommet);

const wireMats = [mats.wireRed, mats.wireYellow, mats.wireBlack];
for (let i = 0; i < 3; i++) {
  const wx = PIN_XS[i];
  const pts = [
    [wx * 0.45, -13.4, 4.2],
    [wx * 0.8, -19.5, 4.8],
    [wx, -26.5, 4.0],
    [wx, -30.5, PIN_Z],
  ];
  const cable = tuboCurvo(pts, 1.05, 16, 12);
  colBody.add(wireMats[i], cable);

  // Termorretráctil negro antes del conector bala
  const shrink = cilindro(1.38, 1.38, 3.0, 14);
  shrink.translate(wx, -30.8, PIN_Z);
  colBody.add(mats.wireBlack, shrink);

  // Conector bala dorado 3.5 mm hueco llegando exactamente a PIN_TIP_Y (-35.0)
  const bullet = cilindro(1.72, 1.72, 4.4, 16);
  bullet.translate(wx, -32.8, PIN_Z);
  colBody.add(mats.brassBullet, bullet);
  const bulletHole = cilindro(0.95, 0.95, 0.4, 12);
  bulletHole.translate(wx, PIN_TIP_Y + 0.12, PIN_Z);
  colBody.add(mats.cavityDark, bulletHole);
}

// ----------------------------------------------------------------------------
// 2. Nodo móvil: rotor (campana exterior dorada + anillo magnético + radios + eje)
// ----------------------------------------------------------------------------
const colRotor = crearColector();

// Anillo cilíndrico exterior de la campana dorada (ventana inferior más abierta para ver bobinas)
const bellWallProf = [
  [BELL_R - 1.1, BELL_Z0 + 4.3],
  [BELL_R, BELL_Z0 + 4.3],
  [BELL_R, BELL_Z1 - 2.0],
  [BELL_R - 1.8, BELL_Z1],
  [BELL_R - 2.4, BELL_Z1],
  [BELL_R - 2.4, BELL_Z1 - 1.4],
  [BELL_R - 1.1, BELL_Z1 - 2.2],
  [BELL_R - 1.1, BELL_Z0 + 4.3],
];
colRotor.add(mats.goldBell, revolucionZ(bellWallProf, 40));

// Anillo de imanes de neodimio en el borde interior de la campana
const magRing = revolucionZ(
  [
    [BELL_R - 2.05, BELL_Z0 + 4.4],
    [BELL_R - 1.15, BELL_Z0 + 4.4],
    [BELL_R - 1.15, BELL_Z1 - 3.0],
    [BELL_R - 2.05, BELL_Z1 - 3.0],
    [BELL_R - 2.05, BELL_Z0 + 4.4],
  ],
  36
);
colRotor.add(mats.cavityDark, magRing);

// Tapa superior de la campana con 6 ventanas radiales para ver el bobinado de cobre
const topShape = new THREE.Shape();
topShape.absarc(0, 0, BELL_R - 1.5, 0, Math.PI * 2, false);
for (let i = 0; i < 6; i++) {
  const a0 = (i * Math.PI) / 3 + 0.16;
  const a1 = a0 + Math.PI / 3 - 0.32;
  const win = new THREE.Path();
  win.absarc(0, 0, 5.2, a0, a1, false);
  win.absarc(0, 0, 10.6, a1, a0, true);
  win.closePath();
  topShape.holes.push(win);
}
const topGeo = new THREE.ExtrudeGeometry(topShape, {
  depth: 1.5,
  bevelEnabled: true,
  bevelSize: 0.16,
  bevelThickness: 0.16,
  bevelSegments: 1,
  curveSegments: 24,
});
topGeo.translate(0, 0, BELL_Z1 - 1.55);
colRotor.add(mats.goldBell, topGeo);

// Cubo central superior + rodamiento plateado
const hub = revolucionZ(
  [
    [SHAFT_R, BELL_Z1 - 1.2],
    [4.8, BELL_Z1 - 1.2],
    [4.8, BELL_Z1 + 0.8],
    [3.8, BELL_Z1 + 1.5],
    [SHAFT_R, BELL_Z1 + 1.5],
  ],
  28
);
colRotor.add(mats.goldBell, hub);

// Collarín / circlip en la base del eje
const shaftCollar = cilindroZ(SHAFT_R + 0.9, SHAFT_R + 0.9, 1.1, 20);
shaftCollar.translate(0, 0, BELL_Z1 + 1.9);
colRotor.add(mats.cavityDark, shaftCollar);

// Eje de acero endurecido Ø3.17 mm saliendo hacia +Z
const shaftProf = [
  [0.01, BELL_Z1 - 1.0],
  [SHAFT_R, BELL_Z1 - 1.0],
  [SHAFT_R, SHAFT_Z1 - 0.35],
  [SHAFT_R - 0.32, SHAFT_Z1],
  [0.01, SHAFT_Z1],
];
colRotor.add(mats.shaftSteel, revolucionZ(shaftProf, 24));

// ----------------------------------------------------------------------------
// 3. Exportar GLB
// ----------------------------------------------------------------------------
const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));
scene.add(colRotor.buildGroup("rotor"));

for (let i = 0; i < 3; i++) {
  const n = new THREE.Object3D();
  n.name = "pin_" + PIN_NAMES[i];
  n.position.set(PIN_XS[i], PIN_TIP_Y, PIN_Z);
  scene.add(n);
}

const salida = new THREE.Object3D();
salida.name = "salida";
salida.position.set(0, 0, SHAFT_Z1);
scene.add(salida);

for (let i = 0; i < holeAngles.length; i++) {
  const a = holeAngles[i];
  const mk = new THREE.Object3D();
  mk.name = "tornillo_" + (i + 1);
  mk.position.set(+(Math.cos(a) * 15.0).toFixed(2), +(Math.sin(a) * 15.0).toFixed(2), CROSS_T);
  scene.add(mk);
}

const bytes = await exportarGLB(scene, join(dir, "modelo.glb"));
console.log(`motor-brushless-2212: ${(bytes / 1024).toFixed(1)} kB`);
