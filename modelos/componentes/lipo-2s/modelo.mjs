// modelos/componentes/lipo-2s/modelo.mjs
// Batería LiPo 2S (7.4 V, dos celdas en serie) con cables de potencia + conector tipo XT60
// y cables de equilibrado + conector JST-XH de 3 pines (paso 2.5 mm).
// Unidades: mm, +Z arriba, origen en el centro de la base (z = 0).

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  rectRedondeado,
  cilindro,
  cajaRedondeada,
  tuboCurvo,
  addSerigrafia,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const OUT = dirname(fileURLToPath(import.meta.url));

const L = 70.0; // x: -35 a +35
const W = 35.0; // y: -17.5 a +17.5
const H = 15.0; // z: 0 a 15.0

const mats = {
  shrinkBlue: new THREE.MeshStandardMaterial({
    name: "shrinkBlue",
    color: 0x1a4b84,
    roughness: 0.38,
    metalness: 0.08,
  }),
  kaptonAmber: new THREE.MeshStandardMaterial({
    name: "kaptonAmber",
    color: 0xc27b19,
    roughness: 0.30,
    metalness: 0.14,
  }),
  labelDark: new THREE.MeshStandardMaterial({
    name: "labelDark",
    color: 0x1c2128,
    roughness: 0.56,
    metalness: 0.04,
  }),
  silkWhite: new THREE.MeshStandardMaterial({
    name: "silkWhite",
    color: 0xe6e8eb,
    roughness: 0.54,
    metalness: 0.02,
  }),
  xtYellow: new THREE.MeshStandardMaterial({
    name: "xtYellow",
    color: 0xd9a61a,
    roughness: 0.44,
    metalness: 0.03,
  }),
  jstWhite: new THREE.MeshStandardMaterial({
    name: "jstWhite",
    color: 0xe2e4e6,
    roughness: 0.52,
    metalness: 0.02,
  }),
  wireRed: new THREE.MeshStandardMaterial({
    name: "wireRed",
    color: 0xb62624,
    roughness: 0.50,
    metalness: 0.04,
  }),
  wireBlack: new THREE.MeshStandardMaterial({
    name: "wireBlack",
    color: 0x14171b,
    roughness: 0.58,
    metalness: 0.04,
  }),
  brass: new THREE.MeshStandardMaterial({
    name: "brass",
    color: 0xc99c3e,
    roughness: 0.24,
    metalness: 0.90,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x101317,
    roughness: 0.88,
    metalness: 0.08,
  }),
  foilSilver: new THREE.MeshStandardMaterial({
    name: "foilSilver",
    color: 0xc4c9d0,
    roughness: 0.30,
    metalness: 0.84,
  }),
};

const col = crearColector();

function addCaja(mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// Dos celdas apiladas (pouch) con funda termorretráctil azul (z = 0.0 a 14.9 mm)
const cellH = 7.4;
for (let i = 0; i < 2; i++) {
  const cz = i === 0 ? 3.7 : 11.1;
  addCaja(mats.shrinkBlue, L, W, cellH, 0, 0, cz, 1.8, 3);
}
// Costura / solape fino del termorretráctil alrededor del paquete
const bandGeo = new THREE.ExtrudeGeometry(rectRedondeado(L - 0.8, W + 0.25, 2.0), {
  depth: 0.8,
  bevelEnabled: false,
  curveSegments: 14,
});
bandGeo.translate(0, 0, 7.1);
col.add(mats.shrinkBlue, bandGeo);

// Cinta de Kapton ámbar en el extremo de salida de lengüetas (-X) y protector trasero en +X
addCaja(mats.kaptonAmber, 8.2, W + 0.35, H - 0.6, -L / 2 + 4.0, 0, H / 2, 0.8, 2);
// Borde plegado metálico plateado asomando levemente por -X bajo la cinta Kapton
addCaja(mats.foilSilver, 1.4, W - 4.0, H - 3.6, -L / 2 - 0.3, 0, H / 2, 0.3, 1);

// Tapón final termorretráctil en +X con ligera pestaña
addCaja(mats.shrinkBlue, 1.6, W - 1.2, H - 1.6, L / 2 + 0.2, 0, H / 2, 0.6, 2);

// Franja/etiqueta oscura técnica superior (sin marcas comerciales) con fino marco blanco
addCaja(mats.labelDark, 43.0, 23.0, 0.12, 3.0, 0, H - 0.06, 0.05, 1);
for (const [dx, dy, ox, oy] of [
  [41.4, 0.35, 3.0, 10.7],
  [41.4, 0.35, 3.0, -10.7],
  [0.35, 21.75, -17.7, 0],
  [0.35, 21.75, 23.7, 0],
]) {
  addCaja(mats.silkWhite, dx, dy, 0.05, ox, oy, H + 0.02);
}

// Serigrafía técnica blanca legible sobre la etiqueta superior
addSerigrafia(col, mats.silkWhite, "7.4V 2S LIPO", { x: 3.0, y: 5.0, z: H + 0.03, height: 3.6, stroke: 0.44, thick: 0.06, align: "center" });
addSerigrafia(col, mats.silkWhite, "1000MAH 7.4WH", { x: 3.0, y: -0.6, z: H + 0.03, height: 2.2, stroke: 0.28, thick: 0.06, align: "center" });
addSerigrafia(col, mats.silkWhite, "MAX 8.4V CHG 1C", { x: 3.0, y: -6.0, z: H + 0.03, height: 1.8, stroke: 0.22, thick: 0.06, align: "center" });

// Cables de potencia (gruesos, salida -X) hacia conector tipo XT60
const pwrRedPts = [
  [-L / 2 - 0.5, -10.5, 6.2],
  [-41.0, -10.5, 5.8],
  [-45.0, -9.4, 5.3],
  [-48.0, -9.1, 5.2],
];
col.add(mats.wireRed, tuboCurvo(pwrRedPts, 1.55, 18, 10));

const pwrBlkPts = [
  [-L / 2 - 0.5, -3.5, 6.2],
  [-41.0, -3.5, 5.8],
  [-45.0, -2.2, 5.3],
  [-48.0, -1.9, 5.2],
];
col.add(mats.wireBlack, tuboCurvo(pwrBlkPts, 1.55, 18, 10));

// Collarines termorretráctiles detrás del conector XT60
for (const [py, mat] of [[-9.1, mats.wireRed], [-1.9, mats.wireBlack]]) {
  const heat = cilindro(2.3, 2.3, 3.8, "x", 14);
  heat.translate(-47.4, py, 5.2);
  col.add(mat, heat);
}

// Conector tipo XT60 (amarillo, forma en D polarizada: chaflanes en el lado -Y)
// x de -63.2 a -48.4 (largo 14.8 mm), y de -13.4 a +2.4 (ancho 15.8 mm), z de 1.1 a 9.3 (alto 8.2 mm)
// En ExtrudeGeometry, rotateY(-PI/2) mapea X_s -> +Z, Y_s -> +Y, Z_s -> -X.
const xtShape = new THREE.Shape();
const yMin = -13.4, yMax = 2.4, zMin = 1.1, zMax = 9.3;
xtShape.moveTo(zMin, yMin + 2.0);
xtShape.lineTo(zMin, yMax);
xtShape.lineTo(zMax, yMax);
xtShape.lineTo(zMax, yMin + 2.0);
xtShape.lineTo(zMax - 2.0, yMin);
xtShape.lineTo(zMin + 2.0, yMin);
xtShape.closePath();

const xtGeo = new THREE.ExtrudeGeometry(xtShape, {
  depth: 14.8,
  bevelEnabled: true,
  bevelThickness: 0.25,
  bevelSize: 0.2,
  bevelSegments: 1,
});
xtGeo.rotateY(-Math.PI / 2);
xtGeo.translate(-48.4, 0, 0);
col.add(mats.xtYellow, xtGeo);

// Cavidades frontales oscuras y casquillos de latón para POS (-9.1) y NEG (-1.9)
for (const [py, label] of [[-9.1, "+"], [-1.9, "-"]]) {
  const cav = cilindro(2.6, 2.6, 3.8, "x", 16);
  cav.translate(-61.55, py, 5.2);
  col.add(mats.cavityDark, cav);

  const socket = cilindro(2.15, 2.15, 4.2, "x", 16);
  socket.translate(-61.2, py, 5.2);
  col.add(mats.brass, socket);

  const hole = cilindro(1.18, 1.18, 3.6, "x", 14);
  hole.translate(-61.56, py, 5.2);
  col.add(mats.cavityDark, hole);

  // Marca '+' y '-' moldeada en la parte superior del XT60
  addSerigrafia(col, mats.labelDark, label, { x: -55.0, y: py, z: 9.54, height: 2.8, stroke: 0.42, thick: 0.08, align: "center" });
}

// Cables de equilibrado (3 hilos finos: negro B0, blanco B1, rojo B2)
const balDefs = [
  { y0: 5.5, y1: 6.5, mat: mats.wireBlack },
  { y0: 9.0, y1: 9.0, mat: mats.jstWhite },
  { y0: 12.5, y1: 11.5, mat: mats.wireRed },
];
for (const b of balDefs) {
  const pts = [
    [-L / 2 - 0.5, b.y0, 8.6],
    [-41.5, b.y0, 6.8],
    [-47.5, b.y1, 4.8],
    [-52.0, b.y1, 4.2],
  ];
  col.add(b.mat, tuboCurvo(pts, 0.72, 16, 8));
}

// Conector de equilibrado JST-XH de 3 pines (paso 2.5 mm)
// x de -61.5 a -51.7 (largo 9.8 mm), y de 5.2 a 12.8 (ancho 7.6 mm), z de 1.3 a 7.1 (alto 5.8 mm)
addCaja(mats.jstWhite, 9.8, 7.6, 5.8, -56.6, 9.0, 4.2, 0.28, 1);
// Dos nervios guía superiores (polarización JST-XH)
for (const ry of [6.5, 11.5]) {
  addCaja(mats.jstWhite, 8.4, 0.9, 1.1, -57.1, ry, 7.25, 0.14, 1);
}
// 3 bocas huecas con contacto metálico interior (B0=6.5, B1=9.0, B2=11.5)
for (const py of [6.5, 9.0, 11.5]) {
  const cav = new THREE.BoxGeometry(3.2, 1.55, 2.25);
  cav.translate(-60.15, py, 4.2);
  col.add(mats.cavityDark, cav);

  const pinMetal = new THREE.BoxGeometry(2.6, 0.72, 0.72);
  pinMetal.translate(-59.8, py, 4.2);
  col.add(mats.foilSilver, pinMetal);
}

// Escena y nodos
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

function addEmpty(name, x, y, z) {
  const n = new THREE.Object3D();
  n.name = name;
  n.position.set(x, y, z);
  scene.add(n);
}

addEmpty("pin_POS", -63.0, -9.1, 5.2);
addEmpty("pin_NEG", -63.0, -1.9, 5.2);
addEmpty("pin_B0", -61.1, 6.5, 4.2);
addEmpty("pin_B1", -61.1, 9.0, 4.2);
addEmpty("pin_B2", -61.1, 11.5, 4.2);

const bytes = await exportarGLB(scene, join(OUT, "modelo.glb"));
console.log(`lipo-2s: ${(bytes / 1024).toFixed(1)} kB`);
