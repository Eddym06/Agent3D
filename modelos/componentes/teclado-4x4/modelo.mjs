// modelos/componentes/teclado-4x4/modelo.mjs
// Teclado de membrana matricial 4 × 4 (panel 69 × 76 mm, 16 teclas móviles en tecla_1..tecla_16,
// cinta plana de 8 conductores y conector hembra DuPont de 8 pines).
// Unidades: mm, +Z arriba, cinta saliendo hacia -Y.

import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import * as THREE from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import {
  exportarGLB,
  crearColector,
  addSerigrafia,
  cajaRedondeada,
  rectRedondeado,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const W = 69.0;
const H = 76.0;
const T = 1.0;
const PITCH = 15.2;
const KEY_SIZE = 11.8;
const KEY_Z0 = 1.42; // Altura de reposo con holgura de 0,42 mm sobre z = 1,0 para recorrido de 0,35 mm

const PINS = ["R1", "R2", "R3", "R4", "C1", "C2", "C3", "C4"];
const LABELS = [
  "1", "2", "3", "A",
  "4", "5", "6", "B",
  "7", "8", "9", "C",
  "*", "0", "#", "D",
];

// Materiales del cuerpo (6 mallas) + 1 malla por cada una de las 16 teclas = 22 mallas totales
const mats = {
  baseBlack: new THREE.MeshStandardMaterial({
    name: "baseBlack",
    color: 0x1b1e24, // Membrana frontal negro mate
    roughness: 0.56,
    metalness: 0.04,
  }),
  backWhite: new THREE.MeshStandardMaterial({
    name: "backWhite",
    color: 0xd8dce0, // Papel protector adhesivo blanco trasero
    roughness: 0.72,
    metalness: 0.02,
  }),
  ribbonFilm: new THREE.MeshStandardMaterial({
    name: "ribbonFilm",
    color: 0xcbd4dc, // Película de poliéster traslúcida-gris de la cinta plana
    roughness: 0.35,
    metalness: 0.08,
  }),
  traceSilver: new THREE.MeshStandardMaterial({
    name: "traceSilver",
    color: 0xa8b3be, // Pistas conductoras de plata y contactos metálicos DuPont
    roughness: 0.28,
    metalness: 0.84,
  }),
  frameSilver: new THREE.MeshStandardMaterial({
    name: "frameSilver",
    color: 0xdce2e8, // Marco blanco-plata perimetral del teclado
    roughness: 0.44,
    metalness: 0.05,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x0e1014, // Interior oscuro de las bocas del conector hembra
    roughness: 0.88,
    metalness: 0.08,
  }),
  keyVertex: new THREE.MeshStandardMaterial({
    name: "keyVertex",
    vertexColors: true,
    roughness: 0.34,
    metalness: 0.06,
  }),
};

function addCaja(col, mat, dx, dy, dz, x, y, z) {
  const g = new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// Helper: pinta un color uniforme en todos los vértices de una geometría y la deja non-indexed
function colorGeo(geo, hex) {
  const g = geo.index ? geo.toNonIndexed() : geo.clone();
  const n = g.attributes.position.count;
  const col = new THREE.Color(hex);
  const arr = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    arr[i * 3] = col.r;
    arr[i * 3 + 1] = col.g;
    arr[i * 3 + 2] = col.b;
  }
  g.setAttribute("color", new THREE.BufferAttribute(arr, 3));
  // Asegurar que no haya atributos sobrantes que rompan mergeGeometries
  if (g.attributes.uv) g.deleteAttribute("uv");
  g.computeVertexNormals();
  return g;
}

const body = crearColector();

// 1. Panel frontal negro de membrana (69 × 76 × 0,7 mm) + lámina adhesiva blanca trasera (0,3 mm)
const frontShape = rectRedondeado(W, H, 3.0);
const frontGeo = new THREE.ExtrudeGeometry(frontShape, {
  depth: 0.7,
  bevelEnabled: true,
  bevelThickness: 0.06,
  bevelSize: 0.06,
  bevelSegments: 1,
});
frontGeo.translate(0, 0, 0.24);
body.add(mats.baseBlack, frontGeo);

const backShape = rectRedondeado(W - 0.4, H - 0.4, 2.9);
const backGeo = new THREE.ExtrudeGeometry(backShape, { depth: 0.24, bevelEnabled: false });
backGeo.translate(0, 0, 0.0);
body.add(mats.backWhite, backGeo);

// Marco fino blanco-plata rodeando la matriz de 4 × 4 teclas
const F_OUT = 65.2;
const F_IN = 63.6;
const fW = (F_OUT - F_IN) / 2;
for (const [fx, fy, fw, fh] of [
  [0, (F_OUT + F_IN) / 4, F_OUT, fW],
  [0, -(F_OUT + F_IN) / 4, F_OUT, fW],
  [-(F_OUT + F_IN) / 4, 0, fW, F_IN],
  [(F_OUT + F_IN) / 4, 0, fW, F_IN],
]) {
  addCaja(body, mats.frameSilver, fw, fh, 0.06, fx, fy, T + 0.03);
}

// 2. Cinta plana flexible de 8 vías saliendo hacia -Y (desde y = -38 hasta y = -81)
const RIB_W = 20.0;
const RIB_Y1 = -38.0;
const RIB_Y2 = -81.0;
const RIB_LEN = RIB_Y1 - RIB_Y2;
addCaja(body, mats.ribbonFilm, RIB_W, RIB_LEN, 0.32, 0, (RIB_Y1 + RIB_Y2) / 2, 0.55);

// Refuerzo de salida de la cinta en el borde inferior del teclado y en la entrada al conector
addCaja(body, mats.baseBlack, RIB_W + 2.4, 3.2, 0.56, 0, -37.2, 0.62);
addCaja(body, mats.baseBlack, RIB_W + 1.6, 2.2, 0.68, 0, -80.4, 0.72);

// 8 pistas conductoras visibles a lo largo de la cinta plana
for (let i = 0; i < 8; i++) {
  const px = (i - 3.5) * 2.2;
  addCaja(body, mats.traceSilver, 1.05, RIB_LEN - 0.6, 0.06, px, (RIB_Y1 + RIB_Y2) / 2, 0.72);
  addCaja(body, mats.traceSilver, 1.05, RIB_LEN - 0.6, 0.06, px, (RIB_Y1 + RIB_Y2) / 2, 0.38);
}

// 3. Conector hembra DuPont de 8 pines (20,8 × 14,0 × 2,54 mm) al final de la cinta
const CON_Y1 = -81.0;
const CON_Y2 = -95.0;
const CON_YC = (CON_Y1 + CON_Y2) / 2;
const CON_Z = 1.27;
const conBody = cajaRedondeada(20.9, 14.0, 2.54, 0.16, 1);
conBody.translate(0, CON_YC, CON_Z);
body.add(mats.baseBlack, conBody);

// 8 bocas cuadradas huecas con cavidad oscura y lengüeta metálica en y = -95
for (let i = 0; i < 8; i++) {
  const px = (i - 3.5) * 2.54;
  // Boca oscura en la cara frontal (-Y)
  addCaja(body, mats.cavityDark, 1.48, 1.2, 1.48, px, CON_Y2 + 0.5, CON_Z);
  // Pinza metálica interior visible dentro de la boca
  addCaja(body, mats.frameSilver, 0.88, 0.9, 0.36, px, CON_Y2 + 0.35, CON_Z);
  // Ventanita lateral superior de retención del terminal DuPont
  addCaja(body, mats.cavityDark, 1.1, 1.8, 0.16, px, CON_Y2 + 4.4, 2.52);
  addCaja(body, mats.traceSilver, 0.85, 1.2, 0.08, px, CON_Y2 + 4.4, 2.48);
}
// Triángulo/marca de Pin 1 (R1) sobre la carcasa del conector
const triShape = new THREE.Shape();
triShape.moveTo(-0.7, 0.5);
triShape.lineTo(0.7, 0.5);
triShape.lineTo(0, -0.7);
triShape.closePath();
const triGeo = new THREE.ExtrudeGeometry(triShape, { depth: 0.06, bevelEnabled: false });
triGeo.translate(-3.5 * 2.54, CON_Y1 - 2.2, 2.52);
body.add(mats.frameSilver, triGeo);

// Rótulos discretos en la cara posterior del teclado
addSerigrafia(body, mats.baseBlack, "4X4 KEYPAD", { x: 0, y: 12.0, z: 0, height: 4.0, stroke: 0.42, face: "bot" });
addSerigrafia(body, mats.baseBlack, "R1 R2 R3 R4 C1 C2 C3 C4", { x: 0, y: -26.0, z: 0, height: 2.0, stroke: 0.22, face: "bot" });

// Escena
const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));

// 4. 16 teclas móviles independientes (cada una en su propio nodo tecla_1..tecla_16 con 1 sola malla)
for (let idx = 0; idx < 16; idx++) {
  const row = Math.floor(idx / 4);
  const col = idx % 4;
  const kx = (col - 1.5) * PITCH;
  const ky = (1.5 - row) * PITCH;
  const label = LABELS[idx];
  const isFunc = col === 3; // A, B, C, D en rojo clásico; resto en azul clásico
  const mainHex = isFunc ? 0xc22b2b : 0x1b5eb2;

  const parts = [];
  // Borde blanco fino exterior (segs=1 para peso contenido)
  const rim = cajaRedondeada(KEY_SIZE + 0.5, KEY_SIZE + 0.5, 0.44, 0.38, 1);
  rim.translate(0, 0, 0.22);
  parts.push(colorGeo(rim, 0xe8edf2));

  // Cuerpo abombado de color de la tecla (segs=1 para mantener el GLB < 650 kB)
  const cap = cajaRedondeada(KEY_SIZE - 0.55, KEY_SIZE - 0.55, 0.58, 0.5, 1);
  cap.translate(0, 0, 0.35);
  parts.push(colorGeo(cap, mainHex));

  // Leyenda blanca: trazos propios para '*' y '#', y addSerigrafia para dígitos y letras
  if (label === "*") {
    for (const ang of [0, Math.PI / 3, (2 * Math.PI) / 3]) {
      const bar = new THREE.BoxGeometry(0.72, 4.4, 0.1);
      bar.rotateZ(ang);
      bar.translate(0, 0, 0.67);
      parts.push(colorGeo(bar, 0xf2f5f8));
    }
  } else if (label === "#") {
    for (const ox of [-1.0, 1.0]) {
      const v = new THREE.BoxGeometry(0.68, 4.5, 0.1);
      v.rotateZ(-0.14);
      v.translate(ox, 0, 0.67);
      parts.push(colorGeo(v, 0xf2f5f8));
    }
    for (const oy of [-1.0, 1.0]) {
      const h = new THREE.BoxGeometry(4.5, 0.68, 0.1);
      h.translate(0, oy, 0.67);
      parts.push(colorGeo(h, 0xf2f5f8));
    }
  } else {
    const legCol = crearColector();
    addSerigrafia(legCol, mats.frameSilver, label, {
      x: 0,
      y: 0,
      z: 0.64,
      height: 5.4,
      stroke: 0.62,
    });
    const legGrp = legCol.buildGroup("tmp", [0, 0, 0]);
    legGrp.traverse((o) => {
      if (o.isMesh && o.geometry) parts.push(colorGeo(o.geometry, 0xf2f5f8));
    });
  }

  const merged = mergeGeometries(parts, false);
  for (const p of parts) p.dispose();
  merged.computeBoundingSphere();

  const keyMesh = new THREE.Mesh(merged, mats.keyVertex);
  keyMesh.name = `tecla_${idx + 1}_mesh`;

  const keyNode = new THREE.Group();
  keyNode.name = `tecla_${idx + 1}`;
  keyNode.position.set(kx, ky, KEY_Z0);
  keyNode.add(keyMesh);
  scene.add(keyNode);
}

// 5. Nodos vacíos de los 8 pines
const pines = new THREE.Group();
pines.name = "pines";
for (let i = 0; i < PINS.length; i++) {
  const n = new THREE.Object3D();
  n.name = `pin_${PINS[i]}`;
  n.position.set((i - 3.5) * 2.54, CON_Y2, CON_Z);
  pines.add(n);
}
scene.add(pines);

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK teclado-4x4 -> modelo.glb");
