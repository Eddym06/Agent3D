// prusa-mk4s/modelo.mjs
// Modelo 3D procedural de una impresora tipo Prusa MK4S (estructura i3) para Agent3D.
// Usa el kit reutilizable de la skill modelos-impresoras.
// Unidades: milímetros (mm). Sistema: +Z arriba, +X derecha, frente mirando a -Y.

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
  tuboCurvo,
  addTornilloAllen,
  addPoleaConBridas,
  addRotorVentilador,
  addHusilloZ,
} from "../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const OUT_GLB = join(__dirname, "modelo.glb");
const FICHA = JSON.parse(readFileSync(join(__dirname, "ficha.json"), "utf8"));

// ============================================================================
// 1. Medidas nombradas (mm), alineadas con prusa-mk4s/ficha.json
// ============================================================================
const [PRINT_X, PRINT_Y, PRINT_Z] = FICHA.cama; // [250, 210, 220]
const HX = PRINT_X / 2; // 125
const HY = PRINT_Y / 2; // 105

const DIM = {
  // Referencia global
  bedHeightF: 76.0, // Altura de la cara superior de la cama (z=0 en plate) sobre el suelo
  printX: PRINT_X,
  printY: PRINT_Y,
  printZ: PRINT_Z,
  nozzleClearZ: FICHA.boquilla, // 4 mm
  beamClearZ: FICHA.barra, // 14 mm

  // Base: patas y perfiles 3030
  footH: 10.0,
  railX: 102.0, // Centros X de perfiles 3030 (ancho 30 -> ±87 .. ±117)
  railSize: 30.0,
  railZBot: 10.0,
  railZTop: 40.0,
  railYFront: -184.0,
  railYBack: 176.0,

  // Placas frontal y trasera del bastidor Y (chapa 6 mm)
  endPlateThick: 6.0,
  endPlateW: 248.0, // x: -124 .. +124
  endPlateZBot: 10.0,
  endPlateZTop: 48.0, // bajo 51.0 (F + plateMinZ)
  frontPlateY: -187.0, // centro Y (-190 .. -184)
  rearPlateY: 179.0, // centro Y (+176 .. +182)

  // Eje Y (varillas lisas Ø10 + correa central)
  yRodX: 76.0,
  yRodR: 5.0,
  yRodZ: 45.7, // z: 40.7 .. 50.7 (0.3 mm bajo plate=51.0, 0.8 mm bajo umbral 51.5)
  yBeltZ: 38.0, // correa centrada en x=0

  // Cama (plate, origen en centro de la cara superior z=0)
  peiW: PRINT_X + 4.0, // 254 mm (-127 .. +127)
  peiD: PRINT_Y + 4.0, // 214 mm (-107 .. +107)
  peiThick: 0.8,
  pcbThick: 3.0,
  plateMinZ: -25.0, // fondo exacto de soportes de rodamientos -> F + plateMinZ = 51.0

  // Marco vertical plano de chapa (arch en y = 48..54)
  archYFront: 48.0,
  archYBack: 54.0,
  archThick: 6.0,
  archYCenter: 51.0,
  archInnerX: 146.0, // 19 mm libre respecto a plate (±127)
  archOuterX: 204.0, // ancho marco = 408 mm
  archTopZ: 402.0, // +2 mm para holgura limpia sobre beam a z=220
  archInnerTopZ: 376.0, // 7.9 mm libre sobre beam max (76+220+72.1=368.1)

  // Eje Z (varillas lisas Ø10 + husillos T8)
  zRodX: 168.0, // cara interior 163.0 -> 5.9 mm libre de head barrido (±157.1)
  zRodR: 5.0,
  zRodY: 31.0, // mismo plano Y que varillas X
  zLeadX: 187.0,
  zLeadR: 4.0,
  zTopBracketBotZ: 372.0, // 3.9 mm libre sobre beam max (368.1)
  zTopBracketTopZ: 390.0,
  zBotBracketTopZ: 66.0, // 26 mm libre bajo beam bottom en z_print=0 (92)

  // Carro X (beam, origen en (0, 0, F))
  xRodR: 5.0,
  xRodLowZ: 22.0, // 17.0 .. 27.0 (>= barra 14)
  xRodHighZ: 61.0, // 56.0 .. 66.0 (distancia entre centros = 39 mm)
  xRodY: 31.0,
  xRodHalfLen: 159.5, // entra justo hasta la cara interna de X-ends (±160)
  xEndInnerX: 160.0,
  xEndOuterX: 196.0,
  xEndMinZ: 16.0, // >= 14 obligatorio
  xEndMaxZ: 70.0, // a z=220 llega a 76+220+70 = 366 < 370

  // Cabezal Nextruder (head, origen en punta boquilla (0,0,0))
  headMaxHalfX: 32.0, // barrido en X: -157 .. +157
  headMinY: -27.0,
  headMaxY: 37.5, // 10.5 mm libre delante del marco (y=48)
};

// ============================================================================
// 2. Paleta de materiales físicos calibrada (negro antracita neutro + naranja)
// ============================================================================
const BASE_MATS = crearMaterialesOscuros({
  size: 384,
  xMin: -DIM.peiW / 2,
  xMax: DIM.peiW / 2,
  yMin: -DIM.peiD / 2 - 9,
  yMax: DIM.peiD / 2 + 5,
  borderHalfX: HX - 2.0,
  borderHalfY: HY - 2.0,
});

const MATS = {
  ...BASE_MATS,
  frameBlack: new THREE.MeshStandardMaterial({
    name: "frameBlack",
    color: 0x26272a, // Chapa de aluminio anodizado negro satinado
    roughness: 0.4,
    metalness: 0.36,
  }),
  extrusion3030: new THREE.MeshStandardMaterial({
    name: "extrusion3030",
    color: 0x333538, // Perfiles 3030 ligeramente más claros que la chapa
    roughness: 0.38,
    metalness: 0.46,
  }),
  printedBlack: new THREE.MeshStandardMaterial({
    name: "printedBlack",
    color: 0x2e3033, // Piezas PETG negras mate
    roughness: 0.56,
    metalness: 0.05,
  }),
  prusaOrange: new THREE.MeshStandardMaterial({
    name: "prusaOrange",
    color: 0xe25a1b, // Naranja señal característico satinado-mate
    roughness: 0.42,
    metalness: 0.04,
  }),
  filamentOrange: new THREE.MeshStandardMaterial({
    name: "filamentOrange",
    color: 0xc94f19, // Bobina de filamento naranja ligeramente más profunda
    roughness: 0.34,
    metalness: 0.02,
  }),
  psuBody: new THREE.MeshStandardMaterial({
    name: "psuBody",
    color: 0x3d3f42, // Carcasa fuente alimentación gris grafito metálico
    roughness: 0.46,
    metalness: 0.32,
  }),
  heatbedPcb: new THREE.MeshStandardMaterial({
    name: "heatbedPcb",
    color: 0x1d1f22, // PCB MK52 negro mate
    roughness: 0.48,
    metalness: 0.16,
  }),
};

// ============================================================================
// 3. Helpers locales (agujeros circulares y perfiles de extrusión)
// ============================================================================
function circuloHole(cx, cy, r, segs = 20) {
  const p = new THREE.Path();
  p.absarc(cx, cy, r, 0, Math.PI * 2, true);
  return p;
}

function perfil3030(size = 30) {
  const h = size / 2;
  const r = 1.6;
  const slotW = 8.2;
  const slotD = 5.2;
  const lipW = 4.2;
  const lipD = 1.8;
  const s = new THREE.Shape();

  // Arranca en esquina inferior izquierda y dibuja 4 caras con ranura en T real
  const edgePts = (side) => {
    const pts = [
      [-h + r, -h],
      [-lipW, -h],
      [-lipW, -h + lipD],
      [-slotW, -h + lipD],
      [-slotW, -h + slotD],
      [slotW, -h + slotD],
      [slotW, -h + lipD],
      [lipW, -h + lipD],
      [lipW, -h],
      [h - r, -h],
    ];
    const ca = Math.cos((side * Math.PI) / 2);
    const sa = Math.sin((side * Math.PI) / 2);
    return pts.map(([x, y]) => [x * ca - y * sa, x * sa + y * ca]);
  };

  const p0 = edgePts(0);
  s.moveTo(p0[0][0], p0[0][1]);
  for (let side = 0; side < 4; side++) {
    const ep = edgePts(side);
    for (let i = side === 0 ? 1 : 0; i < ep.length; i++) s.lineTo(ep[i][0], ep[i][1]);
    // Pequeño chaflán de esquina
    const next = edgePts((side + 1) % 4)[0];
    s.lineTo(next[0], next[1]);
  }
  s.closePath();
  return s;
}

// ============================================================================
// 4. Construcción de BASE (origen (0,0,0), suelo en z=0)
// ============================================================================
function buildBase() {
  const col = crearColector();

  // 4.1 Patas de goma antivibración (z = 0 .. 10)
  const footPositions = [
    [-DIM.railX, -158],
    [DIM.railX, -158],
    [-DIM.railX, 148],
    [DIM.railX, 148],
    [-178, DIM.archYCenter],
    [178, DIM.archYCenter],
  ];
  for (const [fx, fy] of footPositions) {
    const pad = revolucionZ(
      [
        [0, 0],
        [10.2, 0],
        [11.4, 2.0],
        [10.8, 7.5],
        [8.5, 10.0],
        [0, 10.0],
      ],
      20
    );
    pad.translate(fx, fy, 0);
    col.add(MATS.rubber, pad);
  }

  // 4.2 Dos perfiles 3030 de aluminio anodizado negro a lo largo de Y
  const railLen = DIM.railYBack - DIM.railYFront;
  const railYMid = (DIM.railYFront + DIM.railYBack) / 2;
  const p3030 = perfil3030(DIM.railSize);
  for (const s of [-1, 1]) {
    const g = extruirY(p3030, railLen, 0.25, 1, 6);
    g.translate(s * DIM.railX, railYMid, DIM.railZBot + DIM.railSize / 2);
    col.add(MATS.extrusion3030, g);
  }

  // 4.3 Placas frontal y trasera del bastidor Y (chapa 6 mm con rebajes y biseles)
  const makeEndPlate = (yCenter, isFront) => {
    const s = new THREE.Shape();
    const hw = DIM.endPlateW / 2; // 124
    const z0 = DIM.endPlateZBot; // 10
    const z1 = DIM.endPlateZTop; // 48
    s.moveTo(-hw + 8, z0);
    s.lineTo(hw - 8, z0);
    s.lineTo(hw, z0 + 8);
    s.lineTo(hw, z1 - 10);
    s.lineTo(hw - 12, z1);
    s.lineTo(DIM.yRodX + 14, z1);
    s.lineTo(DIM.yRodX + 10, z1 - 3.0);
    s.lineTo(-DIM.yRodX - 10, z1 - 3.0);
    s.lineTo(-DIM.yRodX - 14, z1);
    s.lineTo(-hw + 12, z1);
    s.lineTo(-hw, z1 - 10);
    s.lineTo(-hw, z0 + 8);
    s.closePath();

    // Aligeramiento decorativo central a ambos lados
    for (const side of [-1, 1]) {
      s.holes.push(huecoRectRedondeado(side * 42, 26, 36, 16, 4));
    }

    const g = extruirY(s, DIM.endPlateThick, 0.6, 2, 8);
    g.translate(0, yCenter, 0);
    col.add(MATS.frameBlack, g);

    // Tornillos M5 que fijan la placa a las testas de los 3030
    const yOut = yCenter + (isFront ? -DIM.endPlateThick / 2 : DIM.endPlateThick / 2);
    const dir = isFront ? -1 : 1;
    for (const sx of [-DIM.railX, DIM.railX]) {
      for (const sz of [18, 32]) {
        addTornilloAllen(col, MATS, sx, yOut, sz, "y", 2.8, 1.4, dir);
      }
    }
  };
  makeEndPlate(DIM.frontPlateY, true);
  makeEndPlate(DIM.rearPlateY, false);

  // 4.4 Eje Y: 2 varillas lisas cromadas Ø10 + soportes impresos negro/naranja
  const yRodLen = DIM.railYBack - DIM.railYFront + 2;
  for (const s of [-1, 1]) {
    const rod = cilindro(DIM.yRodR, DIM.yRodR, yRodLen, "y", 20);
    rod.translate(s * DIM.yRodX, railYMid, DIM.yRodZ);
    col.add(MATS.steelPolished, rod);

    // Soportes de varilla en ambos extremos (top = 50.6 < 51.5)
    for (const [yy, isFront] of [
      [-178.0, true],
      [170.0, false],
    ]) {
      const holder = cajaRedondeada(18.0, 12.0, 13.0, 2.0, 2);
      holder.translate(s * DIM.yRodX, yy, 44.1); // top = 50.6
      col.add(MATS.printedBlack, holder);

      const cap = cajaRedondeada(19.0, 6.0, 3.0, 1.0, 2);
      cap.translate(s * DIM.yRodX, yy + (isFront ? -2.0 : 2.0), 49.0); // top = 50.5
      col.add(MATS.prusaOrange, cap);

      addTornilloAllen(
        col,
        MATS,
        s * DIM.yRodX,
        yy + (isFront ? -12.0 : 12.0),
        43.5,
        "y",
        1.7,
        0.9,
        isFront ? -1 : 1
      );
    }
  }

  // 4.5 Correa central Y, tensor frontal naranja y motor Y trasero
  const beltLen = 344.0;
  for (const bz of [DIM.yBeltZ - 3.6, DIM.yBeltZ + 3.6]) {
    const b = cajaRedondeada(6.0, beltLen, 1.6, 0.3, 1);
    b.translate(0, railYMid, bz);
    col.add(MATS.rubber, b);
  }
  // Tensor e idler frontal (z top <= 50.0 < 51.5)
  const frontIdlerHousing = cajaRedondeada(22.0, 24.0, 16.0, 2.2, 2);
  frontIdlerHousing.translate(0, -172.0, 39.0);
  col.add(MATS.printedBlack, frontIdlerHousing);

  const tensionBlock = cajaRedondeada(15.0, 14.0, 13.5, 1.8, 2);
  tensionBlock.translate(0, -181.5, 39.0);
  col.add(MATS.prusaOrange, tensionBlock);
  addTornilloAllen(col, MATS, 0, -190.2, 39.0, "y", 2.1, 1.4, -1);

  addPoleaConBridas(col, MATS, {
    x: 0,
    y: -170.0,
    z: DIM.yBeltZ,
    axis: "x",
    radius: 5.5,
    width: 7.5,
    flangeR: 7.0,
  });

  // Motor NEMA 17 Y detrás de la placa trasera (max.z = 50.0 < 51.5)
  const yMotorMount = cajaRedondeada(46.0, 8.0, 38.0, 2.0, 2);
  yMotorMount.translate(0, 184.0, 30.0);
  col.add(MATS.printedBlack, yMotorMount);

  const yMotorBody = cajaRedondeada(42.0, 34.0, 41.0, 3.0, 2);
  yMotorBody.translate(0, 203.0, 29.5); // z: 9.0 .. 50.0 (< 51.0)
  col.add(MATS.darkMetal, yMotorBody);

  const yMotorAccent = cajaRedondeada(42.6, 8.0, 41.6, 3.0, 2);
  yMotorAccent.translate(0, 203.0, 29.5);
  col.add(MATS.darkMatte, yMotorAccent);

  // Eje + polea trasera Y
  addPoleaConBridas(col, MATS, {
    x: 0,
    y: 169.0,
    z: DIM.yBeltZ,
    axis: "x",
    radius: 5.5,
    width: 7.5,
    flangeR: 7.0,
  });

  // 4.6 Módulo pantalla delantera xLCD (max.z <= 50.2 < 51.5)
  for (const s of [-1, 1]) {
    const armShape = new THREE.Shape();
    armShape.moveTo(-189.0, 12.0);
    armShape.lineTo(-189.0, 34.0);
    armShape.lineTo(-210.0, 38.0);
    armShape.lineTo(-234.0, 18.0);
    armShape.lineTo(-232.0, 10.0);
    armShape.closePath();
    const arm = extruirX(armShape, 12.0, 1.0, 2, 6);
    arm.translate(s * 54.0, 0, 0);
    col.add(MATS.printedBlack, arm);

    // Detalle naranja lateral en el soporte
    const trim = cajaRedondeada(3.0, 14.0, 8.0, 1.0, 1);
    trim.translate(s * 60.5, -206.0, 22.0);
    col.add(MATS.prusaOrange, trim);
  }

  // Carcasa inclinada del xLCD (inclinación 44° hacia el usuario)
  const lcdTilt = -0.78; // rad (~ -44.7°)
  const lcdCenter = new THREE.Vector3(0, -220.0, 28.5);
  const putLcdPart = (mat, geom, lx = 0, ly = 0, lz = 0) => {
    geom.translate(lx, ly, lz);
    geom.rotateX(lcdTilt);
    geom.translate(lcdCenter.x, lcdCenter.y, lcdCenter.z);
    col.add(mat, geom);
  };

  // Cuerpo trasero y bisel frontal
  putLcdPart(MATS.printedBlack, cajaRedondeada(144.0, 20.0, 52.0, 3.2, 3), 0, 4.0, 0);
  putLcdPart(MATS.prusaOrange, cajaRedondeada(139.0, 3.2, 47.0, 2.2, 2), 0, -5.8, 0);
  putLcdPart(MATS.darkMatte, cajaRedondeada(135.0, 3.5, 43.0, 1.8, 2), 0, -6.9, 0);

  // Pantalla de cristal oscuro apagado (sin letras ni logos)
  putLcdPart(MATS.glassScreen, cajaRedondeada(86.0, 2.0, 35.0, 1.2, 2), -17.5, -8.3, 1.2);

  // Ranura sutil inferior para lector USB/SD lateral simulada
  const usbSlot = cajaRedondeada(2.2, 12.0, 6.0, 0.6, 1);
  putLcdPart(MATS.rubber, usbSlot, -72.0, 2.0, -4.0);

  // Mando giratorio (rotary encoder) con aro naranja y botón de reinicio
  const knobRing = cilindro(12.2, 12.2, 3.0, "y", 28);
  putLcdPart(MATS.prusaOrange, knobRing, 46.5, -9.2, 2.0);
  const knobBody = cilindro(10.6, 10.0, 10.5, "y", 28);
  putLcdPart(MATS.printedBlack, knobBody, 46.5, -14.5, 2.0);
  const knobTop = cilindro(8.2, 8.2, 1.4, "y", 24);
  putLcdPart(MATS.darkMetal, knobTop, 46.5, -19.8, 2.0);
  // Pequeña hendidura táctil del mando
  const knobDivot = cilindro(2.4, 2.4, 1.0, "y", 16);
  putLcdPart(MATS.rubber, knobDivot, 46.5, -20.4, 6.0);

  // Botón reset pequeño bajo el mando
  const resetRing = cilindro(4.2, 4.2, 2.0, "y", 18);
  putLcdPart(MATS.darkMetal, resetRing, 46.5, -9.0, -14.5);
  const resetBtn = cilindro(2.9, 2.9, 3.6, "y", 16);
  putLcdPart(MATS.prusaOrange, resetBtn, 46.5, -10.4, -14.5);

  // Rejilla de ventilación lateral del módulo LCD
  for (let i = -2; i <= 2; i++) {
    const slot = cajaRedondeada(1.8, 12.0, 3.2, 0.5, 1);
    putLcdPart(MATS.rubber, slot, 71.8, 4.0, i * 6.5);
  }

  // 4.7 Marco vertical plano icónico (chapa aluminio anodizado negro 6 mm)
  const arch = new THREE.Shape();
  const ox = DIM.archOuterX; // 204
  const ix = DIM.archInnerX; // 146
  const topZ = DIM.archTopZ; // 400
  const shZ = 342.0; // inicio del chaflán hexagonal superior
  const topCornerX = 166.0;

  arch.moveTo(-ox, 10.0);
  arch.lineTo(-ix, 10.0);
  arch.lineTo(-ix, DIM.archInnerTopZ - 14.0);
  arch.absarc(-ix + 14.0, DIM.archInnerTopZ - 14.0, 14.0, Math.PI, Math.PI / 2, true);
  arch.lineTo(ix - 14.0, DIM.archInnerTopZ);
  arch.absarc(ix - 14.0, DIM.archInnerTopZ - 14.0, 14.0, Math.PI / 2, 0, true);
  arch.lineTo(ix, 10.0);
  arch.lineTo(ox, 10.0);
  arch.lineTo(ox, shZ);
  arch.lineTo(topCornerX, topZ);
  arch.lineTo(-topCornerX, topZ);
  arch.lineTo(-ox, shZ);
  arch.closePath();

  // Ranuras de aligeramiento discretas en las piernas del arco (muy arriba/abajo para look mecánico)
  for (const s of [-1, 1]) {
    arch.holes.push(huecoRectRedondeado(s * 175.0, 195.0, 16.0, 74.0, 4.0));
  }

  const archMesh = extruirY(arch, DIM.archThick, 0.7, 2, 12);
  archMesh.translate(0, DIM.archYCenter, 0);
  col.add(MATS.frameBlack, archMesh);

  // Tornillos discretos en las caras frontales de las columnas del arco
  for (const s of [-1, 1]) {
    for (const sz of [106, 152, 238, 286]) {
      addTornilloAllen(col, MATS, s * 175.0, DIM.archYFront, sz, "y", 2.0, 0.9, -1);
    }
  }

  // Detalle de bisel/costilla estructural horizontal frontal sutil (sobre z=389..397)
  const topRib = cajaRedondeada(260.0, 1.4, 8.0, 1.2, 2);
  topRib.translate(0, DIM.archYFront - 0.5, 389.0);
  col.add(MATS.extrusion3030, topRib);

  // Escuadras robustas que atan el arco vertical a los perfiles 3030 (z = 10..40, bajo 51.0)
  for (const s of [-1, 1]) {
    // Brazo horizontal inferior de amarre al perfil 3030
    const gusset = cajaRedondeada(46.0, 56.0, 26.0, 2.5, 2);
    gusset.translate(s * 130.0, 46.0, 23.0);
    col.add(MATS.printedBlack, gusset);

    const flangePlate = cajaRedondeada(32.0, 22.0, 6.0, 1.5, 2);
    flangePlate.translate(s * DIM.railX, 50.0, 42.0);
    col.add(MATS.frameBlack, flangePlate);

    for (const bx of [s * 94, s * 110]) {
      addTornilloAllen(col, MATS, bx, 50.0, 45.2, "z", 2.0, 1.1, 1);
    }

    // Refuerzo diagonal trasero bajo (detrás del arco, fuera de |x|<127)
    const rearStrut = new THREE.Shape();
    rearStrut.moveTo(54.0, 12.0);
    rearStrut.lineTo(132.0, 12.0);
    rearStrut.lineTo(132.0, 24.0);
    rearStrut.lineTo(54.0, 74.0);
    rearStrut.closePath();
    const strutGeom = extruirX(rearStrut, 12.0, 1.2, 2, 6);
    strutGeom.translate(s * 149.0, 0, 0);
    col.add(MATS.printedBlack, strutGeom);
  }

  // 4.8 Eje Z: soportes inferiores con motores NEMA 17, varillas lisas Ø10, husillos T8 y soportes superiores
  for (const s of [-1, 1]) {
    // Soporte inferior del motor Z (x: 152 .. 204, y: 12 .. 48, z: 10 .. 66)
    const zBotBlock = cajaRedondeada(48.0, 38.0, 14.0, 2.2, 2);
    zBotBlock.translate(s * 176.0, 31.0, 58.0); // plataforma motor z: 51..65
    col.add(MATS.printedBlack, zBotBlock);

    const zBotAccent = cajaRedondeada(49.0, 24.0, 4.0, 1.0, 1);
    zBotAccent.translate(s * 176.0, 31.0, 63.0);
    col.add(MATS.prusaOrange, zBotAccent);

    const zBotSide = cajaRedondeada(48.0, 10.0, 52.0, 2.0, 2);
    zBotSide.translate(s * 176.0, 44.0, 38.0);
    col.add(MATS.printedBlack, zBotSide);

    // Motor NEMA 17 del eje Z (z: 10 .. 51)
    const zMotor = cajaRedondeada(41.0, 40.0, 40.0, 3.0, 2);
    zMotor.translate(s * DIM.zLeadX, 30.0, 31.0); // z: 11..51
    col.add(MATS.darkMetal, zMotor);
    const zMotorBand = cajaRedondeada(41.6, 40.6, 8.0, 2.8, 2);
    zMotorBand.translate(s * DIM.zLeadX, 30.0, 31.0);
    col.add(MATS.darkMatte, zMotorBand);

    // Acoplador flexible de aluminio sobre el motor Z (z: 65..78)
    const coupler = cilindro(9.5, 9.5, 16.0, "z", 22);
    coupler.translate(s * DIM.zLeadX, DIM.zRodY, 72.0);
    col.add(MATS.aluminumBrushed, coupler);
    for (const cz of [68.5, 72.0, 75.5]) {
      const slot = cilindro(9.7, 9.7, 0.9, "z", 22);
      slot.translate(s * DIM.zLeadX, DIM.zRodY, cz);
      col.add(MATS.rubber, slot);
    }

    // Tornillos frontales de soporte Z inferior
    for (const bx of [s * 162, s * 190]) {
      addTornilloAllen(col, MATS, bx, 12.0, 58.0, "y", 1.8, 0.9, -1);
    }

    // Varilla lisa cromada vertical Z (Ø10 mm, z: 54 .. 384)
    const zRod = cilindro(DIM.zRodR, DIM.zRodR, 330.0, "z", 20);
    zRod.translate(s * DIM.zRodX, DIM.zRodY, 54.0 + 165.0);
    col.add(MATS.steelPolished, zRod);

    // Husillo trapezoidal T8 Z (z: 74 .. 374) usando helper del kit
    addHusilloZ(col, MATS, {
      x: s * DIM.zLeadX,
      y: DIM.zRodY,
      zStart: 74.0,
      zEnd: 374.0,
      rOuter: DIM.zLeadR,
      rInner: 3.3,
      pitch: 3.8,
      ribHeight: 1.3,
      segs: 12,
    });

    // Soporte superior de varilla Z (z: 372 .. 388, x: ±160 .. ±198 -> libre de head ±157.1!)
    const zTopBlock = cajaRedondeada(38.0, 32.0, 16.0, 2.2, 2);
    zTopBlock.translate(s * 179.0, 33.0, 380.0); // x: 160..198, z: 372..388
    col.add(MATS.printedBlack, zTopBlock);

    const zTopOrange = cajaRedondeada(26.0, 22.0, 4.0, 1.2, 2);
    zTopOrange.translate(s * 174.0, DIM.zRodY, 390.2); // x: 161..187, z: 388.2..392.2 (sin z-fighting!)
    col.add(MATS.prusaOrange, zTopOrange);

    for (const bx of [s * 166, s * 188]) {
      addTornilloAllen(col, MATS, bx, 17.0, 380.0, "y", 1.7, 0.9, -1);
    }
    // Tapa superior del casquillo de rodamiento
    const zRodCap = cilindro(6.4, 6.4, 2.2, "z", 18);
    zRodCap.translate(s * DIM.zRodX, DIM.zRodY, 393.3);
    col.add(MATS.darkMetal, zRodCap);
  }

  // 4.9 Fuente de alimentación (PSU) lado derecho trasero (x: 152..204, y: 55..170)
  const psuHousing = cajaRedondeada(50.0, 114.0, 206.0, 3.0, 3);
  psuHousing.translate(178.0, 112.0, 162.0); // z: 59 .. 265
  col.add(MATS.psuBody, psuHousing);

  // Tapa superior sutil biselada de la PSU para evitar sombreado plano
  const psuLid = cajaRedondeada(46.0, 108.0, 4.0, 1.4, 2);
  psuLid.translate(178.0, 112.0, 265.2);
  col.add(MATS.frameBlack, psuLid);

  // Tapa inferior negra con conector IEC y botón de encendido rojo
  const psuBottom = cajaRedondeada(51.0, 115.0, 32.0, 2.4, 2);
  psuBottom.translate(178.0, 112.0, 56.0);
  col.add(MATS.printedBlack, psuBottom);

  // Cartela inferior que apoya la PSU limpiamente sobre el refuerzo trasero
  const psuFoot = cajaRedondeada(44.0, 74.0, 18.0, 2.0, 2);
  psuFoot.translate(176.0, 96.0, 31.0); // z: 22 .. 40
  col.add(MATS.printedBlack, psuFoot);

  const iecSocket = cajaRedondeada(22.0, 14.0, 28.0, 1.2, 1);
  iecSocket.translate(178.0, 169.0, 56.0);
  col.add(MATS.rubber, iecSocket);

  const rockerSwitch = cajaRedondeada(12.0, 6.0, 17.0, 1.0, 1);
  rockerSwitch.translate(160.0, 170.0, 56.0);
  col.add(MATS.redAccent, rockerSwitch);

  // Rejillas de ventilación laterales/traseras de la PSU
  for (let i = 0; i < 8; i++) {
    const vent = cajaRedondeada(1.8, 52.0, 3.8, 0.5, 1);
    vent.translate(203.1, 116.0, 108.0 + i * 16.0);
    col.add(MATS.rubber, vent);
  }
  // Abrazadera superior naranja/negra de sujeción de la PSU al arco
  const psuClamp = cajaRedondeada(54.0, 22.0, 12.0, 2.0, 2);
  psuClamp.translate(178.0, 64.0, 267.0);
  col.add(MATS.printedBlack, psuClamp);
  const psuClampTrim = cajaRedondeada(55.0, 8.0, 5.0, 1.0, 1);
  psuClampTrim.translate(178.0, 64.0, 271.0);
  col.add(MATS.prusaOrange, psuClampTrim);

  // 4.10 Caja de electrónica xBuddy lado izquierdo trasero (x: -204..-150, y: 55..168)
  const buddyBox = cajaRedondeada(46.0, 112.0, 134.0, 3.5, 2);
  buddyBox.translate(-177.0, 111.0, 116.0); // z: 49 .. 183
  col.add(MATS.printedBlack, buddyBox);

  const buddyDoor = cajaRedondeada(4.5, 100.0, 120.0, 2.4, 2);
  buddyDoor.translate(-200.5, 111.0, 116.0);
  col.add(MATS.frameBlack, buddyDoor);

  // Ranuras de ventilación xBuddy + pasacables naranja
  for (let i = 0; i < 6; i++) {
    const slot = cajaRedondeada(2.0, 42.0, 3.2, 0.5, 1);
    slot.translate(-203.0, 108.0, 82.0 + i * 13.0);
    col.add(MATS.rubber, slot);
  }
  const buddyGland = cajaRedondeada(20.0, 18.0, 12.0, 1.6, 2);
  buddyGland.translate(-176.0, 114.0, 186.0);
  col.add(MATS.prusaOrange, buddyGland);
  addTornilloAllen(col, MATS, -203.0, 152.0, 116.0, "x", 2.0, 0.9, -1);

  // Cable fijo de alimentación PSU -> xBuddy oculto tras el zócalo (fuera de |x|<127)
  const pwrCable = tuboCurvo(
    [
      [172.0, 74.0, 40.0],
      [164.0, 62.0, 26.0],
      [110.0, 60.0, 19.0],
      [0.0, 60.0, 19.0],
      [-110.0, 60.0, 19.0],
      [-164.0, 62.0, 26.0],
      [-172.0, 74.0, 49.0],
    ],
    3.6,
    36,
    10
  );
  col.add(MATS.rubber, pwrCable);

  // 4.11 Portabobinas superior y bobina de filamento naranja (proporción más equilibrada, detrás de y=48 y arriba de z=402)
  const spoolClamp = cajaRedondeada(34.0, 18.0, 14.0, 2.2, 2);
  spoolClamp.translate(0, 52.0, 405.0);
  col.add(MATS.printedBlack, spoolClamp);

  const armShape = new THREE.Shape();
  armShape.moveTo(48.0, 402.0);
  armShape.lineTo(62.0, 402.0);
  armShape.lineTo(80.0, 490.0);
  armShape.lineTo(60.0, 490.0);
  armShape.lineTo(48.0, 420.0);
  armShape.closePath();
  const spoolArm = extruirX(armShape, 24.0, 2.0, 2, 8);
  spoolArm.translate(0, 0, 0);
  col.add(MATS.printedBlack, spoolArm);

  const armAccent = cajaRedondeada(18.0, 3.0, 30.0, 1.0, 1);
  armAccent.rotateX(0.18);
  armAccent.translate(0, 58.0, 450.0);
  col.add(MATS.prusaOrange, armAccent);

  // Eje portabobina (hacia +Y desde y=76 hasta y=142, centrado en z=484 -> fondo bobina 408 > 393.3 tope head!)
  const spoolAxisY = 109.0;
  const spoolCenterZ = 484.0;
  const spindle = cilindro(13.0, 13.0, 70.0, "y", 24);
  spindle.translate(0, spoolAxisY, spoolCenterZ);
  col.add(MATS.printedBlack, spindle);

  const spindleCap = cilindro(17.0, 14.5, 6.5, "y", 24);
  spindleCap.translate(0, 144.5, spoolCenterZ);
  col.add(MATS.prusaOrange, spindleCap);

  // Bobina de filamento compacta (Ø152 mm, ancho 56 mm) con ranuras curvas tipo radios (no lunares)
  const spoolR = 76.0;
  const spoolInnerR = 26.0;
  const flangeT = 4.2;
  const spoolHalfW = 28.0;
  const makeSpoolSlot = (aStart, aEnd, rIn, rOut) => {
    const p = new THREE.Path();
    const steps = 10;
    for (let i = 0; i <= steps; i++) {
      const a = aStart + ((aEnd - aStart) * i) / steps;
      const x = Math.cos(a) * rOut;
      const y = Math.sin(a) * rOut;
      if (i === 0) p.moveTo(x, y);
      else p.lineTo(x, y);
    }
    for (let i = steps; i >= 0; i--) {
      const a = aStart + ((aEnd - aStart) * i) / steps;
      p.lineTo(Math.cos(a) * rIn, Math.sin(a) * rIn);
    }
    p.closePath();
    return p;
  };
  for (const s of [-1, 1]) {
    const fl = new THREE.Shape();
    fl.absarc(0, 0, spoolR, 0, Math.PI * 2, false);
    fl.holes.push(circuloHole(0, 0, spoolInnerR, 28));
    // 5 arcos/radios anchos estilizados en cada ala
    for (let i = 0; i < 5; i++) {
      const baseA = (i / 5) * Math.PI * 2;
      fl.holes.push(makeSpoolSlot(baseA + 0.14, baseA + (Math.PI * 2) / 5 - 0.14, 36.0, 62.0));
    }
    const fg = extruirY(fl, flangeT, 0.7, 2, 24);
    fg.translate(0, spoolAxisY + s * (spoolHalfW - flangeT / 2), spoolCenterZ);
    col.add(MATS.darkMatte, fg);
  }

  // Rollo de filamento naranja con textura de vueltas continuas
  const filPts = [[68.5, -23.2]];
  for (let i = 0; i < 20; i++) {
    const z0 = -22.8 + i * 2.28;
    filPts.push([70.8, z0 + 0.55], [70.8, z0 + 1.55], [69.0, z0 + 2.15]);
  }
  filPts.push([68.5, 23.2], [spoolInnerR, 23.2], [spoolInnerR, -23.2], [68.5, -23.2]);
  const filGeom = revolucionZ(filPts, 40);
  filGeom.rotateX(Math.PI / 2); // eje Z -> eje Y
  filGeom.translate(0, spoolAxisY, spoolCenterZ);
  col.add(MATS.filamentOrange, filGeom);

  return col.buildGroup("base", [0, 0, 0]);
}

// ============================================================================
// 5. Construcción de PLATE (origen (0, 0, F), cara superior z = 0)
// ============================================================================
function buildPlate() {
  const col = crearColector();

  // 5.1 Lámina magnética PEI texturizada con UV exactos + pestañas frontales
  const peiW = DIM.peiW; // 254
  const peiD = DIM.peiD; // 214
  const topShape = rectRedondeado(peiW, peiD, 4.0);
  // Pestaña sutil izquierda y derecha delante de y=-107 (para levantar la lámina)
  const peiGeo = extruirZ(topShape, DIM.peiThick, 0.12, 1, 8);
  peiGeo.translate(0, 0, -DIM.peiThick);
  col.add(MATS.peiEdge, peiGeo);

  // Cara superior texturizada continua (en z = 0.00 exactamente, sin z-fighting)
  const peiPlane = new THREE.PlaneGeometry(peiW - 0.8, peiD - 0.8, 1, 1);
  peiPlane.translate(0, 0, 0.0);
  // Ajustar UVs para que coincidan con crearTexturasPEI
  const uv = peiPlane.attributes.uv;
  for (let i = 0; i < uv.count; i++) {
    const px = peiPlane.attributes.position.getX(i);
    const py = peiPlane.attributes.position.getY(i);
    uv.setXY(
      i,
      (px + peiW / 2) / peiW,
      (py + peiD / 2 + 9) / (peiD + 14)
    );
  }
  uv.needsUpdate = true;
  col.add(MATS.peiPlate, peiPlane);

  // Dos pestañas frontales redondeadas para sujetar/retirar la chapa (y: -107 .. -116)
  for (const s of [-1, 1]) {
    const tab = cajaRedondeada(26.0, 12.0, DIM.peiThick, 0.2, 1);
    tab.translate(s * 102.0, -110.5, -DIM.peiThick / 2);
    col.add(MATS.peiEdge, tab);
  }

  // 5.2 Cama calefactada PCB MK52 (z: -3.8 .. -0.8)
  const pcbShape = rectRedondeado(peiW, peiD, 3.0);
  const pcb = extruirZ(pcbShape, DIM.pcbThick, 0.3, 1, 8);
  pcb.translate(0, 0, -DIM.peiThick - DIM.pcbThick);
  col.add(MATS.heatbedPcb, pcb);

  // Cubierta de cables trasera del heatbed (naranja + negro, compacta y: +107 .. +120)
  const cableCover = cajaRedondeada(34.0, 16.0, 9.0, 1.8, 2);
  cableCover.translate(-24.0, 112.0, -7.2);
  col.add(MATS.printedBlack, cableCover);
  const cableCoverAccent = cajaRedondeada(28.0, 12.0, 2.6, 0.8, 1);
  cableCoverAccent.translate(-24.0, 113.0, -11.4);
  col.add(MATS.prusaOrange, cableCoverAccent);

  // 5.3 Separadores metálicos (9 pilares entre cama PCB y carro Y)
  for (const sx of [-102, 0, 102]) {
    for (const sy of [-88, 0, 88]) {
      const post = cilindro(3.4, 3.4, 7.0, "z", 12);
      post.translate(sx, sy, -7.3);
      col.add(MATS.aluminumBrushed, post);
    }
  }

  // 5.4 Carro Y de fundición (silueta en X/H característica con rebajes)
  const frog = new THREE.Shape();
  frog.moveTo(-108, -94);
  frog.lineTo(108, -94);
  frog.lineTo(114, -84);
  frog.lineTo(114, 84);
  frog.lineTo(108, 94);
  frog.lineTo(-108, 94);
  frog.lineTo(-114, 84);
  frog.lineTo(-114, -84);
  frog.closePath();

  // Ventanas grandes de aligeramiento en el carro Y
  frog.holes.push(huecoRectRedondeado(-46, -42, 46, 46, 8));
  frog.holes.push(huecoRectRedondeado(46, -42, 46, 46, 8));
  frog.holes.push(huecoRectRedondeado(-46, 42, 46, 46, 8));
  frog.holes.push(huecoRectRedondeado(46, 42, 46, 46, 8));

  const frogGeom = extruirZ(frog, 6.0, 0.7, 2, 8);
  frogGeom.translate(0, 0, -16.8);
  col.add(MATS.darkMetal, frogGeom);

  // 5.5 Patines/soportes de rodamientos Y (x = ±76) y pinza de correa (x = 0)
  // Cota mínima estricta: z = -25.0 (F + (-25.0) = 51.0, sobre varillas top=50.2)
  const yBlockPositions = [
    [-DIM.yRodX, -52],
    [-DIM.yRodX, 52],
    [DIM.yRodX, 0],
  ];
  for (const [bx, by] of yBlockPositions) {
    const saddle = cajaRedondeada(19.0, 32.0, 8.2, 1.4, 2);
    saddle.translate(bx, by, -20.9); // z: -25.0 .. -16.8
    col.add(MATS.printedBlack, saddle);

    const strap = cajaRedondeada(20.0, 8.0, 4.0, 1.0, 1);
    strap.translate(bx, by, -22.8);
    col.add(MATS.prusaOrange, strap);
  }

  // Pinza central de correa Y (bajo carro en x=0, z: -25.0 .. -16.8)
  const beltClamp = cajaRedondeada(18.0, 30.0, 8.2, 1.4, 2);
  beltClamp.translate(0, 0, -20.9);
  col.add(MATS.prusaOrange, beltClamp);

  return col.buildGroup("plate", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 6. Construcción de BEAM (origen (0, 0, F), min.z >= 14 obligatorio)
// ============================================================================
function buildBeam() {
  const col = crearColector();

  // 6.1 Dos varillas lisas cromadas horizontales del eje X (Ø10 mm)
  // zLow = 22 (17..27), zHigh = 61 (56..66). Terminan en ±159.5 (caras internas de X-ends)
  for (const rz of [DIM.xRodLowZ, DIM.xRodHighZ]) {
    const rod = cilindro(DIM.xRodR, DIM.xRodR, DIM.xRodHalfLen * 2, "x", 20);
    rod.translate(0, DIM.xRodY, rz);
    col.add(MATS.steelPolished, rod);
  }

  // 6.2 Correa GT2 del eje X (dos ramales en y=31..35, entre z=36 y z=47)
  for (const bz of [36.5, 46.5]) {
    const belt = cajaRedondeada(DIM.xEndInnerX * 2, 2.0, 5.2, 0.3, 1);
    belt.translate(0, DIM.xRodY + 3.0, bz);
    col.add(MATS.rubber, belt);
  }

  // 6.3 Bloques laterales X-end con AGUJEROS REALES para varillas lisas Z y husillos T8
  // Así beam NUNCA atraviesa las varillas Z ni los husillos en ningún punto del recorrido.
  const makeXEnd = (side) => {
    const xIn = side * DIM.xEndInnerX; // ±160
    const xOut = side * DIM.xEndOuterX; // ±196
    const xMid = (xIn + xOut) / 2; // ±178
    const width = Math.abs(xOut - xIn); // 36

    // Perfil en planta XY con agujeros pasantes reales COMPENSANDO bevelSize de ExtrudeGeometry!
    // (bevelSize contrae los agujeros hacia dentro; sumamos bevel para garantizar >= 0.40 mm radial real)
    const bodyBevel = 0.55;
    const plan = rectRedondeado(width, 23.0, 3.0); // relativo a xMid, y=31
    const zRodLocal = side * DIM.zRodX - xMid; // ∓10
    const zLeadLocal = side * DIM.zLeadX - xMid; // ±9
    plan.holes.push(circuloHole(zRodLocal, 0, DIM.zRodR + 0.45 + bodyBevel, 24));
    plan.holes.push(circuloHole(zLeadLocal, 0, DIM.zLeadR + 0.45 + bodyBevel, 22));

    // Cuerpo principal del X-end (z: 16 .. 70)
    const body = extruirZ(plan, DIM.xEndMaxZ - DIM.xEndMinZ, bodyBevel, 2, 10);
    body.translate(xMid, DIM.zRodY, DIM.xEndMinZ);
    col.add(MATS.printedBlack, body);

    // Franjas/bridas naranjas superior e inferior con agujeros SIN escalar y bevel compensado
    const collarBevel = 0.35;
    const collarPlan = rectRedondeado(width + 1.4, 24.4, 3.2);
    collarPlan.holes.push(circuloHole(zRodLocal, 0, DIM.zRodR + 0.45 + collarBevel, 24));
    collarPlan.holes.push(circuloHole(zLeadLocal, 0, DIM.zLeadR + 0.45 + collarBevel, 22));
    for (const [fz, fh] of [
      [16.0, 4.2],
      [65.8, 4.2],
    ]) {
      const collar = extruirZ(collarPlan, fh, collarBevel, 1, 10);
      collar.translate(xMid, DIM.zRodY, fz);
      col.add(MATS.prusaOrange, collar);
    }

    // Tuerca trapezoidal decorativa naranja en la cara superior del husillo Z (bevel compensado)
    const nutBevel = 0.25;
    const nutShape = new THREE.Shape();
    nutShape.absarc(0, 0, 8.2, 0, Math.PI * 2, false);
    nutShape.holes.push(circuloHole(0, 0, DIM.zLeadR + 0.45 + nutBevel, 22));
    const nutFlange = extruirZ(nutShape, 2.2, nutBevel, 1, 16);
    nutFlange.translate(side * DIM.zLeadX, DIM.zRodY, DIM.xEndMaxZ - 0.1);
    col.add(MATS.prusaOrange, nutFlange);

    // Tornillos de apriete laterales frontales (y = 19.5)
    for (const bz of [24.0, 62.0]) {
      addTornilloAllen(col, MATS, xMid - side * 12, 19.5, bz, "y", 1.7, 0.9, -1);
    }
  };
  makeXEnd(-1); // izquierda (motor)
  makeXEnd(1); // derecha (tensor/idler)

  // 6.4 Motor NEMA 17 del eje X en el extremo izquierdo (y: 4..46, 2 mm delante del arco y=48!)
  const motorPlate = cajaRedondeada(4.0, 42.0, 42.0, 2.0, 2);
  motorPlate.translate(-198.0, 25.0, 41.5); // x: -200..-196, z: 20.5..62.5
  col.add(MATS.printedBlack, motorPlate);

  const xMotor = cajaRedondeada(34.0, 41.0, 41.0, 3.0, 2);
  xMotor.translate(-217.0, 25.0, 41.5); // x: -234..-200, y: 4.5..45.5 (< 48!)
  col.add(MATS.darkMetal, xMotor);

  const xMotorBand = cajaRedondeada(8.0, 41.6, 41.6, 2.8, 2);
  xMotorBand.translate(-217.0, 25.0, 41.5);
  col.add(MATS.darkMatte, xMotorBand);

  const xMotorAccent = cajaRedondeada(3.0, 14.0, 14.0, 1.5, 2);
  xMotorAccent.translate(-234.8, 25.0, 41.5);
  col.add(MATS.prusaOrange, xMotorAccent);

  // Polea del eje X derecha + tensor naranja (horquilla desplazada a x=199.8 -> 2 mm libre del husillo T8 en x=191!)
  const idlerArmTop = cajaRedondeada(11.0, 16.0, 4.2, 1.4, 2);
  idlerArmTop.translate(201.5, 31.0, 50.8);
  col.add(MATS.prusaOrange, idlerArmTop);
  const idlerArmBot = cajaRedondeada(11.0, 16.0, 4.2, 1.4, 2);
  idlerArmBot.translate(201.5, 31.0, 32.2);
  col.add(MATS.prusaOrange, idlerArmBot);
  const idlerBack = cajaRedondeada(5.5, 16.0, 22.8, 1.6, 2);
  idlerBack.translate(205.5, 31.0, 41.5);
  col.add(MATS.prusaOrange, idlerBack);
  addTornilloAllen(col, MATS, 208.3, 31.0, 41.5, "x", 2.2, 1.8, 1);

  addPoleaConBridas(col, MATS, {
    x: 199.8, // borde izq brida: 199.8 - 6.6 = 193.2 > 191.0 (husillo T8)!
    y: DIM.xRodY,
    z: 41.5,
    axis: "y",
    radius: 5.2,
    width: 6.2,
    flangeR: 6.6,
  });

  return col.buildGroup("beam", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 7. Construcción de HEAD — Nextruder Prusa MK4S (punta boquilla en (0,0,0))
// ============================================================================
function buildHead() {
  const col = crearColector();

  // 7.1 Boquilla de latón alto flujo (ÚNICO elemento por debajo de z = 4.0, r <= 6.0)
  const nozzlePts = [
    [0.0, 0.0],
    [0.42, 0.0],
    [1.3, 1.9],
    [2.6, 3.3],
    [3.4, 3.5],
    [3.4, 5.2],
    [0.0, 5.2],
  ];
  col.add(MATS.brassNozzle, revolucionZ(nozzlePts, 24));

  // 7.2 Calcetín térmico de silicona + bloque calefactor (z >= 4.6 > 4.0 + 0.06)
  const sock = cajaRedondeada(18.5, 18.0, 10.6, 2.0, 2);
  sock.translate(0, 1.0, 9.9); // z: 4.6 .. 15.2
  col.add(MATS.rubber, sock);

  // Resalte metálico del bloque y cuello térmico
  const blockRing = cajaRedondeada(14.5, 13.5, 4.2, 0.8, 1);
  blockRing.translate(0, 1.0, 16.0);
  col.add(MATS.aluminumBrushed, blockRing);

  // 7.3 Conducto de aire 360° MK4S (flanquea ±X y deja frente despejado sobre la línea de 35°)
  // Verificación de visibilidad 35°: para y = -20, z_min > 0.70 * 20 = 14.0 mm -> usamos z >= 18.0 mm!
  for (const s of [-1, 1]) {
    const ductShape = new THREE.Shape();
    ductShape.moveTo(s * 10.8, 9.6);
    ductShape.lineTo(s * 21.5, 11.8);
    ductShape.lineTo(s * 24.0, 23.0);
    ductShape.lineTo(s * 13.5, 22.8);
    ductShape.closePath();
    const duct = extruirY(ductShape, 20.0, 1.0, 2, 6);
    col.add(MATS.printedBlack, duct);
  }
  // Puente frontal aerodinámico del conducto (en forma de visera naranja con ángulo superior)
  const lipShape = new THREE.Shape();
  lipShape.moveTo(-16.5, 18.2);
  lipShape.lineTo(16.5, 18.2);
  lipShape.lineTo(19.0, 22.5);
  lipShape.lineTo(15.0, 24.8);
  lipShape.lineTo(-15.0, 24.8);
  lipShape.lineTo(-19.0, 22.5);
  lipShape.closePath();
  const frontLip = extruirY(lipShape, 7.6, 1.0, 2, 6);
  frontLip.translate(0, -16.2, 0); // y: -20.0 .. -12.4, bottom = 17.2 > 14.0!
  col.add(MATS.prusaOrange, frontLip);

  // Moldura inferior sutil que une visualmente la visera naranja con la base del tambor planetario
  const chinTrim = cajaRedondeada(28.0, 6.0, 3.2, 1.0, 1);
  chinTrim.translate(0, -16.2, 26.8);
  col.add(MATS.frameBlack, chinTrim);

  // 7.4 Cuerpo central del Nextruder (x: -22..+22, y: -18..+24, z: 18..76)
  const core = cajaRedondeada(44.0, 38.0, 52.0, 4.0, 3);
  core.translate(0, 3.5, 45.0); // z: 19 .. 71, y: -15.5 .. 22.5
  col.add(MATS.printedBlack, core);

  // Disipador aleteado visible en la zona media-baja
  for (let i = 0; i < 6; i++) {
    const fin = cajaRedondeada(26.0, 18.0, 1.6, 0.3, 1);
    fin.translate(0, -3.5, 24.5 + i * 3.2);
    col.add(MATS.aluminumBrushed, fin);
  }

  // 7.5 Carcasa delantera de la caja planetaria (redonda, con aro naranja HUECO y detalles finos)
  const gearHousing = cilindro(20.5, 21.5, 11.0, "y", 32);
  gearHousing.translate(0, -18.5, 50.0); // y: -24 .. -13
  col.add(MATS.printedBlack, gearHousing);

  const gearRingShape = new THREE.Shape();
  gearRingShape.absarc(0, 0, 21.2, 0, Math.PI * 2, false);
  gearRingShape.holes.push(circuloHole(0, 0, 17.6, 32));
  const gearRing = extruirY(gearRingShape, 3.2, 0.45, 2, 24);
  gearRing.translate(0, -23.0, 50.0);
  col.add(MATS.prusaOrange, gearRing);

  const gearCap = cilindro(17.5, 17.5, 2.2, "y", 28);
  gearCap.translate(0, -23.8, 50.0);
  col.add(MATS.frameBlack, gearCap);

  // Cubo central sobrio y 5 tornillos radiales pavonados
  const gearHub = cilindro(6.0, 6.0, 2.6, "y", 20);
  gearHub.translate(0, -24.5, 50.0);
  col.add(MATS.darkMetal, gearHub);
  const hubInsert = cilindro(3.0, 3.0, 0.8, "y", 16);
  hubInsert.translate(0, -25.6, 50.0);
  col.add(MATS.prusaOrange, hubInsert);
  for (let i = 0; i < 5; i++) {
    const a = (i / 5) * Math.PI * 2 + 0.3;
    addTornilloAllen(
      col,
      MATS,
      Math.cos(a) * 12.8,
      -25.0,
      50.0 + Math.sin(a) * 12.8,
      "y",
      1.6,
      0.7,
      -1
    );
  }

  // 7.6 Ventilador turbina de capa icónico MK4S en el lado derecho (+X)
  // Aro naranja HUECO + cavidad oscura para que las 7 aspas sean 100% visibles!
  const blowerBody = cajaRedondeada(9.6, 32.0, 34.0, 5.5, 3);
  blowerBody.translate(26.2, -1.0, 36.5); // x: 21.4 .. 31.0
  col.add(MATS.printedBlack, blowerBody);

  // Cavidad oscura tras el rotor (x = 30.2)
  const blowerWell = cilindro(11.6, 11.6, 1.4, "x", 26);
  blowerWell.translate(30.3, -2.0, 38.0);
  col.add(MATS.rubber, blowerWell);

  // Rotor de 7 aspas (x = 30.9, bien enmarcado dentro del aro naranja!)
  addRotorVentilador(col, MATS, {
    x: 30.9,
    y: -2.0,
    z: 38.0,
    radius: 10.6,
    axis: "x",
    bladeCount: 7,
    hubRatio: 0.3,
    thickness: 1.6,
    bladeThick: 0.9,
    pitch: 0.45,
  });

  // Aro naranja hueco biselado (r_in = 10.9, r_out = 13.4, x = 30.0..32.0)
  const bRingShape = new THREE.Shape();
  bRingShape.absarc(-2.0, 38.0, 13.4, 0, Math.PI * 2, false);
  bRingShape.holes.push(circuloHole(-2.0, 38.0, 10.9, 28));
  const blowerRing = extruirX(bRingShape, 2.0, 0.35, 2, 24);
  blowerRing.translate(31.0, 0, 0);
  col.add(MATS.prusaOrange, blowerRing);

  // 7.7 Ventilador lateral de disipador en el lado izquierdo (-X) con aro HUECO y 7 aspas visibles
  const hotendFan = cajaRedondeada(9.6, 32.0, 32.0, 2.8, 2);
  hotendFan.translate(-26.2, -1.0, 36.5); // x: -31.0 .. -21.4
  col.add(MATS.printedBlack, hotendFan);

  const fanWell = cilindro(11.8, 11.8, 1.4, "x", 26);
  fanWell.translate(-30.3, -1.0, 36.5);
  col.add(MATS.rubber, fanWell);

  addRotorVentilador(col, MATS, {
    x: -30.9,
    y: -1.0,
    z: 36.5,
    radius: 10.8,
    axis: "x",
    bladeCount: 7,
    hubRatio: 0.32,
    thickness: 1.6,
    bladeThick: 0.9,
    pitch: -0.45,
  });

  const fBezelShape = new THREE.Shape();
  fBezelShape.absarc(-1.0, 36.5, 13.5, 0, Math.PI * 2, false);
  fBezelShape.holes.push(circuloHole(-1.0, 36.5, 11.0, 28));
  const fanBezel = extruirX(fBezelShape, 2.0, 0.35, 2, 24);
  fanBezel.translate(-31.0, 0, 0);
  col.add(MATS.frameBlack, fanBezel);

  // 7.8 Motor/extrusor superior, palanca de tensión naranja perfilada y racor de filamento
  const topCap = cajaRedondeada(34.0, 28.0, 14.0, 3.0, 2);
  topCap.translate(0, 4.0, 77.0); // z: 70 .. 84
  col.add(MATS.printedBlack, topCap);

  // Palanca de tensión naranja esculpida (ya no es un bloque recto)
  const leverShape = new THREE.Shape();
  leverShape.moveTo(-12.5, 67.0);
  leverShape.lineTo(3.5, 67.0);
  leverShape.lineTo(6.0, 76.0);
  leverShape.lineTo(3.0, 84.5);
  leverShape.lineTo(-9.5, 84.5);
  leverShape.lineTo(-14.5, 78.5);
  leverShape.closePath();
  const idlerLever = extruirX(leverShape, 10.5, 1.1, 2, 8);
  idlerLever.translate(16.2, 0, 0);
  col.add(MATS.prusaOrange, idlerLever);
  addTornilloAllen(col, MATS, 21.6, -4.5, 77.0, "x", 1.9, 0.9, 1);

  // Entrada de filamento superior (conector negro/latón, tope en z=95)
  const filamentCollet = revolucionZ(
    [
      [0, 84.0],
      [6.2, 84.0],
      [6.2, 88.0],
      [4.2, 91.5],
      [3.2, 94.5],
      [0, 94.5],
    ],
    20
  );
  filamentCollet.translate(-2.0, 4.0, 0);
  col.add(MATS.darkMetal, filamentCollet);

  const colletRing = cilindro(5.2, 5.2, 2.4, "z", 20);
  colletRing.translate(-2.0, 4.0, 88.5);
  col.add(MATS.prusaOrange, colletRing);

  // Sonda de nivelado / sensor compacto lateral-izquierdo-trasero (z >= 6.0)
  const probeBody = cilindro(3.8, 3.8, 24.0, "z", 16);
  probeBody.translate(-17.0, 8.0, 18.0); // z: 6.0 .. 30.0
  col.add(MATS.darkMetal, probeBody);
  const probeTip = cilindro(3.6, 3.1, 2.0, "z", 16);
  probeTip.translate(-17.0, 8.0, 5.8);
  col.add(MATS.prusaOrange, probeTip);

  // 7.9 Carro trasero X-carriage con ABRAZADERAS HUECAS alrededor de las varillas X (y=31)
  // Radio interior r_in = 5.35 > r_rod 5.0 -> CERO penetración geométrica con beam!
  const carriageBack = cajaRedondeada(46.0, 6.0, 56.0, 2.0, 2);
  carriageBack.translate(0, 22.4, 41.5); // y: 19.4 .. 25.4 (0.6 mm libre delante de varillas y=26!)
  col.add(MATS.printedBlack, carriageBack);

  for (const rz of [DIM.xRodLowZ, DIM.xRodHighZ]) {
    // Casquillo hueco circular en plano YZ alrededor de (y=31, z=rz) COMPENSANDO bevelSize!
    const sleeveBevel = 0.4;
    const sleeve = new THREE.Shape();
    sleeve.absarc(DIM.xRodY, rz, 7.4, 0, Math.PI * 2, false);
    sleeve.holes.push(circuloHole(DIM.xRodY, rz, DIM.xRodR + 0.45 + sleeveBevel, 24));
    // Dos casquillos cortos en ±15 para lectura mecánica limpia y holgura real +0.45 mm
    for (const sx of [-15.0, 15.0]) {
      const sg = extruirX(sleeve, 13.0, sleeveBevel, 1, 20);
      sg.translate(sx, 0, 0);
      col.add(MATS.printedBlack, sg);
    }
  }

  // Remate trasero superior de cable (bota escalonada naranja/negra sin cabos flotantes)
  const cableBoot = cajaRedondeada(17.0, 13.0, 9.0, 2.2, 2);
  cableBoot.translate(10.0, 21.0, 82.0);
  col.add(MATS.prusaOrange, cableBoot);
  const bootCollar = cilindro(4.4, 5.2, 5.0, "z", 16);
  bootCollar.translate(10.0, 23.0, 87.5);
  col.add(MATS.printedBlack, bootCollar);
  const stub = tuboCurvo(
    [
      [10.0, 23.0, 87.0],
      [10.0, 27.0, 91.8],
      [8.0, 30.5, 95.0],
    ],
    3.0,
    14,
    10
  );
  col.add(MATS.rubber, stub);

  // Pequeña abrazadera naranja en el centro del carro X (entre las dos varillas)
  const beltGrip = cajaRedondeada(22.0, 5.2, 14.0, 1.4, 2);
  beltGrip.translate(0, 28.2, 41.5); // y: 25.6..30.8 (libre de la correa en y=33..35!)
  col.add(MATS.prusaOrange, beltGrip);

  return col.buildGroup("head", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 8. Ensamblaje final y exportación a prusa-mk4s/modelo.glb
// ============================================================================
const scene = new THREE.Scene();
scene.name = "PrusaMK4S";
scene.add(buildBase());
scene.add(buildPlate());
scene.add(buildBeam());
scene.add(buildHead());

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
console.log(`Exportado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);
