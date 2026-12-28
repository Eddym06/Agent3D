// modelos/componentes/solenoide-jf0530b/modelo.mjs
// Solenoide lineal de empuje y tiro JF-0530B (armazón metálico en C, bobina azul,
// émbolo móvil con horquilla y muelle de retorno, y 2 cables).
// Unidades: mm, +Z arriba, origen en centro de la base del armazón; carrera +Z 0..10 mm.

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

function addMuelleLocal(col, mat, { zStart, zEnd, radius, wireR, turns = 5.5, segs = 80 }) {
  const pts = [];
  for (let i = 0; i <= segs; i++) {
    const t = i / segs;
    const a = t * turns * Math.PI * 2;
    pts.push([Math.cos(a) * radius, Math.sin(a) * radius, zStart + (zEnd - zStart) * t]);
  }
  col.add(mat, tuboCurvo(pts, wireR, segs, 8));
}

function cilindroZ(rTop, rBot, h, segs = 22) {
  const g = cilindro(rTop, rBot, h, segs);
  g.rotateX(Math.PI / 2);
  return g;
}

// ----------------------------------------------------------------------------
// Cotas (según ficha.json)
// ----------------------------------------------------------------------------
const FR_W = 16.0; // X
const FR_D = 15.0; // Y
const FR_H = 30.0; // Z: 0 a 30
const WALL = 1.6;
const BORE_R = 3.35; // holgura para émbolo Ø5.9 mm (r=2.95)

// ----------------------------------------------------------------------------
// Materiales (8 en total, <= 12)
// ----------------------------------------------------------------------------
const mats = {
  steelFrame: new THREE.MeshStandardMaterial({
    name: "steelFrame",
    color: 0xbcc2ca, // acero zincado satinado
    roughness: 0.3,
    metalness: 0.86,
  }),
  coilBlue: new THREE.MeshStandardMaterial({
    name: "coilBlue",
    color: 0x1c6eb0, // cinta aislante azul clásica del JF-0530B
    roughness: 0.44,
    metalness: 0.06,
  }),
  bobbinPlastic: new THREE.MeshStandardMaterial({
    name: "bobbinPlastic",
    color: 0xe6e7e2,
    roughness: 0.56,
    metalness: 0.02,
  }),
  plungerSteel: new THREE.MeshStandardMaterial({
    name: "plungerSteel",
    color: 0xd6dce4,
    roughness: 0.18,
    metalness: 0.94,
  }),
  springSteel: new THREE.MeshStandardMaterial({
    name: "springSteel",
    color: 0x9aa2ad,
    roughness: 0.24,
    metalness: 0.92,
  }),
  wireRed: new THREE.MeshStandardMaterial({
    name: "wireRed",
    color: 0xc8322c,
    roughness: 0.54,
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
    metalness: 0.1,
  }),
};

// ----------------------------------------------------------------------------
// 1. Nodo fijo: body (armazón en C con agujeros + bobina azul + 2 cables)
// ----------------------------------------------------------------------------
const colBody = crearColector();

// Placa superior e inferior con taladro central para el émbolo
for (const zBase of [0.0, FR_H - WALL]) {
  const plateShape = new THREE.Shape();
  const hw = FR_W / 2 - 0.12, hd = FR_D / 2 - 0.12;
  plateShape.moveTo(-hw, -hd);
  plateShape.lineTo(hw, -hd);
  plateShape.lineTo(hw, hd);
  plateShape.lineTo(-hw, hd);
  plateShape.closePath();

  const hole = new THREE.Path();
  hole.absarc(0, 0, BORE_R, 0, Math.PI * 2, true);
  plateShape.holes.push(hole);

  const pGeo = new THREE.ExtrudeGeometry(plateShape, {
    depth: WALL - 0.16,
    bevelEnabled: true,
    bevelSize: 0.12,
    bevelThickness: 0.08,
    bevelSegments: 1,
    curveSegments: 24,
  });
  pGeo.translate(0, 0, zBase + 0.08);
  colBody.add(mats.steelFrame, pGeo);
}

// Dos paredes laterales (X = ±(FR_W/2 - WALL/2)) dejando abiertas ±Y?
// Mejor: pared trasera (+Y) maciza y pared delantera (-Y) con 2 taladros M3 reales
const sideWall = cajaRedondeada(FR_W, WALL, FR_H, 0.18, 1);
sideWall.translate(0, FR_D / 2 - WALL / 2, FR_H / 2);
colBody.add(mats.steelFrame, sideWall);

// Pared lateral delantera (-Y) con 2 agujeros M3 reales (tornillo_1, tornillo_2)
const frontShape = new THREE.Shape();
frontShape.moveTo(-FR_W / 2 + 0.1, 0.1);
frontShape.lineTo(FR_W / 2 - 0.1, 0.1);
frontShape.lineTo(FR_W / 2 - 0.1, FR_H - 0.1);
frontShape.lineTo(-FR_W / 2 + 0.1, FR_H - 0.1);
frontShape.closePath();
for (const [hx, hz] of [[-4.5, 11.0], [4.5, 22.5]]) {
  const mh = new THREE.Path();
  mh.absarc(hx, hz, 1.5, 0, Math.PI * 2, true);
  frontShape.holes.push(mh);
}
const frontGeo = new THREE.ExtrudeGeometry(frontShape, {
  depth: WALL - 0.16,
  bevelEnabled: true,
  bevelSize: 0.1,
  bevelThickness: 0.08,
  bevelSegments: 1,
  curveSegments: 18,
});
frontGeo.rotateX(Math.PI / 2);
frontGeo.translate(0, -FR_D / 2 + WALL - 0.08, 0);
colBody.add(mats.steelFrame, frontGeo);

// Bridas de carrete blanco de la bobina (superior e inferior, dentro del armazón)
for (const bz of [WALL + 0.9, FR_H - WALL - 0.9]) {
  const flange = revolucionZ(
    [
      [BORE_R, bz - 0.75],
      [6.9, bz - 0.75],
      [6.9, bz + 0.75],
      [BORE_R, bz + 0.75],
      [BORE_R, bz - 0.75],
    ],
    32
  );
  colBody.add(mats.bobbinPlastic, flange);
}

// Bobina envuelta en cinta aislante azul (hueca por dentro para el émbolo)
const coilProf = [
  [BORE_R + 0.08, WALL + 1.65],
  [6.75, WALL + 1.65],
  [6.88, WALL + 3.0],
  [6.88, FR_H - WALL - 3.0],
  [6.75, FR_H - WALL - 1.65],
  [BORE_R + 0.08, FR_H - WALL - 1.65],
  [BORE_R + 0.08, WALL + 1.65],
];
colBody.add(mats.coilBlue, revolucionZ(coilProf, 36));

// Casquillo guía en el cuello superior
const guideBushing = revolucionZ(
  [
    [BORE_R - 0.05, FR_H],
    [4.4, FR_H],
    [4.4, FR_H + 0.9],
    [4.0, FR_H + 1.2],
    [BORE_R - 0.05, FR_H + 1.2],
  ],
  24
);
colBody.add(mats.steelFrame, guideBushing);

// Salida de cables en -Y y 2 cables (rojo y negro) con puntas estañadas
const grommet = cajaRedondeada(7.2, 2.6, 3.6, 0.35, 1);
grommet.translate(0, -FR_D / 2 - 0.5, 4.5);
colBody.add(mats.wireBlack, grommet);

for (const [wx, mat] of [[-2.6, mats.wireRed], [2.6, mats.wireBlack]]) {
  const pts = [
    [wx * 0.75, -FR_D / 2 - 1.2, 4.5],
    [wx * 0.95, -13.0, 4.8],
    [wx, -19.2, 4.5],
  ];
  colBody.add(mat, tuboCurvo(pts, 0.68, 12, 10));

  const tip = cilindro(0.36, 0.36, 2.6, 10);
  tip.translate(wx, -20.2, 4.5);
  colBody.add(mats.plungerSteel, tip);
}

// ----------------------------------------------------------------------------
// 2. Nodo móvil: embolo (se desliza a lo largo de +Z de 0 a 10 mm)
// ----------------------------------------------------------------------------
const colEmbolo = crearColector();

// Vástago cilíndrico de acero Ø5.9 mm (largo 54 mm: z = -12 a +42)
const shaftProf = [
  [0.01, -12.0],
  [2.55, -12.0],
  [2.95, -11.4],
  [2.95, 41.2],
  [2.5, 41.8],
  [0.01, 41.8],
];
colEmbolo.add(mats.plungerSteel, revolucionZ(shaftProf, 28));

// Arandela tope superior del muelle
const washer = revolucionZ(
  [
    [2.9, 41.2],
    [5.2, 41.2],
    [5.2, 42.4],
    [2.9, 42.4],
    [2.9, 41.2],
  ],
  24
);
colEmbolo.add(mats.steelFrame, washer);

// Horquilla superior (punta plana con taladro transversal de enganche)
const clevisShape = new THREE.Shape();
clevisShape.moveTo(-2.8, 0);
clevisShape.lineTo(2.8, 0);
clevisShape.lineTo(2.8, 3.6);
clevisShape.absarc(0, 3.6, 2.8, 0, Math.PI, false);
clevisShape.closePath();
const cHole = new THREE.Path();
cHole.absarc(0, 3.4, 1.1, 0, Math.PI * 2, true);
clevisShape.holes.push(cHole);
const clevisGeo = new THREE.ExtrudeGeometry(clevisShape, {
  depth: 2.0,
  bevelEnabled: true,
  bevelSize: 0.1,
  bevelThickness: 0.1,
  bevelSegments: 1,
  curveSegments: 16,
});
clevisGeo.rotateX(Math.PI / 2);
clevisGeo.translate(0, 1.0, 41.8);
colEmbolo.add(mats.plungerSteel, clevisGeo);

// Muelle helicoidal exterior de retorno alrededor del vástago (encima del casquillo: z = 31.4 a 41.0)
// Pertenece al nodo embolo para deslizar limpio con carrera 0..+10 mm sin tocar el armazón.
addMuelleLocal(colEmbolo, mats.springSteel, {
  zStart: 31.8,
  zEnd: 41.0,
  radius: 4.1,
  wireR: 0.45,
  turns: 5.5,
  segs: 84,
});

// Referencia para evitar aviso si no se usa
void cilindroZ;

// ----------------------------------------------------------------------------
// 3. Exportar GLB
// ----------------------------------------------------------------------------
const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));
scene.add(colEmbolo.buildGroup("embolo"));

for (const [name, pos] of [
  ["pin_M1", [-2.6, -21.5, 4.5]],
  ["pin_M2", [2.6, -21.5, 4.5]],
  ["tornillo_1", [-4.5, -FR_D / 2, 11.0]],
  ["tornillo_2", [4.5, -FR_D / 2, 22.5]],
  ["salida", [0, 0, 44.5]],
]) {
  const n = new THREE.Object3D();
  n.name = name;
  n.position.set(...pos);
  scene.add(n);
}

const bytes = await exportarGLB(scene, join(dir, "modelo.glb"));
console.log(`solenoide-jf0530b: ${(bytes / 1024).toFixed(1)} kB`);
