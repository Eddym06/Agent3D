// componentes/motor-tt/modelo.mjs
// Motor TT con reductora 1:48 (amarillo clásico de carritos) con eje doble.
// Unidades: mm, +Z arriba, origen en el centro del eje en la cara delantera (z = 0).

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

// ----------------------------------------------------------------------------
// Cotas (según ficha.json)
// ----------------------------------------------------------------------------
const Z_FRONT = 0.0;
const Z_BACK = -18.6;
const Z_MID = -9.3;

const GB_X0 = -11.7;
const GB_X1 = 25.3;
const GB_HY = 11.22;
const GB_CORNER_R = 3.0; // solo esquinas del lado de la oreja (x = -11.7)

const M3_HOLES = [
  [19.85, -8.8],
  [19.85, 8.8],
];
const M3_R = 1.5;

const SCREW_POS = [
  [22.55, -6.37],
  [22.55, 6.37],
];

const NECK_X0 = 25.3;
const NECK_X1 = 36.5;
const NECK_R = 22.4 / 2; // 11.2
const NECK_HZ = (17.0 - 1.6) / 2; // 7.7 -> z de -17.0 a -1.6

const MOTOR_X0 = 36.5;
const MOTOR_CAN_X1 = 50.5;
const MOTOR_CAP_X1 = 53.5;
const MOTOR_R = 20.38 / 2; // 10.19
const MOTOR_HZ = 15.1 / 2; // 7.55 -> z de -16.85 a -1.75

const SHAFT_R = 5.4 / 2; // 2.7
const SHAFT_HALF_FLAT = 3.7 / 2; // 1.85 (planos miran a +X y -X)
const SHAFT_HOLE_R = 1.95 / 2; // 0.975
const SHAFT_Z0 = -27.3;
const SHAFT_Z1 = 9.3;
const BORE_R = SHAFT_R + 0.25; // 2.95 mm: holgura real para giro 360°

const OREJA_X0 = -16.5;
const OREJA_X1 = -11.7;
const OREJA_HY = 2.5;
const OREJA_Z0 = -10.7;
const OREJA_Z1 = -7.9;
const OREJA_HOLE_X = -14.0;
const OREJA_HOLE_R = 1.5;

// ----------------------------------------------------------------------------
// Textura procedural sutil para plástico ABS satinado (evita aspecto plástico liso)
// ----------------------------------------------------------------------------
function crearTexturaGrano(size = 128, base = 98, span = 18, seedInit = 1337) {
  const data = new Uint8Array(size * size * 4);
  let seed = seedInit;
  const rnd = () => {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  for (let i = 0; i < size * size; i++) {
    // Dos muestras promediadas para grano suave tipo inyección ABS
    const v = Math.round(base + ((rnd() + rnd()) * 0.5 - 0.5) * span);
    const k = i * 4;
    data[k] = v;
    data[k + 1] = v;
    data[k + 2] = v;
    data[k + 3] = 255;
  }
  const tex = new THREE.DataTexture(data, size, size, THREE.RGBAFormat);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(3, 3);
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  return tex;
}

const granoTex = crearTexturaGrano(32, 102, 24, 4219);

// ----------------------------------------------------------------------------
// Materiales (10 en body + 1 en eje = 11 mallas <= 12)
// ----------------------------------------------------------------------------
const mats = {
  yellowHousing: new THREE.MeshStandardMaterial({
    name: "yellowHousing",
    color: 0xf4c724,
    roughness: 0.92, // multiplicado por granoTex (~0.34 - 0.44)
    roughnessMap: granoTex,
    metalness: 0.02,
  }),
  steelCan: new THREE.MeshStandardMaterial({
    name: "steelCan",
    color: 0xc2c8cf,
    roughness: 0.30,
    metalness: 0.88,
  }),
  capBlack: new THREE.MeshStandardMaterial({
    name: "capBlack",
    color: 0x1b1f25,
    roughness: 0.54,
    metalness: 0.04,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x16191e,
    roughness: 0.86,
    metalness: 0.08,
  }),
  screwMetal: new THREE.MeshStandardMaterial({
    name: "screwMetal",
    color: 0xcbd1d8,
    roughness: 0.24,
    metalness: 0.9,
  }),
  clearStrap: new THREE.MeshStandardMaterial({
    name: "clearStrap",
    color: 0xeaf0f6,
    roughness: 0.14,
    metalness: 0.03,
    transparent: true,
    opacity: 0.36,
    depthWrite: false,
  }),
  tinnedCopper: new THREE.MeshStandardMaterial({
    name: "tinnedCopper",
    color: 0xd0c3aa,
    roughness: 0.24,
    metalness: 0.9,
  }),
  solderSilver: new THREE.MeshStandardMaterial({
    name: "solderSilver",
    color: 0xd2d6dc,
    roughness: 0.18,
    metalness: 0.94,
  }),
  wireRed: new THREE.MeshStandardMaterial({
    name: "wireRed",
    color: 0xcf2626,
    roughness: 0.46,
    metalness: 0.02,
  }),
  wireBlack: new THREE.MeshStandardMaterial({
    name: "wireBlack",
    color: 0x1f2228,
    roughness: 0.52,
    metalness: 0.02,
  }),
  shaftWhite: new THREE.MeshStandardMaterial({
    name: "shaftWhite",
    color: 0xf1f2ed,
    roughness: 0.38,
    metalness: 0.02,
  }),
};

// ----------------------------------------------------------------------------
// Utilidades geométricas
// ----------------------------------------------------------------------------

// Contorno XY de la reductora: redondeado SOLO en x = x0 (lado oreja)
function makeGearboxShape(x0, x1, hy, rLeft, rRight = 0.25) {
  const s = new THREE.Shape();
  s.moveTo(x0 + rLeft, -hy);
  s.lineTo(x1 - rRight, -hy);
  s.absarc(x1 - rRight, -hy + rRight, rRight, -Math.PI / 2, 0, false);
  s.lineTo(x1, hy - rRight);
  s.absarc(x1 - rRight, hy - rRight, rRight, 0, Math.PI / 2, false);
  s.lineTo(x0 + rLeft, hy);
  s.absarc(x0 + rLeft, hy - rLeft, rLeft, Math.PI / 2, Math.PI, false);
  s.lineTo(x0, -hy + rLeft);
  s.absarc(x0 + rLeft, -hy + rLeft, rLeft, Math.PI, Math.PI * 1.5, false);
  s.closePath();
  return s;
}

// Contorno de motor/cuello en plano YZ (centrado en (0, 0)): curvo en Y, plano en Z
// Como usaremos rotateY(Math.PI/2) para llevar +Z -> +X, el plano local (x, y) pasa a (z, y).
// Así que hacemos los planos en local X = +-halfZ, arcos en local Y = +-r!
function makeFlatCanShapeYZ(r, halfZ) {
  const s = new THREE.Shape();
  const a = Math.asin(THREE.MathUtils.clamp(halfZ / r, -1, 1));
  // Arco superior (+Y): de PI/2 - a a PI/2 + a
  s.absarc(0, 0, r, Math.PI / 2 - a, Math.PI / 2 + a, false);
  // Arco inferior (-Y): de 3*PI/2 - a a 3*PI/2 + a
  s.absarc(0, 0, r, Math.PI * 1.5 - a, Math.PI * 1.5 + a, false);
  s.closePath();
  return s;
}

// Extrusión a lo largo del eje X desde x0 hasta x1, centrada en (y=0, z=Z_MID)
function extrudeAlongX(shape, x0, x1, opts = {}) {
  const bevelT = opts.bevelEnabled ? opts.bevelThickness ?? 0 : 0;
  const depth = Math.max(0.05, x1 - x0 - 2 * bevelT);
  const g = new THREE.ExtrudeGeometry(shape, {
    depth,
    bevelEnabled: false,
    curveSegments: 16,
    ...opts,
  });
  g.translate(0, 0, bevelT);
  g.rotateY(Math.PI / 2);
  g.translate(x0, 0, Z_MID);
  return g;
}

// Contorno del eje doble-D en XY (planos miran a +X y -X)
function makeDoubleDShape(r, halfFlat) {
  const s = new THREE.Shape();
  const a = Math.asin(THREE.MathUtils.clamp(halfFlat / r, -1, 1));
  // Arco superior (+Y): de PI/2 - a a PI/2 + a
  s.absarc(0, 0, r, Math.PI / 2 - a, Math.PI / 2 + a, false);
  // Arco inferior (-Y): de 3*PI/2 - a a 3*PI/2 + a
  s.absarc(0, 0, r, Math.PI * 1.5 - a, Math.PI * 1.5 + a, false);
  s.closePath();
  return s;
}

// Añade los 3 agujeros pasantes reales (+ opcionales alojamientos de tornillo)
// holeExpand compensa el bevelSize de ExtrudeGeometry que cierra los agujeros hacia dentro
function addGearboxHoles(shape, includeScrewPockets = false, holeExpand = 0) {
  const shaftHole = new THREE.Path();
  shaftHole.absarc(0, 0, BORE_R + holeExpand, 0, Math.PI * 2, true);
  shape.holes.push(shaftHole);

  for (const [hx, hy] of M3_HOLES) {
    const h = new THREE.Path();
    h.absarc(hx, hy, M3_R + holeExpand, 0, Math.PI * 2, true);
    shape.holes.push(h);
  }

  if (includeScrewPockets) {
    for (const [sx, sy] of SCREW_POS) {
      const sp = new THREE.Path();
      sp.absarc(sx, sy, 1.55 + holeExpand, 0, Math.PI * 2, true);
      shape.holes.push(sp);
    }
  }
  return shape;
}

// ============================================================================
// 1. Nodo fijo: body
// ============================================================================
const colBody = crearColector();

// --- Reductora en dos mitades con junta fina a media altura (z = -9.3) ---
const gbBev = 0.28;
const gbHalfShape = (withPockets) =>
  addGearboxHoles(
    makeGearboxShape(
      GB_X0 + gbBev,
      GB_X1 - gbBev,
      GB_HY - gbBev,
      GB_CORNER_R - gbBev,
      0.22
    ),
    withPockets,
    gbBev
  );

// Mitad delantera (z = -9.21 a 0.0) con biseles exteriores e interiores en la junta
const gbTop = new THREE.ExtrudeGeometry(gbHalfShape(true), {
  depth: 9.21 - 2 * gbBev,
  bevelEnabled: true,
  bevelThickness: gbBev,
  bevelSize: gbBev,
  bevelSegments: 1,
  curveSegments: 12,
});
gbTop.translate(0, 0, -9.21 + gbBev);
colBody.add(mats.yellowHousing, gbTop);

// Mitad trasera (z = -18.6 a -9.39)
const gbBot = new THREE.ExtrudeGeometry(gbHalfShape(true), {
  depth: 9.21 - 2 * gbBev,
  bevelEnabled: true,
  bevelThickness: gbBev,
  bevelSize: gbBev,
  bevelSegments: 1,
  curveSegments: 12,
});
gbBot.translate(0, 0, -18.6 + gbBev);
colBody.add(mats.yellowHousing, gbBot);

// Junta fina oscura ligeramente hundida en z = -9.3 (evita hueco vacío entre mitades)
const seamShape = addGearboxHoles(
  makeGearboxShape(GB_X0 + 0.32, GB_X1 - 0.28, GB_HY - 0.32, GB_CORNER_R - 0.32, 0.22),
  false
);
const seamGeo = new THREE.ExtrudeGeometry(seamShape, {
  depth: 0.36,
  bevelEnabled: false,
  curveSegments: 10,
});
seamGeo.translate(0, 0, Z_MID - 0.18);
colBody.add(mats.cavityDark, seamGeo);

// Fondo de los alojamientos de tornillos de cierre + cabeza metálica hundida con ranura
for (const [sx, sy] of SCREW_POS) {
  // Tapón interior de la cavidad (entre z = -16.9 y -1.7)
  const wellFront = cilindro(1.62, 1.62, 1.2, "z", 12);
  wellFront.translate(sx, sy, -1.7);
  colBody.add(mats.yellowHousing, wellFront);

  const wellBack = cilindro(1.62, 1.62, 1.2, "z", 12);
  wellBack.translate(sx, sy, -16.9);
  colBody.add(mats.yellowHousing, wellBack);

  // Tornillo pequeño hundido en la cara delantera (z = -1.1 a -0.4)
  const screwHead = revolucionZ(
    [
      [0.01, -1.1],
      [1.25, -1.1],
      [1.25, -0.58],
      [1.08, -0.4],
      [0.01, -0.4],
    ],
    14
  );
  screwHead.translate(sx, sy, 0);
  colBody.add(mats.screwMetal, screwHead);

  // Ranura cruciforme Phillips oscura
  for (const ang of [0, Math.PI / 2]) {
    const slot = new THREE.BoxGeometry(1.42, 0.26, 0.12);
    slot.rotateZ(ang);
    slot.translate(sx, sy, -0.38);
    colBody.add(mats.cavityDark, slot);
  }

  // Tuerca/fondo oscuro hexagonal en la cara trasera (z = -18.0)
  const backPocket = cilindro(1.25, 1.25, 0.4, "z", 6);
  backPocket.translate(sx, sy, -17.95);
  colBody.add(mats.cavityDark, backPocket);
}

// Cerco alrededor del eje en ambas caras (z = 0..0.52 y z = -19.12..-18.6)
for (const [zBase, dirZ] of [
  [Z_FRONT, 1],
  [Z_BACK, -1],
]) {
  const collar = revolucionZ(
    [
      [BORE_R, -0.1],
      [4.2, -0.1],
      [4.05, 0.42],
      [3.82, 0.52],
      [BORE_R + 0.18, 0.52],
      [BORE_R, 0.4],
    ],
    24
  );
  if (dirZ < 0) collar.rotateX(Math.PI);
  collar.translate(0, 0, zBase);
  colBody.add(mats.yellowHousing, collar);
}

// Tope redondo en la cara de atrás (x = 11.25, y = 0, d = 4.0, alto = 1.92 -> z de -20.52 a -18.6)
const topeGeo = revolucionZ(
  [
    [0.01, -0.12],
    [2.0, -0.12],
    [2.0, 1.72],
    [1.8, 1.92],
    [0.01, 1.92],
  ],
  20
);
topeGeo.rotateX(Math.PI);
topeGeo.translate(11.25, 0, Z_BACK);
colBody.add(mats.yellowHousing, topeGeo);

// --- Oreja fina en el extremo (-16.5 a -11.7, y: -2.5..2.5, z: -10.7..-7.9) ---
const orejaBev = 0.14;
const orejaShape = new THREE.Shape();
const ox0 = OREJA_X0 + orejaBev;
const ox1 = OREJA_X1 + 0.6; // solapa dentro de la reductora para unión sólida
const ohy = OREJA_HY - orejaBev;
const oR = 1.15;
orejaShape.moveTo(ox0 + oR, -ohy);
orejaShape.lineTo(ox1, -ohy);
orejaShape.lineTo(ox1, ohy);
orejaShape.lineTo(ox0 + oR, ohy);
orejaShape.absarc(ox0 + oR, ohy - oR, oR, Math.PI / 2, Math.PI, false);
orejaShape.lineTo(ox0, -ohy + oR);
orejaShape.absarc(ox0 + oR, -ohy + oR, oR, Math.PI, Math.PI * 1.5, false);
orejaShape.closePath();

const orejaHole = new THREE.Path();
orejaHole.absarc(OREJA_HOLE_X, 0, OREJA_HOLE_R, 0, Math.PI * 2, true);
orejaShape.holes.push(orejaHole);

const orejaThick = OREJA_Z1 - OREJA_Z0; // 2.8 mm
const orejaGeo = new THREE.ExtrudeGeometry(orejaShape, {
  depth: orejaThick - 2 * orejaBev,
  bevelEnabled: true,
  bevelThickness: orejaBev,
  bevelSize: orejaBev,
  bevelSegments: 1,
  curveSegments: 12,
});
orejaGeo.translate(0, 0, OREJA_Z0 + orejaBev);
colBody.add(mats.yellowHousing, orejaGeo);

// --- Cuello amarillo (x: 25.3..36.5, curvo en Y d=22.4, planos en Z -17.0..-1.6) ---
const neckBev = 0.22;
const neckOuter = makeFlatCanShapeYZ(NECK_R - neckBev, NECK_HZ - neckBev);
// Hueco interior del cuello donde encaja el motor
const neckInnerPts = makeFlatCanShapeYZ(MOTOR_R + 0.08, MOTOR_HZ + 0.08).getPoints(16).reverse();
neckOuter.holes.push(new THREE.Path(neckInnerPts));
const neckGeo = extrudeAlongX(neckOuter, NECK_X0 - 0.5, NECK_X1, {
  bevelEnabled: true,
  bevelThickness: neckBev,
  bevelSize: neckBev,
  bevelSegments: 1,
  curveSegments: 18,
});
colBody.add(mats.yellowHousing, neckGeo);

// Pared trasera interior del cuello (tapa el fondo tras la reductora)
const neckBack = extrudeAlongX(makeFlatCanShapeYZ(NECK_R - 0.25, NECK_HZ - 0.25), NECK_X0 - 0.4, NECK_X0 + 1.6, {
  curveSegments: 16,
});
colBody.add(mats.yellowHousing, neckBack);

// Junta fina entre cuello y reductora (escalón suave de molde)
const neckFlange = extrudeAlongX(makeFlatCanShapeYZ(NECK_R - 0.4, NECK_HZ - 0.1), NECK_X0 - 0.2, NECK_X0 + 0.45, {
  curveSegments: 14,
});
colBody.add(mats.cavityDark, neckFlange);

// Salientes amarillos en ambas caras planas del cuello donde engancha el fleje
for (const sz of [-1, 1]) {
  const zFace = Z_MID + sz * NECK_HZ; // -17.0 y -1.6
  // Perfil rampa en XZ (se levanta hacia -X para retener la ventana del fleje)
  const lugShape = new THREE.Shape();
  lugShape.moveTo(31.4, 0);
  lugShape.lineTo(35.0, 0);
  lugShape.lineTo(34.5, 0.5);
  lugShape.lineTo(32.1, 1.48);
  lugShape.lineTo(31.4, 1.48);
  lugShape.closePath();

  const lugW = 5.2;
  const lugGeo = new THREE.ExtrudeGeometry(lugShape, {
    depth: lugW,
    bevelEnabled: true,
    bevelThickness: 0.1,
    bevelSize: 0.08,
    bevelSegments: 1,
  });
  lugGeo.translate(0, 0, -lugW / 2);
  lugGeo.rotateX(sz > 0 ? Math.PI / 2 : -Math.PI / 2);
  lugGeo.translate(0, 0, zFace);
  colBody.add(mats.yellowHousing, lugGeo);
}

// --- Motor interior (acero cincado + tapa trasera negra, basado en motor-130) ---
const canOuter = makeFlatCanShapeYZ(MOTOR_R, MOTOR_HZ);
const canInnerPts = makeFlatCanShapeYZ(MOTOR_R - 0.72, MOTOR_HZ - 0.72).getPoints(16).reverse();
canOuter.holes.push(new THREE.Path(canInnerPts));
const canShell = extrudeAlongX(canOuter, MOTOR_X0 - 0.6, MOTOR_CAN_X1, {
  curveSegments: 32,
});
colBody.add(mats.steelCan, canShell);

// Núcleo oscuro interior visible por las ranuras de ventilación
const motorCore = extrudeAlongX(makeFlatCanShapeYZ(MOTOR_R - 0.9, MOTOR_HZ - 0.9), MOTOR_X0 - 0.3, MOTOR_CAN_X1 - 0.2, {
  curveSegments: 14,
});
colBody.add(mats.cavityDark, motorCore);

// Ranuras de ventilación estampadas en las dos caras planas del motor
for (const sz of [-1, 1]) {
  const zFace = Z_MID + sz * MOTOR_HZ;
  const frame = cajaRedondeada(4.8, 2.2, 0.18, 0.08, 1);
  frame.translate(43.2, 0, zFace);
  colBody.add(mats.steelCan, frame);
  const slot = new THREE.BoxGeometry(3.8, 1.35, 0.2);
  slot.translate(43.2, 0, zFace + sz * 0.02);
  colBody.add(mats.cavityDark, slot);
}

// Pestañas de engaste del acero sobre la tapa negra (en x = 50.5)
for (const sz of [-1, 1]) {
  const crimp = cajaRedondeada(1.3, 4.4, 0.85, 0.12, 1);
  crimp.translate(MOTOR_CAN_X1 - 0.1, 0, Z_MID + sz * (MOTOR_HZ - 0.25));
  colBody.add(mats.steelCan, crimp);
}

// Tapa trasera de plástico negro (cuerpo principal hasta x = 51.45, dejando a la vista terminales y fleje)
const capBev = 0.2;
const capMain = extrudeAlongX(
  makeFlatCanShapeYZ(MOTOR_R - 0.32 - capBev, MOTOR_HZ - 0.15 - capBev),
  MOTOR_CAN_X1 - 0.25,
  51.45,
  {
    bevelEnabled: true,
    bevelThickness: capBev,
    bevelSize: capBev,
    bevelSegments: 1,
    curveSegments: 18,
  }
);
colBody.add(mats.capBlack, capMain);

// Nervios centrales moldeados en la tapa negra (abrazando el cojinete central, sin tapar terminales en y = +-7)
const capBridge = cajaRedondeada(1.4, 10.2, 14.0, 0.35, 1);
capBridge.translate(51.45, 0, Z_MID);
colBody.add(mats.capBlack, capBridge);

// Centro redondo del cojinete trasero en la tapa negra (hasta x = 53.5)
const rearBoss = revolucionZ(
  [
    [0.01, 0.0],
    [3.05, 0.0],
    [3.05, 0.85],
    [2.65, 1.35],
    [1.3, 1.35],
    [1.2, 1.15],
    [0.01, 1.15],
  ],
  22
);
rearBoss.rotateY(Math.PI / 2);
rearBoss.translate(52.15, 0, Z_MID);
colBody.add(mats.capBlack, rearBoss);

// Pequeño extremo de eje interior asomando en la tapa negra (hasta x = 53.45)
const tinyTip = revolucionZ(
  [
    [0.01, 0],
    [0.95, 0],
    [0.95, 0.35],
    [0.8, 0.45],
    [0.01, 0.45],
  ],
  14
);
tinyTip.rotateY(Math.PI / 2);
tinyTip.translate(52.95, 0, Z_MID);
colBody.add(mats.screwMetal, tinyTip);

// Dos muescas/ranuras de ventilación moldeadas en la tapa negra (y = +-3.6)
for (const sy of [-1, 1]) {
  const vent = new THREE.BoxGeometry(0.42, 1.1, 4.4);
  vent.translate(52.12, sy * 3.7, Z_MID);
  colBody.add(mats.cavityDark, vent);
}

// --- Fleje transparente en U (x: 29.7..52.0, z: -20.5..1.9, ancho_y: 8.5..12.7) ---
const STRAP_W = 10.6; // dentro de [8.5, 12.7]
const STRAP_T = 1.05;

// Brazo superior y brazo inferior con ventana REAL donde asoma el saliente amarillo
for (const sz of [-1, 1]) {
  const zInner = Z_MID + sz * NECK_HZ; // -1.6 o -17.0
  const armS = new THREE.Shape();
  const ax0 = 29.7;
  const ax1 = 50.85;
  const ahy = STRAP_W / 2;
  const aR = 1.0;
  armS.moveTo(ax0 + aR, -ahy);
  armS.lineTo(ax1, -ahy);
  armS.lineTo(ax1, ahy);
  armS.lineTo(ax0 + aR, ahy);
  armS.absarc(ax0 + aR, ahy - aR, aR, Math.PI / 2, Math.PI, false);
  armS.lineTo(ax0, -ahy + aR);
  armS.absarc(ax0 + aR, -ahy + aR, aR, Math.PI, Math.PI * 1.5, false);
  armS.closePath();

  // Ventana real para que asome el saliente amarillo (x de 31.0 a 35.4, y de -2.95 a 2.95)
  const win = new THREE.Path();
  win.moveTo(31.0, -2.95);
  win.lineTo(31.0, 2.95);
  win.lineTo(35.4, 2.95);
  win.lineTo(35.4, -2.95);
  win.closePath();
  armS.holes.push(win);

  const armGeo = new THREE.ExtrudeGeometry(armS, {
    depth: STRAP_T,
    bevelEnabled: true,
    bevelThickness: 0.08,
    bevelSize: 0.06,
    bevelSegments: 1,
    curveSegments: 8,
  });
  armGeo.translate(0, 0, sz > 0 ? zInner + 0.06 : zInner - STRAP_T - 0.06);
  colBody.add(mats.clearStrap, armGeo);
}

// Puente curvo en U detrás de la tapa negra (visible envolviendo el hombro trasero, x hasta 52.0)
const uShape = new THREE.Shape();
const ux0 = 50.6;
const ux1 = 52.0;
const uzTop = 8.9; // relativo a Z_MID -> -9.3 +- 8.9 (-18.2 a -0.4)
const uzIn = 7.75; // relativo a Z_MID -> -9.3 +- 7.75 (-17.05 a -1.55)
const urOut = 1.1;
const urIn = 0.45;

uShape.moveTo(ux0, uzTop);
uShape.lineTo(ux1 - urOut, uzTop);
uShape.absarc(ux1 - urOut, uzTop - urOut, urOut, Math.PI / 2, 0, true);
uShape.lineTo(ux1, -uzTop + urOut);
uShape.absarc(ux1 - urOut, -uzTop + urOut, urOut, 0, -Math.PI / 2, true);
uShape.lineTo(ux0, -uzTop);
uShape.lineTo(ux0, -uzIn);
uShape.lineTo(ux1 - STRAP_T - urIn, -uzIn);
uShape.absarc(ux1 - STRAP_T - urIn, -uzIn + urIn, urIn, -Math.PI / 2, 0, false);
uShape.lineTo(ux1 - STRAP_T, uzIn - urIn);
uShape.absarc(ux1 - STRAP_T - urIn, uzIn - urIn, urIn, 0, Math.PI / 2, false);
uShape.lineTo(ux0, uzIn);
uShape.closePath();

// Dos alas en U rodeando el resalte central de la tapa trasera para dejarlo a la vista
for (const sy of [-1, 1]) {
  const uGeo = new THREE.ExtrudeGeometry(uShape, {
    depth: 2.3,
    bevelEnabled: false,
    curveSegments: 12,
  });
  // rotateX(PI/2) lleva local (x, y, z) -> (x, -z, y); centramos en y = sy * 4.1
  uGeo.translate(0, 0, -1.15 - sy * 4.1);
  uGeo.rotateX(Math.PI / 2);
  uGeo.translate(0, 0, Z_MID);
  colBody.add(mats.clearStrap, uGeo);
}

// --- Terminales de cobre estañado y muñones de cable (M1 negro y M2 rojo) ---
for (const [ty, wireMat] of [
  [-7.0, mats.wireBlack], // M1
  [7.0, mats.wireRed], // M2
]) {
  // Lengüeta metálica plana visible saliendo de la tapa negra (pasa por x = 52.0, y = ty, z = -9.3)
  const tab = new THREE.Shape();
  tab.moveTo(50.2, -1.35);
  tab.lineTo(52.35, -1.35);
  tab.lineTo(52.75, -0.88);
  tab.lineTo(52.75, 0.88);
  tab.lineTo(52.35, 1.35);
  tab.lineTo(50.2, 1.35);
  tab.closePath();

  const tabHole = new THREE.Path();
  tabHole.absarc(52.0, 0, 0.45, 0, Math.PI * 2, true);
  tab.holes.push(tabHole);

  const tabGeo = new THREE.ExtrudeGeometry(tab, {
    depth: 0.48,
    bevelEnabled: false,
    curveSegments: 8,
  });
  tabGeo.translate(0, 0, -0.24);
  tabGeo.rotateX(Math.PI / 2);
  tabGeo.translate(0, ty, Z_MID);
  colBody.add(mats.tinnedCopper, tabGeo);

  // Gota de soldadura centrada exactamente alrededor del pin en (52, ty, -9.3)
  const solder = revolucionZ(
    [
      [0.01, -0.6],
      [0.75, -0.6],
      [1.02, -0.2],
      [0.98, 0.25],
      [0.64, 0.65],
      [0.01, 0.65],
    ],
    12
  );
  solder.rotateX(Math.PI / 2);
  solder.translate(52.0, ty, Z_MID);
  colBody.add(mats.solderSilver, solder);

  // Muñón corto de cable soldado (sale de (52.0, ty, -9.3) hacia +X y ligera curva, dentro de x <= 53.55)
  const signY = ty > 0 ? 1 : -1;
  const stub = tuboCurvo(
    [
      [51.95, ty, Z_MID],
      [52.55, ty + signY * 0.45, Z_MID - 0.3],
      [52.85, ty + signY * 1.15, Z_MID - 1.2],
    ],
    0.5,
    10,
    8,
    true
  );
  colBody.add(wireMat, stub);
}

// ============================================================================
// 2. Nodo móvil: eje (blanco, de -27.3 a 9.3, doble-D en ambas puntas con agujero real)
// ============================================================================
const colEje = crearColector();

function makeShaftEnd(z0, z1) {
  const bev = 0.14;
  const bSize = 0.08;
  const s = makeDoubleDShape(SHAFT_R - bSize, SHAFT_HALF_FLAT - bSize);
  const h = new THREE.Path();
  h.absarc(0, 0, SHAFT_HOLE_R + bSize, 0, Math.PI * 2, true);
  s.holes.push(h);
  const g = new THREE.ExtrudeGeometry(s, {
    depth: Math.max(0.2, z1 - z0 - 2 * bev),
    bevelEnabled: true,
    bevelThickness: bev,
    bevelSize: bSize,
    bevelSegments: 1,
    curveSegments: 18,
  });
  g.translate(0, 0, z0 + bev);
  return g;
}

// Punta delantera (+Z): de z = 0.15 a 9.3
colEje.add(mats.shaftWhite, makeShaftEnd(0.15, SHAFT_Z1));
// Punta trasera (-Z): de z = -27.3 a -18.75
colEje.add(mats.shaftWhite, makeShaftEnd(SHAFT_Z0, -18.75));

// Tramo central redondo dentro de la caja (con hueco interior real de lado a lado)
const midShaft = revolucionZ(
  [
    [SHAFT_HOLE_R, -19.0],
    [SHAFT_R, -19.0],
    [SHAFT_R, 0.4],
    [SHAFT_HOLE_R, 0.4],
  ],
  20
);
colEje.add(mats.shaftWhite, midShaft);

// Pequeño tope interior oscuro? No, mejor dejar el agujero real pasante para que se vea limpio!

// ============================================================================
// Escena y exportación
// ============================================================================
const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));
scene.add(colEje.buildGroup("eje"));

for (const [name, pos] of [
  ["pin_M1", [52, -7, -9.3]],
  ["pin_M2", [52, 7, -9.3]],
  ["tornillo_1", [19.85, -8.8, 0]],
  ["tornillo_2", [19.85, 8.8, 0]],
  ["salida", [0, 0, 9.3]],
]) {
  const n = new THREE.Object3D();
  n.name = name;
  n.position.set(...pos);
  scene.add(n);
}

const outPath = join(dir, "modelo.glb");
const bytes = await exportarGLB(scene, outPath);
console.log(`motor-tt: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
