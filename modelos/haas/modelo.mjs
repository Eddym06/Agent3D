// haas/modelo.mjs
// Genera haas/modelo.glb: centro de mecanizado vertical (tipo Haas VF-2 moderna) para Agent3D.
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
  revolucionX,
  cilindro,
  cajaRedondeada,
  tuboCurvo,
  addTornilloAllen,
  addMesaRanurasT,
  addGuiaLinealHGR,
  addPatinLineal,
  addHusilloBolasEje,
  addServoMotor,
  addBridaMordaza,
  addRejillaVentilacion,
  addPortaherramientasCAT40,
  addFundaHerramienta,
  addBrazoDobleCambio,
  addBoquillaRefrigeranteExacta,
  addSinfinVirutas,
  addPanelControlBrazo,
} from "./piezas.mjs";

const __dir = dirname(fileURLToPath(import.meta.url));
const OUT_GLB = join(__dir, "modelo.glb");

// ============================================================================
// Cotas principales (mm, Z arriba, frente en -Y, suelo z = 0, eje husillo x=0,y=0)
// ============================================================================
const D = {
  // Guías Y (sobre base) y carro saddle
  yRailX: 280,
  zYRailBase: 660,
  yRailH: 28,           // cima guía Y = 688 (saddle arranca en 691 -> 3 mm holgura limpia)
  yRailStart: -410,
  yRailEnd: 380,

  // Mesa (914 x 356, cima en z = 900)
  zTableTop: 900,
  zTableThick: 72,      // mesa sólida z = 828..900; patines X por debajo z = 801..828

  // Mordaza sobre la mesa (apoyo pieza z = 975, base z = 900)
  zViseTop: 975,
  viseHalfW: 86,
  viseHalfL: 162,

  // Columna de fundición (cara delantera en y = 420, de z = 700 hacia arriba)
  colFrontY: 420,
  colBackY: 940,
  colHalfW: 255,
  colZBot: 690,
  colZTop: 2180,

  // Cabezal (nariz z = 1510, baja 508 mm hasta 1002)
  zHeadRef: 1510,
  boquillas: [
    [64, 64, 6],
    [-64, 64, 6],
    [64, -64, 6],
    [-64, -64, 6],
  ],

  // Cambiador de herramientas lateral (SMTC)
  armX: -280,
  armZ: 1490,
  carouselX: -560,
  carouselZ: 1860,
  carouselR: 246,
  pocketZ: 1600,
};

// ============================================================================
// 1. BASE (bancada, guías Y, columna con guías Z, bandeja de virutas, sinfín, patas)
// Límites: z >= 0, x ∈ [-950, 950], y ∈ [-760, 1150]
// ============================================================================
function buildBase(mats) {
  const col = crearColector();

  // --- 1.1 Patas niveladoras (apoyo exacto en z = 0) ---
  const feet = [
    [-760, -400], [0, -400], [760, -400],
    [-760, 320],  [0, 320],  [760, 320],
    [-220, 880],  [220, 880],
  ];
  for (const [fx, fy] of feet) {
    const pad = cilindro(46, 52, 18, "z", 18);
    pad.translate(fx, fy, 9);
    col.add(mats.rubber, pad);
    const nut = cilindro(26, 26, 12, "z", 6);
    nut.translate(fx, fy, 24);
    col.add(mats.darkMetal, nut);
    const stem = cilindro(18, 18, 18, "z", 12);
    stem.translate(fx, fy, 39);
    col.add(mats.groundSteel, stem);
  }

  // --- 1.2 Zócalo inferior de bancada y bandeja inclinada de virutas ---
  const plinth = cajaRedondeada(1640, 820, 72, 14, 2);
  plinth.translate(0, -40, 82);
  col.add(mats.castIronDark, plinth);

  // Cuerpo de fundición bajo la zona de mecanizado
  const bedMain = cajaRedondeada(1060, 860, 540, 16, 2);
  bedMain.translate(0, 10, 388);
  col.add(mats.castIron, bedMain);

  // Nervaduras laterales de la bancada (solo debajo de z = 656)
  for (const rx of [-530, 530]) {
    for (const ry of [-310, -100, 110, 320]) {
      const rib = cajaRedondeada(26, 42, 420, 4, 1);
      rib.translate(rx, ry, 390);
      col.add(mats.castIronDark, rib);
    }
  }

  // Bandeja de virutas inclinada a ambos lados (escurre hacia la canaleta delantera en y = -280)
  for (const sx of [-1, 1]) {
    const trayProf = new THREE.Shape();
    trayProf.moveTo(-490, 160);
    trayProf.lineTo(-220, 130);
    trayProf.lineTo(360, 310);
    trayProf.lineTo(360, 345);
    trayProf.lineTo(-220, 175);
    trayProf.lineTo(-490, 200);
    trayProf.closePath();
    const trayGeo = extruirX(trayProf, 310, 3, 1, 4);
    trayGeo.translate(sx * 680, 0, 0);
    col.add(mats.shellCharcoal, trayGeo);
  }

  // Canaleta del sinfín de virutas en la parte delantera inferior (y = -280, z = 115..275)
  const troughBot = cajaRedondeada(1660, 165, 22, 4, 1);
  troughBot.translate(0, -280, 126);
  col.add(mats.castIronDark, troughBot);
  const troughFront = cajaRedondeada(1660, 22, 160, 4, 1);
  troughFront.translate(0, -356, 200);
  col.add(mats.shellDark, troughFront);
  const troughBack = cajaRedondeada(1660, 22, 150, 4, 1);
  troughBack.translate(0, -204, 195);
  col.add(mats.shellDark, troughBack);

  // Sinfín helicoidal real + tubo de salida por el lado derecho (x hasta 944 <= 950)
  addSinfinVirutas(col, mats, {
    xStart: -760,
    xEnd: 880,
    y: -280,
    z: 196,
    rShaft: 16,
    rFlight: 54,
    pitch: 112,
  });

  // Boca / canaleta de salida de virutas a la derecha (x = 760..944)
  const chute = cajaRedondeada(190, 146, 136, 10, 2);
  chute.translate(850, -280, 202);
  col.add(mats.shellCharcoal, chute);
  const chuteLip = cajaRedondeada(28, 128, 18, 3, 1);
  chuteLip.translate(932, -280, 142);
  col.add(mats.shellDark, chuteLip);
  // Motor del sinfín en el extremo izquierdo
  addServoMotor(col, mats, {
    axis: "x",
    dir: -1,
    cx: -780,
    cy: -280,
    cz: 196,
    radius: 42,
    length: 110,
    flangeSize: 94,
  });

  // --- 1.3 Guías lineales Y sobre la bancada (cima en z = 688) ---
  for (const sx of [-1, 1]) {
    const pad = cajaRedondeada(64, 820, 10, 2, 1);
    pad.translate(sx * D.yRailX, -15, D.zYRailBase - 5);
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

    // Topes de carrera
    for (const ey of [D.yRailStart - 16, D.yRailEnd + 16]) {
      const stop = cajaRedondeada(46, 22, 34, 3, 1);
      stop.translate(sx * D.yRailX, ey, D.zYRailBase + 12);
      col.add(mats.rubber, stop);
    }
  }

  // Husillo de bolas central del eje Y y soportes
  addHusilloBolasEje(col, mats, {
    axis: "y",
    start: -410,
    end: 375,
    cx: 0,
    cz: 636,
    rCore: 16,
    rCrest: 20,
    pitch: 14,
  });
  for (const sy of [-426, 392]) {
    const blk = cajaRedondeada(68, 42, 68, 4, 2);
    blk.translate(0, sy, 636);
    col.add(mats.darkMetal, blk);
  }
  addServoMotor(col, mats, {
    axis: "y",
    dir: -1,
    cx: 0,
    cy: -446,
    cz: 636,
    radius: 42,
    length: 112,
    flangeSize: 96,
  });

  // --- 1.4 Columna de fundición trasera (cara delantera en y = 420, z = 690..2180) ---
  // Base de la columna (conecta con bancada en z = 48..700)
  const colFoot = cajaRedondeada(580, 520, 660, 18, 2);
  colFoot.translate(0, 680, 372);
  col.add(mats.castIronDark, colFoot);

  // Cuerpo vertical esculpido de la columna (cara delantera EXACTA en y = 420)
  const colBody = cajaRedondeada(510, 520, 1490, 22, 2);
  colBody.translate(0, 680, 1435); // y: 420..940, z: 690..2180
  col.add(mats.castIron, colBody);

  // Nervios laterales horizontales de rigidez de la columna
  for (let rz = 920; rz <= 1980; rz += 260) {
    const rib = cajaRedondeada(548, 360, 32, 6, 1);
    rib.translate(0, 680, rz);
    col.add(mats.castIronDark, rib);
  }

  // Guías lineales verticales Z sobre la cara delantera de la columna (y = 398..420)
  for (const sx of [-1, 1]) {
    addGuiaLinealHGR(col, mats, {
      axis: "z",
      topDir: "-y",
      start: 960,
      end: 2140,
      cx: sx * 155,
      cy: D.colFrontY,
      width: 34,
      height: 22,
      boltStep: 80,
    });
  }

  // Husillo de bolas vertical Z centrado en x = 0, y = 400
  addHusilloBolasEje(col, mats, {
    axis: "z",
    start: 1020,
    end: 2160,
    cx: 0,
    cy: 400,
    rCore: 16,
    rCrest: 20,
    pitch: 14,
  });

  // Soporte superior del husillo Z y servomotor Z en la cima de la columna
  const zTopBlk = cajaRedondeada(180, 160, 48, 8, 2);
  zTopBlk.translate(0, 490, 2195);
  col.add(mats.darkMetal, zTopBlk);
  addServoMotor(col, mats, {
    axis: "z",
    dir: 1,
    cx: 0,
    cy: 490,
    cz: 2218,
    radius: 52,
    length: 140,
    flangeSize: 112,
  });

  return col.buildGroup("base", [0, 0, 0]);
}

// ============================================================================
// 2. ENCLOSURE (laterales, trasera, armario eléctrico, luz interior; SIN techo)
// Límites: z ∈ [0, 2300], x ∈ [-1120, 1120], y ∈ [-800, 1150]
// Frente de enclosure se detiene en y = -552 para dejar 8 mm limpio ante front (y <= -560).
// ============================================================================
function buildEnclosure(mats) {
  const col = crearColector();
  const wallT = 48;
  const xIn = 875;
  const yFront = -552;
  const yBack = 980;
  const lenY = yBack - yFront;
  const midY = (yFront + yBack) / 2;

  // --- 2.1 Paredes laterales izquierda y derecha (sin techo sobre la zona de trabajo) ---
  for (const sx of [-1, 1]) {
    const cx = sx * (xIn + wallT / 2); // ±899 (outer ±923)

    // Faldón inferior gris oscuro carbón (z = 0..760)
    const lowWall = cajaRedondeada(wallT, lenY, 760, 8, 2);
    lowWall.translate(cx, midY, 380);
    col.add(mats.shellCharcoal, lowWall);

    // Chapa superior clara (z = 760..2220)
    const upWall = cajaRedondeada(wallT, lenY, 1460, 8, 2);
    upWall.translate(cx, midY, 1490);
    col.add(mats.shellLight, upWall);

    // Acento rojo oscuro horizontal a lo largo del lateral (misma línea estética que front)
    const stripe = cajaRedondeada(6, lenY - 40, 24, 2, 1);
    stripe.translate(sx * (xIn + wallT + 2), midY, 762);
    col.add(mats.redStripe, stripe);

    // Marco superior oscuro perimetral (corona) — NO cierra el techo
    const topRail = cajaRedondeada(wallT + 24, lenY, 64, 8, 2);
    topRail.translate(sx * (xIn + wallT / 2 + 4), midY, 2248);
    col.add(mats.shellCharcoal, topRail);

    // Ventana lateral de servicio embutida oscura (decorativa industrial en panel)
    const sideWinFrame = cajaRedondeada(14, 520, 620, 12, 2);
    sideWinFrame.translate(sx * (xIn + wallT + 4), -40, 1460);
    col.add(mats.shellCharcoal, sideWinFrame);
    const sideWinPane = cajaRedondeada(6, 460, 560, 6, 1);
    sideWinPane.translate(sx * (xIn + wallT + 10), -40, 1460);
    col.add(mats.shellDark, sideWinPane);

    // Rejilla de ventilación lateral trasera
    addRejillaVentilacion(col, mats, {
      x: sx * (xIn + wallT + 6),
      y: 620,
      z: 1460,
      width: 340,
      height: 520,
      count: 10,
      axis: "x",
      depth: 8,
    });

    // Barra LED de iluminación interior en la parte alta
    const ledHousing = cajaRedondeada(22, 680, 24, 4, 1);
    ledHousing.translate(sx * (xIn - 14), -120, 2060);
    col.add(mats.shellCharcoal, ledHousing);
    const ledBar = cajaRedondeada(10, 640, 14, 2, 1);
    ledBar.translate(sx * (xIn - 24), -120, 2054);
    col.add(mats.ledStrip, ledBar);
  }

  // --- 2.2 Pared trasera completa ---
  const backLow = cajaRedondeada((xIn + wallT) * 2, wallT, 760, 8, 2);
  backLow.translate(0, yBack, 380);
  col.add(mats.shellCharcoal, backLow);
  const backUp = cajaRedondeada((xIn + wallT) * 2, wallT, 1460, 8, 2);
  backUp.translate(0, yBack, 1490);
  col.add(mats.shellLight, backUp);
  const backTop = cajaRedondeada((xIn + wallT + 12) * 2, wallT + 20, 64, 8, 2);
  backTop.translate(0, yBack, 2248);
  col.add(mats.shellCharcoal, backTop);

  // Pequeña repisa trasera que refuerza las paredes (no tapa la zona de trabajo y <= 980)
  const rearLedge = cajaRedondeada((xIn + wallT) * 2, 180, 48, 6, 1);
  rearLedge.translate(0, yBack - 90, 2250);
  col.add(mats.shellCharcoal, rearLedge);

  // --- 2.3 Armario eléctrico trasero (y = 1004..1142 <= 1150) ---
  const elecCab = cajaRedondeada(1060, 126, 1820, 14, 2);
  elecCab.translate(0, 1060, 1120);
  col.add(mats.shellCharcoal, elecCab);

  // Dos puertas del armario eléctrico con manillas y rejillas
  for (const sx of [-1, 1]) {
    const door = cajaRedondeada(490, 12, 1700, 6, 2);
    door.translate(sx * 255, 1128, 1120);
    col.add(mats.shellLightMid, door);

    const handle = cajaRedondeada(22, 18, 140, 4, 1);
    handle.translate(sx * 60, 1134, 1140);
    col.add(mats.shellDark, handle);

    addRejillaVentilacion(col, mats, {
      x: sx * 255,
      y: 1134,
      z: 620,
      width: 320,
      height: 280,
      count: 7,
      axis: "y",
      depth: 6,
    });
  }

  // Interruptor seccionador rojo/amarillo en el lateral del armario eléctrico
  const discPlate = cajaRedondeada(76, 10, 76, 6, 1);
  discPlate.translate(-380, 1132, 1520);
  col.add(mats.shellLight, discPlate);
  const discHandle = cajaRedondeada(18, 14, 64, 3, 1);
  discHandle.translate(-380, 1138, 1520);
  col.add(mats.redStripe, discHandle);

  // --- 2.4 Carenado lateral exterior del cambiador (lado izquierdo, y ∈ [-552, 220]) ---
  const smtcBay = cajaRedondeada(120, 740, 1080, 16, 2);
  smtcBay.translate(-975, -160, 1660);
  col.add(mats.shellCharcoal, smtcBay);

  return col.buildGroup("enclosure", [0, 0, 0]);
}

// ============================================================================
// 3. FRONT (panel frontal con hueco x∈[-500,500], cubierta cambiador, panel en brazo)
// Límites: z ∈ [0, 2300], x ∈ [-1120, 1350], y ∈ [-1150, -560]
// Todo el frontal queda en y <= -564 y detrás de y = -734 para librar las puertas.
// ============================================================================
function buildFront(mats) {
  const col = crearColector();
  const faceD = 160;
  const yCenter = -648; // y ∈ [-728, -568]

  // --- 3.1 Cuerpo frontal principal con hueco redondeado para las puertas ---
  // Hueco: x ∈ [-500, 500], z ∈ [810, 2060]
  // Con extruirY(bevel=6), el contorno se expande 6 mm -> altura 2248 centrada en z=1136 => z ∈ [6, 2266].
  const frontShape = rectRedondeado(1848, 2248, 24);
  frontShape.holes.push(huecoRectRedondeado(0, 299, 1000, 1250, 28));
  const frontGeo = extruirY(frontShape, faceD, 6, 2, 12);
  frontGeo.translate(0, yCenter, 1136);
  col.add(mats.shellLight, frontGeo);

  // --- 3.2 Faldón inferior gris oscuro carbón (z = 0..760) ---
  const skirt = cajaRedondeada(1876, faceD + 6, 756, 12, 2);
  skirt.translate(0, yCenter, 378);
  col.add(mats.shellCharcoal, skirt);

  // Zócalo oscuro retraído bajo el frontal
  const kick = cajaRedondeada(1860, faceD + 2, 140, 6, 1);
  kick.translate(0, yCenter + 2, 70);
  col.add(mats.shellDark, kick);

  // Detalle realista en el faldón inferior: 2 tapas de servicio biseladas + rejilla inferior + manómetro
  for (const sx of [-1, 1]) {
    const svcPanel = cajaRedondeada(720, 10, 440, 14, 2);
    svcPanel.translate(sx * 460, -731, 440);
    col.add(mats.shellDark, svcPanel);
    const svcInset = cajaRedondeada(690, 8, 410, 10, 2);
    svcInset.translate(sx * 460, -733, 440);
    col.add(mats.shellCharcoal, svcInset);
    const svcHandle = cajaRedondeada(110, 10, 18, 4, 1);
    svcHandle.translate(sx * 195, -735, 595);
    col.add(mats.groundSteel, svcHandle);
    addRejillaVentilacion(col, mats, {
      x: sx * 460,
      y: -739,
      z: 300,
      width: 480,
      height: 110,
      count: 4,
      axis: "y",
      depth: 4,
    });
  }
  // Pequeña consola central de mirilla / filtro de aire entre las tapas de servicio
  const airGaugeBg = cilindro(24, 24, 8, "y", 20);
  airGaugeBg.translate(0, -734, 590);
  col.add(mats.groundSteel, airGaugeBg);
  const airGaugeFace = cilindro(18, 18, 9, "y", 20);
  airGaugeFace.translate(0, -735, 590);
  col.add(mats.shellLight, airGaugeFace);
  const airNeedle = cajaRedondeada(14, 3, 3, 0.5, 1);
  airNeedle.translate(4, -739, 594);
  col.add(mats.redStripe, airNeedle);

  // Franja roja oscura de acento horizontal (marca de estilo industrial, sin logos)
  const midStripeL = cajaRedondeada(410, 8, 28, 2, 1);
  midStripeL.translate(-715, -731, 762);
  col.add(mats.redStripe, midStripeL);
  const midStripeR = cajaRedondeada(410, 8, 28, 2, 1);
  midStripeR.translate(715, -731, 762);
  col.add(mats.redStripe, midStripeR);

  // Corona superior gris oscuro carbón (z = 2135..2290)
  const crown = cajaRedondeada(1890, faceD + 16, 155, 16, 2);
  crown.translate(0, yCenter, 2212);
  col.add(mats.shellCharcoal, crown);

  // Acento rojo en la corona superior (sin texto ni nombre)
  const crownStripe = cajaRedondeada(1640, 6, 16, 2, 1);
  crownStripe.translate(0, -736, 2158);
  col.add(mats.redStripe, crownStripe);

  // Marco oscuro perimetral del hueco de las puertas (detrás de y = -735)
  const topTrim = cajaRedondeada(1060, 26, 40, 4, 1);
  topTrim.translate(0, -722, 2076);
  col.add(mats.shellDark, topTrim);
  const botTrim = cajaRedondeada(1060, 26, 36, 4, 1);
  botTrim.translate(0, -722, 796);
  col.add(mats.shellDark, botTrim);
  for (const sx of [-1, 1]) {
    const sideTrim = cajaRedondeada(34, 24, 1290, 4, 1);
    sideTrim.translate(sx * 512, -722, 1436);
    col.add(mats.shellDark, sideTrim);
  }

  // Guías / rieles correderos de las puertas integrados al frontal (y ∈ [-736, -724])
  const upperTrack = cajaRedondeada(1820, 14, 26, 3, 1);
  upperTrack.translate(0, -730, 2116);
  col.add(mats.darkMetal, upperTrack);
  const lowerTrack = cajaRedondeada(1820, 14, 24, 3, 1);
  lowerTrack.translate(0, -730, 774);
  col.add(mats.darkMetal, lowerTrack);

  // --- 3.3 Cubierta frontal izquierda del cambiador de herramientas ---
  const smtcFront = cajaRedondeada(140, 140, 1140, 18, 2);
  smtcFront.translate(-995, -640, 1680);
  col.add(mats.shellCharcoal, smtcFront);
  const smtcCap = cajaRedondeada(96, 10, 860, 8, 1);
  smtcCap.translate(-995, -714, 1680);
  col.add(mats.shellLightMid, smtcCap);

  // --- 3.4 Panel de control CNC en brazo articulado a la derecha ---
  addPanelControlBrazo(col, mats, {
    anchorX: 990,
    anchorY: -680,
    anchorZ: 1680,
  });

  // Pequeña torreta/luz de estado (piloto) en la esquina superior derecha (z <= 2299)
  const beaconBase = cilindro(22, 26, 16, "z", 16);
  beaconBase.translate(930, -648, 2280);
  col.add(mats.shellDark, beaconBase);
  const beaconGreen = cilindro(18, 18, 12, "z", 16);
  beaconGreen.translate(930, -648, 2291);
  col.add(mats.greenBtn, beaconGreen);

  return col.buildGroup("front", [0, 0, 0]);
}

// ============================================================================
// 4. DOOR_L y DOOR_R (puertas correderas con ventana transparente real)
// Límites: door_l x∈[-520,0], door_r x∈[0,520], y∈[-830,-740].
// Se abren 480 mm en X por delante de front sin tocarlo.
// ============================================================================
function buildDoor(mats, side) {
  const name = side < 0 ? "door_l" : "door_r";
  const col = crearColector();
  const w = 496;
  const h = 1316;
  const cx = side * 260; // con bevel 5 -> door_l: [-513, -7], door_r: [7, 513] -> 14 mm junta central
  const cz = 1446;       // z ∈ [783, 2109]
  const yMid = -784;     // y ∈ [-806, -762]

  // Marco principal de puerta con gran hueco de ventana
  const frameShape = rectRedondeado(w, h, 20);
  frameShape.holes.push(huecoRectRedondeado(0, 65, w - 88, h - 280, 22));
  const frameGeo = extruirY(frameShape, 44, 5, 2, 10);
  frameGeo.translate(cx, yMid, cz);
  col.add(mats.shellLight, frameGeo);

  // Panel inferior oscuro sobresaliendo ligeramente (54 mm > 44 mm) para evitar Z-fighting
  const botBand = cajaRedondeada(w - 10, 54, 164, 6, 2);
  botBand.translate(cx, yMid, 876);
  col.add(mats.darkMetal, botBand);

  // Junta / marco interior oscuro alrededor del cristal
  const bezelShape = rectRedondeado(w - 68, h - 260, 24);
  bezelShape.holes.push(huecoRectRedondeado(0, 0, w - 94, h - 286, 20));
  const bezelGeo = extruirY(bezelShape, 50, 2.5, 1, 10);
  bezelGeo.translate(cx, yMid, cz + 65);
  col.add(mats.shellDark, bezelGeo);

  // Ventana transparente real (glass)
  const glass = new THREE.BoxGeometry(w - 92, 10, h - 284);
  glass.translate(cx, yMid, cz + 65);
  col.add(mats.windowGlass, glass);

  // Tirador tubular vertical en el borde interior de cierre (todo y >= -822, dentro de -830)
  const hx = side * 40;
  const handlePts = [
    [hx, yMid - 18, 1180],
    [hx, yMid - 27, 1210],
    [hx, yMid - 27, 1610],
    [hx, yMid - 18, 1640],
  ];
  col.add(mats.groundSteel, tuboCurvo(handlePts, 7.5, 16, 12));
  for (const hz of [1180, 1640]) {
    const flange = cilindro(13, 13, 6, "y", 14);
    flange.translate(hx, yMid - 22, hz);
    col.add(mats.darkMetal, flange);
  }

  // Patines/soportes superiores e inferiores de rodadura (y <= -744, holgura ante front -737)
  for (const dx of [-170, 170]) {
    const rollerTop = cajaRedondeada(46, 24, 24, 3, 1);
    rollerTop.translate(cx + dx, -756, 2108);
    col.add(mats.darkMetal, rollerTop);
    const rollerBot = cajaRedondeada(46, 24, 20, 3, 1);
    rollerBot.translate(cx + dx, -756, 782);
    col.add(mats.darkMetal, rollerBot);
  }

  return col.buildGroup(name, [0, 0, 0]);
}

// ============================================================================
// 5. SADDLE (carro Y sobre las guías z=690, soporta guías X y mesa)
// Límites: z ∈ [690, 800]
// ============================================================================
function buildSaddle(mats) {
  const col = crearColector();

  // 4 patines lineales Y apoyados sobre las guías de base (z = 691..720)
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

  // Cuerpo de fundición del carro transversal (z = 720..770)
  const body = cajaRedondeada(920, 360, 50, 10, 2);
  body.translate(0, 0, 745);
  col.add(mats.castIron, body);

  // Costillas laterales del carro
  for (const sy of [-178, 178]) {
    const skirt = cajaRedondeada(900, 16, 36, 4, 1);
    skirt.translate(0, sy, 742);
    col.add(mats.castIronDark, skirt);
  }

  // Guías lineales X sobre el carro (extruidas REALMENTE a lo largo de X, z = 770..796)
  // Nota: addGuiaLinealHGR de fresadora no tiene rama x/+z, por eso perfilamos aquí en YZ->X.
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

  // Husillo de bolas X centrado en y = 0, z = 780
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

  return col.buildGroup("saddle", [0, 0, 0]);
}

// ============================================================================
// 6. TABLE (mesa 914 x 356, cima en su z = 0, ranuras en T a lo largo de X)
// Nodo en [0, 0, 900]. Límites: z ∈ [-100, 0], x ∈ [-457, 457], y ∈ [-178, 178]
// ============================================================================
function buildTable(mats) {
  const col = crearColector();

  // Mesa de acero rectificado 914 x 356 EXACTA con 3 ranuras en T a lo largo de X
  // (cima estrictamente en zLocal = 0.0, sin labios sobresalientes)
  const halfY = 177.5; // + bevel 0.4 => 355.8 <= 356
  const zTop = -0.4;   // + bevel 0.4 => 0.0 exacto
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
  const tableGeo = extruirX(ts, 912, 0.4, 1, 4); // + 0.8 => 912.8 <= 914
  col.add(mats.groundSteel, tableGeo);

  // Fondo oscuro en cada ranura en T para profundidad y contraste real
  for (const sy of slotYs) {
    const darkFloor = cajaRedondeada(910, cavityW - 1.5, 2.0, 0.2, 1);
    darkFloor.translate(0, sy, zTop - throatH - cavityH + 1.0);
    col.add(mats.castIronDark, darkFloor);
  }

  // Tornillos Allen embutidos en ambos extremos X (dentro de ±457)
  for (const sx of [-1, 1]) {
    for (const sy of [-125, 0, 125]) {
      addTornilloAllen(col, mats, sx * 454, sy, -38, "x", 5.5, 1.5, sx);
    }
  }

  // Patines lineales X bajo la mesa (zLocal = -99..-72, sobre las guías del carro en z=796)
  for (const sy of [-120, 120]) {
    for (const sx of [-240, 240]) {
      const blk = cajaRedondeada(92, 54, 26, 3, 1);
      blk.translate(sx, sy, -85.5); // -98.5..-72.5
      col.add(mats.darkMetal, blk);
      const seal = cajaRedondeada(96, 56, 6, 1, 1);
      seal.translate(sx, sy, -95.5);
      col.add(mats.castIronDark, seal);
    }
  }

  return col.buildGroup("table", [0, 0, D.zTableTop]);
}

// ============================================================================
// 7. VISE (mordaza de precisión sobre la mesa, apoyo pieza en z = 0, base z = -75)
// Nodo en [0, 0, 975]. Límites: z ∈ [-75, 0], x ∈ [-100, 100], y ∈ [-178, 178]
// ============================================================================
function buildVise(mats) {
  const col = crearColector();
  const zBot = -74.6;

  // Cuerpo de fundición oscura mecanizada
  const body = cajaRedondeada(D.viseHalfW * 2, D.viseHalfL * 2 - 4, 48, 4, 2);
  body.translate(0, 0, zBot + 24);
  col.add(mats.castIron, body);

  // Orejetas laterales con bridas de amarre a la mesa (x ∈ [-100, 100])
  for (const sx of [-1, 1]) {
    for (const sy of [-88, 88]) {
      const ear = cajaRedondeada(26, 36, 16, 2, 1);
      ear.translate(sx * 86, sy, zBot + 8);
      col.add(mats.castIronDark, ear);
      addBridaMordaza(col, mats, sx * 86, sy, zBot);
    }
  }

  // Dos pistas superiores de acero rectificado (cima en zLocal = -0.3)
  for (const sx of [-1, 1]) {
    const railW = D.viseHalfW - 18;
    const deck = cajaRedondeada(railW, D.viseHalfL * 2 - 6, 26.8, 1.5, 2);
    deck.translate(sx * (18 + railW / 2), 0, -13.7);
    col.add(mats.groundSteel, deck);
  }

  // Canal central del husillo de apriete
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

  // Cuadradillo de llave en la frente (-Y)
  const collar = cilindro(14, 14, 8, "y", 20);
  collar.translate(0, -D.viseHalfL + 2, -19);
  col.add(mats.groundSteel, collar);
  const hex = cilindro(10.5, 10.5, 14, "y", 6);
  hex.translate(0, -D.viseHalfL - 8, -19);
  col.add(mats.darkMetal, hex);

  return col.buildGroup("vise", [0, 0, D.zViseTop]);
}

// ============================================================================
// 8. JAW (UNA mordaza móvil, agarre en y = 0, cuerpo hacia +Y, z <= 18)
// Nodo en [0, 0, 975]. Límites: y ∈ [0, 60], z <= 18, x ∈ [-75, 75]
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

  // Placa endurecida delantera
  const face = cajaRedondeada(144, 4.5, 16.6, 0.4, 1);
  face.translate(0, 2.25, 8.9);
  col.add(mats.groundSteel, face);

  // Ranuras de agarre
  for (const gz of [4.8, 9.0, 13.2]) {
    const grv = cajaRedondeada(142, 0.6, 1.3, 0.1, 1);
    grv.translate(0, 0.35, gz);
    col.add(mats.darkMetal, grv);
  }

  // Tornillos Allen superiores embutidos (z <= 17.85)
  for (const sx of [-42, 42]) {
    const cb = cilindro(6.4, 6.4, 0.5, "z", 14);
    cb.translate(sx, 16, 17.25);
    col.add(mats.groundSteel, cb);
    const hd = cilindro(4.4, 4.4, 0.5, "z", 12);
    hd.translate(sx, 16, 17.42);
    col.add(mats.darkMetal, hd);
  }

  // Lengüeta inferior de guía dentro del canal de vise
  const tenon = cajaRedondeada(26, 36, 14, 0.8, 1);
  tenon.translate(0, 24, -7.2);
  col.add(mats.darkMetal, tenon);

  return col.buildGroup("jaw", [0, 0, D.zViseTop]);
}

// ============================================================================
// 9. HEAD (cabezal con motor, husillo y 4 boquillas EXACTAS en boquillas[])
// Nodo en [0, 0, 1510]. Límites: z ∈ [0, 760], x ∈ [-190, 190], y >= -190
// ============================================================================
function buildHead(mats) {
  const col = crearColector();

  // --- 9.1 Nariz del husillo CAT40 (zLocal >= 0.5 para no rozar holder) ---
  const spindleNose = revolucionZ([
    [22.8, 0.6],
    [48.0, 0.6],
    [54.0, 4.5],
    [54.0, 36.0],
    [68.0, 44.0],
    [68.0, 118.0],
    [82.0, 130.0],
    [82.0, 170.0],
    [0.0, 170.0],
    [0.0, 0.6],
  ], 36);
  col.add(mats.groundSteel, spindleNose);

  // Anillo distribuidor de refrigerante alrededor de la nariz (z = 42..72)
  const coolantRing = revolucionZ([
    [66.0, 42.0],
    [98.0, 42.0],
    [104.0, 48.0],
    [104.0, 74.0],
    [98.0, 80.0],
    [66.0, 80.0],
  ], 32);
  col.add(mats.shellCharcoal, coolantRing);

  // 4 boquillas de refrigerante EXACTAMENTE en ficha.json -> boquillas, apuntando a [0, 0, -120]
  for (const [bx, by, bz] of D.boquillas) {
    const baseLen = 96;
    const ang = Math.atan2(by, bx);
    addBoquillaRefrigeranteExacta(col, mats, {
      base: [Math.cos(ang) * baseLen, Math.sin(ang) * baseLen, 58],
      tip: [bx, by, bz],
      aim: [0, 0, -120],
      rBase: 8.5,
      rTip: 4.5,
      segCount: 5,
    });
  }

  // --- 9.2 Cuerpo de fundición del cabezal y carro trasero hacia guías Z ---
  // Bloque principal sobre el husillo (z = 110..620)
  const mainCast = cajaRedondeada(260, 300, 490, 18, 2);
  mainCast.translate(0, 65, 365);
  col.add(mats.shellCharcoal, mainCast);

  // Puente trasero que conecta con los patines Z en la columna (y = 215..374)
  const rearBridge = cajaRedondeada(340, 162, 520, 16, 2);
  rearBridge.translate(0, 290, 390);
  col.add(mats.shellCharcoal, rearBridge);

  // 4 patines lineales Z (apoyan contra las guías de base en y = 398, holgura 2 mm)
  for (const sx of [-1, 1]) {
    for (const sz of [220, 560]) {
      addPatinLineal(col, mats, {
        axis: "z",
        topDir: "-y",
        cx: sx * 155,
        cy: 396,
        cz: sz,
        length: 96,
        width: 62,
        height: 26,
      });
    }
  }

  // --- 9.3 Carenado frontal moderno del cabezal (gris claro + carbón + franja roja) ---
  const shroud = cajaRedondeada(310, 210, 480, 22, 2);
  shroud.translate(0, -68, 395); // y ∈ [-173, 37]
  col.add(mats.shellLight, shroud);

  // Tapa frontal biselada oscura y acento rojo discreto
  const frontBezel = cajaRedondeada(246, 24, 340, 14, 2);
  frontBezel.translate(0, -172, 415);
  col.add(mats.shellCharcoal, frontBezel);

  const headStripe = cajaRedondeada(180, 8, 16, 2, 1);
  headStripe.translate(0, -184, 535);
  col.add(mats.redStripe, headStripe);

  // Rejillas de ventilación superiores en la carcasa del cabezal
  addRejillaVentilacion(col, mats, {
    x: 0,
    y: -184,
    z: 360,
    width: 170,
    height: 150,
    count: 6,
    axis: "y",
    depth: 6,
  });

  // --- 9.4 Motor de husillo vertical superior (z = 600..756) ---
  const motorFlange = cajaRedondeada(210, 210, 26, 12, 2);
  motorFlange.translate(0, 0, 622);
  col.add(mats.darkMetal, motorFlange);
  const motorBody = cilindro(96, 98, 108, "z", 28);
  motorBody.translate(0, 0, 688);
  col.add(mats.shellCharcoal, motorBody);
  const motorCap = cilindro(92, 96, 20, "z", 28);
  motorCap.translate(0, 0, 746);
  col.add(mats.shellLightMid, motorCap);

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
// 11. CHANGER (cuerpo fijo del cambiador sujeto a la columna)
// Límites: x ∈ [-470, -200], z ∈ [1530, 2250]
// Orificio cilíndrico HUECO en [-280, 0] para el eje de arm (cero choque BVH).
// ============================================================================
function buildChanger(mats) {
  const col = crearColector();

  // --- 11.1 Caja de levas hueca sobre el eje del brazo [-280, 0] ---
  // Revolución hueca alrededor de Z (r_in = 34 mm > eje arm r = 26 mm; r_out = 78 -> max X = -202 <= -200)
  const camCollar = revolucionZ([
    [34.0, 1532],
    [72.0, 1532],
    [78.0, 1546],
    [78.0, 1745],
    [34.0, 1745],
  ], 28);
  camCollar.translate(D.armX, 0, 0);
  col.add(mats.shellCharcoal, camCollar);

  // Tapa superior de la caja de levas (x ∈ [-360, -204] <= -200, por encima del eje arm z max 1690)
  const camTop = cajaRedondeada(156, 190, 56, 10, 2);
  camTop.translate(D.armX - 2, 0, 1775); // z = 1747..1803
  col.add(mats.shellDark, camTop);

  // Cuerpo lateral que une la caja de levas hacia la columna (x ∈ [-358, -202], y ∈ [87, 413])
  // Libra tanto los patines Z de head (x >= -186) como las guías Z de base (x >= -172).
  const camBridge = cajaRedondeada(156, 326, 220, 14, 2);
  camBridge.translate(D.armX, 250, 1680);
  col.add(mats.shellCharcoal, camBridge);

  // Placa de anclaje vertical a la columna (x ∈ [-360, -202] <= -200, y ∈ [401, 415] < 420)
  const mountPlate = cajaRedondeada(158, 14, 480, 8, 2);
  mountPlate.translate(D.armX - 1, 408, 1780);
  col.add(mats.darkMetal, mountPlate);

  // Motor reductor vertical de la leva (encima de la caja de levas, a un lado)
  addServoMotor(col, mats, {
    axis: "z",
    dir: 1,
    cx: D.armX,
    cy: 120,
    cz: 1796,
    radius: 48,
    length: 138,
    flangeSize: 108,
  });

  // --- 11.2 Brazo soporte del carrusel lateral (x = -468..-360, z = 1740..1920) ---
  const carMast = cajaRedondeada(92, 130, 280, 10, 2);
  carMast.translate(-402, 0, 1830);
  col.add(mats.shellCharcoal, carMast);

  const carHub = cilindro(56, 56, 46, "x", 24);
  carHub.translate(-444, 0, D.carouselZ); // x: -467..-421 (holgura 5 mm a carousel en -472)
  col.add(mats.darkMetal, carHub);

  // Motor de indexación del carrusel
  addServoMotor(col, mats, {
    axis: "x",
    dir: 1,
    cx: -356,
    cy: 0,
    cz: D.carouselZ,
    radius: 42,
    length: 112,
    flangeSize: 96,
  });

  // Acento rojo discreto en el cuerpo del cambiador
  const cStripe = cajaRedondeada(18, 16, 180, 3, 1);
  cStripe.translate(-374, -84, 1830);
  col.add(mats.redStripe, cStripe);

  return col.buildGroup("changer", [0, 0, 0]);
}

// ============================================================================
// 12. ARM (brazo doble de cambio en posición de agarre, garras a ±280 en X)
// Nodo en [-280, 0, 1490]. Límites: z >= -14, x ∈ [-335, 335], y ∈ [-60, 60]
// ============================================================================
function buildArm(mats) {
  const col = crearColector();
  addBrazoDobleCambio(col, mats);
  return col.buildGroup("arm", [D.armX, 0, D.armZ]);
}

// ============================================================================
// 13. CAROUSEL (disco giratorio en X, radio max 250, 20 horquillas)
// Nodo en [-560, 0, 1860]. Límites: x ∈ [15, 110], y ∈ [-250, 250], z ∈ [-250, 250]
// ============================================================================
function buildCarousel(mats) {
  const col = crearColector();

  // Cubo central que conecta hacia el soporte de changer (xLocal = 18..88 -> world -542..-472)
  const hub = cilindro(62, 68, 70, "x", 28);
  hub.translate(53, 0, 0);
  col.add(mats.darkMetal, hub);

  // Plato principal con aro exterior (r = 242 <= 250, xLocal = 22..56)
  const rimPts = [
    [62, 24],
    [102, 24],
    [102, 32],
    [186, 32],
    [194, 22],
    [238, 22],
    [242, 26],
    [242, 54],
    [234, 58],
    [194, 58],
    [186, 48],
    [102, 48],
    [102, 56],
    [62, 56],
  ];
  col.add(mats.darkMetal, revolucionX(rimPts, 40));

  // Aro mecanizado brillante decorativo
  const ring = revolucionX([
    [196, 21.5],
    [226, 21.5],
    [226, 25.0],
    [196, 25.0],
  ], 40);
  col.add(mats.armAluminum, ring);

  // 20 horquillas radiales y pernos de pivote (estrictamente r <= 248 <= 250)
  for (let i = 0; i < 20; i++) {
    const a = (i * Math.PI * 2) / 20;
    const cy = Math.sin(a) * 238;
    const cz = -Math.cos(a) * 238;
    const lug = cajaRedondeada(24, 16, 16, 2.5, 1);
    lug.rotateX(a);
    lug.translate(29, cy, cz);
    col.add(i % 5 === 0 ? mats.redStripe : mats.groundSteel, lug);
  }

  // Tornillos en el cubo central
  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI * 2) / 6;
    const bolt = cilindro(6, 6, 6, "x", 6);
    bolt.translate(19, Math.sin(a) * 82, Math.cos(a) * 82);
    col.add(mats.groundSteel, bolt);
  }

  return col.buildGroup("carousel", [D.carouselX, 0, D.carouselZ]);
}

// ============================================================================
// 14. POCKET (UNA funda de herramienta boca abajo, z ∈ [-88, 12], <= 1.200 tris)
// Nodo en [-560, 0, 1600].
// ============================================================================
function buildPocket(mats) {
  const col = crearColector();
  addFundaHerramienta(col, mats);
  return col.buildGroup("pocket", [D.carouselX, 0, D.pocketZ]);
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
    buildArm(mats),
    buildCarousel(mats),
    buildPocket(mats),
  ];

  for (const n of nodes) {
    scene.add(n);
  }

  const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
  console.log(`Exportado ${OUT_GLB}: ${(bytes / 1024).toFixed(1)} kB`);

  // Conteo de triángulos por nodo (especialmente holder <= 3500 y pocket <= 1200)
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
