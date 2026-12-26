// laser/modelo.mjs
// Genera laser/modelo.glb: cortadora láser de pórtico abierta para Agent3D.
// Ejecutar desde modelos/ con: node laser/modelo.mjs

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  crearColector,
  exportarGLB,
} from "../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";
import {
  crearMaterialesLaser,
  extruirX,
  extruirY,
  cilindro,
  cajaRedondeada,
  rectRedondeado,
  tuboCurvo,
  addTornilloAllen,
  addRejillaVentilacion,
  addGuiaLinealHGR,
  addPatinLineal,
  addCadenaPortacables,
  addPerfilRanuradoX,
  addLamaCuchilla,
  addMotorNema17,
  addPoleaGT2,
  addCorreaGT2,
  addFinalCarrera,
  addCabezalLaser,
} from "./piezas.mjs";

const __dir = dirname(fileURLToPath(import.meta.url));
const OUT_GLB = join(__dir, "modelo.glb");

// ============================================================================
// Cotas principales nombradas (mm, Z arriba, frente en -Y, plancha en z = 100)
// ============================================================================
const D = {
  zSupport: 100.0,       // Plano exacto de apoyo de la plancha (cima de las lamas)
  bedHalf: 204.0,        // Área interior libre de lamas (±204 mm)
  zTrayFloor: 36.0,      // Fondo de la bandeja de recortes bajo las lamas

  // Bancada exterior (proporciones de máquina de taller ~700 x 650 mm)
  baseHalfX: 332.0,      // Ancho bancada = 664 mm (con extracción/tapa <= ±355 mm)
  baseHalfY: 306.0,      // Fondo bancada = 612 mm (con extracción trasera <= +370 mm)

  // Guías lineales del eje Y (a ambos lados de la cama, fuera de x ±205)
  yRailX: 292.0,
  zYRailBase: 84.0,      // Hombro bajo las guías Y
  yRailH: 18.0,          // Cima de las guías Y = 102.0 (zLocal = +2.0)
  yRailStart: -270.0,    // Recorrido Y [-200..200] + carros ±38 + patines
  yRailEnd: 270.0,

  // Puente del pórtico (en coordenadas locales de gantry, z=0 es zWorld=100)
  colInnerX: 268.0,      // Luz libre entre carros = 536 mm (libra cabeza en ±200)
  colOuterX: 316.0,      // Ancho exterior de columnas laterales
  bridgeYFront: 38.0,    // Detrás del haz (y=0) para despejar totalmente el punto de corte
  bridgeYBack: 76.0,     // 38 mm de fondo
  bridgeZBot: 40.0,      // 5 mm por encima de z=35 requerido (zWorld = 140)
  bridgeZTop: 86.0,      // 46 mm de alto (perfil ranurado esbelto)

  // Guía lineal X (sobre cara delantera del puente)
  xRailStart: -256.0,
  xRailEnd: 256.0,
  xRailZ: 63.0,          // Centro del raíl X en Z local
  xRailH: 12.0,          // Cara frontal del raíl X en yLocal = 38 - 12 = 26
};

// ============================================================================
// 1. BASE (bancada baja, patas, cama de lamas, bandeja, guías Y, extracción, panel)
// ============================================================================
function buildBase(mats) {
  const col = crearColector();

  // --- 1.1 Seis patas niveladoras de goma y acero (contacto exacto en z = 0) ---
  const feet = [
    [-288, -264], [0, -264], [288, -264],
    [-288, 264],  [0, 264],  [288, 264],
  ];
  for (const [fx, fy] of feet) {
    const pad = cilindro(24, 27, 9, "z", 20);
    pad.translate(fx, fy, 4.5);
    col.add(mats.rubber, pad);

    const nut = cilindro(13, 13, 4.5, "z", 6);
    nut.translate(fx, fy, 11.2);
    col.add(mats.darkMetal, nut);

    const stem = cilindro(7.5, 7.5, 7, "z", 12);
    stem.translate(fx, fy, 16.5);
    col.add(mats.groundSteel, stem);
  }

  // --- 1.2 Zócalo inferior oscuro y foso central para bandeja de recortes ---
  const plinth = cajaRedondeada(D.baseHalfX * 2 - 28, D.baseHalfY * 2 - 26, 14, 5, 2);
  plinth.translate(0, 0, 21);
  col.add(mats.castIronDark, plinth);

  // Suelo interior de la cuba de recortes (z = 28..36, bien visible entre las lamas)
  const panFloor = cajaRedondeada(430, 428, 8, 2.0, 1);
  panFloor.translate(0, 0, D.zTrayFloor - 4);
  col.add(mats.castIron, panFloor);
  // Bandas transversales de refuerzo en el fondo de la bandeja (marcan profundidad entre lamas)
  for (const bx of [-150, -50, 50, 150]) {
    const panRib = cajaRedondeada(10, 408, 2.4, 0.4, 1);
    panRib.translate(bx, 0, D.zTrayFloor + 1.0);
    col.add(mats.bodyAccent, panRib);
  }

  // --- 1.3 Cuatro muros perimetrales de chapa pintada (abierta por arriba, z = 28..96) ---
  // Muros laterales (x = ±218..±332, bajo los hombros de las guías Y)
  for (const sx of [-1, 1]) {
    const sideW = D.baseHalfX - 216; // 116 mm
    const side = cajaRedondeada(sideW, D.baseHalfY * 2, 62, 5.0, 2);
    side.translate(sx * (216 + sideW / 2), 0, 58);
    col.add(mats.bodyPrimary, side);

    // Panel lateral empotrado segundo tono + rejilla de ventilación
    const inset = cajaRedondeada(4.5, 420, 42, 2.5, 2);
    inset.translate(sx * (D.baseHalfX + 0.5), 0, 56);
    col.add(mats.bodySecondary, inset);

    addRejillaVentilacion(col, mats, {
      x: sx * (D.baseHalfX + 2.5), y: -60, z: 56, width: 140, height: 28, count: 4, axis: "x", depth: 3.5,
    });

    // Franja acento azul petróleo a lo largo de los costados (firma Agent3D)
    const stripe = cajaRedondeada(3.6, D.baseHalfY * 2 - 24, 5.0, 0.8, 1);
    stripe.translate(sx * (D.baseHalfX + 1.0), 0, 81.5);
    col.add(mats.tealAccent, stripe);
  }

  // Muro trasero sólido (y = +216..+306)
  const rearD = D.baseHalfY - 216; // 90 mm
  const rearWall = cajaRedondeada(436, rearD, 62, 5.0, 2);
  rearWall.translate(0, 216 + rearD / 2, 58);
  col.add(mats.bodyPrimary, rearWall);

  // Franja acento azul petróleo trasera
  const rearStripe = cajaRedondeada(D.baseHalfX * 2 - 24, 3.6, 5.0, 0.8, 1);
  rearStripe.translate(0, D.baseHalfY + 1.0, 81.5);
  col.add(mats.tealAccent, rearStripe);

  // Muro delantero bajo con hueco para bandeja extraíble de recortes (y = -216..-306)
  // Travesaño superior delantero (z = 70..89) — estrictamente < 100
  const frontTop = cajaRedondeada(436, 90, 20, 4.0, 2);
  frontTop.translate(0, -261, 79);
  col.add(mats.bodyPrimary, frontTop);

  // Frente del cajón / bandeja de recortes extraíble (z = 30..66) con marco de sombra empotrado
  const drawerWell = cajaRedondeada(426, 8, 42, 1.5, 1);
  drawerWell.translate(0, -301, 48);
  col.add(mats.castIronDark, drawerWell);
  const drawerFace = cajaRedondeada(416, 14, 35, 3.0, 2);
  drawerFace.translate(0, -305.5, 48);
  col.add(mats.bodySecondary, drawerFace);
  // Fondo visible bajo el frente del cajón (z = 28..32)
  const drawerRim = cajaRedondeada(422, 6, 4.0, 0.8, 1);
  drawerRim.translate(0, -296, 30);
  col.add(mats.castIronDark, drawerRim);
  // Tirador de aluminio cepillado empotrado con dos tornillos Allen
  const handleBar = cajaRedondeada(112, 8.5, 8.0, 2.0, 2);
  handleBar.translate(0, -314.5, 50);
  col.add(mats.aluminumBrushed, handleBar);
  for (const hx of [-44, 44]) {
    const post = cajaRedondeada(8.0, 8.0, 7.0, 1.0, 1);
    post.translate(hx, -310, 50);
    col.add(mats.darkMetal, post);
    addTornilloAllen(col, mats, hx, -319.2, 50, "y", 2.0, 1.0, -1);
  }

  // Franja acento azul petróleo frontal (interrumpida limpiamente por la bandeja)
  const frontStripe = cajaRedondeada(D.baseHalfX * 2 - 24, 3.6, 5.0, 0.8, 1);
  frontStripe.translate(0, -D.baseHalfY - 1.0, 81.5);
  col.add(mats.tealAccent, frontStripe);

  // Tornillos superiores de esquina en la bancada (acabado de taller real)
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      addTornilloAllen(col, mats, sx * 319, sy * 293, 89.2, "z", 2.4, 1.2, 1);
    }
  }

  // --- 1.4 Marco perimetral oscuro de la cama de corte (estrictamente z <= 99.6) ---
  // Cuatro regletas anodizadas que enmarcan x ∈ [-208, 208], y ∈ [-208, 208]
  for (const sy of [-1, 1]) {
    const rail = cajaRedondeada(432, 14, 14, 1.5, 1);
    rail.translate(0, sy * 212, 91.0);
    col.add(mats.darkMetal, rail);
  }
  for (const sx of [-1, 1]) {
    const rail = cajaRedondeada(14, 412, 14, 1.5, 1);
    rail.translate(sx * 212, 0, 91.0);
    col.add(mats.darkMetal, rail);
  }

  // 4 topes de esquina discretos enrasados a z = 99.5 (no superan z = 100!)
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      const reg = cajaRedondeada(22, 22, 6, 1.2, 1);
      reg.translate(sx * 207, sy * 207, 96.5);
      col.add(mats.aluminumBrushed, reg);
    }
  }

  // --- 1.5 Cama de lamas de cuchilla (17 lamas a paso 24 mm, cima EXACTA en z = 100.0) ---
  // Dos vigas de soporte inferiores en X = ±120 (z = 68..76) que sujetan todas las lamas
  for (const sx of [-120, 120]) {
    const subBar = cajaRedondeada(12, 416, 10, 1.0, 1);
    subBar.translate(sx, 0, 71.0);
    col.add(mats.castIronDark, subBar);
  }
  for (let ly = -192; ly <= 192; ly += 24) {
    addLamaCuchilla(col, mats, {
      xStart: -203.5,
      xEnd: 203.5,
      cy: ly,
      zTop: D.zSupport,
      height: 24.0,
      baseThick: 4.6,
      tipThick: 1.3,
      mat: mats.darkMetal,
      tipMat: mats.aluminumBrushed,
    });
  }

  // --- 1.6 Hombros laterales, guías lineales Y, correas dentadas Y y motores NEMA 17 ---
  for (const sx of [-1, 1]) {
    // Bancada/hombro de aluminio anodizado bajo cada guía Y (x = ±292)
    const ledge = cajaRedondeada(44, 588, 12, 2.0, 1);
    ledge.translate(sx * D.yRailX, 0, D.zYRailBase - 3.0);
    col.add(mats.castIronDark, ledge);

    // Guía lineal HGR del eje Y (base en z = 84, cima en z = 102)
    addGuiaLinealHGR(col, mats, {
      axis: "y",
      topDir: "+z",
      start: D.yRailStart,
      end: D.yRailEnd,
      cx: sx * D.yRailX,
      cz: D.zYRailBase,
      width: 22,
      height: D.yRailH,
      boltStep: 48,
    });

    // Topes gomosos en ambos extremos de cada raíl Y
    for (const ey of [D.yRailStart - 9, D.yRailEnd + 9]) {
      const stop = cajaRedondeada(26, 12, 16, 1.8, 1);
      stop.translate(sx * D.yRailX, ey, D.zYRailBase + 8);
      col.add(mats.rubber, stop);
    }

    // Polea tensora delantera (y = -280) y motor Y trasero (y = +280)
    const beltX = sx * 252;
    const beltZ = 98.0;

    // Soporte delantero de polea tensora Y con tornillo de tensión
    const idlBrk = cajaRedondeada(24, 24, 18, 2.0, 1);
    idlBrk.translate(beltX, -280, 91);
    col.add(mats.darkMetal, idlBrk);
    const idlCap = cajaRedondeada(22, 6, 10, 1.0, 1);
    idlCap.translate(beltX, -293, 94);
    col.add(mats.aluminumBrushed, idlCap);
    addTornilloAllen(col, mats, beltX, -296.5, 94, "y", 2.2, 1.2, -1);
    addPoleaGT2(col, mats, {
      axis: "z",
      cx: beltX,
      cy: -280,
      cz: beltZ,
      radius: 7.5,
      width: 9.0,
    });

    // Soporte trasero y motor paso a paso NEMA 17 del eje Y (montado vertical hacia abajo)
    const motBrk = cajaRedondeada(44, 44, 8, 2.0, 1);
    motBrk.translate(beltX, 276, 90);
    col.add(mats.darkMetal, motBrk);
    addPoleaGT2(col, mats, {
      axis: "z",
      cx: beltX,
      cy: 276,
      cz: beltZ,
      radius: 7.5,
      width: 9.0,
    });
    addMotorNema17(col, mats, {
      axis: "z",
      dir: -1,
      cx: beltX,
      cy: 276,
      cz: 86,
      size: 40,
      length: 40,
      shaftLen: 8,
    });

    // Dos tramos paralelos de correa dentada GT2 del eje Y
    addCorreaGT2(col, mats, {
      axis: "y",
      start: -280,
      end: 276,
      cx: beltX - 7.5,
      cz: beltZ,
      width: 6.0,
      thick: 2.0,
      normal: "z",
    });
    addCorreaGT2(col, mats, {
      axis: "y",
      start: -280,
      end: 276,
      cx: beltX + 7.5,
      cz: beltZ,
      width: 6.0,
      thick: 2.0,
      normal: "z",
    });
  }

  // Finales de carrera del eje Y (lado izquierdo)
  addFinalCarrera(col, mats, { x: -268, y: -252, z: 92, axis: "y", dir: 1 });
  addFinalCarrera(col, mats, { x: -268, y: 252, z: 92, axis: "y", dir: -1 });

  // --- 1.7 Canaleta exterior derecha para la cadena portacables del eje Y ---
  const troughX = 324;
  const troughBot = cajaRedondeada(24, 520, 4, 1.0, 1);
  troughBot.translate(troughX, 0, 88);
  col.add(mats.castIronDark, troughBot);
  const troughOut = cajaRedondeada(3.5, 520, 16, 1.0, 1);
  troughOut.translate(troughX + 11, 0, 96);
  col.add(mats.castIronDark, troughOut);

  addCadenaPortacables(col, mats, {
    axis: "y",
    start: -220,
    end: 180,
    cx: troughX,
    cz: 96,
    width: 18,
    linkH: 10,
    pitch: 16,
    loopDir: 0,
  });

  // --- 1.8 Extracción de humos trasera (plénum biselado + boca Ø92 mm) ---
  const plenum = cajaRedondeada(186, 36, 56, 4.0, 2);
  plenum.translate(0, D.baseHalfY + 14, 58);
  col.add(mats.darkMetal, plenum);
  // Brida de atornillado con 4 tornillos Allen
  for (const sx of [-80, 80]) {
    for (const sz of [38, 78]) {
      addTornilloAllen(col, mats, sx, D.baseHalfY + 32.2, sz, "y", 2.6, 1.4, 1);
    }
  }
  // Collar cilíndrico de extracción y aro rebordeado
  const duct = cilindro(36, 44, 34, "y", 28);
  duct.translate(0, D.baseHalfY + 46, 58);
  col.add(mats.castIronDark, duct);
  const ductLip = new THREE.TorusGeometry(36.5, 2.8, 10, 28);
  ductLip.rotateX(Math.PI / 2);
  ductLip.translate(0, D.baseHalfY + 62, 58);
  col.add(mats.aluminumBrushed, ductLip);
  // Interior oscuro del conducto de humos
  const ductHole = cilindro(33.2, 33.2, 4, "y", 24);
  ductHole.translate(0, D.baseHalfY + 60.5, 58);
  col.add(mats.rubber, ductHole);

  // Toma neumática de aire asistido y conector de alimentación en la trasera
  const airPlate = cajaRedondeada(46, 8, 30, 2.0, 1);
  airPlate.translate(154, D.baseHalfY + 4, 58);
  col.add(mats.darkMetal, airPlate);
  const airGrommet = cilindro(8.5, 8.5, 4.0, "y", 16);
  airGrommet.translate(154, D.baseHalfY + 8.5, 58);
  col.add(mats.rubber, airGrommet);
  const airFit = cilindro(5.8, 5.8, 12, "y", 14);
  airFit.translate(154, D.baseHalfY + 13, 58);
  col.add(mats.brassNozzle, airFit);

  // Pequeña rejilla trasera de refrigeración junto al módulo de alimentación
  addRejillaVentilacion(col, mats, {
    x: -116, y: D.baseHalfY + 2.5, z: 58, width: 32, height: 26, count: 4, axis: "y", depth: 3.5,
  });

  const pwrPlate = cajaRedondeada(44, 8, 30, 2.0, 1);
  pwrPlate.translate(-164, D.baseHalfY + 4, 58);
  col.add(mats.darkMetal, pwrPlate);
  const pwrSwitch = cajaRedondeada(14, 6, 18, 1.2, 1);
  pwrSwitch.translate(-174, D.baseHalfY + 9, 58);
  col.add(mats.redAccent, pwrSwitch);

  // --- 1.9 Panel de control delantero compacto + seta de emergencia (z <= 118) ---
  // Montado adelantado en el faldón delantero derecho para despejar totalmente la guía y polea Y
  const cX = 274;
  const cY = -322;
  const cZ = 76;
  const cTilt = 0.42; // inclinación cómoda para vista frontal y 35°

  const placeCtrl = (g, lx = 0, ly = 0, lz = 0) => {
    g.translate(lx, ly, lz);
    g.rotateX(cTilt);
    g.translate(cX, cY, cZ);
    return g;
  };

  // Pedestal/soporte lateral que fija el panel limpiamente al frente del chasis
  const cFoot = cajaRedondeada(88, 22, 46, 3.0, 2);
  cFoot.translate(cX, -310, 62);
  col.add(mats.castIronDark, cFoot);

  // Carcasa principal inclinada
  const cBody = extruirY(rectRedondeado(100, 60, 7), 16, 2.0, 2, 10);
  col.add(mats.bodyPrimary, placeCtrl(cBody, 0, 0, 0));

  // Bisel grafito frontal
  const cBezel = extruirY(rectRedondeado(88, 48, 5), 5, 1.0, 1, 8);
  col.add(mats.darkMetal, placeCtrl(cBezel, 0, -7.5, 0));

  // Pantalla gráfica minimalista (sin texto ni logos)
  const scr = cajaRedondeada(46, 3.0, 28, 1.6, 1);
  col.add(mats.screenPanel, placeCtrl(scr, -16, -10.2, 6));
  const tr1 = cajaRedondeada(28, 1.8, 2.4, 0.3, 1);
  col.add(mats.screenTrace, placeCtrl(tr1, -20, -11.4, 12));
  const tr2 = cajaRedondeada(34, 1.8, 2.2, 0.3, 1);
  col.add(mats.tealAccent, placeCtrl(tr2, -16, -11.4, 2));

  // Botones de marcha y pausa
  const btnStart = cilindro(4.8, 4.8, 4.5, "y", 16);
  col.add(mats.greenAccent, placeCtrl(btnStart, -28, -11.2, -14));
  const btnPause = cilindro(4.4, 4.4, 4.5, "y", 16);
  col.add(mats.bodyAccent, placeCtrl(btnPause, -12, -11.2, -14));

  // Seta de parada de emergencia con collar ámbar
  const eCollar = cilindro(10.0, 10.0, 3.0, "y", 20);
  col.add(mats.amberAccent, placeCtrl(eCollar, 24, -10.8, 0));
  const eStem = cilindro(4.2, 4.2, 6.5, "y", 14);
  col.add(mats.darkMetal, placeCtrl(eStem, 24, -14.2, 0));
  const eHead = cilindro(9.2, 7.6, 6.0, "y", 20);
  col.add(mats.redAccent, placeCtrl(eHead, 24, -18.5, 0));

  return col.buildGroup("base", [0, 0, 0]);
}

// ============================================================================
// 2. GANTRY (puente esbelto de aluminio extruido, carros Y, guía X, correa, motor)
// ============================================================================
function buildGantry(mats) {
  const col = crearColector();
  const zPatinBase = D.zYRailBase - D.zSupport + 2; // -14.0

  // --- 2.1 Carros laterales Y con dos patines HGR cada uno ---
  for (const sx of [-1, 1]) {
    // Dos patines lineales HGR por lado (100% apoyados en guía Y en todo [-200, 200])
    for (const py of [-34, 34]) {
      addPatinLineal(col, mats, {
        axis: "y",
        topDir: "+z",
        cx: sx * D.yRailX,
        cy: py,
        cz: zPatinBase,
        length: 48,
        width: 40,
        height: 20,
      });
    }

    // Placa base del carro que ata ambos patines (zLocal = 6..16)
    const plate = cajaRedondeada(48, 128, 11, 2.5, 2);
    plate.translate(sx * D.yRailX, 0, 11.5);
    col.add(mats.castIronDark, plate);

    // Pinza de correa dentada Y hacia el interior (x = ±252)
    const beltClamp = cajaRedondeada(20, 26, 12, 1.5, 1);
    beltClamp.translate(sx * 252, 0, 3.0);
    col.add(mats.darkMetal, beltClamp);

    // Montante lateral esculpido (sube desde el carro hasta abrazar el puente)
    const upProf = new THREE.Shape();
    upProf.moveTo(-54, 15);
    upProf.lineTo(74, 15);
    upProf.lineTo(80, 92);
    upProf.lineTo(34, 92);
    upProf.lineTo(24, 38);
    upProf.lineTo(-42, 34);
    upProf.closePath();

    const upGeo = extruirX(upProf, 26, 2.0, 2, 8);
    upGeo.translate(sx * 284, 0, 0);
    col.add(mats.castIron, upGeo);

    // Placa embellecedora exterior en gris claro cálido + franja azul petróleo + tornillería
    const fair = cajaRedondeada(5.5, 112, 58, 3.0, 2);
    fair.translate(sx * 299.5, 12, 54);
    col.add(mats.bodyPrimary, fair);

    const accent = cajaRedondeada(4.0, 90, 6.0, 1.0, 1);
    accent.translate(sx * 302.5, 12, 74);
    col.add(mats.tealAccent, accent);

    // Tornillos de anclaje del carenado y del puente al montante lateral
    for (const tz of [44, 64]) {
      addTornilloAllen(col, mats, sx * 302.6, -28, tz, "x", 2.2, 1.2, sx);
      addTornilloAllen(col, mats, sx * 302.6, 52, tz, "x", 2.2, 1.2, sx);
    }
  }

  // --- 2.2 Viga puente de perfil de aluminio ranurado (libre desde z = 40 > 35) ---
  addPerfilRanuradoX(col, mats, {
    xStart: -D.colInnerX - 6,
    xEnd: D.colInnerX + 6,
    cy: (D.bridgeYFront + D.bridgeYBack) / 2,
    cz: (D.bridgeZBot + D.bridgeZTop) / 2,
    depthY: D.bridgeYBack - D.bridgeYFront,
    heightZ: D.bridgeZTop - D.bridgeZBot,
  });

  // Franja fina de acento azul petróleo a lo largo de la cara superior trasera
  const topTrim = cajaRedondeada(D.colInnerX * 2, 4.0, 3.5, 0.8, 1);
  topTrim.translate(0, D.bridgeYBack - 6, D.bridgeZTop + 1.5);
  col.add(mats.tealAccent, topTrim);

  // --- 2.3 Guía lineal X en la cara frontal del puente (yLocal = 38, topDir = "-y") ---
  addGuiaLinealHGR(col, mats, {
    axis: "x",
    topDir: "-y",
    start: D.xRailStart,
    end: D.xRailEnd,
    cy: D.bridgeYFront,
    cz: D.xRailZ,
    width: 16,
    height: D.xRailH,
    boltStep: 42,
  });

  // --- 2.4 Motor X (izquierda), polea tensora X (derecha) y correa GT2 ---
  const beltY = 30.0;
  // Placa soporte del motor NEMA 17 X atornillada al extremo izquierdo del puente
  const motPlateX = cajaRedondeada(46, 46, 8, 2.0, 1);
  motPlateX.translate(-260, 42, 88);
  col.add(mats.darkMetal, motPlateX);
  addMotorNema17(col, mats, {
    axis: "z",
    dir: 1,
    cx: -260,
    cy: 42,
    cz: 92,
    size: 40,
    length: 34,
    shaftLen: 26,
  });
  // Soporte inferior de polea motriz X
  const motPulBrk = cajaRedondeada(22, 18, 28, 1.5, 1);
  motPulBrk.translate(-260, 34, 63);
  col.add(mats.darkMetal, motPulBrk);
  addPoleaGT2(col, mats, {
    axis: "z",
    cx: -260,
    cy: beltY,
    cz: D.xRailZ,
    radius: 7.5,
    width: 9.0,
  });

  // Polea tensora X derecha con soporte anodizado y tornillo de tensión
  const idlBrkX = cajaRedondeada(24, 24, 28, 2.0, 1);
  idlBrkX.translate(262, 34, 63);
  col.add(mats.darkMetal, idlBrkX);
  const idlCapX = cajaRedondeada(6, 20, 14, 1.0, 1);
  idlCapX.translate(274.5, 34, 63);
  col.add(mats.aluminumBrushed, idlCapX);
  addTornilloAllen(col, mats, 277.8, 34, 63, "x", 2.0, 1.2, 1);
  addPoleaGT2(col, mats, {
    axis: "z",
    cx: 260,
    cy: beltY,
    cz: D.xRailZ,
    radius: 7.5,
    width: 9.0,
  });

  // Correa dentada GT2 superior e inferior del eje X
  addCorreaGT2(col, mats, {
    axis: "x",
    start: -260,
    end: 260,
    cy: beltY,
    cz: D.xRailZ + 7.5,
    width: 6.0,
    thick: 2.0,
    normal: "z",
  });
  addCorreaGT2(col, mats, {
    axis: "x",
    start: -260,
    end: 260,
    cy: beltY,
    cz: D.xRailZ - 7.5,
    width: 6.0,
    thick: 2.0,
    normal: "z",
  });

  // Final de carrera X en el extremo izquierdo
  addFinalCarrera(col, mats, { x: -248, y: 26, z: 80, axis: "x", dir: 1 });

  // --- 2.5 Cadena portacables del eje X apoyada con soportes reales en la espalda del puente ---
  const trayX = cajaRedondeada(496, 22, 4.0, 0.8, 1);
  trayX.translate(0, D.bridgeYBack + 12, D.bridgeZBot + 10);
  col.add(mats.castIronDark, trayX);
  // Escuadras reales que atornillan la bandeja al perfil de aluminio
  for (const tx of [-200, -66, 66, 200]) {
    const brk = cajaRedondeada(14, 16, 18, 1.2, 1);
    brk.translate(tx, D.bridgeYBack + 5, D.bridgeZBot + 14);
    col.add(mats.darkMetal, brk);
  }

  addCadenaPortacables(col, mats, {
    axis: "x",
    start: -220,
    end: 100,
    cy: D.bridgeYBack + 12,
    cz: D.bridgeZBot + 17,
    width: 16,
    linkH: 10,
    pitch: 15,
    loopDir: 1,
    returnLen: 95,
  });
  // Pilar de anclaje real bajo el terminal superior de la cadena (cero piezas flotantes)
  const dragPost = cajaRedondeada(18, 22, 34, 1.5, 1);
  dragPost.translate(5, D.bridgeYBack + 12, D.bridgeZBot + 36);
  col.add(mats.darkMetal, dragPost);
  const dragTab = cajaRedondeada(16, 16, 10, 1.2, 1);
  dragTab.translate(5, D.bridgeYBack + 4, D.bridgeZBot + 48);
  col.add(mats.castIronDark, dragTab);

  // Brazo lector de cadena hacia el canal Y derecho (estático en gantry)
  const yDragArm = cajaRedondeada(26, 22, 10, 1.5, 1);
  yDragArm.translate(314, 0, 8.0);
  col.add(mats.darkMetal, yDragArm);

  return col.buildGroup("gantry", [0, 0, D.zSupport]);
}

// ============================================================================
// 3. HEAD (carro X, corredera Z, cabezal láser estrecho, tobera latón en (0,0,4))
// ============================================================================
function buildHead(mats) {
  const col = crearColector();

  // --- 3.1 Patín lineal X sobre la guía delantera del puente ---
  addPatinLineal(col, mats, {
    axis: "x",
    topDir: "-y",
    cx: 0,
    cy: D.bridgeYFront - 2,
    cz: D.xRailZ,
    length: 44,
    width: 34,
    height: 15,
  });

  // --- 3.2 Placa carro X con pinzas de correa GT2 ---
  const carPlate = cajaRedondeada(52, 7.0, 56, 2.5, 2);
  carPlate.translate(0, 19.5, 66);
  col.add(mats.castIronDark, carPlate);

  // Abrazaderas de correa X (superior e inferior)
  for (const bz of [55.5, 70.5]) {
    const clamp = cajaRedondeada(14, 9.0, 6.0, 1.0, 1);
    clamp.translate(0, 24.5, bz);
    col.add(mats.darkMetal, clamp);
  }

  // --- 3.3 Corredera vertical Z (recorrido 0..20) con pomo superior de enfoque ---
  // Dos varillas rectificadas laterales para que el eje Z se vea mecánico y preciso
  for (const sx of [-18, 18]) {
    const rod = cilindro(2.8, 2.8, 54, "z", 12);
    rod.translate(sx, 14.5, 69);
    col.add(mats.groundSteel, rod);
  }
  // Pomo anodizado superior de ajuste fino Z
  const zKnob = cilindro(8.2, 8.8, 9.0, "z", 20);
  zKnob.translate(0, 17.0, 100.5);
  col.add(mats.darkMetal, zKnob);
  const zKnobCap = cilindro(5.8, 5.8, 2.0, "z", 16);
  zKnobCap.translate(0, 17.0, 105.5);
  col.add(mats.tealAccent, zKnobCap);

  // Abrazadera / puente que une la placa carro con el cuerpo óptico centrado en (0, 0)
  for (const yz of [49, 83]) {
    const yoke = cajaRedondeada(38, 22, 8.0, 1.8, 1);
    yoke.translate(0, 9.0, yz);
    col.add(mats.darkMetal, yoke);
  }
  // Tornillos laterales de fijación del yugo
  for (const sx of [-16, 16]) {
    addTornilloAllen(col, mats, sx, 16.0, 49, "y", 2.0, 1.0, 1);
    addTornilloAllen(col, mats, sx, 16.0, 83, "y", 2.0, 1.0, 1);
  }

  // --- 3.4 Cabezal óptico estrecho por abajo (punta de latón EXACTA en (0, 0, 4.0)) ---
  addCabezalLaser(col, mats);

  return col.buildGroup("head", [0, 0, D.zSupport]);
}

// ============================================================================
// Ensamblado principal y exportación GLB
// ============================================================================
async function main() {
  const mats = crearMaterialesLaser();
  const scene = new THREE.Scene();
  scene.name = "cortadora-laser";

  scene.add(buildBase(mats));
  scene.add(buildGantry(mats));
  scene.add(buildHead(mats));

  const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
  console.log(`Exportado ${OUT_GLB}: ${(bytes / 1024).toFixed(1)} kB`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
