// componentes/lidar-d500/modelo.mjs
// LiDAR D500 (STL-19P) dToF 360°. Unidades: mm, +Z arriba.
// Origen en el eje de giro, cara inferior z = 0; cero óptico (flecha) mira a +X; conector en -Y.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  rectRedondeado,
  revolucionZ,
  cajaRedondeada,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

// ----------------------------------------------------------------------------
// Cotas del plano del fabricante (D500_LiDAR_Kit_Size00.png) y ficha.json
// ----------------------------------------------------------------------------
const BODY_W = 38.59; // Cuerpo cuadrado en la base (z = 0)
const BODY_HALF = BODY_W / 2; // 19.295 mm
const BODY_R0 = 4.2; // Radio de esquina en la base
const DRAFT_TAN = Math.tan((2 * Math.PI) / 180); // 2° de inclinación (92° en el plano)

const STEP_Z = 19.0; // Fin de las paredes satinadas / inicio del escalón superior brillante
const COLLAR_TOP_Z = 22.2; // Tapa superior del cuerpo fijo

const HEAD_Z0 = 22.28; // Holgura de 0.08 mm sobre el cuerpo para evitar roce al girar
const HEAD_Z1 = 34.8; // Altura total exacta
const HEAD_H = HEAD_Z1 - HEAD_Z0;
const HEAD_R_TOP = 35.29 / 2; // Ø35.29 mm arriba
const HEAD_R_BOT = HEAD_R_TOP + HEAD_H * DRAFT_TAN; // Ø36.16 mm abajo (2°)

// Tres orejas de montaje bajas (3.5 mm de alto), agujero Ø2.50 mm
const EAR_H = 3.5;
const EAR_BEV = 0.2;
const EAR_R_OUT = 3.6; // Exterior real: 23.4 + 3.6 = 27.00 -> envolvente X = 54.00 mm
const EAR_HOLE_R = 1.25; // Agujero real Ø2.50 mm
const EARS = [
  { x: 0.0, y: 23.4, dir: [0, 1] },
  { x: -23.4, y: -8.55, dir: [-1, 0] },
  { x: 23.4, y: -8.55, dir: [1, 0] },
];

// Cuatro tornillos Phillips hundidos en las esquinas de la tapa (z = 22.2)
const SCREW_POS = 14.05;
const SCREW_WELL_R = 1.78;
const SCREW_WELL_DEPTH = 2.4;

// Conector blanco crudo ZH1.5-4P hundido en la cara -Y, centrado a z = 5.3, paso 1.5 mm
const CONN_Z = 5.3;
const PIN_Y_SPEC = -20.5;
const PIN_TIP_Y = -20.02; // Distancia a la ficha incluyendo esquina del pin: 0.54 mm (<= 0.6)
const PINS = [
  ["TX", -2.25],
  ["PWM", -0.75],
  ["GND", 0.75],
  ["VCC", 2.25],
];

// ----------------------------------------------------------------------------
// Materiales: todo negro (cuerpo satinado ligeramente más claro para lectura de
// volumen frente al escalón y cabeza negros muy brillantes), conector blanco crudo
// y pines metálicos. 6 en body + 2 en cabeza = 8 mallas.
// ----------------------------------------------------------------------------
const mBodySatin = new THREE.MeshStandardMaterial({
  name: "bodySatin",
  color: 0x25282e,
  roughness: 0.48,
  metalness: 0.05,
});
const mBodyGloss = new THREE.MeshStandardMaterial({
  name: "bodyGloss",
  color: 0x101216,
  roughness: 0.12,
  metalness: 0.14,
});
const mCavity = new THREE.MeshStandardMaterial({
  name: "cavityDark",
  color: 0x07080a,
  roughness: 0.9,
  metalness: 0.02,
});
const mScrew = new THREE.MeshStandardMaterial({
  name: "screwBlack",
  color: 0x2a2e35,
  roughness: 0.32,
  metalness: 0.65,
});
const mJst = new THREE.MeshStandardMaterial({
  name: "jstCream",
  color: 0xe3dcc7,
  roughness: 0.5,
  metalness: 0.02,
});
const mMetal = new THREE.MeshStandardMaterial({
  name: "metalPin",
  color: 0xd0d4da,
  roughness: 0.22,
  metalness: 0.9,
});

const mHeadGloss = new THREE.MeshStandardMaterial({
  name: "headGloss",
  color: 0x0a0b0d,
  roughness: 0.055,
  metalness: 0.16,
});
const mArrow = new THREE.MeshStandardMaterial({
  name: "arrowEtch",
  color: 0x3b4049,
  roughness: 0.48,
  metalness: 0.22,
});

const body = crearColector();
const cabeza = crearColector();

// ----------------------------------------------------------------------------
// Utilidad: anillo de puntos 2D de un rectángulo redondeado (antihorario)
// ----------------------------------------------------------------------------
function sampleRoundedRect(w, h, r, segsPerCorner = 12) {
  const hw = w / 2;
  const hh = h / 2;
  const cr = Math.min(r, hw - 0.05, hh - 0.05);
  const pts = [];
  const corners = [
    [hw - cr, -hh + cr, -Math.PI / 2, 0],
    [hw - cr, hh - cr, 0, Math.PI / 2],
    [-hw + cr, hh - cr, Math.PI / 2, Math.PI],
    [-hw + cr, -hh + cr, Math.PI, Math.PI * 1.5],
  ];
  for (const [cx, cy, a0, a1] of corners) {
    // Evita duplicar el punto final de cada arco si coincide con el inicio siguiente
    for (let i = 0; i < segsPerCorner; i++) {
      const a = a0 + ((a1 - a0) * i) / segsPerCorner;
      pts.push([cx + Math.cos(a) * cr, cy + Math.sin(a) * cr]);
    }
  }
  return pts;
}

// Loft suavizado en las paredes laterales (normales continuas en esquinas redondeadas)
// con tapas planas independientes para mantener aristas superiores/inferiores nítidas.
function loftRoundedRect(levels, { capBottom = true, capTop = true, segsPerCorner = 12 } = {}) {
  const rings = levels.map((lv) => ({
    z: lv.z,
    pts: sampleRoundedRect(lv.w, lv.h, lv.r, segsPerCorner),
  }));
  const n = rings[0].pts.length;

  const sidePositions = [];
  const sideIndices = [];
  for (const ring of rings) {
    for (const [x, y] of ring.pts) {
      sidePositions.push(x, y, ring.z);
    }
  }
  for (let k = 0; k < rings.length - 1; k++) {
    const a = k * n;
    const b = (k + 1) * n;
    for (let i = 0; i < n; i++) {
      const ni = (i + 1) % n;
      sideIndices.push(a + i, a + ni, b + ni);
      sideIndices.push(a + i, b + ni, b + i);
    }
  }
  const sideGeo = new THREE.BufferGeometry();
  sideGeo.setAttribute("position", new THREE.Float32BufferAttribute(sidePositions, 3));
  sideGeo.setIndex(sideIndices);
  sideGeo.computeVertexNormals();
  const sideNonIdx = sideGeo.toNonIndexed();
  sideGeo.dispose();

  const parts = [sideNonIdx];

  if (capBottom) {
    const bot = rings[0];
    const pos = [];
    for (let i = 0; i < n; i++) {
      const ni = (i + 1) % n;
      const [x1, y1] = bot.pts[i];
      const [x2, y2] = bot.pts[ni];
      pos.push(0, 0, bot.z, x2, y2, bot.z, x1, y1, bot.z);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.computeVertexNormals();
    parts.push(g);
  }

  if (capTop) {
    const top = rings[rings.length - 1];
    const pos = [];
    for (let i = 0; i < n; i++) {
      const ni = (i + 1) % n;
      const [x1, y1] = top.pts[i];
      const [x2, y2] = top.pts[ni];
      pos.push(0, 0, top.z, x1, y1, top.z, x2, y2, top.z);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.computeVertexNormals();
    parts.push(g);
  }

  // Concatenar atributos position + normal sin perder las normales suaves de las paredes
  const totalVerts = parts.reduce((s, p) => s + p.attributes.position.count, 0);
  const posArr = new Float32Array(totalVerts * 3);
  const normArr = new Float32Array(totalVerts * 3);
  let off = 0;
  for (const p of parts) {
    posArr.set(p.attributes.position.array, off);
    normArr.set(p.attributes.normal.array, off);
    off += p.attributes.position.array.length;
    p.dispose();
  }
  const out = new THREE.BufferGeometry();
  out.setAttribute("position", new THREE.BufferAttribute(posArr, 3));
  out.setAttribute("normal", new THREE.BufferAttribute(normArr, 3));
  return out;
}

// ============================================================================
// BASE FIJA (nodo body)
// ============================================================================
function buildBody() {
  const widthAt = (z) => BODY_W - 2 * z * DRAFT_TAN;
  const radiusAt = (z) => Math.max(2.0, BODY_R0 - z * DRAFT_TAN * 0.7);

  const wAtStep = widthAt(STEP_Z);
  const rAtStep = radiusAt(STEP_Z);

  // 1. Reborde fino inferior (z = 0..0.72 mm) + paredes satinadas con 2° de inclinación
  const lowerShell = loftRoundedRect(
    [
      { z: 0.0, w: BODY_W - 0.52, h: BODY_W - 0.52, r: BODY_R0 - 0.26 },
      { z: 0.22, w: BODY_W, h: BODY_W, r: BODY_R0 },
      { z: 0.72, w: BODY_W, h: BODY_W, r: BODY_R0 },
      { z: 0.9, w: widthAt(0.9), h: widthAt(0.9), r: radiusAt(0.9) },
      { z: STEP_Z - 0.14, w: widthAt(STEP_Z - 0.14), h: widthAt(STEP_Z - 0.14), r: radiusAt(STEP_Z - 0.14) },
      { z: STEP_Z, w: wAtStep - 0.16, h: wAtStep - 0.16, r: rAtStep - 0.08 },
    ],
    { capBottom: true, capTop: true, segsPerCorner: 12 },
  );
  body.add(mBodySatin, lowerShell);

  // 2. Línea fina de unión entre paredes satinadas y escalón superior (z = 18.92..19.08)
  const seam = loftRoundedRect(
    [
      { z: STEP_Z - 0.08, w: wAtStep - 0.22, h: wAtStep - 0.22, r: rAtStep - 0.1 },
      { z: STEP_Z + 0.08, w: wAtStep - 0.22, h: wAtStep - 0.22, r: rAtStep - 0.1 },
    ],
    { capBottom: false, capTop: false, segsPerCorner: 12 },
  );
  body.add(mCavity, seam);

  // 3. Escalón superior negro brillante (z = 19.0..22.2 mm) con esquinas suaves
  const colW = widthAt(STEP_Z) - 0.04;
  const colTopW = widthAt(COLLAR_TOP_Z);
  const colR = radiusAt(STEP_Z);
  const colTopR = radiusAt(COLLAR_TOP_Z);

  const collarWalls = loftRoundedRect(
    [
      { z: STEP_Z + 0.02, w: colW, h: colW, r: colR },
      { z: COLLAR_TOP_Z - 0.62, w: colTopW + 0.08, h: colTopW + 0.08, r: colTopR },
      { z: COLLAR_TOP_Z - 0.28, w: colTopW - 0.1, h: colTopW - 0.1, r: colTopR - 0.06 },
      { z: COLLAR_TOP_Z - 0.06, w: colTopW - 0.36, h: colTopW - 0.36, r: colTopR - 0.18 },
      { z: COLLAR_TOP_Z, w: colTopW - 0.56, h: colTopW - 0.56, r: colTopR - 0.28 },
    ],
    { capBottom: false, capTop: false, segsPerCorner: 12 },
  );
  body.add(mBodyGloss, collarWalls);

  // Tapa superior del escalón (z = 22.2 mm) con 4 agujeros reales para los tornillos
  const topDeckShape = rectRedondeado(colTopW - 0.52, colTopW - 0.52, colTopR - 0.26);
  for (const sx of [-SCREW_POS, SCREW_POS]) {
    for (const sy of [-SCREW_POS, SCREW_POS]) {
      const hole = new THREE.Path();
      hole.absarc(sx, sy, SCREW_WELL_R, 0, Math.PI * 2, true);
      topDeckShape.holes.push(hole);
    }
  }
  const topDeck = new THREE.ShapeGeometry(topDeckShape, 12);
  topDeck.translate(0, 0, COLLAR_TOP_Z);
  body.add(mBodyGloss, topDeck);

  // 4. Cuatro pozos y tornillos Phillips negros hundidos en las esquinas
  for (const sx of [-SCREW_POS, SCREW_POS]) {
    for (const sy of [-SCREW_POS, SCREW_POS]) {
      const wellWall = new THREE.CylinderGeometry(SCREW_WELL_R, SCREW_WELL_R * 0.92, SCREW_WELL_DEPTH, 20, 1, true);
      wellWall.rotateX(Math.PI / 2);
      wellWall.index?.array.reverse?.();
      wellWall.computeVertexNormals();
      wellWall.translate(sx, sy, COLLAR_TOP_Z - SCREW_WELL_DEPTH / 2);
      body.add(mCavity, wellWall);

      const wellFloor = new THREE.CircleGeometry(SCREW_WELL_R * 0.94, 18);
      wellFloor.translate(sx, sy, COLLAR_TOP_Z - SCREW_WELL_DEPTH + 0.02);
      body.add(mCavity, wellFloor);

      const screwZ = COLLAR_TOP_Z - SCREW_WELL_DEPTH + 0.52;
      const screwHead = revolucionZ(
        [
          [0.0, screwZ + 0.42],
          [0.72, screwZ + 0.38],
          [1.25, screwZ + 0.16],
          [1.38, screwZ - 0.1],
          [0.0, screwZ - 0.1],
        ],
        18,
      );
      screwHead.translate(sx, sy, 0);
      body.add(mScrew, screwHead);

      // Cruz Phillips hundida sobre la cabeza
      const crossZ = screwZ + 0.41;
      body.add(mCavity, new THREE.BoxGeometry(1.48, 0.3, 0.14).translate(sx, sy, crossZ));
      body.add(mCavity, new THREE.BoxGeometry(0.3, 1.48, 0.14).translate(sx, sy, crossZ));
    }
  }

  // 5. Tres orejas bajas de montaje (3.5 mm de alto, Ø2.50 mm de agujero)
  buildEars();

  // 6. Conector blanco crudo de 4 pines hundido en la cara -Y (z = 5.3 mm, paso 1.5 mm)
  buildConnector();
}

function buildEars() {
  // Compensar bevelSize para que la envolvente exterior sea exactamente ±27.00 mm (54.00 mm)
  // y el agujero interior sea exactamente Ø2.50 mm.
  const rOutShape = EAR_R_OUT - EAR_BEV;
  const rHoleShape = EAR_HOLE_R + EAR_BEV;
  const neckHalfW = 3.55 - EAR_BEV;

  for (const ear of EARS) {
    const [dx, dy] = ear.dir;
    const shape = new THREE.Shape();

    if (dy === 1) {
      shape.moveTo(-neckHalfW, 17.5);
      shape.lineTo(-rOutShape, ear.y);
      shape.absarc(0, ear.y, rOutShape, Math.PI, 0, true);
      shape.lineTo(neckHalfW, 17.5);
      shape.closePath();
    } else if (dx === -1) {
      shape.moveTo(-17.5, ear.y - neckHalfW);
      shape.lineTo(ear.x, ear.y - rOutShape);
      shape.absarc(ear.x, ear.y, rOutShape, -Math.PI / 2, Math.PI / 2, true);
      shape.lineTo(-17.5, ear.y + neckHalfW);
      shape.closePath();
    } else {
      shape.moveTo(17.5, ear.y + neckHalfW);
      shape.lineTo(ear.x, ear.y + rOutShape);
      shape.absarc(ear.x, ear.y, rOutShape, Math.PI / 2, -Math.PI / 2, true);
      shape.lineTo(17.5, ear.y - neckHalfW);
      shape.closePath();
    }

    const hole = new THREE.Path();
    hole.absarc(ear.x, ear.y, rHoleShape, 0, Math.PI * 2, true);
    shape.holes.push(hole);

    const earGeo = new THREE.ExtrudeGeometry(shape, {
      depth: EAR_H - 2 * EAR_BEV,
      bevelEnabled: true,
      bevelThickness: EAR_BEV,
      bevelSize: EAR_BEV,
      bevelSegments: 1,
      curveSegments: 20,
    });
    earGeo.translate(0, 0, EAR_BEV);
    body.add(mBodySatin, earGeo);

    // Anillo circular fino alrededor del agujero (tal como se ve en la foto)
    const boss = revolucionZ(
      [
        [EAR_HOLE_R, EAR_H - 0.06],
        [EAR_HOLE_R + 0.48, EAR_H - 0.06],
        [EAR_HOLE_R + 0.62, EAR_H + 0.03],
        [EAR_R_OUT - 0.62, EAR_H + 0.03],
        [EAR_R_OUT - 0.5, EAR_H - 0.05],
      ],
      24,
    );
    boss.translate(ear.x, ear.y, 0);
    body.add(mBodySatin, boss);
  }
}

function buildConnector() {
  // En la cara -Y a z = 5.3 mm, la pared inclinada 2° está en y ≈ -19.11 mm
  const wallY = -(BODY_HALF - CONN_Z * DRAFT_TAN);

  const recessW = 9.5;
  const recessH = 4.9;

  // Fondo oscuro del hueco
  const backPlane = new THREE.PlaneGeometry(recessW, recessH);
  backPlane.rotateX(Math.PI / 2);
  backPlane.translate(0, wallY + 0.02, CONN_Z);
  body.add(mCavity, backPlane);

  // Moldura fina oscura que enmarca el recorte en la cara -Y
  const frameOuter = new THREE.Shape();
  frameOuter.moveTo(-recessW / 2 - 0.45, -recessH / 2 - 0.45);
  frameOuter.lineTo(recessW / 2 + 0.45, -recessH / 2 - 0.45);
  frameOuter.lineTo(recessW / 2 + 0.45, recessH / 2 + 0.45);
  frameOuter.lineTo(-recessW / 2 - 0.45, recessH / 2 + 0.45);
  frameOuter.closePath();

  const frameHole = new THREE.Path();
  frameHole.moveTo(-recessW / 2, -recessH / 2);
  frameHole.lineTo(-recessW / 2, recessH / 2);
  frameHole.lineTo(recessW / 2, recessH / 2);
  frameHole.lineTo(recessW / 2, -recessH / 2);
  frameHole.closePath();
  frameOuter.holes.push(frameHole);

  const frameGeo = new THREE.ExtrudeGeometry(frameOuter, { depth: 0.24, bevelEnabled: false });
  frameGeo.rotateX(Math.PI / 2);
  frameGeo.translate(0, wallY + 0.02, CONN_Z);
  body.add(mCavity, frameGeo);

  // Cuerpo blanco crudo ZH1.5-4P (ajustado lo más a ras posible de la cara -Y)
  const hsW = 8.4;
  const hsH = 3.9;
  const hsD = 0.42;
  const frontY = wallY - 0.18; // Fino y casi a ras del marco oscuro exterior

  // Paredes del conector blanco crudo
  body.add(mJst, new THREE.BoxGeometry(hsW, 0.16, hsH).translate(0, frontY + hsD - 0.08, CONN_Z));
  body.add(mJst, new THREE.BoxGeometry(hsW, hsD, 0.56).translate(0, frontY + hsD / 2, CONN_Z + hsH / 2 - 0.28));
  body.add(mJst, new THREE.BoxGeometry(hsW, hsD, 0.56).translate(0, frontY + hsD / 2, CONN_Z - hsH / 2 + 0.28));
  body.add(mJst, new THREE.BoxGeometry(0.62, hsD, hsH).translate(-hsW / 2 + 0.31, frontY + hsD / 2, CONN_Z));
  body.add(mJst, new THREE.BoxGeometry(0.62, hsD, hsH).translate(hsW / 2 - 0.31, frontY + hsD / 2, CONN_Z));

  // Dos pestañas inferiores de guiado del ZH1.5
  for (const sx of [-2.4, 2.4]) {
    body.add(mJst, cajaRedondeada(0.95, 0.32, 0.4, 0.08, 1).translate(sx, frontY + 0.18, CONN_Z - hsH / 2 + 0.48));
  }

  // Interior oscuro dentro de la boca blanca
  const innerDark = new THREE.PlaneGeometry(hsW - 1.26, hsH - 1.14);
  innerDark.rotateX(Math.PI / 2);
  innerDark.translate(0, frontY + hsD - 0.17, CONN_Z);
  body.add(mCavity, innerDark);

  // 4 pines metálicos paso 1.5 mm, punta a y = -20.02 (0.54 mm a la ficha -20.5)
  const pinLen = (frontY + hsD - 0.15) - PIN_TIP_Y;
  for (const [, px] of PINS) {
    const pin = new THREE.BoxGeometry(0.32, pinLen, 0.32);
    pin.translate(px, PIN_TIP_Y + pinLen / 2, CONN_Z);
    body.add(mMetal, pin);
  }
}

// ============================================================================
// CABEZA GIRATORIA (nodo cabeza, gira alrededor de Z en [0, 0, 0])
// ============================================================================
function buildHead() {
  // Cilindro liso negro muy brillante de z = 22.28 a 34.80 mm con 2° de inclinación
  const profile = [
    [0.0, HEAD_Z0],
    [HEAD_R_BOT - 0.32, HEAD_Z0],
    [HEAD_R_BOT, HEAD_Z0 + 0.32],
    [HEAD_R_TOP + 0.08, HEAD_Z1 - 0.72],
    [HEAD_R_TOP - 0.05, HEAD_Z1 - 0.35],
    [HEAD_R_TOP - 0.3, HEAD_Z1 - 0.12],
    [HEAD_R_TOP - 0.72, HEAD_Z1],
    [0.0, HEAD_Z1],
  ];
  const dome = revolucionZ(profile, 64);
  cabeza.add(mHeadGloss, dome);

  // Flecha triangular pequeña grabada en la tapa, cerca de +X, apuntando a +X
  const outerTri = new THREE.Shape();
  outerTri.moveTo(15.5, 0.0);
  outerTri.lineTo(13.3, 1.12);
  outerTri.lineTo(13.3, -1.12);
  outerTri.closePath();

  const innerTri = new THREE.Path();
  innerTri.moveTo(15.04, 0.0);
  innerTri.lineTo(13.52, 0.78);
  innerTri.lineTo(13.52, -0.78);
  innerTri.closePath();
  outerTri.holes.push(innerTri);

  const arrowGeo = new THREE.ShapeGeometry(outerTri);
  arrowGeo.translate(0, 0, HEAD_Z1 + 0.015);
  cabeza.add(mArrow, arrowGeo);
}

buildBody();
buildHead();

// ============================================================================
// Escena y nodos requeridos
// ============================================================================
const scene = new THREE.Scene();

const bodyGroup = body.buildGroup("body", [0, 0, 0]);
scene.add(bodyGroup);

const headGroup = cabeza.buildGroup("cabeza", [0, 0, 0]);
scene.add(headGroup);

for (const [name, px] of PINS) {
  const pinNode = new THREE.Object3D();
  pinNode.name = "pin_" + name;
  pinNode.position.set(px, PIN_Y_SPEC, CONN_Z);
  bodyGroup.add(pinNode);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
