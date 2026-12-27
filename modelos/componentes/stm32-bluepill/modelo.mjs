// STM32 Blue Pill (53,0 × 22,8 × 1,6 mm): micro-USB de chapa con boca hueca y contactos, STM32F103 en LQFP48 con patas en ala de gaviota,
// cara inferior con regulador 3,3 V SOT-23-5, condensadores, pistas, vías y serigrafía, puentes BOOT huecos, pulsador, cristales, SWD acodado y 2×20 pines hacia -Z.
// Unidades: mm. Origen: centro de la placa, cara inferior z = 0, +Z arriba, USB hacia -X.
// Se dibuja en local con el USB hacia -Y y se gira -90° en Z al final para que mire a -X.
import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  addCapacitorSMD,
  addLedSMD,
  addMarcoSerigrafia,
  addPista,
  addPlacaPCB,
  addPulsadorSMD,
  addResistorSMD,
  addSerigrafia,
  addSoldadura,
  addSOT,
  addTiraPinesColumna,
  addVia,
  cajaRedondeada,
  cilindro,
  crearColector,
  crearMaterialesElectronica,
  exportarGLB,
  rectRedondeado,
  revolucionZ,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(dir, "ficha.json"), "utf8"));
const [L, W, T] = FICHA.medidas.placa; // 53.0, 22.8, 1.6

const baseMats = crearMaterialesElectronica({ pcbColor: 0x1a4b96, traceColor: 0x2b67c4 });
const mats = {
  pcbMask: baseMats.pcbMask,
  pcbTrace: baseMats.pcbTrace,
  pcbEdge: baseMats.pcbEdge,
  silkWhite: baseMats.silkWhite,
  aluminumCap: baseMats.aluminumCap,
  cavityDark: baseMats.cavityDark,
  solderSilver: baseMats.solderSilver,
  icBlack: baseMats.icBlack,
  darkPlastic: baseMats.darkPlastic,
  smdCapTan: baseMats.smdCapTan,
  gold: new THREE.MeshStandardMaterial({ name: "gold", color: 0xc99c3e, roughness: 0.25, metalness: 0.9 }),
  yellow: new THREE.MeshStandardMaterial({ name: "yellow", color: 0xe5b824, roughness: 0.48, metalness: 0.03 }),
  chipText: new THREE.MeshStandardMaterial({ name: "chipText", color: 0xa0a6ad, roughness: 0.55, metalness: 0.08 }),
  led_on: new THREE.MeshStandardMaterial({ name: "led_on", color: 0xd93838, emissive: 0x2b0505, roughness: 0.22, metalness: 0.06 }),
  led_l: new THREE.MeshStandardMaterial({ name: "led_l", color: 0x45b858, emissive: 0x06230a, roughness: 0.22, metalness: 0.06 }),
};

const body = crearColector();
const col = { add: (mat, g) => body.add(mat, g.rotateZ(-Math.PI / 2)) };

const box = (target, mat, dx, dy, dz, x, y, z, r = 0, giro = 0) => {
  const g = r ? cajaRedondeada(dx, dy, dz, r, 1) : new THREE.BoxGeometry(dx, dy, dz);
  if (giro) g.rotateZ(giro);
  g.translate(x, y, z + dz / 2);
  target.add(mat, g);
};

const text = (s, x, y, height, { rotZ = 0, mat = mats.silkWhite, z = T, face = "top", spacing = 0.2, stroke = height * 0.135, align = "center" } = {}) =>
  addSerigrafia(col, mat, s, { x, y, z, height, stroke, rotZ, face, spacing, align });

// ============================================================================
// 1. PCB sándwich FR-4 + máscara azul (53,0 × 22,8 × 1,6 mm)
// ============================================================================
addPlacaPCB(col, mats, { width: W, height: L, thick: T, cornerR: 0.75 });

// ============================================================================
// 2. Tiras de 2×20 pines hacia -Z y serigrafía nítida sin colisiones
// ============================================================================
const rightNames = ["B12", "B13", "B14", "B15", "A8", "A9", "A10", "A11", "A12", "A15", "B3", "B4", "B5", "B6", "B7", "B8", "B9", "5V", "G", "3.3"];
const leftNames = ["G", "G", "3.3", "R", "B11", "B10", "B1", "B0", "A7", "A6", "A5", "A4", "A3", "A2", "A1", "A0", "C15", "C14", "C13", "VB"];

for (const [names, x] of [[rightNames, 7.62], [leftNames, -7.62]]) {
  addTiraPinesColumna(col, mats, { count: 20, x, yTop: 24.13, pinLen: 8.5, solderSegs: 6 });
  names.forEach((n, i) => {
    const py = -24.13 + 2.54 * i;
    const isLong = n.length >= 3;
    const h = isLong ? 0.68 : 0.76;
    const sp = isLong ? 0.13 : 0.2;
    const st = isLong ? 0.1 : 0.11;
    // Cara superior (fuera de los pads, margen limpio hacia el canto de la placa)
    text(n, x + Math.sign(x) * 2.52, py, h, { rotZ: Math.PI / 2, spacing: sp, stroke: st });
    // Cara inferior (solo etiquetas de pines clave? No, todas más compactas: altura 0.62)
    text(n, x - Math.sign(x) * 2.25, py, h * 0.92, { rotZ: Math.PI / 2, face: "bot", z: 0, spacing: sp, stroke: st });
  });
}

// Marco sutil de serigrafía en la zona central inferior
addMarcoSerigrafia(col, mats.silkWhite, { x: 0, y: 1.5, w: 9.6, h: 11.2, z: 0, r: 0.6, stroke: 0.1, face: "bot" });
text("STM32F103C8", 0, 5.2, 0.72, { rotZ: Math.PI / 2, face: "bot", z: 0, spacing: 0.16, stroke: 0.1 });
text("REV 2", 0, -21.2, 0.66, { face: "bot", z: 0, spacing: 0.18, stroke: 0.095 });

// ============================================================================
// 3. Conector Micro-USB Type-B SMD protagonista (boca trapezoidal hueca)
//    Medidas típicas USB-IF / Hirose / GCT: ancho exterior ~7,5 mm, alto ~2,5 mm,
//    profundidad ~5,0 mm, chapa t = 0,24 mm, paso contactos = 0,65 mm.
//    Asoma ~0,95 mm fuera del canto -Y (borde placa en y = -26,5).
// ============================================================================
function addHeroMicroUSB({ x = 0, y = -L / 2 - 0.95, z = T } = {}) {
  const w = 7.6;          // ancho exterior de la carcasa
  const h = 2.56;         // alto exterior de la carcasa
  const d = 5.05;         // profundidad hacia +Y
  const t = 0.24;         // grosor real de chapa estampada
  const z0 = 0.08;        // asiento ligero sobre los pads

  // Puntos en plano XZ (u = X, v = Z) para un trapecio con esquinas redondeadas
  const makeTrapPoints = (halfTop, halfBot, zBot, zSplit, zTop, rTop, rBot) => {
    const p = new THREE.Shape();
    const sAng = Math.atan2(halfTop - halfBot, zSplit - zBot);
    const c = (u, v) => [u, v];
    // Empezamos en el lado inferior recto
    p.moveTo(-halfBot + rBot, zBot);
    p.lineTo(halfBot - rBot, zBot);
    // Esquina inferior derecha
    p.quadraticCurveTo(halfBot, zBot, halfBot + rBot * Math.sin(sAng) * 0.6, zBot + rBot * 0.75);
    // Lateral inclinado derecho
    p.lineTo(halfTop - rTop * 0.15, zSplit - rTop * 0.35);
    p.quadraticCurveTo(halfTop, zSplit, halfTop, zSplit + rTop * 0.8);
    // Lateral vertical derecho
    p.lineTo(halfTop, zTop - rTop);
    p.quadraticCurveTo(halfTop, zTop, halfTop - rTop, zTop);
    // Tapa superior
    p.lineTo(-halfTop + rTop, zTop);
    p.quadraticCurveTo(-halfTop, zTop, -halfTop, zTop - rTop);
    // Lateral vertical izquierdo
    p.lineTo(-halfTop, zSplit + rTop * 0.8);
    p.quadraticCurveTo(-halfTop, zSplit, -halfTop + rTop * 0.15, zSplit - rTop * 0.35);
    // Lateral inclinado izquierdo
    p.lineTo(-halfBot - rBot * Math.sin(sAng) * 0.6, zBot + rBot * 0.75);
    p.quadraticCurveTo(-halfBot, zBot, -halfBot + rBot, zBot);
    p.closePath();
    void c;
    return p;
  };

  const makeShellRing = (margin, lipExtra, depth, bevel = false) => {
    const out = makeTrapPoints(
      w / 2 - margin + lipExtra,
      w / 2 - 1.15 - margin * 0.65 + lipExtra * 0.75,
      z0 + margin - lipExtra * 0.4,
      z0 + 1.08,
      z0 + h - margin + lipExtra * 0.75,
      0.34,
      0.32
    );
    const inn = makeTrapPoints(
      w / 2 - margin - t,
      w / 2 - 1.15 - margin * 0.65 - t * 0.7,
      z0 + margin + t,
      z0 + 1.08 + t * 0.15,
      z0 + h - margin - t,
      0.22,
      0.22
    );
    const hole = new THREE.Path(inn.getPoints(4).reverse());
    out.holes.push(hole);
    const g = new THREE.ExtrudeGeometry(out, {
      depth,
      bevelEnabled: bevel,
      bevelThickness: bevel ? 0.08 : 0,
      bevelSize: bevel ? 0.06 : 0,
      bevelSegments: 1,
      curveSegments: 2,
    });
    g.rotateX(Math.PI / 2); // extrusión original +Z pasa a -Y
    return g;
  };

  // Crea una sección transversal de chapa trapezoidal hueca con ranuras superiores reales
  // Contorno interior alineado exactamente con zSplit = z0 + 1.08 para no crear escalones internos
  const makeSlottedShellBand = (depth) => {
    const bandGroup = [];
    const wallLow = new THREE.Shape();
    const xL = -1.48 - 0.56;
    const xR = 1.48 + 0.56;
    const zSp = z0 + 1.08;
    const zSpIn = z0 + 1.08 + t * 0.15;
    // Contorno exterior (sentido antihorario desde la ranura izquierda)
    wallLow.moveTo(xL, z0 + h);
    wallLow.lineTo(-w / 2 + 0.34, z0 + h);
    wallLow.quadraticCurveTo(-w / 2, z0 + h, -w / 2, z0 + h - 0.34);
    wallLow.lineTo(-w / 2, zSp);
    wallLow.lineTo(-w / 2 + 1.15, z0);
    wallLow.lineTo(w / 2 - 1.15, z0);
    wallLow.lineTo(w / 2, zSp);
    wallLow.lineTo(w / 2, z0 + h - 0.34);
    wallLow.quadraticCurveTo(w / 2, z0 + h, w / 2 - 0.34, z0 + h);
    wallLow.lineTo(xR, z0 + h);
    // Vuelta por el interior (alineado con makeTrapPoints interior)
    wallLow.lineTo(xR, z0 + h - t);
    wallLow.lineTo(w / 2 - t - 0.18, z0 + h - t);
    wallLow.lineTo(w / 2 - t, z0 + h - t - 0.18);
    wallLow.lineTo(w / 2 - t, zSpIn);
    wallLow.lineTo(w / 2 - 1.15 - t * 0.7, z0 + t);
    wallLow.lineTo(-w / 2 + 1.15 + t * 0.7, z0 + t);
    wallLow.lineTo(-w / 2 + t, zSpIn);
    wallLow.lineTo(-w / 2 + t, z0 + h - t - 0.18);
    wallLow.lineTo(-w / 2 + t + 0.18, z0 + h - t);
    wallLow.lineTo(xL, z0 + h - t);
    wallLow.closePath();
    const uG = new THREE.ExtrudeGeometry(wallLow, { depth, bevelEnabled: false, curveSegments: 3 });
    uG.rotateX(Math.PI / 2);
    bandGroup.push(uG);
    // Puente metálico central entre las dos ranuras superiores
    const midBridge = new THREE.BoxGeometry(1.84, depth, t);
    midBridge.translate(0, -depth / 2, z0 + h - t / 2);
    bandGroup.push(midBridge);
    return bandGroup;
  };

  const put = (mat, g) => {
    g.translate(x, y, z);
    col.add(mat, g);
  };

  // A. Labio delantero ensanchado (borde abocardado de chapa real)
  const lip = makeShellRing(0, 0.28, 0.28, true);
  lip.translate(0, 0.32, 0);
  put(mats.aluminumCap, lip);

  // B. Cuerpo principal hueco en 3 bandas para abrir RANURAS SUPERIORES REALES en la chapa
  const frontBand = makeShellRing(0, 0, 1.0, false);
  frontBand.translate(0, 1.32, 0);
  put(mats.aluminumCap, frontBand);

  const slotBandDepth = 0.76;
  for (const part of makeSlottedShellBand(slotBandDepth)) {
    part.translate(0, 1.32 + slotBandDepth, 0);
    put(mats.aluminumCap, part);
  }

  const rearBand = makeShellRing(0, 0, d - 2.08, false);
  rearBand.translate(0, d, 0);
  put(mats.aluminumCap, rearBand);

  // C. Pestañas de retención metálicas dentro de las ranuras y muescas laterales suaves
  for (const sx of [-1, 1]) {
    const slotX = sx * 1.48;
    const clip = new THREE.BoxGeometry(0.9, 0.22, 0.14);
    clip.translate(slotX, 1.92, z0 + h - t - 0.08);
    put(mats.aluminumCap, clip);
    // Muesca/pestaña lateral de presión en la parte media-trasera
    const dimple = new THREE.BoxGeometry(0.14, 0.8, 0.4);
    dimple.translate(sx * (w / 2 - t + 0.03), 3.15, z0 + h * 0.62);
    put(mats.cavityDark, dimple);
  }

  // D. Sutil junta de chapa doblada en la cara superior (enrasada, sin sobresalir)
  const seam = new THREE.PlaneGeometry(0.08, d - 2.25);
  seam.translate(0, 2.08 + (d - 2.25) / 2, z0 + h + 0.008);
  put(mats.cavityDark, seam);
  const dove = new THREE.PlaneGeometry(0.56, 0.16);
  dove.translate(0, 3.15, z0 + h + 0.008);
  put(mats.cavityDark, dove);

  // E. Pared trasera metálica (chapado doblado) y fondo aislante negro profundo
  const rearWall = makeTrapPoints(w / 2 - 0.12, w / 2 - 1.2, z0 + 0.1, z0 + 1.08, z0 + h - 0.12, 0.22, 0.22);
  const rearG = new THREE.ExtrudeGeometry(rearWall, { depth: 0.2, bevelEnabled: false, curveSegments: 6 });
  rearG.rotateX(Math.PI / 2);
  rearG.translate(0, d + 0.02, 0);
  put(mats.aluminumCap, rearG);

  const cavityBack = new THREE.BoxGeometry(w - 0.72, 0.35, h - 0.68);
  cavityBack.translate(0, d - 0.85, z0 + h / 2);
  put(mats.cavityDark, cavityBack);

  // F. Lengüeta interior negra aislante con punta biselada
  const tW = 3.55;
  const tD = 3.35;
  const tH = 0.56;
  const tZ = z0 + 1.56;
  const tongue = cajaRedondeada(tW, tD, tH, 0.08, 1);
  tongue.translate(0, 0.9 + tD / 2, tZ);
  put(mats.darkPlastic, tongue);
  // Pequeñas nervaduras laterales de la lengüeta
  for (const sx of [-1, 1]) {
    const rib = new THREE.BoxGeometry(0.28, 0.5, 0.28);
    rib.translate(sx * (tW / 2 - 0.08), d - 1.1, tZ - 0.18);
    put(mats.darkPlastic, rib);
  }

  // G. 5 contactos dorados bajo la lengüeta (paso 0,65 mm) + 5 patas SMT traseras
  for (let i = -2; i <= 2; i++) {
    const px = i * 0.65;
    // Lámina horizontal dorada visible desde el frente de la boca
    const blade = new THREE.BoxGeometry(0.32, 3.05, 0.09);
    blade.translate(px, 2.52, tZ - tH / 2 - 0.045);
    put(mats.gold, blade);
    // Cresta curva de contacto que sobresale ligeramente hacia abajo
    const bump = new THREE.BoxGeometry(0.3, 0.65, 0.12);
    bump.translate(px, 1.48, tZ - tH / 2 - 0.09);
    put(mats.gold, bump);

    // Pad SMD trasero en la PCB (estaño brillante)
    const pad = new THREE.PlaneGeometry(0.38, 1.38);
    pad.translate(px, d + 0.58, 0.022);
    put(mats.solderSilver, pad);
    // Patilla trasera que sale por debajo de la pared hacia el pad
    const tail = new THREE.BoxGeometry(0.28, 1.18, 0.15);
    tail.translate(px, d + 0.55, 0.11);
    put(mats.solderSilver, tail);
    // Menisco pequeño de soldadura al final de la pata
    const fillet = new THREE.BoxGeometry(0.34, 0.28, 0.24);
    fillet.translate(px, d + 1.1, 0.14);
    put(mats.solderSilver, fillet);
  }

  // H. 4 patillas/orejas laterales de anclaje SMD con sus pads y soldaduras
  for (const sx of [-1, 1]) {
    for (const [py, tabD] of [[1.48, 1.25], [4.1, 1.38]]) {
      // Pad grande en la PCB
      const pad = new THREE.PlaneGeometry(1.55, tabD + 0.55);
      pad.translate(sx * (w / 2 + 0.35), py, 0.022);
      put(mats.solderSilver, pad);
      // Patilla doblada desde el lateral de la carcasa
      const legV = new THREE.BoxGeometry(0.24, tabD, 0.92);
      legV.translate(sx * (w / 2 + 0.02), py, z0 + 0.44);
      put(mats.aluminumCap, legV);
      const legH = new THREE.BoxGeometry(0.95, tabD, 0.2);
      legH.translate(sx * (w / 2 + 0.45), py, 0.11);
      put(mats.solderSilver, legH);
      // Filete de estaño en cuña triangular suave pegado a la patilla
      const filShape = new THREE.Shape();
      filShape.moveTo(0, 0);
      filShape.lineTo(0.75, 0);
      filShape.quadraticCurveTo(0.25, 0.18, 0, 0.62);
      filShape.closePath();
      const fil = new THREE.ExtrudeGeometry(filShape, { depth: tabD * 0.94, bevelEnabled: false, curveSegments: 4 });
      fil.translate(0, 0, -tabD * 0.47);
      fil.rotateX(Math.PI / 2);
      if (sx < 0) fil.rotateZ(Math.PI);
      fil.translate(sx * (w / 2 + 0.14), py, 0.1);
      put(mats.solderSilver, fil);
    }
  }
}

addHeroMicroUSB({ x: 0, y: -L / 2 - 0.95, z: T });

// ============================================================================
// 4. STM32F103C8T6 en LQFP48 (7×7×1,40 mm, standoff 0,10 mm, span 9,0 mm, paso 0,50 mm)
//    Girado 45° como en la Blue Pill real, con 48 patas en ala de gaviota.
// ============================================================================
const cy = 1.0;
const rot = Math.PI / 4;
const atChip = (u, v) => [u * Math.cos(rot) - v * Math.sin(rot), cy + u * Math.sin(rot) + v * Math.cos(rot)];

// Cuerpo epoxi: standoff A1 = 0,10 mm, espesor cuerpo A2 = 1,40 mm -> z de T+0,10 a T+1,50
box(col, mats.icBlack, 7.0, 7.0, 1.4, 0, cy, T + 0.1, 0.14, rot);

// Punto hundido de pin 1 + marca blanca en PCB
{
  const [dx, dy] = atChip(-2.55, 2.55);
  const dimple = cilindro(0.38, 0.38, 0.06, "z", 14);
  dimple.translate(dx, dy, T + 1.505);
  col.add(mats.cavityDark, dimple);

  const [sx, sy] = atChip(-4.2, 4.2);
  const dot = new THREE.CircleGeometry(0.32, 12);
  dot.translate(sx, sy, T + 0.036);
  col.add(mats.silkWhite, dot);
}

// 48 patas en ala de gaviota continuas (cinta indexada ligera: mismos detalles, mucho menos peso)
const leadW = 0.22;
const leadT = 0.145;
const zShoulder = T + 0.68; // salida horizontal desde la mitad del cuerpo
const zFoot = T + 0.085;    // base de la pata apoyada en el pad

const makeGullWing = () => {
  const hw = leadW / 2;
  const ht = leadT / 2;
  const pts = [
    [3.4, zShoulder + ht], [3.66, zShoulder + ht], [4.02, zFoot + ht], [4.5, zFoot + ht],
    [4.5, zFoot - ht],     [3.96, zFoot - ht],     [3.6, zShoulder - ht], [3.4, zShoulder - ht],
  ];
  const pos = [];
  const idx = [];
  const pushQuad = (a, b, c, d) => {
    const o = pos.length / 3;
    pos.push(...a, ...b, ...c, ...d);
    idx.push(o, o + 1, o + 2, o, o + 2, o + 3);
  };
  // Caras superior e inferior (3 tramos cada una) + punta frontal
  for (let k = 0; k < 3; k++) {
    const [r0, z0] = pts[k], [r1, z1] = pts[k + 1];
    pushQuad([-hw, r0, z0], [hw, r0, z0], [hw, r1, z1], [-hw, r1, z1]); // arriba
  }
  for (let k = 4; k < 7; k++) {
    const [r0, z0] = pts[k], [r1, z1] = pts[k + 1];
    pushQuad([-hw, r0, z0], [hw, r0, z0], [hw, r1, z1], [-hw, r1, z1]); // abajo
  }
  pushQuad([-hw, pts[3][0], pts[3][1]], [hw, pts[3][0], pts[3][1]], [hw, pts[4][0], pts[4][1]], [-hw, pts[4][0], pts[4][1]]); // punta
  // Laterales (izq/der) para 3 tramos
  for (const s of [-1, 1]) {
    const xS = s * hw;
    const links = [[0, 1, 6, 7], [1, 2, 5, 6], [2, 3, 4, 5]];
    for (const [i0, i1, i2, i3] of links) {
      const a = [xS, pts[i0][0], pts[i0][1]], b = [xS, pts[i1][0], pts[i1][1]];
      const c = [xS, pts[i2][0], pts[i2][1]], d = [xS, pts[i3][0], pts[i3][1]];
      if (s > 0) pushQuad(a, b, c, d);
      else pushQuad(a, d, c, b);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
};
const gwBase = makeGullWing();

for (let side = 0; side < 4; side++) {
  const a = (side * Math.PI) / 2;
  const legAngle = rot + a;
  for (let i = 0; i < 12; i++) {
    const u = (i - 5.5) * 0.5;
    // Pad SMD largo en la PCB
    const pad = new THREE.PlaneGeometry(leadW + 0.1, 1.28);
    pad.translate(u, 4.18, T + 0.022);
    pad.rotateZ(legAngle);
    pad.translate(0, cy, 0);
    col.add(mats.solderSilver, pad);

    // Pata continua en ala de gaviota
    const leg = gwBase.clone();
    leg.translate(u, 0, 0);
    leg.rotateZ(legAngle);
    leg.translate(0, cy, 0);
    col.add(mats.solderSilver, leg);
  }
}
gwBase.dispose();

// Serigrafía láser del chip (referencia del integrado permitida)
{
  const [x1, y1] = atChip(0, 0.72);
  const [x2, y2] = atChip(0, -0.78);
  text("STM32F103", x1, y1, 0.76, { rotZ: rot, mat: mats.chipText, z: T + 1.49, spacing: 0.18, stroke: 0.1 });
  text("C8T6", x2, y2, 0.76, { rotZ: rot, mat: mats.chipText, z: T + 1.49, spacing: 0.22, stroke: 0.1 });
}

// ============================================================================
// 5. Cristales: 8 MHz HC-49S (optimizado, faldón + junta + patas) + 32,768 kHz cilíndrico
// ============================================================================
{
  const cxH = -3.0, cyH = 12.6, lenH = 10.2, widH = 3.9, hH = 3.55;
  const gasket = new THREE.ExtrudeGeometry(
    rectRedondeado(lenH + 0.5, widH + 0.5, (widH + 0.5) / 2 - 0.05),
    { depth: 0.24, bevelEnabled: false, curveSegments: 4 }
  );
  gasket.rotateZ(Math.PI / 2);
  gasket.translate(cxH, cyH, T);
  col.add(mats.darkPlastic, gasket);

  const flange = new THREE.ExtrudeGeometry(
    rectRedondeado(lenH + 0.4, widH + 0.4, (widH + 0.4) / 2 - 0.05),
    { depth: 0.54, bevelEnabled: true, bevelThickness: 0.1, bevelSize: 0.1, bevelSegments: 1, curveSegments: 4 }
  );
  flange.rotateZ(Math.PI / 2);
  flange.translate(cxH, cyH, T + 0.34);
  col.add(mats.aluminumCap, flange);

  const can8 = new THREE.ExtrudeGeometry(
    rectRedondeado(lenH - 0.5, widH - 0.5, (widH - 0.5) / 2 - 0.05),
    { depth: hH - 1.3, bevelEnabled: true, bevelThickness: 0.4, bevelSize: 0.25, bevelSegments: 1, curveSegments: 4 }
  );
  can8.rotateZ(Math.PI / 2);
  can8.translate(cxH, cyH, T + 0.88);
  col.add(mats.aluminumCap, can8);

  for (const s of [-1, 1]) {
    const ly = cyH + s * 2.44;
    const lead = cilindro(0.22, 0.22, T + 0.9, "z", 6);
    lead.translate(cxH, ly, T / 2 - 0.1);
    col.add(mats.solderSilver, lead);
    addSoldadura(col, mats.solderSilver, { x: cxH, y: ly, z: 0, rBase: 0.68, rTop: 0.26, height: 0.68, face: "bot", segs: 8 });
  }
}
text("8.000", -3.0, 12.6, 0.92, { rotZ: Math.PI / 2, mat: mats.chipText, z: T + 3.56, spacing: 0.2, stroke: 0.11 });

// Cristal tubular de 32,768 kHz acostado a lo largo de Y
{
  const xC = 3.25;
  const yC = 13.0;
  const rC = 1.02;
  const lenC = 6.0;
  const can = revolucionZ(
    [
      [0.01, -lenC / 2],
      [rC - 0.12, -lenC / 2],
      [rC, -lenC / 2 + 0.18],
      [rC, lenC / 2 - 0.12],
      [rC - 0.1, lenC / 2],
      [0.01, lenC / 2],
    ],
    10
  );
  can.rotateX(Math.PI / 2);
  can.translate(xC, yC, T + rC + 0.08);
  col.add(mats.aluminumCap, can);

  // Sello oscuro en el extremo de las patas
  const seal = cilindro(rC * 0.88, rC * 0.88, 0.18, "y", 16);
  seal.translate(xC, yC - lenC / 2 - 0.04, T + rC + 0.08);
  col.add(mats.darkPlastic, seal);

  // Patas dobladas hasta los pads de la PCB
  for (const s of [-0.42, 0.42]) {
    const legH = new THREE.BoxGeometry(0.24, 1.85, 0.24);
    legH.translate(xC + s, yC - lenC / 2 - 0.95, T + rC + 0.08);
    col.add(mats.solderSilver, legH);
    const legV = new THREE.BoxGeometry(0.24, 0.24, rC + 0.1);
    legV.translate(xC + s, yC - lenC / 2 - 1.8, T + (rC + 0.08) / 2);
    col.add(mats.solderSilver, legV);
    const pad = new THREE.PlaneGeometry(0.7, 0.9);
    pad.translate(xC + s, yC - lenC / 2 - 1.8, T + 0.022);
    col.add(mats.solderSilver, pad);
  }
}

// ============================================================================
// 6. Puentes BOOT0 y BOOT1: zócalo 2×3 biselado, 6 pines dorados y capuchones huecos
// ============================================================================
{
  const bx = 2.13;
  const by = -13.76;
  // Base plástica de 2×3 pines con muescas laterales
  const housing = cajaRedondeada(5.1, 7.6, 2.2, 0.2, 1);
  housing.translate(bx, by, T + 1.1);
  col.add(mats.darkPlastic, housing);

  for (let i = 0; i < 2; i++) {
    const px = 3.4 - 2.54 * i;
    for (let k = 0; k < 3; k++) {
      const py = -16.3 + 2.54 * k;
      // Pin dorado hasta arriba con punta piramidal
      box(col, mats.gold, 0.62, 0.62, 5.5, px, py, T + 0.1, 0);
      const tip = new THREE.CylinderGeometry(0.18, 0.44, 0.35, 4);
      tip.rotateY(Math.PI / 4);
      tip.rotateX(Math.PI / 2);
      const tipNI = tip.toNonIndexed();
      tip.dispose();
      tipNI.computeVertexNormals();
      tipNI.translate(px, py, T + 5.75);
      col.add(mats.gold, tipNI);
      // Soldadura inferior
      addSoldadura(col, mats.solderSilver, { x: px, y: py, z: 0, rBase: 0.72, rTop: 0.32, height: 0.55, face: "bot", segs: 8 });
    }
    // Capuchón amarillo con DOS ventanas superiores huecas dejando ver los pines dorados
    const capY = -15.03;
    const capS = rectRedondeado(2.35, 4.9, 0.22);
    for (const dy of [-1.27, 1.27]) {
      const hHole = new THREE.Path();
      hHole.moveTo(-0.46, dy - 0.46);
      hHole.lineTo(0.46, dy - 0.46);
      hHole.lineTo(0.46, dy + 0.46);
      hHole.lineTo(-0.46, dy + 0.46);
      hHole.closePath();
      capS.holes.push(hHole);
    }
    const cap = new THREE.ExtrudeGeometry(capS, { depth: 3.45, bevelEnabled: true, bevelThickness: 0.12, bevelSize: 0.08, bevelSegments: 1, curveSegments: 4 });
    cap.translate(px, capY, T + 2.25);
    col.add(mats.yellow, cap);
    // Puente metálico interior oscuro en el fondo de las ventanas
    box(col, mats.cavityDark, 1.1, 3.3, 0.18, px, capY, T + 4.9);
  }
  text("BOOT", bx, -8.3, 0.85, { spacing: 0.18, stroke: 0.12 });
}

// ============================================================================
// 7. Pulsador RESET móvil (nodo boton_rst sin colisiones)
// ============================================================================
const button = crearColector();
const moved = { add: (mat, g) => button.add(mat, g.rotateZ(-Math.PI / 2)) };
addPulsadorSMD(col, mats, {
  x: -3.55,
  y: -15.6,
  z: T,
  w: 3.6,
  d: 3.0,
  h: 1.5,
  r: 0.82,
  colBoton: moved,
  zBoton: 0.72,
});
// Patillas laterales de anclaje extra en el pulsador
for (const sx of [-1, 1]) {
  for (const sy of [-0.95, 0.95]) {
    box(col, mats.solderSilver, 0.68, 0.52, 0.22, -3.55 + sx * 1.98, -15.6 + sy, T + 0.02);
  }
}
text("RESET", -3.55, -13.05, 0.76, { spacing: 0.16, stroke: 0.11 });

// ============================================================================
// 8. LEDs PWR (rojo, led_on) y PC13 (verde, led_l) + pasivos SMD superiores
// ============================================================================
addLedSMD(col, mats, { x: -3.4, y: 19.4, z: T, size: "0603", matLens: mats.led_on, face: "top" });
text("PWR", -3.4, 21.1, 0.78, { spacing: 0.18, stroke: 0.11 });
addLedSMD(col, mats, { x: 3.4, y: 19.4, z: T, size: "0603", matLens: mats.led_l, face: "top" });
text("PC13", 3.4, 21.1, 0.78, { spacing: 0.15, stroke: 0.11 });

for (const [x, y] of [[-4.6, -8.2], [-2.8, -8.2], [-1.0, -8.2], [0, 17.6], [0, 19.4], [-4.8, 6.6], [4.8, 6.6], [-2.2, -19.2], [2.2, -19.2]]) {
  addResistorSMD(col, mats, { x, y, z: T, size: "0603", face: "top", rotZ: Math.PI / 2 });
}
for (const [x, y] of [[-4.9, -4.6], [4.9, -4.6], [0.2, 8.6], [0.2, 10.6], [0.2, 12.6], [5.0, 16.4], [-5.0, 16.4]]) {
  addCapacitorSMD(col, mats, { x, y, z: T, size: "0603", face: "top", rotZ: Math.PI / 2 });
}

// ============================================================================
// 9. Conector de depuración SWD acodado de 4 pines (punta +Y -> +X)
//    Cabezal negro biselado, 4 pines dorados doblados 90° con punta piramidal
//    y meniscos de soldadura en la cara inferior.
// ============================================================================
{
  const labels = ["3V3", "DIO", "CLK", "GND"];
  const yPad = 24.0;
  const housingY = 25.05;
  const zPin = T + 1.25;
  const bendR = 0.9;

  // Bloque plástico de 4 posiciones con muescas laterales
  for (let i = 0; i < 4; i++) {
    const px = -3.81 + 2.54 * i;
    const blk = cajaRedondeada(2.46, 2.5, 2.5, 0.22, 1);
    blk.translate(px, housingY, zPin);
    col.add(mats.darkPlastic, blk);

    // Pin vertical atravesando la PCB
    box(col, mats.gold, 0.64, 0.64, zPin + 0.35 - 0.1, px, yPad, -0.35);
    // Soldadura cóncava inferior
    addSoldadura(col, mats.solderSilver, { x: px, y: yPad, z: 0, rBase: 0.8, rTop: 0.35, height: 0.62, face: "bot", segs: 8 });

    // Codo 90° extruido hacia +Y
    const codo = new THREE.Shape();
    codo.absarc(0, 0, bendR + 0.32, Math.PI / 2, Math.PI, false);
    codo.absarc(0, 0, bendR - 0.32, Math.PI, Math.PI / 2, true);
    const bendG = new THREE.ExtrudeGeometry(codo, { depth: 0.64, bevelEnabled: false, curveSegments: 6 });
    bendG.translate(0, 0, -0.32);
    bendG.rotateY(-Math.PI / 2);
    bendG.translate(px, yPad + bendR, zPin - bendR);
    col.add(mats.gold, bendG);

    // Tramo horizontal dorado + punta piramidal hacia +Y
    box(col, mats.gold, 0.64, 5.2, 0.64, px, yPad + bendR + 2.6, zPin - 0.32);
    const tip = new THREE.CylinderGeometry(0.18, 0.45, 0.42, 4);
    tip.rotateY(Math.PI / 4);
    tip.rotateX(-Math.PI / 2);
    const tipNI = tip.toNonIndexed();
    tip.dispose();
    tipNI.computeVertexNormals();
    tipNI.translate(px, yPad + bendR + 5.4, zPin);
    col.add(mats.gold, tipNI);

    // Etiqueta SWD en la cara inferior (legible al voltear)
    text(labels[i], px, 22.3, 0.62, { rotZ: Math.PI / 2, face: "bot", z: 0, spacing: 0.14, stroke: 0.095 });
  }
}

// ============================================================================
// 10. Cara inferior: regulador 3,3 V SOT-23-5, condensadores de filtrado,
//     resistencias SMD, pistas de cobre y vías.
// ============================================================================
// Regulador LDO 3,3 V en SOT-23-5 (ej. RT9193-33 / ME6211)
addSOT(col, mats, { x: -1.6, y: -11.5, z: 0, face: "bot", rotZ: Math.PI / 2 });
text("U1 3V3", -1.6, -7.8, 0.68, { face: "bot", z: 0, spacing: 0.16, stroke: 0.1 });

// Condensadores de desacoplo y filtrado alrededor del regulador y MCU
for (const [cx, cyCap, sz, rz] of [
  [1.8, -11.2, "0805", 0],        // entrada 5 V
  [1.8, -13.1, "0805", 0],        // salida 3,3 V
  [-1.6, -15.2, "0603", Math.PI / 2],
  [2.1, -6.2, "0603", 0],
  [-2.2, -5.8, "0603", Math.PI / 2],
  [-1.8, 12.2, "0603", 0],
  [1.9, 12.2, "0603", 0],
  [0.0, 15.8, "0805", 0],
]) {
  addCapacitorSMD(col, mats, { x: cx, y: cyCap, z: 0, size: sz, face: "bot", rotZ: rz });
}

// Resistencias SMD inferiores (pull-up USB / filtrado)
for (const [rx, ry, rz] of [
  [0.4, -18.2, Math.PI / 2],
  [-2.0, -18.2, Math.PI / 2],
  [2.2, -17.2, 0],
  [-0.2, 9.6, Math.PI / 2],
  [2.2, 9.6, Math.PI / 2],
]) {
  addResistorSMD(col, mats, { x: rx, y: ry, z: 0, size: "0603", face: "bot", rotZ: rz });
}

// Pads de anclaje inferiores simulando unión térmica/tierra del micro-USB
for (const sx of [-1, 1]) {
  addVia(col, mats, { x: sx * 4.1, y: -24.2, zBack: 0, zFront: T, rOuter: 0.48, rHole: 0.22, segs: 12 });
}

// Pistas en abanico cara superior e inferior + vías de cosido
for (let i = 1; i < 19; i++) {
  const py = -24.13 + 2.54 * i;
  const near = Math.max(-3.6, Math.min(3.6, py * 0.18));
  for (const s of [-1, 1]) {
    if (i % 2 === 0) {
      addPista(col, mats.pcbTrace, [[s * 6.3, py], [s * 5.2, py], [s * 4.4, near]], { z: T, width: 0.2, face: "top" });
    }
    // Pistas en la cara inferior hacia el interior
    addPista(col, mats.pcbTrace, [[s * 6.5, py], [s * 5.1, py], [s * 4.3, py * 0.58]], { z: 0, width: 0.22, face: "bot" });
    if (i % 2 === 1) {
      addVia(col, mats, { x: s * 5.45, y: py + 1.0, zBack: 0, zFront: T, rOuter: 0.3, rHole: 0.14 });
    }
  }
}

// Bus de alimentación inferior (5 V y 3,3 V) y par USB D+/D-
addPista(col, mats.pcbTrace, [[0.65, -21.0], [0.65, -16.5], [1.8, -15.3], [1.8, -11.2]], { z: 0, width: 0.34, face: "bot" });
addPista(col, mats.pcbTrace, [[-0.65, -21.0], [-0.65, -16.5], [-1.6, -15.2], [-1.6, -12.8]], { z: 0, width: 0.3, face: "bot" });
addPista(col, mats.pcbTrace, [[1.8, -13.1], [2.4, -10.0], [2.4, 8.0], [0.0, 15.8], [-3.81, 24.0]], { z: 0, width: 0.28, face: "bot" });
addPista(col, mats.pcbTrace, [[-1.6, -9.8], [-2.5, -5.0], [-2.5, 11.0], [0.0, 15.8]], { z: 0, width: 0.22, face: "bot" });
addPista(col, mats.pcbTrace, [[-1.27, 24.0], [-1.27, 17.5], [-0.2, 16.0], [-0.2, 9.6]], { z: 0, width: 0.2, face: "bot" });
addPista(col, mats.pcbTrace, [[1.27, 24.0], [1.27, 17.5], [2.2, 16.0], [2.2, 9.6]], { z: 0, width: 0.2, face: "bot" });

// Vías interiores alrededor del regulador y masa central
for (const [vx, vy] of [
  [-3.8, -11.5], [3.8, -11.5], [-3.6, -6.5], [3.6, -6.5],
  [-3.5, 0.0], [3.5, 0.0], [-3.5, 6.2], [3.5, 6.2],
  [0.0, -3.5], [0.0, 3.8], [-2.8, 17.8], [2.8, 17.8],
]) {
  addVia(col, mats, { x: vx, y: vy, zBack: 0, zFront: T, rOuter: 0.3, rHole: 0.14 });
}

// ============================================================================
// 11. Escena final y exportación GLB
// ============================================================================
const scene = new THREE.Scene();
scene.add(body.buildGroup("body"));
scene.add(button.buildGroup("boton_rst"));
// Sin texturas: quitar UV no usadas ahorra ~25% de tamaño en el GLB sin perder calidad
scene.traverse((o) => {
  if (o.isMesh && o.geometry?.attributes?.uv) o.geometry.deleteAttribute("uv");
});
for (const [name, info] of Object.entries(FICHA.pines)) {
  const n = new THREE.Object3D();
  n.name = "pin_" + name;
  n.position.set(...info.en);
  scene.add(n);
}

const bytes = await exportarGLB(scene, join(dir, "modelo.glb"));
console.log(`stm32-bluepill: ${(bytes / 1024).toFixed(1)} kB`);
