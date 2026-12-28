// modelos/componentes/protoboard-830/modelo.mjs
// Protoboard de 830 puntos (estándar 165,1 × 54,6 × 8,5 mm, paso 2,54 mm).
// Unidades: mm. +Z arriba. Origen: centro cara inferior (z = 0).
// Genera también ficha.json con los 830 nodos pin_ exactos para garantizar coincidencia total.

import * as THREE from "three";
import { writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";
import {
  exportarGLB,
  crearColector,
  addSerigrafia,
  cajaRedondeada,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const SALIDA = resolve(HERE, "modelo.glb");
const FICHA_PATH = resolve(HERE, "ficha.json");

// Dimensiones oficiales de referencia (BusBoard BB830 / MB-102)
const W = 165.1;
const H = 54.6;
const T = 8.5;
const Z_TOP = T;
const PITCH = 2.54;

// Materiales (6 mallas exactas en total -> holgadamente <= 12)
const mats = {
  absBody: new THREE.MeshStandardMaterial({
    name: "absBody",
    color: 0xeae7de, // Blanco roto ABS (no se quema en fondo claro)
    roughness: 0.62,
    metalness: 0.02,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x171a1f, // Interior oscuro de cada agujero y ranura
    roughness: 0.9,
    metalness: 0.08,
  }),
  clipMetal: new THREE.MeshStandardMaterial({
    name: "clipMetal",
    color: 0xbac0c8, // Pinzas metálicas de bronce fosforoso niquelado visibles dentro
    roughness: 0.25,
    metalness: 0.9,
  }),
  railRed: new THREE.MeshStandardMaterial({
    name: "railRed",
    color: 0xc93535, // Línea + roja
    roughness: 0.52,
    metalness: 0.04,
  }),
  railBlue: new THREE.MeshStandardMaterial({
    name: "railBlue",
    color: 0x2465b8, // Línea - azul
    roughness: 0.52,
    metalness: 0.04,
  }),
  inkBlack: new THREE.MeshStandardMaterial({
    name: "inkBlack",
    color: 0x26292f, // Leyendas negras de filas y columnas
    roughness: 0.58,
    metalness: 0.03,
  }),
  grooveShade: new THREE.MeshStandardMaterial({
    name: "grooveShade",
    color: 0xcbc7bc, // Fondo ABS sombreado en el canal DIP y ranuras divisorias
    roughness: 0.72,
    metalness: 0.02,
  }),
  foamBack: new THREE.MeshStandardMaterial({
    name: "foamBack",
    color: 0xd9c98f, // Papel protector amarillo pálido del adhesivo trasero
    roughness: 0.85,
    metalness: 0.01,
  }),
};

const col = crearColector();

// ============================================================================
// 1. Cuerpo ABS con canal DIP central y ranuras divisorias de carriles
//    Construido con bloques limpios para lograr el canal real sin CSG pesada.
// ============================================================================
{
  // Base maciza inferior z = 0..6.5 mm (con ligero bisel en esquinas)
  const base = cajaRedondeada(W, H, 6.5, 0.7, 1);
  base.translate(0, 0, 3.25);
  col.add(mats.absBody, base);

  // Franja superior de los carriles +Y: y ∈ [17.7, 27.3] -> ancho 9.6, centro 22.5
  const railTop = cajaRedondeada(W, 9.6, 2.0, 0.25, 1);
  railTop.translate(0, 22.5, 7.5);
  col.add(mats.absBody, railTop);

  // Franja inferior de los carriles -Y: y ∈ [-27.3, -17.7] -> centro -22.5
  const railBot = cajaRedondeada(W, 9.6, 2.0, 0.25, 1);
  railBot.translate(0, -22.5, 7.5);
  col.add(mats.absBody, railBot);

  // Banco terminal superior (a..e): y ∈ [1.8, 16.9] -> ancho 15.1, centro 9.35
  const bankTop = cajaRedondeada(W, 15.1, 2.0, 0.25, 1);
  bankTop.translate(0, 9.35, 7.5);
  col.add(mats.absBody, bankTop);

  // Banco terminal inferior (f..j): y ∈ [-16.9, -1.8] -> centro -9.35
  const bankBot = cajaRedondeada(W, 15.1, 2.0, 0.25, 1);
  bankBot.translate(0, -9.35, 7.5);
  col.add(mats.absBody, bankBot);

  // Fondo sombreado realista en el canal DIP central (y ∈ [-1.8, 1.8], z = 6.52)
  const dipFloor = new THREE.PlaneGeometry(W - 0.6, 3.6);
  dipFloor.translate(0, 0, 6.52);
  col.add(mats.grooveShade, dipFloor);

  // Ranuras finas entre carriles de alimentación y área terminal (y = ±17.3)
  for (const sy of [-17.3, 17.3]) {
    const groove = new THREE.PlaneGeometry(W - 0.8, 0.8);
    groove.translate(0, sy, 6.52);
    col.add(mats.grooveShade, groove);
  }

  // Lámina protectora del adhesivo trasero en -Z (ligeramente remetida)
  const backing = new THREE.BoxGeometry(W - 2.4, H - 2.4, 0.22);
  backing.translate(0, 0, -0.11);
  col.add(mats.foamBack, backing);

  // Pestañas de encastre (colas de milano simplificadas) en +Y y +X
  for (const tx of [-45, 0, 45]) {
    const tab = new THREE.BoxGeometry(8.0, 1.35, 5.2);
    tab.translate(tx, H / 2 + 0.6, 3.2);
    col.add(mats.absBody, tab);
  }
  for (const ty of [-12, 12]) {
    const tab = new THREE.BoxGeometry(1.35, 7.0, 5.2);
    tab.translate(W / 2 + 0.6, ty, 3.2);
    col.add(mats.absBody, tab);
  }
}

// ============================================================================
// 2. Líneas de alimentación roja (+) y azul (-) — divididas en el centro (MB-102)
// ============================================================================
const railStripes = [
  [mats.railBlue, 25.85],  // top -
  [mats.railRed, 19.05],   // top +
  [mats.railRed, -19.05],  // bot +
  [mats.railBlue, -25.85], // bot -
];
for (const [mat, sy] of railStripes) {
  // Mitad izquierda y mitad derecha (hueco central visible de 5 mm)
  for (const sx of [-40.0, 40.0]) {
    const strip = new THREE.PlaneGeometry(75.0, 0.95);
    strip.translate(sx, sy, Z_TOP + 0.025);
    col.add(mat, strip);
  }
}

// Símbolos + y - en los extremos de cada carril (izquierda y derecha)
for (const sx of [-79.2, 79.2]) {
  addSerigrafia(col, mats.railBlue, "-", { x: sx, y: 23.62, z: Z_TOP + 0.01, height: 1.5, stroke: 0.22 });
  addSerigrafia(col, mats.railRed, "+", { x: sx, y: 21.08, z: Z_TOP + 0.01, height: 1.5, stroke: 0.22 });
  addSerigrafia(col, mats.railRed, "+", { x: sx, y: -21.08, z: Z_TOP + 0.01, height: 1.5, stroke: 0.22 });
  addSerigrafia(col, mats.railBlue, "-", { x: sx, y: -23.62, z: Z_TOP + 0.01, height: 1.5, stroke: 0.22 });
}

// ============================================================================
// 3. Los 830 agujeros (geometría ligera fusionada: cavidad cuadrada + clip metálico)
// ============================================================================
const holeList = []; // [{ nombre, x, y }]

function addHole(nombre, x, y) {
  holeList.push({ nombre, x, y });

  // Borde/cavidad cuadrada oscura (1.18 × 1.18 mm, 2 tris)
  const cav = new THREE.PlaneGeometry(1.18, 1.18);
  cav.translate(x, y, Z_TOP + 0.018);
  col.add(mats.cavityDark, cav);

  // Pinza metálica interior (dos barritas/brillo de clip niquelado, 2 tris)
  const clip = new THREE.PlaneGeometry(0.42, 0.86);
  clip.translate(x, y, Z_TOP + 0.024);
  col.add(mats.clipMetal, clip);
}

// 3a. Área terminal principal: 63 columnas × 10 filas (a..e y f..j) = 630 puntos
const ROWS_TOP = [
  ["a", 13.97],
  ["b", 11.43],
  ["c", 8.89],
  ["d", 6.35],
  ["e", 3.81],
];
const ROWS_BOT = [
  ["f", -3.81],
  ["g", -6.35],
  ["h", -8.89],
  ["i", -11.43],
  ["j", -13.97],
];

for (let c = 1; c <= 63; c++) {
  const x = (c - 32) * PITCH;
  for (const [r, y] of ROWS_TOP) addHole(`${r}${c}`, x, y);
  for (const [r, y] of ROWS_BOT) addHole(`${r}${c}`, x, y);
}

// 3b. Carriles de alimentación: 4 carriles × 50 puntos (10 bloques de 5) = 200 puntos
//     Separación estándar de 1 paso vacío entre bloques, y 2 pasos vacíos entre bloque 5 y 6.
const railXs = [];
for (let grp = 0; grp < 10; grp++) {
  for (let k = 0; k < 5; k++) {
    const slot = grp * 6 + k + (grp >= 5 ? 1 : 0); // 0..59 (total 60 pasos = 152.40 mm)
    const x = (slot - 29.5) * PITCH;
    railXs.push(x);
  }
}

const POWER_RAILS = [
  ["TN", 23.62],  // top - (azul)
  ["TP", 21.08],  // top + (rojo)
  ["BP", -21.08], // bot + (rojo)
  ["BN", -23.62], // bot - (azul)
];
for (const [prefix, ry] of POWER_RAILS) {
  for (let i = 0; i < railXs.length; i++) {
    addHole(`${prefix}${i + 1}`, railXs[i], ry);
  }
}

// ============================================================================
// 4. Leyendas de filas (a..j) y columnas (1, 5, 10..60, 63)
// ============================================================================
for (const [r, y] of [...ROWS_TOP, ...ROWS_BOT]) {
  const lbl = r.toUpperCase();
  addSerigrafia(col, mats.inkBlack, lbl, { x: -80.9, y, z: Z_TOP + 0.01, height: 1.35, stroke: 0.17 });
  addSerigrafia(col, mats.inkBlack, lbl, { x: 80.9, y, z: Z_TOP + 0.01, height: 1.35, stroke: 0.17 });
}

for (const c of [1, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60]) {
  const x = (c - 32) * PITCH;
  addSerigrafia(col, mats.inkBlack, String(c), { x, y: 15.65, z: Z_TOP + 0.01, height: 1.05, stroke: 0.15 });
  addSerigrafia(col, mats.inkBlack, String(c), { x, y: -15.65, z: Z_TOP + 0.01, height: 1.05, stroke: 0.15 });
}

// ============================================================================
// 5. Escena Three.js + 830 nodos vacíos pin_NOMBRE
// ============================================================================
const scene = new THREE.Scene();
scene.add(col.buildGroup("body", [0, 0, 0]));

const pines = new THREE.Group();
pines.name = "pines";
const fichaPines = {};
for (const h of holeList) {
  const n = new THREE.Object3D();
  n.name = `pin_${h.nombre}`;
  n.position.set(h.x, h.y, Z_TOP);
  pines.add(n);
  fichaPines[h.nombre] = {
    en: [Number(h.x.toFixed(3)), Number(h.y.toFixed(3)), Z_TOP],
    sale: [0, 0, 1],
  };
}
scene.add(pines);

// Escribir ficha.json exacta con los 830 pines
const ficha = {
  componente: "Protoboard sin soldadura de 830 puntos (63 columnas a–e / f–j + 4 carriles de alimentación de 50 puntos), paso 2,54 mm",
  unidades: "mm",
  origen: "Centro de la cara inferior (z = 0); superficie de inserción en +Z (z = 8,5 mm).",
  medidas: {
    cuerpo: [W, H, T],
    paso_agujeros: PITCH,
    puntos_totales: holeList.length,
    puntos_terminales: 630,
    puntos_alimentacion: 200,
    separacion_canal_dip: 7.62,
  },
  limites: [
    ["x", -83.0, 84.5],
    ["y", -28.0, 29.5],
    ["z", -0.5, 9.5],
  ],
  nodos: {
    body: { en: [0, 0, 0] },
    pines: { en: [0, 0, 0] },
  },
  pines: fichaPines,
  marcas: {},
  mueve: [],
  luces: [],
  maximos: { triangulos: 30000, mallas: 12, kB: 900 },
  fuentes: {
    "referencia de medidas y capacidad (830 puntos, 165,1 × 54,6 × 8,5 mm, 36 V / 2 A)": "https://www.busboard.com/BB830 (resumen web; servidor devolvió HTTP 406 a urllib)",
  },
  estimado: [
    "dimensiones exactas de las pestañas de encastre, ancho de ranuras divisorias y tamaño visual de agujero (1,18 × 1,18 mm)",
    "variante modelada con carriles de alimentación divididos en el centro (línea roja/azul interrumpida, típica en MB-102 genéricas)",
  ],
};
writeFileSync(FICHA_PATH, JSON.stringify(ficha, null, 2), "utf8");

await exportarGLB(scene, SALIDA);
console.log(`OK protoboard-830 -> modelo.glb (${holeList.length} pines)`);
