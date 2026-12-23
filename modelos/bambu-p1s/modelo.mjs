// bambu-p1s/modelo.mjs
// Genera el modelo 3D procedural de una impresora tipo Bambu Lab P1S (CoreXY cerrada) en bambu-p1s/modelo.glb
// Usa el kit reutilizable de la skill (.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs).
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
  addPoleaConBridas,
  addRotorVentilador,
  addHusilloZ,
} from "../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const OUT_GLB = join(__dirname, "modelo.glb");
const FICHA = JSON.parse(readFileSync(join(__dirname, "ficha.json"), "utf8"));

// ============================================================================
// 1. Medidas nombradas (mm), alineadas con bambu-p1s/ficha.json
// ============================================================================
const [PRINT_X, PRINT_Y, PRINT_Z] = FICHA.cama; // [256, 256, 256]
const [EXT_W, EXT_D, EXT_H] = FICHA.exterior; // [389, 389, 458]

const DIM = {
  // Referencias globales CoreXY
  printX: PRINT_X,
  printY: PRINT_Y,
  printZ: PRINT_Z,
  nozzleClearZ: FICHA.boquilla, // 4.2 mm
  beamClearZ: FICHA.barra, // 34 mm
  bedHeightF: 316.0, // F: cama arriba del todo (despeja vista frontal del cabezal en detalle.jpg)

  // Envolvente exterior (389 x 389 x 458 mm)
  outerW: EXT_W, // X: -194.5 .. +194.5
  outerD: EXT_D, // Y: -194.5 .. +194.5
  outerH: EXT_H, // Z: 0 .. 458
  hw: EXT_W / 2, // 194.5
  hd: EXT_D / 2, // 194.5
  cornerR: 13.5,

  // Interior de la cámara (despeje estricto de head swept [-155,+155] x [-154.5,+152] x [321,390])
  innerHalfX: 176.0,
  innerYFront: -173.5,
  innerYBack: 173.0,

  // Alturas verticales de base
  footH: 10.0, // Patas de goma antivibración (z = 0..10)
  plinthOuterTopZ: 34.0, // Tope chasis exterior (separado de suelo interior -> 0 z-fighting)
  plinthTopZ: 36.2, // Suelo interior de la cámara (cama abajo del todo llega a 41.5 -> 5.3 mm libres)
  doorMinZ: 40.0, // Borde inferior vidrio frontal
  doorMaxZ: 410.5, // Borde superior puerta de vidrio (despeja vista completa del cabezal!)
  bezelMinZ: 412.5, // Franja frontal superior estilizada (34.5 mm alta, fiel al P1S real)
  bezelMaxZ: 447.0, // Borde superior chasis
  lidBottomZ: 449.0,
  lidTopZ: 454.5,

  // Cama (plate, origen en centro cara superior z = 0)
  peiW: PRINT_X + 4.0, // 260 mm (-130..+130)
  peiD: PRINT_Y + 4.0, // 260 mm (-130..+130)
  frontTabDepth: 13.0, // Lengüeta frontal hasta y = -143.0
  rearTabDepth: 10.0, // Pestaña limpieza trasera hasta y = +140.0
  bedSideArmX: 155.0, // Brazos laterales hasta x = ±155.0
  bedRearArmY: 149.5, // Brazo trasero hasta y = +149.5
  plateMinZ: -18.5, // Fondo estricto de plate -> en Z=256 queda en 316-256-18.5 = 41.5 (> 36.2)

  // Torres Z (estrictamente fuera de AABB de plate y de head swept)
  zSideX: 163.0, // Husillo y varillas laterales (min |x| = 158.5 > 155)
  zRearY: 159.0, // Husillo y varillas traseras (min y = 154.5 > 152)
  zTowerTopZ: 344.0, // Tope husillos y bloques cojinete Z

  // Pórtico CoreXY fijo en base (varillas lineales Y a x = ±166.5)
  yRailX: 166.5,
  yRailZWorld: 368.0, // Local en beam: 368 - 316 = 52.0 (entre tubos de carbono en 44.5 y 60.5)
  yRailR: 5.0, // min |x| = 161.5 (> 155)

  // Puente eje X (beam, origen en (0,0,F), solo se mueve en Y)
  beamMinZ: 36.5, // >= 34 mm obligatorio
  beamMaxZ: 70.0,
  carbonY: 11.0,
  carbonZLow: 44.5,
  carbonZHigh: 60.5,
  carbonR: 5.0,

  // Cabezal (head, origen en punta de boquilla z = 0)
  headMaxHalfX: 27.0, // swept X: [-155, +155]
  headMinY: -26.5, // swept Y min: -154.5
  headMaxY: 24.0, // swept Y max: +152.0
  headMaxZ: 74.0, // swept Z max: 316 + 74 = 390.0
};

// ============================================================================
// 2. Paleta oscura neutra tipo Bambu Lab P1S (desde el kit reutilizable)
// ============================================================================
const MATS = crearMaterialesOscuros({
  size: 384,
  xMin: -DIM.peiW / 2,
  xMax: DIM.peiW / 2,
  yMin: -DIM.peiD / 2 - DIM.frontTabDepth,
  yMax: DIM.peiD / 2 + DIM.rearTabDepth,
  borderHalfX: DIM.printX / 2 - 2.5,
  borderHalfY: DIM.printY / 2 - 2.5,
});

// Helper: marco rectangular redondeado con hueco central (evita z-fighting)
function makeFrameShape(outerW, outerH, outerR, innerW, innerH, innerR, holeOffX = 0, holeOffY = 0) {
  const s = rectRedondeado(outerW, outerH, outerR);
  s.holes.push(huecoRectRedondeado(holeOffX, holeOffY, innerW, innerH, innerR));
  return s;
}

// Helper: marco asimétrico con bordes izquierdo/derecho/arriba/abajo independientes
function makeAsymFrameShape(outerW, outerH, outerR, l, r, b, t, innerR) {
  const s = rectRedondeado(outerW, outerH, outerR);
  const iw = outerW - l - r;
  const ih = outerH - b - t;
  const ox = (l - r) / 2;
  const oy = (b - t) / 2;
  s.holes.push(huecoRectRedondeado(ox, oy, iw, ih, innerR));
  return s;
}

// Helper: varilla lisa rectificada vertical
function addVarillaZ(col, x, y, zStart, zEnd, r = 4.2) {
  const len = zEnd - zStart;
  const rod = cilindro(r, r, len, "z", 16);
  rod.translate(x, y, zStart + len / 2);
  col.add(MATS.steelPolished, rod);
}

// Helper: correa GT2 en plano XY
function addCorreaXY(col, x1, y1, x2, y2, z, width = 1.8, height = 5.6) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const len = Math.hypot(dx, dy);
  const g = new THREE.BoxGeometry(len, width, height);
  g.rotateZ(Math.atan2(dy, dx));
  g.translate((x1 + x2) / 2, (y1 + y2) / 2, z);
  col.add(MATS.rubber, g);
}

// ============================================================================
// 3. Construcción del nodo BASE (estructura fija en (0, 0, 0))
// ============================================================================
function buildBase() {
  const col = crearColector();

  // --- 3.1 Cuatro patas de goma antivibración (z = 0..10) ---
  const footCoords = [
    [-156, -156],
    [156, -156],
    [-156, 156],
    [156, 156],
  ];
  for (const [fx, fy] of footCoords) {
    const footProfile = revolucionZ(
      [
        [0, 0.0],
        [15.4, 0.0],
        [16.4, 1.2],
        [16.4, 4.2],
        [14.4, 5.8],
        [13.6, 8.2],
        [15.0, 10.4],
        [0, 10.4],
      ],
      22
    );
    footProfile.translate(fx, fy, 0);
    col.add(MATS.rubber, footProfile);

    const ring = cilindro(15.6, 15.6, 1.6, "z", 22);
    ring.translate(fx, fy, 10.2);
    col.add(MATS.darkMetal, ring);
  }

  // --- 3.2 Zócalo inferior escalonado y suelo de cámara sin z-fighting (z = 10..36.2) ---
  const lowerPan = extruirZ(
    rectRedondeado(DIM.outerW - 14, DIM.outerD - 14, DIM.cornerR - 2),
    9.0,
    1.5,
    2,
    14
  );
  lowerPan.translate(0, 0, 10.0);
  col.add(MATS.darkMatte, lowerPan);

  // Chasis inferior exterior (tope en z = 34.0, debajo de suelo interior en 36.2 -> 0 coplanar)
  const plinthOuter = extruirZ(
    rectRedondeado(DIM.outerW, DIM.outerD, DIM.cornerR),
    17.5,
    1.8,
    3,
    14
  );
  plinthOuter.translate(0, 0, 16.5);
  col.add(MATS.shellFrame, plinthOuter);

  // Suelo técnico interior elevado limpiamente sobre plinthOuter (tope exacto en z = 36.2)
  const floorInset = cajaRedondeada(348.0, 343.0, 2.8, 0.8, 2);
  floorInset.translate(0, 0.0, 34.8);
  col.add(MATS.chamberWall, floorInset);

  // Umbral frontal inferior escalonado bajo la puerta
  const frontThreshold = cajaRedondeada(348.0, 19.0, 5.2, 1.2, 2);
  frontThreshold.translate(0, -184.5, 36.6);
  col.add(MATS.shellFrame, frontThreshold);

  const trimStripFront = cajaRedondeada(342.0, 2.0, 2.0, 0.5, 1);
  trimStripFront.translate(0, -193.8, 35.8);
  col.add(MATS.shellTrim, trimStripFront);

  // Dos pequeñas rejillas técnicas del suelo (levantadas 0.25 mm sobre z=36.2 -> 0 z-fighting)
  for (const sx of [-1, 1]) {
    for (let i = 0; i < 4; i++) {
      const slot = new THREE.BoxGeometry(26, 4.0, 0.5);
      slot.translate(sx * 94, -108 + i * 9, 36.45);
      col.add(MATS.rubber, slot);
    }
  }

  // --- 3.3 Cuatro columnas de esquina moldeadas (ajustadas a cornerR = 13.5 sin rebabas) ---
  function addCornerColumn(sx, sy, isFront) {
    const xOut = sx * DIM.hw; // ±194.5
    const yOut = sy * DIM.hd; // ±194.5
    const colW = isFront ? 23.0 : 24.0;
    const colD = 22.0;
    const cx = xOut - sx * (colW / 2);
    const cy = yOut - sy * (colD / 2);

    // Extrusión vertical redondeada solo en la esquina exterior para casar con plinth/topRim
    const colBox = extruirZ(rectRedondeado(colW, colD, 6.2), 414.0, 1.4, 2, 10);
    colBox.translate(cx, cy, 33.5);
    col.add(MATS.shellFrame, colBox);

    // Línea de acento vertical de junta entre columna y panel lateral
    const rib = cajaRedondeada(2.4, 3.2, 404.0, 0.6, 1);
    rib.translate(xOut - sx * 1.1, yOut - sy * 16.5, 39.0 + 202.0);
    col.add(MATS.shellTrim, rib);

    // Collarín inferior discreto (mismo ancho que columna para no sobresalir del radio de esquina)
    const footCollar = extruirZ(rectRedondeado(colW + 0.6, colD + 0.6, 6.4), 6.0, 1.0, 2, 10);
    footCollar.translate(cx, cy, 33.2);
    col.add(MATS.darkMatte, footCollar);

    // Capitel superior limpio
    const capCollar = extruirZ(rectRedondeado(colW + 0.6, colD + 0.6, 6.4), 6.0, 1.0, 2, 10);
    capCollar.translate(cx, cy, 440.5);
    col.add(MATS.darkMatte, capCollar);
  }
  addCornerColumn(-1, -1, true);
  addCornerColumn(1, -1, true);
  addCornerColumn(-1, 1, false);
  addCornerColumn(1, 1, false);

  // --- 3.4 Paneles laterales sólidos estilo P1S (estampado sobrio, sin "marco pegatina") ---
  for (const sx of [-1, 1]) {
    // Pared principal lateral (z = 34..447)
    const sideWall = cajaRedondeada(18.0, 344.0, 413.0, 2.0, 2);
    sideWall.translate(sx * 185.0, -3.0, 34.0 + 206.5);
    col.add(MATS.shellPanel, sideWall);

    // Surco perimetral sutil que enmarca el estampado lateral (oscuro en lugar de banda clara)
    const sideGroove = extruirX(
      makeFrameShape(312.0, 356.0, 12.0, 304.0, 348.0, 9.0),
      1.8,
      0.35,
      1,
      10
    );
    sideGroove.translate(sx * 193.6, -3.0, 241.0);
    col.add(MATS.shellFrame, sideGroove);

    // Chapa central estampada con ligero cambio tonal (muy elegante, industrial P1S)
    const sideInset = extruirX(rectRedondeado(298.0, 342.0, 8.5), 1.4, 0.5, 2, 10);
    sideInset.translate(sx * 193.8, -3.0, 241.0);
    col.add(MATS.shellPanelInset, sideInset);

    // Dos nervios horizontales de rigidez estampados en el panel
    for (const rz of [140.0, 326.0]) {
      const emboss = cajaRedondeada(2.0, 256.0, 9.0, 1.8, 2);
      emboss.translate(sx * 194.2, -3.0, rz);
      col.add(MATS.shellPanel, emboss);
    }

    // Revestimiento interior más claro para resaltar la mecánica a través del vidrio
    const liner = cajaRedondeada(1.6, 332.0, 404.0, 0.6, 1);
    liner.translate(sx * 175.6, -3.0, 36.2 + 202.0);
    col.add(MATS.chamberWall, liner);

    // Tornillería perimetral discreta
    for (const ty of [-160, 154]) {
      for (const tz of [58, 241, 424]) {
        addTornilloAllen(col, MATS, sx * 194.2, ty, tz, "x", 1.45, 0.55, sx);
      }
    }
  }

  // --- 3.5 Panel trasero completo con ventilador real, poop chute, PSU y entrada PTFE ---
  const rearWall = cajaRedondeada(346.0, 21.0, 413.0, 2.0, 2);
  rearWall.translate(0, 183.5, 34.0 + 206.5);
  col.add(MATS.shellPanel, rearWall);

  const rearLiner = cajaRedondeada(338.0, 1.6, 404.0, 0.6, 1);
  rearLiner.translate(0, 172.2, 36.2 + 202.0);
  col.add(MATS.chamberWall, rearLiner);

  // Surco y relieve perimetral de tapa de servicio trasera
  const rearFrame = extruirY(
    makeFrameShape(316.0, 364.0, 12.0, 288.0, 336.0, 9.0),
    2.4,
    0.6,
    2,
    10
  );
  rearFrame.translate(0, 193.7, 240.0);
  col.add(MATS.shellFrame, rearFrame);

  // Poop chute exterior de purga (-X, vista trasera derecha) con tolva inclinada
  const chuteFrame = cajaRedondeada(56.0, 8.5, 78.0, 3.0, 2);
  chuteFrame.translate(-86.0, 195.2, 242.0);
  col.add(MATS.darkMatte, chuteFrame);

  const chuteMouth = cajaRedondeada(44.0, 5.2, 48.0, 2.0, 2);
  chuteMouth.translate(-86.0, 197.4, 236.0);
  col.add(MATS.rubber, chuteMouth);

  const chuteRamp = cajaRedondeada(42.0, 6.0, 12.0, 1.0, 1);
  chuteRamp.rotateX(0.45);
  chuteRamp.translate(-86.0, 196.4, 217.0);
  col.add(MATS.shellFrame, chuteRamp);

  const chuteHood = cajaRedondeada(48.0, 7.6, 9.0, 2.0, 2);
  chuteHood.translate(-86.0, 198.2, 268.0);
  col.add(MATS.shellTrim, chuteHood);

  // Ventilador de extracción de cámara trasero (+X) con rotor de 7 aspas visible tras rejilla
  const exhBezel = cilindro(46.0, 46.0, 3.4, "y", 28);
  exhBezel.translate(78.0, 194.2, 320.0);
  col.add(MATS.darkMatte, exhBezel);

  const exhCore = cilindro(40.0, 40.0, 2.0, "y", 28);
  exhCore.translate(78.0, 194.6, 320.0);
  col.add(MATS.rubber, exhCore);

  addRotorVentilador(col, MATS, { x: 78.0, y: 195.4, z: 320.0, radius: 37.5, axis: "y", bladeCount: 7 });

  for (let i = -3; i <= 3; i++) {
    const zOff = i * 10.5;
    const w = 2 * Math.sqrt(Math.max(0, 39.5 * 39.5 - zOff * zOff));
    if (w < 8) continue;
    const slat = cajaRedondeada(w, 1.4, 2.4, 0.4, 1);
    slat.translate(78.0, 196.4, 320.0 + zOff);
    col.add(MATS.shellTrim, slat);
  }
  const exhVertBar = cajaRedondeada(2.8, 1.6, 78.0, 0.4, 1);
  exhVertBar.translate(78.0, 196.5, 320.0);
  col.add(MATS.shellTrim, exhVertBar);

  // Filtro de carbón activo (interior pared trasera, adosado a rearLiner en y = 171.4)
  const filterHousing = cajaRedondeada(92.0, 8.0, 92.0, 2.5, 2);
  filterHousing.translate(78.0, 167.4, 320.0);
  col.add(MATS.darkMatte, filterHousing);

  for (let i = -2; i <= 2; i++) {
    const vent = cajaRedondeada(72.0, 1.2, 6.0, 0.6, 1);
    vent.translate(78.0, 163.2, 320.0 + i * 14.0);
    col.add(MATS.rubber, vent);
  }

  // Rejillas de ventilación inferiores traseras (fuente + placa)
  for (const gx of [-86, 0, 86]) {
    for (let i = 0; i < 6; i++) {
      const slot = cajaRedondeada(58.0, 1.8, 4.2, 0.6, 1);
      slot.translate(gx, 194.2, 80.0 + i * 10.5);
      col.add(MATS.rubber, slot);
    }
  }

  // Base compacta del porta-bobina trasero con ranura de encaje
  const spoolMount = cajaRedondeada(34.0, 10.5, 62.0, 3.0, 2);
  spoolMount.translate(0, 197.2, 222.0);
  col.add(MATS.darkMatte, spoolMount);
  const spoolKeyway = cajaRedondeada(16.0, 2.2, 28.0, 1.2, 1);
  spoolKeyway.translate(0, 201.9, 228.0);
  col.add(MATS.rubber, spoolKeyway);
  const spoolLip = cajaRedondeada(24.0, 4.0, 12.0, 1.4, 1);
  spoolLip.translate(0, 202.0, 204.0);
  col.add(MATS.shellTrim, spoolLip);
  addTornilloAllen(col, MATS, -9, 202.4, 245.0, "y", 1.8, 0.6, 1);
  addTornilloAllen(col, MATS, 9, 202.4, 245.0, "y", 1.8, 0.6, 1);

  // Entrada superior trasera PTFE
  const ptfeBulkhead = cajaRedondeada(26.0, 8.5, 18.0, 2.2, 2);
  ptfeBulkhead.translate(-40.0, 196.2, 386.0);
  col.add(MATS.darkMatte, ptfeBulkhead);
  const ptfeCoupler = cilindro(4.2, 4.2, 7.5, "y", 16);
  ptfeCoupler.translate(-40.0, 201.2, 386.0);
  col.add(MATS.steelPolished, ptfeCoupler);
  const ptfeRing = cilindro(5.2, 5.2, 2.5, "y", 16);
  ptfeRing.translate(-40.0, 204.8, 386.0);
  col.add(MATS.darkMetal, ptfeRing);

  // Bolsillos de ajuste de tensión de correas CoreXY
  for (const sx of [-1, 1]) {
    const tensPocket = cajaRedondeada(38.0, 3.6, 20.0, 2.0, 2);
    tensPocket.translate(sx * 138.0, 194.2, 376.0);
    col.add(MATS.darkMatte, tensPocket);
    addTornilloAllen(col, MATS, sx * 126.0, 195.8, 376.0, "y", 1.9, 0.65, 1);
    addTornilloAllen(col, MATS, sx * 150.0, 195.8, 376.0, "y", 1.9, 0.65, 1);
  }

  // Toma eléctrica IEC C14 + interruptor basculante rojo
  const pwrPlate = cajaRedondeada(60.0, 4.5, 34.0, 2.0, 2);
  pwrPlate.translate(122.0, 195.2, 32.0);
  col.add(MATS.darkMatte, pwrPlate);

  const iecSocket = cajaRedondeada(24.0, 5.5, 16.0, 1.4, 1);
  iecSocket.translate(109.0, 197.0, 32.0);
  col.add(MATS.rubber, iecSocket);

  for (const [px, pz] of [
    [104, 35],
    [114, 35],
    [109, 28],
  ]) {
    const pin = new THREE.BoxGeometry(1.8, 2.5, 4.2);
    pin.translate(px, 196.8, pz);
    col.add(MATS.steelPolished, pin);
  }

  const switchFrame = cajaRedondeada(14.5, 4.5, 20.5, 1.2, 1);
  switchFrame.translate(136.5, 196.5, 32.0);
  col.add(MATS.rubber, switchFrame);

  const switchRocker = cajaRedondeada(10.0, 5.5, 14.5, 1.0, 1);
  switchRocker.rotateX(0.18);
  switchRocker.translate(136.5, 198.2, 32.5);
  col.add(MATS.redAccent, switchRocker);

  for (const tx of [-152, -76, 0, 76, 152]) {
    for (const tz of [54, 434]) {
      addTornilloAllen(col, MATS, tx, 194.2, tz, "y", 1.45, 0.55, 1);
    }
  }

  // --- 3.6 Franja frontal superior estilizada (z = 412.5..447) + pantalla LCD + D-pad ---
  // Despeja por completo la vista frontal y la toma cercana del cabezal en detalle.jpg!
  const frontFascia = cajaRedondeada(348.0, 22.0, 34.5, 2.0, 2);
  frontFascia.translate(0, -183.0, 429.75);
  col.add(MATS.shellFrame, frontFascia);

  const fasciaLip = cajaRedondeada(344.0, 3.0, 2.2, 0.6, 1);
  fasciaLip.translate(0, -193.6, 413.4);
  col.add(MATS.shellTrim, fasciaLip);

  // Tira LED interior de cámara (bajo la nueva fascia en z = 412..416)
  const ledBarFrame = cajaRedondeada(268.0, 9.0, 4.8, 1.4, 1);
  ledBarFrame.translate(0, -168.0, 415.0);
  col.add(MATS.darkMatte, ledBarFrame);

  const ledDiffuser = cajaRedondeada(256.0, 5.5, 2.2, 0.7, 1);
  ledDiffuser.translate(0, -167.5, 412.4);
  col.add(MATS.ledStrip, ledDiffuser);

  // Módulo pantalla monocroma derecha + cruceta D-pad en franja estilizada
  const screenPod = cajaRedondeada(106.0, 10.5, 29.0, 3.0, 2);
  screenPod.translate(78.0, -193.6, 429.8);
  col.add(MATS.darkMatte, screenPod);

  const lcdBezel = cajaRedondeada(64.0, 3.4, 22.5, 1.8, 2);
  lcdBezel.translate(64.0, -198.2, 429.8);
  col.add(MATS.shellTrim, lcdBezel);

  const lcdGlass = cajaRedondeada(57.5, 1.8, 17.8, 0.9, 1);
  lcdGlass.translate(64.0, -199.5, 429.8);
  col.add(MATS.lcdPanel, lcdGlass);

  // D-pad con 4 muescas direccionales sutiles (sin texto)
  const dpadRing = cilindro(9.6, 10.2, 3.0, "y", 24);
  dpadRing.translate(114.0, -198.8, 429.8);
  col.add(MATS.shellTrim, dpadRing);

  const dpadInner = cilindro(7.2, 7.2, 3.4, "y", 24);
  dpadInner.translate(114.0, -199.1, 429.8);
  col.add(MATS.rubber, dpadInner);

  const dpadCenter = cilindro(2.8, 2.8, 4.2, "y", 18);
  dpadCenter.translate(114.0, -199.4, 429.8);
  col.add(MATS.shellTrim, dpadCenter);

  for (const [dx, dz] of [
    [0, 5.2],
    [0, -5.2],
    [5.2, 0],
    [-5.2, 0],
  ]) {
    const pip = cilindro(0.7, 0.7, 1.0, "y", 8);
    pip.translate(114.0 + dx, -200.6, 429.8 + dz);
    col.add(MATS.shellTrim, pip);
  }

  for (const bz of [424.5, 435.1]) {
    const btn = cajaRedondeada(5.6, 3.0, 4.6, 0.9, 1);
    btn.translate(31.5, -198.2, bz);
    col.add(MATS.shellTrim, btn);
  }

  // USB-A y microSD en lado izquierdo superior
  const usbPort = cajaRedondeada(14.5, 3.0, 6.2, 0.8, 1);
  usbPort.translate(-128.0, -193.5, 429.8);
  col.add(MATS.rubber, usbPort);
  const usbTongue = new THREE.BoxGeometry(11.0, 2.0, 1.6);
  usbTongue.translate(-128.0, -193.4, 429.8);
  col.add(MATS.shellTrim, usbTongue);

  const sdSlot = cajaRedondeada(15.0, 3.0, 2.6, 0.6, 1);
  sdSlot.translate(-98.0, -193.5, 429.8);
  col.add(MATS.rubber, sdSlot);

  const topBtn = cilindro(4.0, 4.2, 2.5, "y", 16);
  topBtn.translate(152.0, -193.6, 429.8);
  col.add(MATS.darkMetal, topBtn);

  // --- 3.7 Marco perimetral superior + tapa de vidrio transparente (z = 444..458) ---
  const topRim = extruirZ(
    makeFrameShape(DIM.outerW, DIM.outerD, DIM.cornerR, 330.0, 330.0, 10.0),
    8.5,
    1.5,
    2,
    14
  );
  topRim.translate(0, 0, 444.0);
  col.add(MATS.shellFrame, topRim);

  // Cuatro tornillos finos en esquinas del marco superior (mejora vista cenital)
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      addTornilloAllen(col, MATS, sx * 179.0, sy * 179.0, 452.3, "z", 1.8, 0.55, 1);
    }
  }

  const topGasket = extruirZ(
    makeFrameShape(340.0, 340.0, 10.0, 326.0, 326.0, 8.0),
    2.4,
    0.4,
    1,
    12
  );
  topGasket.translate(0, 0, 451.8);
  col.add(MATS.rubber, topGasket);

  // Borde fino de la tapa superior de vidrio
  const lidBorder = extruirZ(
    makeFrameShape(346.0, 346.0, 9.0, 322.0, 322.0, 7.0),
    3.4,
    0.35,
    1,
    12
  );
  lidBorder.translate(0, 0, 452.6);
  col.add(MATS.darkMatte, lidBorder);

  const lidGlass = extruirZ(rectRedondeado(321.4, 321.4, 6.8), 2.8, 0.25, 1, 10);
  lidGlass.translate(0, 0, 452.9);
  col.add(MATS.glassClear, lidGlass);

  // Asa minimalista frontal de la tapa superior (cota máxima ~458 mm)
  const lidHandleBase = cajaRedondeada(82.0, 14.0, 2.0, 0.7, 1);
  lidHandleBase.translate(0, -163.0, 456.6);
  col.add(MATS.darkMatte, lidHandleBase);
  const lidHandleBar = cajaRedondeada(74.0, 8.5, 2.2, 0.9, 2);
  lidHandleBar.translate(0, -165.0, 457.0);
  col.add(MATS.shellTrim, lidHandleBar);

  // --- 3.8 Puerta frontal de vidrio templado con borde superior ultrafino ---
  // El borde superior fino (4.5 mm) deja la vista del cabezal y la boquilla totalmente despejada!
  const doorW = 342.0;
  const doorH = DIM.doorMaxZ - DIM.doorMinZ; // 370.5
  const doorZC = (DIM.doorMaxZ + DIM.doorMinZ) / 2; // 225.25
  const doorBorder = extruirY(
    makeAsymFrameShape(doorW, doorH, 5.0, 9.5, 9.5, 9.5, 4.5, 3.0),
    3.8,
    0.4,
    1,
    10
  );
  doorBorder.translate(0, -189.0, doorZC);
  col.add(MATS.darkMatte, doorBorder);

  const doorGlass = extruirY(
    rectRedondeado(doorW - 19.6, doorH - 14.6, 2.8),
    2.8,
    0.2,
    1,
    8
  );
  doorGlass.translate(0, -189.0, doorZC + 2.5);
  col.add(MATS.glassClear, doorGlass);

  // Bisagras metálicas esculpidas con pernos visibles (cero rendijas)
  for (const hz of [100.0, 344.0]) {
    const hingeWallPlate = cajaRedondeada(10.5, 7.6, 26.0, 1.8, 2);
    hingeWallPlate.translate(-174.5, -189.2, hz);
    col.add(MATS.darkMetal, hingeWallPlate);

    const hingeDoorLeaf = cajaRedondeada(13.5, 5.6, 22.0, 1.4, 2);
    hingeDoorLeaf.translate(-165.5, -190.8, hz);
    col.add(MATS.darkMetal, hingeDoorLeaf);

    const hingePin = cilindro(2.8, 2.8, 28.0, "z", 14);
    hingePin.translate(-171.8, -192.4, hz);
    col.add(MATS.pulleyMetal, hingePin);

    addTornilloAllen(col, MATS, -163.5, -193.6, hz + 6.5, "y", 1.2, 0.4, -1);
    addTornilloAllen(col, MATS, -163.5, -193.6, hz - 6.5, "y", 1.2, 0.4, -1);
  }

  // Tirador vertical integrado en el borde derecho de la puerta
  const handleBase = cajaRedondeada(11.5, 5.0, 62.0, 2.0, 2);
  handleBase.translate(159.0, -192.2, 232.0);
  col.add(MATS.darkMatte, handleBase);

  const handleGrip = cajaRedondeada(7.2, 11.0, 56.0, 2.4, 2);
  handleGrip.translate(162.0, -196.0, 232.0);
  col.add(MATS.shellTrim, handleGrip);

  // Pequeño imán / pestillo metálico interior en el marco derecho tras el tirador
  const doorLatch = cajaRedondeada(6.0, 6.0, 28.0, 1.0, 1);
  doorLatch.translate(169.5, -184.5, 232.0);
  col.add(MATS.darkMetal, doorLatch);
  const latchPlate = cajaRedondeada(2.2, 4.6, 18.0, 0.5, 1);
  latchPlate.translate(166.0, -184.5, 232.0);
  col.add(MATS.steelPolished, latchPlate);

  // --- 3.9 Tres torres Z (husillos T8 finos + varillas rectificadas) ---
  for (const sx of [-1, 1]) {
    const tx = sx * DIM.zSideX;

    const slotBack = cajaRedondeada(16.0, 60.0, DIM.zTowerTopZ - 36.2, 1.5, 1);
    slotBack.translate(sx * 169.5, 0, 36.2 + (DIM.zTowerTopZ - 36.2) / 2);
    col.add(MATS.darkMatte, slotBack);

    const botHousing = cajaRedondeada(22.0, 60.0, 5.0, 1.4, 2);
    botHousing.translate(sx * 166.0, 0, 38.7);
    col.add(MATS.darkMatte, botHousing);

    addPoleaConBridas(col, MATS, { x: tx, y: 0, z: 39.2, axis: "z", radius: 5.5, width: 4.2, flangeR: 6.5 });
    addHusilloZ(col, MATS, { x: tx, y: 0, zStart: 40.0, zEnd: DIM.zTowerTopZ - 3.0, rOuter: 4.0, rInner: 3.35, pitch: 3.6 });
    addVarillaZ(col, tx, -21.0, 40.0, DIM.zTowerTopZ - 3.0, 4.2);
    addVarillaZ(col, tx, 21.0, 40.0, DIM.zTowerTopZ - 3.0, 4.2);

    const topCap = cajaRedondeada(19.0, 56.0, 9.0, 1.8, 2);
    topCap.translate(sx * 167.5, 0, DIM.zTowerTopZ - 1.5);
    col.add(MATS.darkMatte, topCap);
    addTornilloAllen(col, MATS, tx, -21.0, DIM.zTowerTopZ + 3.0, "z", 2.0, 0.7, 1);
    addTornilloAllen(col, MATS, tx, 21.0, DIM.zTowerTopZ + 3.0, "z", 2.0, 0.7, 1);
  }

  // Torre trasera central (anclada al revestimiento trasero en y = 171.4)
  const rearBotHousing = cajaRedondeada(68.0, 14.0, 5.0, 1.4, 2);
  rearBotHousing.translate(0, 164.4, 38.7);
  col.add(MATS.darkMatte, rearBotHousing);

  addPoleaConBridas(col, MATS, { x: 0, y: DIM.zRearY, z: 39.2, axis: "z", radius: 5.5, width: 4.2, flangeR: 6.5 });
  addHusilloZ(col, MATS, { x: 0, y: DIM.zRearY, zStart: 40.0, zEnd: DIM.zTowerTopZ - 3.0, rOuter: 4.0, rInner: 3.35, pitch: 3.6 });
  addVarillaZ(col, -25.0, DIM.zRearY, 40.0, DIM.zTowerTopZ - 3.0, 4.2);
  addVarillaZ(col, 25.0, DIM.zRearY, 40.0, DIM.zTowerTopZ - 3.0, 4.2);

  const rearTopCap = cajaRedondeada(66.0, 14.0, 9.0, 1.8, 2);
  rearTopCap.translate(0, 164.4, DIM.zTowerTopZ - 1.5);
  col.add(MATS.darkMatte, rearTopCap);
  addTornilloAllen(col, MATS, -25.0, DIM.zRearY, DIM.zTowerTopZ + 3.0, "z", 2.0, 0.7, 1);
  addTornilloAllen(col, MATS, 25.0, DIM.zRearY, DIM.zTowerTopZ + 3.0, "z", 2.0, 0.7, 1);

  // --- 3.10 Ventilador auxiliar lateral izquierdo con rotor real de 7 aspas ---
  const auxBody = cajaRedondeada(15.5, 96.0, 98.0, 4.0, 2);
  auxBody.translate(-167.2, -88.0, 194.0);
  col.add(MATS.darkMatte, auxBody);

  const auxRing = cilindro(33.0, 34.0, 2.2, "x", 24);
  auxRing.translate(-159.4, -104.0, 194.0);
  col.add(MATS.shellTrim, auxRing);
  const auxHole = cilindro(28.5, 28.5, 1.6, "x", 24);
  auxHole.translate(-159.3, -104.0, 194.0);
  col.add(MATS.rubber, auxHole);

  addRotorVentilador(col, MATS, { x: -158.6, y: -104.0, z: 194.0, radius: 26.5, axis: "x", bladeCount: 7 });

  // Dos varillas guardamanos delgadas sobre la boca del ventilador auxiliar
  for (const dz of [-10.0, 10.0]) {
    const barW = 2 * Math.sqrt(Math.max(0, 29.0 * 29.0 - dz * dz));
    const bar = cajaRedondeada(1.2, barW, 1.4, 0.4, 1);
    bar.translate(-157.8, -104.0, 194.0 + dz);
    col.add(MATS.shellTrim, bar);
  }

  const auxNozzle = cajaRedondeada(15.0, 82.0, 14.0, 2.2, 2);
  auxNozzle.translate(-165.8, -88.0, 245.0);
  col.add(MATS.shellTrim, auxNozzle);
  for (let i = -3; i <= 3; i++) {
    const fin = new THREE.BoxGeometry(10.0, 2.0, 9.0);
    fin.translate(-160.2, -88.0 + i * 10.5, 245.0);
    col.add(MATS.rubber, fin);
  }

  // --- 3.11 Cámara de monitoreo interior en esquina frontal izquierda ---
  const camPod = cajaRedondeada(14.0, 14.0, 24.0, 2.5, 2);
  camPod.rotateZ(-0.55);
  camPod.translate(-166.5, -165.0, 342.0);
  col.add(MATS.darkMatte, camPod);
  const camLensRing = cilindro(4.2, 4.6, 2.4, "y", 16);
  camLensRing.rotateZ(-0.62);
  camLensRing.translate(-161.2, -159.8, 345.0);
  col.add(MATS.shellTrim, camLensRing);
  const camLens = cilindro(2.8, 2.8, 2.8, "y", 16);
  camLens.rotateZ(-0.62);
  camLens.translate(-160.9, -159.5, 345.0);
  col.add(MATS.glassScreen, camLens);

  // --- 3.12 Pórtico CoreXY superior: varillas Y, poleas frontales, motores traseros y correas ---
  for (const sx of [-1, 1]) {
    const rx = sx * DIM.yRailX;

    const yRod = new THREE.CylinderGeometry(DIM.yRailR, DIM.yRailR, 329.0, 18);
    yRod.translate(rx, 0.5, DIM.yRailZWorld);
    col.add(MATS.steelPolished, yRod);

    const frontBrk = cajaRedondeada(18.0, 18.0, 34.0, 2.2, 2);
    frontBrk.translate(rx, -164.0, DIM.yRailZWorld);
    col.add(MATS.darkMatte, frontBrk);

    addPoleaConBridas(col, MATS, {
      x: rx,
      y: -158.0,
      z: sx < 0 ? DIM.yRailZWorld - 7.0 : DIM.yRailZWorld + 7.0,
      axis: "z",
      radius: 6.2,
      width: 6.5,
      flangeR: 7.4,
    });

    const rearBrk = cajaRedondeada(18.0, 12.0, 34.0, 2.2, 2);
    rearBrk.translate(rx, 165.0, DIM.yRailZWorld);
    col.add(MATS.darkMatte, rearBrk);

    const nemaBody = cajaRedondeada(34.0, 34.0, 34.0, 2.2, 2);
    nemaBody.translate(sx * 155.0, 176.5, 395.0);
    col.add(MATS.darkMetal, nemaBody);

    addPoleaConBridas(col, MATS, {
      x: rx,
      y: 164.5,
      z: sx < 0 ? DIM.yRailZWorld - 7.0 : DIM.yRailZWorld + 7.0,
      axis: "z",
      radius: 6.0,
      width: 6.5,
      flangeR: 7.0,
    });

    addCorreaXY(col, rx - sx * 6.0, -158.0, rx - sx * 6.0, 164.5, DIM.yRailZWorld - 7.0, 1.8, 5.5);
    addCorreaXY(col, rx + sx * 5.2, -158.0, rx + sx * 5.2, 164.5, DIM.yRailZWorld + 7.0, 1.8, 5.5);
  }

  const rearUpperBar = cajaRedondeada(276.0, 16.0, 16.0, 2.0, 2);
  rearUpperBar.translate(0, 164.0, 408.0);
  col.add(MATS.shellFrame, rearUpperBar);

  addCorreaXY(col, -166.5, 164.5, 166.5, 164.5, DIM.yRailZWorld - 7.0, 1.8, 5.5);
  addCorreaXY(col, -166.5, 164.5, 166.5, 164.5, DIM.yRailZWorld + 7.0, 1.8, 5.5);

  return col.buildGroup("base", [0, 0, 0]);
}

// ============================================================================
// 4. Construcción del nodo PLATE (en (0, 0, F), baja en Z)
// ============================================================================
function buildPlate() {
  const col = crearColector();

  // --- 4.1 Placa magnética PEI dorada/grafito continua (cara superior exacta z = 0) ---
  const peiShape = new THREE.Shape();
  const hw = DIM.peiW / 2;
  const hd = DIM.peiD / 2;
  const r = 4.0;
  const ftW = 46.0;
  const ftD = DIM.frontTabDepth;
  const rtW = 22.0;
  const rtD = DIM.rearTabDepth;

  peiShape.moveTo(-hw + r, -hd);
  peiShape.lineTo(-ftW, -hd);
  peiShape.lineTo(-ftW + 3.0, -hd - ftD);
  peiShape.lineTo(ftW - 3.0, -hd - ftD);
  peiShape.lineTo(ftW, -hd);
  peiShape.lineTo(hw - r, -hd);
  peiShape.absarc(hw - r, -hd + r, r, -Math.PI / 2, 0, false);
  peiShape.lineTo(hw, hd - r);
  peiShape.absarc(hw - r, hd - r, r, 0, Math.PI / 2, false);
  peiShape.lineTo(rtW, hd);
  peiShape.lineTo(rtW - 2.0, hd + rtD);
  peiShape.lineTo(-rtW + 2.0, hd + rtD);
  peiShape.lineTo(-rtW, hd);
  peiShape.lineTo(-hw + r, hd);
  peiShape.absarc(-hw + r, hd - r, r, Math.PI / 2, Math.PI, false);
  peiShape.lineTo(-hw, -hd + r);
  peiShape.absarc(-hw + r, -hd + r, r, Math.PI, Math.PI * 1.5, false);

  const peiBody = extruirZ(peiShape, 0.82, 0.14, 1, 8);
  peiBody.translate(0, 0, -0.86);
  col.add(MATS.peiEdge, peiBody);

  const peiTop = new THREE.ShapeGeometry(peiShape, 8);
  const pos = peiTop.attributes.position;
  const uv = peiTop.attributes.uv;
  const yMin = -hd - ftD;
  const yMax = hd + rtD;
  for (let i = 0; i < pos.count; i++) {
    uv.setXY(i, (pos.getX(i) + hw) / DIM.peiW, (pos.getY(i) - yMin) / (yMax - yMin));
  }
  uv.needsUpdate = true;
  peiTop.computeVertexNormals();
  peiTop.translate(0, 0, -0.02);
  col.add(MATS.peiPlate, peiTop);

  const tabSlot = cajaRedondeada(26.0, 2.8, 0.35, 0.6, 1);
  tabSlot.translate(0, -hd - ftD + 4.8, -0.18);
  col.add(MATS.darkMatte, tabSlot);

  // --- 4.2 Placa caliente de aluminio (z = -4.6 .. -0.9) ---
  const heatbed = extruirZ(rectRedondeado(264.0, 264.0, 6.0), 3.7, 0.4, 1, 10);
  heatbed.translate(0, 0, -4.6);
  col.add(MATS.aluminumBrushed, heatbed);

  for (const sx of [-1, 1]) {
    const guide = cajaRedondeada(12.0, 6.0, 3.0, 1.0, 1);
    guide.translate(sx * 92.0, 132.5, -1.6);
    col.add(MATS.darkMatte, guide);
  }

  // --- 4.3 Bastidor estructural inferior en H (z >= -18.5 estrictamente) ---
  const framePlate = extruirZ(
    makeFrameShape(258.0, 258.0, 8.0, 186.0, 186.0, 10.0),
    7.0,
    0.8,
    2,
    10
  );
  framePlate.translate(0, 0, -11.8);
  col.add(MATS.darkMatte, framePlate);

  const crossX = cajaRedondeada(246.0, 28.0, 9.8, 2.0, 2);
  crossX.translate(0, 0, -13.5);
  col.add(MATS.shellFrame, crossX);

  const crossY = cajaRedondeada(34.0, 246.0, 9.8, 2.0, 2);
  crossY.translate(0, 0, -13.5);
  col.add(MATS.shellFrame, crossY);

  const heaterPad = cajaRedondeada(188.0, 188.0, 2.6, 2.0, 2);
  heaterPad.translate(0, 0, -6.1);
  col.add(MATS.rubber, heaterPad);

  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      const boss = cilindro(8.5, 9.5, 8.5, "z", 16);
      boss.translate(sx * 108.0, sy * 108.0, -9.4);
      col.add(MATS.pulleyMetal, boss);
    }
  }

  // --- 4.4 Tres brazos en voladizo hacia las torres Z ---
  for (const sx of [-1, 1]) {
    const sideArm = cajaRedondeada(32.0, 48.0, 9.6, 2.0, 2);
    sideArm.translate(sx * 138.8, 0, -12.6);
    col.add(MATS.shellFrame, sideArm);

    const sliderShoe = cajaRedondeada(6.0, 56.0, 11.4, 1.4, 2);
    sliderShoe.translate(sx * 152.0, 0, -12.6);
    col.add(MATS.darkMetal, sliderShoe);

    const nutCollar = cajaRedondeada(4.5, 16.0, 10.0, 1.0, 1);
    nutCollar.translate(sx * 152.7, 0, -12.6);
    col.add(MATS.brassNozzle, nutCollar);
  }

  const rearArm = cajaRedondeada(60.0, 28.0, 9.6, 2.0, 2);
  rearArm.translate(0, 134.8, -12.6);
  col.add(MATS.shellFrame, rearArm);

  const rearSliderShoe = cajaRedondeada(62.0, 6.0, 11.4, 1.4, 2);
  rearSliderShoe.translate(0, 146.5, -12.6);
  col.add(MATS.darkMetal, rearSliderShoe);

  const rearNutCollar = cajaRedondeada(18.0, 4.5, 10.0, 1.0, 1);
  rearNutCollar.translate(0, 147.2, -12.6);
  col.add(MATS.brassNozzle, rearNutCollar);

  const cordBoot = cajaRedondeada(18.0, 14.0, 7.6, 1.8, 2);
  cordBoot.translate(72.0, 124.0, -13.0);
  col.add(MATS.rubber, cordBoot);

  return col.buildGroup("plate", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 5. Construcción del nodo BEAM (en (0, 0, F), se mueve en Y)
// ============================================================================
function buildBeam() {
  const col = crearColector();

  for (const cz of [DIM.carbonZLow, DIM.carbonZHigh]) {
    const rod = new THREE.CylinderGeometry(DIM.carbonR, DIM.carbonR, 330.0, 20);
    rod.rotateZ(Math.PI / 2);
    rod.translate(0, DIM.carbonY, cz);
    col.add(MATS.carbonFiber, rod);

    for (const sx of [-1, 1]) {
      const collar = cilindro(DIM.carbonR + 0.7, DIM.carbonR + 0.7, 5.0, "x", 18);
      collar.translate(sx * 159.5, DIM.carbonY, cz);
      col.add(MATS.darkMetal, collar);
    }
  }

  const web = cajaRedondeada(312.0, 3.2, 8.5, 0.8, 1);
  web.translate(0, DIM.carbonY + 3.2, (DIM.carbonZLow + DIM.carbonZHigh) / 2);
  col.add(MATS.darkMatte, web);

  for (const sx of [-1, 1]) {
    const cx = sx * DIM.yRailX;

    const joiner = cajaRedondeada(15.0, 34.0, 32.0, 2.5, 2);
    joiner.translate(cx, 4.0, 53.0);
    col.add(MATS.darkMatte, joiner);

    const cap = cajaRedondeada(13.8, 30.0, 3.6, 1.2, 2);
    cap.translate(cx, 4.0, 68.5);
    col.add(MATS.shellTrim, cap);
    addTornilloAllen(col, MATS, cx, -6.0, 70.2, "z", 1.5, 0.6, 1);
    addTornilloAllen(col, MATS, cx, 14.0, 70.2, "z", 1.5, 0.6, 1);

    const sleeveF = cilindro(7.4, 7.4, 11.0, "y", 18);
    sleeveF.translate(cx, -10.5, 52.0);
    col.add(MATS.pulleyMetal, sleeveF);
    const sleeveB = cilindro(7.4, 7.4, 11.0, "y", 18);
    sleeveB.translate(cx, 18.5, 52.0);
    col.add(MATS.pulleyMetal, sleeveB);

    addPoleaConBridas(col, MATS, {
      x: cx - sx * 6.0,
      y: DIM.carbonY - 11.2,
      z: 45.0,
      axis: "z",
      radius: 4.4,
      width: 5.5,
      flangeR: 5.3,
    });
    addPoleaConBridas(col, MATS, {
      x: cx - sx * 6.0,
      y: DIM.carbonY + 11.2,
      z: 59.0,
      axis: "z",
      radius: 4.4,
      width: 5.5,
      flangeR: 5.3,
    });
  }

  addCorreaXY(col, -162.0, DIM.carbonY - 6.8, 162.0, DIM.carbonY - 6.8, 45.0, 1.8, 5.2);
  addCorreaXY(col, -162.0, DIM.carbonY + 6.8, 162.0, DIM.carbonY + 6.8, 59.0, 1.8, 5.2);

  return col.buildGroup("beam", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 6. Construcción del nodo HEAD (en (0, 0, F), punta boquilla en (0, 0, 0))
// ============================================================================
function buildHead() {
  const col = crearColector();

  // --- 6.1 Boquilla de latón (punta exacta en (0,0,0), r <= 6 mm bajo z = 4.2) ---
  const nozzle = revolucionZ(
    [
      [0.0, 0.0],
      [0.45, 0.0],
      [1.9, 1.8],
      [2.65, 3.2],
      [2.65, 4.4],
      [3.6, 5.4],
      [3.6, 7.6],
      [0.0, 7.6],
    ],
    22
  );
  col.add(MATS.brassNozzle, nozzle);

  const hexNut = cilindro(4.2, 4.2, 2.2, "z", 6);
  hexNut.translate(0, 0, 5.7);
  col.add(MATS.brassNozzle, hexNut);

  // --- 6.2 Calcetín de silicona (z >= 4.6 con bisel incluido) ---
  const sock = cajaRedondeada(18.0, 15.6, 10.6, 1.6, 2);
  sock.translate(0, 0.6, 4.6 + 5.3);
  col.add(MATS.rubber, sock);

  const heatsinkFinZ0 = 15.8;
  for (let i = 0; i < 6; i++) {
    const fin = cajaRedondeada(17.5, 13.5, 1.3, 0.35, 1);
    fin.translate(0, 1.4, heatsinkFinZ0 + i * 2.8);
    col.add(MATS.aluminumBrushed, fin);
  }
  const heatbreakNeck = cilindro(3.4, 3.4, 18.0, "z", 14);
  heatbreakNeck.translate(0, 0.5, 21.5);
  col.add(MATS.steelPolished, heatbreakNeck);

  // --- 6.3 Conductos laterales de refrigeración de capa ---
  for (const sx of [-1, 1]) {
    const ductShape = new THREE.Shape();
    ductShape.moveTo(7.8, 21.5);
    ductShape.lineTo(15.2, 21.5);
    ductShape.lineTo(17.6, 9.5);
    ductShape.lineTo(12.2, 7.6);
    ductShape.lineTo(9.2, 9.6);
    ductShape.lineTo(7.8, 13.2);
    ductShape.closePath();

    const duct = extruirY(ductShape, 16.0, 0.9, 2, 8);
    if (sx < 0) duct.scale(-1, 1, 1);
    duct.translate(0, -1.5, 0);
    col.add(MATS.darkMatte, duct);

    const lip = cajaRedondeada(5.5, 12.0, 1.8, 0.4, 1);
    lip.rotateY(sx * 0.45);
    lip.translate(sx * 10.6, -1.5, 8.2);
    col.add(MATS.shellTrim, lip);
  }

  // --- 6.4 Chasis interno del cabezal ---
  const coreChassis = cajaRedondeada(49.0, 31.0, 46.0, 3.2, 2);
  coreChassis.translate(0, 1.5, 43.0);
  col.add(MATS.darkMatte, coreChassis);

  for (const sx of [-1, 1]) {
    for (let i = 0; i < 4; i++) {
      const vent = cajaRedondeada(1.8, 16.0, 3.2, 0.5, 1);
      vent.translate(sx * 24.4, -4.0, 30.0 + i * 6.4);
      col.add(MATS.rubber, vent);
    }
  }

  // Palanca derecha del cortador de filamento
  const cutterArm = cajaRedondeada(5.2, 11.0, 4.8, 1.2, 1);
  cutterArm.translate(24.0, -5.0, 52.0);
  col.add(MATS.shellTrim, cutterArm);
  const cutterTip = cajaRedondeada(3.6, 5.5, 5.2, 1.0, 1);
  cutterTip.translate(25.2, -9.5, 52.0);
  col.add(MATS.darkMatte, cutterTip);

  // --- 6.5 Tapa frontal magnética abombada (tapaAbombada) + turbina 7 aspas ---
  const frontDome = tapaAbombada({
    width: 52.0,
    height: 46.5,
    depth: 13.0,
    dome: 4.5,
    segsU: 34,
    segsV: 26,
  });
  frontDome.translate(0, -17.5, 43.8);
  col.add(MATS.headCover, frontDome);

  const fanZ = 44.5;
  const fanY = -25.1;
  // Falda cilíndrica encastrada que abraza el abombado + aro frontal biselado visible
  const fanSkirt = cilindro(13.8, 15.2, 6.2, "y", 28);
  fanSkirt.translate(0, fanY + 2.9, fanZ);
  col.add(MATS.shellTrim, fanSkirt);

  const fanLip = new THREE.TorusGeometry(13.0, 1.1, 12, 32);
  fanLip.rotateX(Math.PI / 2);
  fanLip.translate(0, fanY - 0.15, fanZ);
  col.add(MATS.shellTrim, fanLip);

  const fanBack = cilindro(12.2, 12.2, 1.2, "y", 24);
  fanBack.translate(0, fanY + 0.15, fanZ);
  col.add(MATS.rubber, fanBack);

  addRotorVentilador(col, MATS, { x: 0, y: fanY - 0.45, z: fanZ, radius: 11.4, axis: "y", bladeCount: 7 });

  for (const dz of [-5.8, 0.0, 5.8]) {
    const barW = 2 * Math.sqrt(Math.max(0, 12.6 * 12.6 - dz * dz));
    const bar = cajaRedondeada(barW, 1.2, 1.35, 0.4, 1);
    bar.translate(0, fanY - 1.35, fanZ + dz);
    col.add(MATS.shellTrim, bar);
  }

  // Tornillos discretos de esquina en el frente del cabezal + línea horizontal inferior
  const chinLine = cajaRedondeada(26.0, 1.6, 1.8, 0.5, 1);
  chinLine.translate(0, -24.5, 27.6);
  col.add(MATS.shellTrim, chinLine);

  // --- 6.6 Extrusor superior + racor rápido PTFE ---
  const extruderCap = cajaRedondeada(34.0, 26.0, 5.8, 1.8, 2);
  extruderCap.translate(0, 1.5, 67.2);
  col.add(MATS.shellFrame, extruderCap);

  const ptfeCollet = cilindro(5.2, 6.0, 4.0, "z", 16);
  ptfeCollet.translate(0, -2.0, 71.2);
  col.add(MATS.darkMetal, ptfeCollet);

  const ptfeTopRing = cilindro(4.4, 4.4, 1.6, "z", 16);
  ptfeTopRing.translate(0, -2.0, 73.0);
  col.add(MATS.steelPolished, ptfeTopRing);

  // --- 6.7 Carro trasero sobre tubos de carbono ---
  const rearSaddle = cajaRedondeada(42.0, 15.0, 32.0, 2.2, 2);
  rearSaddle.translate(0, 13.5, 52.5);
  col.add(MATS.darkMetal, rearSaddle);

  for (const cz of [DIM.carbonZLow, DIM.carbonZHigh]) {
    const sleeve = cilindro(DIM.carbonR + 2.2, DIM.carbonR + 2.2, 46.0, "x", 18);
    sleeve.translate(0, DIM.carbonY, cz);
    col.add(MATS.darkMatte, sleeve);
  }

  for (const sx of [-1, 1]) {
    addTornilloAllen(col, MATS, sx * 15.0, 21.2, 52.5, "y", 1.5, 0.5, 1);
  }

  const usbcBoot = cajaRedondeada(7.5, 6.5, 5.5, 1.5, 2);
  usbcBoot.translate(15.0, 4.0, 68.5);
  col.add(MATS.rubber, usbcBoot);
  const rearCableClip = cajaRedondeada(7.5, 4.8, 7.5, 1.2, 1);
  rearCableClip.translate(15.0, 19.6, 56.5);
  col.add(MATS.darkMatte, rearCableClip);
  const shortCable = tuboCurvo(
    [
      [15.0, 4.0, 70.0],
      [16.0, 11.0, 71.8],
      [16.0, 19.5, 68.5],
      [15.0, 20.5, 58.0],
    ],
    1.8,
    18,
    10
  );
  col.add(MATS.rubber, shortCable);

  return col.buildGroup("head", [0, 0, DIM.bedHeightF]);
}

// ============================================================================
// 7. Ensamblaje de escena y exportación GLB
// ============================================================================
const scene = new THREE.Scene();
scene.name = "bambu_p1s";
scene.add(buildBase(), buildPlate(), buildBeam(), buildHead());

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
console.log(`Generado ${OUT_GLB} (${Math.round(bytes / 1024)} kB)`);
