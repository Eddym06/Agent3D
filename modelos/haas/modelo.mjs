// haas/modelo.mjs
// Genera haas/modelo.glb: centro de mecanizado vertical (tipo Haas VF-2 actual, 2020+)
// Segunda ronda: proporción ancha y baja (2250 x 1800), alas por delante de las puertas,
// panel NGC sobre el ala derecha, ala izquierda con estante/bandeja inclinada, torre oscura
// que sube/baja con el cabezal, zócalo biselado en dos tramos, salida de viruta rectangular
// inclinada, tambor blanco del carrusel cubriendo los conos y trasera con armario a la derecha.
// Ejecutar desde modelos/ con: node haas/modelo.mjs

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  crearColector,
  exportarGLB,
  crearMaterialesHaas,
  rectRedondeado,
  huecoRectRedondeado,
  extruirZ,
  extruirX,
  extruirY,
  revolucionZ,
  cilindro,
  cajaRedondeada,
  tuboCurvo,
  addTornilloAllen,
  addTornilloHueco,
  addGuiaLinealHGR,
  addPatinLineal,
  addHusilloBolasEje,
  addServoMotor,
  addBridaMordaza,
  addRejillaVentilacion,
  addPortaherramientasCAT40,
  addCarruselParaguas20,
  addCubiertaTelescopicaZ,
  addCubiertaTelescopicaY,
  addBoquillaRefrigeranteExacta,
  addSinfinVirutas,
  addPanelControlNGC,
  addEstanteIzquierdo,
} from "./piezas.mjs";

const __dir = dirname(fileURLToPath(import.meta.url));
const OUT_GLB = join(__dir, "modelo.glb");

// ============================================================================
// Cotas principales (mm, Z arriba, frente en -Y, suelo z = 0, eje husillo x=0,y=0)
// ============================================================================
const D = {
  yRailX: 280,
  zYRailBase: 660,
  yRailH: 28,
  yRailStart: -410,
  yRailEnd: 380,

  zTableTop: 900,
  zTableThick: 72,

  zViseTop: 975,
  viseHalfW: 86,
  viseHalfL: 162,

  colFrontY: 420,
  colBackY: 960,
  colHalfW: 255,

  zHeadRef: 1510,
  boquillas: [
    [64, 64, 6],
    [-64, 64, 6],
    [64, -64, 6],
    [-64, -64, 6],
  ],

  carouselParkedX: -690,
  carouselZ: 1395,
  carouselR: 290,
};

// ============================================================================
// 1. BASE (bancada, columna de fundición sin torre falsa, tapas telescópicas Z
//          anchas de 8 láminas, chapas inclinadas claras, faldón frontal de bancada,
//          sinfín y patas niveladoras visibles)
// Límites: z >= 0, x ∈ [-950, 950], y ∈ [-760, 1150]
// ============================================================================
function buildBase(mats) {
  const col = crearColector();

  // --- 1.1 Patas niveladoras visibles (apoyo exacto en z = 0) ---
  const feet = [
    [-760, -520], [-280, -520], [280, -520], [760, -520],
    [-760, 320],  [0, 320],     [760, 320],
    [-220, 900],  [220, 900],
  ];
  for (const [fx, fy] of feet) {
    const pad = cilindro(50, 56, 20, "z", 16);
    pad.translate(fx, fy, 10);
    col.add(mats.rubber, pad);
    const nut = cilindro(28, 28, 14, "z", 6);
    nut.translate(fx, fy, 27);
    col.add(mats.darkMetal, nut);
    const stem = cilindro(20, 20, 24, "z", 12);
    stem.translate(fx, fy, 46);
    col.add(mats.groundSteel, stem);
  }

  // --- 1.2 Zócalo inferior de bancada y cuerpo de fundición ---
  const plinth = cajaRedondeada(1840, 920, 74, 14, 2);
  plinth.translate(0, -40, 94);
  col.add(mats.castIronDark, plinth);

  const bedMain = cajaRedondeada(1060, 860, 510, 16, 2);
  bedMain.translate(0, 20, 384);
  col.add(mats.castIron, bedMain);

  // Nervaduras laterales de la bancada
  for (const rx of [-530, 530]) {
    for (const ry of [-310, -100, 110, 320]) {
      const rib = cajaRedondeada(26, 42, 400, 4, 1);
      rib.translate(rx, ry, 384);
      col.add(mats.castIronDark, rib);
    }
  }

  // --- 1.3 Chapas claras inclinadas hacia el canal de viruta (fotos 07, 08, 10) ---
  for (const sx of [-1, 1]) {
    const slopeProf = new THREE.Shape();
    slopeProf.moveTo(-510, 160);
    slopeProf.lineTo(-220, 120);
    slopeProf.lineTo(395, 360);
    slopeProf.lineTo(395, 392);
    slopeProf.lineTo(-220, 152);
    slopeProf.lineTo(-510, 192);
    slopeProf.closePath();
    const slopeGeo = extruirX(slopeProf, 380, 3, 1, 4);
    slopeGeo.translate(sx * 725, 0, 0);
    col.add(mats.shellLight, slopeGeo);
  }

  // Faldón frontal que tapa la bancada y guías/tornillos por delante (punto 9)
  const frontBedApron = cajaRedondeada(1820, 42, 410, 6, 1);
  frontBedApron.translate(0, -490, 470); // z ∈ [265, 675], conectado al zócalo
  col.add(mats.shellCharcoal, frontBedApron);
  const frontBedLip = cajaRedondeada(1820, 110, 24, 4, 1);
  frontBedLip.translate(0, -456, 668);
  col.add(mats.shellCharcoal, frontBedLip);

  // Chapa inclinada bajo el centro para guiar virutas al sinfín
  const centerPan = cajaRedondeada(980, 280, 16, 3, 1);
  centerPan.rotateX(-0.34);
  centerPan.translate(0, -145, 588);
  col.add(mats.shellCharcoal, centerPan);

  // Canaleta y sinfín helicoidal de virutas (y = -340)
  const troughBot = cajaRedondeada(1840, 170, 22, 4, 1);
  troughBot.translate(0, -340, 128);
  col.add(mats.castIronDark, troughBot);
  const troughFront = cajaRedondeada(1840, 20, 160, 4, 1);
  troughFront.translate(0, -418, 202);
  col.add(mats.shellDark, troughFront);
  const troughBack = cajaRedondeada(1840, 20, 150, 4, 1);
  troughBack.translate(0, -262, 196);
  col.add(mats.shellDark, troughBack);

  addSinfinVirutas(col, mats, {
    xStart: -880,
    xEnd: 820,
    y: -340,
    z: 196,
    rShaft: 16,
    rFlight: 50,
    pitch: 115,
  });

  // Motor del sinfín en el extremo derecho
  addServoMotor(col, mats, {
    axis: "x",
    dir: 1,
    cx: 850,
    cy: -340,
    cz: 196,
    radius: 38,
    length: 98,
    flangeSize: 88,
  });

  // --- 1.4 Guías lineales Y sobre la bancada (cima z = 688) ---
  for (const sx of [-1, 1]) {
    const pad = cajaRedondeada(64, 800, 10, 2, 1);
    pad.translate(sx * D.yRailX, -10, D.zYRailBase - 5);
    col.add(mats.castIronDark, pad);

    addGuiaLinealHGR(col, mats, {
      axis: "y",
      topDir: "+z",
      start: D.yRailStart,
      end: D.yRailEnd,
      cx: sx * D.yRailX,
      cz: D.zYRailBase,
      width: 38,
      height: D.yRailH,
      boltStep: 68,
    });
  }

  addHusilloBolasEje(col, mats, {
    axis: "y",
    start: -400,
    end: 370,
    cx: 0,
    cz: 636,
    rCore: 16,
    rCrest: 20,
    pitch: 14,
  });
  for (const sy of [-416, 386]) {
    const blk = cajaRedondeada(68, 40, 66, 4, 2);
    blk.translate(0, sy, 636);
    col.add(mats.darkMetal, blk);
  }

  // Cubierta telescópica de acero inoxidable en eje Y (tapa guías y husillo Y bajo la mesa, z <= 684 < 690)
  addCubiertaTelescopicaY(col, mats, {
    yStart: -418,
    yEnd: 382,
    width: 650,
    zTop: 684,
    leaves: 6,
  });

  // --- 1.5 Columna de fundición trasera (cara delantera en y = 420) ---
  // Sobresale limpiamente por detrás de enclosure (y hasta 1040) para la vista trasera (punto 10),
  // pero en ALTURA queda contenida (z <= 1830) para que solo la torre de `head` asome por encima!
  const colFoot = cajaRedondeada(560, 620, 660, 18, 2);
  colFoot.translate(0, 730, 380);
  col.add(mats.castIronDark, colFoot);

  const colBody = cajaRedondeada(510, 620, 1140, 22, 2);
  colBody.translate(0, 730, 1250); // y: 420..1040, z: 680..1820
  col.add(mats.shellCharcoal, colBody);

  // Tapa superior plana de la columna (discreta al nivel del techo)
  const colCap = cajaRedondeada(490, 560, 36, 10, 2);
  colCap.translate(0, 740, 1828);
  col.add(mats.darkMetal, colCap);

  // Nervaduras laterales de la columna
  for (let rz = 900; rz <= 1620; rz += 240) {
    const rib = cajaRedondeada(542, 420, 30, 6, 1);
    rib.translate(0, 730, rz);
    col.add(mats.castIronDark, rib);
  }

  // Guías lineales verticales Z sobre la columna (y = 398..420)
  for (const sx of [-1, 1]) {
    addGuiaLinealHGR(col, mats, {
      axis: "z",
      topDir: "-y",
      start: 900,
      end: 1790,
      cx: sx * 155,
      cy: D.colFrontY,
      width: 34,
      height: 22,
      boltStep: 80,
    });
  }

  // Cubierta telescópica ANCHA de acero inoxidable en el eje Z (12 láminas finas escalonadas)
  addCubiertaTelescopicaZ(col, mats, {
    cx: 0,
    frontY: 414,
    width: 396,
    zBot: 760,
    zTop: 1790,
    leaves: 12,
  });

  // Servomotor Z compacto escondido en la parte trasera superior de la columna
  addServoMotor(col, mats, {
    axis: "z",
    dir: 1,
    cx: 0,
    cy: 780,
    cz: 1850,
    radius: 44,
    length: 96,
    flangeSize: 96,
  });

  return col.buildGroup("base", [0, 0, 0]);
}

// ============================================================================
// 2. ENCLOSURE (ancha y baja ~2250 x 1800, trasera con armario claro a la derecha,
//               columna oscura en medio y depósito bajo; salida de viruta rectangular
//               inclinada grande a la izquierda; paredes interiores claras inclinadas)
// Límites: z ∈ [0, 1850], x ∈ [-1300, 1200], y ∈ [-900, 1250]
// ============================================================================
function buildEnclosure(mats) {
  const col = crearColector();
  const wallT = 45;
  const xLeftIn = -1080;  // outer x = -1125 (ancho total = 2250 mm exacto!)
  const xRightIn = 1080;  // outer x = +1125
  const yFront = -552;
  const yBack = 980;
  const lenY = yBack - yFront;
  const midY = (yFront + yBack) / 2;
  const roofZ = 1800;     // baja y ancha como la VF-2 real (punto 1)

  // --- 2.1 Paredes laterales izquierda y derecha + zócalo en dos tramos ---
  for (const [sx, xIn] of [[-1, xLeftIn], [1, xRightIn]]) {
    const cx = xIn + sx * (wallT / 2);

    // Tramo inferior retraído (z = 50..120)
    const kickSide = cajaRedondeada(wallT - 6, lenY - 40, 72, 6, 1);
    kickSide.translate(cx - sx * 12, midY + 10, 86);
    col.add(mats.darkMetal, kickSide);

    // Tramo superior del zócalo gris oscuro (z = 120..520)
    const lowWall = cajaRedondeada(wallT, lenY, 400, 8, 2);
    lowWall.translate(cx, midY, 320);
    col.add(mats.shellCharcoal, lowWall);

    // Panel superior gris muy claro satinado (z = 520..1760)
    const upWall = cajaRedondeada(wallT, lenY, roofZ - 560, 8, 2);
    upWall.translate(cx, midY, 520 + (roofZ - 560) * 0.5);
    col.add(mats.shellLight, upWall);

    // Corona superior gris carbón (z = 1760..1800, SIN techo sobre la zona de trabajo)
    const topRail = cajaRedondeada(wallT + 14, lenY, 42, 6, 2);
    topRail.translate(cx + sx * 3, midY, roofZ - 20);
    col.add(mats.shellCharcoal, topRail);

    // Gran ventana lateral de servicio oscura
    const sideWinFrame = cajaRedondeada(14, 580, 680, 12, 2);
    sideWinFrame.translate(xIn + sx * (wallT + 3), -40, 1180);
    col.add(mats.shellCharcoal, sideWinFrame);
    const sideWinPane = cajaRedondeada(6, 520, 620, 6, 1);
    sideWinPane.translate(xIn + sx * (wallT + 9), -40, 1180);
    col.add(mats.darkMetal, sideWinPane);

    // Rejilla de ventilación lateral trasera
    addRejillaVentilacion(col, mats, {
      x: xIn + sx * (wallT + 5),
      y: 620,
      z: 1180,
      width: 320,
      height: 440,
      count: 8,
      axis: "x",
      depth: 8,
    });

    // Barra LED de iluminación interior en la parte alta (adelantada para librar changer)
    const ledHousing = cajaRedondeada(20, 560, 22, 4, 1);
    ledHousing.translate(xIn - sx * 12, -160, 1715);
    col.add(mats.shellCharcoal, ledHousing);
    const ledBar = cajaRedondeada(10, 520, 12, 2, 1);
    ledBar.translate(xIn - sx * 22, -160, 1710);
    col.add(mats.ledStrip, ledBar);

    // Pared interior clara inclinada que baja al canal de viruta (punto 9)
    const linerProf = new THREE.Shape();
    linerProf.moveTo(0, 0);
    linerProf.lineTo(130, 0);
    linerProf.lineTo(0, 260);
    linerProf.closePath();
    const linerGeo = extruirY(linerProf, lenY - 80, 2, 1, 4);
    if (sx > 0) linerGeo.rotateZ(Math.PI);
    linerGeo.translate(xIn - sx * 2, midY, 505);
    col.add(mats.shellLight, linerGeo);
  }

  // --- 2.2 Pared trasera con dos mitades flanqueando la columna oscura (punto 10) ---
  // Izquierda (x: -1125..-265), Derecha (x: 265..1125) para que la columna oscura sobresalga!
  for (const [x0, x1] of [[-1125, -265], [265, 1125]]) {
    const w = x1 - x0;
    const cx = (x0 + x1) * 0.5;
    const backLow = cajaRedondeada(w, wallT, 480, 8, 2);
    backLow.translate(cx, yBack, 280);
    col.add(mats.shellCharcoal, backLow);
    const backUp = cajaRedondeada(w, wallT, roofZ - 540, 8, 2);
    backUp.translate(cx, yBack, 520 + (roofZ - 540) * 0.5);
    col.add(mats.shellLight, backUp);
    const backTop = cajaRedondeada(w + 8, wallT + 14, 42, 6, 2);
    backTop.translate(cx, yBack, roofZ - 20);
    col.add(mats.shellCharcoal, backTop);
  }
  // Dintel superior trasero fino que une las dos mitades por detrás de la columna
  const backHeader = cajaRedondeada(540, wallT, 60, 6, 1);
  backHeader.translate(0, yBack + 70, roofZ - 32);
  col.add(mats.shellCharcoal, backHeader);

  // --- 2.3 Armario eléctrico CLARO a la derecha en la trasera (punto 10) ---
  // Ocupa x ∈ [290, 1020], y ∈ [1005, 1185], z ∈ [480, 1740]
  const elecCab = cajaRedondeada(730, 178, 1260, 12, 2);
  elecCab.translate(655, 1094, 1110);
  col.add(mats.shellLight, elecCab);
  const elecTrim = cajaRedondeada(742, 16, 1270, 6, 1);
  elecTrim.translate(655, 1012, 1110);
  col.add(mats.shellCharcoal, elecTrim);

  // Dos hojas del armario eléctrico con cierre y rejillas
  for (const dx of [-175, 175]) {
    const seam = cajaRedondeada(6, 6, 1180, 1, 1);
    seam.translate(655 + (dx < 0 ? 0 : 0), 1185, 1110);
    if (dx < 0) col.add(mats.darkMetal, seam);
    const latch = cajaRedondeada(18, 16, 108, 3, 1);
    latch.translate(655 + (dx < 0 ? -42 : 42), 1190, 1130);
    col.add(mats.darkMetal, latch);
    addRejillaVentilacion(col, mats, {
      x: 655 + dx,
      y: 1186,
      z: 710,
      width: 240,
      height: 220,
      count: 6,
      axis: "y",
      depth: 6,
    });
  }
  // Interruptor seccionador rojo en el armario eléctrico
  const discPlate = cajaRedondeada(66, 10, 66, 5, 1);
  discPlate.translate(930, 1187, 1460);
  col.add(mats.groundSteel, discPlate);
  const discHandle = cajaRedondeada(16, 16, 54, 3, 1);
  discHandle.translate(930, 1194, 1460);
  col.add(mats.redStripe, discHandle);

  // --- 2.4 Depósito bajo de refrigerante en la trasera (punto 10) ---
  const tank = cajaRedondeada(1220, 210, 390, 14, 2);
  tank.translate(-40, 1105, 225); // x: -650..570, y: 1000..1210, z: 30..420
  col.add(mats.shellCharcoal, tank);
  const tankLid = cajaRedondeada(1240, 224, 26, 6, 1);
  tankLid.translate(-40, 1105, 424);
  col.add(mats.darkMetal, tankLid);
  // Bomba de refrigerante vertical sobre el depósito (lado izquierdo)
  const pump = cilindro(54, 58, 170, "z", 18);
  pump.translate(-520, 1105, 515);
  col.add(mats.darkMetal, pump);

  // --- 2.5 Salida de viruta rectangular oscura inclinada a la izquierda (punto 7) ---
  // Sale del zócalo y sube inclinada ~700 mm hacia fuera con boca hacia abajo (fotos 01 y 03).
  // Límite estricto de enclosure: x >= -1300!
  const chuteTube = cajaRedondeada(88, 134, 680, 8, 2);
  chuteTube.rotateY(-0.34);
  chuteTube.translate(-1142, -370, 480);
  col.add(mats.shellCharcoal, chuteTube);

  // Boca rectangular superior mirando hacia abajo (x ∈ [-1291, -1197], dentro de -1300!)
  const chuteHood = cajaRedondeada(94, 152, 164, 8, 2);
  chuteHood.translate(-1244, -370, 795);
  col.add(mats.shellCharcoal, chuteHood);
  const chuteLip = cajaRedondeada(80, 130, 24, 4, 1);
  chuteLip.translate(-1252, -370, 706);
  col.add(mats.darkMetal, chuteLip);

  return col.buildGroup("enclosure", [0, 0, 0]);
}

// ============================================================================
// 3. FRONT (ancho 2250 x alto 1800; alas claras POR DELANTE de las puertas con
//           bolsillo hueco para que entren al abrirse 480 mm; zócalo en dos tramos
//           con chaflanes y faldón; panel NGC en ala derecha; estante/bandeja en izquierda)
// Límites: z ∈ [0, 1950], x ∈ [-1250, 1250], y ∈ [-1250, -560]
// ============================================================================
function buildFront(mats) {
  const col = crearColector();

  // --- 3.1 Zócalo gris oscuro en dos tramos con borde inferior metido y esquinas en chaflán (punto 6) ---
  // Tramo inferior retraído (z = 0..115)
  const kickProf = new THREE.Shape();
  kickProf.moveTo(-1040, -790);
  kickProf.lineTo(1040, -790);
  kickProf.lineTo(1090, -740);
  kickProf.lineTo(1090, -570);
  kickProf.lineTo(-1090, -570);
  kickProf.lineTo(-1090, -740);
  kickProf.closePath();
  const kickGeo = extruirZ(kickProf, 112, 4, 1, 4);
  kickGeo.translate(0, 0, 2);
  col.add(mats.darkMetal, kickGeo);

  // Tramo superior del zócalo (z = 115..520) con esquinas en chaflán
  const plinthProf = new THREE.Shape();
  plinthProf.moveTo(-1085, -920);
  plinthProf.lineTo(1085, -920);
  plinthProf.lineTo(1125, -880);
  plinthProf.lineTo(1125, -568);
  plinthProf.lineTo(-1125, -568);
  plinthProf.lineTo(-1125, -880);
  plinthProf.closePath();
  const plinthGeo = extruirZ(plinthProf, 404, 8, 2, 6);
  plinthGeo.translate(0, 0, 114);
  col.add(mats.shellCharcoal, plinthGeo);

  // Dos registros empotrados sutiles en el zócalo (como en foto 01)
  for (const rx of [-580, 580]) {
    const hatch = cajaRedondeada(260, 8, 120, 4, 1);
    hatch.translate(rx, -921, 250);
    col.add(mats.darkMetal, hatch);
  }

  // Faldón que sobresale delante de las puertas (z = 518..762, x ∈ [-520, 520])
  const doorApron = cajaRedondeada(1040, 180, 244, 10, 2);
  doorApron.translate(0, -836, 640); // y ∈ [-926, -746]
  col.add(mats.shellCharcoal, doorApron);
  // Vierteaguas de acero inoxidable bajo el marco de puertas (debajo de door en z=780)
  const sill = cajaRedondeada(1036, 196, 20, 3, 1);
  sill.translate(0, -838, 762);
  col.add(mats.groundSteel, sill);

  // --- 3.2 Pared trasera del marco de puertas (y ∈ [-732, -568], DETRÁS de los bolsillos) ---
  // Hueco exacto para la zona de trabajo: x ∈ [-500, 500], z ∈ [776, 1752]
  const bayShape = rectRedondeado(2250, 1280, 16);
  bayShape.holes.push(huecoRectRedondeado(0, 104, 1000, 976, 16));
  const bayGeo = extruirY(bayShape, 164, 4, 2, 8);
  bayGeo.translate(0, -650, 1160); // z ∈ [520, 1800], y ∈ [-732, -568]
  col.add(mats.shellCharcoal, bayGeo);

  // Rieles correderos integrados al frontal detrás de las puertas (y = -736)
  const upperTrack = cajaRedondeada(2020, 14, 24, 3, 1);
  upperTrack.translate(0, -736, 1762);
  col.add(mats.darkMetal, upperTrack);
  const lowerTrack = cajaRedondeada(2020, 14, 20, 3, 1);
  lowerTrack.translate(0, -736, 766);
  col.add(mats.darkMetal, lowerTrack);

  // --- 3.3 Alas laterales claras POR DELANTE de las puertas (punto 2) ---
  // Ala izquierda: x ∈ [-1125, -510]; ala derecha: x ∈ [510, 1125]; z ∈ [520, 1800]
  // Cara exterior en y = -936, cara interior trasera en y = -838 (bolsillo libre en y ∈ [-838, -732]!).
  for (const sx of [-1, 1]) {
    const wingW = 615;
    const wingCx = sx * 817.5;

    // Panel principal claro frontal del ala (y ∈ [-936, -838], espesor 98 mm)
    const wingFront = cajaRedondeada(wingW, 98, 1244, 14, 2);
    wingFront.translate(wingCx, -887, 1178); // z ∈ [556, 1800]
    col.add(mats.shellLight, wingFront);

    // Borde inferior oscuro del ala (z = 520..560)
    const wingBot = cajaRedondeada(wingW, 102, 42, 6, 1);
    wingBot.translate(wingCx, -887, 540);
    col.add(mats.shellCharcoal, wingBot);

    // Cierre lateral exterior (|x| ∈ [1024, 1125]) que sella el bolsillo por fuera sin tocar puertas abiertas (|x| <= 992)
    const sideCap = cajaRedondeada(101, 200, 1280, 10, 2);
    sideCap.translate(sx * 1074.5, -752, 1160);
    col.add(mats.shellLight, sideCap);

    // Tapa superior del bolsillo (z = 1766..1800) uniendo ala y marco trasero
    const topCap = cajaRedondeada(wingW, 360, 34, 6, 1);
    topCap.translate(wingCx, -756, 1783);
    col.add(mats.shellCharcoal, topCap);

    // Tapa inferior del bolsillo (z = 520..766) bajo el recorrido de la puerta
    const botCap = cajaRedondeada(wingW, 240, 246, 8, 1);
    botCap.translate(wingCx, -772, 643);
    col.add(mats.shellCharcoal, botCap);

    // Pequeños topes rojos superiores planos en las esquinas del marco de puertas (como en foto 01)
    const bumper = cajaRedondeada(42, 30, 32, 4, 1);
    bumper.translate(sx * 518, -862, 1806);
    col.add(mats.redStripe, bumper);
  }

  // --- 3.4 Ala izquierda: estante estrecho arriba, bandeja inclinada y manguera rizada (punto 4) ---
  addEstanteIzquierdo(col, mats, {
    x: -815,
    frontY: -936,
  });

  // --- 3.5 Panel de mandos NGC pegado a la cara del ala derecha (punto 3) ---
  addPanelControlNGC(col, mats, {
    centerX: 785,
    frontY: -936,
    centerZ: 1390,
  });

  return col.buildGroup("front", [0, 0, 0]);
}

// ============================================================================
// 4. DOOR_L y DOOR_R (puertas correderas de z=780 a 1750, entran por detrás de
//                     las alas al abrirse 480 mm)
// Límites: door_l x∈[-520,0], door_r x∈[0,520], y∈[-830,-740].
// ============================================================================
function buildDoor(mats, side) {
  const name = side < 0 ? "door_l" : "door_r";
  const col = crearColector();
  const w = 496;
  const h = 964;         // z ∈ [783, 1747] (punto 1)
  const cx = side * 260; // door_l: [-508, -12], door_r: [12, 508]
  const cz = 1265;
  const yMid = -779;     // y ∈ [-799, -759], tirador llega a -825 dentro de -830

  // Marco gris carbón con ventana grande transparente
  const frameShape = rectRedondeado(w, h, 14);
  frameShape.holes.push(huecoRectRedondeado(0, 16, w - 88, h - 148, 16));
  const frameGeo = extruirY(frameShape, 40, 4, 2, 10);
  frameGeo.translate(cx, yMid, cz);
  col.add(mats.shellCharcoal, frameGeo);

  // Junta oscura alrededor del cristal
  const bezelShape = rectRedondeado(w - 68, h - 128, 16);
  bezelShape.holes.push(huecoRectRedondeado(0, 0, w - 92, h - 152, 14));
  const bezelGeo = extruirY(bezelShape, 46, 2, 1, 8);
  bezelGeo.translate(cx, yMid, cz + 16);
  col.add(mats.darkMetal, bezelGeo);

  // Cristal transparente grande
  const glass = new THREE.BoxGeometry(w - 90, 10, h - 150);
  glass.translate(cx, yMid, cz + 16);
  col.add(mats.windowGlass, glass);

  // Tirador tubular cromado (sale hasta y = -824, dentro del límite -830!)
  const hx = side * 46;
  const handlePts = [
    [hx, yMid - 18, 1030],
    [hx, yMid - 30, 1066],
    [hx, yMid - 30, 1440],
    [hx, yMid - 18, 1476],
  ];
  col.add(mats.groundSteel, tuboCurvo(handlePts, 9.5, 18, 12));
  for (const hz of [1030, 1476]) {
    const flange = cilindro(15, 15, 6, "y", 14);
    flange.translate(hx, yMid - 21, hz);
    col.add(mats.darkMetal, flange);
  }

  // Patines de rodadura en rieles (y <= -744)
  for (const dx of [-170, 170]) {
    const rTop = cajaRedondeada(46, 20, 20, 3, 1);
    rTop.translate(cx + dx, -756, 1748);
    col.add(mats.darkMetal, rTop);
    const rBot = cajaRedondeada(46, 20, 18, 3, 1);
    rBot.translate(cx + dx, -756, 784);
    col.add(mats.darkMetal, rBot);
  }

  return col.buildGroup(name, [0, 0, 0]);
}

// ============================================================================
// 5. SADDLE (carro Y sobre las guías z=690, soporta guías X y mesa)
// Límites: z ∈ [690, 800]
// ============================================================================
function buildSaddle(mats) {
  const col = crearColector();

  for (const sx of [-1, 1]) {
    for (const sy of [-125, 125]) {
      addPatinLineal(col, mats, {
        axis: "y",
        topDir: "+z",
        cx: sx * D.yRailX,
        cy: sy,
        cz: 691,
        length: 92,
        width: 68,
        height: 29,
      });
    }
  }

  const body = cajaRedondeada(920, 360, 50, 10, 2);
  body.translate(0, 0, 745);
  col.add(mats.castIron, body);

  for (const sy of [-178, 178]) {
    const skirt = cajaRedondeada(900, 16, 36, 4, 1);
    skirt.translate(0, sy, 742);
    col.add(mats.castIronDark, skirt);
  }

  const xRailProf = new THREE.Shape();
  const rw = 15, rh = 26;
  xRailProf.moveTo(-rw, 0);
  xRailProf.lineTo(rw, 0);
  xRailProf.lineTo(rw, rh * 0.42);
  xRailProf.lineTo(rw - 3, rh * 0.56);
  xRailProf.lineTo(rw - 3, rh * 0.72);
  xRailProf.lineTo(rw, rh * 0.84);
  xRailProf.lineTo(rw - 1.5, rh);
  xRailProf.lineTo(-rw + 1.5, rh);
  xRailProf.lineTo(-rw, rh * 0.84);
  xRailProf.lineTo(-rw + 3, rh * 0.72);
  xRailProf.lineTo(-rw + 3, rh * 0.56);
  xRailProf.lineTo(-rw, rh * 0.42);
  xRailProf.closePath();
  for (const sy of [-120, 120]) {
    const railGeo = extruirX(xRailProf, 860, 0.3, 1, 4);
    railGeo.translate(0, sy, 770);
    col.add(mats.groundSteel, railGeo);
  }

  addHusilloBolasEje(col, mats, {
    axis: "x",
    start: -420,
    end: 420,
    cy: 0,
    cz: 780,
    rCore: 13,
    rCrest: 16,
    pitch: 12,
  });

  // Tapas protectoras de acero inoxidable sobre el husillo X (estrictamente z <= 798 < 800, libran table)
  for (let i = 0; i < 4; i++) {
    const lx = -320 + i * 213;
    const cov = cajaRedondeada(208, 172, 4.5, 0.8, 1);
    cov.translate(lx, 0, 795.2);
    col.add(mats.groundSteel, cov);
    if (i < 3) {
      const wip = cajaRedondeada(4.5, 174, 5.2, 0.5, 1);
      wip.translate(lx + 105, 0, 795.8);
      col.add(mats.darkMetal, wip);
    }
  }

  return col.buildGroup("saddle", [0, 0, 0]);
}

// ============================================================================
// 6. TABLE (mesa 914 x 356, cima en z = 0, ranuras en T a lo largo de X)
// ============================================================================
function buildTable(mats) {
  const col = crearColector();
  const halfY = 177.5;
  const zTop = -0.4;
  const zBot = -D.zTableThick;
  const throatW = 16, throatH = 11, cavityW = 28, cavityH = 12;
  const slotYs = [-125, 0, 125];
  const ts = new THREE.Shape();
  ts.moveTo(-halfY, zBot);
  ts.lineTo(halfY, zBot);
  ts.lineTo(halfY, zTop - 2);
  ts.lineTo(halfY - 2, zTop);
  for (let i = slotYs.length - 1; i >= 0; i--) {
    const sy = slotYs[i];
    ts.lineTo(sy + throatW / 2, zTop);
    ts.lineTo(sy + throatW / 2, zTop - throatH);
    ts.lineTo(sy + cavityW / 2, zTop - throatH);
    ts.lineTo(sy + cavityW / 2, zTop - throatH - cavityH);
    ts.lineTo(sy - cavityW / 2, zTop - throatH - cavityH);
    ts.lineTo(sy - cavityW / 2, zTop - throatH);
    ts.lineTo(sy - throatW / 2, zTop - throatH);
    ts.lineTo(sy - throatW / 2, zTop);
  }
  ts.lineTo(-halfY + 2, zTop);
  ts.lineTo(-halfY, zTop - 2);
  ts.closePath();
  const tableGeo = extruirX(ts, 912, 0.4, 1, 4);
  col.add(mats.groundSteel, tableGeo);

  for (const sy of slotYs) {
    const darkFloor = cajaRedondeada(910, cavityW - 1.5, 2.0, 0.2, 1);
    darkFloor.translate(0, sy, zTop - throatH - cavityH + 1.0);
    col.add(mats.castIronDark, darkFloor);
  }

  for (const sx of [-1, 1]) {
    // Canaleta de drenaje de taladrina en los extremos de la mesa (estrictamente z <= -0.5)
    const drain = cajaRedondeada(18, 316, 4.0, 0.8, 1);
    drain.translate(sx * 442, 0, -2.6);
    col.add(mats.darkMetal, drain);
    for (const sy of [-125, 0, 125]) {
      addTornilloHueco(col, mats, sx * 454.2, sy, -38, "x", 5.0, 2.0, sx);
    }
  }

  for (const sy of [-120, 120]) {
    for (const sx of [-240, 240]) {
      const blk = cajaRedondeada(92, 54, 26, 3, 1);
      blk.translate(sx, sy, -85.5);
      col.add(mats.darkMetal, blk);
      const seal = cajaRedondeada(96, 56, 6, 1, 1);
      seal.translate(sx, sy, -95.5);
      col.add(mats.castIronDark, seal);
    }
  }

  return col.buildGroup("table", [0, 0, D.zTableTop]);
}

// ============================================================================
// 7. VISE (mordaza de precisión sobre la mesa)
// ============================================================================
function buildVise(mats) {
  const col = crearColector();
  const zBot = -74.6;

  const body = cajaRedondeada(D.viseHalfW * 2, D.viseHalfL * 2 - 4, 48, 4, 2);
  body.translate(0, 0, zBot + 24);
  col.add(mats.castIron, body);

  // Vaciados laterales oscuros en la fundición del cuerpo de mordaza tipo Kurt + placa frontal mecanizada
  for (const sx of [-1, 1]) {
    const pocket = cajaRedondeada(5, 132, 24, 3, 1);
    pocket.translate(sx * (D.viseHalfW - 1.5), 0, zBot + 24);
    col.add(mats.darkMetal, pocket);
  }
  const frontFace = cajaRedondeada(146, 6, 42, 2, 1);
  frontFace.translate(0, -D.viseHalfL + 2, zBot + 24);
  col.add(mats.groundSteel, frontFace);
  for (const sx of [-58, 58]) {
    addTornilloHueco(col, mats, sx, -D.viseHalfL - 1, zBot + 24, "y", 4.2, 2.0, -1);
  }

  for (const sx of [-1, 1]) {
    for (const sy of [-88, 88]) {
      const ear = cajaRedondeada(26, 36, 16, 2, 1);
      ear.translate(sx * 86, sy, zBot + 8);
      col.add(mats.castIronDark, ear);
      addBridaMordaza(col, mats, sx * 86, sy, zBot);
    }
  }

  for (const sx of [-1, 1]) {
    const railW = D.viseHalfW - 18;
    const deck = cajaRedondeada(railW, D.viseHalfL * 2 - 6, 26.8, 1.5, 2);
    deck.translate(sx * (18 + railW / 2), 0, -13.7);
    col.add(mats.groundSteel, deck);
  }

  const chFloor = cajaRedondeada(34, D.viseHalfL * 2 - 14, 10, 1, 1);
  chFloor.translate(0, 0, -34);
  col.add(mats.castIronDark, chFloor);
  addHusilloBolasEje(col, mats, {
    axis: "y",
    start: -D.viseHalfL + 14,
    end: D.viseHalfL - 14,
    cx: 0,
    cz: -19,
    rCore: 8,
    rCrest: 10.5,
    pitch: 8,
  });

  const collar = cilindro(15, 15, 8, "y", 24);
  collar.translate(0, -D.viseHalfL + 2, -19);
  col.add(mats.groundSteel, collar);
  const thrustRing = cilindro(16.2, 16.2, 3.0, "y", 24);
  thrustRing.translate(0, -D.viseHalfL - 3.0, -19);
  col.add(mats.brassNozzle, thrustRing);
  const hex = cilindro(10.5, 10.5, 13, "y", 6);
  hex.translate(0, -D.viseHalfL - 9.0, -19);
  col.add(mats.darkMetal, hex);

  return col.buildGroup("vise", [0, 0, D.zViseTop]);
}

// ============================================================================
// 8. JAW (UNA mordaza móvil, agarre en y = 0, cuerpo hacia +Y, z <= 18)
// ============================================================================
function buildJaw(mats) {
  const col = crearColector();

  const prof = new THREE.Shape();
  prof.moveTo(0.2, 0.2);
  prof.lineTo(54, 0.2);
  prof.lineTo(54, 11.2);
  prof.lineTo(35, 12.2);
  prof.lineTo(30, 17.5);
  prof.lineTo(0.8, 17.5);
  prof.lineTo(0.2, 16.8);
  prof.closePath();

  const geo = extruirX(prof, 148, 0.3, 1, 4);
  geo.computeBoundingBox();
  geo.translate(0, -geo.boundingBox.min.y, 0.05 - geo.boundingBox.min.z);
  col.add(mats.jawSteel, geo);

  const face = cajaRedondeada(144, 4.5, 16.6, 0.4, 1);
  face.translate(0, 2.25, 8.9);
  col.add(mats.groundSteel, face);

  for (const gz of [4.8, 9.0, 13.2]) {
    const grv = cajaRedondeada(142, 0.6, 1.3, 0.1, 1);
    grv.translate(0, 0.35, gz);
    col.add(mats.darkMetal, grv);
  }

  for (const sx of [-42, 42]) {
    const cb = cilindro(6.4, 6.4, 0.5, "z", 14);
    cb.translate(sx, 16, 17.25);
    col.add(mats.groundSteel, cb);
    const hd = cilindro(4.4, 4.4, 0.5, "z", 12);
    hd.translate(sx, 16, 17.42);
    col.add(mats.darkMetal, hd);
  }

  const tenon = cajaRedondeada(26, 36, 14, 0.8, 1);
  tenon.translate(0, 24, -7.2);
  col.add(mats.darkMetal, tenon);

  return col.buildGroup("jaw", [0, 0, D.zViseTop]);
}

// ============================================================================
// 9. HEAD (nariz delgada r <= 53 bajo z = 105 + 4 boquillas exactas +
//          TORRE ALTA LISA GRIS OSCURO de ~376 mm que nace en z=150 y sube
//          más de un metro arriba hasta z=1136; fuera la caja con rejilla y
//          el motor cilíndrico visto!)
// Nodo en [0, 0, 1510]. Límites: z ∈ [0, 1150], x ∈ [-190, 190], y >= -230
// ============================================================================
function buildHead(mats) {
  const col = crearColector();

  // --- 9.1 Nariz del husillo multi-escalón con ranuras laberínticas (r <= 53 mm para TODO z <= 106!) ---
  const spindleNose = revolucionZ([
    [22.8, 0.6],
    [43.5, 0.6],
    [47.5, 2.8],
    [51.2, 7.5],
    [51.2, 24.0],
    [49.2, 25.5],
    [49.2, 29.0],
    [51.5, 30.5],
    [51.5, 44.0],
    [47.8, 47.0],
    [47.8, 56.0],
    [52.4, 59.5],
    [52.4, 92.0],
    [50.0, 94.0],
    [50.0, 104.0],
    [84.0, 113.0],
    [84.0, 158.0],
    [0.0, 158.0],
    [0.0, 0.6],
  ], 40);
  col.add(mats.groundSteel, spindleNose);

  // Chavetas de arrastre (drive dogs) atornilladas en la cara inferior de la nariz (r <= 44, z ∈ [1.0, 10.0])
  for (const sx of [-1, 1]) {
    const dog = cajaRedondeada(8.5, 13.0, 8.2, 0.8, 1);
    dog.translate(sx * 33.5, 0, 5.1);
    col.add(mats.darkMetal, dog);
  }

  // Collarín laberíntico oscuro y 8 tornillos Allen con hueco hexagonal real en la brida del cartucho
  const noseCollar = cilindro(53.2, 53.2, 7.5, "z", 32);
  noseCollar.translate(0, 0, 99);
  col.add(mats.darkMetal, noseCollar);
  for (let i = 0; i < 8; i++) {
    const a = (i * Math.PI * 2) / 8 + Math.PI / 8;
    addTornilloHueco(col, mats, Math.cos(a) * 69, Math.sin(a) * 69, 113.0, "z", 4.2, 4.5, -1);
  }

  // --- 9.2 Anillo distribuidor de refrigerante por ENCIMA de z = 105 ---
  const coolantRing = revolucionZ([
    [76.0, 114.0],
    [98.0, 114.0],
    [102.5, 118.5],
    [102.5, 141.5],
    [98.0, 146.0],
    [76.0, 146.0],
  ], 36);
  col.add(mats.shellCharcoal, coolantRing);

  // 4 boquillas articuladas tipo Loc-Line perfiladas con válvulas de paso y manetas naranjas
  for (const [bx, by, bz] of D.boquillas) {
    const ang = Math.atan2(by, bx);
    addBoquillaRefrigeranteExacta(col, mats, {
      base: [Math.cos(ang) * 88, Math.sin(ang) * 88, 114],
      tip: [bx, by, bz],
      aim: [0, 0, -120],
      rBase: 6.4,
      rTip: 3.5,
      segCount: 12,
    });
  }

  // Bloque lateral de boquilla programable P-COOL (cuerpo mecanizado + motor paso a paso + tambor + tubo inox + punta naranja)
  const pcoolBody = cajaRedondeada(46, 58, 78, 5, 2);
  pcoolBody.translate(148, -32, 185);
  col.add(mats.darkMetal, pcoolBody);
  const pcoolFace = cajaRedondeada(34, 4, 62, 2, 1);
  pcoolFace.translate(148, -62, 185);
  col.add(mats.groundSteel, pcoolFace);
  const pcoolMotor = cilindro(19, 19, 42, "x", 18);
  pcoolMotor.translate(165, -32, 200);
  col.add(mats.shellCharcoal, pcoolMotor);
  const pcoolCap = cilindro(18, 18, 8, "x", 16);
  pcoolCap.translate(185, -32, 200);
  col.add(mats.darkMetal, pcoolCap);
  const pcoolPivot = cilindro(12.5, 12.5, 24, "x", 16);
  pcoolPivot.translate(131, -32, 152);
  col.add(mats.groundSteel, pcoolPivot);
  const pcoolTube = tuboCurvo(
    [
      [131, -32, 150],
      [125, -30, 128],
      [112, -26, 113],
    ],
    4.2,
    14,
    8
  );
  col.add(mats.groundSteel, pcoolTube);
  const pcoolTip = cilindro(4.8, 3.0, 9.0, "z", 10);
  pcoolTip.rotateY(0.55);
  pcoolTip.translate(109, -25, 110);
  col.add(mats.brassNozzle, pcoolTip);

  // --- 9.3 Torre alta gris oscuro del cabezal con panel gaps reales y tornillería Allen ---
  const headSkirt = cajaRedondeada(348, 456, 74, 10, 2);
  headSkirt.translate(0, 42, 185);
  col.add(mats.castIron, headSkirt);
  // Junta/holgura oscura de 4 mm entre faldón de fundición y carenado superior (panel gap real)
  const skirtGap = cajaRedondeada(342, 450, 8, 2, 1);
  skirtGap.translate(0, 42, 224);
  col.add(mats.darkMetal, skirtGap);

  const towerH = 908; // z ∈ [228, 1136]
  const towerShape = new THREE.Shape();
  towerShape.moveTo(-154, -202);
  towerShape.lineTo(154, -202);
  towerShape.lineTo(178, -178);
  towerShape.lineTo(178, 282);
  towerShape.lineTo(-178, 282);
  towerShape.lineTo(-178, -178);
  towerShape.closePath();
  const towerGeo = extruirZ(towerShape, towerH, 6, 2, 6);
  towerGeo.translate(0, 0, 228);
  col.add(mats.shellCharcoal, towerGeo);

  // Placa de inspección inferior delantera con marco biselado y 6 tornillos Allen reales
  const frontBezel = cajaRedondeada(280, 5, 182, 6, 1);
  frontBezel.translate(0, -204.5, 360);
  col.add(mats.castIron, frontBezel);
  const frontHatch = cajaRedondeada(268, 8, 170, 5, 2);
  frontHatch.translate(0, -208, 360);
  col.add(mats.darkMetal, frontHatch);
  for (const sx of [-114, 0, 114]) {
    for (const sz of [292, 428]) {
      addTornilloHueco(col, mats, sx, -212, sz, "y", 4.0, 2.5, -1);
    }
  }
  // Rebaje horizontal de chapa entre zona del husillo y carenado superior
  const seamBar = cajaRedondeada(366, 488, 7, 1.5, 1);
  seamBar.translate(0, 40, 510);
  col.add(mats.darkMetal, seamBar);

  // Franja roja fina y discreta arriba en el frente de la torre
  const topStripe = cajaRedondeada(260, 6, 12, 1, 1);
  topStripe.translate(0, -211, 1018);
  col.add(mats.redStripe, topStripe);

  // Puente trasero hacia los patines Z en la columna
  const rearBridge = cajaRedondeada(346, 118, 520, 14, 2);
  rearBridge.translate(0, 326, 420);
  col.add(mats.shellCharcoal, rearBridge);

  // 4 patines lineales Z (apoyan en y = 394, librando way cover en y = 414)
  for (const sx of [-1, 1]) {
    for (const sz of [220, 560]) {
      addPatinLineal(col, mats, {
        axis: "z",
        topDir: "-y",
        cx: sx * 155,
        cy: 394,
        cz: sz,
        length: 92,
        width: 60,
        height: 24,
      });
    }
  }

  // Manguera azul flexible de alimentación con racor hexagonal + línea negra de aire de soplado
  const hoseNut = cilindro(12, 12, 12, "x", 6);
  hoseNut.translate(103, -10, 134);
  col.add(mats.groundSteel, hoseNut);
  const hosePts = [
    [104, -10, 134],
    [160, -18, 165],
    [176, 65, 265],
    [172, 195, 365],
  ];
  col.add(mats.coolantHose, tuboCurvo(hosePts, 8.2, 22, 8));
  const airNut = cilindro(9.5, 9.5, 10, "x", 6);
  airNut.translate(-101, -12, 134);
  col.add(mats.groundSteel, airNut);
  const airPts = [
    [-102, -12, 134],
    [-158, -12, 175],
    [-174, 72, 280],
    [-170, 200, 380],
  ];
  col.add(mats.darkMetal, tuboCurvo(airPts, 6.0, 20, 8));

  return col.buildGroup("head", [0, 0, D.zHeadRef]);
}

// ============================================================================
// 10. HOLDER (portaherramientas CAT40, z ∈ [-70, 96], r <= 32, <= 3.500 tris)
// ============================================================================
function buildHolder(mats) {
  const col = crearColector();
  addPortaherramientasCAT40(col, mats);
  return col.buildGroup("holder", [0, 0, D.zHeadRef]);
}

// ============================================================================
// 11. CHANGER (puente horizontal X fijo anclado a la columna y guías X)
// Límites NUEVOS en ficha.json: x ∈ [-1080, -197], z ∈ [1530, 1790]
// ============================================================================
function buildChanger(mats) {
  const col = crearColector();

  // Puente viga horizontal en X (x = -1045..-256, y = 210..360, z = 1605..1715)
  const beam = cajaRedondeada(789, 150, 110, 12, 2);
  beam.translate(-650.5, 285, 1660);
  col.add(mats.shellCharcoal, beam);

  // Placa trasera de anclaje a la columna (x ∈ [-314, -256], y = 355..416, z = 1545..1775)
  const colPlate = cajaRedondeada(60, 62, 230, 8, 2);
  colPlate.translate(-286, 384, 1660);
  col.add(mats.darkMetal, colPlate);

  // Cartela de refuerzo hacia la columna (z <= 1780)
  const gusset = cajaRedondeada(240, 48, 56, 8, 2);
  gusset.translate(-390, 326, 1742);
  col.add(mats.shellCharcoal, gusset);

  // Dos guías lineales horizontales de acero rectificado en la cara frontal (y = 196..210)
  for (const gz of [1625, 1695]) {
    const rail = cajaRedondeada(768, 14, 22, 2, 1);
    rail.translate(-650.5, 203, gz);
    col.add(mats.groundSteel, rail);
  }

  // Carenado/visera superior y faldón protector sobre las guías y actuador X (protege contra viruta, y >= 198)
  const railHoodTop = cajaRedondeada(782, 42, 12, 3, 1);
  railHoodTop.translate(-650.5, 214, 1720);
  col.add(mats.shellCharcoal, railHoodTop);
  const railHoodBot = cajaRedondeada(782, 34, 12, 3, 1);
  railHoodBot.translate(-650.5, 218, 1600);
  col.add(mats.shellCharcoal, railHoodBot);

  // Husillo / actuador de desplazamiento X entre las dos guías (y = 204) con funda protectora central
  addHusilloBolasEje(col, mats, {
    axis: "x",
    start: -1028,
    end: -275,
    cy: 206,
    cz: 1660,
    rCore: 10,
    rCrest: 13,
    pitch: 12,
  });
  const screwGuard = cajaRedondeada(756, 8, 28, 2, 1);
  screwGuard.translate(-650.5, 197, 1660);
  col.add(mats.darkMetal, screwGuard);

  // Tope izquierdo y motor de traslación del carro shuttle (dentro de x >= -1080 y z <= 1790)
  const leftCap = cajaRedondeada(30, 166, 134, 8, 2);
  leftCap.translate(-1050, 282, 1660);
  col.add(mats.darkMetal, leftCap);
  addServoMotor(col, mats, {
    axis: "x",
    dir: 1,
    cx: -1020,
    cy: 285,
    cz: 1745,
    radius: 32,
    length: 92,
    flangeSize: 74,
  });

  return col.buildGroup("changer", [0, 0, 0]);
}

// ============================================================================
// 12. SHUTTLE (carro que cuelga de changer y lleva el TAMBOR BLANCO del carrusel)
// Nodo en [-690, 0, 1395]. Límites: x ∈ [-350, 93], y ∈ [-350, 420], z ∈ [-45, 380]
// Tambor blanco (punto 8): radio ≈ 338, de z=-40 a z=125, tapa arriba, cerrado por
// izquierda, delante y detrás, ABIERTO solo hacia el husillo (nada con x > 93!).
// ============================================================================
function buildShuttle(mats) {
  const col = crearColector();

  // Placa trasera corredera sobre las guías X de changer (z local = 210..320 -> global 1605..1715)
  const backPlate = cajaRedondeada(164, 28, 134, 8, 2);
  backPlate.translate(0, 174, 265); // y = 160..188 (guías changer en 196)
  col.add(mats.darkMetal, backPlate);
  for (const sx of [-58, 58]) {
    const blk = cajaRedondeada(44, 16, 32, 3, 1);
    blk.translate(sx, 184, 300); // y = 176..192 (4 mm holgura ante guía en 196)
    col.add(mats.darkMetal, blk);
  }

  // Brazo en voladizo reforzado con nervios laterales (aspecto mecánico real)
  const boom = cajaRedondeada(148, 164, 68, 10, 2);
  boom.translate(0, 94, 250);
  col.add(mats.shellCharcoal, boom);
  for (const sx of [-62, 62]) {
    const rib = cajaRedondeada(14, 132, 92, 4, 1);
    rib.translate(sx, 96, 206);
    col.add(mats.darkMetal, rib);
  }

  // Caja reductora con brida atornillada y motor de indexación con aletas + caja de bornes (z <= 370)
  const gearbox = cilindro(68, 78, 86, "z", 28);
  gearbox.translate(0, 0, 182); // local z = 139..225
  col.add(mats.shellCharcoal, gearbox);
  const gearFlange = cilindro(92, 92, 10, "z", 24);
  gearFlange.translate(0, 0, 144);
  col.add(mats.darkMetal, gearFlange);
  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI * 2) / 6;
    const b = cilindro(4.2, 4.2, 6, "z", 6);
    b.translate(Math.cos(a) * 80, Math.sin(a) * 80, 151);
    col.add(mats.groundSteel, b);
  }
  const motor = cilindro(44, 46, 114, "z", 24);
  motor.translate(0, 0, 288); // local z = 231..345
  col.add(mats.darkMetal, motor);
  // Aletas de refrigeración y caja de bornes del motor de indexación
  for (let fz = 248; fz <= 324; fz += 19) {
    const fin = cilindro(50, 50, 5, "z", 20);
    fin.translate(0, 0, fz);
    col.add(mats.shellCharcoal, fin);
  }
  const jbox = cajaRedondeada(34, 42, 46, 4, 1);
  jbox.translate(-52, 0, 286);
  col.add(mats.shellCharcoal, jbox);

  // --- Tambor blanco de chapa fina realista (3.5 mm) con reborde inferior doblado y tornillería superior ---
  const rOut = 336;
  const rIn = 332.5;
  const aCut = Math.acos(88 / rOut);
  const aStart = aCut;
  const aEnd = Math.PI * 2 - aCut;
  const segs = 40;

  const drumShape = new THREE.Shape();
  for (let i = 0; i <= segs; i++) {
    const a = aStart + (aEnd - aStart) * (i / segs);
    const px = Math.cos(a) * rOut;
    const py = Math.sin(a) * rOut;
    if (i === 0) drumShape.moveTo(px, py);
    else drumShape.lineTo(px, py);
  }
  for (let i = segs; i >= 0; i--) {
    const a = aStart + (aEnd - aStart) * (i / segs);
    drumShape.lineTo(Math.cos(a) * rIn, Math.sin(a) * rIn);
  }
  drumShape.closePath();
  const drumGeo = extruirZ(drumShape, 165, 1.2, 1, 8);
  drumGeo.translate(0, 0, -40); // local z ∈ [-40, 125]
  col.add(mats.shellLight, drumGeo);

  // Reborde inferior oscuro (junta de goma / canto doblado de la capota, z ∈ [-43, -36])
  const lipShape = new THREE.Shape();
  for (let i = 0; i <= segs; i++) {
    const a = aStart + (aEnd - aStart) * (i / segs);
    const px = Math.cos(a) * (rOut + 2.5);
    const py = Math.sin(a) * (rOut + 2.5);
    if (i === 0) lipShape.moveTo(px, py);
    else lipShape.lineTo(px, py);
  }
  for (let i = segs; i >= 0; i--) {
    const a = aStart + (aEnd - aStart) * (i / segs);
    lipShape.lineTo(Math.cos(a) * (rIn - 2.0), Math.sin(a) * (rIn - 2.0));
  }
  lipShape.closePath();
  const lipGeo = extruirZ(lipShape, 6.5, 0.8, 1, 8);
  lipGeo.translate(0, 0, -42.5);
  col.add(mats.darkMetal, lipGeo);

  // Tapa superior del tambor (cierra por arriba; nada con x > 93) + 10 remaches/tornillos perimetrales
  const roofShape = new THREE.Shape();
  for (let i = 0; i <= segs; i++) {
    const a = aStart + (aEnd - aStart) * (i / segs);
    const px = Math.cos(a) * rOut;
    const py = Math.sin(a) * rOut;
    if (i === 0) roofShape.moveTo(px, py);
    else roofShape.lineTo(px, py);
  }
  roofShape.closePath();
  const roofGeo = extruirZ(roofShape, 10, 1.5, 1, 8);
  roofGeo.translate(0, 0, 125); // local z ∈ [125, 135]
  col.add(mats.shellLight, roofGeo);

  for (let i = 1; i <= 9; i++) {
    const a = aStart + (aEnd - aStart) * (i / 10);
    const rv = cilindro(3.8, 3.8, 3.0, "z", 8);
    rv.translate(Math.cos(a) * (rOut - 16), Math.sin(a) * (rOut - 16), 137.0);
    col.add(mats.darkMetal, rv);
  }

  // Escuadra / nervio superior oscuro de refuerzo en el borde abierto hacia el husillo + tapa encoder del motor
  const frontTrim = cajaRedondeada(8, 628, 11, 1.5, 1);
  frontTrim.translate(82, 0, 131);
  col.add(mats.shellCharcoal, frontTrim);
  const encCap = cilindro(38, 40, 22, "z", 20);
  encCap.translate(0, 0, 355);
  col.add(mats.shellCharcoal, encCap);
  const gland = cilindro(8, 8, 14, "x", 8);
  gland.translate(-74, 0, 286);
  col.add(mats.groundSteel, gland);

  return col.buildGroup("shuttle", [D.carouselParkedX, 0, D.carouselZ]);
}

// ============================================================================
// 13. CAROUSEL (disco horizontal paraguas de 20 herramientas sobre Z)
// Nodo en [-690, 0, 1395]. Límites: x,y ∈ [-322, 322], z ∈ [-110, 330]
// ============================================================================
function buildCarousel(mats) {
  const col = crearColector();
  addCarruselParaguas20(col, mats, { radius: D.carouselR, pockets: 20 });
  return col.buildGroup("carousel", [D.carouselParkedX, 0, D.carouselZ]);
}

// ============================================================================
// Ensamblaje y exportación a haas/modelo.glb
// ============================================================================
async function main() {
  const mats = crearMaterialesHaas();
  const scene = new THREE.Scene();
  scene.name = "HaasVF2";

  const nodes = [
    buildBase(mats),
    buildEnclosure(mats),
    buildFront(mats),
    buildDoor(mats, -1),
    buildDoor(mats, 1),
    buildSaddle(mats),
    buildTable(mats),
    buildVise(mats),
    buildJaw(mats),
    buildHead(mats),
    buildHolder(mats),
    buildChanger(mats),
    buildShuttle(mats),
    buildCarousel(mats),
  ];

  for (const n of nodes) {
    scene.add(n);
  }

  const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
  console.log(`Exportado ${OUT_GLB}: ${(bytes / 1024).toFixed(1)} kB`);

  for (const n of nodes) {
    let tris = 0;
    let meshes = 0;
    n.traverse((o) => {
      if (o.isMesh) {
        meshes++;
        tris += (o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count) / 3;
      }
    });
    console.log(`  ${n.name.padEnd(11)} ${meshes} mallas, ${Math.round(tris)} tris`);
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
