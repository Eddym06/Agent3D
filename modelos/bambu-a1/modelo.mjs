// bambu-a1/modelo.mjs
// Genera el modelo 3D procedural de una impresora tipo Bambu Lab A1 en bambu-a1/modelo.glb
// Usa el módulo reutilizable de la skill (.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs).
// Unidades: milímetros (mm). Sistema Z arriba (+Z), X derecha (+X), frente mirando a -Y.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearMaterialesBase,
  crearColector,
  rectRedondeado,
  huecoRectRedondeado,
  extruirZ,
  extruirX,
  extruirY,
  revolucionZ,
  cilindro,
  cajaRedondeada,
  tapaAbombada,
  tuboCurvo,
  addTornilloAllen,
  addGuiaLinealMGNX,
  addCorreaGT2Y,
  addPoleaConBridas,
} from "../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const OUT_GLB = join(__dirname, "modelo.glb");
const FICHA = JSON.parse(readFileSync(join(__dirname, "ficha.json"), "utf8"));

// ============================================================================
// 1. Medidas nombradas de la impresora (mm), alineadas con ficha.json
// ============================================================================
const [PRINT_X, PRINT_Y, PRINT_Z] = FICHA.cama; // [256, 256, 256]

const DIM = {
  // Referencia global
  bedHeightF: 78.0, // Altura de la cara superior de la cama sobre el suelo (F)
  printX: PRINT_X,
  printY: PRINT_Y,
  printZ: PRINT_Z,
  nozzleClearZ: FICHA.boquilla, // 4.76 mm
  beamClearZ: FICHA.barra, // 25 mm

  // Pórtico (objetivo exterior [385, 410, 430] mm)
  frameOuterW: 386.0, // X: -193 .. +193
  colW: 34.0, // Ancho nominal de cada columna Z -> cara interior en ±159
  colInnerX: 159.0,
  colYFront: 28.0, // Detrás del cabezal (head max Y = 24.0)
  colYBack: 74.0, // Profundidad columna = 46 mm
  colYCenter: 51.0,
  topBarBottomZ: 407.5, // Despejado del beam en Z=256 (78+256+71 = 405.0)
  topBarTopZ: 432.5, // Altura total pórtico = 432.5 mm

  // Base y eje Y
  footH: 5.5, // Patas de goma antivibración (z = 0..5.5)
  ySpineW: 146.0, // Espina central Y (-73..+73)
  ySpineYFront: -204.0,
  ySpineYBack: 204.0, // Profundidad total base = 408 mm
  baseTopZ: 46.5, // Tope carcasa base (< 52.0 para librar carro cama)
  yRailX: 34.0, // Dos guías lineales de acero en x = ±34
  yRailTopZ: 51.4, // Tope guías Y (< F + plateMinZ + 0.5 = 52.5)

  // Cama (plate, origen en centro cara superior z=0)
  peiW: PRINT_X + 6.0, // 262 mm (-131 .. +131)
  peiD: PRINT_Y + 6.0, // 262 mm
  tabDepth: 15.0, // Lengüeta frontal hasta y = -146
  rearTabDepth: 10.0, // Pestaña trasera limpieza boquilla hasta y = +141
  plateMinZ: -26.0, // Fondo exacto del carro Y -> z_mundo = 78 - 26 = 52.0

  // Travesaño móvil eje X (beam, origen en (0,0,F))
  beamMinZ: 27.0, // >= 25 mm obligatorio
  beamMaxZ: 71.0, // A z=256 llega a 78+256+71 = 405.0 < 407.5
  xRailYFront: 23.0,
  xRailZCenter: 49.0,
  xRailH: 12.0,

  // Cabezal (head, origen en punta boquilla z=0)
  headW: 56.0,
  headYBack: 24.0,
};

const MATS = crearMaterialesBase({
  size: 384,
  xMin: -DIM.peiW / 2,
  xMax: DIM.peiW / 2,
  yMin: -DIM.peiD / 2 - DIM.tabDepth,
  yMax: DIM.peiD / 2 + DIM.rearTabDepth,
  borderHalfX: DIM.printX / 2 - 2.5,
  borderHalfY: DIM.printY / 2 - 2.5,
});

// Forma unibody en planta de la base Bambu A1 con transiciones cóncavas fluidas
function makeBasePlanShape(inset = 0) {
  const s = new THREE.Shape();
  const k = inset;
  const rx = 193 - k;
  const sy = 204 - k;
  const sx = 73 - k;
  const wyF = -2 - k;
  const wyB = 104 - k;
  const rWingF = -108 + k;
  const rWingIn = 141 + k;

  s.moveTo(-sx + 16, -sy);
  s.lineTo(sx - 16, -sy);
  s.quadraticCurveTo(sx, -sy, sx, -sy + 16);
  s.lineTo(sx, wyF - 14);
  s.quadraticCurveTo(sx, wyF, sx + 16, wyF);
  s.lineTo(rWingIn - 14, wyF);
  s.quadraticCurveTo(rWingIn, wyF, rWingIn, wyF - 14);
  s.lineTo(rWingIn, rWingF + 14);
  s.quadraticCurveTo(rWingIn, rWingF, rWingIn + 14, rWingF);
  s.lineTo(rx - 14, rWingF);
  s.quadraticCurveTo(rx, rWingF, rx, rWingF + 14);
  s.lineTo(rx, wyB - 14);
  s.quadraticCurveTo(rx, wyB, rx - 14, wyB);
  s.lineTo(sx + 16, wyB);
  s.quadraticCurveTo(sx, wyB, sx, wyB + 14);
  s.lineTo(sx, sy - 16);
  s.quadraticCurveTo(sx, sy, sx - 16, sy);
  s.lineTo(-sx + 16, sy);
  s.quadraticCurveTo(-sx, sy, -sx, sy - 16);
  s.lineTo(-sx, wyB + 14);
  s.quadraticCurveTo(-sx, wyB, -sx - 16, wyB);
  s.lineTo(-rx + 14, wyB);
  s.quadraticCurveTo(-rx, wyB, -rx, wyB - 14);
  s.lineTo(-rx, wyF + 14);
  s.quadraticCurveTo(-rx, wyF, -rx + 14, wyF);
  s.lineTo(-sx - 16, wyF);
  s.quadraticCurveTo(-sx, wyF, -sx, wyF - 14);
  s.lineTo(-sx, -sy + 16);
  s.quadraticCurveTo(-sx, -sy, -sx + 16, -sy);
  return s;
}

// ============================================================================
// 2. NODO 1: BASE (pos = [0, 0, 0])
// ============================================================================
function buildBase() {
  const col = crearColector();

  // --- 2.1 Patas de goma antivibración (z = 0.0 .. 5.5) ---
  const footProfile = [
    [0.01, 0.0],
    [10.2, 0.0],
    [11.8, 1.2],
    [12.2, 4.6],
    [10.6, 5.8],
    [0.01, 5.8],
  ];
  const footCoords = [
    [-168, 16],
    [-168, 88],
    [168, 16],
    [168, 88],
    [167, -86],
    [-46, -184],
    [46, -184],
    [-46, 184],
    [46, 184],
  ];
  for (const [fx, fy] of footCoords) {
    const f = revolucionZ(footProfile, 18);
    f.translate(fx, fy, 0);
    col.add(MATS.rubber, f);
  }

  // --- 2.2 Chasis inferior unibody bitono (gris claro cálido + segundo tono más profundo) ---
  // Subchasis inferior grafito oscuro (z = 5.0 .. 15.2)
  const lowerBody = extruirZ(makeBasePlanShape(3.5), 10.2, 1.8, 3, 12);
  lowerBody.translate(0, 0, 5.0);
  col.add(MATS.darkMatte, lowerBody);

  // Junta perimetral de sombra entre subchasis y carcasa (z = 14.8 .. 17.4)
  const seamBody = extruirZ(makeBasePlanShape(5.2), 2.8, 0.4, 1, 10);
  seamBody.translate(0, 0, 14.8);
  col.add(MATS.rubber, seamBody);

  // Carcasa principal intermedia en gris cálido primario (z = 16.8 .. 39.8)
  const upperBase = extruirZ(makeBasePlanShape(0), 23.0, 2.8, 4, 12);
  upperBase.translate(0, 0, 16.8);
  col.add(MATS.bodyPrimary, upperBase);

  // Fina línea de junta horizontal entre cuerpo principal y cubierta superior (z = 38.6 .. 40.4)
  const midSeam = extruirZ(makeBasePlanShape(2.4), 1.8, 0.3, 1, 10);
  midSeam.translate(0, 0, 38.6);
  col.add(MATS.darkMatte, midSeam);

  // Cubierta superior continua con hueco central Y en segundo tono gris cálido (z = 39.8 .. 46.5)
  const upperRimShape = makeBasePlanShape(1.4);
  upperRimShape.holes.push(huecoRectRedondeado(0, 0, 92, 362, 10));
  const upperRim = extruirZ(upperRimShape, 6.7, 1.6, 3, 12);
  upperRim.translate(0, 0, 39.8);
  col.add(MATS.bodySecondary, upperRim);

  // Suelo oscuro del canal del eje Y (z = 40.6 .. 42.6)
  const yFloor = extruirZ(rectRedondeado(94, 364, 10), 2.0, 0.3, 1, 10);
  yFloor.translate(0, 0, 40.6);
  col.add(MATS.darkMatte, yFloor);

  // --- 2.3 Dos guías lineales de acero del eje Y (x = ±34, tope z = 51.4) ---
  for (const sx of [-1, 1]) {
    const railBed = cajaRedondeada(12.5, 354, 3.6, 0.6, 2);
    railBed.translate(sx * DIM.yRailX, 0, 44.0);
    col.add(MATS.darkMetal, railBed);

    const rod = cilindro(4.8, 4.8, 352, "y", 20);
    rod.translate(sx * DIM.yRailX, 0, 46.6);
    col.add(MATS.steelPolished, rod);

    for (const sy of [-173, 173]) {
      const clamp = cajaRedondeada(16, 10, 7.8, 1.2, 2);
      clamp.translate(sx * DIM.yRailX, sy, 46.5);
      col.add(MATS.darkMatte, clamp);
      addTornilloAllen(col, MATS, sx * DIM.yRailX, sy, 50.4, "z", 1.5, 0.5, 1);
    }
  }

  // --- 2.4 Correa GT2 eje Y + polea oscura mecanizada (cero reflejo quemado!) + tensor frontal ---
  addCorreaGT2Y(col, MATS, { x: 0, yCenter: 0, z: 45.8, length: 348 });
  addPoleaConBridas(col, MATS, {
    x: 0,
    y: -172,
    z: 44.2,
    axis: "x",
    radius: 6.2,
    width: 9.6,
    flangeR: 7.5,
  });

  // Bloque tensor frontal enrasado en la cara delantera real (y = -206.8 tras el bisel de upperBase)
  const yTensioner = cajaRedondeada(36, 4.0, 15.5, 1.5, 2);
  yTensioner.translate(0, -206.0, 28.5);
  col.add(MATS.darkMatte, yTensioner);
  const yTensCenter = cilindro(3.2, 3.2, 2.0, "y", 14);
  yTensCenter.translate(0, -208.2, 28.5);
  col.add(MATS.pulleyMetal, yTensCenter);
  addTornilloAllen(col, MATS, -11.5, -207.9, 28.5, "y", 1.5, 0.55, -1);
  addTornilloAllen(col, MATS, 11.5, -207.9, 28.5, "y", 1.5, 0.55, -1);

  // --- 2.5 Ventilación lateral de la base ---
  for (const sx of [-1, 1]) {
    for (let i = 0; i < 7; i++) {
      const slot = cajaRedondeada(2.2, 2.2, 13.5, 0.5, 1);
      slot.translate(sx * 192.6, 22 + i * 9.0, 28.5);
      col.add(MATS.rubber, slot);
    }
  }

  // --- 2.6 Pantalla táctil a la derecha (montaje articulado sólido) ---
  const pivotBase = cilindro(10.5, 13.0, 7.5, "z", 20);
  pivotBase.translate(169, -82, 49.0);
  col.add(MATS.bodyAccent, pivotBase);

  const screenNeck = tuboCurvo(
    [
      [169, -82, 51.0],
      [171, -85, 57.5],
      [173, -92.5, 62.5],
    ],
    5.6,
    14,
    12
  );
  col.add(MATS.darkMetal, screenNeck);

  const hingeCyl = cilindro(4.6, 4.6, 30.0, "x", 16);
  hingeCyl.translate(174, -93.0, 62.8);
  col.add(MATS.darkMetal, hingeCyl);

  const tiltX = THREE.MathUtils.degToRad(58);
  const screenYaw = THREE.MathUtils.degToRad(-9);
  const screenMatrix = new THREE.Matrix4()
    .makeTranslation(176, -98, 66.5)
    .multiply(new THREE.Matrix4().makeRotationZ(screenYaw))
    .multiply(new THREE.Matrix4().makeRotationX(tiltX));

  const screenBack = extruirZ(rectRedondeado(80, 50, 7.2), 8.8, 2.0, 3, 12);
  screenBack.translate(0, 0, -4.6);
  screenBack.applyMatrix4(screenMatrix);
  col.add(MATS.bodyAccent, screenBack);

  const screenMountPad = cajaRedondeada(34, 18, 4.5, 1.5, 2);
  screenMountPad.translate(0, -1.5, -5.2);
  screenMountPad.applyMatrix4(screenMatrix);
  col.add(MATS.darkMatte, screenMountPad);

  const screenBezel = extruirZ(rectRedondeado(77, 47, 6.0), 2.2, 0.7, 2, 12);
  screenBezel.translate(0, 0, 3.4);
  screenBezel.applyMatrix4(screenMatrix);
  col.add(MATS.darkMatte, screenBezel);

  const screenGlass = extruirZ(rectRedondeado(71, 41.5, 3.8), 0.8, 0.2, 2, 10);
  screenGlass.translate(0, 0, 5.1);
  screenGlass.applyMatrix4(screenMatrix);
  col.add(MATS.glassScreen, screenGlass);

  const sleepBtn = cajaRedondeada(2.0, 8.5, 3.0, 0.8, 2);
  sleepBtn.translate(40.2, 6.0, 0.0);
  sleepBtn.applyMatrix4(screenMatrix);
  col.add(MATS.darkMetal, sleepBtn);

  const sdSlot = cajaRedondeada(1.5, 11.5, 1.8, 0.4, 1);
  sdSlot.translate(40.2, -8.5, -0.5);
  sdSlot.applyMatrix4(screenMatrix);
  col.add(MATS.rubber, sdSlot);

  // --- 2.7 Dos columnas verticales Z esculpidas (pie escalonado, carcasa bitono, junta lateral y rebaje frontal!) ---
  const colZ0 = 49.0;
  const colH = DIM.topBarBottomZ - colZ0; // 358.5 mm
  const colZMid = colZ0 + colH / 2;

  for (const sx of [-1, 1]) {
    const cx = sx * 176.0;
    const inSide = -sx * 17.0;
    const outSide = sx * 17.0;
    const slotDepth = -sx * 4.5;

    // 1) Pie estructural escalonado con hombro biselado (z = 46..92, por debajo del carro beam en Z=0 z=105!)
    const bootLower = cajaRedondeada(39.0, 52.5, 22.0, 3.2, 3);
    bootLower.translate(cx, DIM.colYCenter, 57.0);
    col.add(MATS.bodyAccent, bootLower);

    const bootUpper = cajaRedondeada(36.8, 49.5, 25.0, 2.8, 3);
    bootUpper.translate(cx, DIM.colYCenter, 79.0);
    col.add(MATS.bodySecondary, bootUpper);

    // Junta horizontal de transición sobre el pie moldeado (z = 91.5)
    const bootGroove = cajaRedondeada(34.8, 47.2, 2.0, 0.5, 1);
    bootGroove.translate(cx, DIM.colYCenter, 92.0);
    col.add(MATS.darkMatte, bootGroove);

    // 2) Carcasa frontal de la columna en gris claro cálido primario (y = 28 .. 50.2, z = 92 .. 392)
    // Con canal / rebaje frontal moldeado directamente en la sección 2D (cero z-fighting!)
    const frontColShape = new THREE.Shape();
    if (sx > 0) {
      frontColShape.moveTo(inSide, 28.0);
      frontColShape.lineTo(-4.2, 28.0);
      frontColShape.lineTo(-3.0, 29.5); // Rebaje frontal moldeado de 1.5 mm
      frontColShape.lineTo(3.0, 29.5);
      frontColShape.lineTo(4.2, 28.0);
      frontColShape.lineTo(outSide - 4.5, 28.0);
      frontColShape.quadraticCurveTo(outSide, 28.0, outSide, 32.5);
      frontColShape.lineTo(outSide, 50.2);
      frontColShape.lineTo(slotDepth, 50.2);
      frontColShape.lineTo(slotDepth, 42.0);
      frontColShape.lineTo(inSide, 42.0);
      frontColShape.closePath();
    } else {
      frontColShape.moveTo(outSide + 4.5, 28.0);
      frontColShape.lineTo(-4.2, 28.0);
      frontColShape.lineTo(-3.0, 29.5);
      frontColShape.lineTo(3.0, 29.5);
      frontColShape.lineTo(4.2, 28.0);
      frontColShape.lineTo(inSide, 28.0);
      frontColShape.lineTo(inSide, 42.0);
      frontColShape.lineTo(slotDepth, 42.0);
      frontColShape.lineTo(slotDepth, 50.2);
      frontColShape.lineTo(outSide, 50.2);
      frontColShape.lineTo(outSide, 32.5);
      frontColShape.quadraticCurveTo(outSide, 28.0, outSide + 4.5, 28.0);
      frontColShape.closePath();
    }
    const frontShaft = extruirZ(frontColShape, 300.0, 0.7, 2, 8);
    frontShaft.translate(cx, 0, 92.5);
    col.add(MATS.bodyPrimary, frontShaft);

    // 3) Carcasa trasera de la columna en segundo tono gris cálido (y = 51.8 .. 74.0, z = 92 .. 392)
    const backColShape = new THREE.Shape();
    if (sx > 0) {
      backColShape.moveTo(slotDepth, 51.8);
      backColShape.lineTo(outSide, 51.8);
      backColShape.lineTo(outSide, 69.5);
      backColShape.quadraticCurveTo(outSide, 74.0, outSide - 4.5, 74.0);
      backColShape.lineTo(inSide, 74.0);
      backColShape.lineTo(inSide, 60.0);
      backColShape.lineTo(slotDepth, 60.0);
      backColShape.closePath();
    } else {
      backColShape.moveTo(outSide, 51.8);
      backColShape.lineTo(slotDepth, 51.8);
      backColShape.lineTo(slotDepth, 60.0);
      backColShape.lineTo(inSide, 60.0);
      backColShape.lineTo(inSide, 74.0);
      backColShape.lineTo(outSide + 4.5, 74.0);
      backColShape.quadraticCurveTo(outSide, 74.0, outSide, 69.5);
      backColShape.closePath();
    }
    const backShaft = extruirZ(backColShape, 300.0, 0.8, 2, 8);
    backShaft.translate(cx, 0, 92.5);
    col.add(MATS.bodySecondary, backShaft);

    // 4) Junta vertical oscura de unión entre semicarca frontal y trasera (visible en los costados externos!)
    const sideSplitSeam = new THREE.BoxGeometry(11.5, 1.8, 299.0);
    sideSplitSeam.translate(sx * 186.5, 51.0, 242.5);
    col.add(MATS.darkMatte, sideSplitSeam);

    // 5) Inserto satinado en el fondo del rebaje frontal moldeado (limpio y sin z-fighting!)
    const frontFlute = new THREE.BoxGeometry(5.2, 0.6, 294.0);
    frontFlute.translate(cx, 28.55, 242.5);
    col.add(MATS.bodySecondary, frontFlute);

    // 6) Capitel superior moldeado con junta horizontal de transición hacia el travesaño (z = 392 .. 407.5)
    const capGroove = cajaRedondeada(34.5, 47.0, 2.0, 0.5, 1);
    capGroove.translate(cx, DIM.colYCenter, 392.5);
    col.add(MATS.darkMatte, capGroove);

    const colCapital = cajaRedondeada(35.8, 48.0, 14.5, 2.2, 3);
    colCapital.translate(cx, DIM.colYCenter, 400.2);
    col.add(MATS.bodySecondary, colCapital);

    // Fondo oscuro de la ranura interna Z + labios guardapolvo + husillo de acero
    const slotBack = new THREE.BoxGeometry(2.2, 17.4, colH - 4);
    slotBack.translate(cx + slotDepth + sx * 0.4, DIM.colYCenter, colZMid);
    col.add(MATS.darkMatte, slotBack);

    for (const sy of [-1, 1]) {
      const lip = new THREE.BoxGeometry(2.2, 2.0, colH - 6);
      lip.translate(sx * 160.2, DIM.colYCenter + sy * 8.2, colZMid);
      col.add(MATS.rubber, lip);
    }

    const zScrew = cilindro(3.8, 3.8, colH - 8, "z", 14);
    zScrew.translate(sx * 165.8, DIM.colYCenter, colZMid);
    col.add(MATS.steelPolished, zScrew);

    // Junta superior entre capitel y travesaño (z = 407.5)
    const topJoint = cajaRedondeada(32.5, 44.5, 2.0, 0.5, 1);
    topJoint.translate(cx, DIM.colYCenter, DIM.topBarBottomZ);
    col.add(MATS.darkMatte, topJoint);

    // Tornillos de montaje laterales (pie y capitel)
    addTornilloAllen(col, MATS, sx * 194.4, 38, 76, "x", 1.6, 0.6, sx);
    addTornilloAllen(col, MATS, sx * 194.4, 64, 76, "x", 1.6, 0.6, sx);
    addTornilloAllen(col, MATS, sx * 193.9, 38, 400, "x", 1.6, 0.6, sx);
    addTornilloAllen(col, MATS, sx * 193.9, 64, 400, "x", 1.6, 0.6, sx);
  }

  // --- 2.8 Travesaño superior esculpido en 3 piezas (esquineras bitono, juntas verticales, rebaje frontal y lomo) ---
  const topBarH = DIM.topBarTopZ - DIM.topBarBottomZ; // 25.0 mm
  const topBarZMid = DIM.topBarBottomZ + topBarH / 2;

  // Tramo central principal (x = -153..+153) con rebaje frontal real moldeado en la sección!
  const archSec = new THREE.Shape();
  archSec.moveTo(28.5, DIM.topBarBottomZ + 2.2);
  archSec.lineTo(30.8, DIM.topBarBottomZ);
  archSec.lineTo(71.5, DIM.topBarBottomZ);
  archSec.lineTo(74.0, DIM.topBarBottomZ + 3.0);
  archSec.lineTo(74.0, DIM.topBarTopZ - 4.0);
  archSec.lineTo(69.5, DIM.topBarTopZ);
  archSec.lineTo(32.5, DIM.topBarTopZ);
  archSec.lineTo(28.5, DIM.topBarTopZ - 4.0);
  archSec.lineTo(28.5, topBarZMid + 5.2);
  archSec.lineTo(30.6, topBarZMid + 4.0); // Rebaje frontal moldeado de 2.1 mm de profundidad
  archSec.lineTo(30.6, topBarZMid - 4.8);
  archSec.lineTo(28.5, topBarZMid - 6.0);
  archSec.closePath();
  col.add(MATS.bodyPrimary, extruirX(archSec, 306.0, 1.0, 3, 8));

  // Inserto satinado dentro del rebaje frontal del travesaño (sin solape con la pared a y=30.6)
  const frontFasciaInset = cajaRedondeada(296, 1.2, 7.6, 0.4, 1);
  frontFasciaInset.translate(0, 30.1, topBarZMid - 0.4);
  col.add(MATS.bodySecondary, frontFasciaInset);

  // Labio inferior de sombra bajo el travesaño
  const underLip = cajaRedondeada(296, 36.0, 2.2, 0.6, 1);
  underLip.translate(0, DIM.colYCenter + 1.0, DIM.topBarBottomZ + 0.6);
  col.add(MATS.bodyAccent, underLip);

  // Moldura superior rebajada a lo largo del lomo del travesaño
  const topCap = cajaRedondeada(292, 26.0, 2.2, 0.9, 2);
  topCap.translate(0, DIM.colYCenter + 1.0, DIM.topBarTopZ - 0.4);
  col.add(MATS.bodyAccent, topCap);

  // Esquineras moldeadas izquierda y derecha (x = ±154.5..±193.5) en segundo tono + juntas verticales oscuras!
  for (const sx of [-1, 1]) {
    // Junta vertical de despiece entre tramo central y esquinera (x = ±154)
    const capSeam = cajaRedondeada(2.4, 44.0, 23.5, 0.5, 1);
    capSeam.translate(sx * 154.0, DIM.colYCenter, topBarZMid);
    col.add(MATS.darkMatte, capSeam);

    // Esquinera ligeramente más robusta (48 mm fondo, 26 mm alto) envolviendo el remate de cada columna
    const cornerCap = cajaRedondeada(39.0, 48.0, 25.8, 4.2, 3);
    cornerCap.translate(sx * 174.5, DIM.colYCenter, topBarZMid + 0.2);
    col.add(MATS.bodySecondary, cornerCap);

    // Tapones de tornillos en las esquinas superiores
    addTornilloAllen(col, MATS, sx * 175, 40, DIM.topBarTopZ + 0.6, "z", 2.0, 0.5, 1);
    addTornilloAllen(col, MATS, sx * 175, 62, DIM.topBarTopZ + 0.6, "z", 2.0, 0.5, 1);
  }

  // --- 2.9 Guía superior compacta de filamento + tubo PTFE con caída natural por detrás de la columna ---
  const topGuideBracket = cajaRedondeada(22, 16, 8.5, 2.2, 2);
  topGuideBracket.translate(105, 74, DIM.topBarTopZ - 2.0);
  col.add(MATS.darkMatte, topGuideBracket);

  const topPtfeFit = cilindro(3.8, 4.4, 7.0, "x", 14);
  topPtfeFit.translate(118, 76, DIM.topBarTopZ - 2.0);
  col.add(MATS.steelPolished, topPtfeFit);

  const basePtfeFit = cilindro(4.2, 4.8, 9.0, "z", 14);
  basePtfeFit.translate(182, 95, 48.0);
  col.add(MATS.steelPolished, basePtfeFit);

  const ptfeGuideTube = tuboCurvo(
    [
      [120, 76, DIM.topBarTopZ - 2.0],
      [164, 88, DIM.topBarTopZ + 1.0],
      [194, 99, 365],
      [201, 102, 270],
      [197, 101, 175],
      [190, 98, 105],
      [182, 95, 50],
    ],
    2.1,
    36,
    10
  );
  col.add(MATS.ptfeTube, ptfeGuideTube);

  // --- 2.10 Panel trasero de alimentación, puertos auxiliares y cable trenzado ---
  const pwrPanel = cajaRedondeada(68, 3.6, 24, 1.4, 2);
  pwrPanel.translate(132, 103.8, 28.5);
  col.add(MATS.darkMatte, pwrPanel);

  const iecHousing = cajaRedondeada(25, 4.0, 17, 1.2, 2);
  iecHousing.translate(116, 105.2, 28.5);
  col.add(MATS.rubber, iecHousing);
  for (const [px, pz] of [
    [-5.8, 25.5],
    [5.8, 25.5],
    [0, 31.5],
  ]) {
    const pin = new THREE.BoxGeometry(2.0, 4.0, 3.8);
    pin.translate(116 + px, 105.4, pz);
    col.add(MATS.aluminumBrushed, pin);
  }

  const rockerFrame = cajaRedondeada(11.5, 3.8, 16, 1.0, 1);
  rockerFrame.translate(142, 105.0, 28.5);
  col.add(MATS.rubber, rockerFrame);

  const rockerSwitch = cajaRedondeada(8.0, 5.2, 12.2, 0.9, 2);
  rockerSwitch.rotateX(THREE.MathUtils.degToRad(14));
  rockerSwitch.translate(142, 106.8, 29.0);
  col.add(MATS.redAccent, rockerSwitch);

  const auxPanel = cajaRedondeada(36, 3.6, 19, 1.4, 2);
  auxPanel.translate(-134, 103.8, 28.5);
  col.add(MATS.darkMatte, auxPanel);
  for (const ox of [-142, -126]) {
    const port = cajaRedondeada(9.5, 2.8, 9.5, 1.0, 1);
    port.translate(ox, 105.2, 28.5);
    col.add(MATS.rubber, port);
  }

  for (let i = 0; i < 9; i++) {
    const vent = cajaRedondeada(3.0, 2.2, 15.5, 0.5, 1);
    vent.translate(-32 + i * 8, 203.8, 28.5);
    col.add(MATS.rubber, vent);
  }

  const grommetBase = cilindro(4.8, 5.5, 6.0, "y", 14);
  grommetBase.translate(158, 105, 28.5);
  col.add(MATS.rubber, grommetBase);

  const grommetCol = cilindro(4.6, 5.2, 6.0, "y", 14);
  grommetCol.translate(176, 77, 76);
  col.add(MATS.rubber, grommetCol);

  const zHarnessCable = tuboCurvo(
    [
      [158, 105, 28.5],
      [165, 118, 25.0],
      [178, 117, 42.0],
      [180, 100, 65.0],
      [176, 78, 76.0],
    ],
    3.1,
    24,
    10
  );
  col.add(MATS.rubber, zHarnessCable);

  return col.buildGroup("base", [0, 0, 0]);
}

// ============================================================================
// 3. NODO 2: PLATE (pos = [0, 0, F], superficie superior z = 0, min.z = -26.0)
// ============================================================================
function buildPlate() {
  const col = crearColector();

  const hw = DIM.peiW / 2;
  const hd = DIM.peiD / 2;
  const r = 4.0;
  const plateShape = new THREE.Shape();
  plateShape.moveTo(-hw + r, -hd);
  plateShape.lineTo(-42, -hd);
  plateShape.quadraticCurveTo(-36, -hd, -34, -hd - 5);
  plateShape.lineTo(-30, -hd - DIM.tabDepth + 4);
  plateShape.quadraticCurveTo(-28, -hd - DIM.tabDepth, -22, -hd - DIM.tabDepth);
  plateShape.lineTo(22, -hd - DIM.tabDepth);
  plateShape.quadraticCurveTo(28, -hd - DIM.tabDepth, 30, -hd - DIM.tabDepth + 4);
  plateShape.lineTo(34, -hd - 5);
  plateShape.quadraticCurveTo(36, -hd, 42, -hd);
  plateShape.lineTo(hw - r, -hd);
  plateShape.absarc(hw - r, -hd + r, r, -Math.PI / 2, 0, false);
  plateShape.lineTo(hw, hd - r);
  plateShape.absarc(hw - r, hd - r, r, 0, Math.PI / 2, false);
  plateShape.lineTo(32, hd);
  plateShape.lineTo(28, hd + DIM.rearTabDepth - 2);
  plateShape.quadraticCurveTo(27, hd + DIM.rearTabDepth, 23, hd + DIM.rearTabDepth);
  plateShape.lineTo(-23, hd + DIM.rearTabDepth);
  plateShape.quadraticCurveTo(-27, hd + DIM.rearTabDepth, -28, hd + DIM.rearTabDepth - 2);
  plateShape.lineTo(-32, hd);
  plateShape.lineTo(-hw + r, hd);
  plateShape.absarc(-hw + r, hd - r, r, Math.PI / 2, Math.PI, false);
  plateShape.lineTo(-hw, -hd + r);
  plateShape.absarc(-hw + r, -hd + r, r, Math.PI, Math.PI * 1.5, false);

  // Cara superior continua de la chapa PEI en z = 0.000
  const peiTop = new THREE.ShapeGeometry(plateShape, 12);
  const posAttr = peiTop.attributes.position;
  const uvArr = new Float32Array(posAttr.count * 2);
  const spanX = DIM.peiW;
  const spanY = DIM.peiD + DIM.tabDepth + DIM.rearTabDepth;
  const y0 = -hd - DIM.tabDepth;
  for (let i = 0; i < posAttr.count; i++) {
    uvArr[i * 2] = (posAttr.getX(i) + hw) / spanX;
    uvArr[i * 2 + 1] = (posAttr.getY(i) - y0) / spanY;
  }
  peiTop.setAttribute("uv", new THREE.BufferAttribute(uvArr, 2));
  col.add(MATS.peiPlate, peiTop);

  // Espesor y canto de la chapa PEI (tope en z = -0.10 -> cero z-fighting)
  const peiBody = extruirZ(plateShape, 1.15, 0.2, 2, 10);
  peiBody.translate(0, 0, -1.25);
  col.add(MATS.peiEdge, peiBody);

  for (let i = -1; i <= 1; i++) {
    const grip = cajaRedondeada(26, 1.2, 0.35, 0.15, 1);
    grip.translate(0, -138.5 + i * 2.8, -0.15);
    col.add(MATS.darkMatte, grip);
  }

  const wipePad = cajaRedondeada(32, 5.2, 0.35, 0.15, 1);
  wipePad.translate(0, 136.0, -0.15);
  col.add(MATS.steelPolished, wipePad);

  // Lámina magnética + cama calefactada de aluminio + cubierta térmica inferior
  const magSheet = cajaRedondeada(259, 259, 1.2, 0.4, 1);
  magSheet.translate(0, 0, -1.85);
  col.add(MATS.rubber, magSheet);

  const aluBed = extruirZ(rectRedondeado(260, 260, 5.0), 3.6, 0.7, 2, 10);
  aluBed.translate(0, 0, -6.05);
  col.add(MATS.aluminumBrushed, aluBed);

  const bedUnder = extruirZ(rectRedondeado(248, 248, 8.0), 2.8, 0.8, 2, 10);
  bedUnder.translate(0, 0, -8.85);
  col.add(MATS.darkMatte, bedUnder);

  for (const sx of [-1, 1]) {
    const guide = cajaRedondeada(16, 9, 6.2, 1.5, 2);
    guide.translate(sx * 116, 133.5, -3.2);
    col.add(MATS.darkMatte, guide);
  }

  // Subchasis araña / bastidor de soporte de la cama
  const spiderCenter = cajaRedondeada(106, 148, 5.4, 1.8, 2);
  spiderCenter.translate(0, 0, -14.2);
  col.add(MATS.darkMetal, spiderCenter);

  for (const sy of [-1, 1]) {
    const arm = cajaRedondeada(210, 22, 4.6, 1.8, 2);
    arm.translate(0, sy * 92, -13.6);
    col.add(MATS.darkMetal, arm);
  }

  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      const spacer = cilindro(7.2, 8.2, 4.8, "z", 14);
      spacer.translate(sx * 96, sy * 92, -10.8);
      col.add(MATS.rubber, spacer);
      const boss = cilindro(4.8, 4.8, 2.2, "z", 12);
      boss.translate(sx * 96, sy * 92, -16.6);
      col.add(MATS.aluminumBrushed, boss);
    }
  }

  // Carro lineal Y (estrictamente z >= -26.0 -> z_mundo >= 52.0 > 51.4 tope guías Y)
  for (const sx of [-1, 1]) {
    for (const sy of [-42, 42]) {
      const block = cajaRedondeada(20, 34, 9.6, 2.0, 2);
      block.translate(sx * DIM.yRailX, sy, -21.2);
      col.add(MATS.darkMatte, block);

      for (const dy of [-17.2, 17.2]) {
        const ring = cilindro(4.6, 4.6, 1.2, "y", 16);
        ring.translate(sx * DIM.yRailX, sy + dy, -21.3);
        col.add(MATS.steelPolished, ring);
      }
    }
  }

  const beltClamp = cajaRedondeada(20, 28, 8.8, 1.5, 2);
  beltClamp.translate(0, 0, -21.2);
  col.add(MATS.darkMetal, beltClamp);

  // Bota pasacables y mazo trasero flexible (estrictamente z >= -25.0!)
  const bedBoot = cajaRedondeada(22, 20, 9.5, 2.8, 2);
  bedBoot.translate(-52, 124, -12.5);
  col.add(MATS.rubber, bedBoot);

  const bedCable = tuboCurvo(
    [
      [-52, 132, -12.5],
      [-52, 152, -14.5],
      [-45, 159, -19.5],
      [-30, 148, -21.2],
      [-24, 122, -17.5],
    ],
    3.6,
    26,
    10
  );
  col.add(MATS.rubber, bedCable);

  return col.buildGroup("plate", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 4. NODO 3: BEAM (pos = [0, 0, F], siempre z >= 25 y detrás de la boquilla)
// ============================================================================
function buildBeam() {
  const col = crearColector();

  // --- 4.1 Barra horizontal principal del eje X (bitono: cuerpo principal cálido + tapa superior/inferior) ---
  const beamSec = new THREE.Shape();
  beamSec.moveTo(29.8, 32.0);
  beamSec.lineTo(33.8, 28.0);
  beamSec.lineTo(62.2, 28.0);
  beamSec.lineTo(66.5, 32.5);
  beamSec.lineTo(66.5, 65.5);
  beamSec.lineTo(62.2, 70.0);
  beamSec.lineTo(33.8, 70.0);
  beamSec.lineTo(29.8, 66.0);
  beamSec.closePath();
  col.add(MATS.bodyPrimary, extruirX(beamSec, 316.0, 1.4, 3, 8));

  // Franja trasera en segundo tono gris para separar visualmente las semicaras de la barra X
  const beamBackTrim = cajaRedondeada(304, 4.0, 28.0, 1.2, 2);
  beamBackTrim.translate(0, 65.2, 49.0);
  col.add(MATS.bodySecondary, beamBackTrim);

  // Rebajes oscuros frontales superior e inferior (alojan los tramos de la correa GT2)
  for (const rz of [35.5, 62.5]) {
    const slot = cajaRedondeada(310, 2.2, 5.0, 0.6, 1);
    slot.translate(0, 29.4, rz);
    col.add(MATS.darkMatte, slot);
  }

  // --- 4.2 Guía lineal frontal MGN12 real (del módulo reutilizable) ---
  addGuiaLinealMGNX(col, MATS, {
    length: 306,
    yFront: DIM.xRailYFront,
    depth: 6.8,
    zCenter: DIM.xRailZCenter,
    height: DIM.xRailH,
    boltStep: 25,
  });

  // Correa dentada GT2 del eje X
  for (const bz of [35.5, 62.5]) {
    const xBelt = new THREE.BoxGeometry(314, 1.8, 3.8);
    xBelt.translate(0, 27.6, bz);
    col.add(MATS.rubber, xBelt);
  }

  // --- 4.3 Carros extremos Z en segundo tono cálido + juntas oscuras ---
  for (const sx of [-1, 1]) {
    const endBox = cajaRedondeada(44, 51, 44.5, 4.0, 3);
    endBox.translate(sx * 175.0, 50.5, 49.25);
    col.add(MATS.bodySecondary, endBox);

    const endCap = cajaRedondeada(4.6, 42, 36, 1.8, 2);
    endCap.translate(sx * 196.2, 50.5, 49.25);
    col.add(MATS.bodyAccent, endCap);

    const joint = cajaRedondeada(2.4, 42, 41, 0.6, 1);
    joint.translate(sx * 154.2, 48.0, 49.0);
    col.add(MATS.darkMatte, joint);

    addTornilloAllen(col, MATS, sx * 198.5, 36, 36, "x", 1.5, 0.5, sx);
    addTornilloAllen(col, MATS, sx * 198.5, 65, 36, "x", 1.5, 0.5, sx);
    addTornilloAllen(col, MATS, sx * 198.5, 36, 62, "x", 1.5, 0.5, sx);
    addTornilloAllen(col, MATS, sx * 198.5, 65, 62, "x", 1.5, 0.5, sx);
  }

  // --- 4.4 Extremo izquierdo: Purge Wiper + polea loca oscura ---
  const wiperMount = cajaRedondeada(16, 26, 14, 2.2, 2);
  wiperMount.translate(-201, 24, 38.0);
  col.add(MATS.bodyAccent, wiperMount);

  const chuteBase = cajaRedondeada(20, 28, 4.5, 1.2, 2);
  chuteBase.translate(-210, 8, 31.0);
  col.add(MATS.darkMatte, chuteBase);

  for (const dx of [-8.8, 8.8]) {
    const wall = cajaRedondeada(2.4, 26, 11.5, 0.8, 1);
    wall.translate(-210 + dx, 8, 36.8);
    col.add(MATS.darkMatte, wall);
  }
  const chuteBack = cajaRedondeada(19, 2.6, 11.5, 0.8, 1);
  chuteBack.translate(-210, 20.5, 36.8);
  col.add(MATS.darkMatte, chuteBack);

  const flickLever = cajaRedondeada(15, 3.6, 2.6, 0.7, 1);
  flickLever.translate(-208, -2.5, 42.6);
  col.add(MATS.steelPolished, flickLever);

  const wipeSilicone = cajaRedondeada(7.5, 5.2, 3.6, 0.7, 1);
  wipeSilicone.translate(-213, -4.5, 43.0);
  col.add(MATS.rubber, wipeSilicone);

  addPoleaConBridas(col, MATS, {
    x: -157,
    y: 27.5,
    z: 49.0,
    axis: "y",
    radius: 5.2,
    width: 7.4,
    flangeR: 6.2,
  });

  // --- 4.5 Extremo derecho: motor X + tensor + módulo cámara ---
  const xMotor = cajaRedondeada(34, 16, 34, 3.5, 3);
  xMotor.translate(174, 78, 49.0);
  col.add(MATS.darkMetal, xMotor);

  const xMotorCap = cilindro(11.5, 11.5, 3.2, "y", 20);
  xMotorCap.translate(174, 87, 49.0);
  col.add(MATS.pulleyMetal, xMotorCap);

  const xTensKnob = cilindro(6.2, 6.2, 5.5, "x", 16);
  xTensKnob.translate(200.0, 32, 49.0);
  col.add(MATS.darkMetal, xTensKnob);

  const camBody = cajaRedondeada(26, 14, 19, 3.2, 3);
  camBody.translate(179, 21.5, 51.5);
  col.add(MATS.bodyAccent, camBody);

  const camBezel = cilindro(5.8, 6.2, 2.8, "y", 18);
  camBezel.translate(176, 14.0, 51.5);
  col.add(MATS.darkMatte, camBezel);

  const camLens = cilindro(3.9, 3.9, 1.0, "y", 16);
  camLens.translate(176, 12.8, 51.5);
  col.add(MATS.glassScreen, camLens);

  const shutter = cajaRedondeada(4.2, 2.2, 7.2, 0.7, 1);
  shutter.translate(185, 14.0, 51.5);
  col.add(MATS.redAccent, shutter);

  // Canal trasero de cables
  for (const cx of [-95, 0, 95]) {
    const clip = cajaRedondeada(12, 5.5, 9.5, 1.5, 2);
    clip.translate(cx, 68.2, 49.0);
    col.add(MATS.darkMatte, clip);
  }
  const beamCable = tuboCurvo(
    [
      [-154, 68.5, 49.0],
      [-70, 69.5, 48.2],
      [0, 69.5, 49.0],
      [80, 69.5, 48.2],
      [158, 70.0, 49.0],
    ],
    2.1,
    24,
    8
  );
  col.add(MATS.rubber, beamCable);

  return col.buildGroup("beam", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 5. NODO 4: HEAD (pos = [0, 0, F], punta de boquilla en (0,0,0))
// ============================================================================
function buildHead() {
  const col = crearColector();

  // --- 5.1 Boquilla de latón torneada (z = 0.000 .. 6.0, r <= 3.25 << 6.0) ---
  const nozzleProfile = [
    [0.01, 0.04],
    [0.24, 0.04],
    [0.42, 0.0],
    [0.68, 0.0],
    [2.55, 2.8],
    [2.55, 3.4],
    [3.15, 3.8],
    [3.15, 5.9],
    [1.8, 6.1],
    [0.01, 6.1],
  ];
  col.add(MATS.brassNozzle, revolucionZ(nozzleProfile, 24));

  const nozzleHex = cilindro(3.25, 3.25, 1.75, "z", 6);
  nozzleHex.translate(0, 0, 4.55);
  col.add(MATS.brassNozzle, nozzleHex);

  // --- 5.2 Calcetín de silicona (con bisel: 5.8 - 0.75 = 5.05 > 4.76 mm) ---
  const sockSec = new THREE.Shape();
  sockSec.moveTo(-4.2, 5.8);
  sockSec.lineTo(6.6, 5.8);
  sockSec.lineTo(7.8, 7.6);
  sockSec.lineTo(7.8, 15.8);
  sockSec.lineTo(-6.6, 15.8);
  sockSec.lineTo(-6.6, 8.6);
  sockSec.closePath();
  col.add(MATS.rubber, extruirX(sockSec, 13.8, 0.75, 3, 8));

  // --- 5.3 Disipador de aletas quick-swap + clip de acero inoxidable ---
  const heatsinkCore = cajaRedondeada(12.0, 11.0, 13.0, 0.8, 2);
  heatsinkCore.translate(0, 1.2, 22.3);
  col.add(MATS.aluminumBrushed, heatsinkCore);

  for (let i = 0; i < 5; i++) {
    const fin = cajaRedondeada(15.6, 13.0, 1.0, 0.2, 1);
    fin.translate(0, 0.8, 17.2 + i * 2.4);
    col.add(MATS.aluminumBrushed, fin);
  }

  const latchWire = tuboCurvo(
    [
      [-7.5, 4.0, 24.5],
      [-8.3, -7.2, 21.5],
      [-7.2, -8.5, 13.2],
      [0.0, -8.8, 12.6],
      [7.2, -8.5, 13.2],
      [8.3, -7.2, 21.5],
      [7.5, 4.0, 24.5],
    ],
    0.7,
    26,
    8
  );
  col.add(MATS.steelPolished, latchWire);

  // --- 5.4 Conductos aerodinámicos duales de enfriamiento (z >= 6.8 mm con bisel) ---
  for (const sx of [-1, 1]) {
    const ductShape = new THREE.Shape();
    if (sx > 0) {
      ductShape.moveTo(15.8, 26.5);
      ductShape.lineTo(25.2, 26.5);
      ductShape.lineTo(25.2, 19.2);
      ductShape.quadraticCurveTo(24.5, 11.8, 17.5, 8.6);
      ductShape.lineTo(11.0, 8.0);
      ductShape.lineTo(10.2, 11.0);
      ductShape.quadraticCurveTo(15.4, 13.6, 16.8, 19.8);
      ductShape.closePath();
    } else {
      ductShape.moveTo(-25.2, 26.5);
      ductShape.lineTo(-15.8, 26.5);
      ductShape.lineTo(-16.8, 19.8);
      ductShape.quadraticCurveTo(-15.4, 13.6, -10.2, 11.0);
      ductShape.lineTo(-11.0, 8.0);
      ductShape.lineTo(-17.5, 8.6);
      ductShape.quadraticCurveTo(-24.5, 11.8, -25.2, 19.2);
      ductShape.closePath();
    }
    const ductBody = extruirY(ductShape, 16.0, 1.2, 3, 10);
    ductBody.translate(0, 2.2, 0);
    col.add(MATS.darkMatte, ductBody);

    const outlet = new THREE.BoxGeometry(1.4, 8.5, 2.0);
    outlet.rotateY(sx * THREE.MathUtils.degToRad(26));
    outlet.translate(sx * 10.4, 1.8, 9.3);
    col.add(MATS.rubber, outlet);
  }

  // --- 5.5 Chasis principal del cabezal (grafito técnico oscuro) ---
  const coreBody = extruirY(rectRedondeado(54, 48.5, 8.5), 32.5, 2.6, 3, 12);
  coreBody.translate(0, 1.8, 48.5);
  col.add(MATS.darkMatte, coreBody);

  for (const sx of [-1, 1]) {
    const sideRecess = cajaRedondeada(2.0, 19, 25, 1.0, 2);
    sideRecess.translate(sx * 26.8, -0.5, 43.0);
    col.add(MATS.rubber, sideRecess);

    for (let i = 0; i < 5; i++) {
      const slat = cajaRedondeada(2.4, 17, 1.5, 0.4, 1);
      slat.translate(sx * 27.1, -0.5, 34.0 + i * 4.5);
      col.add(MATS.bodyAccent, slat);
    }
  }

  // --- 5.6 Tapa frontal magnética con DOBLE CURVATURA SUAVE REAL (abombada, nada plana!) ---
  const coverGap = extruirY(rectRedondeado(51.0, 46.0, 8.0), 3.0, 0.6, 1, 12);
  coverGap.translate(0, -15.2, 48.8);
  col.add(MATS.rubber, coverGap);

  // Tapa frontal superelipsoidal 100% lisa y continua con doble curvatura real (cero arrugas ni pliegues!)
  const wheelZ = 52.8;
  const frontCover = tapaAbombada({
    width: 53.6,
    height: 48.4,
    depth: 12.0,
    dome: 3.0,
    segsU: 40,
    segsV: 32,
    recess: null,
  });
  frontCover.translate(0, -19.6, 48.8); // ápice suavemente curvado en y = -26.65, sin hoyuelos ni aristas!
  col.add(MATS.bodyPrimary, frontCover);

  // Toma de aire inferior horizontal adaptada a la curvatura del mentón
  const chinScoop = cajaRedondeada(25, 2.6, 4.2, 1.2, 2);
  chinScoop.translate(0, -25.4, 32.5);
  col.add(MATS.rubber, chinScoop);

  const chinBlade = cajaRedondeada(21, 2.2, 1.1, 0.4, 1);
  chinBlade.translate(0, -26.0, 32.5);
  col.add(MATS.bodyAccent, chinBlade);

  // Muescas laterales de agarre de la tapa magnética
  for (const sx of [-1, 1]) {
    const grip = cajaRedondeada(1.4, 4.2, 10.5, 0.5, 1);
    grip.translate(sx * 26.2, -19.0, 34.5);
    col.add(MATS.bodyAccent, grip);
  }

  // --- 5.7 Ventilador / rotor central con 7 aspas inclinadas + rejilla horizontal (aro limpio sobre el domo!) ---
  const bezelProf = [
    [9.6, 0.0],
    [12.8, 0.0],
    [12.5, 1.1],
    [11.2, 2.45],
    [9.6, 2.45],
  ];
  const ringBezel = revolucionZ(bezelProf, 32);
  ringBezel.rotateX(Math.PI / 2);
  ringBezel.translate(0, -25.6, wheelZ); // falda encastrada en el domo (-26.2) -> borde limpio en -28.05
  col.add(MATS.bodyAccent, ringBezel);

  // Cavidad profunda oscura (en y = -26.85..-27.35, estrictamente delante del ápice del domo -26.65!)
  const ringWell = cilindro(9.75, 9.75, 0.5, "y", 28);
  ringWell.translate(0, -27.1, wheelZ);
  col.add(MATS.rubber, ringWell);

  // Núcleo compacto central + 7 aspas de turbina axial
  const rotorHub = cilindro(3.1, 3.1, 0.7, "y", 18);
  rotorHub.translate(0, -27.5, wheelZ);
  col.add(MATS.darkMetal, rotorHub);

  const rotorCap = cilindro(1.6, 1.6, 0.3, "y", 14);
  rotorCap.translate(0, -27.9, wheelZ);
  col.add(MATS.pulleyMetal, rotorCap);

  const numBlades = 7;
  for (let k = 0; k < numBlades; k++) {
    const angle = (k * Math.PI * 2) / numBlades + 0.2;
    const blade = cajaRedondeada(2.4, 0.55, 5.6, 0.2, 1);
    blade.rotateZ(THREE.MathUtils.degToRad(26));
    blade.translate(0.5, 0, 5.7);
    blade.rotateY(angle);
    blade.translate(0, -27.52, wheelZ);
    col.add(MATS.bodySecondary, blade);
  }

  // Rejilla protectora fina horizontal de 3 lamas enrasada dentro del aro exterior
  for (const dz of [-4.6, 0.0, 4.6]) {
    const chord = 2 * Math.sqrt(Math.max(1, 9.7 * 9.7 - dz * dz));
    const louver = cajaRedondeada(chord, 0.45, 0.85, 0.18, 1);
    louver.translate(0, -27.92, wheelZ + dz);
    col.add(MATS.darkMatte, louver);
  }

  // --- 5.8 Palanca lateral del cortador de filamento ---
  const cutterPivot = cilindro(3.0, 3.0, 4.2, "y", 14);
  cutterPivot.translate(-27.2, -5.5, 50.0);
  col.add(MATS.darkMetal, cutterPivot);

  const cutterLever = cajaRedondeada(3.2, 14.5, 7.2, 1.2, 2);
  cutterLever.translate(-28.3, 1.8, 50.0);
  col.add(MATS.darkMatte, cutterLever);

  const cutterPad = cajaRedondeada(2.0, 6.2, 5.8, 0.8, 1);
  cutterPad.translate(-29.0, 6.2, 50.0);
  col.add(MATS.bodyAccent, cutterPad);

  // --- 5.9 Hub superior de filamento 4-en-1 + cable USB-C ---
  const hubBase = cajaRedondeada(23, 17.5, 8.2, 2.8, 3);
  hubBase.translate(0, -0.8, 75.5);
  col.add(MATS.darkMatte, hubBase);

  const portOffsets = [
    [-5.2, -3.4],
    [5.2, -3.4],
    [-5.2, 3.4],
    [5.2, 3.4],
  ];
  for (const [px, py] of portOffsets) {
    const colletBody = cilindro(2.5, 2.9, 4.8, "z", 14);
    colletBody.translate(px, -0.8 + py, 81.4);
    col.add(MATS.steelPolished, colletBody);

    const pushRing = cilindro(2.2, 2.2, 1.5, "z", 14);
    pushRing.translate(px, -0.8 + py, 84.2);
    col.add(MATS.darkMatte, pushRing);
  }

  const usbcBoot = cajaRedondeada(9.5, 8.0, 7.5, 2.0, 2);
  usbcBoot.translate(16.0, 5.5, 75.0);
  col.add(MATS.rubber, usbcBoot);

  const headRearClip = cajaRedondeada(10, 5.5, 9, 1.5, 2);
  headRearClip.translate(15.5, 19.5, 65.5);
  col.add(MATS.darkMatte, headRearClip);

  const headCable = tuboCurvo(
    [
      [16.0, 5.5, 78.2],
      [17.5, 11.5, 82.8],
      [17.5, 18.8, 79.0],
      [16.0, 20.0, 68.0],
      [15.0, 18.5, 58.0],
    ],
    2.2,
    22,
    10
  );
  col.add(MATS.rubber, headCable);

  // --- 5.10 Patín deslizante trasero sobre la guía lineal X ---
  const carriageBlock = cajaRedondeada(34, 8.2, 20.0, 1.5, 2);
  carriageBlock.translate(0, 19.9, DIM.xRailZCenter);
  col.add(MATS.darkMetal, carriageBlock);

  for (const sx of [-1, 1]) {
    const wiper = cajaRedondeada(3.4, 8.8, 19.2, 0.8, 1);
    wiper.translate(sx * 17.4, 19.6, DIM.xRailZCenter);
    col.add(MATS.rubber, wiper);
  }

  addTornilloAllen(col, MATS, -12, 18.1, 62.0, "y", 1.5, 0.5, 1);
  addTornilloAllen(col, MATS, 12, 18.1, 62.0, "y", 1.5, 0.5, 1);

  return col.buildGroup("head", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 6. Ensamblaje de escena y exportación
// ============================================================================
const scene = new THREE.Scene();
scene.name = "bambu_a1";
scene.add(buildBase(), buildPlate(), buildBeam(), buildHead());

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
console.log(`Generado ${OUT_GLB} (${Math.round(bytes / 1024)} kB)`);
