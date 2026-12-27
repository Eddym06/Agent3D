// componentes/condensador/modelo.mjs
// Condensador electrolítico radial 100 µF 25 V (Ø6,3 × 11 mm). Unidades: mm, +Z arriba.
// Origen en el centro de la base del cuerpo (z = 0). Pin 1 = + (x = -1.25), Pin 2 = - (x = +1.25).

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const D = 6.3;
const R = D / 2;         // 3.15 mm
const H = 11.0;          // altura total del cilindro
const PITCH = 2.5;
const HALF_P = PITCH / 2; // 1.25 mm
const LEAD_R = 0.25;     // d = 0.5 mm
const Z_POS_TIP = -4.2;  // pata + más larga
const Z_NEG_TIP = -3.0;  // pata - más corta
const SEGS = 28;

// Materiales (5 mallas totales, tope 6)
const mFunda = new THREE.MeshStandardMaterial({
  name: "funda_oscura",
  color: 0x1b2d47, // azul marino oscuro clásico de electrolíticos
  roughness: 0.34,
  metalness: 0.08,
});
const mFranja = new THREE.MeshStandardMaterial({
  name: "franja_polaridad",
  color: 0xd6dde5, // franja clara en el lado del cátodo (+X)
  roughness: 0.42,
  metalness: 0.06,
});
const mAlu = new THREE.MeshStandardMaterial({
  name: "tapa_aluminio",
  color: 0xc6cbd2,
  roughness: 0.26,
  metalness: 0.88,
});
const mGoma = new THREE.MeshStandardMaterial({
  name: "goma_oscura",
  color: 0x171a1f, // junta de goma inferior + signos «−» + hendidura de alivio
  roughness: 0.78,
  metalness: 0.04,
});
const mPata = new THREE.MeshStandardMaterial({
  name: "solderSilver",
  color: 0xd0d4da,
  roughness: 0.20,
  metalness: 0.92,
});

const col = crearColector();

// 1. Funda exterior termoencogible con reborde inferior, cintura característica y labio superior
{
  const pts = [
    [R - 0.55, 0.02],
    [R - 0.22, 0.02],
    [R - 0.04, 0.18],
    [R, 0.50],
    [R, 1.35],
    [R - 0.14, 1.62], // garganta de engarce típica de condensadores radiales
    [R - 0.14, 1.98],
    [R, 2.25],
    [R, H - 0.55],
    [R - 0.06, H - 0.25],
    [R - 0.28, H - 0.04],
    [R - 0.62, H],
    [R - 0.68, H - 0.18],
  ];
  col.add(mFunda, revolucionZ(pts, SEGS));
}

// 2. Junta de goma inferior (tapa negra bajo el reborde de la funda)
{
  const bung = new THREE.CylinderGeometry(R - 0.42, R - 0.48, 0.36, 24);
  bung.rotateX(Math.PI / 2);
  bung.translate(0, 0, 0.18);
  col.add(mGoma, bung);
}

// 3. Tapa superior de aluminio satinado con ligero bisel dentro de la funda
{
  const capR = R - 0.56;
  const aluCap = new THREE.CylinderGeometry(capR - 0.08, capR, 0.22, 28);
  aluCap.rotateX(Math.PI / 2);
  aluCap.translate(0, 0, H - 0.16);
  col.add(mAlu, aluCap);
}

// 4. Marca de alivio de presión en la tapa (cruz en X, clásica de botes Ø6.3 mm)
{
  const scoreLen = (R - 0.88) * 2;
  const scoreW = 0.14;
  const scoreH = 0.04;
  for (const ang of [Math.PI / 4, -Math.PI / 4]) {
    const bar = new THREE.BoxGeometry(scoreLen, scoreW, scoreH);
    bar.rotateZ(ang);
    bar.translate(0, 0, H - 0.04);
    col.add(mGoma, bar);
  }
}

// 5. Franja clara vertical de polaridad negativa en el lado +X (mismo lado que pin_2)
{
  const stripeHalfAngle = 0.34; // ~39° de ancho
  const off = 0.024;
  // Con rotateX(PI/2) + rotateZ(+PI/2), theta=0 queda en +X (exactamente donde van los signos «−» y pin_2)
  const tramos = [
    [0.50, 1.35, R + off, R + off],
    [1.35, 1.62, R - 0.14 + off, R + off],
    [1.62, 1.98, R - 0.14 + off, R - 0.14 + off],
    [1.98, 2.25, R + off, R - 0.14 + off],
    [2.25, H - 0.55, R + off, R + off],
  ];
  for (const [z0, z1, rTop, rBot] of tramos) {
    const stripe = new THREE.CylinderGeometry(
      rTop, rBot, z1 - z0, 10, 1, true,
      -stripeHalfAngle, stripeHalfAngle * 2,
    );
    stripe.rotateX(Math.PI / 2);
    stripe.rotateZ(Math.PI / 2);
    stripe.translate(0, 0, (z0 + z1) / 2);
    col.add(mFranja, stripe);
  }

  // Tres signos «−» verticales sobre la franja clara en +X
  for (const zMark of [4.2, 6.5, 8.8]) {
    const minus = new THREE.BoxGeometry(0.06, 0.30, 1.15);
    minus.translate(R + off + 0.02, 0, zMark);
    col.add(mGoma, minus);
  }
}

// 6. Patas radiales: pata 1 (+) en x = -1.25 (más larga) y pata 2 (-) en x = +1.25 (más corta)
for (const [px, zTip] of [[-HALF_P, Z_POS_TIP], [HALF_P, Z_NEG_TIP]]) {
  const len = 0.2 - (zTip + 0.12);
  const shaft = new THREE.CylinderGeometry(LEAD_R, LEAD_R, len, 10, 1, false);
  shaft.rotateX(Math.PI / 2);
  shaft.translate(px, 0, (0.2 + zTip + 0.12) / 2);
  col.add(mPata, shaft);

  const tip = new THREE.CylinderGeometry(LEAD_R * 0.65, LEAD_R, 0.12, 10);
  tip.rotateX(-Math.PI / 2);
  tip.translate(px, 0, zTip + 0.06);
  col.add(mPata, tip);
}

const scene = new THREE.Scene();
scene.add(col.buildGroup("body", [0, 0, 0]));

for (const [nombre, px, zTip] of [["1", -HALF_P, Z_POS_TIP], ["2", HALF_P, Z_NEG_TIP]]) {
  const n = new THREE.Object3D();
  n.name = "pin_" + nombre;
  n.position.set(px, 0, zTip);
  scene.add(n);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
