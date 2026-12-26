// componentes/transistor/modelo.mjs
// Transistor NPN TO-92 (orden P2N2222A onsemi Style 17: C-B-E mirando la cara plana -Y).
// Unidades: mm, +Z arriba. Origen en el centro de la base del cuerpo (z = 0).

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  addSerigrafia,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const W = 4.60;        // ancho de la cara plana (4.45–5.20 mm)
const D = 3.60;        // fondo desde cara plana (-Y) hasta dorso curvo (+Y) (3.18–4.19 mm)
const H = 4.60;        // altura del cuerpo (4.32–5.33 mm)
const Y_FLAT = -D / 2; // -1.80 mm (cara plana mirando al frente -Y)
const R_BACK = W / 2;  // 2.30 mm (radio del dorso semicircular)
// Centro del arco trasero para que el vértice llegue a y = +D/2 (1.80 mm)
const Y_ARC_C = D / 2 - R_BACK; // 1.80 - 2.30 = -0.50 mm

const PITCH = 1.27;
const LEAD_W = 0.45;
const Z_TIP = -4.0;

// Materiales (3 mallas totales, tope 6)
const mCuerpo = new THREE.MeshStandardMaterial({
  name: "epoxi_negro",
  color: 0x24282f,
  roughness: 0.44,
  metalness: 0.06,
});
const mPata = new THREE.MeshStandardMaterial({
  name: "solderSilver",
  color: 0xd0d4da,
  roughness: 0.20,
  metalness: 0.92,
});
const mRotulo = new THREE.MeshStandardMaterial({
  name: "rotulo_laser",
  color: 0xd2d6dc,
  roughness: 0.62,
  metalness: 0.04,
});

const col = crearColector();

// 1. Cuerpo en forma de D (cara plana en -Y, dorso semicircular en +Y) con ligero bisel
{
  const shape = new THREE.Shape();
  // Calculamos el ángulo donde el círculo centrado en (0, Y_ARC_C) de radio R_BACK corta y = Y_FLAT
  const dy = Y_FLAT - Y_ARC_C; // -1.30
  const halfX = Math.sqrt(Math.max(0.01, R_BACK * R_BACK - dy * dy)); // ~1.90 mm
  const aStart = Math.atan2(dy, halfX); // ángulo lado derecho (+X)
  const aEnd = Math.PI - aStart;        // ángulo lado izquierdo (-X)

  // De izquierda a derecha por la cara plana y vuelta por el arco trasero
  shape.moveTo(-halfX, Y_FLAT);
  shape.lineTo(halfX, Y_FLAT);
  shape.absarc(0, Y_ARC_C, R_BACK, aStart, aEnd, false);
  shape.closePath();

  const b = 0.14;
  const gBody = new THREE.ExtrudeGeometry(shape, {
    depth: H - 2 * b,
    bevelEnabled: true,
    bevelThickness: b,
    bevelSize: b,
    bevelSegments: 1,
    curveSegments: 20,
  });
  gBody.translate(0, 0, b);
  col.add(mCuerpo, gBody);
}

// 2. Tres patas rectas en paso 1.27 mm: 1=C (-1.27), 2=B (0), 3=E (+1.27)
for (const px of [-PITCH, 0, PITCH]) {
  const len = 0.30 - Z_TIP;
  const leg = new THREE.BoxGeometry(LEAD_W, LEAD_W, len);
  leg.translate(px, 0, (0.30 + Z_TIP) / 2);
  col.add(mPata, leg);
}

// 3. Rótulo láser en la cara plana frontal (-Y): dos líneas (P2N / 2222A)
{
  const colText = crearColector();
  addSerigrafia(colText, mRotulo, "P2N", {
    x: 0,
    y: 0.58,
    z: 0,
    height: 0.88,
    stroke: 0.09,
    face: "top",
  });
  addSerigrafia(colText, mRotulo, "2222A", {
    x: 0,
    y: -0.52,
    z: 0,
    height: 0.64,
    stroke: 0.075,
    face: "top",
  });
  const textMesh = colText.buildGroup("rotulo_tmp").children[0];
  const gText = textMesh.geometry;
  // Giramos de plano +Z (texto derecho en XY) a plano frontal mirando hacia -Y
  gText.rotateX(Math.PI / 2);
  gText.translate(0, Y_FLAT - 0.16, H * 0.52);
  col.add(mRotulo, gText);
}

const scene = new THREE.Scene();
scene.add(col.buildGroup("body", [0, 0, 0]));

// Orden onsemi P2N2222A (Style 17) mirando la cara plana (-Y): C (-X), B (0), E (+X)
for (const [nombre, px] of [["C", -PITCH], ["B", 0], ["E", PITCH]]) {
  const n = new THREE.Object3D();
  n.name = "pin_" + nombre;
  n.position.set(px, 0, Z_TIP);
  scene.add(n);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
