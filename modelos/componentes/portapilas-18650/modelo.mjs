// modelos/componentes/portapilas-18650/modelo.mjs
// Portapilas de dos celdas 18650 en serie (77.0 x 40.0 x 21.0 mm) con cables rojo/negro.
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
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const OUT = dirname(fileURLToPath(import.meta.url));

const L = 77.0;          // x de -38.5 a +38.5
const W = 40.0;          // y de -20.0 a +20.0
const H = 20.6;          // altura paredes (relieves '+'/'-' llegan a ~21.0)
const BASE_T = 2.0;      // espesor suelo
const WALL_END = 3.0;    // pared en extremos +-X
const X_OUT = L / 2;     // 38.5
const X_IN = X_OUT - WALL_END; // 35.5 (largo interior 71.0 mm)
const Y_HALF = W / 2;    // 20.0
const CY1 = -9.75;       // centro celda 1
const CY2 = 9.75;        // centro celda 2
const CELL_Z = 11.4;     // centro eje celda
const CELL_R = 9.3;      // radio interior cuna (Ø 18.6 mm)
const HOLE_X = 20.0;     // taladros M3 en (-20, 0) y (+20, 0)
const HOLE_R = 1.6;      // Ø 3.2 mm

const mats = {
  holderBlack: new THREE.MeshStandardMaterial({
    name: "holderBlack",
    color: 0x1a1e23,
    roughness: 0.62,
    metalness: 0.04,
  }),
  contactNickel: new THREE.MeshStandardMaterial({
    name: "contactNickel",
    color: 0xcfd4dc,
    roughness: 0.24,
    metalness: 0.90,
  }),
  wireRed: new THREE.MeshStandardMaterial({
    name: "wireRed",
    color: 0xb62624,
    roughness: 0.54,
    metalness: 0.04,
  }),
  wireBlack: new THREE.MeshStandardMaterial({
    name: "wireBlack",
    color: 0x121417,
    roughness: 0.62,
    metalness: 0.04,
  }),
  solderSilver: new THREE.MeshStandardMaterial({
    name: "solderSilver",
    color: 0xd8dce2,
    roughness: 0.20,
    metalness: 0.92,
  }),
};

const col = crearColector();

function addCaja(mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// Signo "+" o "-" en relieve sobre el plástico
function addRelieveSigno(mat, signo, x, y, z, size = 4.0, thick = 0.55, height = 0.35) {
  const h = new THREE.BoxGeometry(size, thick, height);
  h.translate(x, y, z + height / 2);
  col.add(mat, h);
  if (signo === "+") {
    const v = new THREE.BoxGeometry(thick, size, height);
    v.translate(x, y, z + height / 2);
    col.add(mat, v);
  }
}

// Base con dos taladros M3 pasantes
const baseShape = rectRedondeado(L, W, 2.0);
for (const hx of [-HOLE_X, HOLE_X]) {
  const hole = new THREE.Path();
  hole.absarc(hx, 0, HOLE_R, 0, Math.PI * 2, true);
  baseShape.holes.push(hole);
}
const baseGeo = new THREE.ExtrudeGeometry(baseShape, {
  depth: BASE_T - 0.30,
  bevelEnabled: true,
  bevelThickness: 0.15,
  bevelSize: 0.12,
  bevelSegments: 1,
  curveSegments: 14,
});
baseGeo.translate(0, 0, 0.15);
col.add(mats.holderBlack, baseGeo);

// Chaflán / refuerzo alrededor de cada taladro M3 (anillo fino)
for (const hx of [-HOLE_X, HOLE_X]) {
  const ringShape = new THREE.Shape();
  ringShape.absarc(0, 0, 3.0, 0, Math.PI * 2, false);
  const inner = new THREE.Path();
  inner.absarc(0, 0, HOLE_R, 0, Math.PI * 2, true);
  ringShape.holes.push(inner);
  const ringGeo = new THREE.ExtrudeGeometry(ringShape, { depth: 0.38, bevelEnabled: false, curveSegments: 16 });
  ringGeo.translate(hx, 0, BASE_T);
  col.add(mats.holderBlack, ringGeo);
}

// Paredes de extremo (-X y +X) con dos hombros superiores redondeados
for (const sx of [-1, 1]) {
  const wx = sx * (X_OUT - WALL_END / 2);
  addCaja(mats.holderBlack, WALL_END, W - 0.6, H - BASE_T + 0.1, wx, 0, BASE_T + (H - BASE_T) / 2, 0.38, 2);
  // Pequeños rebajes / costillas exteriores en las esquinas
  for (const sy of [-1, 1]) {
    addCaja(mats.holderBlack, 0.45, 4.2, 14.5, sx * (X_OUT + 0.10), sy * 15.6, 9.8, 0.15, 1);
  }
}

// Paredes laterales exteriores continuas con dos rebajes suaves (estilo 18650 comercial)
const sideWallH = 15.2;
for (const sy of [-1, 1]) {
  const wy = sy * (Y_HALF - 0.9);
  // Pared baja continua de extremo a extremo
  addCaja(mats.holderBlack, L - 2 * WALL_END + 0.6, 1.8, 10.6, 0, wy, BASE_T + 5.3, 0.28, 1);
  // Dos tramos altos con ligera muesca central para sacar las celdas con el dedo
  for (const [sx0, sx1] of [[-35.2, -10.5], [10.5, 35.2]]) {
    const sl = sx1 - sx0;
    const sc = (sx0 + sx1) / 2;
    addCaja(mats.holderBlack, sl, 1.8, sideWallH - 9.0, sc, wy, BASE_T + 9.0 + (sideWallH - 9.0) / 2, 0.26, 1);
    // Labio superior interior de retención
    addCaja(mats.holderBlack, sl - 2.0, 2.25, 1.35, sc, wy - sy * 0.42, BASE_T + sideWallH - 1.1, 0.22, 1);
  }
}

// Tabique central continuo con rebajes bajos sobre los taladros M3 (x = ±20)
const midWallSegs = [
  [-35.2, -23.6],
  [-16.4, 16.4],
  [23.6, 35.2],
];
for (const [x0, x1] of midWallSegs) {
  const segL = x1 - x0;
  const segX = (x0 + x1) / 2;
  addCaja(mats.holderBlack, segL, 1.5, 13.8, segX, 0, BASE_T + 6.9, 0.22, 1);
}
// Costillas bajas que unen el tabique alrededor del hueco M3 sin taparlo
for (const hx of [-HOLE_X, HOLE_X]) {
  for (const sy of [-1, 1]) {
    addCaja(mats.holderBlack, 7.6, 0.65, 3.2, hx, sy * 2.55, BASE_T + 1.6, 0.14, 1);
  }
}

// Cunas curvas inferiores (3 por celda) que copian el radio real de la celda 18650
for (const cy of [CY1, CY2]) {
  for (const rx of [-28.0, 0.0, 28.0]) {
    const cradle = new THREE.Shape();
    const wHalf = 8.4;
    const hEnd = 4.9;
    const cY = CELL_Z - BASE_T;
    const aStart = -Math.asin(Math.max(-1, Math.min(1, wHalf / CELL_R)));
    cradle.moveTo(-wHalf, 0);
    cradle.lineTo(wHalf, 0);
    cradle.lineTo(wHalf, hEnd);
    // Arco inferior desde derecha hacia izquierda
    cradle.absarc(0, cY, CELL_R, -Math.PI / 2 - aStart, -Math.PI / 2 + aStart, true);
    cradle.lineTo(-wHalf, hEnd);
    cradle.closePath();
    const cGeo = new THREE.ExtrudeGeometry(cradle, { depth: 2.6, bevelEnabled: false, curveSegments: 16 });
    cGeo.rotateX(Math.PI / 2);
    cGeo.rotateZ(Math.PI / 2);
    cGeo.translate(rx - 1.3, cy, BASE_T);
    col.add(mats.holderBlack, cGeo);
  }
}

// Placas de contacto metálicas y resortes cónicos
function addPlacaContacto(cy, xWall, dirIn, isPos) {
  const plateT = 0.42;
  const plateW = 12.2;
  const plateH = 12.6;
  const px = xWall + dirIn * (plateT / 2 + 0.06);
  addCaja(mats.contactNickel, plateT, plateW, plateH, px, cy, CELL_Z, 0.10, 1);
  // Lengüeta doblada superior que abraza el rebaje de la pared
  addCaja(mats.contactNickel, 1.4, 6.2, 0.42, xWall - dirIn * 0.5, cy, CELL_Z + plateH / 2 - 0.15, 0.08, 1);

  if (isPos) {
    // Botón/resalte estampado positivo
    const bump = cilindro(3.4, 2.7, 1.35, "x", 18);
    if (dirIn < 0) bump.rotateZ(Math.PI);
    bump.translate(xWall + dirIn * (plateT + 0.65), cy, CELL_Z);
    col.add(mats.contactNickel, bump);
  }
}

function addMuelleConico(cy, xWall, dirIn) {
  const pts = [];
  const turns = 4.6;
  const steps = 64;
  const rStart = 5.4;
  const rEnd = 1.9;
  const len = 4.2;
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const ang = t * turns * Math.PI * 2;
    const r = rStart + (rEnd - rStart) * t;
    pts.push([
      xWall + dirIn * (0.42 + t * len),
      cy + Math.cos(ang) * r,
      CELL_Z + Math.sin(ang) * r,
    ]);
  }
  col.add(mats.contactNickel, tuboCurvo(pts, 0.40, 62, 8));
}

// Celda 1 (y = CY1): POS en -X, NEG (muelle) en +X
addPlacaContacto(CY1, -X_IN, 1, true);
addPlacaContacto(CY1, X_IN, -1, false);
addMuelleConico(CY1, X_IN, -1);

// Celda 2 (y = CY2): NEG (muelle) en -X, POS en +X
addPlacaContacto(CY2, -X_IN, 1, false);
addMuelleConico(CY2, -X_IN, 1);
addPlacaContacto(CY2, X_IN, -1, true);

// Puente metálico exterior en +X que une celda 1 (-) con celda 2 (+) en serie
addCaja(mats.contactNickel, 0.42, CY2 - CY1 + 5.0, 4.6, X_OUT + 0.24, 0, CELL_Z, 0.08, 1);
// Remaches / pestañas de conexión del puente en +X
for (const cy of [CY1, CY2]) {
  const rivet = cilindro(1.3, 1.3, 0.35, "x", 12);
  rivet.translate(X_OUT + 0.48, cy, CELL_Z);
  col.add(mats.solderSilver, rivet);
}

// Terminales exteriores en -X para soldar los cables rojo y negro + collarín pasacables
for (const cy of [CY1, CY2]) {
  addCaja(mats.contactNickel, 0.42, 4.8, 5.2, -X_OUT - 0.22, cy, 6.2, 0.08, 1);
  // Pequeña gota de soldadura
  const drop = cilindro(1.15, 0.85, 0.55, "x", 10);
  drop.rotateZ(Math.PI);
  drop.translate(-X_OUT - 0.55, cy, 5.6);
  col.add(mats.solderSilver, drop);
  // Collarín de alivio de tensión en el arranque del cable
  const boot = cilindro(1.15, 1.05, 0.8, "x", 12);
  boot.translate(-X_OUT - 0.85, cy, 5.5);
  col.add(mats.holderBlack, boot);
}

// Relieves de polaridad '+' y '-' en el fondo de las cunas y en la parte superior de las paredes de extremo
addRelieveSigno(mats.holderBlack, "+", -29.0, CY1, BASE_T + 0.02, 4.6, 0.72, 0.36);
addRelieveSigno(mats.holderBlack, "-", 29.0, CY1, BASE_T + 0.02, 4.6, 0.72, 0.36);
addRelieveSigno(mats.holderBlack, "-", -29.0, CY2, BASE_T + 0.02, 4.6, 0.72, 0.36);
addRelieveSigno(mats.holderBlack, "+", 29.0, CY2, BASE_T + 0.02, 4.6, 0.72, 0.36);

// Relieves superiores en los cantos de extremo
addRelieveSigno(mats.holderBlack, "+", -X_OUT + WALL_END / 2, CY1, H + 0.02, 2.2, 0.45, 0.32);
addRelieveSigno(mats.holderBlack, "-", -X_OUT + WALL_END / 2, CY2, H + 0.02, 2.2, 0.45, 0.32);
addRelieveSigno(mats.holderBlack, "-", X_OUT - WALL_END / 2, CY1, H + 0.02, 2.2, 0.45, 0.32);
addRelieveSigno(mats.holderBlack, "+", X_OUT - WALL_END / 2, CY2, H + 0.02, 2.2, 0.45, 0.32);

// Cables rojo (POS) y negro (NEG) saliendo por -X hasta x = -45.0 mm (con punta estañada en el pin)
const redPts = [
  [-X_OUT - 0.5, CY1, 5.5],
  [-40.8, CY1 + 1.4, 5.2],
  [-42.2, -5.2, 5.05],
  [-43.4, -3.5, 5.0],
];
col.add(mats.wireRed, tuboCurvo(redPts, 0.78, 18, 8));
// Punta estañada POS exactamente en [-45.0, -3.5, 5.0]
const tipPos = cilindro(0.45, 0.45, 1.8, "x", 10);
tipPos.translate(-44.1, -3.5, 5.0);
col.add(mats.solderSilver, tipPos);

const blkPts = [
  [-X_OUT - 0.5, CY2, 5.5],
  [-40.8, CY2 - 1.4, 5.2],
  [-42.2, 5.2, 5.05],
  [-43.4, 3.5, 5.0],
];
col.add(mats.wireBlack, tuboCurvo(blkPts, 0.78, 18, 8));
// Punta estañada NEG exactamente en [-45.0, 3.5, 5.0]
const tipNeg = cilindro(0.45, 0.45, 1.8, "x", 10);
tipNeg.translate(-44.1, 3.5, 5.0);
col.add(mats.solderSilver, tipNeg);

// Escena con nodos y marcas exactas
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

function addEmpty(name, x, y, z) {
  const n = new THREE.Object3D();
  n.name = name;
  n.position.set(x, y, z);
  scene.add(n);
}

addEmpty("pin_POS", -45.0, -3.5, 5.0);
addEmpty("pin_NEG", -45.0, 3.5, 5.0);
addEmpty("celda_1", 0, CY1, CELL_Z);
addEmpty("celda_2", 0, CY2, CELL_Z);
addEmpty("tornillo_1", -HOLE_X, 0, BASE_T);
addEmpty("tornillo_2", HOLE_X, 0, BASE_T);

const bytes = await exportarGLB(scene, join(OUT, "modelo.glb"));
console.log(`portapilas-18650: ${(bytes / 1024).toFixed(1)} kB`);
