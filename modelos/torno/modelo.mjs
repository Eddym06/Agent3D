// torno/modelo.mjs
// Genera torno/modelo.glb: torno CNC compacto de bancada abierta para Agent3D.
// Ejecutar desde la raíz con: node torno/modelo.mjs

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  crearColector,
  exportarGLB,
  rectRedondeado,
  huecoRectRedondeado,
} from "../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";
import {
  crearMaterialesTorno,
  revolucionX,
  extruirX,
  extruirY,
  extruirZ,
  cilindro,
  cajaRedondeada,
  addTornilloAllen,
  addGuiaV,
  addGuiaPlana,
  addHusilloBolas,
  addVolante,
  addPalanca,
  addMangueraLocLine,
  buildSectorPlato,
  addPlaquitaYPortaherramientas,
  addRejillaVentilacion,
  buildCuerpoBancada,
  tuboCurvo,
} from "./piezas.mjs";

const __dir = dirname(fileURLToPath(import.meta.url));
const OUT_GLB = join(__dir, "modelo.glb");

// ============================================================================
// Cotas principales nombradas (mm, Z arriba, frente en -Y, eje husillo en X)
// ============================================================================
const D = {
  // Eje de giro y niveles verticales
  zAxis: 300,
  zWaysTop: 160,        // Altura de la cima de las guías (vuelo sobre bancada = 280 mm)
  zTrayFloor: 98,       // Fondo de la bandeja de virutas
  zTrayFrontLip: 120,   // Borde delantero bajo para despejar visualmente las guías y carro
  zCabinetBot: 16,      // Sobre las patas niveladoras (suelo en z = 0)

  // Posiciones de las 4 guías (dos V exteriores, dos planas interiores)
  yWayFV: -108,
  yWayFF: -48,
  yWayRF: 52,
  yWayRV: 108,

  // Husillo de bolas (eje X)
  yBallscrew: -142,
  zBallscrew: 132,

  // Plato (160 mm nominal)
  chuckR: 79.5,
  chuckBoreR: 22.0,
  chuckBackX: -88,

  // Garras (en coordenadas locales de jaw, cara de agarre z = 0)
  jawMaxX: 23,
  jawMinX: -16,
  jawH: 46,

  // Bancada (en base)
  bedXStart: -15,
  bedXEnd: 800,
  headFrontX: -112,
  spindleNoseX: -93,    // 5 mm de holgura axial hasta chuckBackX = -88
  headBackX: -435,

  // Carro longitudinal (en carriage, origen en x=0 coincide con punta de cuchilla)
  saddleXMin: -4,
  saddleXMax: 78,
  saddleYMin: -202,
  saddleYMax: 126,

  // Contrapunto (en tail, origen en punta del punto giratorio)
  tailBaseXStart: 62,
  tailBaseXEnd: 150,
};

// ============================================================================
// 1. BASE (bancada, cabezal, motor, guías, bandeja, panel de control, patas)
// ============================================================================
function buildBase(mats) {
  const col = crearColector();

  // --- 1.1 Patas niveladoras de goma y acero (contacto exacto en z = 0) ---
  const footCoords = [
    [-405, -172], [-405, 152],
    [130, -172],  [130, 152],
    [735, -172],  [735, 152],
  ];
  for (const [fx, fy] of footCoords) {
    // Disco de goma inferior robusto (z = 0..9)
    const pad = cilindro(27, 30, 9, "z", 22);
    pad.translate(fx, fy, 4.5);
    col.add(mats.rubber, pad);
    // Collar metálico hexagonal (z = 9..14)
    const nut = cilindro(14.5, 14.5, 5, "z", 6);
    nut.translate(fx, fy, 11.5);
    col.add(mats.darkMetal, nut);
    // Vástago hacia el pedestal (z = 14..21)
    const stem = cilindro(8.5, 8.5, 7, "z", 12);
    stem.translate(fx, fy, 17.5);
    col.add(mats.groundSteel, stem);
  }

  // --- 1.2 Pedestal / armario inferior bicolor (z = 16..98) ---
  // Zócalo oscuro retraído (línea de sombra elegante en z = 16..28)
  const plinth = cajaRedondeada(1224, 356, 14, 4, 2);
  plinth.translate(170, -10, 23);
  col.add(mats.castIronDark, plinth);

  // Cuerpo principal gris claro cálido (z = 26..96)
  const cab = cajaRedondeada(1250, 382, 70, 7, 3);
  cab.translate(170, -10, 61);
  col.add(mats.bodyPrimary, cab);

  // Puertas delanteras empotradas (segundo tono gris cálido, juntas limpias sin letras)
  const doorSpecs = [
    { x: -245, w: 340 },
    { x: 170, w: 430 },
    { x: 585, w: 340 },
  ];
  for (const d of doorSpecs) {
    const panel = cajaRedondeada(d.w, 6, 52, 2.5, 2);
    panel.translate(d.x, -201.5, 61);
    col.add(mats.bodySecondary, panel);
    // Ranura de sombra vertical a los lados
    const trim = cajaRedondeada(d.w - 18, 2.4, 3.2, 0.8, 1);
    trim.translate(d.x, -204.2, 82);
    col.add(mats.darkMetal, trim);
    // Tirador minimalista horizontal
    const handle = cajaRedondeada(66, 9, 6.5, 2.0, 2);
    handle.translate(d.x, -208, 70);
    col.add(mats.bodyAccent, handle);
  }

  // Panel trasero limpio en segundo tono
  const rearPanel = cajaRedondeada(1190, 6, 50, 2.5, 2);
  rearPanel.translate(170, 181.5, 61);
  col.add(mats.bodySecondary, rearPanel);

  // Rejillas de ventilación laterales en el pedestal izquierdo (bajo el motor)
  addRejillaVentilacion(col, mats, {
    x: -456, y: -10, z: 60, width: 165, height: 42, count: 6, axis: "x", depth: 4,
  });

  // --- 1.3 Bandeja de virutas / refrigerante (abierta y baja al frente) ---
  // Base de la bandeja (z = 92..100)
  const trayFloor = cajaRedondeada(1272, 454, 10, 6, 2);
  trayFloor.translate(170, -10, 95);
  col.add(mats.castIronDark, trayFloor);

  // Acento azul petróleo discreto recorriendo el labio perimetral de la bandeja
  const stripeFront = cajaRedondeada(1264, 4, 5.5, 1.0, 1);
  stripeFront.translate(170, -238.5, 102);
  col.add(mats.tealAccent, stripeFront);
  const stripeBack = cajaRedondeada(1264, 4, 5.5, 1.0, 1);
  stripeBack.translate(170, 218.5, 102);
  col.add(mats.tealAccent, stripeBack);

  // Paredes perimetrales bajas de la bandeja (delantera y = -238, despeja delantal carro!)
  const lipFront = cajaRedondeada(1274, 14, 24, 4.5, 2);
  lipFront.translate(170, -234, 109);
  col.add(mats.bodyPrimary, lipFront);

  const lipLeft = cajaRedondeada(16, 454, 34, 4.5, 2);
  lipLeft.translate(-460, -10, 113);
  col.add(mats.bodyPrimary, lipLeft);

  const lipRight = cajaRedondeada(16, 454, 28, 4.5, 2);
  lipRight.translate(800, -10, 110);
  col.add(mats.bodyPrimary, lipRight);

  // Respaldo antisalpicaduras trasero BAJO (z = 100..226) inclinado hacia +Y para no tapar vistas!
  const splashProf = new THREE.Shape();
  splashProf.moveTo(196, 98);
  splashProf.lineTo(222, 98);
  splashProf.lineTo(240, 214);
  splashProf.quadraticCurveTo(241, 226, 228, 228);
  splashProf.lineTo(212, 228);
  splashProf.quadraticCurveTo(205, 227, 204, 216);
  splashProf.lineTo(188, 126);
  splashProf.closePath();
  const splashGeo = extruirX(splashProf, 1244, 1.5, 2, 10);
  splashGeo.translate(170, 0, 0);
  col.add(mats.bodySecondary, splashGeo);

  // Rejilla de desagüe de virutas en la canaleta delantera derecha (visible desde arriba y 3/4)
  const drainFrame = cajaRedondeada(112, 54, 3.2, 2, 1);
  drainFrame.translate(650, -184, 100.4);
  col.add(mats.darkMetal, drainFrame);
  for (let dx = -44; dx <= 44; dx += 11) {
    const bar = cajaRedondeada(4.0, 44, 2.2, 0.5, 1);
    bar.translate(650 + dx, -184, 102.2);
    col.add(mats.bodyAccent, bar);
  }

  // Remate superior oscuro del respaldo trasero y nervios de rigidez sutiles
  const splashTrim = cajaRedondeada(1240, 16, 6, 2, 1);
  splashTrim.translate(170, 220, 230);
  col.add(mats.bodyAccent, splashTrim);
  for (const sx of [60, 290, 520, 720]) {
    const rib = cajaRedondeada(14, 10, 114, 1.5, 1);
    rib.rotateX(-0.14);
    rib.translate(sx, 228, 166);
    col.add(mats.bodyPrimary, rib);
  }

  // --- 1.4 Bancada de fundición con costillas y guías prismáticas rectificadas ---
  // Pie izquierdo macizo bajo cabezal y escote del plato (x = -435..-10)
  const leftPedestal = cajaRedondeada(425, 266, 56, 4, 2);
  leftPedestal.translate(-222.5, 0, 126);
  col.add(mats.castIron, leftPedestal);

  // Escote de fundición bajo el plato (x = -95..-10, rebajado a z = 128 para amplio vuelo)
  const gapFloor = cajaRedondeada(90, 252, 28, 3, 2);
  gapFloor.translate(-52, 0, 114);
  col.add(mats.castIronDark, gapFloor);

  // Cuerpo principal de la bancada (x = -15..800, sección real tallada)
  const bedShape = buildCuerpoBancada({ zBot: 108, zTop: 148 });
  const bedGeo = extruirX(bedShape, D.bedXEnd - D.bedXStart, 0.8, 2, 8);
  bedGeo.translate((D.bedXStart + D.bedXEnd) / 2, 0, 0);
  col.add(mats.castIron, bedGeo);

  // Pata/apoyo derecho de fundición de la bancada
  const rightFoot = cajaRedondeada(106, 282, 28, 4, 2);
  rightFoot.translate(748, 0, 110);
  col.add(mats.castIron, rightFoot);

  // Costillas transversales diagonales visibles en el canal central de la bancada
  for (let rx = 25; rx <= 765; rx += 74) {
    const rib = cajaRedondeada(14, 72, 24, 1.5, 1);
    rib.rotateZ(0.32);
    rib.translate(rx, 2, 128);
    col.add(mats.castIronDark, rib);
  }

  // Cuatro guías rectificadas con cima exacta en z = 160.0
  addGuiaV(col, mats, {
    xStart: D.bedXStart, xEnd: D.bedXEnd, yCenter: D.yWayFV, zTop: D.zWaysTop,
    baseW: 28, topFlat: 4.4, height: 13.5,
  });
  addGuiaPlana(col, mats, {
    xStart: D.bedXStart, xEnd: D.bedXEnd, yCenter: D.yWayFF, zTop: D.zWaysTop,
    width: 30, height: 12.0,
  });
  addGuiaPlana(col, mats, {
    xStart: D.bedXStart, xEnd: D.bedXEnd, yCenter: D.yWayRF, zTop: D.zWaysTop,
    width: 30, height: 12.0,
  });
  addGuiaV(col, mats, {
    xStart: D.bedXStart, xEnd: D.bedXEnd, yCenter: D.yWayRV, zTop: D.zWaysTop,
    baseW: 28, topFlat: 4.4, height: 13.5,
  });

  // --- 1.5 Husillo de bolas, soportes y barra guía inferior ---
  addHusilloBolas(col, mats, {
    xStart: -15, xEnd: 745, y: D.yBallscrew, z: D.zBallscrew,
    rCore: 8.2, rCrest: 10.6, pitch: 8.0,
  });

  // Soporte izquierdo / caja de acoplamiento servo X (integrado en flanco del cabezal)
  const leftBlk = cajaRedondeada(74, 46, 46, 4, 2);
  leftBlk.translate(-52, D.yBallscrew, D.zBallscrew);
  col.add(mats.darkMetal, leftBlk);
  const leftFlange = cilindro(17, 17, 8, "x", 20);
  leftFlange.translate(-14, D.yBallscrew, D.zBallscrew);
  col.add(mats.bodyAccent, leftFlange);
  for (let i = 0; i < 4; i++) {
    const a = (i * Math.PI) / 2 + Math.PI / 4;
    addTornilloAllen(col, mats, -10, D.yBallscrew + Math.cos(a) * 12.5, D.zBallscrew + Math.sin(a) * 12.5, "x", 1.8, 1.0, 1);
  }

  // Bloque rodamiento derecho del husillo de bolas
  const rightBlk = cajaRedondeada(34, 42, 42, 3.5, 2);
  rightBlk.translate(756, D.yBallscrew, D.zBallscrew);
  col.add(mats.darkMetal, rightBlk);
  const rightCap = cilindro(14, 14, 8, "x", 18);
  rightCap.translate(775, D.yBallscrew, D.zBallscrew);
  col.add(mats.bodyAccent, rightCap);
  const lockNut = cilindro(11, 11, 10, "x", 6);
  lockNut.translate(781, D.yBallscrew, D.zBallscrew);
  col.add(mats.groundSteel, lockNut);

  // Pequeña consola frontal/soporte inferior que ancla el husillo a la bancada
  for (const bx of [-52, 756]) {
    const brk = cajaRedondeada(30, 32, 22, 2.5, 1);
    brk.translate(bx, D.yBallscrew + 22, D.zBallscrew - 12);
    col.add(mats.castIronDark, brk);
  }

  // Barra inferior de soporte/tensión para realismo de carro
  const feedRod = cilindro(5.5, 5.5, 760, "x", 16);
  feedRod.translate(365, -142, 110);
  col.add(mats.groundSteel, feedRod);

  // --- 1.6 Cabezal (fundición interior + envolvente curva bicolor) ---
  // Zócalo escalonado de fundición bajo el cabezal con tornillos de anclaje
  const hsFootFlange = cajaRedondeada(320, 316, 16, 4, 2);
  hsFootFlange.translate(-262, 0, 150);
  col.add(mats.castIronDark, hsFootFlange);
  for (const bx of [-396, -262, -128]) {
    addTornilloAllen(col, mats, bx, -148, 158, "z", 4.2, 2.4, 1);
    addTornilloAllen(col, mats, bx, 148, 158, "z", 4.2, 2.4, 1);
  }

  // Base estructural de fundición que abraza el eje
  const hsCoreShape = new THREE.Shape();
  hsCoreShape.moveTo(-148, 144);
  hsCoreShape.lineTo(148, 144);
  hsCoreShape.lineTo(142, 232);
  hsCoreShape.lineTo(138, 328);
  hsCoreShape.quadraticCurveTo(132, 412, 62, 422);
  hsCoreShape.lineTo(-68, 422);
  hsCoreShape.quadraticCurveTo(-132, 414, -140, 336);
  hsCoreShape.lineTo(-142, 232);
  hsCoreShape.closePath();
  const hsCore = extruirX(hsCoreShape, 270, 6, 3, 20);
  hsCore.translate(-262, 0, 0);
  col.add(mats.castIron, hsCore);

  // Carcasa curva superior bicolor (gris claro cálido)
  const hsShellShape = new THREE.Shape();
  hsShellShape.moveTo(-152, 232);
  hsShellShape.lineTo(-144, 340);
  hsShellShape.quadraticCurveTo(-134, 428, -56, 434);
  hsShellShape.lineTo(66, 434);
  hsShellShape.quadraticCurveTo(138, 426, 144, 336);
  hsShellShape.lineTo(150, 232);
  hsShellShape.lineTo(124, 232);
  hsShellShape.lineTo(120, 330);
  hsShellShape.quadraticCurveTo(116, 404, 52, 410);
  hsShellShape.lineTo(-48, 410);
  hsShellShape.quadraticCurveTo(-114, 404, -120, 332);
  hsShellShape.lineTo(-124, 232);
  hsShellShape.closePath();
  const hsShell = extruirX(hsShellShape, 286, 5, 3, 20);
  hsShell.translate(-266, 0, 0);
  col.add(mats.bodyPrimary, hsShell);

  // Moldura de transición lateral inferior (gris medio) bajo la franja acento
  const hsWaist = cajaRedondeada(286, 300, 12, 3, 2);
  hsWaist.translate(-266, 0, 226);
  col.add(mats.bodyAccent, hsWaist);

  // Tapa superior plana tipo bandeja porta-herramientas con reborde sutil
  const topRecess = cajaRedondeada(224, 152, 8, 3, 2);
  topRecess.translate(-268, 0, 434);
  col.add(mats.bodySecondary, topRecess);

  // Franja de acento en la frente y costado del cabezal
  const hsAccent = cajaRedondeada(290, 12, 6.5, 1.5, 1);
  hsAccent.translate(-266, -152, 238);
  col.add(mats.tealAccent, hsAccent);

  // Tornillos discretos en la cubierta izquierda de correas
  for (const [by, bz] of [
    [-92, 195], [-92, 340], [160, 195], [160, 320],
  ]) {
    addTornilloAllen(col, mats, -456, by, bz, "x", 3.0, 1.2, -1);
  }

  // Cubierta curva izquierda (caja de poleas y correas)
  const beltShape = new THREE.Shape();
  beltShape.moveTo(-78, 165);
  beltShape.lineTo(175, 165);
  beltShape.quadraticCurveTo(212, 168, 214, 238);
  beltShape.quadraticCurveTo(210, 340, 118, 355);
  beltShape.quadraticCurveTo(40, 428, -42, 420);
  beltShape.quadraticCurveTo(-118, 412, -124, 305);
  beltShape.lineTo(-124, 218);
  beltShape.quadraticCurveTo(-120, 168, -78, 165);
  const beltCover = extruirX(beltShape, 64, 7, 3, 18);
  beltCover.translate(-424, 0, 0);
  col.add(mats.bodySecondary, beltCover);

  // Embellecedor oscuro alrededor de la tapa de correas
  addRejillaVentilacion(col, mats, {
    x: -456, y: 120, z: 255, width: 92, height: 64, count: 6, axis: "x", depth: 4,
  });

  // Boca del husillo trasera (con paso de barra y collarín moleteado/ranurado)
  const rearCollar = revolucionX([
    [22, -460],
    [40, -460],
    [42, -457],
    [42, -445],
    [54, -445],
    [56, -432],
    [22, -432],
  ], 32);
  rearCollar.translate(0, 0, D.zAxis);
  col.add(mats.darkMetal, rearCollar);

  // Anillo brillante exterior del extremo trasero del husillo
  const rearTrim = cilindro(43.5, 43.5, 6, "x", 28);
  rearTrim.translate(-448, 0, D.zAxis);
  col.add(mats.groundSteel, rearTrim);
  const rearHole = cilindro(22, 22, 28, "x", 24);
  rearHole.translate(-448, 0, D.zAxis);
  col.add(mats.castIronDark, rearHole);

  // --- 1.7 Nariz del husillo delantera (termina en x = -93, holgura 5 mm al plato) ---
  const nosePts = [
    [24, -135],
    [82, -135],
    [84, -130],
    [84, -114],
    [72, -110],
    [70, -102],
    [62, -98],
    [62, D.spindleNoseX],
    [24, D.spindleNoseX],
  ];
  const noseGeo = revolucionX(nosePts, 40);
  noseGeo.translate(0, 0, D.zAxis);
  col.add(mats.darkMetal, noseGeo);

  // Collarín cromado de la nariz del husillo (anillo frontal visible entre cabezal y plato)
  const labRing = cilindro(64, 64, 6, "x", 36);
  labRing.translate(-99, 0, D.zAxis);
  col.add(mats.groundSteel, labRing);

  // Bisel fundido que transiciona la cara delantera del cabezal hacia la nariz
  const frontBezel = cajaRedondeada(18, 222, 220, 7, 3);
  frontBezel.translate(-122, 0, D.zAxis);
  col.add(mats.bodyAccent, frontBezel);

  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI * 2) / 6;
    addTornilloAllen(col, mats, -113, Math.cos(a) * 90, D.zAxis + Math.sin(a) * 90, "x", 3.2, 1.8, 1);
  }

  // Visor de aceite del cabezal en la cara delantera-derecha (sin letras)
  const sightRing = cilindro(11, 11, 5, "x", 18);
  sightRing.translate(-115, -82, 214);
  col.add(mats.brassNozzle, sightRing);
  const sightGlass = cilindro(7.5, 7.5, 6, "x", 16);
  sightGlass.translate(-114.5, -82, 214);
  col.add(mats.glassScreen, sightGlass);

  // --- 1.8 Motor principal del husillo (atrás-izquierda con aletas reales) ---
  const motorY = 128;
  const motorZ = 214;
  const motorBase = cajaRedondeada(192, 118, 32, 4, 2);
  motorBase.translate(-292, motorY, 152);
  col.add(mats.castIronDark, motorBase);

  // Cuerpo cilíndrico del motor con aletas de refrigeración
  const motorBody = cilindro(56, 56, 178, "x", 28);
  motorBody.translate(-292, motorY, motorZ);
  col.add(mats.darkMetal, motorBody);
  for (let mx = -366; mx <= -220; mx += 11) {
    const fin = cilindro(64, 64, 4.2, "x", 28);
    fin.translate(mx, motorY, motorZ);
    col.add(mats.castIron, fin);
  }
  // Tapa trasera del ventilador del motor
  const fanCap = cilindro(58, 52, 28, "x", 28);
  fanCap.translate(-200, motorY, motorZ);
  col.add(mats.bodyAccent, fanCap);
  // Carenado/puente trasero que une sólidamente el motor con la caja de poleas
  const motorNeck = cilindro(38, 44, 52, "x", 24);
  motorNeck.translate(-386, motorY, motorZ);
  col.add(mats.darkMetal, motorNeck);
  const motorFlange = cilindro(50, 50, 8, "x", 24);
  motorFlange.translate(-396, motorY, motorZ);
  col.add(mats.bodyAccent, motorFlange);
  // Cable corrugado de alimentación del motor hacia la base
  const motorCable = tuboCurvo([
    [-306, motorY + 26, motorZ + 66],
    [-260, motorY + 46, motorZ + 48],
    [-230, motorY + 56, 160],
    [-230, motorY + 44, 108],
  ], 6.5, 18, 10);
  col.add(mats.rubber, motorCable);
  // Caja de bornes superior del motor
  const termBox = cajaRedondeada(72, 54, 28, 3, 2);
  termBox.translate(-306, motorY, motorZ + 66);
  col.add(mats.bodyPrimary, termBox);

  // --- 1.9 Panel de control CNC compacto (integrado en el frente del cabezal) ---
  // Carcasa inclinada hacia el operario (-Y), estrictamente y >= -232
  const panelShape = rectRedondeado(218, 148, 12);
  const panelGeo = extruirY(panelShape, 26, 4, 2, 14);
  panelGeo.rotateX(0.24); // inclina ligeramente hacia arriba para ergonomía
  panelGeo.translate(-286, -176, 330);
  col.add(mats.bodyPrimary, panelGeo);

  // Bisel oscuro frontal
  const bezelShape = rectRedondeado(200, 130, 8);
  const bezelGeo = extruirY(bezelShape, 8, 2, 2, 12);
  bezelGeo.rotateX(0.24);
  bezelGeo.translate(-286, -187.5, 332.5);
  col.add(mats.darkMatte, bezelGeo);

  // Helper para colocar elementos pegados al plano inclinado del panel
  const pLocal = (dx, dz, depthOut = 3) => {
    const ang = 0.24;
    const ly = -191.5 - depthOut;
    const cos = Math.cos(ang);
    const sin = Math.sin(ang);
    // rotar vector (0, ly - (-176), dz) desde el pivote del panel (-286, -176, 330)
    const relY = ly + 176;
    const relZ = dz;
    return [
      -286 + dx,
      -176 + relY * cos - relZ * sin,
      330 + relY * sin + relZ * cos,
    ];
  };

  // Pantalla panorámica izquierda (cristal oscuro + trazos abstractos sin letras)
  const scr = cajaRedondeada(106, 4, 72, 2.5, 2);
  scr.rotateX(0.24);
  scr.translate(...pLocal(-38, 16, 0.5));
  col.add(mats.screenPanel, scr);

  // Trazos geométricos mínimos simulando interfaz CNC apagada/en espera (no letras!)
  for (let i = 0; i < 3; i++) {
    const bar = cajaRedondeada(42 + i * 12, 2.2, 4.5, 0.6, 1);
    bar.rotateX(0.24);
    bar.translate(...pLocal(-58 + i * 6, 36 - i * 12, 2.2));
    col.add(mats.screenTrace, bar);
  }
  const graphLine = cajaRedondeada(76, 2.2, 2.5, 0.4, 1);
  graphLine.rotateX(0.24);
  graphLine.translate(...pLocal(-38, -2, 2.2));
  col.add(mats.tealAccent, graphLine);

  // Teclado matricial derecho (botones circulares y cuadrados sin texto)
  for (let row = 0; row < 3; row++) {
    for (let colI = 0; colI < 3; colI++) {
      const btn = cajaRedondeada(14, 6, 12, 2.2, 1);
      btn.rotateX(0.24);
      btn.translate(...pLocal(40 + colI * 20, 38 - row * 19, 1.5));
      col.add((row + colI) % 3 === 0 ? mats.bodyAccent : mats.darkMetal, btn);
    }
  }

  // Dial de avance / override (MPG pequeño)
  const dialPos = pLocal(58, -28, 5);
  const dial = cilindro(15, 16, 11, "y", 22);
  dial.rotateX(0.24);
  dial.translate(...dialPos);
  col.add(mats.darkMetal, dial);
  const dialRing = cilindro(15.4, 15.4, 3.5, "y", 22);
  dialRing.rotateX(0.24);
  dialRing.translate(...pLocal(58, -28, 9.5));
  col.add(mats.groundSteel, dialRing);

  // Botones de marcha (verde) y parada (oscuro) bajo la pantalla
  const startBtn = cajaRedondeada(18, 7, 14, 2.5, 1);
  startBtn.rotateX(0.24);
  startBtn.translate(...pLocal(-68, -40, 2));
  col.add(mats.greenAccent, startBtn);
  const pauseBtn = cajaRedondeada(18, 7, 14, 2.5, 1);
  pauseBtn.rotateX(0.24);
  pauseBtn.translate(...pLocal(-42, -40, 2));
  col.add(mats.bodyAccent, pauseBtn);

  // Seta de emergencia (roja con collar ámbar clásico)
  const eCollar = cilindro(15, 15, 4, "y", 20);
  eCollar.rotateX(0.24);
  eCollar.translate(...pLocal(-8, -40, 2));
  col.add(mats.amberAccent, eCollar);
  const eStem = cilindro(6.5, 6.5, 9, "y", 16);
  eStem.rotateX(0.24);
  eStem.translate(...pLocal(-8, -40, 6.5));
  col.add(mats.darkMetal, eStem);
  const eHead = cilindro(12.5, 10.5, 8, "y", 20);
  eHead.rotateX(0.24);
  eHead.translate(...pLocal(-8, -40, 12.5));
  col.add(mats.redAccent, eHead);

  // Pequeña baliza superior discreta en la esquina trasera izquierda del cabezal
  const beaconBase = cilindro(10, 12, 18, "z", 18);
  beaconBase.translate(-356, 102, 444);
  col.add(mats.darkMetal, beaconBase);
  const beaconLens = cilindro(9.5, 9.5, 14, "z", 18);
  beaconLens.translate(-356, 102, 459);
  col.add(mats.tealAccent, beaconLens);
  const beaconCap = cilindro(9.8, 9.8, 4, "z", 18);
  beaconCap.translate(-356, 102, 468);
  col.add(mats.darkMetal, beaconCap);

  return col.buildGroup("base", [0, 0, 0]);
}

// ============================================================================
// 2. CHUCK (plato de 160 mm con 3 ranuras radiales en T, cara en x = 0)
// ============================================================================
function buildChuck(mats) {
  const col = crearColector();

  // Tres sectores idénticos dejando 3 ranuras radiales en T exactas a 0° (+Z), 120° y 240°
  const { gFront, gMid } = buildSectorPlato({
    rOuter: D.chuckR,
    rBore: D.chuckBoreR,
    xBack: -62.0,
    xTBack: -18.0,
    xTStep: -9.0,
    xFront: -0.25,
    slotHalfNarrow: 10.3,
    slotHalfWide: 14.2,
  });

  for (let i = 0; i < 3; i++) {
    const a = (i * Math.PI * 2) / 3;
    const f = gFront.clone();
    f.rotateX(a);
    col.add(mats.chuckSteel, f);

    const m = gMid.clone();
    m.rotateX(a);
    col.add(mats.groundSteel, m);
  }
  gFront.dispose();
  gMid.dispose();

  // Tambor trasero sólido del plato (x = -62..-18) con hueco pasante Ø44 mm (64 segs suave!)
  const backDrum = revolucionX([
    [D.chuckBoreR, -62],
    [D.chuckR - 2.0, -62],
    [D.chuckR, -59],
    [D.chuckR, -18],
    [D.chuckBoreR, -18],
  ], 64);
  col.add(mats.chuckSteel, backDrum);

  // Dos ranuras concéntricas muy finas de referencia en la cara frontal (sin Z-fighting y estrictamente x <= 0)
  for (const gr of [36, 66]) {
    const groove = new THREE.TorusGeometry(gr, 0.36, 6, 64);
    groove.rotateY(Math.PI / 2);
    groove.scale(0.32, 1, 1);
    groove.translate(-0.18, 0, 0);
    col.add(mats.darkMetal, groove);
  }

  // Anillos oscuros del espiral interior (visibles al fondo de las 3 ranuras en T)
  for (const sr of [34, 48, 62]) {
    const spiral = new THREE.TorusGeometry(sr, 2.2, 6, 40);
    spiral.rotateY(Math.PI / 2);
    spiral.translate(-18.2, 0, 0);
    col.add(mats.darkMetal, spiral);
  }

  // Plato adaptador escalonado trasero (x = -88..-62, acopla con nariz del husillo en -93)
  const adapter = revolucionX([
    [D.chuckBoreR, D.chuckBackX],
    [60, D.chuckBackX],
    [62, D.chuckBackX + 3],
    [62, -73],
    [73, -71],
    [73, -62],
    [D.chuckBoreR, -62],
  ], 48);
  col.add(mats.darkMetal, adapter);

  // Pared interior oscura del agujero pasante (limpia, sin traspasos)
  const bore = new THREE.CylinderGeometry(D.chuckBoreR + 0.1, D.chuckBoreR + 0.1, 86, 32, 1, true);
  bore.rotateZ(-Math.PI / 2);
  bore.translate(-44, 0, 0);
  col.add(mats.castIronDark, bore);

  // 3 tornillos frontales de anclaje (dentro de los agujeros reales r = 54!) + 3 casquillos de llave
  for (let i = 0; i < 3; i++) {
    const a = (i * Math.PI * 2) / 3 + Math.PI / 3;
    const uy = -Math.sin(a);
    const uz = Math.cos(a);

    // Tornillo Allen metido en su cajera real (x = -4.0..-1.0, cero Z-fighting!)
    const boltHead = cilindro(4.8, 4.8, 5.0, "x", 16);
    boltHead.translate(-4.0, uy * 54, uz * 54);
    col.add(mats.darkMetal, boltHead);
    const boltHex = cilindro(2.4, 2.4, 1.4, "x", 6);
    boltHex.translate(-1.2, uy * 54, uz * 54);
    col.add(mats.rubber, boltHex);

    // Casquillo de llave de plato en la cara cilíndrica (x = -38, sin cortes ni parpadeos!)
    const dirVec = new THREE.Vector3(0, uy, uz);
    const qRot = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 0, 1), dirVec);

    // Aro exterior ligeramente remetido dentro del radio máximo (<= 79.9 mm)
    const boss = cilindro(9.6, 10.6, 4.2, "z", 22);
    boss.applyQuaternion(qRot);
    boss.translate(-38, uy * (D.chuckR - 2.3), uz * (D.chuckR - 2.3));
    col.add(mats.darkMetal, boss);

    // Rebaje metálico limpio + cuadradillo de llave de plato
    const innerRing = cilindro(7.2, 7.2, 2.8, "z", 20);
    innerRing.applyQuaternion(qRot);
    innerRing.translate(-38, uy * (D.chuckR - 1.2), uz * (D.chuckR - 1.2));
    col.add(mats.chuckSteel, innerRing);

    const sq = cajaRedondeada(6.6, 6.6, 2.6, 0.4, 1);
    sq.applyQuaternion(qRot);
    sq.translate(-38, uy * (D.chuckR - 0.9), uz * (D.chuckR - 0.9));
    col.add(mats.rubber, sq);
  }

  return col.buildGroup("chuck", [0, 0, D.zAxis]);
}

// ============================================================================
// 3. JAW (UNA garra escalonada apuntando a +Z, agarre exacto en z = 0)
// ============================================================================
function buildJaw(mats) {
  const col = crearColector();

  // Perfil lateral escalonado real (plano X-Z extruido centrado en Y)
  // Cuerpo principal de la garra escalonada (x ∈ [0, 23], z ∈ [0, 46])
  const stepMain = new THREE.Shape();
  stepMain.moveTo(0.0, 0.0);
  stepMain.lineTo(22.2, 0.0);
  stepMain.lineTo(23.0, 0.8);
  stepMain.lineTo(23.0, 15.6);
  stepMain.lineTo(16.2, 16.4);
  stepMain.lineTo(16.2, 29.8);
  stepMain.lineTo(9.4, 30.6);
  stepMain.lineTo(9.4, 45.2);
  stepMain.lineTo(8.6, 46.0);
  stepMain.lineTo(0.0, 46.0);
  stepMain.closePath();

  // Ancho 19.4 mm para deslizar holgado en la ranura delantera de 20.6 mm
  const bodyGeo = extruirY(stepMain, 19.4, 0.55, 2, 6);
  // Compensar expansión del bevel inferior para garantizar min.z EXACTAMENTE en 0.0
  bodyGeo.computeBoundingBox();
  bodyGeo.translate(0, 0, -bodyGeo.boundingBox.min.z);
  col.add(mats.jawSteel, bodyGeo);

  // Punta/nariz biselada lateralmente para que 3 garras no se toquen incluso cerradas a r = 8 mm
  const nosePad = cajaRedondeada(22.2, 12.6, 7.0, 0.5, 1);
  nosePad.translate(11.1, 0, 3.5);
  col.add(mats.groundSteel, nosePad);

  // Dientes/estrías horizontales de agarre en la zona cercana a z = 0
  for (let gx = 3.5; gx <= 19.5; gx += 4.0) {
    const serration = cajaRedondeada(1.8, 12.4, 0.8, 0.2, 1);
    serration.translate(gx, 0, 0.4);
    col.add(mats.darkMetal, serration);
  }

  // Lengüeta trasera que entra en la ranura en T del plato (x ∈ [-16.5, 0], z ∈ [8, 42])
  // Garganta estrecha (x ∈ [-8.5, 0], ancho 18.0 mm)
  const neckT = cajaRedondeada(8.8, 18.0, 34.0, 0.5, 1);
  neckT.translate(-4.4, 0, 25.0);
  col.add(mats.darkMetal, neckT);

  // Hombro ancho de la T (x ∈ [-16.8, -8.5], ancho 25.8 mm)
  const footT = cajaRedondeada(8.2, 25.8, 30.0, 0.6, 1);
  footT.translate(-12.6, 0, 25.0);
  col.add(mats.darkMetal, footT);

  // Chaflanes / planos brillantes rectificados en los escalones delanteros
  for (const [fx, fz, h] of [
    [22.9, 8.2, 14.0],
    [16.1, 23.1, 12.0],
    [9.3, 38.2, 13.0],
  ]) {
    const flat = cajaRedondeada(0.9, 17.0, h, 0.2, 1);
    flat.translate(fx, 0, fz);
    col.add(mats.groundSteel, flat);
  }

  return col.buildGroup("jaw", [0, 0, D.zAxis]);
}

// ============================================================================
// 4. CARRIAGE (carro longitudinal + delantal + guías cola milano en Y)
// ============================================================================
function buildCarriage(mats) {
  const col = crearColector();
  const zW = D.zWaysTop - D.zAxis; // -140.0 en coordenadas locales de carriage

  // --- 4.1 Puente / carro que abraza EXACTAMENTE las guías en zLocal = -140 (holgura 0.2 mm sin Z-fighting) ---
  const saddleProf = new THREE.Shape();
  saddleProf.moveTo(D.saddleYMin, zW + 32);
  saddleProf.lineTo(D.saddleYMin, zW + 4);
  saddleProf.lineTo(-125, zW + 4);
  // Entalle V delantero sobre la guía en y = -108
  saddleProf.lineTo(-121, zW + 0.2);
  saddleProf.lineTo(-110, zW + 10.8);
  saddleProf.lineTo(-106, zW + 10.8);
  saddleProf.lineTo(-95, zW + 0.2);
  // Piso plano sobre guía delantera plana (y = -48)
  saddleProf.lineTo(-30, zW + 0.2);
  // Pequeño relieve sobre el canal de virutas
  saddleProf.lineTo(-24, zW + 8);
  saddleProf.lineTo(28, zW + 8);
  saddleProf.lineTo(34, zW + 0.2);
  // Piso plano sobre guía trasera plana (y = 52)
  saddleProf.lineTo(95, zW + 0.2);
  // Entalle V trasero sobre guía en y = 108
  saddleProf.lineTo(106, zW + 10.8);
  saddleProf.lineTo(110, zW + 10.8);
  saddleProf.lineTo(121, zW + 0.2);
  saddleProf.lineTo(D.saddleYMax, zW + 0.2);
  saddleProf.lineTo(D.saddleYMax, zW + 24);
  saddleProf.lineTo(96, zW + 32);
  saddleProf.closePath();

  const saddleLen = D.saddleXMax - D.saddleXMin;
  const saddleXMid = (D.saddleXMin + D.saddleXMax) / 2;
  const saddleGeo = extruirX(saddleProf, saddleLen, 1.0, 2, 8);
  saddleGeo.translate(saddleXMid, 0, 0);
  col.add(mats.castIron, saddleGeo);

  // Rascadores de aceite / virutas en ambos extremos X sobre las guías V y planas
  for (const wx of [D.saddleXMin - 1.5, D.saddleXMax + 1.5]) {
    for (const wy of [D.yWayFV, D.yWayRV]) {
      const wiper = cajaRedondeada(4.2, 32, 16, 0.8, 1);
      wiper.translate(wx, wy, zW + 8.5);
      col.add(mats.rubber, wiper);
      const plate = cajaRedondeada(2.2, 34, 14, 0.5, 1);
      plate.translate(wx + (wx < 0 ? -1.8 : 1.8), wy, zW + 9);
      col.add(mats.bodyAccent, plate);
    }
  }

  // Tornillos y engrasadores de bronce sobre el puente
  for (const [bx, by] of [
    [10, 96], [64, 96], [10, -28], [64, -28],
  ]) {
    const cup = cilindro(3.8, 3.8, 4.5, "z", 12);
    cup.translate(bx, by, zW + 33);
    col.add(mats.brassNozzle, cup);
  }

  // --- 4.2 Guías cola de milano en Y (soportan tool en zLocal = -96) ---
  // Base y raíles desde y = -200 hasta y = -18 (para que en pose 4 tool y=-130 siga apoyado!)
  const dtShape = new THREE.Shape();
  dtShape.moveTo(4.0, zW + 31);
  dtShape.lineTo(58.0, zW + 31);
  dtShape.lineTo(55.5, zW + 44);
  dtShape.lineTo(6.5, zW + 44);
  dtShape.closePath();
  const dtGeo = extruirY(dtShape, 184, 0.6, 1, 6);
  dtGeo.translate(0, -110, 0); // y ∈ [-202, -18]
  col.add(mats.groundSteel, dtGeo);

  // Tope / soporte delantero del husillo transversal con dial micrométrico
  const crossEnd = cajaRedondeada(46, 14, 24, 2.0, 1);
  crossEnd.translate(31, -206, zW + 40);
  col.add(mats.darkMetal, crossEnd);
  const crossDial = cilindro(8.5, 8.5, 10, "y", 20);
  crossDial.translate(31, -217, zW + 40);
  col.add(mats.groundSteel, crossDial);
  const crossKnob = cilindro(6.2, 6.2, 6, "y", 16);
  crossKnob.translate(31, -225, zW + 40);
  col.add(mats.darkMetal, crossKnob);
  const crossCap = cilindro(3.0, 3.0, 2.2, "y", 12);
  crossCap.translate(31, -228.5, zW + 40);
  col.add(mats.bodyAccent, crossCap);

  // --- 4.3 Tuerca/collar del husillo de bolas (conecta carro con base.husillo) ---
  const nutY = D.yBallscrew;
  const nutZ = D.zBallscrew - D.zAxis; // -168
  const nutBlock = cajaRedondeada(46, 36, 34, 3, 2);
  nutBlock.translate(38, nutY, nutZ);
  col.add(mats.darkMetal, nutBlock);
  const nutBridge = cajaRedondeada(50, 26, 28, 2.5, 1);
  nutBridge.translate(38, -162, nutZ + 18);
  col.add(mats.castIronDark, nutBridge);

  // --- 4.4 Delantal delantero (apron, zWorld = 120..176 -> zLocal = -180..-124) ---
  const apron = cajaRedondeada(92, 34, 56, 4.5, 2);
  apron.translate(37, -186, -152);
  col.add(mats.castIron, apron);

  // Placa frontal bicolor del delantal
  const apronFace = cajaRedondeada(78, 5, 44, 2.5, 2);
  apronFace.translate(37, -203.5, -152);
  col.add(mats.bodySecondary, apronFace);

  // Gran volante longitudinal de 3 radios (frente-izquierda)
  addVolante(col, mats, {
    x: 16, y: -214, z: -152, axis: "y", dir: -1,
    radius: 23, rimR: 3.2, hubR: 7.5, hubLen: 12, handleLen: 14,
  });

  // Palanca de embrague / avance con bola azul petróleo
  addPalanca(col, mats, [58, -206, -160], [66, -220, -142], {
    rRod: 2.4, rKnob: 5.5, knobMat: mats.tealAccent,
  });

  // Visor de nivel de aceite del delantal
  const oilRing = cilindro(6.8, 6.8, 3.5, "y", 14);
  oilRing.translate(58, -206, -138);
  col.add(mats.brassNozzle, oilRing);
  const oilCore = cilindro(4.2, 4.2, 4.0, "y", 12);
  oilCore.translate(58, -206.3, -138);
  col.add(mats.glassScreen, oilCore);

  return col.buildGroup("carriage", [0, 0, D.zAxis]);
}

// ============================================================================
// 5. TOOL (carro transversal, torreta cambio rápido, cuchilla y plaquita TiN)
//    ORIGEN (0, 0, 0) = PUNTA EXACTA DE LA PLAQUITA. Todo en y <= 0!
// ============================================================================
function buildTool(mats) {
  const col = crearColector();
  const zDtTop = D.zWaysTop + 44 - D.zAxis; // -96.0 (encaja exacto en guías de carriage!)

  // --- 5.1 Plaquita de metal duro + asiento + mango 20x20 ---
  addPlaquitaYPortaherramientas(col, mats);

  // --- 5.2 Bloque portaherramientas de cambio rápido (abraza el mango) ---
  const holder = cajaRedondeada(34, 52, 48, 2.2, 2);
  holder.translate(18, -80, -13);
  col.add(mats.darkMetal, holder);

  // Tres tornillos superiores de sujeción del mango
  for (const hy of [-63, -78, -93]) {
    addTornilloAllen(col, mats, 16, hy, 11, "z", 4.0, 3.5, 1);
  }

  // Espárrago y tuerca moleteada de ajuste de altura del portaherramientas
  const adjStud = cilindro(4.0, 4.0, 22, "z", 24);
  adjStud.translate(28, -92, 20);
  col.add(mats.groundSteel, adjStud);
  const adjNut = cilindro(7.2, 7.2, 6.5, "z", 36);
  adjNut.translate(28, -92, 16);
  col.add(mats.brassNozzle, adjNut);

  // --- 5.3 Torreta de cambio rápido tipo cuña (QCTP) ---
  const qctp = cajaRedondeada(52, 54, 68, 3.0, 2);
  qctp.translate(30, -110, -29);
  col.add(mats.toolBlackOxide, qctp);

  // Cuello de cola de milano que une torreta y portaherramientas
  const dove = cajaRedondeada(26, 12, 44, 1.2, 1);
  dove.translate(31, -84, -22);
  col.add(mats.jawSteel, dove);

  // Hombros metálicos superiores de la torreta
  const topCap = cilindro(15, 17, 12, "z", 22);
  topCap.translate(31, -110, 11);
  col.add(mats.groundSteel, topCap);

  // Palanca de bloqueo rápida de la torreta (en el lateral derecho, y <= 0!)
  addPalanca(col, mats, [31, -110, 13], [52, -134, 34], {
    rRod: 3.4, rKnob: 7.4, knobMat: mats.tealAccent,
  });

  // Base giratoria graduada bajo la torreta
  const swivel = cilindro(28, 30, 10, "z", 32);
  swivel.translate(31, -110, -68);
  col.add(mats.bodyAccent, swivel);
  // Collarín brillante inferior de la torreta
  const qRing = cilindro(29, 29, 3.2, "z", 32);
  qRing.translate(31, -110, -62);
  col.add(mats.groundSteel, qRing);

  // --- 5.4 Carro transversal (se desliza sobre guías cola milano en zLocal = -96) ---
  // Borde izquierdo en x = +1.4 (+bevel 1.2 -> x_min >= 0.2, así la punta (0,0,0) es el extremo absoluto en X!)
  const slideProf = new THREE.Shape();
  slideProf.moveTo(1.4, zDtTop);
  slideProf.lineTo(63, zDtTop);
  slideProf.lineTo(63, zDtTop + 26);
  slideProf.lineTo(60, zDtTop + 29);
  slideProf.lineTo(4.4, zDtTop + 29);
  slideProf.lineTo(1.4, zDtTop + 26);
  slideProf.closePath();
  const slideGeo = extruirY(slideProf, 96, 1.2, 2, 8);
  slideGeo.translate(0, -96, 0); // y ∈ [-144, -48]
  col.add(mats.bodySecondary, slideGeo);

  // Regla de cuña lateral rectificada con tornillos de ajuste (detalle de máquina real)
  const gib = cajaRedondeada(4.5, 92, 12, 0.8, 1);
  gib.translate(63.2, -96, zDtTop + 10);
  col.add(mats.groundSteel, gib);
  for (const gy of [-66, -96, -126]) {
    addTornilloAllen(col, mats, 65.5, gy, zDtTop + 10, "x", 2.0, 1.0, 1);
  }

  // Placa de apoyo / ranura T del carro transversal
  const tTop = cajaRedondeada(54, 86, 4.5, 0.8, 1);
  tTop.translate(32, -96, zDtTop + 30);
  col.add(mats.castIronDark, tTop);

  // --- 5.5 Boquilla articulada de refrigerante Loc-Line (segmentos unidos, enmarcando la punta sin taparla) ---
  const coolMount = cajaRedondeada(11, 14, 14, 1.5, 1);
  coolMount.translate(54, -96, 4);
  col.add(mats.darkMetal, coolMount);
  const coolPts = [
    [54, -96, 10],
    [58, -78, 32],
    [52, -56, 42],
    [38, -36, 36],
  ];
  addMangueraLocLine(col, mats, coolPts, {
    rStart: 4.6,
    rEnd: 3.5,
    segCount: 10,
    nozzleMat: mats.bodyAccent,
    nozzleTipR: 1.8,
  });

  return col.buildGroup("tool", [0, 0, D.zAxis]);
}

// ============================================================================
// 6. TAIL (contrapunto con punto giratorio en (0, 0, 0), todo en x >= 0)
// ============================================================================
function buildTail(mats) {
  const col = crearColector();
  const zW = D.zWaysTop - D.zAxis; // -140.0

  // --- 6.1 Punto giratorio (punta EXACTA en x = 0, y = 0, z = 0) ---
  const livePts = [
    [0.0, 0.0],
    [11.5, 19.9],
    [14.2, 21.5],
    [15.8, 24.0],
    [15.8, 35.5],
    [12.5, 37.5],
    [10.2, 43.0],
    [0.0, 43.0],
  ];
  const liveCenter = revolucionX(livePts, 32);
  col.add(mats.groundSteel, liveCenter);

  // Junta/sello fina entre la cabeza giratoria y el cuerpo del punto
  const seal = new THREE.TorusGeometry(15.6, 0.75, 6, 32);
  seal.rotateY(Math.PI / 2);
  seal.translate(29.0, 0, 0);
  col.add(mats.rubber, seal);

  // --- 6.2 Caña rectificada (quill) ---
  const quill = cilindro(18.0, 18.0, 32, "x", 28);
  quill.translate(58, 0, 0);
  col.add(mats.groundSteel, quill);

  // Collarín guardapolvo en la entrada del cuerpo
  const qCollar = cilindro(22.5, 22.5, 7, "x", 26);
  qCollar.translate(71.5, 0, 0);
  col.add(mats.darkMetal, qCollar);

  // --- 6.3 Zapato base del contrapunto (apoya exacto en guías zLocal = -140) ---
  const shoeProf = new THREE.Shape();
  shoeProf.moveTo(-124, zW + 24);
  shoeProf.lineTo(-124, zW);
  shoeProf.lineTo(-68, zW);
  shoeProf.lineTo(-62, zW + 10);
  shoeProf.lineTo(38, zW + 10);
  shoeProf.lineTo(44, zW);
  shoeProf.lineTo(124, zW);
  shoeProf.lineTo(124, zW + 24);
  shoeProf.closePath();

  const shoeGeo = extruirX(shoeProf, D.tailBaseXEnd - D.tailBaseXStart, 1.4, 2, 8);
  shoeGeo.translate((D.tailBaseXStart + D.tailBaseXEnd) / 2, 0, 0);
  col.add(mats.castIron, shoeGeo);

  // Rascadores laterales de la zapata
  for (const wx of [D.tailBaseXStart - 1.5, D.tailBaseXEnd + 1.5]) {
    const wiper = cajaRedondeada(4.0, 34, 14, 0.6, 1);
    wiper.translate(wx, -98, zW + 7);
    col.add(mats.rubber, wiper);
  }

  // --- 6.4 Cuerpo superior esculpido (armonía bicolor con el cabezal) ---
  const bodyProf = new THREE.Shape();
  bodyProf.moveTo(-66, zW + 22);
  bodyProf.lineTo(66, zW + 22);
  bodyProf.lineTo(54, -42);
  bodyProf.quadraticCurveTo(38, 30, 0, 34);
  bodyProf.quadraticCurveTo(-38, 30, -54, -42);
  bodyProf.closePath();
  const bodyGeo = extruirX(bodyProf, 82, 4.5, 3, 18);
  bodyGeo.translate(110, 0, 0);
  col.add(mats.bodyPrimary, bodyGeo);

  // Barril cilíndrico superior oscuro que aloja la caña
  const barrel = cilindro(28.5, 29.5, 86, "x", 28);
  barrel.translate(110, 0, 0);
  col.add(mats.bodySecondary, barrel);

  // Palanca superior de bloqueo de caña
  addPalanca(col, mats, [92, 0, 31], [92, -26, 48], {
    rRod: 2.6, rKnob: 5.8, knobMat: mats.darkMetal,
  });

  // Palanca delantera de fijación a la bancada (excéntrica)
  addPalanca(col, mats, [120, -68, -72], [120, -98, -42], {
    rRod: 3.0, rKnob: 6.8, knobMat: mats.tealAccent,
  });

  // Tornillos de anclaje visibles en las esquinas de la zapata del contrapunto
  for (const [tx, ty] of [
    [72, -108], [140, -108], [72, 108], [140, 108],
  ]) {
    addTornilloAllen(col, mats, tx, ty, zW + 25, "z", 3.2, 2.0, 1);
  }

  // Tornillo de reglaje transversal (descentrado de conos)
  const adj = cilindro(6.0, 6.0, 12, "y", 6);
  adj.translate(106, -70, zW + 28);
  col.add(mats.groundSteel, adj);

  // --- 6.5 Collar graduado y volante trasero de 3 radios ---
  const dialDark = cilindro(23.5, 23.5, 4.5, "x", 26);
  dialDark.translate(152, 0, 0);
  col.add(mats.darkMetal, dialDark);
  const collar = cilindro(22, 22, 11, "x", 26);
  collar.translate(159, 0, 0);
  col.add(mats.groundSteel, collar);

  // Volante en x = 166 (con maneta hasta x ~ 183, dentro de la bancada en pose 2!)
  addVolante(col, mats, {
    x: 166, y: 0, z: 0, axis: "x", dir: 1,
    radius: 38, rimR: 4.2, hubR: 11.0, hubLen: 12, handleLen: 13,
  });

  return col.buildGroup("tail", [0, 0, D.zAxis]);
}

// ============================================================================
// Ensamblado y exportación GLB
// ============================================================================
const mats = crearMaterialesTorno();
const scene = new THREE.Scene();

const nodes = [
  buildBase(mats),
  buildChuck(mats),
  buildJaw(mats),
  buildCarriage(mats),
  buildTool(mats),
  buildTail(mats),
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
