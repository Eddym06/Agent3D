// fresadora/modelo.mjs
// Genera fresadora/modelo.glb: fresadora CNC de pórtico con mesa fija para Agent3D.
// Ejecutar desde la raíz con: node fresadora/modelo.mjs

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  crearColector,
  exportarGLB,
} from "../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";
import {
  crearMaterialesFresadora,
  extruirX,
  extruirY,
  extruirZ,
  cilindro,
  cajaRedondeada,
  rectRedondeado,
  revolucionZ,
  tuboCurvo,
  addTornilloAllen,
  addRejillaVentilacion,
  addMesaRanurasT,
  addGuiaLinealHGR,
  addPatinLineal,
  addHusilloBolasEje,
  addServoMotor,
  addCadenaPortacables,
  addMangueraLocLine,
  addBridaMordaza,
  addPortaherramientasER25,
} from "./piezas.mjs";

const __dir = dirname(fileURLToPath(import.meta.url));
const OUT_GLB = join(__dir, "modelo.glb");

// ============================================================================
// Cotas principales nombradas (mm, Z arriba, frente en -Y, apoyo pieza z = 250)
// ============================================================================
const D = {
  zSupport: 250,         // Plano superior de la mordaza / apoyo de la pieza
  zTableTop: 175,        // Cima de la mesa fija con ranuras en T
  zTableThick: 34,       // Espesor de la mesa (z = 141..175)
  zTrayFloor: 98,        // Fondo de la bandeja de virutas

  // Guías y husillos del eje Y (duales a los lados de la mesa)
  yRailX: 278,           // Centros en X de ambas guías lineales Y
  zYRailBase: 192,       // Cima del hombro de fundición bajo guías Y
  yRailH: 20,            // Cima de las guías Y = 212
  yRailStart: -158,      // Extremo delantero de guías Y
  yRailEnd: 326,         // Extremo trasero de guías Y
  yScrewX: 232,          // Husillos de bolas duales Y (entre mesa ±205 y hombros ±250)
  zYScrew: 186,

  // Puente del pórtico (en coordenadas locales de gantry, y=0 es centro husillo)
  colInnerX: 248,        // Luz interior entre columnas = 496 mm
  colOuterX: 308,        // Ancho columna = 60 mm
  bridgeYFront: 144,     // Cara delantera de la viga puente
  bridgeYBack: 208,      // Cara trasera de la viga puente
  bridgeZBot: 388,       // Cara inferior viga puente (libra pieza z=350 con 38 mm)
  bridgeZTop: 576,       // Cara superior viga puente

  // Guías y husillo X (sobre cara delantera del puente)
  xRailStart: -242,
  xRailEnd: 242,
  xRailZLow: 420,
  xRailZHigh: 544,
  xRailH: 16,            // Cara delantera de guías X en yLocal = 144 - 16 = 128
  zXScrew: 482,
  yXScrew: 126,

  // Carro X (saddle) y guías verticales Z
  saddleYBack: 112,      // Cara trasera junto a patines X (112..128)
  saddleYFront: 88,      // Cara delantera bajo guías Z
  zRailX: 38,
  zRailStart: 390,       // Cubre recorrido Z [62..220] con patines zLocal [82..166]
  zRailEnd: 646,
  zRailH: 16,            // Cara delantera guías Z en yLocal = 88 - 16 = 72
  zScrewY: 74,

  // Mordaza autocentrante
  viseHalfW: 64,
  viseHalfL: 128,
  jawHalfW: 62,
  jawLen: 44,
  jawH: 17.8,
};

// ============================================================================
// 1. BASE (bancada, mesa T, guías Y, husillos Y, bandeja, panel en brazo, patas)
// ============================================================================
function buildBase(mats) {
  const col = crearColector();

  // --- 1.1 Patas niveladoras de goma y acero (contacto exacto en z = 0) ---
  const feet = [
    [-306, -220], [0, -220], [306, -220],
    [-306, 286],  [0, 286],  [306, 286],
  ];
  for (const [fx, fy] of feet) {
    const pad = cilindro(28, 31, 10, "z", 22);
    pad.translate(fx, fy, 5.0);
    col.add(mats.rubber, pad);

    const nut = cilindro(15, 15, 5, "z", 6);
    nut.translate(fx, fy, 12.5);
    col.add(mats.darkMetal, nut);

    const stem = cilindro(9, 9, 8, "z", 12);
    stem.translate(fx, fy, 19.0);
    col.add(mats.groundSteel, stem);
  }

  // --- 1.2 Pedestal inferior bicolor (z = 18..96) ---
  // Zócalo oscuro retraído (sombra limpia bajo el chasis)
  const plinth = cajaRedondeada(668, 540, 14, 5, 2);
  plinth.translate(0, 34, 25);
  col.add(mats.castIronDark, plinth);

  // Cuerpo principal gris claro cálido
  const cab = cajaRedondeada(696, 574, 68, 8, 3);
  cab.translate(0, 34, 62);
  col.add(mats.bodyPrimary, cab);

  // Dos puertas frontales empotradas (segundo tono + tiradores minimalistas)
  for (const dx of [-166, 166]) {
    const panel = cajaRedondeada(296, 6, 48, 2.5, 2);
    panel.translate(dx, -253.5, 62);
    col.add(mats.bodySecondary, panel);

    const trim = cajaRedondeada(276, 2.4, 3.0, 0.8, 1);
    trim.translate(dx, -256.2, 81);
    col.add(mats.darkMetal, trim);

    const handle = cajaRedondeada(64, 9, 6.5, 2.0, 2);
    handle.translate(dx, -260, 68);
    col.add(mats.bodyAccent, handle);
  }

  // Panel trasero limpio con tapa de servicio eléctrica y nervios
  const rearPanel = cajaRedondeada(610, 6, 48, 2.5, 2);
  rearPanel.translate(0, 321.5, 62);
  col.add(mats.bodySecondary, rearPanel);
  const elecBox = cajaRedondeada(210, 14, 38, 2.5, 2);
  elecBox.translate(-140, 328, 62);
  col.add(mats.bodyAccent, elecBox);
  for (const bx of [-225, -55]) {
    addTornilloAllen(col, mats, bx, 335, 62, "y", 2.8, 1.4, 1);
  }

  // Rejillas laterales de ventilación en ambos flancos del pedestal
  for (const sx of [-1, 1]) {
    addRejillaVentilacion(col, mats, {
      x: sx * 349, y: 34, z: 62, width: 220, height: 42, count: 6, axis: "x", depth: 4,
    });
  }

  // --- 1.3 Bandeja de virutas y refrigerante (abierta y baja) ---
  const trayFloor = cajaRedondeada(726, 608, 10, 6, 2);
  trayFloor.translate(0, 36, 95);
  col.add(mats.castIronDark, trayFloor);

  // Acento azul petróleo perimetral (misma firma visual que torno/)
  const stripeF = cajaRedondeada(716, 4, 5.5, 1.0, 1);
  stripeF.translate(0, -268.5, 103);
  col.add(mats.tealAccent, stripeF);
  const stripeB = cajaRedondeada(716, 4, 5.5, 1.0, 1);
  stripeB.translate(0, 340.5, 103);
  col.add(mats.tealAccent, stripeB);
  for (const sx of [-1, 1]) {
    const stripeS = cajaRedondeada(4, 600, 5.5, 1.0, 1);
    stripeS.translate(sx * 363.5, 36, 103);
    col.add(mats.tealAccent, stripeS);
  }

  // Labios bajos perimetrales (despejan totalmente la vista de la mordaza y mesa)
  const lipF = cajaRedondeada(726, 14, 24, 4.5, 2);
  lipF.translate(0, -264, 110);
  col.add(mats.bodyPrimary, lipF);
  const lipB = cajaRedondeada(726, 14, 30, 4.5, 2);
  lipB.translate(0, 336, 113);
  col.add(mats.bodyPrimary, lipB);
  for (const sx of [-1, 1]) {
    const lipS = cajaRedondeada(16, 610, 28, 4.5, 2);
    lipS.translate(sx * 356, 36, 112);
    col.add(mats.bodyPrimary, lipS);
  }

  // Rejilla de desagüe de virutas en la canaleta delantera derecha
  const drainFrame = cajaRedondeada(112, 46, 3.2, 2, 1);
  drainFrame.translate(152, -220, 100.4);
  col.add(mats.darkMetal, drainFrame);
  for (let dx = -44; dx <= 44; dx += 11) {
    const bar = cajaRedondeada(4.0, 36, 2.2, 0.5, 1);
    bar.translate(152 + dx, -220, 102.2);
    col.add(mats.bodyAccent, bar);
  }

  // --- 1.4 Bancada de fundición nervada bajo mesa y hombros laterales Y ---
  // Cuerpo central bajo la mesa (x ∈ [-214, 214], y ∈ [-174, 174], z = 100..142)
  const bedCore = cajaRedondeada(428, 352, 44, 5, 2);
  bedCore.translate(0, 0, 121);
  col.add(mats.castIron, bedCore);

  // Costillas transversales bajo la mesa visibles en los laterales y trasera
  for (let ry = -132; ry <= 132; ry += 66) {
    const rib = cajaRedondeada(446, 18, 28, 2, 1);
    rib.translate(0, ry, 118);
    col.add(mats.castIronDark, rib);
  }

  // Travesaño trasero que ata ambos hombros de las guías Y por detrás de la mesa
  const rearCross = cajaRedondeada(614, 62, 48, 4, 2);
  rearCross.translate(0, 306, 124);
  col.add(mats.castIronDark, rearCross);

  // Costillas y puente de refuerzo en el foso trasero tras la mesa (y = 175..275)
  for (const rx of [-150, 0, 150]) {
    const rRib = cajaRedondeada(18, 108, 16, 1.8, 1);
    rRib.translate(rx, 224, 106);
    col.add(mats.castIron, rRib);
  }
  const rPipe = cilindro(6.8, 6.8, 420, "x", 14);
  rPipe.translate(0, 258, 118);
  col.add(mats.darkMetal, rPipe);
  for (const rx of [-150, 0, 150]) {
    const clampBlk = cajaRedondeada(16, 22, 18, 2.0, 1);
    clampBlk.translate(rx, 258, 116);
    col.add(mats.castIronDark, clampBlk);
  }

  // Hombros laterales de fundición que soportan las guías lineales Y (x = ±278)
  for (const sx of [-1, 1]) {
    const shProf = new THREE.Shape();
    shProf.moveTo(-36, 100);
    shProf.lineTo(36, 100);
    shProf.lineTo(36, 152);
    shProf.lineTo(28, 162);
    shProf.lineTo(30, D.zYRailBase);
    shProf.lineTo(-30, D.zYRailBase);
    shProf.lineTo(-28, 162);
    shProf.lineTo(-36, 152);
    shProf.closePath();
    const shGeo = extruirY(shProf, 518, 1.2, 2, 6);
    shGeo.translate(sx * D.yRailX, 86, 0); // y ∈ [-173, 345]
    col.add(mats.castIron, shGeo);

    // Costillas exteriores de rigidez en los hombros
    for (let ry = -130; ry <= 290; ry += 84) {
      const gus = cajaRedondeada(12, 18, 66, 1.5, 1);
      gus.translate(sx * (D.yRailX + 32), ry, 134);
      col.add(mats.castIronDark, gus);
    }

    // Zócalo mecanizado superior oscuro bajo el raíl Y
    const bedPad = cajaRedondeada(34, 496, 4.0, 0.6, 1);
    bedPad.translate(sx * D.yRailX, 84, D.zYRailBase - 1.5);
    col.add(mats.castIronDark, bedPad);

    // Guía lineal perfilada HGR del eje Y
    addGuiaLinealHGR(col, mats, {
      axis: "y",
      topDir: "+z",
      start: D.yRailStart,
      end: D.yRailEnd,
      cx: sx * D.yRailX,
      cz: D.zYRailBase,
      width: 24,
      height: D.yRailH,
      boltStep: 42,
    });

    // Topes de carrera gomosos en los extremos de cada raíl Y
    for (const ey of [D.yRailStart - 8, D.yRailEnd + 8]) {
      const stop = cajaRedondeada(32, 14, 24, 2.0, 1);
      stop.translate(sx * D.yRailX, ey, D.zYRailBase + 10);
      col.add(mats.rubber, stop);
    }
  }

  // --- 1.5 Mesa fija de acero rectificado con 5 ranuras en T ---
  addMesaRanurasT(col, mats, {
    xCenter: 0,
    yCenter: 0,
    widthX: 410,
    depthY: 330,
    zTop: D.zTableTop,
    thickness: D.zTableThick,
    slotCount: 5,
    slotPitch: 64,
  });

  // Placas laterales frontales/traseras de mesa con tornillos Allen
  for (const sx of [-1, 1]) {
    for (const sy of [-144, 0, 144]) {
      addTornilloAllen(col, mats, sx * 206, sy, D.zTableTop - 16, "x", 3.0, 1.8, sx);
    }
  }

  // --- 1.6 Husillos de bolas duales del eje Y y servomotores delanteros ---
  for (const sx of [-1, 1]) {
    const bx = sx * D.yScrewX;
    addHusilloBolasEje(col, mats, {
      axis: "y",
      start: D.yRailStart,
      end: D.yRailEnd,
      cx: bx,
      cz: D.zYScrew,
      rCore: 6.8,
      rCrest: 8.6,
      pitch: 8.0,
    });

    // Bloque rodamiento trasero (y = 326..346)
    const blkR = cajaRedondeada(34, 24, 34, 3.0, 2);
    blkR.translate(bx, 336, D.zYScrew);
    col.add(mats.darkMetal, blkR);
    const capR = cilindro(12, 12, 6, "y", 16);
    capR.translate(bx, 349, D.zYScrew);
    col.add(mats.bodyAccent, capR);
    // Consola que ancla el bloque rodamiento al hombro
    const brkR = cajaRedondeada(32, 22, 42, 2.0, 1);
    brkR.translate(bx + sx * 16, 336, D.zYScrew - 18);
    col.add(mats.castIronDark, brkR);

    // Bloque rodamiento delantero y acoplamiento motor (y = -158..-182)
    const blkF = cajaRedondeada(38, 28, 38, 3.0, 2);
    blkF.translate(bx, -170, D.zYScrew);
    col.add(mats.darkMetal, blkF);
    const brkF = cajaRedondeada(34, 26, 46, 2.0, 1);
    brkF.translate(bx, -170, D.zYScrew - 36);
    col.add(mats.castIronDark, brkF);

    // Servo motor delantero del eje Y (tuck ordenado bajo la mesa, y = -184..-248)
    addServoMotor(col, mats, {
      axis: "y",
      dir: -1,
      cx: bx,
      cy: -184,
      cz: D.zYScrew,
      radius: 22,
      length: 62,
      flangeSize: 48,
    });
  }

  // --- 1.7 Canaleta lateral derecha para la cadena portacables del eje Y ---
  const troughBot = cajaRedondeada(34, 420, 4, 1.0, 1);
  troughBot.translate(332, 86, 152);
  col.add(mats.castIronDark, troughBot);
  const troughOut = cajaRedondeada(4, 420, 24, 1.0, 1);
  troughOut.translate(348, 86, 164);
  col.add(mats.castIronDark, troughOut);
  const troughIn = cajaRedondeada(4, 420, 18, 1.0, 1);
  troughIn.translate(316, 86, 161);
  col.add(mats.castIronDark, troughIn);
  for (const ty of [-90, 86, 262]) {
    const leg = cajaRedondeada(30, 14, 52, 1.5, 1);
    leg.translate(332, ty, 126);
    col.add(mats.castIron, leg);
  }
  // Tramo fijo inferior de cadena portacables Y
  addCadenaPortacables(col, mats, {
    axis: "y",
    start: -102,
    end: 170,
    cx: 332,
    cz: 162,
    width: 24,
    linkH: 14,
    pitch: 17,
    loopDir: 0,
  });

  // --- 1.8 Panel de control CNC en brazo articulado (esquina delantera izquierda) ---
  // Mantiene x >= -416, y >= -372, sin bloquear la mordaza en vistas 0, 1, 2, 3, 4
  const armBase = cilindro(22, 26, 20, "z", 20);
  armBase.translate(-342, -236, 126);
  col.add(mats.darkMetal, armBase);
  for (let i = 0; i < 4; i++) {
    const a = (i * Math.PI) / 2 + Math.PI / 4;
    addTornilloAllen(col, mats, -342 + Math.cos(a) * 19, -236 + Math.sin(a) * 19, 136, "z", 2.2, 1.2, 1);
  }

  // Brazo tubular curvado desde el pedestal hacia el operario
  const armPts = [
    [-342, -236, 136],
    [-348, -248, 224],
    [-352, -278, 306],
    [-348, -296, 336],
  ];
  col.add(mats.bodyAccent, tuboCurvo(armPts, 13.0, 24, 14));

  // Collarín de articulación giratoria detrás del panel
  const joint = cilindro(17, 17, 26, "z", 18);
  joint.translate(-348, -296, 336);
  col.add(mats.darkMetal, joint);

  // Carcasa inclinada y girada ligeramente hacia el centro (+X, -Y)
  const pPivot = new THREE.Vector3(-344, -310, 344);
  const pYaw = 0.28;   // orienta ligeramente hacia el operario en el centro
  const pTilt = 0.22;  // inclina suavemente hacia arriba

  const placePanel = (g, lx = 0, ly = 0, lz = 0) => {
    g.translate(lx, ly, lz);
    g.rotateX(pTilt);
    g.rotateZ(pYaw);
    g.translate(pPivot.x, pPivot.y, pPivot.z);
    return g;
  };

  // Carcasa trasera gris claro cálido
  const pBody = extruirY(rectRedondeado(134, 166, 11), 24, 3.5, 2, 14);
  col.add(mats.bodyPrimary, placePanel(pBody, 0, 0, 0));

  // Parte trasera detallada del panel (visible en vista trasera 3/4)
  const pRearBoss = cajaRedondeada(76, 12, 82, 4.0, 2);
  col.add(mats.bodySecondary, placePanel(pRearBoss, 0, 14, -8));
  const pRearClamp = cajaRedondeada(42, 22, 34, 3.0, 2);
  col.add(mats.darkMetal, placePanel(pRearClamp, 0, 24, -18));
  for (const rz of [42, 50, 58, 66]) {
    const vent = cajaRedondeada(68, 3.5, 3.5, 0.6, 1);
    col.add(mats.castIronDark, placePanel(vent, 0, 12.6, rz));
  }
  for (const sx of [-28, 28]) {
    for (const sz of [-40, 24]) {
      const bolt = cilindro(2.8, 2.8, 2.0, "y", 10);
      col.add(mats.darkMetal, placePanel(bolt, sx, 20.4, sz));
    }
  }

  // Bisel frontal grafito
  const pBezel = extruirY(rectRedondeado(120, 152, 8), 8, 1.8, 2, 12);
  col.add(mats.darkMetal, placePanel(pBezel, 0, -11, 0));

  // Pantalla panorámica superior (sin texto ni logotipos)
  const scr = cajaRedondeada(98, 4, 60, 2.5, 2);
  col.add(mats.screenPanel, placePanel(scr, 0, -14.5, 34));

  // Trazos gráficos geométricos sutiles de interfaz CNC en la pantalla
  for (let i = 0; i < 3; i++) {
    const bar = cajaRedondeada(38 + i * 12, 2.0, 4.0, 0.5, 1);
    col.add(mats.screenTrace, placePanel(bar, -20 + i * 6, -16.6, 48 - i * 11));
  }
  const graphLine = cajaRedondeada(72, 2.0, 2.5, 0.4, 1);
  col.add(mats.tealAccent, placePanel(graphLine, 0, -16.6, 16));

  // Matriz compacta de teclas 3x3
  for (let row = 0; row < 3; row++) {
    for (let c = 0; c < 3; c++) {
      const btn = cajaRedondeada(14, 5.5, 11, 2.0, 1);
      const isAcc = (row + c) % 3 === 0;
      col.add(isAcc ? mats.bodyAccent : mats.castIronDark, placePanel(btn, -30 + c * 18, -15.5, -14 - row * 16));
    }
  }

  // Dial / rueda MPG a la derecha de las teclas
  const dial = cilindro(15, 16, 10, "y", 22);
  col.add(mats.darkMetal, placePanel(dial, 36, -18, -22));
  const dialRing = cilindro(15.4, 15.4, 3.0, "y", 22);
  col.add(mats.groundSteel, placePanel(dialRing, 36, -22.5, -22));

  // Botón verde marcha y seta roja de parada de emergencia con collar ámbar
  const startBtn = cajaRedondeada(16, 6.5, 12, 2.0, 1);
  col.add(mats.greenAccent, placePanel(startBtn, -36, -16.0, -60));

  const eCollar = cilindro(12.5, 12.5, 3.5, "y", 20);
  col.add(mats.amberAccent, placePanel(eCollar, -4, -15.8, -60));
  const eStem = cilindro(5.5, 5.5, 8, "y", 16);
  col.add(mats.darkMetal, placePanel(eStem, -4, -19.5, -60));
  const eHead = cilindro(10.5, 8.8, 7, "y", 20);
  col.add(mats.redAccent, placePanel(eHead, -4, -24.5, -60));

  // Pequeño piloto azul petróleo en la parte superior del brazo
  const led = cajaRedondeada(34, 6, 4.5, 1.0, 1);
  col.add(mats.tealAccent, placePanel(led, 0, -15.5, 70));

  return col.buildGroup("base", [0, 0, 0]);
}

// ============================================================================
// 2. VISE (mordaza autocentrante fija a la mesa, apoyo pieza en z = 0, todo z <= 0)
// ============================================================================
function buildVise(mats) {
  const col = crearColector();
  const zBot = D.zTableTop - D.zSupport; // -75.0 (descansa exacto sobre la mesa)

  // --- 2.1 Base de fundición oscura escalonada (zLocal = -75..-26) ---
  const baseBody = cajaRedondeada(D.viseHalfW * 2, D.viseHalfL * 2 + 12, 48, 3.5, 2);
  baseBody.translate(0, 0, zBot + 24);
  col.add(mats.castIron, baseBody);

  // Franja lateral sutil de acento azul petróleo (familia torno/)
  for (const sx of [-1, 1]) {
    const strip = cajaRedondeada(3.0, D.viseHalfL * 1.72, 6.0, 0.8, 1);
    strip.translate(sx * (D.viseHalfW + 0.6), 0, zBot + 36);
    col.add(mats.tealAccent, strip);
  }

  // Orejetas de fijación con bridas T clavadas en las ranuras en T de la mesa (y = ±64, ±128)
  for (const sx of [-1, 1]) {
    for (const sy of [-64, 64]) {
      const ear = cajaRedondeada(26, 30, 14, 2.0, 1);
      ear.translate(sx * (D.viseHalfW + 10), sy, zBot + 7);
      col.add(mats.castIronDark, ear);
      addBridaMordaza(col, mats, sx * (D.viseHalfW + 12), sy, zBot);
    }
  }

  // --- 2.2 Cama / guías superiores de acero rectificado (cima EXACTA en zLocal = 0.0) ---
  // Dos bancadas paralelas separadas por el canal central del husillo (x ∈ [-13, 13])
  for (const sx of [-1, 1]) {
    const railW = D.viseHalfW - 13;
    const deck = cajaRedondeada(railW, D.viseHalfL * 2, 27.6, 1.2, 2);
    deck.translate(sx * (13 + railW / 2), 0, -14.0); // top = -0.2 (holgura limpia, nunca pasa z=0)
    col.add(mats.groundSteel, deck);

    // Ranura guía escalonada inferior lateral donde se lee la precisión de mecanizado
    const step = cajaRedondeada(railW + 4, D.viseHalfL * 2 + 4, 8, 1.0, 1);
    step.translate(sx * (13 + railW / 2 + 1), 0, -27);
    col.add(mats.darkMetal, step);
  }

  // Placa de apoyo superior central delantera y trasera que remata z = 0
  for (const sy of [-1, 1]) {
    const endCap = cajaRedondeada(28, 10, 26, 1.0, 1);
    endCap.translate(0, sy * (D.viseHalfL - 4), -13.2);
    col.add(mats.darkMetal, endCap);
  }

  // Dos pasadores de referencia rectificados en las esquinas delanteras/traseras (z <= -0.1)
  for (const sx of [-48, 48]) {
    for (const sy of [-114, 114]) {
      const dowelOuter = cilindro(3.8, 3.8, 0.8, "z", 12);
      dowelOuter.translate(sx, sy, -0.5);
      col.add(mats.darkMetal, dowelOuter);
      const dowelPin = cilindro(2.2, 2.2, 0.9, "z", 12);
      dowelPin.translate(sx, sy, -0.45);
      col.add(mats.groundSteel, dowelPin);
    }
  }

  // Fondo oscuro del canal central del husillo de centrado
  const chFloor = cajaRedondeada(27, D.viseHalfL * 2 - 12, 8, 1.0, 1);
  chFloor.translate(0, 0, -32);
  col.add(mats.castIronDark, chFloor);

  // Bloque central de apoyo (cojinete axial del husillo izq/der)
  const centerBlk = cajaRedondeada(25, 16, 20, 1.2, 1);
  centerBlk.translate(0, 0, -16);
  col.add(mats.darkMetal, centerBlk);

  // Husillo trapecial de centrado visible dentro del canal
  addHusilloBolasEje(col, mats, {
    axis: "y",
    start: -D.viseHalfL + 8,
    end: D.viseHalfL - 8,
    cx: 0,
    cz: -18,
    rCore: 6.2,
    rCrest: 8.2,
    pitch: 6.0,
  });

  // Cuadradillo / hexágono de accionamiento en la frente (-Y) para la llave de mordaza
  const collarF = cilindro(11.5, 11.5, 6, "y", 20);
  collarF.translate(0, -D.viseHalfL - 5, -18);
  col.add(mats.groundSteel, collarF);

  const hexDrive = cilindro(8.2, 8.2, 12, "y", 6);
  hexDrive.translate(0, -D.viseHalfL - 12, -18);
  col.add(mats.darkMetal, hexDrive);

  return col.buildGroup("vise", [0, 0, D.zSupport]);
}

// ============================================================================
// 3. JAW (UNA mordaza móvil: agarre en y = 0, cuerpo hacia +Y, z <= 18)
// ============================================================================
function buildJaw(mats) {
  const col = crearColector();

  // Perfil lateral YZ (shape.x -> Y, shape.y -> Z) extruido a lo largo de X
  // Aseguramos cara de agarre EXACTAMENTE en y = 0 y cima estrictamente <= 17.8
  const prof = new THREE.Shape();
  prof.moveTo(0.25, 0.25);
  prof.lineTo(D.jawLen - 0.5, 0.25);
  prof.lineTo(D.jawLen - 0.5, 11.2);
  prof.lineTo(29.0, 11.8);
  prof.lineTo(25.0, D.jawH - 0.6);
  prof.lineTo(0.8, D.jawH - 0.6);
  prof.lineTo(0.25, D.jawH - 1.2);
  prof.closePath();

  const bodyGeo = extruirX(prof, D.jawHalfW * 2, 0.25, 1, 4);
  bodyGeo.computeBoundingBox();
  // Alinear exactamente min.y = 0.0 y min.z >= 0.05 (cero Z-fighting contra vise)
  bodyGeo.translate(0, -bodyGeo.boundingBox.min.y, 0.05 - bodyGeo.boundingBox.min.z);
  col.add(mats.jawSteel, bodyGeo);

  // Placa de agarre endurecida en la cara delantera (y = 0..4.2), con dientes sutiles
  const facePlate = cajaRedondeada(D.jawHalfW * 2 - 4, 4.0, 16.4, 0.35, 1);
  facePlate.translate(0, 2.0, 9.0);
  col.add(mats.groundSteel, facePlate);

  // Ranuras horizontales de agarre en la cara y = 0 (muescas muy finas)
  for (const gz of [4.5, 8.8, 13.2]) {
    const groove = cajaRedondeada(D.jawHalfW * 2 - 6, 0.6, 1.3, 0.1, 1);
    groove.translate(0, 0.3, gz);
    col.add(mats.darkMetal, groove);
  }

  // Dos tornillos Allen embutidos con avellanado brillante en el lomo superior (estrictamente z <= 17.85)
  // Nota: el cuerpo extruido de la mordaza sube hasta ~17.50 mm tras compensar min.z = 0.05
  for (const sx of [-36, 36]) {
    const cbTop = cilindro(5.8, 5.8, 0.45, "z", 16);
    cbTop.translate(sx, 13.5, 17.35);
    col.add(mats.groundSteel, cbTop);
    const hdTop = cilindro(4.2, 4.2, 0.45, "z", 14);
    hdTop.translate(sx, 13.5, 17.46);
    col.add(mats.darkMetal, hdTop);
    const hxTop = cilindro(2.0, 2.0, 0.35, "z", 6);
    hxTop.translate(sx, 13.5, 17.60);
    col.add(mats.castIronDark, hxTop);

    const cbBack = cilindro(4.8, 4.8, 0.5, "z", 14);
    cbBack.translate(sx, 34.5, 11.45);
    col.add(mats.groundSteel, cbBack);
    const hdBack = cilindro(3.3, 3.3, 0.55, "z", 14);
    hdBack.translate(sx, 34.5, 11.58);
    col.add(mats.darkMetal, hdBack);
  }

  // Muescas verticales de agarre muy sutiles en la cara delantera (y >= 0.05)
  for (let gx = -52; gx <= 52; gx += 13) {
    const vGroove = cajaRedondeada(1.0, 0.5, 14.0, 0.1, 1);
    vGroove.translate(gx, 0.3, 9.0);
    col.add(mats.darkMetal, vGroove);
  }

  // Lengüeta guía inferior que entra en el canal central de la mordaza fija (zLocal = -15..0)
  const tenon = cajaRedondeada(21.0, 28.0, 15.0, 0.6, 1);
  tenon.translate(0, 20.0, -7.4);
  col.add(mats.darkMetal, tenon);

  return col.buildGroup("jaw", [0, 0, D.zSupport]);
}

// ============================================================================
// 4. GANTRY (puente con columnas esculpidas, patines Y, guías X, husillo X, cadenas)
// ============================================================================
function buildGantry(mats) {
  const col = crearColector();
  const z0 = D.zSupport;
  const zRailTop = D.zYRailBase + D.yRailH - z0; // 212 - 250 = -38.0
  const zBridgeBot = D.bridgeZBot - z0;          // 138
  const zBridgeTop = D.bridgeZTop - z0;          // 326

  // --- 4.1 Columnas laterales esculpidas y patines lineales Y ---
  for (const sx of [-1, 1]) {
    const xIn = sx * D.colInnerX;
    const xOut = sx * D.colOuterX;
    const xMid = (xIn + xOut) / 2;
    const colW = D.colOuterX - D.colInnerX; // 60 mm

    // Dos patines lineales HGR por columna (siempre sobre guía Y en [-110, 110])
    // Cima exacta de los patines: cz + height = -56 + 24 = -32.0 (zWorld = 218.0)
    const zPatinTop = D.zYRailBase - z0 + 2 + 24; // -32.0
    for (const py of [90, 180]) {
      addPatinLineal(col, mats, {
        axis: "y",
        topDir: "+z",
        cx: sx * D.yRailX,
        cy: py,
        cz: D.zYRailBase - z0 + 2,
        length: 56,
        width: 46,
        height: 24,
      });
    }

    // Zócalo / zapata de fundición apoyado SÓLIDO y al ras sobre los patines (-32.4..-4.0)
    const footPad = cajaRedondeada(colW + 4, 152, 28.4, 3.0, 2);
    footPad.translate(xMid, 135, zPatinTop + 13.8);
    col.add(mats.castIronDark, footPad);

    // Brazo/tuerca de husillo de bolas Y integrado monolíticamente al zócalo de la columna
    const nutX = sx * D.yScrewX;
    const nutZ = D.zYScrew - z0; // -64
    const nutBlk = cajaRedondeada(34, 42, 34, 2.5, 2);
    nutBlk.translate(nutX, 135, nutZ);
    col.add(mats.darkMetal, nutBlk);
    const nutBridge = cajaRedondeada(44, 44, 54, 2.5, 2);
    nutBridge.translate(sx * 246, 135, nutZ + 32);
    col.add(mats.castIronDark, nutBridge);

    // Perfil lateral esculpido de la columna (arranca sólido dentro del footPad en z = -10!)
    const colProf = new THREE.Shape();
    colProf.moveTo(62, zPatinTop + 20);
    colProf.lineTo(208, zPatinTop + 20);
    colProf.lineTo(208, zBridgeTop + 14);
    colProf.lineTo(140, zBridgeTop + 14);
    colProf.lineTo(126, zBridgeTop - 16);
    colProf.lineTo(120, zBridgeBot + 18);
    colProf.quadraticCurveTo(96, zBridgeBot - 16, 62, zPatinTop + 56);
    colProf.closePath();

    const colGeo = extruirX(colProf, colW - 8, 2.5, 2, 10);
    colGeo.translate(xMid, 0, 0);
    col.add(mats.castIron, colGeo);

    // Carenado lateral exterior dos tonos (gris claro cálido + franja azul petróleo)
    const fairProf = new THREE.Shape();
    fairProf.moveTo(74, zPatinTop + 34);
    fairProf.lineTo(198, zPatinTop + 34);
    fairProf.lineTo(198, zBridgeTop + 4);
    fairProf.lineTo(146, zBridgeTop + 4);
    fairProf.lineTo(132, zBridgeBot + 10);
    fairProf.quadraticCurveTo(106, zBridgeBot - 14, 74, zPatinTop + 68);
    fairProf.closePath();

    const fairGeo = extruirX(fairProf, 10, 2.0, 2, 10);
    fairGeo.translate(xOut + sx * 1.5, 0, 0);
    col.add(mats.bodyPrimary, fairGeo);

    // Panel secundario remetido y franja acento vertical/diagonal
    const inset = cajaRedondeada(4.5, 58, 198, 2.0, 1);
    inset.translate(xOut + sx * 6.8, 166, 186);
    col.add(mats.bodySecondary, inset);

    const accent = cajaRedondeada(4.5, 8, 184, 1.0, 1);
    accent.translate(xOut + sx * 7.2, 132, 192);
    col.add(mats.tealAccent, accent);

    // Tornillos de anclaje visibles en la base de cada columna (sobre el footPad)
    for (const ty of [78, 135, 192]) {
      addTornilloAllen(col, mats, xMid + sx * 14, ty, zPatinTop + 28, "z", 3.4, 2.0, 1);
    }

    // Cartela / nervio triangular interior que une columna con cara inferior del puente
    const gusProf = new THREE.Shape();
    gusProf.moveTo(-4, zBridgeBot - 48);
    gusProf.lineTo(-4, zBridgeBot + 8);
    gusProf.lineTo(44, zBridgeBot + 8);
    gusProf.closePath();
    const gusGeo = extruirY(gusProf, 54, 1.2, 1, 4);
    if (sx > 0) gusGeo.rotateZ(Math.PI);
    gusGeo.translate(xIn, 176, 0);
    col.add(mats.castIronDark, gusGeo);
  }

  // --- 4.2 Viga puente rígida de fundición nervada ---
  const bridgeLen = D.colInnerX * 2 + 24; // solapa limpiamente en ambas columnas
  const bridgeD = D.bridgeYBack - D.bridgeYFront; // 64 mm
  const bridgeH = zBridgeTop - zBridgeBot;        // 188 mm
  const bridgeYC = (D.bridgeYFront + D.bridgeYBack) / 2;
  const bridgeZC = (zBridgeBot + zBridgeTop) / 2;

  // Alma principal con escalones de rigidez (no es una viga lisa)
  const beamProf = new THREE.Shape();
  beamProf.moveTo(D.bridgeYFront, zBridgeBot + 8);
  beamProf.lineTo(D.bridgeYFront + 8, zBridgeBot);
  beamProf.lineTo(D.bridgeYBack - 6, zBridgeBot);
  beamProf.lineTo(D.bridgeYBack, zBridgeBot + 14);
  beamProf.lineTo(D.bridgeYBack, zBridgeTop - 14);
  beamProf.lineTo(D.bridgeYBack - 6, zBridgeTop);
  beamProf.lineTo(D.bridgeYFront + 8, zBridgeTop);
  beamProf.lineTo(D.bridgeYFront, zBridgeTop - 8);
  beamProf.closePath();
  const beamGeo = extruirX(beamProf, bridgeLen, 1.6, 2, 8);
  col.add(mats.castIron, beamGeo);

  // Nervios verticales y diagonales en la espalda (+Y) del puente (vistos en vista trasera)
  for (let rx = -210; rx <= 210; rx += 70) {
    const vRib = cajaRedondeada(14, 16, bridgeH - 22, 1.6, 1);
    vRib.translate(rx, D.bridgeYBack + 6, bridgeZC);
    col.add(mats.castIronDark, vRib);
  }
  // Cierre horizontal superior e inferior trasero
  for (const rz of [zBridgeBot + 14, zBridgeTop - 14]) {
    const hRib = cajaRedondeada(bridgeLen - 16, 22, 18, 2.0, 1);
    hRib.translate(0, D.bridgeYBack + 8, rz);
    col.add(mats.castIronDark, hRib);
  }
  // Nervios diagonales tipo celosía entre los nervios verticales traseros (encajados al ras)
  for (let i = -3; i < 3; i++) {
    const rx = (i + 0.5) * 70;
    const dRib = cajaRedondeada(9.5, 11, 148, 1.2, 1);
    dRib.rotateY(i % 2 === 0 ? 0.42 : -0.42);
    dRib.translate(rx, D.bridgeYBack + 4, bridgeZC);
    col.add(mats.castIron, dRib);
  }

  // Tapa superior bicolor elegante del puente
  const topCap = cajaRedondeada(D.colOuterX * 2 + 8, bridgeD + 22, 12, 3.0, 2);
  topCap.translate(0, bridgeYC + 6, zBridgeTop + 6);
  col.add(mats.bodySecondary, topCap);

  // Franja azul petróleo frontal a lo largo de la arista superior del puente
  const bStripe = cajaRedondeada(D.colOuterX * 2 + 4, 4.0, 6.0, 1.0, 1);
  bStripe.translate(0, D.bridgeYFront + 2, zBridgeTop + 8);
  col.add(mats.tealAccent, bStripe);

  // --- 4.3 Dos guías lineales HGR del eje X y husillo de bolas X ---
  for (const rzWorld of [D.xRailZLow, D.xRailZHigh]) {
    const rz = rzWorld - z0;
    addGuiaLinealHGR(col, mats, {
      axis: "x",
      topDir: "-y",
      start: D.xRailStart,
      end: D.xRailEnd,
      cy: D.bridgeYFront,
      cz: rz,
      width: 22,
      height: D.xRailH,
      boltStep: 42,
    });
  }

  const xScrewZ = D.zXScrew - z0;
  addHusilloBolasEje(col, mats, {
    axis: "x",
    start: D.xRailStart,
    end: D.xRailEnd,
    cy: D.yXScrew,
    cz: xScrewZ,
    rCore: 6.8,
    rCrest: 8.6,
    pitch: 7.5,
  });

  // Soportes de rodamiento izquierdo y derecho del husillo X + servo motor X en lado derecho
  for (const sx of [-1, 1]) {
    const blk = cajaRedondeada(20, 34, 34, 2.5, 2);
    blk.translate(sx * 248, D.yXScrew + 6, xScrewZ);
    col.add(mats.darkMetal, blk);
  }
  // Campana adaptadora escalonada entre la columna derecha y el servomotor X
  const xBell = cajaRedondeada(18, 52, 52, 3.0, 2);
  xBell.translate(309, D.yXScrew, xScrewZ);
  col.add(mats.castIronDark, xBell);
  const xCollar = cilindro(18, 21, 12, "x", 20);
  xCollar.translate(317, D.yXScrew, xScrewZ);
  col.add(mats.darkMetal, xCollar);
  addServoMotor(col, mats, {
    axis: "x",
    dir: 1,
    cx: 320,
    cy: D.yXScrew,
    cz: xScrewZ,
    radius: 22,
    length: 60,
    flangeSize: 48,
  });
  // Brida de acoplamiento atravesando la columna derecha
  const xShaft = cilindro(9, 9, 64, "x", 16);
  xShaft.translate(278, D.yXScrew, xScrewZ);
  col.add(mats.darkMetal, xShaft);

  // --- 4.4 Bandeja y cadena portacables superior plegada del eje X ---
  const xTrough = cajaRedondeada(460, 32, 4, 1.0, 1);
  xTrough.translate(0, bridgeYC + 6, zBridgeTop + 14);
  col.add(mats.castIronDark, xTrough);
  // Reborde guía trasero bajo para enmarcar la canaleta de la cadena X sin taparla
  const xBackRail = cajaRedondeada(460, 4, 18, 1.0, 1);
  xBackRail.translate(0, bridgeYC + 22, zBridgeTop + 22);
  col.add(mats.castIronDark, xBackRail);
  addCadenaPortacables(col, mats, {
    axis: "x",
    start: -210,
    end: 95,
    cy: bridgeYC + 6,
    cz: zBridgeTop + 23,
    width: 24,
    linkH: 13,
    pitch: 17,
    loopDir: 1,
    returnLen: 140,
  });

  // --- 4.5 Brazo de arrastre sólido hacia la canaleta Y derecha ---
  const yDragH = cajaRedondeada(34, 28, 12, 2.0, 1);
  yDragH.translate(318, 135, -20);
  col.add(mats.darkMetal, yDragH);
  const yDragV = cajaRedondeada(14, 26, 62, 2.0, 1);
  yDragV.translate(332, 135, -50);
  col.add(mats.castIronDark, yDragV);
  const yDragFoot = cajaRedondeada(26, 28, 12, 1.5, 1);
  yDragFoot.translate(332, 135, -80);
  col.add(mats.darkMetal, yDragFoot);

  return col.buildGroup("gantry", [0, 0, z0]);
}

// ============================================================================
// 5. SADDLE (carro X con patines, guías verticales Z, husillo Z y servo Z)
// ============================================================================
function buildSaddle(mats) {
  const col = crearColector();
  const z0 = D.zSupport;
  const zBot = D.bridgeZBot - z0; // 138
  const zTop = D.zRailEnd - z0 + 4; // 400 (world 650)

  // --- 5.1 Cuatro patines lineales X en la cara trasera (112..128) ---
  for (const px of [-36, 36]) {
    for (const pzWorld of [D.xRailZLow, D.xRailZHigh]) {
      addPatinLineal(col, mats, {
        axis: "x",
        topDir: "-y",
        cx: px,
        cy: D.bridgeYFront - 2, // abraza el raíl HGR
        cz: pzWorld - z0,
        length: 48,
        width: 36,
        height: 30,
      });
    }
  }

  // Bloque tuerca del husillo X en la cara trasera
  const xNut = cajaRedondeada(36, 28, 32, 2.5, 2);
  xNut.translate(0, D.yXScrew - 6, D.zXScrew - z0);
  col.add(mats.darkMetal, xNut);

  // --- 5.2 Cuerpo principal del carro (x ∈ [-58, 58], y ∈ [88, 112], z ∈ [138, 400]) ---
  const bodyH = zTop - zBot;
  const body = cajaRedondeada(116, D.saddleYBack - D.saddleYFront, bodyH, 3.5, 2);
  body.translate(0, (D.saddleYFront + D.saddleYBack) / 2, (zBot + zTop) / 2);
  col.add(mats.castIron, body);

  // Placa de refuerzo lateral gris claro cálido en ambos costados
  for (const sx of [-1, 1]) {
    const cheek = cajaRedondeada(5, 22, bodyH - 24, 1.5, 1);
    cheek.translate(sx * 59, (D.saddleYFront + D.saddleYBack) / 2, (zBot + zTop) / 2);
    col.add(mats.bodyPrimary, cheek);
  }

  // Brida superior que sostiene el servomotor Z
  const topFlange = cajaRedondeada(106, 56, 12, 2.5, 2);
  topFlange.translate(0, 98, zTop + 6);
  col.add(mats.castIronDark, topFlange);

  // Tapa frontal inferior estilizada entre las guías Z
  const zLowCap = cajaRedondeada(44, 16, 14, 2.0, 1);
  zLowCap.translate(0, D.zScrewY + 6, D.zRailStart - z0 + 6);
  col.add(mats.darkMetal, zLowCap);

  // --- 5.3 Dos guías lineales verticales Z y husillo de bolas Z ---
  for (const sx of [-1, 1]) {
    addGuiaLinealHGR(col, mats, {
      axis: "z",
      topDir: "-y",
      start: D.zRailStart - z0,
      end: D.zRailEnd - z0,
      cx: sx * D.zRailX,
      cy: D.saddleYFront,
      width: 18,
      height: D.zRailH,
      boltStep: 42,
    });
  }

  addHusilloBolasEje(col, mats, {
    axis: "z",
    start: D.zRailStart - z0 + 10,
    end: D.zRailEnd - z0 - 4,
    cx: 0,
    cy: D.zScrewY,
    rCore: 6.4,
    rCrest: 8.2,
    pitch: 7.5,
  });

  // --- 5.4 Servo motor vertical del eje Z en la cima del carro ---
  // Centrado en y = 100 para despejar holgadamente el cabezal (y <= 56) en z = 220
  addServoMotor(col, mats, {
    axis: "z",
    dir: 1,
    cx: 0,
    cy: 100,
    cz: zTop + 12,
    radius: 23,
    length: 70,
    flangeSize: 52,
  });

  return col.buildGroup("saddle", [0, 0, z0]);
}

// ============================================================================
// 6. SPINDLE (cabezal Z, patines Z, motor husillo, refrigeración Loc-Line)
//    Todo estrictamente zLocal >= 12!
// ============================================================================
function buildSpindle(mats) {
  const col = crearColector();

  // --- 6.1 Cuatro patines verticales Z (zLocal = 82..166 -> 100% en guías en z=[62..220]) ---
  for (const sx of [-1, 1]) {
    for (const pz of [100, 148]) {
      addPatinLineal(col, mats, {
        axis: "z",
        topDir: "-y",
        cx: sx * D.zRailX,
        cy: D.saddleYFront - 2,
        cz: pz,
        length: 36,
        width: 30,
        height: 30,
      });
    }
  }

  // Tuerca del husillo de bolas Z
  const zNut = cajaRedondeada(30, 26, 28, 2.5, 2);
  zNut.translate(0, D.zScrewY - 4, 124);
  col.add(mats.darkMetal, zNut);

  // --- 6.2 Placa Z trasera y abrazadera estructural esculpida del husillo ---
  const backPlate = cajaRedondeada(108, 16, 152, 3.0, 2);
  backPlate.translate(0, 50, 126);
  col.add(mats.castIron, backPlate);

  // Abrazadera/soporte esculpido bicolor que envuelve el cartucho del husillo
  const clamp = cajaRedondeada(104, 62, 118, 10.0, 3);
  clamp.translate(0, 18, 124);
  col.add(mats.bodyPrimary, clamp);

  // Collar inferior de apriete partido de fundición oscura (aspecto industrial real)
  const lowerClamp = cajaRedondeada(92, 68, 22, 5.0, 2);
  lowerClamp.translate(0, 12, 86);
  col.add(mats.castIron, lowerClamp);
  const splitSlot = cajaRedondeada(4.0, 26, 24, 0.5, 1);
  splitSlot.translate(0, -14, 86);
  col.add(mats.darkMetal, splitSlot);

  // Carenado frontal superior redondeado en segundo tono integrado al barril
  const frontShroud = cilindro(43.0, 44.0, 102, "z", 32);
  frontShroud.translate(0, 0, 140);
  col.add(mats.bodySecondary, frontShroud);

  // Franja lateral azul petróleo y tornillos de la abrazadera del husillo
  for (const sx of [-1, 1]) {
    const stripe = cajaRedondeada(3.5, 42, 84, 1.0, 1);
    stripe.translate(sx * 52.5, 16, 136);
    col.add(mats.tealAccent, stripe);

    for (const bz of [108, 138, 168]) {
      addTornilloAllen(col, mats, sx * 42, -13, bz, "y", 3.0, 1.6, -1);
    }
    // Tornillo de apriete lateral del collar partido inferior
    addTornilloAllen(col, mats, sx * 46, -12, 86, "x", 3.2, 2.0, sx);
  }

  // --- 6.3 Cartucho del husillo de alta velocidad (eje exacto en x=0, y=0) ---
  // Nariz inferior con laberinto escalonado empezando en zLocal = 29.0 (abraza BT30 sin hueco!)
  const nosePts = [
    [16.2, 29.2],
    [25.5, 29.2],
    [27.5, 31.8],
    [27.5, 44.0],
    [32.0, 46.5],
    [32.0, 62.0],
    [36.5, 65.0],
    [36.5, 80.0],
    [0.0, 80.0],
    [0.0, 42.0],
    [16.2, 42.0],
  ];
  col.add(mats.chuckSteel, revolucionZ(nosePts, 40));

  // Collarín oscuro anodizado y anillo de luz LED sutil alrededor de la nariz
  const collarDark = cilindro(37.2, 37.2, 10, "z", 36);
  collarDark.translate(0, 0, 66);
  col.add(mats.darkMetal, collarDark);

  const ledRing = new THREE.TorusGeometry(30.5, 1.8, 8, 32);
  ledRing.translate(0, 0, 45.0);
  col.add(mats.tealAccent, ledRing);

  // Cuerpo cilíndrico principal del husillo con aletas de refrigeración
  const core = cilindro(38.0, 38.0, 178, "z", 36);
  core.translate(0, 0, 168);
  col.add(mats.darkMetal, core);
  for (let fz = 190; fz <= 252; fz += 10) {
    const fin = cilindro(43.5, 43.5, 4.0, "z", 32);
    fin.translate(0, 0, fz);
    col.add(mats.bodyAccent, fin);
  }

  // Cabezal superior del motor / ventilador y caja de conexiones
  const topCap = cilindro(40.0, 42.5, 28, "z", 32);
  topCap.translate(0, 0, 272);
  col.add(mats.bodySecondary, topCap);

  const topLid = cilindro(36.0, 38.0, 8, "z", 28);
  topLid.translate(0, 0, 288);
  col.add(mats.darkMetal, topLid);

  // Racores superiores de agua/aire de refrigeración del husillo
  for (const sx of [-1, 1]) {
    const fit = cilindro(4.5, 4.5, 10, "z", 12);
    fit.translate(sx * 18, 22, 289);
    col.add(mats.brassNozzle, fit);
  }

  // Cable corrugado umbilical curvándose limpiamente desde el cabezal hacia la cadena del puente
  const umb = tuboCurvo([
    [18, 22, 294],
    [22, 46, 308],
    [16, 76, 298],
    [8, 92, 266],
  ], 5.2, 18, 10);
  col.add(mats.rubber, umb);

  // --- 6.4 Dos mangueras articuladas Loc-Line de refrigerante (enmarcan la pinza sin taparla) ---
  for (const sx of [-1, 1]) {
    const mount = cajaRedondeada(14, 18, 15, 1.8, 1);
    mount.translate(sx * 43, 2, 76);
    col.add(mats.darkMetal, mount);

    addMangueraLocLine(
      col,
      mats,
      [
        [sx * 44, -2, 69],
        [sx * 58, -16, 58],
        [sx * 56, -32, 42],
        [sx * 40, -24, 30],
      ],
      { rStart: 4.5, rEnd: 3.1, segCount: 9 }
    );
  }

  return col.buildGroup("spindle", [0, 0, D.zSupport]);
}

// ============================================================================
// 7. HOLDER (portaherramientas BT30 + pinza ER25 y tuerca; cara inf. z = 0)
// ============================================================================
function buildHolder(mats) {
  const col = crearColector();
  addPortaherramientasER25(col, mats);
  return col.buildGroup("holder", [0, 0, D.zSupport]);
}

// ============================================================================
// Ensamblado y exportación GLB
// ============================================================================
const mats = crearMaterialesFresadora();
const scene = new THREE.Scene();

const nodes = [
  buildBase(mats),
  buildVise(mats),
  buildJaw(mats),
  buildGantry(mats),
  buildSaddle(mats),
  buildSpindle(mats),
  buildHolder(mats),
];
for (const n of nodes) scene.add(n);

let tris = 0;
let meshes = 0;
const matSet = new Set();
scene.traverse((o) => {
  if (o.isMesh) {
    meshes++;
    matSet.add(o.material.name);
    tris += (o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count) / 3;
  }
});

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
console.log(
  `Exportado ${OUT_GLB}: ${(bytes / 1024).toFixed(1)} KB | ${Math.round(tris)} triángulos | ${meshes} mallas | ${matSet.size} materiales`
);
