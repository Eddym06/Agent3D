// componentes/hc-sr04/modelo.mjs
// Genera el modelo 3D procedural del sensor ultrasónico HC-SR04 en componentes/hc-sr04/modelo.glb
// Unidades: milímetros (mm). Origen en el centro de la cara trasera de la placa; cápsulas a +Z, pines a -Y.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  revolucionZ,
  cilindro,
  addPlacaPCB,
  addPista,
  addVia,
  addMarcoSerigrafia,
  addAroSerigrafia,
  addSerigrafia,
  addSoldadura,
  addTiraPinesAcodada,
  addSOIC,
  addResistorSMD,
  addCapacitorSMD,
  addTransistorSOT23,
  addCristalHC49,
  addRejillaMetalica,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(__dirname, "ficha.json"), "utf8"));
const OUT_GLB = join(__dirname, "modelo.glb");

// ============================================================================
// 1. Cotas nombradas alineadas con ficha.json
// ============================================================================
const [PCB_W, PCB_H, PCB_T] = FICHA.medidas.placa; // [45, 20, 1.6]
const Z_BACK = 0;
const Z_FRONT = PCB_T; // 1.6
const CAP_R = FICHA.medidas.capsula_diametro / 2; // 8.0
const CAP_TOP_Z = FICHA.marcas.emisor.en[2]; // 13.6
const PIN_PITCH = FICHA.medidas.paso_pines; // 2.54
const PIN_TIP_Y = FICHA.pines.VCC.en[1]; // -16.0
const PIN_Z = FICHA.pines.VCC.en[2]; // -1.27
const PIN_PAD_Y = -8.2;

const MOUNT_HOLES = [
  { x: -20.4, y: -7.9, r: 0.9, padR: 1.48 },
  { x: 20.4, y: -7.9, r: 0.9, padR: 1.48 },
  { x: -20.4, y: 7.9, r: 0.9, padR: 1.48 },
  { x: 20.4, y: 7.9, r: 0.9, padR: 1.48 },
];

const CRYSTAL_POS = { x: 0, y: 6.45, rotZ: 0 };

// ============================================================================
// 2. Cápsula ultrasónica de 40 kHz (vaso de aluminio con reborde, cavidad,
//    cono piezoeléctrico interior y rejilla metálica tejida)
// ============================================================================
function addCapsulaUltrasonica(col, mats, cx, cy) {
  const h = CAP_TOP_Z - Z_FRONT; // 12.0 mm

  // Junta fina aislante en la base de la cápsula
  const gasket = revolucionZ(
    [
      [CAP_R - 0.55, Z_FRONT],
      [CAP_R - 0.08, Z_FRONT],
      [CAP_R - 0.08, Z_FRONT + 0.36],
      [CAP_R - 0.35, Z_FRONT + 0.36],
    ],
    40
  );
  gasket.translate(cx, cy, 0);
  col.add(mats.darkPlastic, gasket);

  // Vaso de aluminio torneado con ligera forma de copa, reborde redondeado y labio interior
  const canProfile = [
    [CAP_R - 0.55, Z_FRONT + 0.3],
    [CAP_R - 0.34, Z_FRONT + 0.3],
    [CAP_R - 0.28, Z_FRONT + 0.9],
    [CAP_R - 0.2, Z_FRONT + 5.0],
    [CAP_R - 0.1, Z_FRONT + 9.2],
    [CAP_R - 0.01, Z_FRONT + 10.6],
    [CAP_R, Z_FRONT + 11.1],
    [CAP_R - 0.04, Z_FRONT + 11.55],
    [CAP_R - 0.2, Z_FRONT + 11.84],
    [CAP_R - 0.45, Z_FRONT + h], // arista superior exacta en z = 13.6
    [CAP_R - 0.92, Z_FRONT + h],
    [CAP_R - 1.15, Z_FRONT + 11.8],
    [CAP_R - 1.24, Z_FRONT + 11.35],
    [CAP_R - 1.26, Z_FRONT + 10.8],
  ];
  const can = revolucionZ(canProfile, 36);
  can.translate(cx, cy, 0);
  col.add(mats.aluminumCap, can);

  // Tapa base interior (evita que la cápsula sea hueca si se mira de lado)
  const baseCap = cilindro(CAP_R - 0.35, CAP_R - 0.35, 0.4, "z", 24);
  baseCap.translate(cx, cy, Z_FRONT + 0.5);
  col.add(mats.cavityDark, baseCap);

  // Cavidad acústica interior oscura (recorrido arriba->abajo y fuera->centro: normales hacia adentro y +Z)
  const cavPts = [
    [CAP_R - 1.28, Z_FRONT + 10.85],
    [CAP_R - 1.3, Z_FRONT + 7.75],
    [CAP_R - 2.0, Z_FRONT + 7.45],
    [0.02, Z_FRONT + 7.45],
  ];
  const cavGeo = revolucionZ(cavPts, 32);
  cavGeo.translate(cx, cy, 0);
  col.add(mats.cavityDark, cavGeo);

  // Cono piezoeléctrico resonador interior (fuera->centro: normales mirando a +Z para verse tras la rejilla)
  const conePts = [
    [6.18, Z_FRONT + 7.72], // borde exterior del cono
    [5.75, Z_FRONT + 7.86],
    [5.05, Z_FRONT + 8.15],
    [3.8, Z_FRONT + 9.05],
    [2.6, Z_FRONT + 9.88],
    [2.08, Z_FRONT + 10.16],
    [1.62, Z_FRONT + 10.3], // cúpula central del resonador
    [1.12, Z_FRONT + 10.14],
    [0.52, Z_FRONT + 9.9],
    [0.02, Z_FRONT + 9.86], // leve hoyuelo central
  ];
  const cone = revolucionZ(conePts, 32);
  cone.translate(cx, cy, 0);
  col.add(mats.piezoCone, cone);

  // Pequeño aro de aluminio central sobre el resonador (refuerza el aspecto de transductor real)
  const hubRing = revolucionZ(
    [
      [2.24, Z_FRONT + 10.02],
      [2.16, Z_FRONT + 10.16],
      [1.82, Z_FRONT + 10.22],
    ],
    24
  );
  hubRing.translate(cx, cy, 0);
  col.add(mats.aluminumCap, hubRing);

  // Rejilla metálica fina tejida en 3D (paso 0.90 mm para leer bien el cono desde ángulos 3/4)
  addRejillaMetalica(col, mats, {
    x: cx,
    y: cy,
    z: Z_FRONT + 11.12, // z = 12.72 mm, hundida 0.88 mm bajo el reborde
    radius: CAP_R - 1.24,
    pitch: 0.9,
    wireW: 0.18,
    wireH: 0.12,
    ring: true,
  });

  // Dos patas de la cápsula que cruzan la placa con sus meniscos de soldadura detrás
  for (const dy of [-5.0, 5.0]) {
    const lx = cx;
    const ly = cy + dy;

    const lead = cilindro(0.38, 0.38, Z_FRONT + 0.9, "z", 10);
    lead.translate(lx, ly, (Z_FRONT - 0.9) / 2);
    col.add(mats.solderSilver, lead);

    const pad = cilindro(1.22, 1.22, 0.045, "z", 14);
    pad.translate(lx, ly, Z_BACK - 0.02);
    col.add(mats.solderSilver, pad);

    addSoldadura(col, mats.solderSilver, {
      x: lx,
      y: ly,
      z: Z_BACK,
      rBase: 1.12,
      rTop: 0.42,
      height: 1.05,
      face: "bot",
      segs: 14,
    });
  }
}

// ============================================================================
// 3. Construcción completa de la placa y componentes
// ============================================================================
const mats = crearMaterialesElectronica({ pcbColor: 0x125ca6, traceColor: 0x1f79cc });
const col = crearColector();

// Placa FR-4 con máscara azul y 4 taladros de esquina metalizados
addPlacaPCB(col, mats, {
  width: PCB_W,
  height: PCB_H,
  thick: PCB_T,
  zBack: Z_BACK,
  cornerR: 1.2,
  holes: MOUNT_HOLES,
});

// Dos cápsulas ultrasónicas (emisor en -X, receptor en +X)
for (const [cx, cy] of FICHA.medidas.capsulas_en) {
  addCapsulaUltrasonica(col, mats, cx, cy);
}

// Cristal de cuarzo HC-49 de pie entre las cápsulas
addCristalHC49(col, mats, {
  x: CRYSTAL_POS.x,
  y: CRYSTAL_POS.y,
  z: Z_FRONT,
  zBack: Z_BACK,
  rotZ: CRYSTAL_POS.rotZ,
  length: 10.2,
  width: 4.0,
  height: 3.6,
  leadPitch: 4.88,
  backSolder: true,
});

// Tira de 4 pines acodados (VCC, TRIG, ECHO, GND)
addTiraPinesAcodada(col, mats, {
  count: 4,
  pitch: PIN_PITCH,
  x: 0,
  padY: PIN_PAD_Y,
  zBoardBack: Z_BACK,
  zBoardFront: Z_FRONT,
  pinCenterZ: PIN_Z,
  pinTipY: PIN_TIP_Y,
  housingBackY: -10.55,
  housingDepth: 2.54,
  housingH: 2.54,
  pinW: 0.64,
  solderFront: true,
});

// ---- Serigrafía funcional frontal (+Z) ----
addMarcoSerigrafia(col, mats.silkWhite, {
  x: 0,
  y: 0,
  w: PCB_W - 0.9,
  h: PCB_H - 0.9,
  z: Z_FRONT,
  r: 0.9,
  stroke: 0.14,
  face: "top",
});

// Aros finos alrededor de las cápsulas
for (const [cx, cy] of FICHA.medidas.capsulas_en) {
  addAroSerigrafia(col, mats.silkWhite, {
    x: cx,
    y: cy,
    r: CAP_R + 0.36,
    z: Z_FRONT,
    stroke: 0.13,
    face: "top",
  });
}

// T (emisor en -X) y R (receptor en +X), visibles sin obstrucción desde delante
addSerigrafia(col, mats.silkWhite, "T", {
  x: -6.7,
  y: -8.35,
  z: Z_FRONT,
  height: 1.55,
  stroke: 0.2,
  face: "top",
});
addSerigrafia(col, mats.silkWhite, "R", {
  x: 6.7,
  y: -8.35,
  z: Z_FRONT,
  height: 1.55,
  stroke: 0.2,
  face: "top",
});

// Etiquetas verticales VCC, TRIG, ECHO, GND alineadas con cada pin
const pinLabels = [
  ["VCC", FICHA.pines.VCC.en[0]],
  ["TRIG", FICHA.pines.TRIG.en[0]],
  ["ECHO", FICHA.pines.ECHO.en[0]],
  ["GND", FICHA.pines.GND.en[0]],
];
for (const [txt, px] of pinLabels) {
  addSerigrafia(col, mats.silkWhite, txt, {
    x: px,
    y: -4.15,
    z: Z_FRONT,
    height: 1.12,
    stroke: 0.14,
    rotZ: Math.PI / 2,
    align: "center",
    face: "top",
    spacing: 0.24,
  });
}

// Pequeña línea de serigrafía frente al cristal
addMarcoSerigrafia(col, mats.silkWhite, {
  x: CRYSTAL_POS.x,
  y: CRYSTAL_POS.y,
  w: 11.4,
  h: 5.1,
  z: Z_FRONT,
  r: 2.3,
  stroke: 0.12,
  face: "top",
});

// Pistas frontales sutiles desde los pines hacia el centro y cápsulas
addPista(col, mats.pcbTrace, [[-3.81, -8.2], [-3.81, -6.5], [-4.8, -5.5]], { z: Z_FRONT, width: 0.34, face: "top" });
addPista(col, mats.pcbTrace, [[3.81, -8.2], [3.81, -6.5], [4.8, -5.5]], { z: Z_FRONT, width: 0.34, face: "top" });
addPista(col, mats.pcbTrace, [[-1.27, -8.2], [-1.27, -6.9]], { z: Z_FRONT, width: 0.28, face: "top" });
addPista(col, mats.pcbTrace, [[1.27, -8.2], [1.27, -6.9]], { z: Z_FRONT, width: 0.28, face: "top" });

// ---- Cara trasera (-Z): 3 circuitos integrados SOIC, SMD, transistor, pistas y vías ----
addMarcoSerigrafia(col, mats.silkWhite, {
  x: 0,
  y: 0,
  w: PCB_W - 1.1,
  h: PCB_H - 1.1,
  z: Z_BACK,
  r: 0.85,
  stroke: 0.13,
  face: "bot",
});

// Etiquetas en la cara trasera junto a los pines (espejo automático para leerse derecha desde atrás)
for (const [txt, px] of pinLabels) {
  addSerigrafia(col, mats.silkWhite, txt, {
    x: px,
    y: -5.45,
    z: Z_BACK,
    height: 0.92,
    stroke: 0.12,
    rotZ: -Math.PI / 2,
    align: "center",
    face: "bot",
    spacing: 0.22,
  });
}

// 3 circuitos integrados SOIC alineados en el centro (sin chocar con los pines de las cápsulas en y = ±5)
// Izquierda (lado emisor): driver/elevador SOIC-16
addSOIC(col, mats, { pins: 16, x: -13.0, y: 0.0, z: Z_BACK, face: "bot", rotZ: 0 });
// Centro: microcontrolador/lógica SOIC-8
addSOIC(col, mats, { pins: 8, x: 0.0, y: 0.0, z: Z_BACK, face: "bot", rotZ: 0 });
// Derecha (lado receptor): amplificador operacional cuádruple SOIC-14
addSOIC(col, mats, { pins: 14, x: 13.0, y: 0.0, z: Z_BACK, face: "bot", rotZ: 0 });

// Transistor SOT-23 (etapa de control/disparo)
addTransistorSOT23(col, mats, { x: -6.4, y: 6.2, z: Z_BACK, face: "bot", rotZ: 0 });

// Referencias funcionales discretas en serigrafía trasera (sin marcas ni logotipos)
addSerigrafia(col, mats.silkWhite, "U1", { x: -16.5, y: -3.85, z: Z_BACK, height: 0.85, stroke: 0.12, face: "bot" });
addSerigrafia(col, mats.silkWhite, "U2", { x: 0.0, y: 5.45, z: Z_BACK, height: 0.85, stroke: 0.12, face: "bot" });
addSerigrafia(col, mats.silkWhite, "U3", { x: 16.5, y: -3.85, z: Z_BACK, height: 0.85, stroke: 0.12, face: "bot" });
addSerigrafia(col, mats.silkWhite, "Q1", { x: -6.4, y: 4.0, z: Z_BACK, height: 0.78, stroke: 0.11, face: "bot" });

// Resistencias SMD (0805 y 0603) en posiciones reales y despejadas
const RESISTORES = [
  { x: -6.2, y: 1.8, rotZ: Math.PI / 2, size: "0603" },
  { x: -6.2, y: -1.8, rotZ: Math.PI / 2, size: "0603" },
  { x: 6.2, y: 2.0, rotZ: Math.PI / 2, size: "0603" },
  { x: 6.2, y: -1.8, rotZ: Math.PI / 2, size: "0603" },
  { x: 9.2, y: 6.4, rotZ: 0, size: "0805" },
  { x: 13.0, y: 7.4, rotZ: 0, size: "0805" },
  { x: 16.5, y: 6.0, rotZ: Math.PI / 2, size: "0603" },
  { x: 10.0, y: -6.6, rotZ: 0, size: "0805" },
  { x: 16.8, y: -6.6, rotZ: Math.PI / 2, size: "0805" },
  { x: -9.8, y: -6.8, rotZ: 0, size: "0805" },
  { x: -16.8, y: -6.6, rotZ: Math.PI / 2, size: "0603" },
  { x: -16.8, y: 6.2, rotZ: Math.PI / 2, size: "0603" },
];
for (const r of RESISTORES) {
  addResistorSMD(col, mats, { ...r, z: Z_BACK, face: "bot" });
}

// Condensadores cerámicos MLCC SMD (bomba de carga, desacoplo y filtros)
const CAPACITORES = [
  { x: -19.8, y: -2.0, rotZ: Math.PI / 2, size: "0805" },
  { x: -19.8, y: 2.0, rotZ: Math.PI / 2, size: "0805" },
  { x: -9.4, y: 6.6, rotZ: 0, size: "0805" },
  { x: -13.0, y: 7.6, rotZ: 0, size: "0805" },
  { x: -6.3, y: -5.4, rotZ: 0, size: "0805" },
  { x: 6.3, y: -5.6, rotZ: 0, size: "0805" },
  { x: 6.2, y: 6.4, rotZ: 0, size: "0805" },
  { x: 19.8, y: -1.6, rotZ: Math.PI / 2, size: "0805" },
  { x: 19.8, y: 2.0, rotZ: Math.PI / 2, size: "0805" },
];
for (const c of CAPACITORES) {
  addCapacitorSMD(col, mats, { ...c, z: Z_BACK, face: "bot" });
}

// Pistas de cobre con codos a 45° bajo la máscara trasera
const PISTAS_BACK = [
  [[-3.81, -8.2], [-3.81, -4.6], [-2.54, -3.33], [-1.9, -2.6]],
  [[-1.27, -8.2], [-1.27, -4.0], [-0.635, -3.2]],
  [[1.27, -8.2], [1.27, -4.0], [0.635, -3.2]],
  [[3.81, -8.2], [3.81, -5.0], [6.3, -5.6], [10.0, -6.6]],
  [[-1.9, 2.7], [-2.44, 4.2], [-2.44, 6.45]],
  [[1.9, 2.7], [2.44, 4.2], [2.44, 6.45]],
  [[-8.5, 1.8], [-6.2, 1.8], [-4.1, 1.8], [-2.4, 0.8]],
  [[-8.5, -1.8], [-6.2, -1.8], [-4.4, -1.8], [-2.4, -0.8]],
  [[2.4, 0.8], [4.4, 2.0], [6.2, 2.0], [8.5, 2.0]],
  [[2.4, -0.8], [4.5, -1.8], [6.2, -1.8], [8.5, -1.8]],
  [[-13.0, 2.9], [-13.0, 5.0]],
  [[-13.0, -2.9], [-13.0, -5.0]],
  [[13.0, 2.9], [13.0, 5.0]],
  [[13.0, -2.9], [13.0, -5.0]],
  [[-17.8, -1.8], [-19.8, -2.0]],
  [[-17.8, 1.8], [-19.8, 2.0]],
  [[17.8, -1.6], [19.8, -1.6]],
  [[17.8, 1.8], [19.8, 2.0]],
  [[9.2, 6.4], [11.2, 6.4], [13.0, 7.4]],
  [[-9.4, 6.6], [-6.4, 6.2]],
  [[-9.8, -6.8], [-6.3, -5.4], [-3.81, -6.8]],
];
for (const pts of PISTAS_BACK) {
  addPista(col, mats.pcbTrace, pts, { z: Z_BACK, width: 0.3, face: "bot" });
}

// Vías metalizadas repartidas en el trazado
const VIAS = [
  [-5.1, -6.8],
  [-4.4, 4.2],
  [4.4, 4.2],
  [5.2, -7.2],
  [-7.6, -4.4],
  [7.6, 4.2],
  [-15.4, 6.2],
  [15.4, 6.2],
  [-15.2, -6.8],
  [15.0, -6.8],
  [0.0, 3.6],
  [-18.8, 5.2],
  [18.8, 5.2],
];
for (const [vx, vy] of VIAS) {
  addVia(col, mats, { x: vx, y: vy, zBack: Z_BACK, zFront: Z_FRONT, rOuter: 0.34, rHole: 0.15 });
}

// ============================================================================
// 4. Escena, nodos vacíos de contrato (pines y marcas) y exportación GLB
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

for (const [name, p] of Object.entries(FICHA.pines)) {
  const empty = new THREE.Object3D();
  empty.name = "pin_" + name;
  empty.position.set(...p.en);
  scene.add(empty);
}
for (const [name, m] of Object.entries(FICHA.marcas)) {
  const empty = new THREE.Object3D();
  empty.name = name;
  empty.position.set(...m.en);
  scene.add(empty);
}

const bytes = await exportarGLB(scene, OUT_GLB);
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);
