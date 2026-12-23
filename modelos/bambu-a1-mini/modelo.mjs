// bambu-a1-mini/modelo.mjs
// Genera el modelo 3D procedural de una impresora tipo Bambu Lab A1 mini en bambu-a1-mini/modelo.glb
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
  addRotorVentilador,
} from "../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const OUT_GLB = join(__dirname, "modelo.glb");
const FICHA = JSON.parse(readFileSync(join(__dirname, "ficha.json"), "utf8"));

// ============================================================================
// 1. Medidas nombradas de la impresora (mm), alineadas con ficha.json
//    Objetivo exterior aproximado: [347, 315, 365] mm
//    Estructura: i3 con UNA sola columna Z a la derecha (+X) y eje X en voladizo
// ============================================================================
const [PRINT_X, PRINT_Y, PRINT_Z] = FICHA.cama; // [180, 180, 180]

const DIM = {
  // Referencia global
  bedHeightF: 78.0, // Altura de la cara superior de la cama sobre el suelo (estimada)
  printX: PRINT_X,
  printY: PRINT_Y,
  printZ: PRINT_Z,
  hx: PRINT_X / 2, // 90
  hy: PRINT_Y / 2, // 90
  nozzleClearZ: FICHA.boquilla, // 4.76 mm
  beamClearZ: FICHA.barra, // 25 mm

  // Base unibody y eje Y (profundidad objetivo 315 mm -> -157..+157)
  footH: 5.5,
  ySpineHalfW: 68.0, // Espina central (-68 .. +68)
  baseYFront: -157.0,
  baseYBack: 157.0, // Profundidad total = 314 mm
  baseDeckTopZ: 46.5, // Todo bajo [-100..+100] queda <= 46.5 (< F + plateMinZ = 54.0)
  yRailX: 28.0, // Dos guías cilíndricas de acero del eje Y en x = ±28
  yRailTopZ: 52.8, // Tope estricto (< 54.0 fondo carro y < 54.5 umbral ver.mjs)

  // Ala derecha + columna Z única (+X)
  rightWingMinX: 105.0, // Claro >= 12 mm respecto a plate (max.x = +93)
  rightWingMaxX: 172.0,
  colMinX: 130.0, // Cara izquierda de la columna (claro vs head max.x 117.5 -> 12.5 mm)
  colMaxX: 172.0, // Ancho columna = 42 mm
  colYFront: 14.0,
  colYBack: 84.0, // Profundidad columna = 70 mm
  colTopZ: 365.0, // Altura total exacta = 365 mm
  zRailFaceX: 127.6, // Guía lineal Z en cara -X de la columna (x = 127.6 .. 129.8)

  // Cama (plate, origen en centro cara superior z = 0)
  peiW: PRINT_X + 6.0, // 186 mm (-93 .. +93)
  peiD: PRINT_Y + 6.0, // 186 mm (-93 .. +93)
  frontTabDepth: 13.0, // Lengüeta frontal hasta y = -106
  rearTabDepth: 8.5, // Pestaña trasera limpieza boquilla hasta y = +101.5
  plateMinZ: -24.0, // Fondo estricto del carro Y -> z_mundo = 78 - 24 = 54.0

  // Brazo X en voladizo (beam, origen en (0, 0, F))
  beamMinZ: 27.0, // >= 25.0 mm obligatorio
  beamMaxZ: 74.0, // A z=180: 78 + 180 + 74 = 332.0 (< tope columna 365, bajo tapa 345)
  xRailYFront: 22.8, // Cara frontal nominal de la guía lineal MGN12 (con bisel 0.25 -> 22.55)
  xRailZCenter: 49.0,
  xRailH: 12.0,
  beamArmLeftX: -128.0, // Punta izquierda del brazo estructural
  beamArmRightX: 121.0, // Entra en el carro Z (120.5 .. 126.2)
  zCarriageMinX: 120.5, // Claro vs head (90 + 28.5 = 118.5 -> 2.0 mm)
  zCarriageMaxX: 126.2, // >= 0.95 mm libre delante de tornillos carril Z (127.15)

  // Cabezal (head, origen en punta de boquilla z = 0)
  headMaxY: 21.85, // Patín trasero a >= 0.32 mm libre de tornillos MGN12 (22.17)
};

const MATS = crearMaterialesBase({
  size: 384,
  xMin: -DIM.peiW / 2,
  xMax: DIM.peiW / 2,
  yMin: -DIM.peiD / 2 - DIM.frontTabDepth,
  yMax: DIM.peiD / 2 + DIM.rearTabDepth,
  borderHalfX: DIM.printX / 2 - 2.5,
  borderHalfY: DIM.printY / 2 - 2.5,
});

// ============================================================================
// 2. Forma en planta unibody de la base asimétrica Bambu Lab A1 mini
//    Espina central Y (-68..+68) + puente derecho bajo + plataforma bajo columna/pantalla
// ============================================================================
function makeBasePlanShape(inset = 0) {
  const s = new THREE.Shape();
  const k = inset;
  const lx = -DIM.ySpineHalfW + k; // -68
  const sx = DIM.ySpineHalfW - k; // +68
  const rx = DIM.rightWingMaxX - k; // +172
  const yf = DIM.baseYFront + k; // -157
  const yb = DIM.baseYBack - k; // +157
  const wFront = -112 + k; // Frente del ala derecha (antes del soporte de pantalla)
  const wBack = 112 - k; // Trasera del ala derecha (detrás de la columna + puertos)
  const rInner = 104 + k; // Borde interno frontal del ala derecha (antes del puente)

  // Empezamos frente-izquierda y recorremos en sentido antihorario
  s.moveTo(lx + 16, yf);
  s.lineTo(sx - 16, yf);
  s.quadraticCurveTo(sx, yf, sx, yf + 16);
  // Hacia atrás por la cara derecha de la espina hasta el puente bajo
  s.lineTo(sx, -40 - k);
  s.quadraticCurveTo(sx, -26 - k, sx + 14, -26 - k);
  // Puente hacia el ala derecha (queda bajo z = 46.5, totalmente libre bajo plate)
  s.lineTo(rInner - 12, -26 - k);
  s.quadraticCurveTo(rInner, -26 - k, rInner, -40 - k);
  // Extensión frontal del ala derecha (soporte de pantalla táctil)
  s.lineTo(rInner, wFront + 16);
  s.quadraticCurveTo(rInner, wFront, rInner + 16, wFront);
  s.lineTo(rx - 16, wFront);
  s.quadraticCurveTo(rx, wFront, rx, wFront + 16);
  // Borde derecho completo bajo columna Z
  s.lineTo(rx, wBack - 16);
  s.quadraticCurveTo(rx, wBack, rx - 16, wBack);
  // Borde trasero del ala derecha hasta volver a la espina Y
  s.lineTo(sx + 16, wBack);
  s.quadraticCurveTo(sx, wBack, sx, wBack + 16);
  s.lineTo(sx, yb - 16);
  s.quadraticCurveTo(sx, yb, sx - 16, yb);
  // Borde trasero espina Y
  s.lineTo(lx + 16, yb);
  s.quadraticCurveTo(lx, yb, lx, yb - 16);
  // Borde izquierdo espina Y (sin columna izquierda: silueta ligera en voladizo)
  s.lineTo(lx, yf + 16);
  s.quadraticCurveTo(lx, yf, lx + 16, yf);
  s.closePath();
  return s;
}

// ============================================================================
// 3. NODO 1: BASE (pos = [0, 0, 0], suelo en z = 0)
// ============================================================================
function buildBase() {
  const col = crearColector();

  // --- 3.1 Patas de goma antivibración (z = 0.0 .. 5.5) ---
  const feet = [
    [-50, -138],
    [50, -138],
    [-50, 138],
    [50, 138],
    [122, -92],
    [154, -92],
    [122, 92],
    [154, 92],
  ];
  for (const [fx, fy] of feet) {
    const pad = cilindro(10.5, 11.8, DIM.footH, "z", 20);
    pad.translate(fx, fy, DIM.footH / 2);
    col.add(MATS.rubber, pad);

    const collar = cilindro(12.2, 12.6, 1.4, "z", 20);
    collar.translate(fx, fy, DIM.footH + 0.5);
    col.add(MATS.bodyAccent, collar);
  }

  // --- 3.2 Zócalo inferior oscuro + cuerpo principal unibody gris cálido ---
  const plinthShape = makeBasePlanShape(1.5);
  const plinth = extruirZ(plinthShape, 12.5, 1.6, 3, 12);
  plinth.translate(0, 0, DIM.footH);
  col.add(MATS.darkMatte, plinth);

  // Cuerpo superior principal (z = 16.5 .. 45.8) con bisel suave de producto
  const upperShape = makeBasePlanShape(0);
  const upperBody = extruirZ(upperShape, 29.3, 2.2, 3, 12);
  upperBody.translate(0, 0, 16.5);
  col.add(MATS.bodyPrimary, upperBody);

  // Línea de sombra / junta horizontal entre zócalo y carcasa
  const seamBand = extruirZ(makeBasePlanShape(0.8), 1.8, 0.3, 1, 10);
  seamBand.translate(0, 0, 15.8);
  col.add(MATS.rubber, seamBand);

  // Revestimiento lateral izquierdo sutil en segundo tono cálido (bajo la espina)
  const leftSkirt = cajaRedondeada(4.5, 252, 16.5, 1.4, 2);
  leftSkirt.translate(-66.6, 0, 30.0);
  col.add(MATS.bodySecondary, leftSkirt);

  // Tapa superior del ala derecha en segundo tono (marca la zona de la columna)
  const wingDeck = extruirZ(rectRedondeado(62, 206, 12), 2.4, 0.8, 2, 10);
  wingDeck.translate(138.5, 0, 44.1);
  col.add(MATS.bodySecondary, wingDeck);

  // --- 3.3 Canal central del eje Y, guías cilíndricas, correa GT2 y poleas ---
  // Bandeja embutida oscura (tope 46.5 para no invadir la cama)
  const yChannelBed = cajaRedondeada(78, 286, 4.0, 1.0, 2);
  yChannelBed.translate(0, 0, 42.8);
  col.add(MATS.darkMatte, yChannelBed);

  // Molduras laterales cálidas flanqueando el canal Y
  for (const sx of [-1, 1]) {
    const railFairing = cajaRedondeada(18, 282, 4.2, 1.6, 2);
    railFairing.translate(sx * 48.5, 0, 44.4);
    col.add(MATS.bodySecondary, railFairing);

    // Dos barras cilíndricas lineales de acero pulido (característico de A1 mini)
    // Radio 4.0, centro en z = 48.8 -> tope = 52.8 (< 54.0 fondo carro!)
    const shaft = cilindro(4.0, 4.0, 276, "y", 20);
    shaft.translate(sx * DIM.yRailX, 0, 48.8);
    col.add(MATS.steelPolished, shaft);

    // Soportes de extremo de las barras Y (front/back), tope estricto <= 52.8
    for (const sy of [-1, 1]) {
      const mount = cajaRedondeada(15.5, 11.5, 8.8, 1.6, 2);
      mount.translate(sx * DIM.yRailX, sy * 138.5, 47.9);
      col.add(MATS.bodyAccent, mount);
      addTornilloAllen(col, MATS, sx * DIM.yRailX, sy * 138.5, 52.2, "z", 1.5, 0.42, 1);
    }
  }

  // Correa dentada GT2 central del eje Y (tope 47.6 < 54.0)
  addCorreaGT2Y(col, MATS, {
    x: 0,
    yCenter: 0,
    z: 45.9,
    width: 6.8,
    length: 274,
    thick: 2.0,
    pitch: 8,
  });

  // Poleas delantera (loca) y trasera (motriz) del eje Y
  addPoleaConBridas(col, MATS, {
    x: 0,
    y: -136.5,
    z: 44.0,
    axis: "x",
    radius: 5.5,
    width: 8.5,
    flangeR: 6.8,
  });
  addPoleaConBridas(col, MATS, {
    x: 0,
    y: 136.5,
    z: 44.0,
    axis: "x",
    radius: 5.5,
    width: 8.5,
    flangeR: 6.8,
  });

  // Frente del eje Y: nariz adelantada fuera del bisel de upperBody (-159.20!) -> CERO z-fighting
  const frontNose = cajaRedondeada(48, 3.0, 19.0, 1.4, 2);
  frontNose.translate(0, -158.9, 31.0); // frente en y = -160.4 (1.2 mm delante de -159.20)
  col.add(MATS.bodyAccent, frontNose);

  const frontRecess = cajaRedondeada(20.0, 1.8, 10.6, 1.4, 2);
  frontRecess.translate(0, -159.9, 31.5); // frente en y = -160.8 (0.4 mm delante de frontNose)
  col.add(MATS.darkMatte, frontRecess);

  const tensionBolt = cilindro(3.3, 3.3, 2.2, "y", 16);
  tensionBolt.translate(0, -160.5, 31.5); // frente en y = -161.6
  col.add(MATS.pulleyMetal, tensionBolt);
  addTornilloAllen(col, MATS, 0, -161.4, 31.5, "y", 1.7, 0.4, -1);

  // Trasera de la espina Y: motor Y integrado + interruptor rojo + toma IEC
  const rearCap = cajaRedondeada(92, 10.0, 25.0, 2.8, 2);
  rearCap.translate(0, 154.0, 31.0);
  col.add(MATS.bodySecondary, rearCap);

  const rearVent = cajaRedondeada(44, 2.5, 11.0, 0.8, 1);
  rearVent.translate(-14, 158.2, 31.0);
  col.add(MATS.rubber, rearVent);
  for (let i = 0; i < 4; i++) {
    const slat = cajaRedondeada(40, 2.8, 1.0, 0.3, 1);
    slat.translate(-14, 158.6, 27.6 + i * 2.3);
    col.add(MATS.bodyAccent, slat);
  }

  // Tomas traseras en el ala derecha (power IEC, switch rojo, 2x puertos AMS lite)
  const ioPlate = cajaRedondeada(54, 4.0, 24.0, 1.8, 2);
  ioPlate.translate(138, 111.5, 29.0);
  col.add(MATS.darkMatte, ioPlate);

  const iecSocket = cajaRedondeada(18, 3.2, 12.0, 1.0, 1);
  iecSocket.translate(124, 113.2, 29.0);
  col.add(MATS.rubber, iecSocket);

  const pwrSwitch = cajaRedondeada(8.5, 4.4, 12.0, 0.9, 1);
  pwrSwitch.translate(141, 113.8, 29.0);
  col.add(MATS.redAccent, pwrSwitch);

  for (const px of [152.5, 159.5]) {
    const port = cilindro(2.4, 2.4, 3.0, "y", 12);
    port.translate(px, 113.5, 26.5);
    col.add(MATS.rubber, port);
    const pinRing = cilindro(1.8, 1.8, 0.6, "y", 12);
    pinRing.translate(px, 115.0, 26.5);
    col.add(MATS.steelPolished, pinRing);
  }

  // Ranura lateral microSD en el flanco derecho de la base
  const sdRecess = cajaRedondeada(2.4, 15.0, 3.2, 0.6, 1);
  sdRecess.translate(171.6, -44.0, 28.5);
  col.add(MATS.rubber, sdRecess);

  // Rejillas de aireación laterales derechas
  for (let i = 0; i < 6; i++) {
    const vSlot = cajaRedondeada(2.4, 3.8, 13.0, 0.7, 1);
    vSlot.translate(171.6, 6.0 + i * 7.8, 29.0);
    col.add(MATS.rubber, vSlot);
  }

  // --- 3.4 Pantalla táctil abatible en la esquina frontal derecha ---
  //     (x ∈ [107, 165], claro respecto a plate max.x = 93 -> 14 mm!)
  //     Giro NEGATIVO en X para que el cristal frontal (-Y) mire hacia delante y ARRIBA (-Y, +Z)!
  const hingeMount = cajaRedondeada(24, 18, 12.5, 2.4, 2);
  hingeMount.translate(136, -106.5, 35.5);
  col.add(MATS.bodyAccent, hingeMount);

  const hingeArm = cajaRedondeada(18, 18, 10.5, 2.0, 2);
  hingeArm.rotateX(THREE.MathUtils.degToRad(-16));
  hingeArm.translate(136, -115.0, 40.5);
  col.add(MATS.darkMetal, hingeArm);

  const hingePin = cilindro(2.8, 2.8, 23.0, "x", 14);
  hingePin.translate(136, -120.5, 44.5);
  col.add(MATS.pulleyMetal, hingePin);

  // Grupo pivotado para alinear exactamente carcasa, respaldo y cristal sin separaciones ni z-fighting
  const screenTilt = THREE.MathUtils.degToRad(-32);
  const placeScreen = (geom, dy = 0, dz = 0) => {
    geom.translate(0, dy, dz);
    geom.rotateX(screenTilt);
    geom.translate(136, -124.5, 55.0);
    return geom;
  };

  // Marco frontal grafito mate (espesor Y: -3.6 .. +3.6)
  col.add(MATS.darkMatte, placeScreen(extruirY(rectRedondeado(58.0, 42.0, 5.0), 7.2, 1.5, 3, 12), 0, 0));

  // Carcasa trasera cálida del panel táctil (trasera en +Y: 2.0 .. 5.2)
  col.add(MATS.bodySecondary, placeScreen(extruirY(rectRedondeado(52.0, 36.0, 4.2), 3.2, 0.9, 2, 10), 3.6, 0));

  // Bisel sutil metálico alrededor del área táctil (-Y: -3.85 .. -3.25)
  col.add(MATS.bodyAccent, placeScreen(extruirY(rectRedondeado(53.4, 37.2, 3.4), 0.8, 0.25, 1, 10), -3.55, 0));

  // Cristal táctil oscuro mirando hacia delante-arriba (-Y: -4.25 .. -3.65 -> cero z-fighting)
  col.add(MATS.glassScreen, placeScreen(extruirY(rectRedondeado(50.8, 34.8, 2.6), 0.7, 0.2, 2, 10), -3.95, 0));

  // Pequeño botón capacitivo inferior discreto (sin texto ni logos)
  col.add(MATS.darkMetal, placeScreen(cilindro(1.5, 1.5, 0.4, "y", 14), -4.3, -15.4));

  // --- 3.5 COLUMNA Z ÚNICA (lado derecho +X, x ∈ [130, 172], z ∈ [45, 365]) ---
  // Collarín escalonado inferior que asienta la columna sobre el ala derecha
  const colFootShape = rectRedondeado(46.0, 76.0, 9.0);
  const colFoot = extruirZ(colFootShape, 20.0, 2.2, 3, 12);
  colFoot.translate(151.0, 49.0, 44.5);
  col.add(MATS.bodySecondary, colFoot);

  const colFootTrim = extruirZ(rectRedondeado(43.5, 72.5, 7.5), 3.2, 0.6, 2, 10);
  colFootTrim.translate(151.0, 49.0, 63.5);
  col.add(MATS.bodyAccent, colFootTrim);

  // Perfil transversal de la columna (con rebaje frontal sutil y semicaras diferenciadas)
  const colFront = new THREE.Shape();
  colFront.moveTo(130.0, 19.0);
  colFront.lineTo(135.0, 14.0);
  colFront.lineTo(167.0, 14.0);
  colFront.lineTo(172.0, 19.0);
  colFront.lineTo(172.0, 49.0);
  colFront.lineTo(130.0, 49.0);
  colFront.closePath();
  const colFrontGeo = extruirZ(colFront, 286.0, 1.4, 2, 8);
  colFrontGeo.translate(0, 0, 64.5);
  col.add(MATS.bodyPrimary, colFrontGeo);

  // Semicara trasera de la columna en segundo tono cálido (aspecto moldeado bitono real)
  const colBack = new THREE.Shape();
  colBack.moveTo(130.0, 49.0);
  colBack.lineTo(172.0, 49.0);
  colBack.lineTo(172.0, 79.0);
  colBack.lineTo(167.0, 84.0);
  colBack.lineTo(135.0, 84.0);
  colBack.lineTo(130.0, 79.0);
  colBack.closePath();
  const colBackGeo = extruirZ(colBack, 286.0, 1.4, 2, 8);
  colBackGeo.translate(0, 0, 64.5);
  col.add(MATS.bodySecondary, colBackGeo);

  // Ranura de junta vertical entre semicaras (en ambas caras laterales y trasera)
  const vSeamR = cajaRedondeada(1.8, 2.2, 283.0, 0.4, 1);
  vSeamR.translate(172.1, 49.0, 207.5);
  col.add(MATS.darkMatte, vSeamR);

  // Rebaje vertical oscuro frontal (detalle estético característico de la torre A1 mini)
  const frontGroove = cajaRedondeada(14.0, 2.2, 250.0, 0.8, 1);
  frontGroove.translate(151.0, 13.8, 202.0);
  col.add(MATS.bodyAccent, frontGroove);
  const frontInnerSlot = cajaRedondeada(6.0, 2.4, 240.0, 0.6, 1);
  frontInnerSlot.translate(151.0, 13.1, 202.0);
  col.add(MATS.darkMatte, frontInnerSlot);

  // Ranura vertical izquierda (-X) para la guía lineal Z y tiras antipolvo (claro >= 0.95 mm de beam!)
  for (const dy of [37.5, 60.5]) {
    const dustStrip = cajaRedondeada(1.4, 6.2, 280.0, 0.35, 1);
    dustStrip.translate(129.9, dy, 206.0);
    col.add(MATS.rubber, dustStrip);
  }
  const zRailBack = cajaRedondeada(1.4, 16.0, 282.0, 0.3, 1);
  zRailBack.translate(129.7, 49.0, 206.0);
  col.add(MATS.darkMatte, zRailBack);

  // Guía lineal vertical de acero Z (x ∈ [127.6, 129.8], tornillos hasta 127.15 -> claro 0.95 mm vs beam 126.2!)
  const zRail = cajaRedondeada(2.2, 12.0, 276.0, 0.35, 1);
  zRail.translate(128.7, 49.0, 206.0);
  col.add(MATS.steelPolished, zRail);
  for (let bz = 78; bz <= 334; bz += 32) {
    addTornilloAllen(col, MATS, 127.6, 49.0, bz, "x", 1.35, 0.35, -1);
  }

  // Capitel y tapa superior redondeada de la columna Z (tope exacto z = 365.0 sin z-fighting!)
  const capCollar = extruirZ(rectRedondeado(44.2, 72.2, 8.0), 4.0, 0.8, 2, 10);
  capCollar.translate(151.0, 49.0, 346.5);
  col.add(MATS.bodyAccent, capCollar);

  const topCap = extruirZ(rectRedondeado(42.4, 70.4, 9.0), 14.0, 3.0, 4, 12);
  topCap.translate(151.0, 49.0, 350.0); // tope en z = 364.0
  col.add(MATS.bodyPrimary, topCap);

  // Aro biselado y tapón del cojinete superior Z (escalonados en Z, tope exacto 365.0!)
  const topRing = cilindro(12.2, 13.0, 0.8, "z", 28);
  topRing.translate(151.0, 49.0, 364.4); // 364.0 .. 364.8
  col.add(MATS.bodyAccent, topRing);

  const topPulleyCap = cilindro(9.6, 10.2, 0.5, "z", 24);
  topPulleyCap.translate(151.0, 49.0, 364.45); // 364.2 .. 364.7 (bajo el borde, cero solape)
  col.add(MATS.darkMatte, topPulleyCap);

  const topCenterBolt = cilindro(3.0, 3.0, 0.45, "z", 14);
  topCenterBolt.translate(151.0, 49.0, 364.77); // tope exacto en 364.995 ~ 365.0 mm
  col.add(MATS.pulleyMetal, topCenterBolt);

  // Costilla vertical sutil de detalle en la cara derecha de la columna
  for (let i = 0; i < 4; i++) {
    const sideSlot = cajaRedondeada(1.8, 18.0, 3.0, 0.7, 1);
    sideSlot.translate(172.0, 49.0, 118.0 + i * 7.2);
    col.add(MATS.rubber, sideSlot);
  }

  // Soporte compacto del portabobina lateral derecho (solo el anclaje, dentro del exterior 347)
  const spoolMount = cajaRedondeada(6.0, 28.0, 28.0, 2.4, 2);
  spoolMount.translate(173.2, 54.0, 268.0);
  col.add(MATS.bodyAccent, spoolMount);
  const spoolStub = cilindro(5.5, 6.2, 4.5, "x", 16);
  spoolStub.translate(176.2, 54.0, 268.0);
  col.add(MATS.darkMatte, spoolStub);

  // Rejilla trasera de disipación en la columna Z
  const colRearRecess = cajaRedondeada(26.0, 2.2, 44.0, 1.4, 1);
  colRearRecess.translate(151.0, 83.6, 114.0);
  col.add(MATS.darkMatte, colRearRecess);
  for (let i = 0; i < 6; i++) {
    const rSlat = cajaRedondeada(22.0, 2.4, 1.6, 0.4, 1);
    rSlat.translate(151.0, 84.0, 98.0 + i * 6.4);
    col.add(MATS.bodyAccent, rSlat);
  }

  // Tornillos visibles en la cara trasera superior de la columna
  for (const sx of [140, 162]) {
    for (const sz of [318, 336]) {
      addTornilloAllen(col, MATS, sx, 84.2, sz, "y", 1.5, 0.5, 1);
    }
  }

  return col.buildGroup("base", [0, 0, 0]);
}

// ============================================================================
// 4. NODO 2: PLATE (pos = [0, 0, F], cara superior en z = 0, cama útil 180×180)
// ============================================================================
function buildPlate() {
  const col = crearColector();
  const hw = DIM.peiW / 2; // 93
  const hd = DIM.peiD / 2; // 93
  const r = 3.5;

  // Chapa PEI continua con lengüeta frontal ergonómica y pestaña trasera de limpieza
  const plateShape = new THREE.Shape();
  plateShape.moveTo(-hw + r, -hd);
  plateShape.lineTo(-30, -hd);
  plateShape.quadraticCurveTo(-25, -hd, -23.5, -hd - 4);
  plateShape.lineTo(-20.5, -hd - DIM.frontTabDepth + 3.5);
  plateShape.quadraticCurveTo(-19, -hd - DIM.frontTabDepth, -14.5, -hd - DIM.frontTabDepth);
  plateShape.lineTo(14.5, -hd - DIM.frontTabDepth);
  plateShape.quadraticCurveTo(19, -hd - DIM.frontTabDepth, 20.5, -hd - DIM.frontTabDepth + 3.5);
  plateShape.lineTo(23.5, -hd - 4);
  plateShape.quadraticCurveTo(25, -hd, 30, -hd);
  plateShape.lineTo(hw - r, -hd);
  plateShape.absarc(hw - r, -hd + r, r, -Math.PI / 2, 0, false);
  plateShape.lineTo(hw, hd - r);
  plateShape.absarc(hw - r, hd - r, r, 0, Math.PI / 2, false);
  plateShape.lineTo(24, hd);
  plateShape.lineTo(20.5, hd + DIM.rearTabDepth - 1.8);
  plateShape.quadraticCurveTo(19.5, hd + DIM.rearTabDepth, 16, hd + DIM.rearTabDepth);
  plateShape.lineTo(-16, hd + DIM.rearTabDepth);
  plateShape.quadraticCurveTo(-19.5, hd + DIM.rearTabDepth, -20.5, hd + DIM.rearTabDepth - 1.8);
  plateShape.lineTo(-24, hd);
  plateShape.lineTo(-hw + r, hd);
  plateShape.absarc(-hw + r, hd - r, r, Math.PI / 2, Math.PI, false);
  plateShape.lineTo(-hw, -hd + r);
  plateShape.absarc(-hw + r, -hd + r, r, Math.PI, Math.PI * 1.5, false);

  // Cara superior exacta z = 0.000
  const peiTop = new THREE.ShapeGeometry(plateShape, 12);
  const posAttr = peiTop.attributes.position;
  const uvArr = new Float32Array(posAttr.count * 2);
  const spanX = DIM.peiW;
  const spanY = DIM.peiD + DIM.frontTabDepth + DIM.rearTabDepth;
  const y0 = -hd - DIM.frontTabDepth;
  for (let i = 0; i < posAttr.count; i++) {
    uvArr[i * 2] = (posAttr.getX(i) + hw) / spanX;
    uvArr[i * 2 + 1] = (posAttr.getY(i) - y0) / spanY;
  }
  peiTop.setAttribute("uv", new THREE.BufferAttribute(uvArr, 2));
  col.add(MATS.peiPlate, peiTop);

  // Espesor y canto de la chapa PEI (tope z = -0.10 -> cero z-fighting)
  const peiBody = extruirZ(plateShape, 1.1, 0.2, 2, 10);
  peiBody.translate(0, 0, -1.2);
  col.add(MATS.peiEdge, peiBody);

  // Nervaduras antideslizantes en lengüeta frontal (fuera de zona útil)
  for (let i = -1; i <= 1; i++) {
    const grip = cajaRedondeada(18, 1.0, 0.35, 0.14, 1);
    grip.translate(0, -100.0 + i * 2.4, -0.15);
    col.add(MATS.darkMatte, grip);
  }

  // Almohadilla metálica trasera para limpieza de boquilla (fuera de zona útil)
  const wipePad = cajaRedondeada(24, 4.4, 0.35, 0.14, 1);
  wipePad.translate(0, 97.2, -0.15);
  col.add(MATS.steelPolished, wipePad);

  // Lámina magnética + cama calefactada de aluminio + cubierta térmica inferior
  const magSheet = cajaRedondeada(184, 184, 1.2, 0.35, 1);
  magSheet.translate(0, 0, -1.8);
  col.add(MATS.rubber, magSheet);

  const aluBed = extruirZ(rectRedondeado(185, 185, 4.5), 3.4, 0.65, 2, 10);
  aluBed.translate(0, 0, -5.8);
  col.add(MATS.aluminumBrushed, aluBed);

  const bedUnder = extruirZ(rectRedondeado(174, 174, 7.0), 2.6, 0.75, 2, 10);
  bedUnder.translate(0, 0, -8.4);
  col.add(MATS.darkMatte, bedUnder);

  // Topes guía traseros para alinear la chapa PEI
  for (const sx of [-1, 1]) {
    const guide = cajaRedondeada(12, 7.0, 5.4, 1.2, 2);
    guide.translate(sx * 79, 95.0, -3.0);
    col.add(MATS.darkMatte, guide);
  }

  // Subchasis araña / bastidor de soporte de la cama
  const spiderCenter = cajaRedondeada(80, 108, 4.8, 1.6, 2);
  spiderCenter.translate(0, 0, -13.0);
  col.add(MATS.darkMetal, spiderCenter);

  for (const sy of [-1, 1]) {
    const arm = cajaRedondeada(148, 18, 4.2, 1.5, 2);
    arm.translate(0, sy * 62, -12.6);
    col.add(MATS.darkMetal, arm);
  }

  // Separadores + cabezas de nivelación en las 4 esquinas del subchasis
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      const spacer = cilindro(6.0, 6.8, 4.4, "z", 14);
      spacer.translate(sx * 64, sy * 62, -10.2);
      col.add(MATS.rubber, spacer);
      const boss = cilindro(4.2, 4.2, 2.0, "z", 12);
      boss.translate(sx * 64, sy * 62, -15.4);
      col.add(MATS.aluminumBrushed, boss);
    }
  }

  // Bloques lineales Y (estrictamente z >= -24.0 -> z_mundo >= 54.0 > 52.8 barras Y!)
  for (const sx of [-1, 1]) {
    for (const sy of [-30, 30]) {
      const block = cajaRedondeada(17.5, 26.0, 8.6, 1.8, 2);
      block.translate(sx * DIM.yRailX, sy, -19.7);
      col.add(MATS.darkMatte, block);

      for (const dy of [-13.2, 13.2]) {
        const ring = cilindro(4.2, 4.2, 1.0, "y", 16);
        ring.translate(sx * DIM.yRailX, sy + dy, -19.7);
        col.add(MATS.steelPolished, ring);
      }
    }
  }

  // Pinza de correa GT2 del carro Y
  const beltClamp = cajaRedondeada(18, 22, 8.2, 1.4, 2);
  beltClamp.translate(0, 0, -19.7);
  col.add(MATS.darkMetal, beltClamp);

  // Bota pasacables y mazo trasero flexible (estrictamente z >= -23.5!)
  const bedBoot = cajaRedondeada(18, 16, 8.2, 2.2, 2);
  bedBoot.translate(-34, 86, -11.8);
  col.add(MATS.rubber, bedBoot);

  const bedCable = tuboCurvo(
    [
      [-34, 93, -11.8],
      [-34, 108, -14.2],
      [-28, 112, -18.5],
      [-18, 103, -19.6],
      [-14, 84, -16.5],
    ],
    3.0,
    24,
    10
  );
  col.add(MATS.rubber, bedCable);

  return col.buildGroup("plate", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 5. NODO 3: BEAM (pos = [0, 0, F], brazo X en voladizo hacia -X)
//    Siempre z >= 25 mm y despejado de la columna Z en todo Z ∈ [0, 180]
// ============================================================================
function buildBeam() {
  const col = crearColector();

  // --- 5.1 Barra horizontal en voladizo del eje X (x ∈ [-128, +121]) ---
  const beamSec = new THREE.Shape();
  beamSec.moveTo(29.2, 32.0);
  beamSec.lineTo(33.2, 28.0);
  beamSec.lineTo(61.5, 28.0);
  beamSec.lineTo(65.8, 32.5);
  beamSec.lineTo(65.8, 65.5);
  beamSec.lineTo(61.5, 70.0);
  beamSec.lineTo(33.2, 70.0);
  beamSec.lineTo(29.2, 66.0);
  beamSec.closePath();

  const armLen = DIM.beamArmRightX - DIM.beamArmLeftX; // 249 mm
  const armCenterX = (DIM.beamArmRightX + DIM.beamArmLeftX) / 2; // -3.5 mm
  const armGeo = extruirX(beamSec, armLen, 1.4, 3, 8);
  armGeo.translate(armCenterX, 0, 0);
  col.add(MATS.bodyPrimary, armGeo);

  // Franja trasera en segundo tono cálido para separar visualmente las semicaras
  const beamBackTrim = cajaRedondeada(armLen - 14, 3.8, 28.0, 1.2, 2);
  beamBackTrim.translate(armCenterX, 64.5, 49.0);
  col.add(MATS.bodySecondary, beamBackTrim);

  // Rebajes oscuros frontales para los dos tramos de correa GT2
  for (const rz of [35.5, 62.5]) {
    const slot = cajaRedondeada(armLen - 10, 2.2, 5.0, 0.6, 1);
    slot.translate(armCenterX, 29.0, rz);
    col.add(MATS.darkMatte, slot);
  }

  // --- 5.2 Guía lineal frontal MGN12 real ---
  const railLen = 228.0; // -114 .. +114 (margen para recorrer head x ∈ [-90, +90])
  addGuiaLinealMGNX(col, MATS, {
    length: railLen,
    yFront: DIM.xRailYFront,
    depth: 6.8,
    zCenter: DIM.xRailZCenter,
    height: DIM.xRailH,
    boltStep: 24,
  });

  // Correas GT2 superior e inferior del eje X
  for (const bz of [35.5, 62.5]) {
    const xBelt = new THREE.BoxGeometry(railLen + 14, 1.8, 3.8);
    xBelt.translate(0, 27.2, bz);
    col.add(MATS.rubber, xBelt);
  }

  // --- 5.3 Tapa izquierda redondeada + polea loca + Purge Wiper en voladizo ---
  const leftCap = cajaRedondeada(18.0, 41.5, 44.0, 4.2, 3);
  leftCap.translate(-129.0, 47.6, 49.0);
  col.add(MATS.bodySecondary, leftCap);

  const leftJoint = cajaRedondeada(2.2, 37.5, 40.0, 0.6, 1);
  leftJoint.translate(-120.2, 47.4, 49.0);
  col.add(MATS.darkMatte, leftJoint);

  const leftEndPlate = cajaRedondeada(3.6, 33.0, 34.0, 1.6, 2);
  leftEndPlate.translate(-137.4, 47.6, 49.0);
  col.add(MATS.bodyAccent, leftEndPlate);

  // Tornillos en la tapa izquierda
  for (const ty of [37, 58]) {
    for (const tz of [38, 60]) {
      addTornilloAllen(col, MATS, -139.2, ty, tz, "x", 1.35, 0.45, -1);
    }
  }

  // Tensor lateral izquierdo del eje X
  const xTensKnob = cilindro(5.5, 5.5, 4.5, "x", 16);
  xTensKnob.translate(-140.2, 31.0, 49.0);
  col.add(MATS.darkMetal, xTensKnob);

  // Polea loca oscura izquierda
  addPoleaConBridas(col, MATS, {
    x: -119.0,
    y: 27.0,
    z: 49.0,
    axis: "y",
    radius: 5.0,
    width: 7.0,
    flangeR: 6.0,
  });

  // Purge Wiper característico colgando del extremo izquierdo en voladizo (x ∈ [-162, -124])
  const wiperCollar = cajaRedondeada(8.5, 24.0, 15.5, 2.6, 2);
  wiperCollar.translate(-136.5, 24.5, 38.5);
  col.add(MATS.bodySecondary, wiperCollar);

  const wiperArm = cajaRedondeada(22.0, 20.0, 11.5, 2.6, 2);
  wiperArm.translate(-143.0, 19.5, 38.0);
  col.add(MATS.bodyAccent, wiperArm);

  const chuteBase = cajaRedondeada(21.0, 26.0, 4.2, 1.4, 2);
  chuteBase.translate(-151.5, 7.0, 31.0);
  col.add(MATS.darkMatte, chuteBase);

  for (const dx of [-9.3, 9.3]) {
    const wall = cajaRedondeada(2.4, 24.0, 11.2, 0.8, 1);
    wall.translate(-151.5 + dx, 7.0, 36.6);
    col.add(MATS.darkMatte, wall);
  }
  const chuteBack = cajaRedondeada(20.0, 2.6, 11.2, 0.8, 1);
  chuteBack.translate(-151.5, 19.0, 36.6);
  col.add(MATS.darkMatte, chuteBack);

  const flickLever = cajaRedondeada(15.0, 3.4, 2.5, 0.7, 1);
  flickLever.translate(-150.0, -2.5, 42.4);
  col.add(MATS.steelPolished, flickLever);

  const wipeSilicone = cajaRedondeada(7.2, 4.8, 3.4, 0.7, 1);
  wipeSilicone.translate(-154.5, -4.5, 42.8);
  col.add(MATS.rubber, wipeSilicone);

  // --- 5.4 Carro raíz Z en el extremo derecho (x ∈ [120.5, 126.2], >= 0.95 mm libre del carril Z!) ---
  // Cartela / hombro reforzado del voladizo (aspecto estructural real de A1 mini)
  const rootGusset = new THREE.Shape();
  rootGusset.moveTo(92.0, 28.0);
  rootGusset.lineTo(120.8, 28.0);
  rootGusset.lineTo(120.8, 72.5);
  rootGusset.lineTo(100.0, 72.5);
  rootGusset.quadraticCurveTo(95.0, 70.0, 92.0, 66.0);
  rootGusset.closePath();
  const rootGeo = extruirY(rootGusset, 40.5, 1.4, 2, 8);
  rootGeo.translate(0, 49.0, 0);
  col.add(MATS.bodySecondary, rootGeo);

  // Placa vertical del carro Z que acompaña la guía lineal izquierda de la columna
  const zCarriage = cajaRedondeada(5.7, 48.0, 46.5, 1.2, 2);
  zCarriage.translate(123.35, 49.0, 50.25); // x: 120.5 .. 126.2 (< 127.15 tornillos carril Z!)
  col.add(MATS.darkMetal, zCarriage);

  // Junta vertical oscura entre hombro y placa deslizante
  const rootJoint = cajaRedondeada(1.8, 42.0, 43.0, 0.5, 1);
  rootJoint.translate(120.2, 49.0, 50.0);
  col.add(MATS.rubber, rootJoint);

  // Motor compacto del eje X integrado en la parte trasera izquierda de la raíz (x <= 122)
  const xMotor = cajaRedondeada(30.0, 14.0, 30.0, 3.0, 3);
  xMotor.translate(107.0, 73.5, 49.5); // y: 66.5 .. 80.5, x: 92 .. 122 (< 130 columna!)
  col.add(MATS.darkMetal, xMotor);

  const xMotorCap = cilindro(10.0, 10.0, 2.8, "y", 20);
  xMotorCap.translate(107.0, 81.2, 49.5);
  col.add(MATS.pulleyMetal, xMotorCap);

  // --- 5.5 Módulo de cámara en la esquina frontal del carro Z ---
  //     (y ∈ [1.2, 12.0] -> 2.0 mm delante de la columna y=14.0; x >= 121.5 -> 3.0 mm de head!)
  const camArm = cajaRedondeada(5.6, 18.0, 14.0, 1.6, 2);
  camArm.translate(123.35, 17.5, 50.5); // x: 120.55 .. 126.15 (< 127.15!)
  col.add(MATS.bodyAccent, camArm);

  const camBody = cajaRedondeada(24.0, 10.8, 17.5, 2.8, 3);
  camBody.translate(133.5, 6.6, 50.5); // x: 121.5..145.5, y: 1.2..12.0 (< 14.0 columna!)
  col.add(MATS.bodyAccent, camBody);

  const camBezel = cilindro(5.2, 5.6, 2.2, "y", 18);
  camBezel.translate(130.5, 0.9, 50.5);
  col.add(MATS.darkMatte, camBezel);

  const camLens = cilindro(3.4, 3.4, 0.8, "y", 16);
  camLens.translate(130.5, -0.1, 50.5);
  col.add(MATS.glassScreen, camLens);

  const shutter = cajaRedondeada(3.8, 2.0, 6.6, 0.6, 1);
  shutter.translate(139.0, 0.9, 50.5);
  col.add(MATS.redAccent, shutter);

  // Pequeña guía trasera de cables en el brazo X
  for (const cx of [-82, -12, 58]) {
    const clip = cajaRedondeada(10, 5.0, 8.5, 1.4, 2);
    clip.translate(cx, 67.5, 49.0);
    col.add(MATS.darkMatte, clip);
  }
  const beamCable = tuboCurvo(
    [
      [-118, 67.8, 49.0],
      [-55, 68.8, 48.2],
      [10, 68.8, 49.0],
      [75, 68.2, 48.5],
      [96, 68.8, 49.2],
    ],
    2.0,
    22,
    8
  );
  col.add(MATS.rubber, beamCable);

  return col.buildGroup("beam", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 6. NODO 4: HEAD (pos = [0, 0, F], punta de boquilla en (0, 0, 0))
//    Compacto, visible desde delante y 35° arriba, boquilla <= 6 mm bajo z=4.76
// ============================================================================
function buildHead() {
  const col = crearColector();

  // --- 6.1 Boquilla de latón torneada (z = 0.000 .. 6.1, r <= 3.25 << 6.0) ---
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

  // --- 6.2 Calcetín de silicona (con bisel: 5.8 - 0.75 = 5.05 > 4.76 mm) ---
  const sockSec = new THREE.Shape();
  sockSec.moveTo(-4.2, 5.8);
  sockSec.lineTo(6.6, 5.8);
  sockSec.lineTo(7.8, 7.6);
  sockSec.lineTo(7.8, 15.8);
  sockSec.lineTo(-6.6, 15.8);
  sockSec.lineTo(-6.6, 8.6);
  sockSec.closePath();
  col.add(MATS.rubber, extruirX(sockSec, 13.6, 0.75, 3, 8));

  // --- 6.3 Disipador de aletas quick-swap + clip de acero inoxidable ---
  const heatsinkCore = cajaRedondeada(12.0, 11.0, 13.0, 0.8, 2);
  heatsinkCore.translate(0, 1.2, 22.3);
  col.add(MATS.aluminumBrushed, heatsinkCore);

  for (let i = 0; i < 5; i++) {
    const fin = cajaRedondeada(15.4, 13.0, 1.0, 0.2, 1);
    fin.translate(0, 0.8, 17.2 + i * 2.4);
    col.add(MATS.aluminumBrushed, fin);
  }

  const latchWire = tuboCurvo(
    [
      [-7.4, 4.0, 24.5],
      [-8.2, -7.2, 21.5],
      [-7.1, -8.5, 13.2],
      [0.0, -8.8, 12.6],
      [7.1, -8.5, 13.2],
      [8.2, -7.2, 21.5],
      [7.4, 4.0, 24.5],
    ],
    0.7,
    26,
    8
  );
  col.add(MATS.steelPolished, latchWire);

  // --- 6.4 Conductos aerodinámicos duales laterales (frente central despejado para vista 35°) ---
  for (const sx of [-1, 1]) {
    const ductShape = new THREE.Shape();
    if (sx > 0) {
      ductShape.moveTo(15.6, 26.5);
      ductShape.lineTo(24.6, 26.5);
      ductShape.lineTo(24.6, 19.2);
      ductShape.quadraticCurveTo(23.8, 11.8, 17.0, 8.6);
      ductShape.lineTo(11.0, 8.0);
      ductShape.lineTo(10.2, 11.0);
      ductShape.quadraticCurveTo(15.2, 13.6, 16.6, 19.8);
      ductShape.closePath();
    } else {
      ductShape.moveTo(-24.6, 26.5);
      ductShape.lineTo(-15.6, 26.5);
      ductShape.lineTo(-16.6, 19.8);
      ductShape.quadraticCurveTo(-15.2, 13.6, -10.2, 11.0);
      ductShape.lineTo(-11.0, 8.0);
      ductShape.lineTo(-17.0, 8.6);
      ductShape.quadraticCurveTo(-23.8, 11.8, -24.6, 19.2);
      ductShape.closePath();
    }
    const ductBody = extruirY(ductShape, 15.6, 1.2, 3, 10);
    ductBody.translate(0, 2.2, 0);
    col.add(MATS.darkMatte, ductBody);

    const outlet = new THREE.BoxGeometry(1.4, 8.2, 2.0);
    outlet.rotateY(sx * THREE.MathUtils.degToRad(26));
    outlet.translate(sx * 10.4, 1.8, 9.3);
    col.add(MATS.rubber, outlet);
  }

  // --- 6.5 Chasis principal del cabezal (grafito técnico oscuro) ---
  const coreBody = extruirY(rectRedondeado(52.0, 48.0, 8.5), 31.8, 2.5, 3, 12);
  coreBody.translate(0, 1.6, 48.5);
  col.add(MATS.darkMatte, coreBody);

  for (const sx of [-1, 1]) {
    const sideRecess = cajaRedondeada(2.0, 18.5, 24.5, 1.0, 2);
    sideRecess.translate(sx * 25.8, -0.5, 43.0);
    col.add(MATS.rubber, sideRecess);

    for (let i = 0; i < 5; i++) {
      const slat = cajaRedondeada(2.4, 16.5, 1.5, 0.4, 1);
      slat.translate(sx * 26.1, -0.5, 34.0 + i * 4.5);
      col.add(MATS.bodyAccent, slat);
    }
  }

  // --- 6.6 Tapa frontal magnética con DOBLE CURVATURA SUAVE REAL (tapaAbombada) ---
  const coverGap = extruirY(rectRedondeado(49.4, 45.6, 8.0), 2.8, 0.6, 1, 12);
  coverGap.translate(0, -15.0, 48.8);
  col.add(MATS.rubber, coverGap);

  const wheelZ = 52.8;
  const frontCover = tapaAbombada({
    width: 52.0,
    height: 48.0,
    depth: 11.8,
    dome: 3.0,
    segsU: 40,
    segsV: 32,
    recess: null,
  });
  frontCover.translate(0, -19.2, 48.8); // ápice en ~ -26.15 mm
  col.add(MATS.bodyPrimary, frontCover);

  // Toma inferior horizontal en el mentón
  const chinScoop = cajaRedondeada(24.0, 2.5, 4.0, 1.1, 2);
  chinScoop.translate(0, -25.0, 32.5);
  col.add(MATS.rubber, chinScoop);

  const chinBlade = cajaRedondeada(20.0, 2.2, 1.0, 0.4, 1);
  chinBlade.translate(0, -25.6, 32.5);
  col.add(MATS.bodyAccent, chinBlade);

  // Muescas laterales de agarre de la tapa
  for (const sx of [-1, 1]) {
    const grip = cajaRedondeada(1.3, 4.0, 10.0, 0.5, 1);
    grip.translate(sx * 25.4, -18.8, 34.5);
    col.add(MATS.bodyAccent, grip);
  }

  // --- 6.7 Ventilador / rotor central con 7 aspas inclinadas (kit-impresora.mjs) + rejilla ---
  const bezelProf = [
    [9.4, 0.0],
    [12.4, 0.0],
    [12.1, 1.1],
    [10.9, 2.4],
    [9.4, 2.4],
  ];
  const ringBezel = revolucionZ(bezelProf, 32);
  ringBezel.rotateX(Math.PI / 2);
  ringBezel.translate(0, -25.1, wheelZ); // falda encastrada en el domo -> frente en -27.5
  col.add(MATS.bodyAccent, ringBezel);

  // Cavidad profunda oscura (strictly delante del ápice del domo -26.15!)
  const ringWell = cilindro(9.5, 9.5, 0.45, "y", 28);
  ringWell.translate(0, -26.6, wheelZ);
  col.add(MATS.rubber, ringWell);

  addRotorVentilador(col, MATS, {
    x: 0,
    y: -27.05,
    z: wheelZ,
    radius: 9.0,
    axis: "y",
    bladeCount: 7,
    hubRatio: 0.34,
    thickness: 0.85,
    bladeThick: 0.5,
    pitch: 0.48,
  });

  // Rejilla protectora fina horizontal de 3 lamas enrasada dentro del aro
  for (const dz of [-4.4, 0.0, 4.4]) {
    const chord = 2 * Math.sqrt(Math.max(1, 9.4 * 9.4 - dz * dz));
    const louver = cajaRedondeada(chord, 0.45, 0.82, 0.16, 1);
    louver.translate(0, -27.45, wheelZ + dz);
    col.add(MATS.bodySecondary, louver);
  }

  // --- 6.8 Palanca lateral del cortador de filamento (lado izquierdo) ---
  const cutterPivot = cilindro(2.8, 2.8, 3.8, "y", 14);
  cutterPivot.translate(-26.2, -5.5, 50.0);
  col.add(MATS.darkMetal, cutterPivot);

  const cutterLever = cajaRedondeada(3.0, 14.0, 7.0, 1.1, 2);
  cutterLever.translate(-27.2, 1.5, 50.0);
  col.add(MATS.darkMatte, cutterLever);

  const cutterPad = cajaRedondeada(1.8, 5.8, 5.6, 0.7, 1);
  cutterPad.translate(-27.8, 5.8, 50.0);
  col.add(MATS.bodyAccent, cutterPad);

  // --- 6.9 Hub superior de filamento 4-en-1 + bota y bucle USB-C ---
  const hubBase = cajaRedondeada(22.0, 17.0, 8.0, 2.6, 3);
  hubBase.translate(0, -0.8, 75.0);
  col.add(MATS.darkMatte, hubBase);

  const portOffsets = [
    [-5.0, -3.2],
    [5.0, -3.2],
    [-5.0, 3.2],
    [5.0, 3.2],
  ];
  for (const [px, py] of portOffsets) {
    const colletBody = cilindro(2.4, 2.8, 4.6, "z", 14);
    colletBody.translate(px, -0.8 + py, 80.8);
    col.add(MATS.steelPolished, colletBody);

    const pushRing = cilindro(2.1, 2.1, 1.4, "z", 14);
    pushRing.translate(px, -0.8 + py, 83.5);
    col.add(MATS.darkMatte, pushRing);

    const bore = cilindro(1.05, 1.05, 0.4, "z", 12);
    bore.translate(px, -0.8 + py, 84.15);
    col.add(MATS.rubber, bore);
  }

  const usbcBoot = cajaRedondeada(9.0, 7.8, 7.2, 1.8, 2);
  usbcBoot.translate(15.2, 5.2, 74.5);
  col.add(MATS.rubber, usbcBoot);

  const headRearClip = cajaRedondeada(9.5, 5.2, 8.5, 1.4, 2);
  headRearClip.translate(14.8, 19.0, 65.0);
  col.add(MATS.darkMatte, headRearClip);

  const headCable = tuboCurvo(
    [
      [15.2, 5.2, 77.6],
      [16.8, 11.2, 81.8],
      [16.8, 18.2, 78.2],
      [15.4, 19.6, 67.5],
      [14.4, 18.0, 57.5],
    ],
    2.1,
    22,
    10
  );
  col.add(MATS.rubber, headCable);

  // --- 6.10 Patín deslizante trasero sobre la guía lineal X (>= 0.32 mm libre de tornillos MGN12 en 22.17!) ---
  const carriageBlock = cajaRedondeada(32.0, 7.2, 19.6, 1.4, 2);
  carriageBlock.translate(0, 18.25, DIM.xRailZCenter); // trasera en y = 21.85 (< 22.17!)
  col.add(MATS.darkMetal, carriageBlock);

  for (const sx of [-1, 1]) {
    const wiper = cajaRedondeada(3.2, 7.6, 18.8, 0.8, 1);
    wiper.translate(sx * 16.4, 18.05, DIM.xRailZCenter); // trasera en y = 21.85 (< 22.17!)
    col.add(MATS.rubber, wiper);
  }

  addTornilloAllen(col, MATS, -11, 17.5, 61.5, "y", 1.4, 0.45, 1);
  addTornilloAllen(col, MATS, 11, 17.5, 61.5, "y", 1.4, 0.45, 1);

  return col.buildGroup("head", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 7. Ensamblaje de escena y exportación
// ============================================================================
const scene = new THREE.Scene();
scene.name = "bambu_a1_mini";
scene.add(buildBase(), buildPlate(), buildBeam(), buildHead());

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
console.log(`Generado ${OUT_GLB} (${Math.round(bytes / 1024)} kB)`);
