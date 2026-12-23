// creality-k1/modelo.mjs
// Modelo 3D procedural de impresora CoreXY cerrada tipo Creality K1.
// Ejecutar desde la raíz: node creality-k1/modelo.mjs
// Unidades: mm, +Z arriba, +X derecha, frente mirando a -Y. Sin marcas, logotipos ni texto.

import * as THREE from "three";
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

// ============================================================================
// 1. Medidas nominales y cotas de seguridad (mm)
// ============================================================================
const BW = 220; // Zona útil X (ficha.json)
const BD = 220; // Zona útil Y (ficha.json)
const BH = 250; // Recorrido útil Z (ficha.json)
const HX = BW / 2; // 110
const HY = BD / 2; // 110

const BOQUILLA = 4.0; // Saliente libre bajo el cabezal (ficha.json)
const BARRA = 45.0; // Altura mínima de beam en Z (ficha.json)

// Envolvente exterior nominal de Creality K1 (ficha.json: 355 × 355 × 480)
const EXT_W = 355;
const EXT_D = 355;
const EXT_H = 480;
const WX = EXT_W / 2; // 177.5
const WY = EXT_D / 2; // 177.5

// Cotas verticales del bastidor
const FOOT_H = 9.0; // Patas de goma z = 0..9
const BASE_BOT = FOOT_H; // 9.0
const FLOOR_Z = 58.0; // Suelo interior de la cámara (plate bajas hasta 66.0 mm -> 8 mm libres)
const TOP_RIM_BOT = 428.0; // Borde inferior del travesaño frontal superior (despeja sightline detalle.jpg)
const TOP_RIM_TOP = 454.0; // Techo del bastidor metálico (tapa transparente va encima hasta 480)
const LID_TOP = 474.5; // Cúpula/borde de la tapa transparente
const LID_CREST = EXT_H; // 480.0 con asa superior

// Altura de la cama arriba del todo (F)
// En z_print = BH (250): plate_bottom = F - 250 - 19 = 66.0 -> +8 mm sobre FLOOR_Z (58.0)
// En z_print = 0:      head_top = F + 86 = 421.0 -> -7 mm bajo TOP_RIM_BOT (428.0)
const F = 335.0;

// Cama (plate, relativo a F)
const PEI_W = 230;
const PEI_D = 230;
const PLATE_MIN_Z = -19.0; // Suelo estricto de TODO plate
const PLATE_ARM_X = 139.0; // Extremo lateral de brazos Z de plate (AABB X = [-139, +139])
const PLATE_ARM_Y_BACK = 136.0; // Extremo trasero de brazo Z de plate (AABB Y = [-122, +136])

// Cabezal (head, relativo a F) — compacto: X ∈ [-26, 26], Y ∈ [-24, 22], Z ∈ [0, 86]
// Barrido en ver.mjs: X ∈ (-136, 136), Y ∈ (-134, 132), Z ∈ (340, 421)
const HEAD_MIN_X = -26.0;
const HEAD_MAX_X = 26.0;
const HEAD_MIN_Y = -24.0;
const HEAD_MAX_Y = 22.0;

// Ejes CoreXY en base (absolutos)
const Y_ROD_X = 155.5; // Varillas lineales Y en ±155.5 (r=5 -> inner 150.5 > 136)
const Y_ROD_Z_W = 398.0; // Altura absoluta varillas Y (local beam: 63.0)
const Y_ROD_Z = Y_ROD_Z_W - F; // 63.0

// Correas y poleas CoreXY (alineadas en X = ±148.0 para recorrido recto)
const BELT_X = 148.0;
const BELT_Z_LOW_W = 396.0; // local 61.0
const BELT_Z_HIGH_W = 404.0; // local 69.0
const IDLER_FRONT_Y = -146.0; // flangeR = 6.2 -> max Y = -139.8 (beam min = -129.0 -> 10.8 mm libres)
const MOTOR_REAR_X = 148.0;
const MOTOR_REAR_Y = 157.5; // cuerpo 36×36 -> Y ∈ [139.5, 175.5] (> 136.0 plate!)
const MOTOR_REAR_TOP_W = 334.0; // Z ∈ [292, 334] (< 340.0 head!)

// Torres Z (3 husillos TR8 + 4 varillas lisas) — fuera de AABB de plate y barrido de head
// Con r_cap = 7.4: lateral inner = 148.5 - 7.4 = 141.1 > 139.0 (+2.1 mm); trasero inner = 145.5 - 7.4 = 138.1 > 136.0 (+2.1 mm)
const Z_SIDE_X = 148.5;
const Z_SIDE_SCREW_Y = -62.0;
const Z_SIDE_ROD_Y = -84.0;
const Z_REAR_Y = 145.5;
const Z_REAR_ROD_X = 24.0; // Dos varillas lisas flanqueando el husillo trasero
const Z_TOWER_BOT = FLOOR_Z; // 58.0
const Z_TOWER_TOP = 338.6; // < 340.0 (head swept Z min!)

// Varillas lineales X (en beam, relativo a F)
const X_ROD_Y = 6.0;
const X_ROD_Z_LOW = 55.0; // r=4 -> 51.0 (con casquillo 6.5 -> 48.5 >= 45.0 BARRA)
const X_ROD_Z_HIGH = 74.0; // r=4 -> 78.0 (con casquillo 6.5 -> 80.5)
const BEAM_CARRIAGE_HY = 19.0; // beam Y local ∈ [-19, +19] -> barrido ±129.0

// Cámara interior, paneles y puerta
const CORNER_R = 16.0; // Radio exterior característico de las columnas fundidas K1
const PILLAR_INNER_X = 152.5; // Caras interiores de pilares frontales/traseros
const PILLAR_INNER_Y = 152.5;
const DOOR_Y = -173.8; // Centro vidrio puerta frontal (t = 3.2 -> [-175.4, -172.2])
const SIDE_GLASS_X = 173.5; // Centro vidrios laterales (t = 2.8 -> [±172.1, ±174.9])
const REAR_WALL_Y = 173.0; // Cara interior/centro panel trasero sólido

// ============================================================================
// 2. Materiales (paleta oscura neutra del kit + acentos sobrios K1)
// ============================================================================
const MATS = crearMaterialesOscuros({
  size: 384,
  xMin: -PEI_W / 2,
  xMax: PEI_W / 2,
  yMin: -PEI_D / 2 - 7,
  yMax: PEI_D / 2,
  borderHalfX: HX,
  borderHalfY: HY,
});

// Ajuste fino para lectura nítida y realista de Creality K1 (bastidor aluminio grafito neutro)
MATS.shellFrame.color.setHex(0x37383a);
MATS.shellFrame.roughness = 0.42;
MATS.shellFrame.metalness = 0.24;

MATS.shellPanel.color.setHex(0x4b4c4f);
MATS.shellPanel.roughness = 0.46;
MATS.shellPanel.metalness = 0.16;

MATS.shellTrim.color.setHex(0x747578);
MATS.shellTrim.roughness = 0.34;
MATS.shellTrim.metalness = 0.36;

MATS.chamberWall.color.setHex(0x5c5d60);
MATS.chamberWall.roughness = 0.56;
MATS.chamberWall.metalness = 0.12;

MATS.headCover.color.setHex(0x6e6f73);
MATS.headCover.roughness = 0.34;
MATS.headCover.metalness = 0.22;

// Vidrio nítido para puerta, laterales y tapa superior (fiel al estándar de la skill)
MATS.glassClear.color.setHex(0xe6e8ea);
MATS.glassClear.opacity = 0.12;
MATS.glassClear.roughness = 0.05;
MATS.glassClear.depthWrite = false;

// Borde cerámico sutil para puertas/tapas (frita oscura translúcida ligera)
const MAT_GLASS_EDGE = new THREE.MeshStandardMaterial({
  name: "glassEdge",
  color: 0x2c2d30,
  roughness: 0.28,
  metalness: 0.2,
});

// Pantalla táctil frontal con sutil brillo apagado y marco anodizado
const MAT_TOUCH_BEZEL = new THREE.MeshStandardMaterial({
  name: "touchBezel",
  color: 0x202124,
  roughness: 0.32,
  metalness: 0.22,
});

// Utilidad rápida para colocar una caja redondeada
function addBox(col, mat, dx, dy, dz, x, y, z, r = 1.0, segs = 2) {
  const g = cajaRedondeada(dx, dy, dz, r, segs);
  g.translate(x, y, z);
  col.add(mat, g);
}

// ============================================================================
// 3. Nodo raíz: base (0, 0, 0) — Bastidor, electrónica, pantalla, torres Z,
//    varillas Y, motores/poleas CoreXY, ventilador aux, puerta, vidrios y tapa
// ============================================================================
function buildBase() {
  const col = crearColector();

  // 3.1 Cuatro patas de goma escalonadas con collarín de aluminio (z = 0..9)
  const footCoords = [
    [-142, -142],
    [142, -142],
    [-142, 142],
    [142, 142],
  ];
  for (const [fx, fy] of footCoords) {
    const pad = revolucionZ(
      [
        [0, 0],
        [15.0, 0],
        [15.8, 1.2],
        [15.4, 5.2],
        [13.6, 6.2],
        [13.6, 7.2],
        [0, 7.2],
      ],
      20
    );
    pad.translate(fx, fy, 0);
    col.add(MATS.rubber, pad);

    const collar = cilindro(14.8, 15.2, 2.4, "z", 20);
    collar.translate(fx, fy, 7.8);
    col.add(MATS.shellTrim, collar);
  }

  // 3.2 Zócalo / base inferior electrónica (z = 9..58)
  const baseShape = rectRedondeado(EXT_W, EXT_D, CORNER_R);
  const plinth = extruirZ(baseShape, FLOOR_Z - BASE_BOT - 3.5, 2.2, 3, 14);
  plinth.translate(0, 0, BASE_BOT);
  col.add(MATS.shellFrame, plinth);

  // Bandas escalonadas / suelo interior elevado de la cámara (z = 54.5..58.0)
  const deckShape = rectRedondeado(EXT_W - 6, EXT_D - 6, CORNER_R - 2);
  const deck = extruirZ(deckShape, 3.8, 0.9, 2, 12);
  deck.translate(0, 0, FLOOR_Z - 3.8);
  col.add(MATS.chamberWall, deck);

  // Relieve moldeado del suelo interior de la cámara (evita superficie plana de CAD rápido)
  const floorTray = rectRedondeado(242, 236, 10);
  const floorTrayHole = huecoRectRedondeado(0, 0, 224, 218, 6);
  floorTray.holes.push(floorTrayHole);
  const floorTrayG = extruirZ(floorTray, 1.2, 0.3, 1, 10);
  floorTrayG.translate(0, -2, FLOOR_Z - 0.15);
  col.add(MATS.shellPanelInset, floorTrayG);
  // Tornillos perimetrales del piso de la cámara
  for (const [fx, fy] of [
    [-124, -120],
    [124, -120],
    [-124, 116],
    [124, 116],
    [0, -120],
  ]) {
    addTornilloAllen(col, MATS, fx, fy, FLOOR_Z + 0.1, "z", 1.8, 0.55, 1);
  }

  // Bisel perimetral inferior (junta horizontal estética entre zócalo y cámara)
  const seamBand = rectRedondeado(EXT_W - 2, EXT_D - 2, CORNER_R - 0.5);
  const seamH = huecoRectRedondeado(0, 0, EXT_W - 14, EXT_D - 14, CORNER_R - 3);
  seamBand.holes.push(seamH);
  const seamG = extruirZ(seamBand, 5.0, 0.6, 2, 12);
  seamG.translate(0, 0, FLOOR_Z - 5.2);
  col.add(MATS.shellTrim, seamG);

  // Rebajes / rejillas laterales de ventilación en el zócalo (izquierda y derecha)
  for (const sx of [-1, 1]) {
    const ventFrame = cajaRedondeada(2.4, 154, 22, 1.0, 1);
    ventFrame.translate(sx * (WX - 0.6), 4, 30.5);
    col.add(MATS.darkMatte, ventFrame);

    for (let i = -6; i <= 6; i++) {
      const fin = cajaRedondeada(3.0, 3.0, 16, 0.5, 1);
      fin.translate(sx * (WX - 0.4), 4 + i * 11.2, 30.5);
      col.add(MATS.shellFrame, fin);
    }
  }

  // Rejilla frontal baja del zócalo a la derecha de la pantalla
  for (let i = 0; i < 6; i++) {
    const slot = cajaRedondeada(6.0, 2.2, 14, 0.5, 1);
    slot.translate(92 + i * 9.5, -WY + 0.5, 31.0);
    col.add(MATS.darkMatte, slot);
  }

  // Placa trasera de zócalo (conector IEC, interruptor rojo, puerto USB/RJ45 y relieves)
  addBox(col, MATS.darkMatte, 52, 6, 30, 118, WY - 1.5, 30.5, 1.4, 2);
  // Toma IEC C14
  addBox(col, MATS.rubber, 24, 5, 17, 110, WY + 0.6, 30.5, 1.0, 1);
  for (const px of [-6, 0, 6]) {
    const pin = new THREE.BoxGeometry(2.0, 4.0, px === 0 ? 5.0 : 4.5);
    pin.translate(110 + px, WY + 1.0, px === 0 ? 33.0 : 28.0);
    col.add(MATS.aluminumBrushed, pin);
  }
  // Interruptor basculante rojo
  addBox(col, MATS.redAccent, 11.5, 4.5, 17, 134, WY + 0.8, 30.5, 0.9, 1);
  // Puerto Ethernet + USB en lado opuesto trasero
  addBox(col, MATS.darkMatte, 36, 5, 16, -118, WY - 1.2, 31.0, 1.0, 1);
  addBox(col, MATS.darkMetal, 12, 4, 9.5, -125, WY + 0.2, 31.0, 0.6, 1);
  addBox(col, MATS.darkMetal, 10, 4, 5.5, -109, WY + 0.2, 31.0, 0.5, 1);

  // Puerto USB frontal izquierdo en el zócalo (rasgo real K1 junto a la pantalla)
  addBox(col, MATS.darkMetal, 13.0, 4.0, 6.6, -118, -WY - 0.1, 31.0, 0.8, 1);
  addBox(col, MATS.rubber, 9.8, 2.5, 3.2, -118, -WY - 1.0, 31.0, 0.3, 1);

  // 3.3 Pantalla táctil frontal inclinada de 4.3" (rasgo icónico Creality K1!)
  // Anclada sólidamente al zócalo frontal (-WY) mediante consola escalonada
  const lcdX = -18.0; // Ligeramente hacia el centro-izquierda, igual que la K1 real
  const lcdTilt = 0.24; // ~14° inclinada hacia arriba
  const consoleBase = cajaRedondeada(114, 16, 46, 3.0, 2);
  consoleBase.translate(lcdX, -WY + 2.0, 33.0);
  col.add(MATS.shellFrame, consoleBase);

  // Cuña/soporte que abraza la pantalla por detrás sin rendija
  const lcdBack = cajaRedondeada(110, 15, 58, 3.0, 2);
  lcdBack.rotateX(lcdTilt);
  lcdBack.translate(lcdX, -WY - 6.5, 38.0);
  col.add(MATS.shellFrame, lcdBack);

  const lcdBezel = cajaRedondeada(106, 6.0, 56, 2.6, 2);
  lcdBezel.rotateX(lcdTilt);
  lcdBezel.translate(lcdX, -WY - 12.2, 39.2);
  col.add(MAT_TOUCH_BEZEL, lcdBezel);

  // Cristal brillante oscuro de la pantalla táctil (sin texto ni logos)
  const lcdGlass = cajaRedondeada(95, 2.0, 48, 1.4, 2);
  lcdGlass.rotateX(lcdTilt);
  lcdGlass.translate(lcdX, -WY - 14.8, 39.8);
  col.add(MATS.glassScreen, lcdGlass);

  // Pequeña línea biselada decorativa bajo el cristal (acentúa volumen sin texto)
  const lcdTrim = cajaRedondeada(34, 1.6, 1.8, 0.4, 1);
  lcdTrim.rotateX(lcdTilt);
  lcdTrim.translate(lcdX, -WY - 15.2, 16.5);
  col.add(MATS.shellTrim, lcdTrim);

  // 3.4 Cuatro columnas de esquina fundidas en aluminio grafito (z = 56..432)
  // Perfil en L redondeado que queda estrictamente por fuera del barrido de head (|x|>=136, |y|>=134)
  const colH = TOP_RIM_BOT + 4 - (FLOOR_Z - 2);
  const cornerDefs = [
    [-1, -1],
    [1, -1],
    [-1, 1],
    [1, 1],
  ];
  for (const [sx, sy] of cornerDefs) {
    // Perfil en escuadra limpia en XY
    const s = new THREE.Shape();
    const ox = sx * WX;
    const oy = sy * WY;
    const tOut = 21.0; // ancho de cara frontal/lateral
    const tThick = 11.5; // espesor hacia adentro
    const rOuter = CORNER_R;

    if (sx === -1 && sy === -1) {
      s.moveTo(ox + rOuter, oy);
      s.lineTo(ox + tOut, oy);
      s.lineTo(ox + tOut, oy + tThick);
      s.lineTo(ox + tThick, oy + tThick);
      s.lineTo(ox + tThick, oy + tOut);
      s.lineTo(ox, oy + tOut);
      s.lineTo(ox, oy + rOuter);
      s.absarc(ox + rOuter, oy + rOuter, rOuter, Math.PI, Math.PI * 1.5, false);
    } else if (sx === 1 && sy === -1) {
      s.moveTo(ox - rOuter, oy);
      s.absarc(ox - rOuter, oy + rOuter, rOuter, -Math.PI / 2, 0, false);
      s.lineTo(ox, oy + tOut);
      s.lineTo(ox - tThick, oy + tOut);
      s.lineTo(ox - tThick, oy + tThick);
      s.lineTo(ox - tOut, oy + tThick);
      s.lineTo(ox - tOut, oy);
    } else if (sx === 1 && sy === 1) {
      s.moveTo(ox, oy - rOuter);
      s.absarc(ox - rOuter, oy - rOuter, rOuter, 0, Math.PI / 2, false);
      s.lineTo(ox - tOut, oy);
      s.lineTo(ox - tOut, oy - tThick);
      s.lineTo(ox - tThick, oy - tThick);
      s.lineTo(ox - tThick, oy - tOut);
      s.lineTo(ox, oy - tOut);
    } else {
      s.moveTo(ox + rOuter, oy);
      s.absarc(ox + rOuter, oy - rOuter, rOuter, Math.PI / 2, Math.PI, false);
      s.lineTo(ox, oy - tOut);
      s.lineTo(ox + tThick, oy - tOut);
      s.lineTo(ox + tThick, oy - tThick);
      s.lineTo(ox + tOut, oy - tThick);
      s.lineTo(ox + tOut, oy);
    }
    const pillar = extruirZ(s, colH, 1.4, 2, 10);
    pillar.translate(0, 0, FLOOR_Z - 2);
    col.add(MATS.shellFrame, pillar);

    // Moldura vertical biselada exterior en cada esquina (firma industrial K1)
    addBox(
      col,
      MATS.shellTrim,
      6.5,
      6.5,
      colH - 18,
      sx * (WX - 6.8),
      sy * (WY - 6.8),
      FLOOR_Z + colH / 2 - 2,
      1.8,
      2
    );

    // Dos collarines / tapas de junta de fundición discretas en pie y capitel (sin estorbar bisagras)
    for (const cz of [FLOOR_Z + 5.5, TOP_RIM_BOT - 4.5]) {
      addBox(
        col,
        MATS.shellPanel,
        15.0,
        15.0,
        4.2,
        sx * (WX - 10.6),
        sy * (WY - 10.6),
        cz,
        1.4,
        2
      );
    }

    // Tornillos Allen visibles en los refuerzos de esquina laterales
    for (const tz of [72, 240, 412]) {
      addTornilloAllen(col, MATS, sx * (WX - 0.5), sy * (WY - 14.5), tz, "x", 1.8, 0.9, sx);
    }
  }

  // 3.5 Marco superior continuo (z = 428..454) — redondeado y despejando el cabezal
  const topOuter = rectRedondeado(EXT_W, EXT_D, CORNER_R);
  const topHole = huecoRectRedondeado(0, 0, EXT_W - 36, EXT_D - 36, CORNER_R - 4);
  topOuter.holes.push(topHole);
  const topRim = extruirZ(topOuter, TOP_RIM_TOP - TOP_RIM_BOT, 2.0, 3, 14);
  topRim.translate(0, 0, TOP_RIM_BOT);
  col.add(MATS.shellFrame, topRim);

  // Bisel superior satinado sobre el marco
  const topTrimShape = rectRedondeado(EXT_W - 4, EXT_D - 4, CORNER_R - 1);
  const topTrimHole = huecoRectRedondeado(0, 0, EXT_W - 22, EXT_D - 22, CORNER_R - 3);
  topTrimShape.holes.push(topTrimHole);
  const topTrim = extruirZ(topTrimShape, 3.0, 0.6, 2, 12);
  topTrim.translate(0, 0, TOP_RIM_TOP - 1.5);
  col.add(MATS.shellTrim, topTrim);

  // Junta de goma negra donde asienta la tapa superior transparente
  const lidGasketShape = rectRedondeado(EXT_W - 18, EXT_D - 18, CORNER_R - 3);
  const lidGasketHole = huecoRectRedondeado(0, 0, EXT_W - 28, EXT_D - 28, CORNER_R - 4);
  lidGasketShape.holes.push(lidGasketHole);
  const lidGasket = extruirZ(lidGasketShape, 2.8, 0.4, 1, 10);
  lidGasket.translate(0, 0, TOP_RIM_TOP + 1.0);
  col.add(MATS.rubber, lidGasket);

  // Tiras LED interiores de cámara (izquierda y frente-superior, bajo el borde z=428)
  addBox(col, MATS.ledStrip, 180, 4.2, 2.4, 0, -WY + 18.5, TOP_RIM_BOT + 0.2, 0.5, 1);
  addBox(col, MATS.ledStrip, 4.2, 160, 2.4, -WX + 18.5, -10, TOP_RIM_BOT + 0.2, 0.5, 1);

  // 3.6 Panel trasero sólido (moldeado, ventilado y con detalles reales K1)
  // Cara trasera exterior: y ∈ [171.0, 177.5], z = 54..434 (fuera de head swept max Y = 132)
  addBox(col, MATS.shellPanel, EXT_W - 30, 6.8, TOP_RIM_BOT - FLOOR_Z + 12, 0, WY - 3.6, (FLOOR_Z + TOP_RIM_BOT) / 2, 1.8, 2);

  // Marco interior del panel trasero (en dos planos para evitar aspecto plano)
  addBox(col, MATS.shellPanelInset, EXT_W - 68, 3.0, TOP_RIM_BOT - FLOOR_Z - 46, 0, WY - 6.6, (FLOOR_Z + TOP_RIM_BOT) / 2, 1.5, 1);

  // Costillas verticales exteriores en el panel trasero
  for (const rx of [-110, -70, 70, 110]) {
    addBox(col, MATS.shellFrame, 6.0, 2.2, 265, rx, WY - 0.1, 240, 0.8, 1);
  }

  // Ventilador trasero de extracción de cámara + rejilla (arriba a la izquierda/centro, debajo de Z=428)
  const exhX = -62.0;
  const exhZ = 330.0;
  addBox(col, MATS.shellFrame, 96, 10.0, 96, exhX, WY + 0.2, exhZ, 9.0, 2);
  // Aro oscuro rebajado + rotor de 7 aspas visible entre lamas abiertas
  const exhCav = cilindro(36.0, 36.0, 2.0, "y", 28);
  exhCav.translate(exhX, WY + 4.4, exhZ);
  col.add(MATS.rubber, exhCav);
  addRotorVentilador(col, MATS, {
    x: exhX,
    y: WY + 5.0,
    z: exhZ,
    radius: 33,
    axis: "y",
    bladeCount: 7,
    hubRatio: 0.28,
    thickness: 3.4,
    bladeThick: 1.4,
    pitch: 0.48,
  });
  // Rejilla exterior de lamas finas (deja leer las 7 aspas detrás sin tocarlas)
  for (let i = -2; i <= 2; i++) {
    addBox(col, MATS.shellTrim, 74, 1.5, 2.0, exhX, WY + 7.8, exhZ + i * 13.0, 0.4, 1);
  }

  // Soporte compacto de bobina trasero + sensor de filamento (fiel a K1, saliente contenido)
  addBox(col, MATS.shellFrame, 36, 10, 44, 0, WY + 4.5, 315, 2.5, 2);
  const spoolArm = cilindro(10.5, 11.5, 24, "y", 20);
  spoolArm.translate(0, WY + 18.0, 315);
  col.add(MATS.darkMetal, spoolArm);
  const spoolLip = cilindro(13.2, 13.2, 3.2, "y", 20);
  spoolLip.translate(0, WY + 29.0, 315);
  col.add(MATS.shellTrim, spoolLip);

  // Pequeño sensor de agotamiento de filamento trasero superior + entrada PTFE
  addBox(col, MATS.darkMatte, 26, 13, 30, 32, WY + 5.0, 368, 2.2, 2);
  const rearCoupler = cilindro(4.2, 4.2, 8.0, "z", 12);
  rearCoupler.translate(32, WY + 5.0, 386.5);
  col.add(MATS.steelPolished, rearCoupler);

  // Rejilla trasera vertical derecha (salida de aire / electrónica superior)
  for (let i = 0; i < 7; i++) {
    addBox(col, MATS.darkMatte, 4.0, 3.0, 56, 76 + i * 9.5, WY - 0.1, 336, 0.6, 1);
  }

  // Largueros horizontales interiores laterales en z = 334.5 (atan sólidamente las torres Z,
  // el ventilador auxiliar, los motores traseros y las columnas — cero piezas flotantes!)
  // Ubicados estrictamente en |x| ∈ [154.0, 170.5] (> 139 plate!) y z ∈ [329.5, 339.0] (< 340 head!)
  for (const sx of [-1, 1]) {
    addBox(col, MATS.shellFrame, 15.5, 326.0, 9.5, sx * 162.5, 2.0, 334.2, 1.6, 2);
    // Nervio inferior fino de rigidez lateral
    addBox(col, MATS.shellTrim, 4.0, 316.0, 2.4, sx * 155.0, 2.0, 329.8, 0.6, 1);
    // Cableado vertical recogido en funda negra junto a la columna trasera interior
    const loom = cilindro(3.2, 3.2, 272.0, "z", 12);
    loom.translate(sx * 160.5, 154.0, 194.0);
    col.add(MATS.rubber, loom);
    // Bridas de amarre del mazo de cables
    for (const cz of [110, 195, 280]) {
      addBox(col, MATS.darkMetal, 9.0, 9.0, 3.5, sx * 160.5, 154.0, cz, 0.8, 1);
    }
  }
  // Larguero horizontal interior trasero en z = 334.2 (y ∈ [150.0, 171.0], > 136 plate!, < 340 head!)
  addBox(col, MATS.shellFrame, 322.0, 20.0, 9.5, 0, 160.5, 334.2, 1.6, 2);

  // Pequeño lazo corto de tubo PTFE interior sobre el sensor trasero (termina sólido en el techo trasero)
  const ptfeInner = tuboCurvo(
    [
      [32.0, 168.0, 386.0],
      [32.0, 164.0, 405.0],
      [18.0, 164.0, 416.0],
      [0.0, 164.0, 418.0],
    ],
    2.1,
    18,
    8
  );
  col.add(MATS.ptfeTube, ptfeInner);
  addBox(col, MATS.darkMetal, 10, 8, 8, 0, 164.0, 418.0, 1.2, 1);

  // 3.7 Ventilador auxiliar lateral DERECHO (anclado al larguero z=334 y desplazado hacia atrás)
  // Ubicación estricta: x ∈ [147.5, 168.5] (> 139.0 plate!), y ∈ [-2, +78], z ∈ [262, 334] (< 340 head!)
  const auxX = 158.0;
  const auxY = 38.0;
  const auxZ = 296.0;
  addBox(col, MATS.shellFrame, 19.5, 80, 68, auxX, auxY, auxZ, 5.0, 2);
  addBox(col, MATS.shellPanelInset, 14.0, 68, 56, auxX - 2.2, auxY, auxZ, 3.5, 2);
  // Rebaje circular de toma de aire + rotor de 7 aspas visible hacia -X
  const auxRing = revolucionZ(
    [
      [21.5, 0],
      [26.0, 0],
      [26.0, 2.8],
      [23.0, 4.2],
      [21.5, 4.2],
    ],
    24
  );
  auxRing.rotateY(-Math.PI / 2);
  auxRing.translate(auxX - 9.2, auxY, auxZ - 3.0);
  col.add(MATS.shellTrim, auxRing);
  const auxBack = cilindro(21.6, 21.6, 1.4, "x", 20);
  auxBack.translate(auxX - 9.8, auxY, auxZ - 3.0);
  col.add(MATS.rubber, auxBack);
  addRotorVentilador(col, MATS, {
    x: auxX - 11.4,
    y: auxY,
    z: auxZ - 3.0,
    radius: 20.8,
    axis: "x",
    bladeCount: 7,
    hubRatio: 0.3,
    thickness: 2.2,
    bladeThick: 1.1,
    pitch: 0.45,
  });
  // Carcasa exterior (+X, visible a través del vidrio lateral derecho) con rejilla moldeada y tornillos
  addBox(col, MATS.shellPanelInset, 2.2, 66, 54, auxX + 9.4, auxY, auxZ, 2.5, 1);
  for (let i = -2; i <= 2; i++) {
    addBox(col, MATS.darkMatte, 2.6, 52, 3.6, auxX + 10.1, auxY, auxZ + i * 9.5, 0.6, 1);
  }
  const auxBoss = cilindro(8.5, 9.5, 2.2, "x", 18);
  auxBoss.translate(auxX + 10.4, auxY, auxZ - 2.0);
  col.add(MATS.shellTrim, auxBoss);
  // Tornillos en las 4 esquinas interiores y exteriores del ventilador auxiliar
  for (const [dy, dz] of [
    [-31, -25],
    [31, -25],
    [-31, 25],
    [31, 25],
  ]) {
    addTornilloAllen(col, MATS, auxX - 9.5, auxY + dy, auxZ + dz, "x", 1.5, 0.6, -1);
    addTornilloAllen(col, MATS, auxX + 9.8, auxY + dy, auxZ + dz, "x", 1.6, 0.7, 1);
  }
  // Tobera superior integrada que sopla hacia -X sobre la zona útil (bajo z=334, >141 en X)
  addBox(col, MATS.darkMatte, 18.0, 62, 13.0, 152.5, auxY, 326.0, 1.6, 2);
  addBox(col, MATS.rubber, 3.0, 56, 7.2, 143.0, auxY, 326.0, 0.6, 1);
  // Columna de apoyo escalonada hasta el piso interior (integrada con el marco, sin aspecto de palo fino)
  addBox(col, MATS.shellFrame, 16.0, 22.0, 208.0, 162.5, 67.0, 162.0, 2.2, 2);
  addBox(col, MATS.shellTrim, 4.0, 24.0, 8.0, 160.0, 67.0, 62.0, 1.0, 1);

  // Cámara interior AI compacta anclada al larguero izquierdo y pilar frontal (sin flotar!)
  addBox(col, MATS.shellFrame, 14.0, 14.0, 20.0, -162.0, -155.0, 326.0, 1.8, 2);
  addBox(col, MATS.darkMatte, 18.0, 18.0, 14.0, -156.5, -148.5, 320.0, 2.5, 2);
  const camLens = cilindro(4.2, 4.6, 5.2, "y", 16);
  camLens.rotateZ(-0.55);
  camLens.translate(-151.0, -142.0, 318.8);
  col.add(MATS.darkMetal, camLens);
  const camGlass = cilindro(3.1, 3.1, 1.2, "y", 16);
  camGlass.rotateZ(-0.55);
  camGlass.translate(-149.4, -140.4, 318.4);
  col.add(MATS.glassScreen, camGlass);

  // 3.8 Tres torres Z (3 husillos TR8 + 4 varillas lisas)
  // Todas terminan en z = 338.6 mm (< 340.0 head!) y sus inner edges son >= 141.1 (X) y >= 138.1 (Y)
  const buildZTower = (x, y, hasRodAxis, rodOffset) => {
    // Husillo trapezoidal T8 con rosca fina del kit
    addHusilloZ(col, MATS, {
      x,
      y,
      zStart: Z_TOWER_BOT + 1.0,
      zEnd: Z_TOWER_TOP - 4.0,
      rOuter: 4.0,
      rInner: 3.3,
      pitch: 4.2,
      ribHeight: 1.4,
      segs: 12,
    });
    // Brida/cojinete inferior escalonado en el suelo de la cámara
    const botFlange = cilindro(8.2, 9.2, 7.0, "z", 18);
    botFlange.translate(x, y, Z_TOWER_BOT + 3.5);
    col.add(MATS.darkMetal, botFlange);
    const botRing = cilindro(10.0, 10.6, 2.0, "z", 18);
    botRing.translate(x, y, Z_TOWER_BOT + 1.0);
    col.add(MATS.shellTrim, botRing);

    // Cojinete superior compacto (r = 7.4 -> 148.5 - 7.4 = 141.1 > 139.0!)
    const topCap = cilindro(7.0, 7.4, 7.5, "z", 18);
    topCap.translate(x, y, Z_TOWER_TOP - 3.75);
    col.add(MATS.darkMetal, topCap);

    // Cartela metálica horizontal que une el tope de la torre Z al larguero lateral/trasero
    if (hasRodAxis === "side") {
      const s = Math.sign(x);
      addBox(col, MATS.shellFrame, 20.0, 48.0, 8.2, s * 155.5, y - 11.0, Z_TOWER_TOP - 4.0, 1.5, 2);
      // Varilla lisa Z
      const ry = y + rodOffset;
      const rod = cilindro(4.0, 4.0, Z_TOWER_TOP - Z_TOWER_BOT - 2.0, "z", 16);
      rod.translate(x, ry, (Z_TOWER_BOT + Z_TOWER_TOP) / 2);
      col.add(MATS.steelPolished, rod);
      const rFlange = cilindro(7.0, 7.8, 6.2, "z", 16);
      rFlange.translate(x, ry, Z_TOWER_BOT + 3.1);
      col.add(MATS.darkMetal, rFlange);
      const rTopCap = cilindro(6.8, 7.2, 7.0, "z", 16);
      rTopCap.translate(x, ry, Z_TOWER_TOP - 3.5);
      col.add(MATS.darkMetal, rTopCap);
    } else {
      // Torre trasera central: dos varillas flanqueando el husillo + cartela hacia larguero trasero
      addBox(col, MATS.shellFrame, 70.0, 22.0, 8.2, 0, y + 10.5, Z_TOWER_TOP - 4.0, 1.5, 2);
      for (const sx of [-1, 1]) {
        const rx = sx * Z_REAR_ROD_X;
        const rod = cilindro(4.0, 4.0, Z_TOWER_TOP - Z_TOWER_BOT - 2.0, "z", 16);
        rod.translate(rx, y, (Z_TOWER_BOT + Z_TOWER_TOP) / 2);
        col.add(MATS.steelPolished, rod);
        const rFlange = cilindro(7.0, 7.8, 6.2, "z", 16);
        rFlange.translate(rx, y, Z_TOWER_BOT + 3.1);
        col.add(MATS.darkMetal, rFlange);
        const rTopCap = cilindro(6.8, 7.2, 7.0, "z", 16);
        rTopCap.translate(rx, y, Z_TOWER_TOP - 3.5);
        col.add(MATS.darkMetal, rTopCap);
      }
    }
  };

  buildZTower(-Z_SIDE_X, Z_SIDE_SCREW_Y, "side", Z_SIDE_ROD_Y - Z_SIDE_SCREW_Y);
  buildZTower(Z_SIDE_X, Z_SIDE_SCREW_Y, "side", Z_SIDE_ROD_Y - Z_SIDE_SCREW_Y);
  buildZTower(0, Z_REAR_Y, "rear", 0);

  // 3.9 Mecánica CoreXY fija en base (varillas Y, soportes, poleas, correas, motores NEMA)
  for (const sx of [-1, 1]) {
    // Varilla lisa Y de acero pulido (10 mm)
    const yRod = cilindro(5.0, 5.0, 306.0, "y", 18);
    yRod.translate(sx * Y_ROD_X, 0, Y_ROD_Z_W);
    col.add(MATS.steelPolished, yRod);

    // Soporte delantero de varilla Y (y ∈ [-163, -137], 8 mm libre de beam min -129!)
    addBox(col, MATS.shellFrame, 26, 26, 30, sx * 151.5, -150.0, Y_ROD_Z_W, 2.2, 2);
    // Soporte trasero de varilla Y (y ∈ [+137, +166], 8 mm libre de beam max +129!)
    addBox(col, MATS.shellFrame, 28, 29, 32, sx * 151.5, 151.5, Y_ROD_Z_W, 2.2, 2);

    // Polea loca delantera (flangeR = 6.2 -> max Y = -139.8, 10.8 mm libre de beam)
    addPoleaConBridas(col, MATS, {
      x: sx * BELT_X,
      y: IDLER_FRONT_Y,
      z: BELT_Z_LOW_W,
      axis: "z",
      radius: 5.0,
      width: 6.2,
      flangeR: 6.2,
    });
    addPoleaConBridas(col, MATS, {
      x: sx * BELT_X,
      y: IDLER_FRONT_Y,
      z: BELT_Z_HIGH_W,
      axis: "z",
      radius: 5.0,
      width: 6.2,
      flangeR: 6.2,
    });

    // Polea motriz trasera (sobre eje vertical que sube del motor colgante)
    addPoleaConBridas(col, MATS, {
      x: sx * MOTOR_REAR_X,
      y: MOTOR_REAR_Y,
      z: BELT_Z_LOW_W,
      axis: "z",
      radius: 5.6,
      width: 6.2,
      flangeR: 7.0,
    });
    addPoleaConBridas(col, MATS, {
      x: sx * MOTOR_REAR_X,
      y: MOTOR_REAR_Y,
      z: BELT_Z_HIGH_W,
      axis: "z",
      radius: 5.6,
      width: 6.2,
      flangeR: 7.0,
    });

    // Eje vertical del motor NEMA trasero (sube de z=334 a z=412, siempre en y=157.5)
    const shaft = cilindro(2.5, 2.5, 82.0, "z", 12);
    shaft.translate(sx * MOTOR_REAR_X, MOTOR_REAR_Y, 373.0);
    col.add(MATS.steelPolished, shaft);

    // Cuerpo del motor CoreXY colgando bajo la plataforma trasera (y ∈ [139.5, 175.5], z ∈ [292, 334])
    // Fuera de plate (y_max = 138.0) Y por debajo de head (z_min = 340.0)!
    addBox(
      col,
      MATS.darkMetal,
      36,
      36,
      40,
      sx * MOTOR_REAR_X,
      MOTOR_REAR_Y,
      MOTOR_REAR_TOP_W - 22,
      3.5,
      2
    );
    // Tapa superior del motor / placa de montaje fijada al rincón trasero
    addBox(
      col,
      MATS.shellTrim,
      36,
      36,
      4.5,
      sx * MOTOR_REAR_X,
      MOTOR_REAR_Y,
      MOTOR_REAR_TOP_W - 2.25,
      2.5,
      2
    );
    // Tapa inferior tipo NEMA con relieve circular
    const motCap = cilindro(12.0, 12.0, 2.5, "z", 16);
    motCap.translate(sx * MOTOR_REAR_X, MOTOR_REAR_Y, MOTOR_REAR_TOP_W - 43.0);
    col.add(MATS.rubber, motCap);

    // Correas GT2 longitudinales laterales fijas (planas verticales, sin dientes hacia +Z)
    addBox(col, MATS.rubber, 1.8, 303.0, 5.8, sx * BELT_X, 5.5, BELT_Z_LOW_W, 0.3, 1);
    addBox(col, MATS.rubber, 1.8, 303.0, 5.8, sx * BELT_X, 5.5, BELT_Z_HIGH_W, 0.3, 1);
    // Retornos finos exteriores (en ±168.0 -> +1.6 mm libres fuera del carro beam ±165.5!)
    addBox(col, MATS.rubber, 1.8, 303.0, 5.8, sx * 168.0, 5.5, BELT_Z_LOW_W, 0.3, 1);
    addBox(col, MATS.rubber, 1.8, 303.0, 5.8, sx * 168.0, 5.5, BELT_Z_HIGH_W, 0.3, 1);
  }

  // Tramos traseros cruzados de las correas GT2 (y = 157.5, detrás de todo beam y head)
  addBox(col, MATS.rubber, MOTOR_REAR_X * 2, 2.2, 5.5, 0, MOTOR_REAR_Y + 5.2, BELT_Z_LOW_W, 0.4, 1);
  addBox(col, MATS.rubber, MOTOR_REAR_X * 2, 2.2, 5.5, 0, MOTOR_REAR_Y + 5.2, BELT_Z_HIGH_W, 0.4, 1);

  // 3.10 Puerta frontal de vidrio transparente con bisagras y tirador (fiel a K1)
  // Puerta: x ∈ [-158.0, +158.0], z ∈ [62.0, 425.0], vidrio en y = -173.8
  // Panel de vidrio transparente nítido (glassClear, opacity 0.12)
  const doorH = TOP_RIM_BOT - FLOOR_Z - 6.0; // 364 mm
  const doorZ = FLOOR_Z + 3.0 + doorH / 2; // 243.0
  const doorGlass = cajaRedondeada(314, 3.0, doorH, 2.5, 2);
  doorGlass.translate(0, DOOR_Y, doorZ);
  col.add(MATS.glassClear, doorGlass);

  // Borde perimetral ultrafino en puerta (4 mm — no tapa el cabezal ni la boquilla)
  const doorEdgeShape = rectRedondeado(316, doorH + 2, 4.0);
  const doorEdgeHole = huecoRectRedondeado(0, 0, 307, doorH - 7, 2.5);
  doorEdgeShape.holes.push(doorEdgeHole);
  const doorFrame = extruirY(doorEdgeShape, 3.6, 0.3, 1, 10);
  doorFrame.translate(0, DOOR_Y, doorZ);
  col.add(MAT_GLASS_EDGE, doorFrame);

  // Dos bisagras exteriores mecanizadas en el lado IZQUIERDO (-X), solapando sólidamente puerta y pilar
  for (const hz of [128.0, 358.0]) {
    addBox(col, MATS.darkMetal, 12.0, 9.0, 26.0, -159.5, -WY + 0.5, hz, 1.5, 2);
    const pin = cilindro(3.8, 3.8, 29.0, "z", 14);
    pin.translate(-160.2, -WY - 3.2, hz);
    col.add(MATS.shellTrim, pin);
    addBox(col, MATS.darkMetal, 20.0, 5.2, 22.0, -151.0, DOOR_Y - 1.6, hz, 1.2, 2);
    addTornilloAllen(col, MATS, -146.0, DOOR_Y - 4.2, hz + 5.5, "y", 1.5, 0.6, -1);
    addTornilloAllen(col, MATS, -146.0, DOOR_Y - 4.2, hz - 5.5, "y", 1.5, 0.6, -1);
  }

  // Tirador vertical estilizado de aluminio anodizado en el lado DERECHO (+X)
  const handleX = 149.0;
  addBox(col, MATS.shellTrim, 6.5, 4.5, 92.0, handleX, DOOR_Y - 10.5, 245.0, 2.0, 2);
  for (const hsz of [214.0, 276.0]) {
    addBox(col, MATS.darkMetal, 6.0, 9.5, 8.5, handleX, DOOR_Y - 5.5, hsz, 1.2, 2);
  }
  // Base magnética discreta dentro del canto derecho
  addBox(col, MATS.darkMetal, 4.5, 4.0, 22.0, 154.5, DOOR_Y + 2.5, 245.0, 0.8, 1);

  // 3.11 Paneles laterales transparentes (rasgo característico Creality K1!)
  for (const sx of [-1, 1]) {
    const sideGlass = cajaRedondeada(2.8, 310, doorH, 2.0, 2);
    sideGlass.translate(sx * SIDE_GLASS_X, 0, doorZ);
    col.add(MATS.glassClear, sideGlass);

    // Junta negra perimetral delgada alrededor del cristal lateral
    const sEdge = rectRedondeado(312, doorH + 2, 4.0);
    const sHole = huecoRectRedondeado(0, 0, 302, doorH - 8, 2.5);
    sEdge.holes.push(sHole);
    const sFrame = extruirX(sEdge, 3.6, 0.3, 1, 10);
    sFrame.translate(sx * SIDE_GLASS_X, 0, doorZ);
    col.add(MAT_GLASS_EDGE, sFrame);

    // 4 tornillos de montaje avellanados en las esquinas del panel acrílico
    for (const sy of [-142, 142]) {
      for (const sz of [76, 412]) {
        addTornilloAllen(col, MATS, sx * (SIDE_GLASS_X + 1.8), sy, sz, "x", 2.0, 0.7, sx);
      }
    }
  }

  // 3.12 Tapa superior transparente removible con asa centrada frontal (z = 456..480)
  const lidShape = rectRedondeado(EXT_W - 20, EXT_D - 20, CORNER_R - 3);
  const lidRimShape = rectRedondeado(EXT_W - 18, EXT_D - 18, CORNER_R - 3);
  const lidRimHole = huecoRectRedondeado(0, 0, EXT_W - 34, EXT_D - 34, CORNER_R - 5);
  lidRimShape.holes.push(lidRimHole);
  const lidEdge = extruirZ(lidRimShape, 4.2, 0.6, 2, 12);
  lidEdge.translate(0, 0, TOP_RIM_TOP + 2.6);
  col.add(MAT_GLASS_EDGE, lidEdge);

  // Lámina superior cristalina plana con paredes perimetrales biseladas (tapa acrílica K1)
  const lidGlass = extruirZ(lidShape, 3.2, 0.8, 2, 12);
  lidGlass.translate(0, 0, TOP_RIM_TOP + 16.5);
  col.add(MATS.glassClear, lidGlass);

  // Faldas laterales inclinadas/rectas transparentes que elevan la tapa sobre el cabezal
  const skirtShape = rectRedondeado(EXT_W - 20, EXT_D - 20, CORNER_R - 3);
  const skirtHole = huecoRectRedondeado(0, 0, EXT_W - 26, EXT_D - 26, CORNER_R - 4);
  skirtShape.holes.push(skirtHole);
  const lidSkirt = extruirZ(skirtShape, 12.2, 0.4, 1, 12);
  lidSkirt.translate(0, 0, TOP_RIM_TOP + 5.5);
  col.add(MATS.glassClear, lidSkirt);

  // Asa horizontal discreta de aluminio/plástico grafito centrada en el borde frontal de la tapa
  // Altura final exacta: 480.0 mm
  const topHandleZ = TOP_RIM_TOP + 19.7; // 473.7 base + 6.3 = 480.0
  addBox(col, MATS.shellFrame, 96, 12, 6.2, 0, -142, topHandleZ + 3.1, 2.0, 2);
  addBox(col, MATS.shellTrim, 84, 5.5, 2.0, 0, -142, topHandleZ + 5.6, 0.8, 1);
  // Pequeños tornillos bajo el asa
  for (const hxPos of [-36, 36]) {
    addTornilloAllen(col, MATS, hxPos, -142, topHandleZ + 0.1, "z", 1.8, 0.6, 1);
  }

  return col.buildGroup("base", [0, 0, 0]);
}

// ============================================================================
// 4. Nodo raíz: plate (0, 0, F) — Cama caliente, chapa PEI y sub-bastidor Z
//    Cara superior EXACTA en z = 0, suelo estricto en z = -19.0
//    AABB estricto: X ∈ [-141.0, +141.0], Y ∈ [-122.0, +138.0]
// ============================================================================
function buildPlate() {
  const col = crearColector();

  // 4.1 Chapa magnética texturizada PEI (230 × 230 mm, cara superior en z = 0.0)
  const peiShape = rectRedondeado(PEI_W, PEI_D, 4.5);
  const peiTop = new THREE.ShapeGeometry(peiShape, 10);
  // Mapear UVs al tamaño real de la chapa para alinear el borde de 220×220
  const pos = peiTop.attributes.position;
  const uv = new Float32Array(pos.count * 2);
  for (let i = 0; i < pos.count; i++) {
    uv[i * 2] = (pos.getX(i) + PEI_W / 2) / PEI_W;
    uv[i * 2 + 1] = (pos.getY(i) + PEI_D / 2 + 7) / (PEI_D + 7);
  }
  peiTop.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  // z = 0.0 exacto!
  col.add(MATS.peiPlate, peiTop);

  // Cuerpo de la chapa PEI (z = -1.0 .. -0.05) + lengüeta frontal
  const peiBody = extruirZ(peiShape, 0.95, 0.12, 1, 10);
  peiBody.translate(0, 0, -1.0);
  col.add(MATS.peiEdge, peiBody);

  // Lengüeta frontal de agarre (y ∈ [-122, -114.5], z = -0.95 .. -0.05)
  const tabShape = rectRedondeado(64, 8.5, 2.5);
  const tabG = extruirZ(tabShape, 0.9, 0.12, 1, 8);
  tabG.translate(0, -117.7, -0.95);
  col.add(MATS.peiEdge, tabG);

  // 4.2 Base magnética negra + cama caliente de aluminio mecanizado (z = -5.8 .. -1.0)
  const bedShape = rectRedondeado(232, 232, 5.0);
  const mag = extruirZ(bedShape, 1.3, 0.2, 1, 10);
  mag.translate(0, 0, -2.3);
  col.add(MATS.rubber, mag);

  const heaterBed = extruirZ(bedShape, 3.5, 0.5, 2, 10);
  heaterBed.translate(0, 0, -5.8);
  col.add(MATS.aluminumBrushed, heaterBed);

  // Espuma aislante inferior + refuerzo metálico (z = -9.2 .. -5.8)
  const insShape = rectRedondeado(208, 208, 6.0);
  const ins = extruirZ(insShape, 3.4, 0.5, 1, 8);
  ins.translate(0, 0, -9.2);
  col.add(MATS.darkMatte, ins);

  // 4.3 Sub-chasis en H fundido (z = -18.5 .. -9.2) y tres brazos hacia las torres Z
  // Centro y costillas estructurales
  addBox(col, MATS.shellFrame, 212, 26, 8.5, 0, -62.0, -13.5, 1.6, 2);
  addBox(col, MATS.shellFrame, 198, 22, 8.0, 0, 56.0, -13.2, 1.6, 2);
  for (const sx of [-1, 1]) {
    addBox(col, MATS.shellFrame, 20, 140, 8.2, sx * 86.0, -3.0, -13.3, 1.5, 2);
  }
  // Larguero trasero central hacia torre Z trasera
  addBox(col, MATS.shellFrame, 30, 86, 8.5, 0, 93.0, -13.5, 1.8, 2);

  // Cuatro separadores cilíndricos + muelles/tuercas de nivelación (z = -9.2 .. -5.8)
  for (const [sx, sy] of [
    [-92, -92],
    [92, -92],
    [-92, 92],
    [92, 92],
  ]) {
    const sp = cilindro(6.0, 6.5, 4.0, "z", 14);
    sp.translate(sx, sy, -7.8);
    col.add(MATS.darkMetal, sp);
  }

  // Brazos laterales en voladizo hacia las torres Z izquierda y derecha (terminan en x = ±139.0 exacto)
  for (const sx of [-1, 1]) {
    // Brazo principal en Y = -62 (hacia husillo Z)
    addBox(col, MATS.shellFrame, 40.0, 26.0, 9.5, sx * 119.0, Z_SIDE_SCREW_Y, -14.0, 1.5, 2);
    // Segundo brazo más corto hacia la varilla lisa (Y = -84)
    addBox(col, MATS.shellFrame, 33.0, 18.0, 9.2, sx * 122.5, Z_SIDE_ROD_Y, -14.0, 1.4, 2);
    // Puente longitudinal que une ambos zapatos al lado de la torre Z (max |X| = 139.0)
    addBox(col, MATS.shellTrim, 6.5, 44.0, 10.0, sx * (PLATE_ARM_X - 3.25), -73.0, -13.9, 1.0, 2);
    // Semibrida de latón (tuerca anti-holgura) junto al husillo
    addBox(col, MATS.brassNozzle, 4.0, 14.0, 6.0, sx * (PLATE_ARM_X - 2.0), Z_SIDE_SCREW_Y, -9.8, 0.8, 1);
  }

  // Brazo trasero central hacia la torre Z trasera (termina en y = +136.0 exacto)
  addBox(col, MATS.shellFrame, 62.0, 12.0, 9.5, 0, PLATE_ARM_Y_BACK - 6.0, -14.0, 1.5, 2);
  addBox(col, MATS.shellTrim, 58.0, 5.5, 10.0, 0, PLATE_ARM_Y_BACK - 2.75, -13.9, 1.0, 2);
  addBox(col, MATS.brassNozzle, 14.0, 4.0, 6.0, 0, PLATE_ARM_Y_BACK - 2.0, -9.8, 0.8, 1);

  return col.buildGroup("plate", [0, 0, F]);
}

// ============================================================================
// 5. Nodo raíz: beam (0, 0, F) — Puente CoreXY X (doble varilla acero + carros Y)
//    min.z >= 45.0, Y local ∈ [-19.0, +19.0]
// ============================================================================
function buildBeam() {
  const col = crearColector();

  // 5.1 Dos varillas lineales paralelas de acero pulido en X (apiladas verticalmente — diseño K1!)
  for (const rz of [X_ROD_Z_LOW, X_ROD_Z_HIGH]) {
    const rod = cilindro(4.0, 4.0, 304.0, "x", 18);
    rod.translate(0, X_ROD_Y, rz);
    col.add(MATS.steelPolished, rod);
  }

  // Puente estructural liviano / nervio trasero oscuro entre ambas varillas cerca de extremos
  for (const sx of [-1, 1]) {
    addBox(col, MATS.darkMatte, 18.0, 6.0, 26.0, sx * 138.0, X_ROD_Y, 64.5, 1.2, 2);
  }

  // Correas X fijas sobre el puente (corren detrás de las varillas hacia head)
  addBox(col, MATS.rubber, 294.0, 2.0, 5.5, 0, 14.5, 61.0, 0.4, 1);
  addBox(col, MATS.rubber, 294.0, 2.0, 5.5, 0, 14.5, 69.0, 0.4, 1);

  // 5.2 Carros laterales Y en X = ±155.5 (Y local ∈ [-19.0, +19.0], Z min >= 48.0!)
  for (const sx of [-1, 1]) {
    const cx = sx * Y_ROD_X; // ±155.5

    // Cuerpo fundido compacto del carro Y (x ∈ [±145.5, ±165.5], y ∈ [-18.5, +18.5], z ∈ [49.0, 80.0])
    addBox(col, MATS.shellFrame, 20.0, 37.0, 31.0, cx, 0, 64.5, 2.4, 2);

    // Manguito cilíndrico LM10UU abrazando la varilla Y (z = 63.0, r = 8.2)
    const sleeve = cilindro(8.2, 8.2, 37.6, "y", 18);
    sleeve.translate(cx, 0, Y_ROD_Z);
    col.add(MATS.darkMetal, sleeve);

    // Dos tapas de retención en los extremos del manguito Y
    for (const sy of [-1, 1]) {
      const cap = cilindro(9.0, 9.0, 2.0, "y", 16);
      cap.translate(cx, sy * 17.8, Y_ROD_Z);
      col.add(MATS.shellTrim, cap);
    }

    // Bloque interior de amarre de varillas X y guías de poleas delanteras/traseras del carro
    // (x hacia adentro hasta ±142.0, nunca sobrepasa y = ±19.0)
    addBox(col, MATS.shellPanel, 12.0, 24.0, 29.0, sx * 146.5, 4.0, 64.5, 1.8, 2);

    // Dos poleas locas de reenvío dentro del carro (alineadas con BELT_X = ±148.0)
    for (const [py, pz] of [
      [-10.5, 61.0],
      [11.5, 69.0],
    ]) {
      addPoleaConBridas(col, MATS, {
        x: sx * BELT_X,
        y: py,
        z: pz,
        axis: "z",
        radius: 4.5,
        width: 5.5,
        flangeR: 5.5,
      });
    }

    // Tornillos de sujeción en la cara superior del carro
    for (const ty of [-12, 12]) {
      addTornilloAllen(col, MATS, cx, ty, 80.0, "z", 1.8, 0.7, 1);
    }
  }

  return col.buildGroup("beam", [0, 0, F]);
}

// ============================================================================
// 6. Nodo raíz: head (0, 0, F) — Cabezal compacto tipo Creality K1
//    Punta de boquilla en (0, 0, 0). Bajo z = 4.0 solo boquilla (r <= 6 mm).
//    X ∈ [-26, +26], Y ∈ [-24, +22], Z ∈ [0, +86]
//    Frente central despejado a 35° arriba!
// ============================================================================
function buildHead() {
  const col = crearColector();

  // 6.1 Boquilla de latón tipo Volcano (z = 0.0 .. 4.5, r max bajo z=4 es 3.6 mm <= 6 mm!)
  const nozzle = revolucionZ(
    [
      [0, 0],
      [0.45, 0],
      [2.6, 2.3],
      [2.9, 3.0],
      [3.5, 3.2],
      [3.5, 4.8],
      [0, 4.8],
    ],
    18
  );
  col.add(MATS.brassNozzle, nozzle);

  // 6.2 Calcetín de silicona negro (z_min = 4.55 >= 4.0 + 0.25 con bisel incluido!)
  const sockShape = rectRedondeado(16.0, 16.0, 2.4);
  const sock = extruirZ(sockShape, 8.6, 0.4, 2, 8);
  sock.translate(0, 0, 4.65);
  col.add(MATS.rubber, sock);

  // Bloque calefactor cerámico sutil asomando en la parte alta del calcetín
  addBox(col, MATS.aluminumBrushed, 14.2, 14.2, 3.2, 0, 0, 14.2, 0.8, 1);

  // 6.3 Garganta / disipador cilíndrico con aletas mecanizadas (z = 16..34)
  const core = cilindro(3.8, 3.8, 18.0, "z", 14);
  core.translate(0, 0, 24.5);
  col.add(MATS.steelPolished, core);
  for (let i = 0; i < 6; i++) {
    const fin = cilindro(9.6, 9.6, 1.3, "z", 18);
    fin.translate(0, 0, 17.5 + i * 2.7);
    col.add(MATS.aluminumBrushed, fin);
  }

  // 6.4 Chasis interior del cabezal que abraza las dos varillas X (y = +6.0, z = 55 y 74)
  addBox(col, MATS.darkMatte, 44.0, 26.0, 46.0, 0, 6.0, 56.0, 2.5, 2);

  // Dos casquillos / rodamientos lineales LM8UU visibles en los costados para las varillas X
  for (const rz of [X_ROD_Z_LOW, X_ROD_Z_HIGH]) {
    const b = cilindro(6.8, 6.8, 48.0, "x", 18);
    b.translate(0, X_ROD_Y, rz);
    col.add(MATS.darkMetal, b);
    for (const sx of [-1, 1]) {
      const fl = cilindro(7.6, 7.6, 1.8, "x", 16);
      fl.translate(sx * 23.0, X_ROD_Y, rz);
      col.add(MATS.shellTrim, fl);
    }
  }

  // Pinza trasera para las correas GT2 X (y = +14..+21.5, dentro de HEAD_MAX_Y = 22.0)
  addBox(col, MATS.darkMetal, 34.0, 6.5, 16.0, 0, 18.0, 65.0, 1.2, 1);

  // 6.5 Conductos laterales de enfriamiento de capa (flanquean ±X dejando el frente central 35° libre!)
  for (const sx of [-1, 1]) {
    const dMain = cajaRedondeada(10.5, 18.0, 26.0, 2.0, 2);
    dMain.translate(sx * 18.5, -2.5, 25.5);
    col.add(MATS.darkMatte, dMain);

    const dNoz = cajaRedondeada(8.5, 13.0, 11.0, 1.6, 2);
    dNoz.rotateY(-sx * 0.48);
    dNoz.translate(sx * 14.2, -1.5, 12.8);
    col.add(MATS.darkMatte, dNoz);

    // Boca del difusor apuntando a la boquilla (sobre z >= 8.0)
    const tipLip = cajaRedondeada(3.0, 9.2, 4.0, 0.7, 1);
    tipLip.rotateY(-sx * 0.48);
    tipLip.translate(sx * 9.8, -1.5, 9.8);
    col.add(MATS.rubber, tipLip);
  }

  // 6.6 Carcasa frontal abombada y biselada tipo Creality K1 (despeja el rayo frontal de 35°!)
  // Centro retrasado a y = -13.8 (ápice frontal en ~-21.0) para que el aro y rotor de 7 aspas
  // sobresalgan con profundidad real nítida sin quedar ocultos dentro del domo!
  const shellMain = tapaAbombada({
    width: 50.0,
    height: 44.0,
    depth: 12.0,
    dome: 2.4,
    segsU: 32,
    segsV: 24,
  });
  shellMain.translate(0, -13.8, 49.0);
  col.add(MATS.headCover, shellMain);

  // Mejillas/laterales envolventes que unen la carcasa abombada al chasis trasero sin huecos
  for (const sx of [-1, 1]) {
    addBox(col, MATS.headCover, 8.0, 22.0, 38.0, sx * 21.0, -3.5, 48.0, 2.2, 2);
    // Ranuras de entrada de aire laterales
    for (let i = 0; i < 3; i++) {
      addBox(col, MATS.rubber, 1.6, 12.0, 3.0, sx * 25.0, -4.5, 39.0 + i * 7.5, 0.4, 1);
    }
  }

  // Mentón superior sobre el bloque calefactor (abre ventana frontal nítida sobre boquilla/calcetín)
  addBox(col, MATS.shellFrame, 30.0, 12.0, 11.0, 0, -12.5, 29.0, 2.0, 2);

  // Aro biselado frontal y turbina de 7 aspas (CLARAMENTE visible por delante del domo!)
  const fanFrame = revolucionZ(
    [
      [11.4, 0],
      [14.8, 0],
      [14.8, 2.8],
      [12.2, 4.4],
      [11.4, 4.4],
    ],
    28
  );
  fanFrame.rotateX(Math.PI / 2);
  fanFrame.translate(0, -19.2, 49.5);
  col.add(MATS.darkMetal, fanFrame);

  // Anillo interior satinado fino para enmarcar la toma de aire como producto real
  const fanTrim = revolucionZ(
    [
      [11.5, 0],
      [12.4, 0],
      [12.4, 1.1],
      [11.5, 1.1],
    ],
    28
  );
  fanTrim.rotateX(Math.PI / 2);
  fanTrim.translate(0, -22.8, 49.5);
  col.add(MATS.shellTrim, fanTrim);

  // Fondo oscuro del conducto del ventilador (adelante del domo para evitar z-fighting)
  const fanBack = cilindro(11.6, 11.6, 1.4, "y", 24);
  fanBack.translate(0, -20.8, 49.5);
  col.add(MATS.rubber, fanBack);

  addRotorVentilador(col, MATS, {
    x: 0,
    y: -22.4,
    z: 49.5,
    radius: 10.9,
    axis: "y",
    bladeCount: 7,
    hubRatio: 0.3,
    thickness: 2.0,
    bladeThick: 1.0,
    pitch: 0.48,
  });

  // Dos ranuras frontales angulares flanqueando el ventilador (firma visual agresiva K1)
  for (const sx of [-1, 1]) {
    const slot = cajaRedondeada(2.4, 3.0, 14.0, 0.6, 1);
    slot.rotateY(sx * 0.22);
    slot.translate(sx * 17.8, -19.5, 48.0);
    col.add(MATS.darkMatte, slot);
  }

  // Moldura superior metálica fina en la ceja del cabezal (sin texto ni logos)
  addBox(col, MATS.shellTrim, 28.0, 2.2, 1.8, 0, -18.2, 66.2, 0.5, 1);

  // Tornillos Allen visibles en las esquinas inferiores de la tapa frontal
  for (const sx of [-1, 1]) {
    addTornilloAllen(col, MATS, sx * 18.8, -18.8, 33.5, "y", 1.5, 0.6, -1);
  }

  // 6.7 Extrusor directo superior y palanca de bloqueo característica de la K1
  addBox(col, MATS.darkMatte, 32.0, 26.0, 12.0, 0, -1.0, 74.0, 2.0, 2);
  // Engranaje superior discreto parcialmente asomando
  const gearCap = cilindro(9.2, 9.2, 3.5, "z", 18);
  gearCap.translate(0, -1.5, 80.5);
  col.add(MATS.shellTrim, gearCap);

  // Palanca de bloqueo/desbloqueo de filamento (típica K1)
  addBox(col, MATS.darkMetal, 10.0, 5.2, 5.5, 6.5, -2.0, 82.8, 1.0, 1);
  addBox(col, MATS.redAccent, 3.2, 3.2, 2.6, 10.0, -2.0, 84.5, 0.5, 1);

  // Racor neumático superior de entrada de filamento (max Z = 86.0 mm -> 421.0 < 428.0!)
  const coupler = cilindro(4.4, 4.4, 6.0, "z", 14);
  coupler.translate(-6.5, -1.5, 82.5);
  col.add(MATS.steelPolished, coupler);
  const couplerLip = cilindro(5.2, 5.2, 1.5, "z", 14);
  couplerLip.translate(-6.5, -1.5, 85.2);
  col.add(MATS.darkMetal, couplerLip);

  return col.buildGroup("head", [0, 0, F]);
}

// ============================================================================
// 7. Ensamblaje y exportación GLB
// ============================================================================
const scene = new THREE.Scene();
scene.add(buildBase());
scene.add(buildPlate());
scene.add(buildBeam());
scene.add(buildHead());

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
console.log(`Exportado ${OUT_GLB} (${Math.round(bytes / 1024)} kB)`);
