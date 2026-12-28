// modelos/componentes/celda-carga-5kg/modelo.mjs
// Célula de carga de barra recta de 5 kg (tipo TAL220B / YZC-131).
// Unidades: mm. +Z arriba. Origen: centro en XY, cara inferior en Z=0.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  tuboCurvo,
  addSerigrafia,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const GLB_PATH = join(dir, "modelo.glb");

// Paleta (8 materiales exactos -> 8 mallas)
const mats = {
  aluminum: new THREE.MeshStandardMaterial({
    name: "aluminum",
    color: 0xc2c7cf, // aluminio mecanizado claro satinado con buen contraste
    roughness: 0.32,
    metalness: 0.86,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x1e2228, // marcas grabadas, flecha, ranuras de rosca interior
    roughness: 0.72,
    metalness: 0.15,
  }),
  resinWhite: new THREE.MeshStandardMaterial({
    name: "resinWhite",
    color: 0xe9eae4, // resina de silicona blanco-lechosa protectora de las galgas
    roughness: 0.26,
    metalness: 0.02,
  }),
  solderSilver: new THREE.MeshStandardMaterial({
    name: "solderSilver",
    color: 0xd0d4da, // puntas estañadas de los 4 cables
    roughness: 0.22,
    metalness: 0.92,
  }),
  wireRed: new THREE.MeshStandardMaterial({
    name: "wireRed",
    color: 0xc92a2a,
    roughness: 0.52,
    metalness: 0.04,
  }),
  wireBlack: new THREE.MeshStandardMaterial({
    name: "wireBlack",
    color: 0x1c2026,
    roughness: 0.55,
    metalness: 0.04,
  }),
  wireWhite: new THREE.MeshStandardMaterial({
    name: "wireWhite",
    color: 0xebedf0,
    roughness: 0.55,
    metalness: 0.02,
  }),
  wireGreen: new THREE.MeshStandardMaterial({
    name: "wireGreen",
    color: 0x2b8a3e,
    roughness: 0.52,
    metalness: 0.04,
  }),
};

const BAR_L = 80.0;
const BAR_W = 12.7;
const BAR_H = 12.7;
const HL = BAR_L / 2;
const HW = BAR_W / 2;

const col = crearColector();

// ============================================================================
// 1. Barra de aluminio con 4 agujeros pasantes (M5 en -X, M4 en +X) y
//    rebaje lateral pasante en forma de "8" (se extruye desde Y con agujeros)
// ============================================================================
const barShape = new THREE.Shape();
// Extruiremos en el plano XY (que luego rotamos para que X=largo, Z=alto, Y=ancho)
// Perfil en el plano XZ (width=80, height=12.7)
const cR = 0.4;
barShape.moveTo(-HL + cR, 0);
barShape.lineTo(HL - cR, 0);
barShape.quadraticCurveTo(HL, 0, HL, cR);
barShape.lineTo(HL, BAR_H - cR);
barShape.quadraticCurveTo(HL, BAR_H, HL - cR, BAR_H);
barShape.lineTo(-HL + cR, BAR_H);
barShape.quadraticCurveTo(-HL, BAR_H, -HL, BAR_H - cR);
barShape.lineTo(-HL, cR);
barShape.quadraticCurveTo(-HL, 0, -HL + cR, 0);
barShape.closePath();

// Agujero central flexural en forma de hueso/8 (dos lóbulos Ø6.2 mm unidos por ranura)
const slotHole = new THREE.Path();
const lobeX = 7.6;
const lobeR = 3.1;
const slotHalfH = 1.65;
const cy = BAR_H / 2;
// Lóbulo izquierdo
slotHole.absarc(-lobeX, cy, lobeR, Math.asin(slotHalfH / lobeR), 2 * Math.PI - Math.asin(slotHalfH / lobeR), false);
// Ranura inferior hacia la derecha
slotHole.lineTo(lobeX - Math.sqrt(lobeR * lobeR - slotHalfH * slotHalfH), cy - slotHalfH);
// Lóbulo derecho
slotHole.absarc(lobeX, cy, lobeR, Math.PI + Math.asin(slotHalfH / lobeR), Math.PI - Math.asin(slotHalfH / lobeR), false);
// Ranura superior de vuelta a la izquierda
slotHole.closePath();
barShape.holes.push(slotHole);

// Extruir la barra a lo largo del ancho (Y = 12.7 mm), pero restando el bisel en Y no,
// haremos la barra sólida con la ranura en Y y luego restaremos visualmente o mejor:
// para que los 4 agujeros verticales en Z sean REALMENTE HUECOS, extruimos en Z desde una Shape en XY
// y en la zona central colocamos dos vigas (superior e inferior) + los extremos con el calado en forma de 8!
// Así tanto los 4 agujeros roscados verticales COMO el hueco en forma de 8 lateral son 100% HUECOS de verdad.

// A. Extremo izquierdo (-40 .. -12) con 2 agujeros M5 huecos (x = -35, -20)
function addEndBlock(xMin, xMax, holesSpec) {
  const s = new THREE.Shape();
  const cr = 0.45;
  s.moveTo(xMin + (xMin === -HL ? cr : 0), -HW);
  s.lineTo(xMax - (xMax === HL ? cr : 0), -HW);
  if (xMax === HL) s.quadraticCurveTo(xMax, -HW, xMax, -HW + cr);
  s.lineTo(xMax, HW - (xMax === HL ? cr : 0));
  if (xMax === HL) s.quadraticCurveTo(xMax, HW, xMax - cr, HW);
  s.lineTo(xMin + (xMin === -HL ? cr : 0), HW);
  if (xMin === -HL) s.quadraticCurveTo(xMin, HW, xMin, HW - cr);
  s.lineTo(xMin, -HW + (xMin === -HL ? cr : 0));
  if (xMin === -HL) s.quadraticCurveTo(xMin, -HW, xMin + cr, -HW);
  s.closePath();

  for (const h of holesSpec) {
    const p = new THREE.Path();
    p.absarc(h.x, 0, h.r, 0, Math.PI * 2, true);
    s.holes.push(p);
  }
  const bev = 0.14;
  const g = new THREE.ExtrudeGeometry(s, {
    depth: BAR_H - bev * 2,
    bevelEnabled: true,
    bevelThickness: bev,
    bevelSize: 0.0,
    bevelSegments: 1,
    curveSegments: 24,
  });
  g.translate(0, 0, bev);
  col.add(mats.aluminum, g);

  // Anillos oscuros finos simulando el fileteado de la rosca interior + borde avellanado
  for (const h of holesSpec) {
    for (let zi = 1.6; zi <= BAR_H - 1.5; zi += 1.35) {
      const th = new THREE.TorusGeometry(h.r - 0.04, 0.09, 6, 22);
      th.translate(h.x, 0, zi);
      col.add(mats.cavityDark, th);
    }
    for (const zMouth of [0.05, BAR_H - 0.05]) {
      const rim = new THREE.TorusGeometry(h.r + 0.06, 0.08, 6, 24);
      rim.translate(h.x, 0, zMouth);
      col.add(mats.cavityDark, rim);
    }
  }
}

addEndBlock(-HL, -11.5, [
  { x: -35.0, r: 2.5 }, // M5
  { x: -20.0, r: 2.5 }, // M5
]);
addEndBlock(11.5, HL, [
  { x: 20.0, r: 2.0 }, // M4
  { x: 35.0, r: 2.0 }, // M4
]);

// B. Sección central (-11.5 .. +11.5) con el hueco real en forma de 8 extruido en Y
const midShape = new THREE.Shape();
midShape.moveTo(-11.55, 0);
midShape.lineTo(11.55, 0);
midShape.lineTo(11.55, BAR_H);
midShape.lineTo(-11.55, BAR_H);
midShape.closePath();

const midHole = new THREE.Path();
const a1 = Math.asin(slotHalfH / lobeR);
midHole.absarc(-lobeX, cy, lobeR, a1, 2 * Math.PI - a1, false);
midHole.lineTo(lobeX - Math.sqrt(lobeR * lobeR - slotHalfH * slotHalfH), cy - slotHalfH);
midHole.absarc(lobeX, cy, lobeR, Math.PI + a1, Math.PI - a1, false);
midHole.closePath();
midShape.holes.push(midHole);

const gMid = new THREE.ExtrudeGeometry(midShape, {
  depth: BAR_W,
  bevelEnabled: false,
  curveSegments: 24,
});
gMid.rotateX(Math.PI / 2);
gMid.translate(0, HW, 0);
col.add(mats.aluminum, gMid);

// ============================================================================
// 2. Resina protectora blanca/lechosa sobre las galgas (cara superior e inferior)
// ============================================================================
function addResinBlob(zBase, dir) {
  const s = new THREE.Shape();
  const rw = 11.4;
  const rd = 5.4;
  s.moveTo(-rw + 1.5, -rd);
  s.lineTo(rw - 1.5, -rd);
  s.quadraticCurveTo(rw, -rd, rw, -rd + 1.5);
  s.lineTo(rw, rd - 1.5);
  s.quadraticCurveTo(rw, rd, rw - 1.5, rd);
  s.lineTo(-rw + 1.5, rd);
  s.quadraticCurveTo(-rw, rd, -rw, rd - 1.5);
  s.lineTo(-rw, -rd + 1.5);
  s.quadraticCurveTo(-rw, -rd, -rw + 1.5, -rd);
  s.closePath();

  const g = new THREE.ExtrudeGeometry(s, {
    depth: 0.35,
    bevelEnabled: true,
    bevelThickness: 0.3,
    bevelSize: 0.35,
    bevelSegments: 3,
    curveSegments: 16,
  });
  if (dir < 0) {
    g.rotateX(Math.PI);
    g.translate(0, 0, zBase);
  } else {
    g.translate(0, 0, zBase);
  }
  col.add(mats.resinWhite, g);
}
addResinBlob(BAR_H, 1);
addResinBlob(0, -1);

// Gota lateral de resina sellando la salida del cable en la cara -X
const gGrommet = new THREE.CylinderGeometry(3.2, 3.8, 2.2, 18);
gGrommet.rotateZ(Math.PI / 2);
gGrommet.scale(1.0, 1.35, 0.78);
gGrommet.translate(-HL - 0.8, 0, cy);
col.add(mats.resinWhite, gGrommet);

// Cavidad oscura en la boca del pasacables para que los 4 hilos parezcan embebidos
const gGromHole = new THREE.CylinderGeometry(2.6, 2.6, 0.35, 16);
gGromHole.rotateZ(Math.PI / 2);
gGromHole.scale(1.0, 1.35, 0.56);
gGromHole.translate(-HL - 1.82, 0, cy);
col.add(mats.cavityDark, gGromHole);

// ============================================================================
// 3. Flecha de dirección de fuerza (-Z) y marca "5KG" grabadas en ambos lados
// ============================================================================
for (const sideY of [-1, 1]) {
  const yFace = sideY * (HW + 0.04);
  // Flecha hacia abajo (-Z) en el extremo de carga (x = +27.5)
  const arrowShape = new THREE.Shape();
  arrowShape.moveTo(-0.7, 9.8);
  arrowShape.lineTo(0.7, 9.8);
  arrowShape.lineTo(0.7, 5.2);
  arrowShape.lineTo(2.1, 5.2);
  arrowShape.lineTo(0.0, 2.4);
  arrowShape.lineTo(-2.1, 5.2);
  arrowShape.lineTo(-0.7, 5.2);
  arrowShape.closePath();

  const gArrow = new THREE.ShapeGeometry(arrowShape);
  if (sideY < 0) {
    gArrow.rotateX(Math.PI / 2);
  } else {
    gArrow.rotateX(Math.PI / 2);
    gArrow.rotateZ(Math.PI);
  }
  gArrow.translate(27.5, yFace, 0);
  col.add(mats.cavityDark, gArrow);

  // Texto "5KG" en el extremo fijo (x = -27.5)
  const gTextDummy = crearColector();
  addSerigrafia(gTextDummy, mats.cavityDark, "5KG", {
    x: 0,
    y: 0,
    z: 0,
    height: 3.1,
    stroke: 0.36,
    align: "center",
    face: "top",
  });
  const textGrp = gTextDummy.buildGroup("txt");
  textGrp.traverse((o) => {
    if (!o.isMesh) return;
    const g = o.geometry.clone();
    if (sideY < 0) {
      g.rotateX(Math.PI / 2);
    } else {
      g.rotateX(Math.PI / 2);
      g.rotateZ(Math.PI);
    }
    g.translate(-27.5, yFace, cy);
    col.add(mats.cavityDark, g);
  });
}

// ============================================================================
// 4. Cuatro cables (Rojo E+, Negro E-, Blanco A-, Verde A+) saliendo hacia -X
// ============================================================================
const wires = [
  { name: "E+", mat: mats.wireRed, yEnd: 3.0 },
  { name: "E-", mat: mats.wireBlack, yEnd: 1.0 },
  { name: "A-", mat: mats.wireWhite, yEnd: -1.0 },
  { name: "A+", mat: mats.wireGreen, yEnd: -3.0 },
];

for (let i = 0; i < wires.length; i++) {
  const w = wires[i];
  const yStart = (1.5 - i) * 1.45;
  const xTip = -76.0;
  const xStrip = -72.2;
  const pts = [
    [-HL, yStart * 0.7, cy],
    [-HL - 6.0, yStart, cy],
    [-58.0, w.yEnd * 0.9, cy - 0.6],
    [xStrip, w.yEnd, cy],
  ];
  const gWire = tuboCurvo(pts, 0.72, 18, 12);
  col.add(w.mat, gWire);

  // Punta metálica estañada del cable
  const gTip = new THREE.CylinderGeometry(0.42, 0.42, xStrip - xTip, 12);
  gTip.rotateZ(Math.PI / 2);
  gTip.translate((xStrip + xTip) / 2, w.yEnd, cy);
  col.add(mats.solderSilver, gTip);
}

// Escena final
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

// Nodos vacíos de pines en las puntas de los 4 cables
for (const w of wires) {
  const pNode = new THREE.Object3D();
  pNode.name = "pin_" + w.name;
  pNode.position.set(-76.0, w.yEnd, cy);
  scene.add(pNode);
}

// Marcas de tornillos (2× M5 fijos + 2× M4 carga)
const screwXs = [-35.0, -20.0, 20.0, 35.0];
for (let i = 0; i < screwXs.length; i++) {
  const mNode = new THREE.Object3D();
  mNode.name = "tornillo_" + (i + 1);
  mNode.position.set(screwXs[i], 0.0, BAR_H);
  scene.add(mNode);
}

const bytes = await exportarGLB(scene, GLB_PATH);
console.log(`celda-carga-5kg: ${(bytes / 1024).toFixed(1)} kB`);
