// Motor paso a paso unipolar 28BYJ-48 de 5 V con reductora, orejas y conector de 5 hilos.
// Uso: node modelos/componentes/paso-a-paso-28byj48/modelo.mjs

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

const outDir = dirname(fileURLToPath(import.meta.url));
const outPath = join(outDir, "modelo.glb");

// Materiales (11 mallas totales <= 12)
const mats = {
  steelCase: new THREE.MeshStandardMaterial({
    name: "steelCase",
    color: 0xbac0c8, // Chapa cincada/niquelada satinada
    roughness: 0.30,
    metalness: 0.88,
  }),
  brassShaft: new THREE.MeshStandardMaterial({
    name: "brassShaft",
    color: 0xc8a14c, // Eje de latón
    roughness: 0.25,
    metalness: 0.90,
  }),
  blueCover: new THREE.MeshStandardMaterial({
    name: "blueCover",
    color: 0x165f9e, // Tapa azul clásica de cables
    roughness: 0.45,
    metalness: 0.04,
  }),
  plugWhite: new THREE.MeshStandardMaterial({
    name: "plugWhite",
    color: 0xe2e4e6, // Conector JST-XH blanco
    roughness: 0.56,
    metalness: 0.02,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x14171c, // Ranuras, cavidades y marca interior
    roughness: 0.85,
    metalness: 0.08,
  }),
  solderSilver: new THREE.MeshStandardMaterial({
    name: "solderSilver",
    color: 0xd0d4da, // Terminales metálicos crimpados
    roughness: 0.20,
    metalness: 0.92,
  }),
  wireBlue: new THREE.MeshStandardMaterial({
    name: "wireBlue",
    color: 0x1d68b8,
    roughness: 0.52,
    metalness: 0.02,
  }),
  wirePink: new THREE.MeshStandardMaterial({
    name: "wirePink",
    color: 0xd9739c,
    roughness: 0.52,
    metalness: 0.02,
  }),
  wireYellow: new THREE.MeshStandardMaterial({
    name: "wireYellow",
    color: 0xd9b326,
    roughness: 0.52,
    metalness: 0.02,
  }),
  wireOrange: new THREE.MeshStandardMaterial({
    name: "wireOrange",
    color: 0xd96b27,
    roughness: 0.52,
    metalness: 0.02,
  }),
  wireRed: new THREE.MeshStandardMaterial({
    name: "wireRed",
    color: 0xc42b2b,
    roughness: 0.52,
    metalness: 0.02,
  }),
};

const bodyCol = crearColector();
const shaftCol = crearColector();

// 1. Carcasa cilíndrica principal (Ø28 mm, alto 19 mm, z = 0..19)
const R = 14.0;
const H = 19.0;
const caseProfile = [
  [0.01, 0.0],
  [R - 1.1, 0.0],
  [R - 0.35, 0.45],
  [R, 1.05],
  [R, H - 0.8],
  [R - 0.35, H - 0.8],
  [R - 0.35, H - 0.35],
  [R, H - 0.35],
  [R, H],
  [R - 0.45, H],
  [0.01, H],
];
bodyCol.add(mats.steelCase, revolucionZ(caseProfile, 48));

// Reborde oscuro de la junta de tapa frontal (z = 18.2..18.65)
const seamGeo = new THREE.CylinderGeometry(R - 0.02, R - 0.02, 0.32, 48, 1, true);
seamGeo.rotateX(Math.PI / 2);
seamGeo.translate(0, 0, H - 0.58);
bodyCol.add(mats.cavityDark, seamGeo);

// Anillo y hueco de centrado trasero (cojinete posterior) más sutiles
const backRing = new THREE.TorusGeometry(10.6, 0.12, 8, 44);
backRing.translate(0, 0, 0.01);
bodyCol.add(mats.cavityDark, backRing);

const backGroove = new THREE.RingGeometry(4.55, 4.9, 32);
backGroove.rotateX(Math.PI);
backGroove.translate(0, 0, -0.01);
bodyCol.add(mats.cavityDark, backGroove);

// Casquillo central trasero brillante
const backHub = cilindro(4.45, 4.45, 0.35, "z", 32);
backHub.translate(0, 0, -0.17);
bodyCol.add(mats.steelCase, backHub);

// Pequeño rebaje central en la tapa trasera
const backDimple = cilindro(1.3, 1.3, 0.1, "z", 20);
backDimple.translate(0, 0, -0.35);
bodyCol.add(mats.cavityDark, backDimple);

// 2. Orejas de montaje estampadas en la cara frontal (z = 18.2..19.0)
// Distancia entre agujeros: 35 mm (x = ±17.5 mm), Ø agujero = 4.2 mm (r = 2.1 mm)
function addMountingEar(side) {
  const sx = side; // -1 o +1
  const earShape = new THREE.Shape();
  if (sx > 0) {
    earShape.moveTo(12.2, -3.6);
    earShape.lineTo(17.5, -3.6);
    earShape.absarc(17.5, 0, 3.6, -Math.PI / 2, Math.PI / 2, false);
    earShape.lineTo(12.2, 3.6);
  } else {
    earShape.moveTo(-12.2, 3.6);
    earShape.lineTo(-17.5, 3.6);
    earShape.absarc(-17.5, 0, 3.6, Math.PI / 2, (3 * Math.PI) / 2, false);
    earShape.lineTo(-12.2, -3.6);
  }
  earShape.closePath();

  const hole = new THREE.Path();
  hole.absarc(sx * 17.5, 0, 2.1, 0, Math.PI * 2, true);
  earShape.holes.push(hole);

  const earGeo = new THREE.ExtrudeGeometry(earShape, {
    depth: 0.8,
    bevelEnabled: false,
    curveSegments: 24,
  });
  earGeo.translate(0, 0, H - 0.8);
  bodyCol.add(mats.steelCase, earGeo);

  // Pequeño anillo oscuro en el canto del taladro
  const ring = new THREE.TorusGeometry(2.1, 0.07, 6, 20);
  ring.translate(sx * 17.5, 0, H);
  bodyCol.add(mats.cavityDark, ring);
}
addMountingEar(-1);
addMountingEar(1);

// 3. Dos pestañas de cierre laterales (en la junta de la carcasa)
for (const side of [-1, 1]) {
  const tab = cajaRedondeada(1.2, 2.4, 1.4, 0.12, 1);
  tab.translate(side * 13.7, -4.5, H - 2.1);
  bodyCol.add(mats.steelCase, tab);
}

// 4. Casquillo de salida desplazado en Y = +8 mm (Ø9 mm, alto 1.5 mm)
const bossProfile = [
  [4.5, H - 0.02],
  [4.5, H + 1.25],
  [4.25, H + 1.5],
  [2.95, H + 1.5],
  [2.95, H + 0.4],
  [2.7, H + 0.4],
  [2.7, H + 1.48],
];
const bossGeo = revolucionZ(bossProfile, 32);
bossGeo.translate(0, 8.0, 0);
bodyCol.add(mats.steelCase, bossGeo);

// Aro oscuro de holgura entre casquillo y eje
const collarGap = new THREE.RingGeometry(2.55, 2.95, 28);
collarGap.translate(0, 8.0, H + 1.505);
bodyCol.add(mats.cavityDark, collarGap);

// 5. Cuatro remaches/puntos de soldadura pequeños en la tapa frontal
for (const [rx, ry] of [
  [-9.5, 6.2],
  [9.5, 6.2],
  [-8.0, -7.8],
  [8.0, -7.8],
]) {
  const dimple = cilindro(1.0, 1.0, 0.28, "z", 16);
  dimple.translate(rx, ry, H + 0.08);
  bodyCol.add(mats.steelCase, dimple);
}

// 6. Tapa azul de plástico para salida de cables (en -Y)
const coverW = 14.6;
const coverD = 6.2; // entra dentro del cilindro hasta y = -10.8 y sale hasta y = -17.0
const coverH = 16.8;
const cover = cajaRedondeada(coverW, coverD, coverH, 0.35, 1);
cover.translate(0, -13.9, 9.2);
bodyCol.add(mats.blueCover, cover);

// Marco escalonado en la cara exterior de la tapa azul
const coverPanel = cajaRedondeada(coverW - 2.6, 0.55, coverH - 3.6, 0.2, 1);
coverPanel.translate(0, -17.02, 10.2);
bodyCol.add(mats.blueCover, coverPanel);

// Dos costillas/ranuras de sujeción de la tapa azul
for (const sx of [-6.0, 6.0]) {
  const rib = cajaRedondeada(1.0, 0.9, coverH - 2.0, 0.15, 1);
  rib.translate(sx, -16.8, 9.2);
  bodyCol.add(mats.blueCover, rib);
}

// Pequeña pestaña superior de enganche de la tapa azul
const topClip = cajaRedondeada(7.2, 1.8, 0.9, 0.15, 1);
topClip.translate(0, -15.6, 17.85);
bodyCol.add(mats.blueCover, topClip);

// Boquilla pasacables inferior en la tapa azul (donde nacen los 5 hilos)
const strainRelief = cajaRedondeada(11.6, 2.2, 4.2, 0.25, 1);
strainRelief.translate(0, -16.8, 3.6);
bodyCol.add(mats.blueCover, strainRelief);

// Hueco oscuro bajo la boquilla
const holeBox = new THREE.BoxGeometry(10.0, 0.4, 2.0);
holeBox.translate(0, -17.75, 3.6);
bodyCol.add(mats.cavityDark, holeBox);

// 7. Cables de colores (5 hilos: Azul, Rosa, Amarillo, Naranja, Rojo)
const wireDefs = [
  { name: "AZUL", x: -5.08, xStart: -3.6, mat: mats.wireBlue },
  { name: "ROSA", x: -2.54, xStart: -1.8, mat: mats.wirePink },
  { name: "AMARILLO", x: 0.0, xStart: 0.0, mat: mats.wireYellow },
  { name: "NARANJA", x: 2.54, xStart: 1.8, mat: mats.wireOrange },
  { name: "ROJO", x: 5.08, xStart: 3.6, mat: mats.wireRed },
];

for (const w of wireDefs) {
  const curve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(w.xStart, -17.4, 3.6),
    new THREE.Vector3(w.xStart * 1.15, -22.5, 3.2),
    new THREE.Vector3(w.x * 0.95, -28.0, 3.5),
    new THREE.Vector3(w.x, -33.2, 4.0),
  ]);
  const tube = new THREE.TubeGeometry(curve, 18, 0.62, 8, false);
  bodyCol.add(w.mat, tube);
}

// 8. Conector blanco JST-XH de 5 pines (y = -32.8 a -42.0)
const plugW = 15.0;
const plugL = 9.2;
const plugH = 5.4;
const plugZ = 4.0;
const plugYCenter = -37.4;

const plugShell = cajaRedondeada(plugW, plugL, plugH, 0.25, 1);
plugShell.translate(0, plugYCenter, plugZ);
bodyCol.add(mats.plugWhite, plugShell);

// Dos guías/lengüetas en la cara superior del conector (entre las ventanas, sin solapar)
for (const sx of [-3.81, 3.81]) {
  const latch = cajaRedondeada(0.9, 6.2, 0.72, 0.1, 1);
  latch.translate(sx, plugYCenter - 0.6, plugZ + plugH / 2 + 0.34);
  bodyCol.add(mats.plugWhite, latch);
}

// Pestaña de retención central trasera
const backLip = cajaRedondeada(plugW + 0.5, 1.2, plugH + 0.4, 0.15, 1);
backLip.translate(0, -33.1, plugZ);
bodyCol.add(mats.plugWhite, backLip);

// 5 cavidades frontales del conector y 5 terminales metálicos visibles en y = -42.0
for (const w of wireDefs) {
  // Fondo oscuro de la boca (retranqueado para dejar ver el terminal metálico)
  const cav = new THREE.BoxGeometry(1.65, 0.35, 2.1);
  cav.translate(w.x, -41.92, plugZ);
  bodyCol.add(mats.cavityDark, cav);

  // Terminal metálico crimpado con contacto expuesto justo en pin_NOMBRE (y = -42.0, z = 4.0)
  const term = new THREE.BoxGeometry(0.9, 0.6, 0.9);
  term.translate(w.x, -41.75, plugZ);
  bodyCol.add(mats.solderSilver, term);
  const contactPin = new THREE.CylinderGeometry(0.32, 0.32, 0.55, 8);
  contactPin.translate(w.x, -42.0, plugZ);
  bodyCol.add(mats.solderSilver, contactPin);

  // Pequeña ventana de trinquete superior centrada sobre cada contacto
  const win = new THREE.BoxGeometry(1.0, 1.8, 0.25);
  win.translate(w.x, -38.7, plugZ + plugH / 2 - 0.02);
  bodyCol.add(mats.cavityDark, win);
}

// 9. Eje móvil de doble plano (nodo "eje" en [0, 8, 20.55])
const shaftCollar = cilindro(2.48, 2.48, 2.4, "z", 28);
shaftCollar.translate(0, 0, 1.2);
shaftCol.add(mats.brassShaft, shaftCollar);

// Sección de doble plano (Ø5 mm recortado a 3.0 mm entrecaras)
const dShape = new THREE.Shape();
const sr = 2.48;
const halfFlat = 1.5;
const ang = Math.asin(halfFlat / sr);
dShape.absarc(0, 0, sr, -ang, ang, false);
dShape.absarc(0, 0, sr, Math.PI - ang, Math.PI + ang, false);
dShape.closePath();

const flatLen = 5.6;
const flatGeo = new THREE.ExtrudeGeometry(dShape, {
  depth: flatLen,
  bevelEnabled: true,
  bevelSize: 0.14,
  bevelThickness: 0.14,
  bevelSegments: 1,
  curveSegments: 24,
});
flatGeo.translate(0, 0, 2.4);
shaftCol.add(mats.brassShaft, flatGeo);

// Marca de centro en la punta del eje
const shaftCenter = cilindro(0.55, 0.55, 0.08, "z", 16);
shaftCenter.translate(0, 0, 2.4 + flatLen + 0.14);
shaftCol.add(mats.cavityDark, shaftCenter);

// Construir escena y exportar GLB
const root = new THREE.Group();
root.name = "paso_a_paso_28byj48";

root.add(bodyCol.buildGroup("body", [0, 0, 0]));
root.add(shaftCol.buildGroup("eje", [0, 8, 20.55]));

// Nodos vacíos para pines
for (const w of wireDefs) {
  const pinNode = new THREE.Object3D();
  pinNode.name = "pin_" + w.name;
  pinNode.position.set(w.x, -42.0, plugZ);
  root.add(pinNode);
}

// Marcas de tornillos de montaje
for (const [name, x] of [
  ["tornillo_1", -17.5],
  ["tornillo_2", 17.5],
]) {
  const mark = new THREE.Object3D();
  mark.name = name;
  mark.position.set(x, 0, H);
  root.add(mark);
}

await exportarGLB(root, outPath);
console.log("Exportado:", outPath);
