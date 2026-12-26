// .agents/skills/componentes-electronicos/scripts/kit-electronica.mjs
// Kit reutilizable para modelar componentes electrónicos 3D en Agent3D (Node + Three.js).
// Unidades: milímetros (mm). Reutiliza exportarGLB y crearColector del kit de impresoras sin duplicarlos.

import * as THREE from "three";
import {
  exportarGLB,
  crearColector,
  rectRedondeado,
  revolucionZ,
  cilindro,
  cajaRedondeada,
  tuboCurvo,
} from "../../modelos-impresoras/scripts/kit-impresora.mjs";

export { exportarGLB, crearColector, rectRedondeado, revolucionZ, cilindro, cajaRedondeada, tuboCurvo };

// ============================================================================
// 1. Paleta común de materiales (calibrada para fondo claro y oscuro)
//    12 materiales exactos = 12 mallas al fusionar por material en un solo nodo.
// ============================================================================
export function crearMaterialesElectronica(opts = {}) {
  const maskHex = opts.pcbColor ?? 0x135ca8; // Azul HC-SR04 clásico
  const traceHex = opts.traceColor ?? 0x1f79cc; // Pista de cobre bajo máscara de soldadura
  return {
    pcbMask: new THREE.MeshStandardMaterial({
      name: "pcbMask",
      color: maskHex,
      roughness: 0.34,
      metalness: 0.08,
    }),
    pcbTrace: new THREE.MeshStandardMaterial({
      name: "pcbTrace",
      color: traceHex,
      roughness: 0.28,
      metalness: 0.22,
    }),
    pcbEdge: new THREE.MeshStandardMaterial({
      name: "pcbEdge",
      color: 0x9b8f64, // Fibra de vidrio FR-4 visible en el canto y taladros
      roughness: 0.78,
      metalness: 0.02,
    }),
    silkWhite: new THREE.MeshStandardMaterial({
      name: "silkWhite",
      color: 0xe6e8eb, // Blanco roto para no quemarse sobre fondo claro
      roughness: 0.58,
      metalness: 0.02,
    }),
    aluminumCap: new THREE.MeshStandardMaterial({
      name: "aluminumCap",
      color: 0xc2c7ce, // Aluminio satinado (cápsulas, cristal HC-49)
      roughness: 0.28,
      metalness: 0.86,
    }),
    grilleMetal: new THREE.MeshStandardMaterial({
      name: "grilleMetal",
      color: 0xa2a9b2, // Malla metálica fina satinada para dejar leer el cono piezoeléctrico
      roughness: 0.28,
      metalness: 0.86,
    }),
    piezoCone: new THREE.MeshStandardMaterial({
      name: "piezoCone",
      color: 0xc2b8a3, // Cono piezoeléctrico champán-plata visible tras la rejilla
      roughness: 0.36,
      metalness: 0.52,
    }),
    cavityDark: new THREE.MeshStandardMaterial({
      name: "cavityDark",
      color: 0x15181d, // Interior oscuro de la cápsula para dar profundidad real
      roughness: 0.88,
      metalness: 0.1,
    }),
    solderSilver: new THREE.MeshStandardMaterial({
      name: "solderSilver",
      color: 0xd0d4da, // Estaño/HASL: pines, meniscos, pads, patas SOIC, terminaciones SMD
      roughness: 0.2,
      metalness: 0.92,
    }),
    icBlack: new THREE.MeshStandardMaterial({
      name: "icBlack",
      color: 0x252930, // Epoxi semisatinado para SOIC, SOT-23 y cuerpo de resistencias SMD
      roughness: 0.42,
      metalness: 0.08,
    }),
    darkPlastic: new THREE.MeshStandardMaterial({
      name: "darkPlastic",
      color: 0x181a1e, // Plástico negro mate (cabezal de pines, juntas de goma)
      roughness: 0.68,
      metalness: 0.03,
    }),
    smdCapTan: new THREE.MeshStandardMaterial({
      name: "smdCapTan",
      color: 0xb8864d, // Cerámica MLCC ocre-tostado para condensadores SMD
      roughness: 0.36,
      metalness: 0.08,
    }),
  };
}

// Utilidad interna: orienta y sitúa una geometría en cara superior (+Z) o inferior (-Z)
function placeOnFace(g, x, y, z, face = "top", rotZ = 0) {
  if (face === "bot") g.rotateX(Math.PI);
  if (rotZ) g.rotateZ(rotZ);
  g.translate(x, y, z);
  return g;
}

// ============================================================================
// 2. Placa PCB con canto FR-4 y agujeros metalizados (PTH)
// ============================================================================
export function addPlacaPCB(
  col,
  mats,
  {
    width = 45,
    height = 20,
    thick = 1.6,
    zBack = 0,
    cornerR = 1.2,
    maskThick = 0.045,
    holes = [], // [{ x, y, r, padR, plated: true }]
    curveSegs = 8,
  } = {}
) {
  const makeBoardShape = () => {
    const s = rectRedondeado(width, height, cornerR);
    for (const h of holes) {
      const p = new THREE.Path();
      p.absarc(h.x, h.y, h.r, 0, Math.PI * 2, true);
      s.holes.push(p);
    }
    return s;
  };

  const coreThick = Math.max(0.2, thick - 2 * maskThick);
  const core = new THREE.ExtrudeGeometry(makeBoardShape(), {
    depth: coreThick,
    bevelEnabled: false,
    curveSegments: curveSegs,
  });
  core.translate(0, 0, zBack + maskThick);
  col.add(mats.pcbEdge, core);

  // Capas finas de máscara de soldadura en ambas caras (evita el canto sólido irreal)
  for (const z0 of [zBack, zBack + thick - maskThick]) {
    const mask = new THREE.ExtrudeGeometry(makeBoardShape(), {
      depth: maskThick,
      bevelEnabled: false,
      curveSegments: curveSegs,
    });
    mask.translate(0, 0, z0);
    col.add(mats.pcbMask, mask);
  }

  // Agujeros metalizados: tubo interior (sin caras ocultas) + arandela plana ligera en ambas caras
  for (const h of holes) {
    if (h.plated === false) continue;
    const padR = h.padR ?? h.r + 0.6;
    const holeInner = Math.max(0.15, h.r - 0.06);

    const wall = new THREE.CylinderGeometry(holeInner, holeInner, thick + 0.04, 14, 1, true);
    wall.rotateX(Math.PI / 2);
    wall.index?.array.reverse?.(); // normales apuntando hacia el eje del taladro
    wall.computeVertexNormals();
    wall.translate(h.x, h.y, zBack + thick / 2);
    col.add(mats.solderSilver, wall);

    for (const [zPad, face] of [
      [zBack - 0.025, "bot"],
      [zBack + thick + 0.025, "top"],
    ]) {
      const pad = new THREE.RingGeometry(holeInner, padR, 16);
      if (face === "bot") pad.rotateX(Math.PI);
      pad.translate(h.x, h.y, zPad);
      col.add(mats.solderSilver, pad);
    }
  }
}

// ============================================================================
// 3. Pistas, vías y marcos/aros de serigrafía (ligeros para presupuestos bajos)
// ============================================================================
export function addPista(
  col,
  mat,
  points,
  { z = 0, width = 0.28, thick = 0.032, face = "bot" } = {}
) {
  const dir = face === "bot" ? -1 : 1;
  const zFace = z + dir * Math.max(0.016, thick * 0.5);
  for (let i = 0; i < points.length - 1; i++) {
    const [x1, y1] = points[i];
    const [x2, y2] = points[i + 1];
    const dx = x2 - x1;
    const dy = y2 - y1;
    const len = Math.hypot(dx, dy);
    if (len < 0.01) continue;
    // Quad plano orientado a la cara (2 tris por tramo, cero caras ocultas contra la placa)
    const seg = new THREE.PlaneGeometry(len + width * 0.42, width);
    if (face === "bot") seg.rotateX(Math.PI);
    seg.rotateZ(Math.atan2(dy, dx));
    seg.translate((x1 + x2) / 2, (y1 + y2) / 2, zFace);
    col.add(mat, seg);
  }
}

export function addVia(
  col,
  mats,
  { x = 0, y = 0, zBack = 0, zFront = 1.6, rOuter = 0.34, rHole = 0.16, segs = 10 } = {}
) {
  for (const [zBase, face] of [
    [zBack, "bot"],
    [zFront, "top"],
  ]) {
    const dir = face === "bot" ? -1 : 1;
    const ring = new THREE.RingGeometry(rHole, rOuter, segs);
    if (face === "bot") ring.rotateX(Math.PI);
    ring.translate(x, y, zBase + dir * 0.026);
    col.add(mats.solderSilver, ring);

    const core = new THREE.CircleGeometry(rHole * 1.02, segs);
    if (face === "bot") core.rotateX(Math.PI);
    core.translate(x, y, zBase + dir * 0.024);
    col.add(mats.cavityDark, core);
  }
}

export function addPadPlano(
  col,
  mat,
  { x = 0, y = 0, z = 0, w = 0.9, h = 0.6, thick = 0.038, face = "bot", rotZ = 0 } = {}
) {
  const g = new THREE.PlaneGeometry(w, h);
  const dir = face === "bot" ? -1 : 1;
  if (face === "bot") g.rotateX(Math.PI);
  g.rotateZ(rotZ);
  g.translate(x, y, z + dir * Math.max(0.02, thick * 0.6));
  col.add(mat, g);
}

export function addMarcoSerigrafia(
  col,
  mat,
  { x = 0, y = 0, w = 10, h = 6, z = 1.6, r = 0.6, stroke = 0.14, face = "top" } = {}
) {
  const s = rectRedondeado(w, h, r);
  const innerW = Math.max(0.2, w - stroke * 2);
  const innerH = Math.max(0.2, h - stroke * 2);
  const innerR = Math.max(0.05, r - stroke);
  const hole = new THREE.Path();
  const hw = innerW / 2;
  const hh = innerH / 2;
  const cr = Math.min(innerR, hw - 0.01, hh - 0.01);
  hole.moveTo(-hw + cr, -hh);
  hole.absarc(-hw + cr, -hh + cr, cr, -Math.PI / 2, -Math.PI, true);
  hole.lineTo(-hw, hh - cr);
  hole.absarc(-hw + cr, hh - cr, cr, Math.PI, Math.PI / 2, true);
  hole.lineTo(hw - cr, hh);
  hole.absarc(hw - cr, hh - cr, cr, Math.PI / 2, 0, true);
  hole.lineTo(hw, -hh + cr);
  hole.absarc(hw - cr, -hh + cr, cr, 0, -Math.PI / 2, true);
  hole.closePath();
  s.holes.push(hole);

  const g = new THREE.ShapeGeometry(s, 8);
  const dir = face === "bot" ? -1 : 1;
  if (face === "bot") g.rotateX(Math.PI);
  g.translate(x, y, z + dir * 0.036);
  col.add(mat, g);
}

export function addAroSerigrafia(
  col,
  mat,
  { x = 0, y = 0, r = 8.4, z = 1.6, stroke = 0.16, face = "top", segs = 28 } = {}
) {
  const g = new THREE.RingGeometry(Math.max(0.1, r - stroke / 2), r + stroke / 2, segs);
  const dir = face === "bot" ? -1 : 1;
  if (face === "bot") g.rotateX(Math.PI);
  g.translate(x, y, z + dir * 0.036);
  col.add(mat, g);
}

// ============================================================================
// 4. Serigrafía por trazos (alfabeto completo A-Z, 0-9, + - . / )
//    Glifos definidos en caja normalizada [0..0.68] ancho × [0..1] alto.
//    Cada trazo usa un prisma fino con ligero solape para cerrar esquinas sin tapas extra.
// ============================================================================
const GLIFOS = {
  A: [[[0, 0], [0.34, 1], [0.68, 0]], [[0.14, 0.36], [0.54, 0.36]]],
  B: [[[0, 0], [0, 1], [0.48, 1], [0.64, 0.88], [0.64, 0.64], [0.48, 0.52], [0, 0.52]], [[0.48, 0.52], [0.66, 0.4], [0.66, 0.12], [0.48, 0], [0, 0]]],
  C: [[[0.66, 0.84], [0.48, 1], [0.2, 1], [0.02, 0.82], [0.02, 0.18], [0.2, 0], [0.48, 0], [0.66, 0.16]]],
  D: [[[0, 0], [0, 1], [0.42, 1], [0.64, 0.8], [0.64, 0.2], [0.42, 0], [0, 0]]],
  E: [[[0.62, 1], [0, 1], [0, 0], [0.64, 0]], [[0, 0.52], [0.48, 0.52]]],
  F: [[[0.62, 1], [0, 1], [0, 0]], [[0, 0.52], [0.48, 0.52]]],
  G: [[[0.66, 0.84], [0.48, 1], [0.2, 1], [0.02, 0.82], [0.02, 0.18], [0.2, 0], [0.5, 0], [0.66, 0.16], [0.66, 0.48], [0.38, 0.48]]],
  H: [[[0, 0], [0, 1]], [[0.66, 0], [0.66, 1]], [[0, 0.52], [0.66, 0.52]]],
  I: [[[0.14, 1], [0.54, 1]], [[0.34, 1], [0.34, 0]], [[0.14, 0], [0.54, 0]]],
  J: [[[0.58, 1], [0.58, 0.2], [0.42, 0], [0.16, 0], [0.04, 0.18]]],
  K: [[[0, 0], [0, 1]], [[0.64, 1], [0, 0.46]], [[0.2, 0.62], [0.66, 0]]],
  L: [[[0, 1], [0, 0], [0.62, 0]]],
  M: [[[0, 0], [0, 1], [0.34, 0.36], [0.68, 1], [0.68, 0]]],
  N: [[[0, 0], [0, 1], [0.66, 0], [0.66, 1]]],
  O: [[[0.2, 1], [0.48, 1], [0.66, 0.82], [0.66, 0.18], [0.48, 0], [0.2, 0], [0.02, 0.18], [0.02, 0.82], [0.2, 1]]],
  P: [[[0, 0], [0, 1], [0.46, 1], [0.66, 0.86], [0.66, 0.64], [0.46, 0.5], [0, 0.5]]],
  Q: [[[0.2, 1], [0.48, 1], [0.66, 0.82], [0.66, 0.18], [0.48, 0], [0.2, 0], [0.02, 0.18], [0.02, 0.82], [0.2, 1]], [[0.4, 0.28], [0.68, -0.02]]],
  R: [[[0, 0], [0, 1], [0.46, 1], [0.66, 0.86], [0.66, 0.64], [0.46, 0.5], [0, 0.5]], [[0.36, 0.5], [0.66, 0]]],
  S: [[[0.64, 0.84], [0.48, 1], [0.18, 1], [0.02, 0.84], [0.02, 0.64], [0.2, 0.52], [0.48, 0.48], [0.66, 0.36], [0.66, 0.16], [0.48, 0], [0.18, 0], [0.02, 0.16]]],
  T: [[[0, 1], [0.68, 1]], [[0.34, 1], [0.34, 0]]],
  U: [[[0.02, 1], [0.02, 0.22], [0.2, 0], [0.48, 0], [0.66, 0.22], [0.66, 1]]],
  V: [[[0, 1], [0.34, 0], [0.68, 1]]],
  W: [[[0, 1], [0.14, 0], [0.34, 0.58], [0.54, 0], [0.68, 1]]],
  X: [[[0, 1], [0.66, 0]], [[0.66, 1], [0, 0]]],
  Y: [[[0, 1], [0.34, 0.5], [0.68, 1]], [[0.34, 0.5], [0.34, 0]]],
  Z: [[[0, 1], [0.66, 1], [0, 0], [0.66, 0]]],
  0: [[[0.2, 1], [0.48, 1], [0.64, 0.82], [0.64, 0.18], [0.48, 0], [0.2, 0], [0.04, 0.18], [0.04, 0.82], [0.2, 1]], [[0.12, 0.2], [0.56, 0.8]]],
  1: [[[0.18, 0.8], [0.36, 1], [0.36, 0]], [[0.14, 0], [0.58, 0]]],
  2: [[[0.04, 0.8], [0.2, 1], [0.48, 1], [0.64, 0.82], [0.64, 0.6], [0.04, 0], [0.66, 0]]],
  3: [[[0.06, 0.86], [0.22, 1], [0.48, 1], [0.64, 0.84], [0.64, 0.64], [0.44, 0.52], [0.26, 0.52]], [[0.44, 0.52], [0.66, 0.38], [0.66, 0.16], [0.48, 0], [0.2, 0], [0.04, 0.14]]],
  4: [[[0.5, 0], [0.5, 1], [0.02, 0.34], [0.68, 0.34]]],
  5: [[[0.62, 1], [0.06, 1], [0.04, 0.56], [0.48, 0.56], [0.66, 0.4], [0.66, 0.16], [0.48, 0], [0.18, 0], [0.04, 0.14]]],
  6: [[[0.6, 0.86], [0.46, 1], [0.2, 1], [0.04, 0.8], [0.04, 0.18], [0.2, 0], [0.48, 0], [0.66, 0.18], [0.66, 0.38], [0.48, 0.54], [0.04, 0.54]]],
  7: [[[0.04, 1], [0.66, 1], [0.24, 0]]],
  8: [[[0.2, 0.52], [0.48, 0.52], [0.64, 0.66], [0.64, 0.86], [0.48, 1], [0.2, 1], [0.04, 0.86], [0.04, 0.66], [0.2, 0.52]], [[0.2, 0.52], [0.02, 0.38], [0.02, 0.16], [0.2, 0], [0.48, 0], [0.66, 0.16], [0.66, 0.38], [0.48, 0.52]]],
  9: [[[0.64, 0.48], [0.2, 0.48], [0.04, 0.64], [0.04, 0.84], [0.2, 1], [0.48, 1], [0.64, 0.82], [0.64, 0.2], [0.48, 0], [0.2, 0], [0.08, 0.12]]],
  "+": [[[0.34, 0.2], [0.34, 0.8]], [[0.04, 0.5], [0.64, 0.5]]],
  "-": [[[0.08, 0.5], [0.6, 0.5]]],
  ".": [[[0.32, 0.04], [0.36, 0.04]]],
  "/": [[[0.1, 0], [0.58, 1]]],
  " ": [],
};

// Quad plano (2 tris por trazo en vez de 12): ultra ligero e indistinguible en tintas de 0.04 mm
function createStrokeRibbon(len, width, _thick, face) {
  const g = new THREE.PlaneGeometry(len, width);
  if (face === "bot") g.rotateX(Math.PI);
  return g;
}

export function addSerigrafia(
  col,
  mat,
  texto,
  {
    x = 0,
    y = 0,
    z = 1.6,
    height = 1.4,
    stroke = 0.16,
    thick = 0.04,
    rotZ = 0,
    align = "center", // "left" | "center" | "right"
    face = "top", // "top" (+Z) | "bot" (-Z, espejo automático en X para leerse derecha al voltear)
    spacing = 0.26,
  } = {}
) {
  const chars = String(texto).toUpperCase().split("");
  const glyphW = 0.68;
  const totalW = chars.length > 0 ? (chars.length * glyphW + (chars.length - 1) * spacing) * height : 0;
  let offsetX = 0;
  if (align === "center") offsetX = -totalW / 2;
  else if (align === "right") offsetX = -totalW;

  const cosR = Math.cos(rotZ);
  const sinR = Math.sin(rotZ);
  const dir = face === "bot" ? -1 : 1;
  const zFace = z + dir * Math.max(0.036, thick * 0.9);

  const toWorld = (lx, ly) => {
    const mx = face === "bot" ? -lx : lx;
    return [x + mx * cosR - ly * sinR, y + mx * sinR + ly * cosR];
  };

  for (let ci = 0; ci < chars.length; ci++) {
    const strokes = GLIFOS[chars[ci]];
    if (!strokes) continue;
    const baseX = offsetX + ci * (glyphW + spacing) * height;

    for (const poly of strokes) {
      for (let i = 0; i < poly.length - 1; i++) {
        const [ax, ay] = poly[i];
        const [bx, by] = poly[i + 1];
        const p1 = toWorld(baseX + ax * height, (ay - 0.5) * height);
        const p2 = toWorld(baseX + bx * height, (by - 0.5) * height);
        const dx = p2[0] - p1[0];
        const dy = p2[1] - p1[1];
        const len = Math.hypot(dx, dy);
        if (len < 0.005) continue;
        // Ligera extensión de 0.65×stroke cierra las esquinas sin tapas circulares
        const seg = createStrokeRibbon(len + stroke * 0.65, stroke, thick, face);
        seg.rotateZ(Math.atan2(dy, dx));
        seg.translate((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2, zFace);
        col.add(mat, seg);
      }
    }
  }
}

// ============================================================================
// 5. Soldadura con forma de menisco cóncavo real
// ============================================================================
export function addSoldadura(
  col,
  mat,
  {
    x = 0,
    y = 0,
    z = 0,
    rBase = 0.85,
    rTop = 0.34,
    height = 0.85,
    face = "bot", // "top" (+Z) | "bot" (-Z)
    segs = 14,
  } = {}
) {
  const r0 = Math.max(0.02, rBase);
  const r1 = Math.max(0.02, rTop);
  // Recorrido abajo -> arriba para normales exteriores correctas en +Z antes de voltear
  const pts = [
    [r0, 0.0],
    [r0 * 0.9, height * 0.16],
    [r0 * 0.68, height * 0.38],
    [r0 * 0.48, height * 0.64],
    [r1, height],
    [0.01, height],
  ];
  const g = revolucionZ(pts, segs);
  if (face === "bot") g.rotateX(Math.PI);
  g.translate(x, y, z);
  col.add(mat, g);
}

// ============================================================================
// 6. Tira de pines recta y acodada (paso estándar 2.54 mm)
// ============================================================================
function buildPinTipBox(pinW, tipLen, dirY = -1) {
  // Pirámide truncada de 4 caras planas (normales nítidas sin suavizado redondeado)
  const raw = new THREE.CylinderGeometry(pinW * 0.707, pinW * 0.25, tipLen, 4, 1, false);
  raw.rotateY(Math.PI / 4);
  if (dirY > 0) raw.rotateX(Math.PI); // La cara estrecha va hacia fuera
  const g = raw.toNonIndexed();
  raw.dispose();
  g.computeVertexNormals();
  return g;
}

export function addTiraPinesRecta(
  col,
  mats,
  {
    count = 4,
    pitch = 2.54,
    x = 0,
    y = 0,
    zBoardBack = 0,
    zBoardFront = 1.6,
    pinLen = 6.0,
    pinW = 0.64,
    housingH = 2.5,
    side = "bot",
  } = {}
) {
  const dir = side === "bot" ? -1 : 1;
  const zFace = side === "bot" ? zBoardBack : zBoardFront;
  const zOpp = side === "bot" ? zBoardFront : zBoardBack;
  const startX = -((count - 1) * pitch) / 2;

  for (let i = 0; i < count; i++) {
    const px = x + startX + i * pitch;
    const blk = cajaRedondeada(pitch - 0.08, pitch - 0.08, housingH, 0.26, 2);
    blk.translate(px, y, zFace + dir * (housingH / 2));
    col.add(mats.darkPlastic, blk);

    const tipLen = 0.42;
    const totalBody = zBoardFront - zBoardBack + pinLen - tipLen + 0.6; // 0.6 asoma por la otra cara
    const shaft = new THREE.BoxGeometry(pinW, pinW, totalBody);
    const zStart = zOpp - dir * 0.6;
    shaft.translate(px, y, zStart + dir * (totalBody / 2));
    col.add(mats.solderSilver, shaft);

    const tip = buildPinTipBox(pinW, tipLen, 1);
    tip.rotateX((dir * Math.PI) / 2);
    tip.translate(px, y, zFace + dir * (pinLen - tipLen / 2));
    col.add(mats.solderSilver, tip);

    addSoldadura(col, mats.solderSilver, {
      x: px,
      y,
      z: zOpp,
      rBase: 0.9,
      rTop: 0.35,
      height: 0.85,
      face: side === "bot" ? "top" : "bot",
    });
  }
}

export function addTiraPinesAcodada(
  col,
  mats,
  {
    count = 4,
    pitch = 2.54,
    x = 0,
    padY = -8.2,
    zBoardBack = 0,
    zBoardFront = 1.6,
    pinCenterZ = -1.27,
    pinTipY = -16.0,
    housingBackY = -10.55,
    housingDepth = 2.54,
    housingH = 2.54,
    pinW = 0.64,
    solderFront = true,
    solderSegs = 12,
  } = {}
) {
  const startX = -((count - 1) * pitch) / 2;
  const bendR = 1.05;
  const tipLen = 0.42;

  for (let i = 0; i < count; i++) {
    const px = x + startX + i * pitch;

    for (const [zP, f] of [
      [zBoardBack, "bot"],
      [zBoardFront, "top"],
    ]) {
      const pad = cilindro(0.95, 0.95, 0.04, "z", 12);
      pad.translate(px, padY, zP + (f === "bot" ? -0.02 : 0.02));
      col.add(mats.solderSilver, pad);
    }

    const blk = cajaRedondeada(pitch - 0.08, housingDepth, housingH, 0.24, 1);
    blk.translate(px, housingBackY + housingDepth / 2, pinCenterZ);
    col.add(mats.darkPlastic, blk);

    const zTop = zBoardFront + (solderFront ? 0.62 : 0.32);
    const zBendTop = pinCenterZ + bendR;
    const vertLen = zTop - zBendTop;
    const vert = new THREE.BoxGeometry(pinW, pinW, vertLen);
    vert.translate(px, padY, zBendTop + vertLen / 2);
    col.add(mats.solderSilver, vert);

    // Codo de sección cuadrada: sector de anillo en el plano YZ, extruido al ancho del pin
    const codo = new THREE.Shape();
    codo.absarc(0, 0, bendR + pinW / 2, Math.PI, Math.PI * 1.5, false);
    codo.absarc(0, 0, bendR - pinW / 2, Math.PI * 1.5, Math.PI, true);
    const bend = new THREE.ExtrudeGeometry(codo, { depth: pinW, bevelEnabled: false, curveSegments: 6 });
    // El sector va de -X a -Y; en la placa debe ir del tramo vertical (+Y) al horizontal que sale hacia -Y
    bend.translate(0, 0, -pinW / 2);
    bend.applyMatrix4(new THREE.Matrix4().makeBasis(new THREE.Vector3(0, -1, 0), new THREE.Vector3(0, 0, 1), new THREE.Vector3(-1, 0, 0)));
    bend.translate(px, padY - bendR, pinCenterZ + bendR);
    col.add(mats.solderSilver, bend);

    const yBendEnd = padY - bendR;
    const yShaftEnd = pinTipY + tipLen;
    const horizLen = yBendEnd - yShaftEnd;
    if (horizLen > 0.05) {
      const horiz = new THREE.BoxGeometry(pinW, horizLen, pinW);
      horiz.translate(px, yShaftEnd + horizLen / 2, pinCenterZ);
      col.add(mats.solderSilver, horiz);
    }

    const tip = buildPinTipBox(pinW, tipLen, -1);
    tip.translate(px, pinTipY + tipLen / 2, pinCenterZ);
    col.add(mats.solderSilver, tip);

    if (solderFront) {
      addSoldadura(col, mats.solderSilver, {
        x: px,
        y: padY,
        z: zBoardFront,
        rBase: 0.9,
        rTop: 0.36,
        height: 0.85,
        face: "top",
        segs: solderSegs,
      });
    }
  }
}

// ============================================================================
// 7. Circuito integrado SOIC (SOIC-8, SOIC-14, SOIC-16...) con patas gull-wing
// ============================================================================
export function addSOIC(
  col,
  mats,
  {
    pins = 8,
    x = 0,
    y = 0,
    z = 0,
    face = "bot",
    rotZ = 0,
    pitch = 1.27,
    bodyWid = 3.9,
    bodyH = 1.5,
    span = 6.0,
    bodyLen = null,
    silkMark = true,
  } = {}
) {
  const perSide = pins / 2;
  const len = bodyLen ?? Math.max(4.9, (perSide - 1) * pitch + 1.15);

  // Cuerpo de epoxi achaflanado (segs=1: chaflán limpio con pocos triángulos)
  const body = cajaRedondeada(len, bodyWid, bodyH, 0.2, 1);
  body.translate(0, 0, bodyH / 2 + 0.14);
  col.add(mats.icBlack, placeOnFace(body, x, y, z, face, rotZ));

  // Muesca de pin 1 en el cuerpo
  const dimple = cilindro(0.28, 0.28, 0.08, "z", 8);
  dimple.translate(-len / 2 + 0.72, -bodyWid / 2 + 0.68, bodyH + 0.15);
  col.add(mats.darkPlastic, placeOnFace(dimple, x, y, z, face, rotZ));

  if (silkMark) {
    const dot = new THREE.CircleGeometry(0.24, 8);
    dot.translate(-len / 2 - 0.48, -bodyWid / 2 - 0.42, 0.036);
    col.add(mats.silkWhite, placeOnFace(dot, x, y, z, face, rotZ));
  }

  const legW = 0.42;
  const legT = 0.17;
  const startX = -((perSide - 1) * pitch) / 2;
  const shoulderY = bodyWid / 2 - 0.14;
  const footY = span / 2;
  const hMid = bodyH * 0.48 + 0.14;

  for (const s of [-1, 1]) {
    for (let i = 0; i < perSide; i++) {
      const lx = startX + i * pitch;

      // Pad plano SMD (2 tris)
      const pad = new THREE.PlaneGeometry(0.62, 1.32);
      pad.translate(lx, s * (footY - 0.35), 0.022);
      col.add(mats.solderSilver, placeOnFace(pad, x, y, z, face, rotZ));

      // Hombro conectado al interior del cuerpo
      const shoulder = new THREE.BoxGeometry(legW, 0.52, legT);
      shoulder.translate(lx, s * (shoulderY + 0.16), hMid);
      col.add(mats.solderSilver, placeOnFace(shoulder, x, y, z, face, rotZ));

      // Bajada inclinada continua
      const y1 = s * (shoulderY + 0.36);
      const y2 = s * (footY - 0.48);
      const z1 = hMid;
      const z2 = legT / 2 + 0.045;
      const slopeLen = Math.hypot(y2 - y1, z2 - z1);
      const slopeAng = Math.atan2(z2 - z1, y2 - y1);
      const slope = new THREE.BoxGeometry(legW, slopeLen + 0.08, legT);
      slope.rotateX(slopeAng);
      slope.translate(lx, (y1 + y2) / 2, (z1 + z2) / 2);
      col.add(mats.solderSilver, placeOnFace(slope, x, y, z, face, rotZ));

      // Pie soldado y filete frontal de estaño
      const foot = new THREE.BoxGeometry(legW, 0.62, legT);
      foot.translate(lx, s * (footY - 0.25), legT / 2 + 0.045);
      col.add(mats.solderSilver, placeOnFace(foot, x, y, z, face, rotZ));

      const fillet = new THREE.BoxGeometry(legW + 0.12, 0.22, 0.28);
      fillet.translate(lx, s * (footY + 0.04), 0.15);
      col.add(mats.solderSilver, placeOnFace(fillet, x, y, z, face, rotZ));
    }
  }
}

// ============================================================================
// 8. Componentes SMD: resistencia, condensador MLCC y LED
//    Usan BoxGeometry ligera (12 tris por pieza) — indistinguible a escala 0603/0805.
// ============================================================================
const SMD_PRESETS = {
  "0603": { len: 1.6, wid: 0.85, h: 0.45, cap: 0.32 },
  "0805": { len: 2.0, wid: 1.25, h: 0.58, cap: 0.42 },
  "1206": { len: 3.2, wid: 1.6, h: 0.72, cap: 0.52 },
};

function addSMDBase(col, mats, { x, y, z, face, rotZ, size = "0805", bodyMat, bodyHScale = 1.0 }) {
  const p = SMD_PRESETS[size] ?? SMD_PRESETS["0805"];
  const h = p.h * bodyHScale;
  const innerLen = p.len - p.cap * 1.4;

  for (const s of [-1, 1]) {
    const pad = new THREE.PlaneGeometry(p.cap + 0.36, p.wid + 0.22);
    pad.translate(s * (p.len / 2 - p.cap * 0.25), 0, 0.022);
    col.add(mats.solderSilver, placeOnFace(pad, x, y, z, face, rotZ));

    const cap = new THREE.BoxGeometry(p.cap, p.wid + 0.04, h + 0.04);
    cap.translate(s * (p.len / 2 - p.cap / 2), 0, h / 2 + 0.04);
    col.add(mats.solderSilver, placeOnFace(cap, x, y, z, face, rotZ));
  }

  const body = new THREE.BoxGeometry(innerLen, p.wid, h);
  body.translate(0, 0, h / 2 + 0.04);
  col.add(bodyMat, placeOnFace(body, x, y, z, face, rotZ));
  return { p, h };
}

export function addResistorSMD(col, mats, opts = {}) {
  return addSMDBase(col, mats, { ...opts, bodyMat: mats.icBlack, bodyHScale: 0.92 });
}

export function addCapacitorSMD(col, mats, opts = {}) {
  return addSMDBase(col, mats, { ...opts, bodyMat: mats.smdCapTan, bodyHScale: 1.32 });
}

export function addLedSMD(col, mats, { matLens, matBody, ...opts } = {}) {
  const { p, h } = addSMDBase(col, mats, {
    ...opts,
    bodyMat: matBody ?? mats.silkWhite,
    bodyHScale: 0.65,
  });
  const lens = cajaRedondeada(p.len * 0.56, p.wid * 0.88, h * 0.95, 0.14, 1);
  lens.translate(0, 0, h + 0.04 + h * 0.4);
  col.add(
    matLens ?? mats.piezoCone,
    placeOnFace(lens, opts.x ?? 0, opts.y ?? 0, opts.z ?? 0, opts.face ?? "top", opts.rotZ ?? 0)
  );
}

// ============================================================================
// 9. Transistor SOT-23 (3 patas gull-wing correctamente inclinadas hacia fuera)
// ============================================================================
export function addTransistorSOT23(
  col,
  mats,
  { x = 0, y = 0, z = 0, face = "bot", rotZ = 0 } = {}
) {
  const body = cajaRedondeada(2.9, 1.3, 1.0, 0.12, 1);
  body.translate(0, 0, 0.62);
  col.add(mats.icBlack, placeOnFace(body, x, y, z, face, rotZ));

  const legs = [
    [-0.95, -1],
    [0.95, -1],
    [0.0, 1],
  ];
  for (const [lx, s] of legs) {
    const pad = new THREE.BoxGeometry(0.68, 0.92, 0.045);
    pad.translate(lx, s * 1.15, 0.024);
    col.add(mats.solderSilver, placeOnFace(pad, x, y, z, face, rotZ));

    const y1 = s * 0.56; // dentro del cuerpo
    const y2 = s * 1.06; // pie exterior
    const z1 = 0.52;
    const z2 = 0.11;
    const slopeLen = Math.hypot(y2 - y1, z2 - z1);
    const slopeAng = Math.atan2(z2 - z1, y2 - y1);
    const slope = new THREE.BoxGeometry(0.42, slopeLen + 0.06, 0.15);
    slope.rotateX(slopeAng);
    slope.translate(lx, (y1 + y2) / 2, (z1 + z2) / 2);
    col.add(mats.solderSilver, placeOnFace(slope, x, y, z, face, rotZ));

    const foot = new THREE.BoxGeometry(0.42, 0.44, 0.14);
    foot.translate(lx, s * 1.22, 0.11);
    col.add(mats.solderSilver, placeOnFace(foot, x, y, z, face, rotZ));
  }
}

// ============================================================================
// 10. Cristal de cuarzo HC-49 / HC-49S (de pie con reborde metálico y patas)
// ============================================================================
export function addCristalHC49(
  col,
  mats,
  {
    x = 0,
    y = 0,
    z = 1.6,
    zBack = 0,
    rotZ = 0,
    length = 10.3,
    width = 4.0,
    height = 3.6,
    flangeExtra = 0.65,
    leadPitch = 4.88,
    backSolder = true,
  } = {}
) {
  const gasket = new THREE.ExtrudeGeometry(
    rectRedondeado(length + flangeExtra - 0.1, width + flangeExtra - 0.1, (width + flangeExtra) / 2 - 0.05),
    { depth: 0.24, bevelEnabled: false, curveSegments: 12 }
  );
  gasket.rotateZ(rotZ);
  gasket.translate(x, y, z);
  col.add(mats.darkPlastic, gasket);

  // Reborde metálico estampado inferior (compensa bevelSize)
  const fBev = 0.1;
  const fW = width + flangeExtra - 2 * fBev;
  const fL = length + flangeExtra - 2 * fBev;
  const flange = new THREE.ExtrudeGeometry(
    rectRedondeado(fL, fW, fW / 2 - 0.04),
    { depth: 0.54, bevelEnabled: true, bevelThickness: 0.12, bevelSize: fBev, bevelSegments: 1, curveSegments: 12 }
  );
  flange.rotateZ(rotZ);
  flange.translate(x, y, z + 0.34);
  col.add(mats.aluminumCap, flange);

  // Cuerpo estadio del cristal con tapa superior abombada suave
  const cBev = 0.25;
  const cW = width - 2 * cBev;
  const cL = length - 2 * cBev;
  const bodyH = Math.max(1.2, height - 0.85);
  const can = new THREE.ExtrudeGeometry(rectRedondeado(cL, cW, cW / 2 - 0.05), {
    depth: bodyH - 0.45,
    bevelEnabled: true,
    bevelThickness: 0.45,
    bevelSize: cBev,
    bevelSegments: 2,
    curveSegments: 12,
  });
  can.rotateZ(rotZ);
  can.translate(x, y, z + 0.88);
  col.add(mats.aluminumCap, can);

  const cosR = Math.cos(rotZ);
  const sinR = Math.sin(rotZ);
  for (const s of [-1, 1]) {
    const lx = x + ((s * leadPitch) / 2) * cosR;
    const ly = y + ((s * leadPitch) / 2) * sinR;

    const lead = cilindro(0.22, 0.22, z - zBack + 0.9, "z", 8);
    lead.translate(lx, ly, (z + zBack) / 2 - 0.15);
    col.add(mats.solderSilver, lead);

    if (backSolder) {
      const pad = cilindro(0.75, 0.75, 0.04, "z", 12);
      pad.translate(lx, ly, zBack - 0.02);
      col.add(mats.solderSilver, pad);
      addSoldadura(col, mats.solderSilver, {
        x: lx,
        y: ly,
        z: zBack,
        rBase: 0.68,
        rTop: 0.26,
        height: 0.72,
        face: "bot",
        segs: 12,
      });
    }
  }
}

// ============================================================================
// 11. Rejilla metálica tejida 3D ligera (hilos cruzados escalonados + aro fino)
// ============================================================================
export function addRejillaMetalica(
  col,
  mats,
  {
    x = 0,
    y = 0,
    z = 12.75,
    radius = 6.72,
    pitch = 0.86,
    wireW = 0.19,
    wireH = 0.12,
    ring = true,
  } = {}
) {
  const mat = mats.grilleMetal ?? mats.aluminumCap;
  const maxIdx = Math.floor((radius - 0.28) / pitch);

  // Dos capas de barras muy finas desfasadas medio espesor: aspecto de malla metálica nítida
  // con solo ~720 tris por cápsula (en lugar de >3000 con ondas subdivididas).
  for (const dirX of [true, false]) {
    const zOff = dirX ? wireH * 0.38 : -wireH * 0.38;
    for (let i = -maxIdx; i <= maxIdx; i++) {
      const offset = i * pitch;
      const chordHalf = Math.sqrt(Math.max(0, radius * radius - offset * offset));
      if (chordHalf < 0.35) continue;
      const len = chordHalf * 2;
      const bar = dirX
        ? new THREE.BoxGeometry(len, wireW, wireH)
        : new THREE.BoxGeometry(wireW, len, wireH);
      bar.translate(dirX ? x : x + offset, dirX ? y + offset : y, z + zOff);
      col.add(mat, bar);
    }
  }

  if (ring) {
    const g = new THREE.RingGeometry(Math.max(0.2, radius - 0.18), radius + 0.14, 28);
    g.translate(x, y, z + wireH * 0.9);
    col.add(mats.aluminumCap, g);
  }
}

// ============================================================================
// 12. Encapsulados pequeños con patas gull-wing a dos lados (SOT-23-5, SOT-363...) y QFN
// ============================================================================
export function addSOT(
  col,
  mats,
  { x = 0, y = 0, z = 0, face = "top", rotZ = 0, len = 2.9, wid = 1.6, h = 1.1, span = 2.8, pitch = 0.95, abajo = [-1, 0, 1], arriba = [-1, 1], legW = 0.4, dot = true } = {}
) {
  const put = (mat, g) => col.add(mat, placeOnFace(g, x, y, z, face, rotZ));
  const body = cajaRedondeada(len, wid, h - 0.08, 0.1, 1);
  body.translate(0, 0, (h - 0.08) / 2 + 0.08);
  put(mats.icBlack, body);
  if (dot) {
    const d = new THREE.CircleGeometry(0.16, 12);
    d.translate(-len / 2 + 0.38, -wid / 2 + 0.36, h + 0.012);
    put(mats.darkPlastic, d);
  }
  const t = 0.13, zMid = h * 0.52, y0 = wid / 2 - 0.05, y1 = wid / 2 + 0.12, yFoot = span / 2;
  for (const [side, row] of [[-1, abajo], [1, arriba]]) {
    for (const i of row) {
      const lx = i * pitch;
      const pad = new THREE.PlaneGeometry(legW + 0.2, 0.75);
      pad.translate(lx, side * (yFoot - 0.12), 0.022);
      put(mats.solderSilver, pad);
      const hombro = new THREE.BoxGeometry(legW, y1 - y0 + t, t);
      hombro.translate(lx, side * ((y0 + y1) / 2), zMid);
      put(mats.solderSilver, hombro);
      const yB = yFoot - 0.36, dy = yB - y1, dz = zMid - t / 2 - 0.03;
      const baja = new THREE.BoxGeometry(legW, Math.hypot(dy, dz) + t * 0.6, t);
      baja.rotateX(side * Math.atan2(-dz, dy));
      baja.translate(lx, side * ((y1 + yB) / 2), (zMid + t / 2 + 0.03) / 2);
      put(mats.solderSilver, baja);
      const pie = new THREE.BoxGeometry(legW, 0.42, t);
      pie.translate(lx, side * (yFoot - 0.21), t / 2 + 0.03);
      put(mats.solderSilver, pie);
    }
  }
}

// Resuelve una geometría local (cara superior, z=0 en la placa) a su sitio y la añade
const pon = (col, { x = 0, y = 0, z = 0, face = "top", rotZ = 0 }) => (mat, g) => col.add(mat, placeOnFace(g, x, y, z, face, rotZ));
const caja = (dx, dy, dz, x = 0, y = 0, z = 0) => { const g = new THREE.BoxGeometry(dx, dy, dz); g.translate(x, y, z); return g; };

// QFN: cuerpo bajo sin patas, con contactos a ras en los cuatro lados
export function addQFN(col, mats, { size = 4, h = 0.85, perSide = 6, pitch = 0.5, ...sitio } = {}) {
  const put = pon(col, sitio), m = size / 2;
  const cuerpo = cajaRedondeada(size, size, h, 0.06, 1);
  cuerpo.translate(0, 0, h / 2 + 0.03);
  put(mats.icBlack, cuerpo);
  const d = new THREE.CircleGeometry(size * 0.05, 14);
  d.translate(-m + size * 0.14, m - size * 0.14, h + 0.042);
  put(mats.silkWhite, d);
  for (let l = 0; l < 4; l++) for (let i = 0; i < perSide; i++) {
    const g = caja(0.26, 0.3, 0.2, (i - (perSide - 1) / 2) * pitch, m + 0.1, 0.1);
    g.rotateZ((l * Math.PI) / 2);
    put(mats.solderSilver, g);
  }
}

// Tira larga: un solo perfil de plástico con sus muescas. count grande sin gastar triángulos. Corre a lo largo de Y.
export function addTiraPinesColumna(col, mats, { count = 20, pitch = 2.54, x = 0, yTop = 0, zBoardBack = 0, zBoardFront = 1.6, pinLen = 8.5, pinW = 0.64, housingH = 2.5, wid = 2.5, padR = 0.8, solderSegs = 10 } = {}) {
  const c = 0.42, h = wid / 2, izq = [], der = [];
  for (let i = 0; i < count; i++) {
    const a = yTop + pitch / 2 - i * pitch, b = a - pitch;
    der.push([h - c, a], [h, a - c], [h, b + c], [h - c, b]);
    izq.push([-h + c, a], [-h, a - c], [-h, b + c], [-h + c, b]);
  }
  const perfil = new THREE.Shape([...der, ...izq.reverse()].reverse().map(([u, v]) => new THREE.Vector2(u, v)));
  const plastico = new THREE.ExtrudeGeometry(perfil, { depth: housingH, bevelEnabled: false });
  plastico.translate(x, 0, zBoardBack - housingH);
  col.add(mats.darkPlastic, plastico);
  const punta = 0.42, zPunta = zBoardBack - pinLen, zAlto = zBoardFront + 0.85;
  for (let i = 0; i < count; i++) {
    const y = yTop - i * pitch;
    col.add(mats.solderSilver, caja(pinW, pinW, zAlto - zPunta - punta, x, y, (zAlto + zPunta + punta) / 2));
    const tip = buildPinTipBox(pinW, punta, 1);
    tip.rotateX(-Math.PI / 2);
    tip.translate(x, y, zPunta + punta / 2);
    col.add(mats.solderSilver, tip);
    addSoldadura(col, mats.solderSilver, { x, y, z: zBoardFront, rBase: padR, rTop: 0.42, height: 0.6, face: "top", segs: solderSegs });
  }
}

// Micro-USB hembra de superficie. Boca hacia -Y en y=0; la parte estrecha mira a la placa.
export function addMicroUSB(col, mats, { w = 7.5, d = 5.0, h = 2.5, ...sitio } = {}) {
  const put = pon(col, sitio);
  const perfil = (m, labio = 0) => {
    const a = w / 2 - m + labio, b = w / 2 - 1.05 - m * 0.6 + labio, z0 = 0.06 + m - labio, z1 = 0.06 + h - m + labio, zc = 0.06 + 1.05;
    return [[-b, z0], [b, z0], [a, zc], [a, z1], [-a, z1], [-a, zc]].map(([u, v]) => new THREE.Vector2(u, v));
  };
  const tubo = (fuera, dentro, prof) => {
    const s = new THREE.Shape(fuera);
    s.holes.push(new THREE.Path([...dentro].reverse()));
    const g = new THREE.ExtrudeGeometry(s, { depth: prof, bevelEnabled: false });
    g.rotateX(Math.PI / 2);
    return g;
  };
  const vaso = tubo(perfil(0), perfil(0.25), d - 0.25); vaso.translate(0, d, 0); put(mats.aluminumCap, vaso);
  const labio = tubo(perfil(0, 0.22), perfil(0.2), 0.3); labio.translate(0, 0.3, 0); put(mats.aluminumCap, labio);
  put(mats.aluminumCap, caja(w - 0.5, 0.2, h - 1.15, 0, d - 0.1, 0.06 + 1.05 + (h - 1.15) / 2 - 0.1));
  put(mats.darkPlastic, caja(w - 0.6, 0.3, h - 0.9, 0, d - 0.9, 0.06 + h / 2 + 0.1)); // fondo
  put(mats.darkPlastic, caja(4.0, d - 1.4, 0.65, 0, d / 2 + 0.3, 0.06 + h * 0.62)); // lengüeta
  for (let i = -2; i <= 2; i++) {
    put(mats.solderSilver, caja(0.38, d - 1.6, 0.06, i * 0.65, d / 2 + 0.2, 0.06 + h * 0.62 - 0.35));
    put(mats.solderSilver, caja(0.4, 0.9, 0.14, i * 0.65, d + 0.35, 0.09));
  }
  for (const s of [-1, 1]) for (const y of [d * 0.32, d * 0.8]) put(mats.solderSilver, caja(1.0, 1.3, 0.35, s * (w / 2 - 0.05), y, 0.16));
}

// Pulsador de superficie: caja de chapa con el botón aparte, para que se mueva (col y colBoton distintos)
export function addPulsadorSMD(col, mats, { w = 3.6, d = 3.0, h = 1.6, r = 0.85, colBoton = col, zBoton = 0.75, ...sitio } = {}) {
  const put = pon(col, sitio);
  const base = cajaRedondeada(w, d, h * 0.5, 0.15, 1); base.translate(0, 0, h * 0.25 + 0.04); put(mats.darkPlastic, base);
  const s = rectRedondeado(w - 0.1, d - 0.1, 0.25), hueco = new THREE.Path();
  hueco.absarc(0, 0, r + 0.14, 0, Math.PI * 2, true); s.holes.push(hueco);
  const chapa = new THREE.ExtrudeGeometry(s, { depth: h * 0.5, bevelEnabled: true, bevelThickness: 0.06, bevelSize: 0.06, bevelOffset: -0.06, bevelSegments: 1, curveSegments: 18 });
  chapa.translate(0, 0, h * 0.5 - 0.02); put(mats.aluminumCap, chapa);
  for (const lx of [-1, 1]) put(mats.solderSilver, caja(0.7, 0.9, 0.2, lx * (w / 2 + 0.2), 0, 0.12));
  const boton = revolucionZ([[r, h * 0.5 + 0.35], [r, h + zBoton - 0.14], [r - 0.14, h + zBoton], [0.01, h + zBoton]], 24);
  pon(colBoton, sitio)(mats.darkPlastic, boton);
}

// LED de color de 5 x 5 mm con cuatro contactos y su ventana redonda
export function addLed5050(col, mats, { matLuz, size = 5, h = 1.55, ...sitio } = {}) {
  const put = pon(col, sitio), s = rectRedondeado(size, size, 0.25), hueco = new THREE.Path();
  hueco.absarc(0, 0, size * 0.36, 0, Math.PI * 2, true); s.holes.push(hueco);
  const marco = new THREE.ExtrudeGeometry(s, { depth: h, bevelEnabled: false, curveSegments: 24 });
  marco.translate(0, 0, 0.05); put(mats.silkWhite, marco);
  const lente = new THREE.CircleGeometry(size * 0.365, 32); lente.translate(0, 0, h - 0.18); put(matLuz, lente);
  for (const [u, v] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
    put(mats.solderSilver, caja(0.9, 1.0, 0.5, u * (size / 2 - 0.1), v * size * 0.32, 0.27));
    const dado = new THREE.PlaneGeometry(0.42, 0.42); dado.translate(u * 0.5, v * 0.45, h - 0.16); put(mats.solderSilver, dado);
  }
}

// SOT-223: regulador con aleta. Aleta hacia +Y
export function addSOT223(col, mats, { h = 1.6, ...sitio } = {}) {
  const put = pon(col, sitio);
  const cuerpo = cajaRedondeada(6.5, 3.5, h, 0.15, 1); cuerpo.translate(0, 0, h / 2 + 0.08); put(mats.icBlack, cuerpo);
  for (const [lx, w, s] of [[-2.3, 0.7, -1], [0, 0.7, -1], [2.3, 0.7, -1], [0, 3.0, 1]]) {
    put(mats.solderSilver, caja(w, 0.55, 0.25, lx, s * 1.95, 0.75));
    put(mats.solderSilver, caja(w, 0.25, 0.75, lx, s * 2.35, 0.45));
    put(mats.solderSilver, caja(w, 1.1, 0.22, lx, s * 2.95, 0.16));
    const pad = new THREE.PlaneGeometry(w + 0.35, 1.6); pad.translate(lx, s * 3.0, 0.022); put(mats.solderSilver, pad);
  }
}

// ============================================================================
// 13. Componentes reutilizables promovidos desde L298N, Arduino Uno, MG90S y portapilas
//     (todas con nombres y valores por defecto claros; no alteran ninguna función previa)
// ============================================================================

// Borna azul de tornillo (2 o 3 polos) con boca cuadrada hueca, contacto metálico y tornillo superior.
// orientation: "negY" | "negX" | "posX" | "posY"
export function addBornaTornillo(
  col,
  mats,
  {
    count = 2,
    pitch = 5.0,
    depth = 7.6,
    height = 10.0,
    cx = 0,
    cy = 0,
    zTop = 1.6,
    zBack = 0.0,
    orientation = "negY",
    matBody = mats.terminalBlue ?? mats.darkPlastic,
  } = {}
) {
  const len = count * pitch;
  const grpRot =
    orientation === "negY"
      ? 0
      : orientation === "negX"
        ? -Math.PI / 2
        : orientation === "posX"
          ? Math.PI / 2
          : Math.PI;
  const place = (g) => {
    if (grpRot) g.rotateZ(grpRot);
    g.translate(cx, cy, zTop);
    return g;
  };
  const bodyCore = cajaRedondeada(len, depth - 2.0, height, 0.25, 1);
  bodyCore.translate(0, 1.0, height / 2);
  col.add(matBody, place(bodyCore));
  col.add(matBody, place(caja(len, 2.2, 1.5, 0, -depth / 2 + 1.1, 0.75)));
  col.add(matBody, place(caja(len, 2.2, 2.6, 0, -depth / 2 + 1.1, height - 1.3)));

  for (let i = 0; i <= count; i++) {
    const px = -len / 2 + i * pitch;
    const wallW = i === 0 || i === count ? 0.65 : 0.9;
    const wx = i === 0 ? px + wallW / 2 : i === count ? px - wallW / 2 : px;
    col.add(matBody, place(caja(wallW, 2.2, height - 4.1, wx, -depth / 2 + 1.1, 1.5 + (height - 4.1) / 2)));
  }

  for (let i = 0; i < count; i++) {
    const px = -((count - 1) * pitch) / 2 + i * pitch;
    col.add(mats.cavityDark, place(caja(3.4, 0.5, 4.6, px, -depth / 2 + 2.2, 3.8)));
    col.add(mats.solderSilver, place(caja(3.0, 2.0, 0.9, px, -depth / 2 + 1.1, 3.0)));
    const recessRing = new THREE.RingGeometry(1.48, 1.92, 16);
    recessRing.translate(px, 0.2, height + 0.02);
    col.add(mats.cavityDark, place(recessRing));
    const screw = cilindro(1.42, 1.42, 0.65, "z", 16);
    screw.translate(px, 0.2, height - 0.3);
    col.add(mats.solderSilver, place(screw));
    col.add(mats.cavityDark, place(caja(2.35, 0.42, 0.12, px, 0.2, height + 0.04)));
    col.add(mats.solderSilver, place(caja(1.0, 0.6, zTop - zBack + 1.0, px, 0, -(zTop - zBack) / 2)));

    const worldPt = new THREE.Vector3(px, 0, 0);
    if (grpRot) worldPt.applyAxisAngle(new THREE.Vector3(0, 0, 1), grpRot);
    addSoldadura(col, mats.solderSilver, {
      x: cx + worldPt.x,
      y: cy + worldPt.y,
      z: zBack,
      rBase: 1.05,
      rTop: 0.45,
      height: 0.85,
      face: "bot",
      segs: 12,
    });
  }
}

// Tira hembra con boca cuadrada hueca, contacto metálico interior y patas soldadas por debajo.
// pinsList: [[x, y, hasPin = true], ...]
export function addTiraHembra(
  col,
  mats,
  pinsList,
  { zTop = 1.6, zBack = 0.0, height = 8.5, cellW = 2.5, mouthHole = 1.18, backSolder = true } = {}
) {
  const zMouth = zTop + height;
  const mh = mouthHole / 2;
  for (const [px, py, hasPin = true] of pinsList) {
    const outer = rectRedondeado(cellW, cellW, 0.14);
    const hole = new THREE.Path();
    hole.moveTo(-mh, -mh);
    hole.lineTo(mh, -mh);
    hole.lineTo(mh, mh);
    hole.lineTo(-mh, mh);
    hole.closePath();
    outer.holes.push(hole);

    const shroud = new THREE.ExtrudeGeometry(outer, { depth: height - 2.4, bevelEnabled: false, curveSegments: 2 });
    shroud.translate(px, py, zTop + 2.4);
    col.add(mats.darkPlastic, shroud);
    col.add(mats.darkPlastic, caja(cellW, cellW, 2.4, px, py, zTop + 1.2));
    col.add(mats.cavityDark, caja(mouthHole - 0.08, mouthHole - 0.08, 0.4, px, py, zMouth - 4.2));

    for (const sy of [-1, 1]) {
      col.add(mats.solderSilver, caja(0.66, 0.18, 4.8, px, py + sy * 0.34, zMouth - 2.45));
    }
    col.add(mats.solderSilver, caja(0.56, 0.16, 0.18, px, py + 0.32, zMouth - 0.09));

    if (hasPin && backSolder) {
      col.add(mats.solderSilver, caja(0.64, 0.36, 3.8, px, py, zBack - 0.3));
      addSoldadura(col, mats.solderSilver, { x: px, y: py, z: zBack, rBase: 0.9, rTop: 0.34, height: 0.78, face: "bot", segs: 10 });
    }
  }
}

// Condensador electrolítico SMD de aluminio sobre base plástica negra, con marca de polaridad y cruz de alivio.
export function addElectroliticoSMD(col, mats, { x = 0, y = 0, zTop = 1.6, r = 2.8, h = 5.5, rotZ = 0 } = {}) {
  const put = (mat, g) => {
    if (rotZ) g.rotateZ(rotZ);
    g.translate(x, y, zTop);
    col.add(mat, g);
  };
  const bSize = r * 2 + 0.6;
  const base = cajaRedondeada(bSize, bSize, 0.9, 0.35, 1);
  base.translate(0, 0, 0.45);
  put(mats.darkPlastic, base);
  const can = revolucionZ(
    [
      [0.01, 0.9],
      [r - 0.15, 0.9],
      [r, 1.15],
      [r, 2.0],
      [r - 0.26, 2.3],
      [r - 0.26, 2.6],
      [r, 2.9],
      [r, h - 0.25],
      [r - 0.25, h],
      [0.01, h],
    ],
    22
  );
  put(mats.aluminumCap, can);
  const stripeShape = new THREE.Shape();
  stripeShape.absarc(0, 0, r - 0.28, Math.PI * 0.62, Math.PI * 1.38, false);
  stripeShape.closePath();
  const stripeG = new THREE.ExtrudeGeometry(stripeShape, { depth: 0.04, bevelEnabled: false, curveSegments: 18 });
  stripeG.translate(0, 0, h - 0.02);
  put(mats.icBlack, stripeG);
  put(mats.cavityDark, caja(r * 1.05, 0.12, 0.04, 0.34, 0, h + 0.012));
  put(mats.cavityDark, caja(0.12, r * 1.05, 0.04, 0.34, 0, h + 0.012));
  for (const sx of [-1, 1]) {
    put(mats.solderSilver, caja(1.35, 1.5, 0.3, sx * (r + 0.35), 0, 0.18));
  }
}

// Circuito integrado DIP sobre zócalo con muesca de pin 1, patas dobladas y soldaduras inferiores.
export function addDIPConZocalo(
  col,
  mats,
  { x = 0, y = 0, zTop = 1.6, zBack = 0.0, pins = 28, pitch = 2.54, rowSpan = 7.62, matTopLabel = null, backSolder = true } = {}
) {
  const perSide = pins / 2;
  const sockL = (perSide - 1) * pitch + 2.58;
  const sockW = rowSpan + 2.48;
  const sockH = 4.6;
  const rowY = rowSpan / 2;
  for (const sy of [-1, 1]) {
    col.add(mats.darkPlastic, caja(sockL, 2.35, sockH, x, y + sy * (sockW / 2 - 1.175), zTop + sockH / 2));
  }
  col.add(mats.darkPlastic, caja(1.8, sockW - 2.0, sockH, x - sockL / 2 + 0.9, y, zTop + sockH / 2));
  col.add(mats.darkPlastic, caja(1.8, sockW - 2.0, sockH, x + sockL / 2 - 0.9, y, zTop + sockH / 2));
  col.add(mats.cavityDark, caja(sockL - 3.6, sockW - 4.7, 1.0, x, y, zTop + 0.5));

  const icL = sockL - 1.2;
  const icW = rowSpan - 1.12;
  const icH = 3.3;
  const icZ0 = zTop + 3.4;
  const body = cajaRedondeada(icL, icW, icH, 0.25, 1);
  body.translate(x, y, icZ0 + icH / 2);
  col.add(mats.icBlack, body);
  const notch = cilindro(0.95, 0.95, 0.14, "z", 14);
  notch.translate(x - icL / 2 + 0.45, y, icZ0 + icH + 0.005);
  col.add(mats.cavityDark, notch);
  if (matTopLabel) addEtiquetaTextura(col, matTopLabel, { x, y, z: icZ0 + icH + 0.015, w: icL - 0.6, h: icW - 0.5, flipV: true });

  for (const sy of [-1, 1]) {
    for (let i = 0; i < perSide; i++) {
      const lx = x + (i - (perSide - 1) / 2) * pitch;
      col.add(mats.solderSilver, caja(0.55, 1.0, 0.28, lx, y + sy * (icW / 2 + 0.35), icZ0 + 1.5));
      col.add(mats.solderSilver, caja(0.55, 0.28, 2.2, lx, y + sy * rowY, icZ0 + 0.5));
      col.add(mats.solderSilver, caja(0.72, 0.72, 0.14, lx, y + sy * rowY, zTop + sockH + 0.02));
      if (backSolder) {
        col.add(mats.solderSilver, caja(0.52, 0.32, 3.2, lx, y + sy * rowY, zBack - 0.25));
        addSoldadura(col, mats.solderSilver, { x: lx, y: y + sy * rowY, z: zBack, rBase: 0.76, rTop: 0.3, height: 0.68, face: "bot", segs: 8 });
      }
    }
  }
}

// Oreja de montaje de microservo con agujero redondo y ranura lateral abierta.
export function addOrejaServo(
  col,
  mat,
  { side = 1, bodyCx = 5.4, bodyL = 22.8, bodyW = 12.2, earL = 32.5, holeX = 19.3, holeR = 1.04, slotW = 1.24, z0 = -6.5, thick = 2.5 } = {}
) {
  const xBase = bodyCx + side * (bodyL / 2 - 0.6);
  const xTip = bodyCx + side * (earL / 2);
  const hw = bodyW / 2;
  const rCorner = 1.6;
  const slotHalf = slotW / 2;
  const ang = Math.asin(Math.min(0.95, slotHalf / holeR));
  const s = new THREE.Shape();
  if (side > 0) {
    s.moveTo(xBase, -hw);
    s.lineTo(xTip - rCorner, -hw);
    s.absarc(xTip - rCorner, -hw + rCorner, rCorner, -Math.PI / 2, 0, false);
    s.lineTo(xTip, -slotHalf);
    s.lineTo(holeX + holeR * Math.cos(ang), -slotHalf);
    s.absarc(holeX, 0, holeR, -ang, -(Math.PI * 2 - ang), true);
    s.lineTo(xTip, slotHalf);
    s.lineTo(xTip, hw - rCorner);
    s.absarc(xTip - rCorner, hw - rCorner, rCorner, 0, Math.PI / 2, false);
    s.lineTo(xBase, hw);
    s.closePath();
  } else {
    s.moveTo(xBase, hw);
    s.lineTo(xTip + rCorner, hw);
    s.absarc(xTip + rCorner, hw - rCorner, rCorner, Math.PI / 2, Math.PI, false);
    s.lineTo(xTip, slotHalf);
    s.lineTo(holeX - holeR * Math.cos(ang), slotHalf);
    s.absarc(holeX, 0, holeR, Math.PI - ang, Math.PI + ang, true);
    s.lineTo(xTip, -slotHalf);
    s.lineTo(xTip, -hw + rCorner);
    s.absarc(xTip + rCorner, -hw + rCorner, rCorner, Math.PI, Math.PI * 1.5, false);
    s.lineTo(xBase, -hw);
    s.closePath();
  }
  const g = new THREE.ExtrudeGeometry(s, { depth: thick, bevelEnabled: false, curveSegments: 14 });
  g.translate(0, 0, z0);
  col.add(mat, g);
}

// Tornillo cabeza alomada / cilíndrica Phillips.
export function addTornilloPhillips(col, mats, { x = 0, y = 0, z = 0, r = 1.6, h = 0.85, axis = "z", dir = 1 } = {}) {
  const head = cilindro(r, r, h, axis, 16);
  const slotA = caja(r * 1.45, r * 0.28, r * 0.22);
  const slotB = caja(r * 0.28, r * 1.45, r * 0.22);
  const apply = (g, offsetZ) => {
    g.translate(0, 0, offsetZ);
    if (dir < 0) g.rotateX(Math.PI);
    if (axis === "x") g.rotateY(Math.PI / 2);
    else if (axis === "y") g.rotateX(-Math.PI / 2);
    g.translate(x, y, z);
    return g;
  };
  col.add(mats.solderSilver, apply(head, h / 2));
  col.add(mats.cavityDark, apply(slotA, h - r * 0.05));
  col.add(mats.cavityDark, apply(slotB, h - r * 0.05));
}

// Muelle cónico o cilíndrico helicoidal (ej. contacto negativo de portapilas).
export function addMuelle(
  col,
  mat,
  { x = 0, y = 0, z = 0, rStart = 4.2, rEnd = 2.0, length = 7.0, turns = 4.5, wireR = 0.34, axis = "x", dir = 1, segs = 40 } = {}
) {
  const pts = [];
  for (let i = 0; i <= segs; i++) {
    const t = i / segs;
    const a = t * turns * Math.PI * 2;
    const r = rStart + (rEnd - rStart) * t;
    pts.push(new THREE.Vector3(Math.cos(a) * r, Math.sin(a) * r, t * length));
  }
  const g = tuboCurvo(pts, wireR, segs, 6);
  if (dir < 0) g.rotateX(Math.PI);
  if (axis === "x") g.rotateY(Math.PI / 2);
  else if (axis === "y") g.rotateX(-Math.PI / 2);
  g.translate(x, y, z);
  col.add(mat, g);
}

// Disipador vertical de aletas de aluminio anodizado (ej. L298N, MOSFET TO-220).
export function addDisipador(
  col,
  mat,
  { x = 0, yFront = 4.4, z0 = 1.6, width = 23.0, depth = 16.0, height = 25.0, baseThick = 3.6, fins = 7, finThick = 1.6 } = {}
) {
  const base = cajaRedondeada(width, baseThick, height, 0.25, 1);
  base.translate(x, yFront + baseThick / 2, z0 + height / 2);
  col.add(mat, base);
  const finDepth = Math.max(1.0, depth - baseThick + 0.4);
  const span = width - finThick;
  for (let i = 0; i < fins; i++) {
    const fx = fins > 1 ? x - span / 2 + (i * span) / (fins - 1) : x;
    const fin = cajaRedondeada(finThick, finDepth, height, 0.15, 1);
    fin.translate(fx, yFront + baseThick - 0.2 + finDepth / 2, z0 + height / 2);
    col.add(mat, fin);
  }
}

// Plano con etiqueta o serigrafía por textura RGBA (flipV=true para DataTexture con flipY=false desde Pillow).
export function addEtiquetaTextura(col, mat, { x = 0, y = 0, z = 0, w = 10, h = 4, rotZ = 0, flipV = true } = {}) {
  const g = new THREE.PlaneGeometry(w, h);
  if (flipV) {
    const uv = g.attributes.uv;
    for (let i = 0; i < uv.count; i++) uv.setY(i, 1.0 - uv.getY(i));
    uv.needsUpdate = true;
  }
  if (rotZ) g.rotateZ(rotZ);
  g.translate(x, y, z);
  col.add(mat, g);
}
