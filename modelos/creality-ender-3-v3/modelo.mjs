// creality-ender-3-v3/modelo.mjs
// Genera el modelo 3D procedural de una impresora tipo Creality Ender-3 V3 (pórtico de fundición oscuro)
// en creality-ender-3-v3/modelo.glb usando el kit compartido de la skill modelos-impresoras.
// Unidades: milímetros (mm). Sistema Z arriba (+Z), X derecha (+X), frente mirando a -Y.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearMaterialesOscuros,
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
  addRotorVentilador,
} from "../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const OUT_GLB = join(__dirname, "modelo.glb");
const FICHA = JSON.parse(readFileSync(join(__dirname, "ficha.json"), "utf8"));

// ============================================================================
// 1. Medidas nombradas de la impresora (mm), alineadas con ficha.json
// ============================================================================
const [PRINT_X, PRINT_Y, PRINT_Z] = FICHA.cama; // [220, 220, 250]

const DIM = {
  // Referencia global
  bedHeightF: 110.0, // Altura cara superior de la cama sobre el suelo (F) — estimada
  printX: PRINT_X, // 220 mm
  printY: PRINT_Y, // 220 mm
  printZ: PRINT_Z, // 250 mm
  nozzleClearZ: FICHA.boquilla, // 4 mm (estimado en ficha.json)
  beamClearZ: FICHA.barra, // 14 mm

  // Envolvente objetivo (ficha.json): [433, 413, 491]
  // Pórtico de fundición oscuro (die-cast aluminum gantry)
  gantryInnerX: 158.0, // Cara interior de las columnas Z (deja 1.2 mm a beam y 19 mm a head en X=±110)
  gantryOuterX: 188.0, // Anchura estándar columna (30 mm) en tramo medio
  gantryFootOuterX: 194.0, // Ensanchamiento suave en la base del pórtico
  colYFront: 28.0, // Detrás del recorrido de head (head.max.y = 22.8)
  colYBack: 82.0, // Profundidad media de columna = 54 mm
  colYCenter: 55.0,
  zRodX: 161.2, // Varilla cromada vertical Z montada en la cara interior de la columna
  zRodY: 46.0,
  zRodR: 4.0, // r = 4 mm (Ø8 mm) -> borde interior en |x| = 157.2 (holgura 0.4 mm frente a beam)
  topBarBottomZ: 448.0, // Despejado sobre head en Z=250 (110+250+82 = 442 mm -> 6 mm libres)
  topBarTopZ: 491.0, // Altura total exacta = 491 mm

  // Base inferior y eje Y (cama móvil en Y)
  footH: 7.0, // Patas de goma antivibración (z = 0..7)
  baseHalfX: 190.0, // Ancho principal base = 380 mm
  baseYFront: -186.0, // Frente de carcasa de base
  baseYBack: 190.0, // Trasera de carcasa de base (profundidad base = 376 mm; con tensor/pantalla ~408 mm)
  baseMidTopZ: 64.0, // Tope zona central base bajo la cama (<< 82.0 mm de plate)
  ySpineHalfX: 78.0, // Espina central elevada bajo la cama
  yRailX: 40.0, // Dos varillas cromadas del eje Y en x = ±40 mm
  yRailZ: 74.2, // Eje varillas Y (tope = 74.2 + 5.0 = 79.2 < F + plateMinZ + 0.5 = 82.5)
  yRailR: 5.0, // Ø10 mm acero cromado

  // Cama (plate, origen en centro cara superior z = 0)
  peiW: 235.0, // Placa PEI estándar Ender-3 V3 (235 × 235 mm)
  peiD: 235.0,
  tabDepth: 11.0, // Lengüeta frontal de agarre (hasta y = -128.5)
  plateMinZ: -28.0, // Fondo estricto de plate -> z_mundo = 110 - 28 = 82.0 mm

  // Barra móvil eje X (beam, origen en (0, 0, F))
  beamMinZ: 21.0, // >= 14.0 mm obligatorio (7 mm de margen)
  beamMaxZ: 63.0, // En Z=250 llega a 110+250+63 = 423.0 mm (25 mm libres bajo el arco en 448 mm)
  beamEndMaxX: 156.6, // Deja 1.4 mm a la columna (158.0) y 0.6 mm a la varilla Z (157.2)
  xRailYFront: 23.8, // Tornillos salen ~0.5 mm (hasta y=23.3) -> +0.6 mm libres tras head.max.y (22.7 mm)!
  xRailDepth: 6.2, // Guía MGN12 de y = 23.8 a y = 30.0
  xRailZCenter: 45.0,
  xRailH: 12.0,

  // Cabezal (head, origen en punta de boquilla en (0, 0, 0))
  headMaxY: 22.6, // Cara trasera máxima del patín de head (0.7 mm libres antes de tornillos beam en 23.3)
  headMaxZ: 82.0, // Altura total cabezal (en Z=250 llega a 442.0 < 448.0)
};

const MATS = crearMaterialesOscuros({
  size: 384,
  xMin: -DIM.peiW / 2,
  xMax: DIM.peiW / 2,
  yMin: -DIM.peiD / 2 - DIM.tabDepth,
  yMax: DIM.peiD / 2,
  borderHalfX: DIM.printX / 2,
  borderHalfY: DIM.printY / 2,
});

// Contorno en planta de la base de fundición (faldón limpio con caderas laterales suaves)
function makeBasePlanShape(inset = 0) {
  const k = inset;
  const rx = DIM.baseHalfX - k;
  const yf = DIM.baseYFront + k;
  const yb = DIM.baseYBack - k;
  const r = Math.max(8, 22 - k * 0.4);
  const s = new THREE.Shape();
  s.moveTo(-rx + r, yf);
  s.lineTo(rx - r, yf);
  s.absarc(rx - r, yf + r, r, -Math.PI / 2, 0, false);
  s.lineTo(rx, yb - r);
  s.absarc(rx - r, yb - r, r, 0, Math.PI / 2, false);
  s.lineTo(-rx + r, yb);
  s.absarc(-rx + r, yb - r, r, Math.PI / 2, Math.PI, false);
  s.lineTo(-rx, yf + r);
  s.absarc(-rx + r, yf + r, r, Math.PI, Math.PI * 1.5, false);
  return s;
}

// ============================================================================
// 2. NODO 1: BASE (pos = [0, 0, 0])
// ============================================================================
function buildBase() {
  const col = crearColector();

  // --- 2.1 Patas de goma antivibración (z = 0.0 .. 7.0) ---
  const footProf = [
    [0.01, 0.0],
    [13.5, 0.0],
    [15.4, 1.4],
    [15.8, 5.8],
    [13.8, 7.6],
    [0.01, 7.6],
  ];
  const footCoords = [
    [-160, -152],
    [160, -152],
    [-160, 156],
    [160, 156],
    [-160, 20],
    [160, 20],
  ];
  for (const [fx, fy] of footCoords) {
    const f = revolucionZ(footProf, 20);
    f.translate(fx, fy, 0);
    col.add(MATS.rubber, f);
  }

  // --- 2.2 Subchasis inferior y carcasa de fundición oscura de la base ---
  // Placa inferior técnica oscura (z = 6.5 .. 16.5)
  const subChassis = extruirZ(makeBasePlanShape(6.0), 10.0, 1.6, 2, 12);
  subChassis.translate(0, 0, 6.5);
  col.add(MATS.darkMatte, subChassis);

  // Junta perimetral de sombra (z = 16.2 .. 19.2)
  const lowerSeam = extruirZ(makeBasePlanShape(8.0), 3.0, 0.4, 1, 10);
  lowerSeam.translate(0, 0, 16.2);
  col.add(MATS.rubber, lowerSeam);

  // Faldón principal de fundición con chaflán amplio tipo Ender-3 V3 (z = 18.6 .. 56.5)
  const mainBase = extruirZ(makeBasePlanShape(0.0), 37.9, 4.2, 4, 14);
  mainBase.translate(0, 0, 18.6);
  col.add(MATS.shellFrame, mainBase);

  // Rebaje horizontal decorativo continuo en todo el perímetro (z = 36.0 .. 39.2)
  const beltTrim = extruirZ(makeBasePlanShape(-0.6), 2.8, 0.6, 2, 12);
  beltTrim.translate(0, 0, 36.2);
  col.add(MATS.shellTrim, beltTrim);

  // Junta superior antes de la tapa (z = 55.8 .. 58.2)
  const topSeam = extruirZ(makeBasePlanShape(3.0), 2.4, 0.4, 1, 10);
  topSeam.translate(0, 0, 55.8);
  col.add(MATS.rubber, topSeam);

  // Tapa superior de base en tono grafito medio con canal hundido para el eje Y (z = 57.5 .. 64.0)
  const topDeckShape = makeBasePlanShape(2.5);
  topDeckShape.holes.push(huecoRectRedondeado(0, 2, 118, 342, 14));
  const topDeck = extruirZ(topDeckShape, 6.5, 1.5, 3, 12);
  topDeck.translate(0, 0, 57.5);
  col.add(MATS.shellPanel, topDeck);

  // Fondo del canal central Y (z = 57.8 .. 61.2)
  const yBedFloor = extruirZ(rectRedondeado(122, 346, 14), 3.4, 0.5, 1, 10);
  yBedFloor.translate(0, 2, 57.8);
  col.add(MATS.darkMatte, yBedFloor);

  // Detalle de moldeado en la cubierta superior de la base (evita grandes planos lisos)
  for (const sx of [-1, 1]) {
    const deckGroove = cajaRedondeada(4.0, 224.0, 0.7, 0.3, 1);
    deckGroove.translate(sx * 108.0, -28.0, 63.85);
    col.add(MATS.shellPanelInset, deckGroove);

    // Tornillos Allen avellanados en las esquinas de la cubierta superior
    for (const ty of [-160, 160]) {
      addTornilloAllen(col, MATS, sx * 164.0, ty, 63.95, "z", 1.8, 0.45, 1);
    }
  }

  // Rejillas de ventilación del chasis (laterales izquierdo y derecho)
  for (const sx of [-1, 1]) {
    for (let i = 0; i < 11; i++) {
      const slot = cajaRedondeada(2.4, 3.0, 12.0, 0.6, 1);
      slot.translate(sx * (DIM.baseHalfX - 0.5), -110 + i * 10.5, 28.0);
      col.add(MATS.rubber, slot);
    }
    // Pieza satinada sutil en el borde del faldón lateral
    const sideAccent = cajaRedondeada(2.2, 118, 3.2, 0.8, 2);
    sideAccent.translate(sx * (DIM.baseHalfX - 0.2), -56, 46.5);
    col.add(MATS.shellPanelInset, sideAccent);
  }

  // Rejilla frontal de admisión y puerto USB/SD lateral izquierdo
  for (let i = -3; i <= 3; i++) {
    const fSlot = cajaRedondeada(18, 2.6, 4.0, 0.7, 1);
    fSlot.translate(i * 22, DIM.baseYFront + 0.2, 26.5);
    col.add(MATS.rubber, fSlot);
  }
  const usbBezel = cajaRedondeada(2.4, 15.0, 8.0, 1.0, 2);
  usbBezel.translate(-DIM.baseHalfX + 0.4, -140, 44.0);
  col.add(MATS.darkMetal, usbBezel);
  const usbHole = cajaRedondeada(1.4, 10.0, 3.4, 0.4, 1);
  usbHole.translate(-DIM.baseHalfX - 0.3, -140, 44.0);
  col.add(MATS.rubber, usbHole);

  // --- 2.3 Eje Y: dos varillas cromadas lineales (Ø10 mm), soportes y correa GT2 ---
  for (const sx of [-1, 1]) {
    // Base longitudinal mecanizada bajo la varilla
    const railMount = cajaRedondeada(14, 336, 5.2, 1.0, 2);
    railMount.translate(sx * DIM.yRailX, 2, 63.4);
    col.add(MATS.darkMetal, railMount);

    // Varilla lineal cromada Ø10 mm (z = 69.2 .. 79.2 < 82.5 límite de plate)
    const yRod = cilindro(DIM.yRailR, DIM.yRailR, 332, "y", 24);
    yRod.translate(sx * DIM.yRailX, 2, DIM.yRailZ);
    col.add(MATS.steelPolished, yRod);

    // Abrazaderas delantera y trasera (tope = 79.5 < 82.5)
    for (const sy of [-160, 164]) {
      const clamp = cajaRedondeada(22, 14, 18.0, 2.0, 2);
      clamp.translate(sx * DIM.yRailX, sy, 70.5);
      col.add(MATS.shellFrame, clamp);
      addTornilloAllen(col, MATS, sx * DIM.yRailX, sy, 79.5, "z", 1.7, 0.5, 1);
    }
  }

  // Correa dentada GT2 del eje Y + poleas (tope correa <= 75.5 < 82.5)
  addCorreaGT2Y(col, MATS, {
    x: 0,
    yCenter: 2,
    z: 70.2,
    width: 6.5,
    length: 326,
    thick: 2.2,
    pitch: 8,
  });
  addPoleaConBridas(col, MATS, {
    x: 0,
    y: -158,
    z: 68.5,
    axis: "x",
    radius: 6.5,
    width: 9.2,
    flangeR: 7.8,
  });
  addPoleaConBridas(col, MATS, {
    x: 0,
    y: 162,
    z: 68.5,
    axis: "x",
    radius: 6.5,
    width: 9.2,
    flangeR: 7.8,
  });

  // Tensor frontal del eje Y (sobresale sutilmente en el centro delantero de la base)
  const tensHousing = cajaRedondeada(44, 18, 22, 3.0, 3);
  tensHousing.translate(0, DIM.baseYFront - 3.5, 44.5);
  col.add(MATS.shellPanel, tensHousing);
  const tensPlate = cajaRedondeada(34, 4.5, 15, 1.5, 2);
  tensPlate.translate(0, DIM.baseYFront - 12.2, 44.5);
  col.add(MATS.darkMatte, tensPlate);
  const tensKnob = cilindro(6.8, 7.6, 8.0, "y", 20);
  tensKnob.translate(0, DIM.baseYFront - 16.5, 44.5);
  col.add(MATS.darkMetal, tensKnob);
  // Estriado fino del pomo tensor (moleteado pegado al cuerpo cilíndrico)
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * Math.PI * 2;
    const rib = cajaRedondeada(1.0, 6.8, 1.0, 0.25, 1);
    rib.translate(Math.cos(a) * 6.55, DIM.baseYFront - 16.5, 44.5 + Math.sin(a) * 6.55);
    col.add(MATS.shellTrim, rib);
  }
  addTornilloAllen(col, MATS, -12.5, DIM.baseYFront - 14.3, 44.5, "y", 1.5, 0.5, -1);
  addTornilloAllen(col, MATS, 12.5, DIM.baseYFront - 14.3, 44.5, "y", 1.5, 0.5, -1);

  // Motor NEMA Y trasero (integrado en resalte trasero biselado, tope z = 78 < 82.5)
  const yMotorShell = cajaRedondeada(50, 22, 46, 5.0, 3);
  yMotorShell.translate(0, DIM.baseYBack + 6.0, 41.0);
  col.add(MATS.shellFrame, yMotorShell);
  const yMotorBody = cajaRedondeada(38, 14, 38, 3.0, 2);
  yMotorBody.translate(0, DIM.baseYBack + 11.2, 40.0);
  col.add(MATS.darkMetal, yMotorBody);
  const yMotorCap = cilindro(9.5, 9.5, 2.2, "y", 20);
  yMotorCap.translate(0, DIM.baseYBack + 18.6, 40.0);
  col.add(MATS.pulleyMetal, yMotorCap);
  for (const dx of [-13, 13]) {
    for (const dz of [-13, 13]) {
      addTornilloAllen(col, MATS, dx, DIM.baseYBack + 18.2, 40.0 + dz, "y", 1.3, 0.4, 1);
    }
  }

  // Panel trasero de alimentación: toma IEC + interruptor rojo + fusible
  const psuPanel = cajaRedondeada(46, 6.0, 24, 1.6, 2);
  psuPanel.translate(-128, DIM.baseYBack + 1.0, 36.0);
  col.add(MATS.darkMatte, psuPanel);
  const iecSocket = cajaRedondeada(22, 4.5, 16, 1.2, 2);
  iecSocket.translate(-136, DIM.baseYBack + 3.0, 36.0);
  col.add(MATS.rubber, iecSocket);
  const redSwitch = cajaRedondeada(9.5, 5.5, 14.0, 1.0, 2);
  redSwitch.translate(-114, DIM.baseYBack + 3.8, 36.0);
  col.add(MATS.redAccent, redSwitch);

  // --- 2.4 Pórtico monolítico de fundición a presión oscuro (Ender-3 V3) ---
  // Un SOLO contorno cerrado en U invertida (cero `holes` que puedan fallar en earcut!).
  // El bisel bG expande la forma +bG hacia fuera en XZ, así que contraemos exterior -bG
  // y agrandamos el vano interior +bG + 0.6 para garantizar caras reales:
  //   interior X >= 158.6 mm (beam <= 156.7), interior techo Z >= 448.6 mm (head <= 442.0).
  const bG = 2.6;
  const hIn = DIM.gantryInnerX + bG + 0.6; // cara interior real en ±158.6
  const hTop = DIM.topBarBottomZ + bG + 0.6; // cara inferior real del arco en 448.6
  const oFoot = DIM.gantryFootOuterX - bG;
  const oCol = DIM.gantryOuterX - bG;
  const oTop = DIM.topBarTopZ - bG;

  const gantryArch = new THREE.Shape();
  // Empezamos en el pie derecho exterior y recorremos en sentido horario/antihorario limpio
  gantryArch.moveTo(oFoot, 58.0);
  gantryArch.lineTo(oFoot, 112.0);
  gantryArch.quadraticCurveTo(oCol + 3.0, 148.0, oCol, 186.0);
  gantryArch.lineTo(oCol, 424.0);
  gantryArch.quadraticCurveTo(oCol, oTop, 134.0, oTop);
  gantryArch.lineTo(-134.0, oTop);
  gantryArch.quadraticCurveTo(-oCol, oTop, -oCol, 424.0);
  gantryArch.lineTo(-oCol, 186.0);
  gantryArch.quadraticCurveTo(-oCol - 3.0, 148.0, -oFoot, 112.0);
  gantryArch.lineTo(-oFoot, 58.0);
  // Bajamos hacia el borde interior izquierdo y subimos por el arco interior
  gantryArch.lineTo(-hIn, 58.0);
  gantryArch.lineTo(-hIn, 418.0);
  gantryArch.quadraticCurveTo(-hIn, hTop, -124.0, hTop);
  gantryArch.lineTo(124.0, hTop);
  gantryArch.quadraticCurveTo(hIn, hTop, hIn, 418.0);
  gantryArch.lineTo(hIn, 58.0);
  gantryArch.closePath();

  // Profundidad del arco de fundición: y ∈ [28.0, 82.0] (54 mm)
  const gantryDepth = DIM.colYBack - DIM.colYFront;
  const gantryMesh = extruirY(gantryArch, gantryDepth, bG, 4, 18);
  gantryMesh.translate(0, DIM.colYCenter, 0);
  col.add(MATS.shellFrame, gantryMesh);

  // Zócalos escalonados en la unión columna-base (aspecto de pieza fundida atornillada)
  for (const sx of [-1, 1]) {
    const colFoot = cajaRedondeada(36, 70, 32, 4.5, 3);
    colFoot.translate(sx * 177.5, DIM.colYCenter, 72.0);
    col.add(MATS.shellPanel, colFoot);

    const colFootRim = cajaRedondeada(38, 72, 6.0, 1.5, 2);
    colFootRim.translate(sx * 177.5, DIM.colYCenter, 62.5);
    col.add(MATS.darkMatte, colFootRim);

    // Tornillos estructurales visibles del pórtico de fundición
    for (const fy of [30, 55, 80]) {
      addTornilloAllen(col, MATS, sx * 195.8, fy, 74.0, "x", 2.0, 0.7, sx);
    }

    // Rebaje longitudinal frontal y trasero en cada columna (evita apariencia de prisma liso)
    const frontRecess = cajaRedondeada(14.5, 2.2, 268, 2.5, 2);
    frontRecess.translate(sx * 173.5, DIM.colYFront + 0.1, 278.0);
    col.add(MATS.shellPanelInset, frontRecess);

    const frontRib = cajaRedondeada(5.5, 2.4, 248, 1.2, 2);
    frontRib.translate(sx * 173.5, DIM.colYFront - 0.6, 278.0);
    col.add(MATS.shellTrim, frontRib);

    const backRecess = cajaRedondeada(14.5, 2.2, 268, 2.5, 2);
    backRecess.translate(sx * 173.5, DIM.colYBack - 0.1, 278.0);
    col.add(MATS.shellPanelInset, backRecess);

    const sidePanel = cajaRedondeada(2.4, 30, 250, 3.0, 2);
    sidePanel.translate(sx * (DIM.gantryOuterX - 0.4), DIM.colYCenter, 286.0);
    col.add(MATS.shellPanelInset, sidePanel);

    // Tapas integradas de hombro CoreXZ (más esbeltas y con visor circular de polea)
    const shoulderCap = cajaRedondeada(28, 56, 18, 6.0, 3);
    shoulderCap.translate(sx * 172.5, DIM.colYCenter, 456.0);
    col.add(MATS.shellPanel, shoulderCap);
    const pulleyCap = cilindro(7.2, 7.6, 2.4, "y", 22);
    pulleyCap.translate(sx * 172.5, DIM.colYFront - 0.8, 456.0);
    col.add(MATS.pulleyMetal, pulleyCap);
    addTornilloAllen(col, MATS, sx * 172.5, DIM.colYFront - 2.0, 456.0, "y", 1.9, 0.6, -1);

    // Motores CoreXZ en la base trasera de cada columna (z = 60..104, fuera de beam en X >= 159.5!)
    const xzMotorBox = cajaRedondeada(36, 46, 54, 4.5, 3);
    xzMotorBox.translate(sx * 178.0, 108.0, 88.0);
    col.add(MATS.shellPanel, xzMotorBox);
    const xzMotor = cajaRedondeada(28, 38, 40, 2.5, 2);
    xzMotor.translate(sx * 178.0, 114.0, 86.0);
    col.add(MATS.darkMetal, xzMotor);

    // Varilla vertical lineal Z cromada (dentro de la columna: borde interior |x| = 157.2 > beam 156.6)
    const zRod = cilindro(DIM.zRodR, DIM.zRodR, 356, "z", 20);
    zRod.translate(sx * DIM.zRodX, DIM.zRodY, 266.0);
    col.add(MATS.steelPolished, zRod);

    // Soporte inferior y superior de la varilla Z (fuera del recorrido Z de beam en X)
    for (const sz of [88.0, 444.0]) {
      const zClamp = cajaRedondeada(18, 22, 12, 2.2, 2);
      zClamp.translate(sx * 165.0, DIM.zRodY, sz);
      col.add(MATS.darkMetal, zClamp);
    }

    // Correa CoreXZ vertical que corre detrás/exterior en la columna (y = 68, x = ±163.5)
    const zBelt = cajaRedondeada(2.2, 6.2, 344, 0.4, 1);
    zBelt.translate(sx * 163.5, 68.0, 264.0);
    col.add(MATS.rubber, zBelt);

    // Polea superior CoreXZ alojada en el hombro (z = 440, fuera de beam en X >= 159.5)
    addPoleaConBridas(col, MATS, {
      x: sx * 168.0,
      y: 68.0,
      z: 440.0,
      axis: "x",
      radius: 7.5,
      width: 8.5,
      flangeR: 9.0,
    });
  }

  // Detalles moldeados del travesaño superior (arco de fundición + asa frontal sutil)
  const topTrimBar = cajaRedondeada(236, 42, 4.0, 1.5, 2);
  topTrimBar.translate(0, DIM.colYCenter, 488.8);
  col.add(MATS.shellPanel, topTrimBar);

  const topFrontRecess = cajaRedondeada(216, 2.6, 18.0, 2.5, 2);
  topFrontRecess.translate(0, DIM.colYFront + 0.1, 469.5);
  col.add(MATS.shellPanelInset, topFrontRecess);

  const topFrontStrip = cajaRedondeada(192, 2.4, 4.6, 1.2, 2);
  topFrontStrip.translate(0, DIM.colYFront - 0.5, 469.5);
  col.add(MATS.shellTrim, topFrontStrip);

  // Pequeños resaltes/costillas inferiores de refuerzo en las esquinas del travesaño
  for (const sx of [-1, 1]) {
    const cornerBolt = cilindro(3.0, 3.0, 1.8, "y", 14);
    cornerBolt.translate(sx * 138.0, DIM.colYFront - 0.8, 469.5);
    col.add(MATS.darkMetal, cornerBolt);
    addTornilloAllen(col, MATS, sx * 138.0, DIM.colYFront - 1.5, 469.5, "y", 1.5, 0.5, -1);
  }

  // --- 2.5 Pantalla táctil vertical de 4.3" a la derecha (ficha.json: a la derecha) ---
  // Elevada limpiamente por encima de la cubierta superior de la base (z >= 66 > 64) y
  // montada sobre un brazo sólido en L desde el faldón derecho (cero penetración ni huecos!).
  const armBase = cajaRedondeada(18, 28, 20, 3.0, 3);
  armBase.translate(188.0, -148.0, 39.0);
  col.add(MATS.shellFrame, armBase);

  const armBracket = cajaRedondeada(16, 18, 34, 2.8, 3);
  armBracket.translate(196.0, -148.0, 56.0);
  col.add(MATS.darkMetal, armBracket);

  // Carcasa de pantalla vertical (56 × 94 mm) mirando al frente (-Y), inclinada atrás 26°
  // Centro en z = 112.0 -> borde inferior en ~69.5 mm (> 64.0 de baseTopDeck!)
  const screenPivot = new THREE.Group();
  screenPivot.position.set(188.0, -166.0, 112.0);
  screenPivot.rotation.set(THREE.MathUtils.degToRad(26), 0, THREE.MathUtils.degToRad(-12));
  screenPivot.updateMatrixWorld(true);

  const scrFrame = extruirY(rectRedondeado(56, 94, 7.0), 10.5, 2.0, 3, 12);
  scrFrame.applyMatrix4(screenPivot.matrixWorld);
  col.add(MATS.darkMatte, scrFrame);

  const scrTrim = extruirY(rectRedondeado(53.5, 91.5, 6.0), 1.8, 0.4, 1, 10);
  scrTrim.translate(0, -5.0, 0);
  scrTrim.applyMatrix4(screenPivot.matrixWorld);
  col.add(MATS.shellTrim, scrTrim);

  // Vidrio táctil negro brillante (sin texto ni logos)
  const scrGlass = extruirY(rectRedondeado(48.0, 82.0, 3.6), 1.0, 0.2, 1, 10);
  scrGlass.translate(0, -5.8, 0);
  scrGlass.applyMatrix4(screenPivot.matrixWorld);
  col.add(MATS.glassScreen, scrGlass);

  // Bisagra trasera cilíndrica conectada al brazo en L
  const scrHinge = cilindro(6.5, 6.5, 22, "x", 16);
  scrHinge.translate(0, 6.8, -18.0);
  scrHinge.applyMatrix4(screenPivot.matrixWorld);
  col.add(MATS.darkMetal, scrHinge);

  // Puntal sólido que ata el soporte en L a la bisagra trasera (cero piezas flotantes)
  const hingeWorld = new THREE.Vector3(0, 6.8, -18.0).applyMatrix4(screenPivot.matrixWorld);
  const strut = tuboCurvo(
    [
      [196.0, -148.0, 56.0],
      [196.0, -148.0, 72.0],
      [hingeWorld.x, hingeWorld.y, hingeWorld.z],
    ],
    5.8,
    14,
    10
  );
  col.add(MATS.darkMetal, strut);

  // --- 2.6 Soporte lateral izquierdo de bobina (compacto) + sensor de filamento ---
  // Mantiene el ancho exterior cerca de ~433 mm y queda fuera de beam (|x| >= 188)
  const spoolBracket = cajaRedondeada(20, 40, 28, 3.5, 3);
  spoolBracket.translate(-194.0, DIM.colYCenter, 344.0);
  col.add(MATS.shellPanel, spoolBracket);

  const spoolArm = cajaRedondeada(22, 18, 12, 2.5, 2);
  spoolArm.translate(-206.0, DIM.colYCenter, 348.0);
  col.add(MATS.darkMetal, spoolArm);

  // Eje porta-bobina escalonado con tope final (perfil industrial limpio sin bobina puesta)
  const spoolShaft = cilindro(12.2, 12.2, 18, "x", 20);
  spoolShaft.translate(-207.0, DIM.colYCenter, 348.0);
  col.add(MATS.pulleyMetal, spoolShaft);
  const spoolLip = cilindro(15.2, 15.2, 3.2, "x", 22);
  spoolLip.translate(-215.5, DIM.colYCenter, 348.0);
  col.add(MATS.darkMatte, spoolLip);
  addTornilloAllen(col, MATS, -217.0, DIM.colYCenter, 348.0, "x", 2.4, 0.7, -1);

  // Sensor de filamento lateral izquierdo (y tubo guía fijo que rodea el pórtico por fuera)
  const sensorBox = cajaRedondeada(18, 30, 32, 3.2, 3);
  sensorBox.translate(-196.0, DIM.colYCenter - 4.0, 396.0);
  col.add(MATS.darkMatte, sensorBox);
  const sensorAccent = cajaRedondeada(14, 16, 4.0, 1.0, 2);
  sensorAccent.translate(-197.5, DIM.colYCenter - 4.0, 412.5);
  col.add(MATS.shellTrim, sensorAccent);

  // Guía PTFE fija por el exterior izquierdo hasta el travesaño superior (fuera de beam y head)
  const fixedPtfe = tuboCurvo(
    [
      [-196.0, DIM.colYCenter - 4.0, 413.0],
      [-196.0, DIM.colYCenter - 2.0, 450.0],
      [-184.0, DIM.colYCenter + 6.0, 480.0],
      [-148.0, DIM.colYCenter + 18.0, 488.0],
      [-118.0, DIM.colYCenter + 24.0, 486.0],
    ],
    2.2,
    26,
    8
  );
  col.add(MATS.ptfeTube, fixedPtfe);

  // Racor metálico del tubo fijo en el hombro superior
  const topGuideClip = cajaRedondeada(12, 12, 8.0, 1.8, 2);
  topGuideClip.translate(-118.0, DIM.colYCenter + 24.0, 485.0);
  col.add(MATS.darkMetal, topGuideClip);

  return col.buildGroup("base", [0, 0, 0]);
}

// ============================================================================
// 3. NODO 2: PLATE (pos = [0, 0, F], cara superior en z = 0)
// ============================================================================
function buildPlate() {
  const col = crearColector();

  const hw = DIM.peiW / 2; // 117.5
  const hd = DIM.peiD / 2; // 117.5
  const r = 6.0;

  // Silueta de la chapa PEI texturizada con lengüeta frontal de agarre (Ender-3 V3)
  const plateShape = new THREE.Shape();
  plateShape.moveTo(-hw + r, -hd);
  plateShape.lineTo(-30, -hd);
  plateShape.quadraticCurveTo(-24, -hd, -22, -hd - 4.0);
  plateShape.lineTo(-20, -hd - DIM.tabDepth + 3.0);
  plateShape.quadraticCurveTo(-19, -hd - DIM.tabDepth, -14, -hd - DIM.tabDepth);
  plateShape.lineTo(14, -hd - DIM.tabDepth);
  plateShape.quadraticCurveTo(19, -hd - DIM.tabDepth, 20, -hd - DIM.tabDepth + 3.0);
  plateShape.lineTo(22, -hd - 4.0);
  plateShape.quadraticCurveTo(24, -hd, 30, -hd);
  plateShape.lineTo(hw - r, -hd);
  plateShape.absarc(hw - r, -hd + r, r, -Math.PI / 2, 0, false);
  plateShape.lineTo(hw, hd - r);
  plateShape.absarc(hw - r, hd - r, r, 0, Math.PI / 2, false);
  plateShape.lineTo(-hw + r, hd);
  plateShape.absarc(-hw + r, hd - r, r, Math.PI / 2, Math.PI, false);
  plateShape.lineTo(-hw, -hd + r);
  plateShape.absarc(-hw + r, -hd + r, r, Math.PI, Math.PI * 1.5, false);

  // Cara superior continua de la placa PEI en z = 0.000
  const peiTop = new THREE.ShapeGeometry(plateShape, 12);
  const posAttr = peiTop.attributes.position;
  const uvArr = new Float32Array(posAttr.count * 2);
  const spanX = DIM.peiW;
  const spanY = DIM.peiD + DIM.tabDepth;
  const y0 = -hd - DIM.tabDepth;
  for (let i = 0; i < posAttr.count; i++) {
    uvArr[i * 2] = (posAttr.getX(i) + hw) / spanX;
    uvArr[i * 2 + 1] = (posAttr.getY(i) - y0) / spanY;
  }
  peiTop.setAttribute("uv", new THREE.BufferAttribute(uvArr, 2));
  col.add(MATS.peiPlate, peiTop);

  // Canto metálico de la chapa PEI (tope en z = -0.10 -> cero z-fighting)
  const peiBody = extruirZ(plateShape, 1.2, 0.2, 2, 10);
  peiBody.translate(0, 0, -1.3);
  col.add(MATS.peiEdge, peiBody);

  // Ranuras táctiles en la lengüeta frontal (estrictamente z <= -0.05 para plate.max.z = 0.000)
  for (let i = -1; i <= 1; i++) {
    const grip = cajaRedondeada(22, 1.1, 0.3, 0.12, 1);
    grip.translate(0, -hd - 6.0 + i * 2.5, -0.22);
    col.add(MATS.darkMatte, grip);
  }

  // Lámina magnética + cama calefactada de aluminio + aislante térmico inferior
  const magSheet = cajaRedondeada(233, 233, 1.4, 0.4, 1);
  magSheet.translate(0, 0, -2.0);
  col.add(MATS.rubber, magSheet);

  const aluBed = extruirZ(rectRedondeado(234, 234, 5.5), 4.0, 0.7, 2, 10);
  aluBed.translate(0, 0, -6.7);
  col.add(MATS.aluminumBrushed, aluBed);

  const bedUnder = extruirZ(rectRedondeado(222, 222, 8.0), 3.0, 0.8, 2, 10);
  bedUnder.translate(0, 0, -9.7);
  col.add(MATS.darkMatte, bedUnder);

  // Dos topes/esquineras traseras de alineación de la placa PEI (estrictamente z <= -0.1)
  for (const sx of [-1, 1]) {
    const alignTab = cajaRedondeada(16, 10, 5.4, 1.4, 2);
    alignTab.translate(sx * 94, hd + 1.5, -2.9);
    col.add(MATS.shellTrim, alignTab);
  }

  // Bastidor en H bajo la cama (portacama de fundición)
  const spiderCenter = cajaRedondeada(114, 148, 5.2, 1.8, 2);
  spiderCenter.translate(0, 0, -15.0);
  col.add(MATS.darkMetal, spiderCenter);

  for (const sy of [-1, 1]) {
    const arm = cajaRedondeada(194, 22, 4.6, 1.6, 2);
    arm.translate(0, sy * 84, -14.6);
    col.add(MATS.darkMetal, arm);
  }

  // Separadores rígidos de nivelación en las 4 esquinas
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      const spacer = cilindro(6.8, 7.6, 5.4, "z", 14);
      spacer.translate(sx * 86, sy * 84, -11.4);
      col.add(MATS.rubber, spacer);
      const boss = cilindro(4.5, 4.5, 2.2, "z", 12);
      boss.translate(sx * 86, sy * 84, -17.8);
      col.add(MATS.aluminumBrushed, boss);
    }
  }

  // Bloques lineales Y (LM10UU) montados sobre las dos varillas en x = ±40
  // Estrictamente z >= -28.0 (en mundo >= 82.0 > 79.2 tope varillas Y!)
  for (const sx of [-1, 1]) {
    for (const sy of [-46, 46]) {
      const bearingBlock = cajaRedondeada(22, 34, 9.8, 2.2, 2);
      bearingBlock.translate(sx * DIM.yRailX, sy, -22.6);
      col.add(MATS.shellFrame, bearingBlock);

      for (const dy of [-17.4, 17.4]) {
        const ring = cilindro(5.2, 5.2, 1.4, "y", 16);
        ring.translate(sx * DIM.yRailX, sy + dy, -22.6);
        col.add(MATS.steelPolished, ring);
      }
    }
  }

  // Pinza de correa GT2 bajo la cama
  const beltClamp = cajaRedondeada(20, 26, 8.8, 1.5, 2);
  beltClamp.translate(0, 0, -22.4);
  col.add(MATS.darkMetal, beltClamp);

  // Pasacables y mazo térmico trasero (estrictamente z >= -26.5)
  const bedBoot = cajaRedondeada(22, 18, 9.0, 2.4, 2);
  bedBoot.translate(-52, 114, -13.0);
  col.add(MATS.rubber, bedBoot);

  const bedCable = tuboCurvo(
    [
      [-52, 122, -13.0],
      [-52, 138, -15.5],
      [-42, 146, -21.0],
      [-26, 136, -22.5],
      [-18, 112, -18.5],
    ],
    3.4,
    24,
    10
  );
  col.add(MATS.rubber, bedCable);

  return col.buildGroup("plate", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 4. NODO 3: BEAM (pos = [0, 0, F], siempre z >= 14, y >= 23.2 para cero cruce con head)
// ============================================================================
function buildBeam() {
  const col = crearColector();

  // --- 4.1 Viga horizontal del eje X (aluminio oscuro anodizado con rebajes) ---
  // Sección YZ: frente en y = 30.0 (raíl MGN12 delante en 23.2..30.0), trasera en y = 55.0
  // Altura en z: 27.0 .. 61.0 (34 mm)
  const beamSec = new THREE.Shape();
  beamSec.moveTo(30.2, 30.5);
  beamSec.lineTo(33.7, 27.0);
  beamSec.lineTo(51.5, 27.0);
  beamSec.lineTo(55.0, 30.5);
  beamSec.lineTo(55.0, 57.5);
  beamSec.lineTo(51.5, 61.0);
  beamSec.lineTo(33.7, 61.0);
  beamSec.lineTo(30.2, 57.5);
  beamSec.closePath();
  col.add(MATS.shellFrame, extruirX(beamSec, 286.0, 1.0, 2, 8));

  // Franja superior e inferior de acabado grafito medio
  const topBevelBar = cajaRedondeada(276, 18.0, 3.2, 1.0, 2);
  topBevelBar.translate(0, 42.6, 60.4);
  col.add(MATS.shellPanel, topBevelBar);

  const backTrim = cajaRedondeada(274, 3.4, 22.0, 1.2, 2);
  backTrim.translate(0, 54.4, 44.0);
  col.add(MATS.shellPanelInset, backTrim);

  // Canales frontales para correas GT2 del eje X
  for (const rz of [34.2, 55.2]) {
    const slot = cajaRedondeada(282, 2.0, 4.4, 0.5, 1);
    slot.translate(0, 29.8, rz);
    col.add(MATS.darkMatte, slot);

    const xBelt = new THREE.BoxGeometry(286, 1.8, 3.4);
    xBelt.translate(0, 28.0, rz);
    col.add(MATS.rubber, xBelt);
  }

  // --- 4.2 Guía lineal frontal MGN12 real (yFront = 23.2 -> +0.4 mm libre tras head.max.y!) ---
  addGuiaLinealMGNX(col, MATS, {
    length: 280,
    yFront: DIM.xRailYFront,
    depth: DIM.xRailDepth,
    zCenter: DIM.xRailZCenter,
    height: DIM.xRailH,
    boltStep: 25,
  });

  // --- 4.3 Carros terminales Z (CoreXZ) ---
  // Estrictamente |x| ∈ [141.0, 156.6] (0.6 mm libres a la varilla Z en 157.2, 1.4 mm a columna en 158.0!)
  // Y en Y: y ∈ [25.0, 62.0] (100% libres frente a head.max.x + 110 = 139.0!)
  // Y en Z: z ∈ [22.0, 62.5] (>= 14 mm obligatorio!)
  for (const sx of [-1, 1]) {
    // Bloque principal del carro Z
    const endCarriage = cajaRedondeada(15.2, 36.0, 38.0, 3.0, 3);
    endCarriage.translate(sx * 148.8, 44.0, 42.5);
    col.add(MATS.shellPanel, endCarriage);

    // Junta de separación oscura entre viga y carro
    const joint = cajaRedondeada(2.2, 30.0, 34.0, 0.6, 1);
    joint.translate(sx * 141.8, 43.0, 43.5);
    col.add(MATS.darkMatte, joint);

    // Placa lateral exterior satinada con 4 tornillos Allen
    const outerPlate = cajaRedondeada(1.8, 30.0, 32.0, 1.0, 2);
    outerPlate.translate(sx * 155.7, 44.0, 42.5);
    col.add(MATS.shellTrim, outerPlate);

    for (const dy of [-9, 9]) {
      for (const dz of [-10, 10]) {
        addTornilloAllen(col, MATS, sx * 156.1, 44.0 + dy, 42.5 + dz, "x", 1.3, 0.45, sx);
      }
    }

    // Poleas CoreXZ internas del carro X (en la parte superior/inferior del bloque)
    addPoleaConBridas(col, MATS, {
      x: sx * 148.8,
      y: 35.0,
      z: 34.0,
      axis: "x",
      radius: 5.0,
      width: 6.4,
      flangeR: 6.2,
    });
    addPoleaConBridas(col, MATS, {
      x: sx * 148.8,
      y: 35.0,
      z: 55.0,
      axis: "x",
      radius: 5.0,
      width: 6.4,
      flangeR: 6.2,
    });

    // Tapa protectora frontal del carro Z
    const cap = cajaRedondeada(14.0, 4.2, 22.0, 1.2, 2);
    cap.translate(sx * 148.8, 26.8, 44.5);
    col.add(MATS.darkMatte, cap);
  }

  // Canal trasero compacto de cables en beam (y <= 59.5)
  for (const cx of [-80, 0, 80]) {
    const clip = cajaRedondeada(11, 5.2, 9.0, 1.4, 2);
    clip.translate(cx, 56.6, 44.0);
    col.add(MATS.darkMatte, clip);
  }
  const beamCable = tuboCurvo(
    [
      [-142, 57.5, 44.0],
      [-60, 58.2, 43.0],
      [0, 58.2, 44.0],
      [60, 58.2, 43.0],
      [142, 57.5, 44.0],
    ],
    2.0,
    24,
    8
  );
  col.add(MATS.rubber, beamCable);

  return col.buildGroup("beam", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 5. NODO 4: HEAD (pos = [0, 0, F], punta boquilla en (0, 0, 0), max.y <= 22.8)
// ============================================================================
function buildHead() {
  const col = crearColector();

  // --- 5.1 Boquilla de latón tipo Unicorn (z = 0.000 .. 5.8, r <= 3.0 << 6.0) ---
  const nozzleProf = [
    [0.01, 0.04],
    [0.24, 0.04],
    [0.42, 0.0],
    [0.68, 0.0],
    [2.35, 2.5],
    [2.35, 3.1],
    [2.95, 3.6],
    [2.95, 5.7],
    [1.7, 5.9],
    [0.01, 5.9],
  ];
  col.add(MATS.brassNozzle, revolucionZ(nozzleProf, 24));

  const nozzleHex = cilindro(3.05, 3.05, 1.5, "z", 6);
  nozzleHex.translate(0, 0, 4.45);
  col.add(MATS.brassNozzle, nozzleHex);

  // --- 5.2 Calcetín de silicona (con bisel 0.7: 5.2 - 0.7 = 4.5 > 4.0 mm) ---
  const sockSec = new THREE.Shape();
  sockSec.moveTo(-4.6, 5.2);
  sockSec.lineTo(6.2, 5.2);
  sockSec.lineTo(7.4, 7.2);
  sockSec.lineTo(7.4, 15.2);
  sockSec.lineTo(-6.2, 15.2);
  sockSec.lineTo(-6.2, 8.2);
  sockSec.closePath();
  col.add(MATS.rubber, extruirX(sockSec, 13.4, 0.7, 3, 8));

  // --- 5.3 Disipador cerámico / bloque de aletas ---
  const heatsinkCore = cajaRedondeada(12.2, 11.2, 13.4, 0.8, 2);
  heatsinkCore.translate(0, 1.0, 21.8);
  col.add(MATS.aluminumBrushed, heatsinkCore);
  for (let i = 0; i < 5; i++) {
    const fin = cajaRedondeada(15.4, 12.8, 1.0, 0.2, 1);
    fin.translate(0, 0.6, 16.6 + i * 2.4);
    col.add(MATS.aluminumBrushed, fin);
  }

  // --- 5.4 Conductos de aire duales laterales (dejan el frente 100% libre a 35°!) ---
  // Con bisel 1.0: perfil empieza en z = 8.0 -> mínimo real z = 7.0 > 4.0 mm
  for (const sx of [-1, 1]) {
    const ductShape = new THREE.Shape();
    if (sx > 0) {
      ductShape.moveTo(15.6, 28.0);
      ductShape.lineTo(24.6, 28.0);
      ductShape.lineTo(24.6, 18.8);
      ductShape.quadraticCurveTo(24.0, 11.4, 17.0, 8.4);
      ductShape.lineTo(10.8, 8.0);
      ductShape.lineTo(10.0, 11.0);
      ductShape.quadraticCurveTo(15.0, 13.6, 16.6, 19.6);
      ductShape.closePath();
    } else {
      ductShape.moveTo(-24.6, 28.0);
      ductShape.lineTo(-15.6, 28.0);
      ductShape.lineTo(-16.6, 19.6);
      ductShape.quadraticCurveTo(-15.0, 13.6, -10.0, 11.0);
      ductShape.lineTo(-10.8, 8.0);
      ductShape.lineTo(-17.0, 8.4);
      ductShape.quadraticCurveTo(-24.0, 11.4, -24.6, 18.8);
      ductShape.closePath();
    }
    const ductBody = extruirY(ductShape, 15.0, 1.0, 3, 10);
    ductBody.translate(0, 1.8, 0);
    col.add(MATS.darkMatte, ductBody);

    const outlet = new THREE.BoxGeometry(1.4, 8.2, 2.0);
    outlet.rotateY(sx * THREE.MathUtils.degToRad(26));
    outlet.translate(sx * 10.2, 1.4, 9.2);
    col.add(MATS.rubber, outlet);
  }

  // --- 5.5 Chasis central del cabezal (estrictamente y <= 18.0 para el cuerpo) ---
  // Frente inferior despejado desde z = 25.0 en |x| <= 12 -> 35° libre sobre boquilla y calcetín!
  const coreBody = extruirY(rectRedondeado(53.0, 44.0, 8.5), 29.0, 2.4, 3, 12);
  coreBody.translate(0, 2.5, 48.0);
  col.add(MATS.darkMatte, coreBody);

  // Rejillas laterales de refrigeración (flancos X)
  for (const sx of [-1, 1]) {
    const recess = cajaRedondeada(2.0, 18.0, 23.0, 1.0, 2);
    recess.translate(sx * 26.2, -0.2, 43.0);
    col.add(MATS.rubber, recess);
    for (let i = 0; i < 4; i++) {
      const slat = cajaRedondeada(2.3, 16.0, 1.6, 0.4, 1);
      slat.translate(sx * 26.5, -0.2, 35.0 + i * 5.0);
      col.add(MATS.shellTrim, slat);
    }
  }

  // --- 5.6 Tapa frontal abombada Ender-3 V3 (tono headCover más claro para destacar) ---
  const coverGap = extruirY(rectRedondeado(49.5, 41.5, 7.5), 2.8, 0.5, 1, 10);
  coverGap.translate(0, -12.8, 48.5);
  col.add(MATS.rubber, coverGap);

  const frontCover = tapaAbombada({
    width: 52.0,
    height: 43.5,
    depth: 11.4,
    dome: 3.0,
    segsU: 40,
    segsV: 32,
  });
  frontCover.translate(0, -17.2, 48.5); // ápice suavemente abombado en y ≈ -23.95
  col.add(MATS.headCover, frontCover);

  // Detalle horizontal inferior en la tapa (toma de aire estilizada)
  const chinScoop = cajaRedondeada(24, 2.4, 3.8, 1.0, 2);
  chinScoop.translate(0, -22.2, 34.0);
  col.add(MATS.rubber, chinScoop);
  const chinBlade = cajaRedondeada(20, 2.0, 1.0, 0.35, 1);
  chinBlade.translate(0, -22.8, 34.0);
  col.add(MATS.shellTrim, chinBlade);

  // Ventilador frontal de 7 aspas inclinadas (sin apariencia de emblema de marca)
  const fanZ = 51.0;
  const bezelProf = [
    [10.2, 0.0],
    [13.8, 0.0],
    [13.4, 1.2],
    [12.0, 2.5],
    [10.2, 2.5],
  ];
  const ringBezel = revolucionZ(bezelProf, 32);
  ringBezel.rotateX(Math.PI / 2);
  ringBezel.translate(0, -22.8, fanZ); // falda encastrada dentro del domo -> borde limpio en -25.3
  col.add(MATS.shellFrame, ringBezel);

  const ringWell = cilindro(10.35, 10.35, 0.5, "y", 28);
  ringWell.translate(0, -24.25, fanZ); // estrictamente delante del ápice del domo (-23.95)
  col.add(MATS.rubber, ringWell);

  addRotorVentilador(col, MATS, {
    x: 0,
    y: -24.65,
    z: fanZ,
    radius: 9.8,
    axis: "y",
    bladeCount: 7,
    hubRatio: 0.3,
    thickness: 1.4,
    bladeThick: 0.85,
    pitch: 0.44,
  });

  // Rejilla protectora fina horizontal de 3 lamas (estética técnica real)
  for (const dz of [-4.6, 0.0, 4.6]) {
    const chord = 2 * Math.sqrt(Math.max(1, 10.2 * 10.2 - dz * dz));
    const louver = cajaRedondeada(chord, 0.45, 0.8, 0.16, 1);
    louver.translate(0, -25.18, fanZ + dz);
    col.add(MATS.darkMatte, louver);
  }

  // --- 5.7 Extrusor superior, racor PTFE y palanca de bloqueo ---
  const extTop = cajaRedondeada(34.0, 18.0, 8.2, 2.2, 2);
  extTop.translate(0, 1.5, 71.0);
  col.add(MATS.shellFrame, extTop);

  // Racor metálico neumático para el tubo PTFE (tope <= 82.0 mm)
  const ptfeBoss = cilindro(4.2, 4.8, 5.2, "z", 16);
  ptfeBoss.translate(0, 0.0, 77.2);
  col.add(MATS.steelPolished, ptfeBoss);
  const ptfeCollet = cilindro(3.3, 3.3, 1.8, "z", 14);
  ptfeCollet.translate(0, 0.0, 80.5);
  col.add(MATS.darkMatte, ptfeCollet);

  // Palanca de desbloqueo del extrusor (pequeño detalle rojo sobrio)
  const lockLever = cajaRedondeada(8.5, 5.0, 4.2, 1.0, 2);
  lockLever.translate(-12.5, -2.5, 74.5);
  col.add(MATS.redAccent, lockLever);

  // Bota y lazo corto de cable USB/cabezal (queda en y <= 21.5, z <= 81.8)
  const cableBoot = cajaRedondeada(10.0, 8.0, 7.0, 2.0, 2);
  cableBoot.translate(15.0, 7.5, 71.5);
  col.add(MATS.rubber, cableBoot);
  const cableLoop = tuboCurvo(
    [
      [15.0, 7.5, 74.5],
      [16.0, 12.0, 79.0],
      [16.0, 17.8, 76.0],
      [15.0, 19.2, 65.0],
      [14.5, 18.0, 56.0],
    ],
    2.1,
    20,
    8
  );
  col.add(MATS.rubber, cableLoop);

  // --- 5.8 Patín trasero deslizante (y_max EXACTO = 22.6 mm -> +0.7 mm libres a tornillos beam!) ---
  const carriageBlock = cajaRedondeada(34.0, 5.6, 20.0, 1.2, 2);
  carriageBlock.translate(0, 19.8, DIM.xRailZCenter); // y: 17.0 .. 22.6 exacto
  col.add(MATS.darkMetal, carriageBlock);

  for (const sx of [-1, 1]) {
    const wiper = cajaRedondeada(3.2, 5.4, 19.0, 0.7, 1);
    wiper.translate(sx * 17.3, 19.7, DIM.xRailZCenter); // y: 17.0 .. 22.4
    col.add(MATS.rubber, wiper);
  }

  addTornilloAllen(col, MATS, -12, 16.9, 55.0, "y", 1.4, 0.45, 1);
  addTornilloAllen(col, MATS, 12, 16.9, 55.0, "y", 1.4, 0.45, 1);

  return col.buildGroup("head", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 6. Ensamblaje de escena y exportación
// ============================================================================
const scene = new THREE.Scene();
scene.name = "creality_ender_3_v3";
scene.add(buildBase(), buildPlate(), buildBeam(), buildHead());

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
console.log(`Generado ${OUT_GLB} (${Math.round(bytes / 1024)} kB)`);
