// laser/piezas.mjs
// Materiales y piezas mecánicas procedurales para la cortadora láser de pórtico.
// Reutiliza fresadora/piezas.mjs, torno/piezas.mjs y kit-impresora.mjs.
// Unidades: mm, +Z arriba, +X derecha, frente en -Y.

import * as THREE from "three";
import {
  rectRedondeado,
  revolucionZ,
  tuboCurvo,
} from "../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";
import {
  crearMaterialesFresadora,
  extruirX,
  extruirY,
  extruirZ,
  cilindro,
  cajaRedondeada,
  addTornilloAllen,
  addRejillaVentilacion,
  addGuiaLinealHGR,
  addPatinLineal,
  addCadenaPortacables,
} from "../fresadora/piezas.mjs";

export function crearMaterialesLaser() {
  // Misma familia visual que fresadora/ y torno/: fundición oscura texturizada,
  // dos tonos de gris claro cálido, aluminio cepillado, latón y acento azul petróleo.
  const base = crearMaterialesFresadora();
  return {
    ...base,
    // Lente focal ZnSe ámbar sutilmente traslúcida / brillante en el interior
    lensGlass: new THREE.MeshStandardMaterial({
      name: "lensGlass",
      color: 0xd99b26,
      roughness: 0.08,
      metalness: 0.35,
    }),
  };
}

// Re-export utilidades cómodas
export {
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
  addGuiaLinealHGR,
  addPatinLineal,
  addCadenaPortacables,
};

// ============================================================================
// Perfil de aluminio extruido ranurado en T (eje X) — e.g. 38x46 o 20x40
// ============================================================================
export function addPerfilRanuradoX(
  col,
  mats,
  {
    xStart = -268,
    xEnd = 268,
    cy = 57,
    cz = 63,
    depthY = 38,
    heightZ = 46,
    slotMat = null,
  } = {}
) {
  const len = xEnd - xStart;
  const xMid = (xStart + xEnd) / 2;
  const hy = depthY / 2;
  const hz = heightZ / 2;
  const ch = 2.6; // chaflán exterior en las 4 esquinas

  // Perfil exterior YZ con chaflanes limpios y 2 ranuras longitudinales arriba/abajo y frente/detrás
  const s = new THREE.Shape();
  const slotW = 6.2;
  const slotD = 4.6;
  const sw = slotW / 2;

  // Empezamos esquina inferior izquierda (-hy, -hz) y recorremos en sentido antihorario
  s.moveTo(-hy + ch, -hz);
  // Cara inferior (2 ranuras si altura/profundidad >= 34)
  const ySlots = depthY >= 34 ? [-depthY * 0.24, depthY * 0.24] : [0];
  for (const oy of ySlots) {
    s.lineTo(oy - sw, -hz);
    s.lineTo(oy - sw, -hz + slotD);
    s.lineTo(oy + sw, -hz + slotD);
    s.lineTo(oy + sw, -hz);
  }
  s.lineTo(hy - ch, -hz);
  s.lineTo(hy, -hz + ch);

  // Cara trasera (+hy)
  const zSlots = heightZ >= 36 ? [-heightZ * 0.25, heightZ * 0.25] : [0];
  for (const oz of zSlots) {
    s.lineTo(hy, oz - sw);
    s.lineTo(hy - slotD, oz - sw);
    s.lineTo(hy - slotD, oz + sw);
    s.lineTo(hy, oz + sw);
  }
  s.lineTo(hy, hz - ch);
  s.lineTo(hy - ch, hz);

  // Cara superior (+hz)
  for (let i = ySlots.length - 1; i >= 0; i--) {
    const oy = ySlots[i];
    s.lineTo(oy + sw, hz);
    s.lineTo(oy + sw, hz - slotD);
    s.lineTo(oy - sw, hz - slotD);
    s.lineTo(oy - sw, hz);
  }
  s.lineTo(-hy + ch, hz);
  s.lineTo(-hy, hz - ch);

  // Cara delantera (-hy)
  for (let i = zSlots.length - 1; i >= 0; i--) {
    const oz = zSlots[i];
    s.lineTo(-hy, oz + sw);
    s.lineTo(-hy + slotD, oz + sw);
    s.lineTo(-hy + slotD, oz - sw);
    s.lineTo(-hy, oz - sw);
  }
  s.lineTo(-hy, -hz + ch);
  s.closePath();

  const geo = extruirX(s, len, 0.4, 1, 4);
  geo.translate(xMid, cy, cz);
  col.add(mats.aluminumBrushed, geo);

  // Fondo oscuro en las ranuras en T para que se lean nítidas desde lejos y de cerca
  const mDark = slotMat ?? mats.darkMetal;
  for (const oy of ySlots) {
    for (const sz of [-1, 1]) {
      const strip = cajaRedondeada(len - 2, slotW - 1.4, 1.4, 0.15, 1);
      strip.translate(xMid, cy + oy, cz + sz * (hz - slotD + 0.7));
      col.add(mDark, strip);
    }
  }
  for (const oz of zSlots) {
    for (const sy of [-1, 1]) {
      const strip = cajaRedondeada(len - 2, 1.4, slotW - 1.4, 0.15, 1);
      strip.translate(xMid, cy + sy * (hy - slotD + 0.7), cz + oz);
      col.add(mDark, strip);
    }
  }
}

// ============================================================================
// Lama de cuchilla de la cama de corte (sección triangular truncada, cima en zTop)
// ============================================================================
export function addLamaCuchilla(
  col,
  mats,
  {
    xStart = -203,
    xEnd = 203,
    cy = 0,
    zTop = 100.0,
    height = 24,
    baseThick = 4.6,
    tipThick = 1.3,
    mat = null,
    tipMat = null,
  } = {}
) {
  const len = xEnd - xStart;
  const xMid = (xStart + xEnd) / 2;
  const zBot = zTop - height;
  const s = new THREE.Shape();
  s.moveTo(-baseThick / 2, zBot);
  s.lineTo(baseThick / 2, zBot);
  s.lineTo(baseThick / 2, zBot + height * 0.25);
  s.lineTo(tipThick / 2, zTop);
  s.lineTo(-tipThick / 2, zTop);
  s.lineTo(-baseThick / 2, zBot + height * 0.25);
  s.closePath();

  const geo = extruirX(s, len, 0.15, 1, 2);
  geo.translate(xMid, cy, 0);
  col.add(mat ?? mats.darkMetal, geo);

  // Filo superior satinado muy sutil para que se lean bien las lamas con luz cenital
  if (tipMat) {
    const crest = cajaRedondeada(len - 1, tipThick + 0.1, 1.2, 0.15, 1);
    crest.translate(xMid, cy, zTop - 0.65);
    col.add(tipMat, crest);
  }
}

// ============================================================================
// Motor paso a paso NEMA 17 con brida biselada y conector trasero
// ============================================================================
export function addMotorNema17(
  col,
  mats,
  {
    axis = "y",
    dir = 1, // dirección en la que apunta el cuerpo desde la brida de montaje
    cx = 0,
    cy = 0,
    cz = 0,
    size = 42,
    length = 44,
    shaftLen = 14,
  } = {}
) {
  const place = (g, offsetAlong = 0) => {
    if (axis === "x") g.translate(cx + dir * offsetAlong, cy, cz);
    else if (axis === "y") g.translate(cx, cy + dir * offsetAlong, cz);
    else g.translate(cx, cy, cz + dir * offsetAlong);
    return g;
  };

  const makeBox = (w, h, t, r = 3.2) => {
    if (axis === "x") return cajaRedondeada(t, w, h, r, 2);
    if (axis === "y") return cajaRedondeada(w, t, h, r, 2);
    return cajaRedondeada(w, h, t, r, 2);
  };

  // Campana delantera de aluminio
  col.add(mats.aluminumBrushed, place(makeBox(size, size, 8, 3.0), 4));
  // Núcleo laminado grafito mate
  col.add(mats.darkMetal, place(makeBox(size - 2.0, size - 2.0, length - 16, 2.2), 8 + (length - 16) / 2));
  // Tapa trasera de aluminio
  col.add(mats.aluminumBrushed, place(makeBox(size, size, 8, 3.0), length - 4));

  // Conector trasero JST discreto
  const conn =
    axis === "x"
      ? cajaRedondeada(8, 12, 6, 1.0, 1)
      : axis === "y"
      ? cajaRedondeada(12, 8, 6, 1.0, 1)
      : cajaRedondeada(12, 6, 8, 1.0, 1);
  if (axis === "z") {
    place(conn, length - 8);
    conn.translate(0, size * 0.52, 0);
  } else {
    place(conn, length - 8);
    conn.translate(0, 0, size * 0.52);
  }
  col.add(mats.rubber, conn);

  // Eje de acero rectificado hacia el lado opuesto (-dir)
  if (shaftLen > 0) {
    const shaft = cilindro(2.8, 2.8, shaftLen, axis, 12);
    col.add(mats.groundSteel, place(shaft, -shaftLen / 2));
  }

  // 4 tornillos Allen en la cara de la campana trasera
  const bo = size * 0.37;
  for (const s1 of [-1, 1]) {
    for (const s2 of [-1, 1]) {
      if (axis === "x") {
        addTornilloAllen(col, mats, cx + dir * length, cy + s1 * bo, cz + s2 * bo, "x", 2.0, 1.0, dir);
      } else if (axis === "y") {
        addTornilloAllen(col, mats, cx + s1 * bo, cy + dir * length, cz + s2 * bo, "y", 2.0, 1.0, dir);
      } else {
        addTornilloAllen(col, mats, cx + s1 * bo, cy + s2 * bo, cz + dir * length, "z", 2.0, 1.0, dir);
      }
    }
  }
}

// ============================================================================
// Polea dentada GT2 con bridas laterales
// ============================================================================
export function addPoleaGT2(
  col,
  mats,
  { axis = "z", cx = 0, cy = 0, cz = 0, radius = 8.0, width = 10.0 } = {}
) {
  const flangeR = radius + 2.4;
  const barrel = cilindro(radius, radius, width - 2.4, axis, 20);
  barrel.translate(cx, cy, cz);
  col.add(mats.darkMetal, barrel);

  for (const s of [-1, 1]) {
    const f = cilindro(flangeR, flangeR, 1.4, axis, 20);
    if (axis === "x") f.translate(cx + s * (width / 2 - 0.7), cy, cz);
    else if (axis === "y") f.translate(cx, cy + s * (width / 2 - 0.7), cz);
    else f.translate(cx, cy, cz + s * (width / 2 - 0.7));
    col.add(mats.aluminumBrushed, f);
  }

  const pin = cilindro(2.8, 2.8, width + 3.0, axis, 12);
  pin.translate(cx, cy, cz);
  col.add(mats.groundSteel, pin);
}

// ============================================================================
// Correa dentada GT2 entre dos puntos (p0 y p1) con textura geométrica de dientes
// ============================================================================
export function addCorreaGT2(
  col,
  mats,
  {
    axis = "x",
    start = -250,
    end = 250,
    cx = 0,
    cy = 0,
    cz = 0,
    width = 6.0,
    thick = 2.0,
    normal = "z", // orientación del ancho vs espesor
  } = {}
) {
  const len = Math.abs(end - start);
  const mid = (start + end) / 2;
  let geo;
  if (axis === "x") {
    geo = normal === "z" ? cajaRedondeada(len, thick, width, 0.25, 1) : cajaRedondeada(len, width, thick, 0.25, 1);
    geo.translate(mid, cy, cz);
  } else {
    geo = normal === "z" ? cajaRedondeada(thick, len, width, 0.25, 1) : cajaRedondeada(width, len, thick, 0.25, 1);
    geo.translate(cx, mid, cz);
  }
  col.add(mats.rubber, geo);
}

// ============================================================================
// Final de carrera compacto con patilla y acento azul petróleo
// ============================================================================
export function addFinalCarrera(
  col,
  mats,
  { x = 0, y = 0, z = 0, axis = "x", dir = 1 } = {}
) {
  const body = cajaRedondeada(axis === "x" ? 10 : 14, axis === "x" ? 14 : 10, 7.5, 1.0, 1);
  body.translate(x, y, z);
  col.add(mats.darkMetal, body);

  const lever =
    axis === "x"
      ? cajaRedondeada(11, 2.2, 1.4, 0.2, 1)
      : cajaRedondeada(2.2, 11, 1.4, 0.2, 1);
  if (axis === "x") lever.translate(x + dir * 4, y - 7.8, z);
  else lever.translate(x - 7.8, y + dir * 4, z);
  col.add(mats.groundSteel, lever);

  const dot = cilindro(1.4, 1.4, 1.8, "z", 10);
  dot.translate(x, y, z + 4.1);
  col.add(mats.tealAccent, dot);
}

// ============================================================================
// Cabezal láser óptico estrecho por abajo (punta EXACTA en (0, 0, 4.0) con agujero)
// ============================================================================
export function addCabezalLaser(col, mats) {
  // 1. Tobera cónica de latón con agujero interior REAL (z = 4.0 .. 26.0)
  // Perfil de revolución: sube desde radio interior 1.45 mm hasta 6.6 mm y pared exterior 2.4 -> 9.6 mm
  const nozPts = [
    [1.45, 4.0],
    [2.35, 4.0],
    [3.1, 5.2],
    [8.2, 22.0],
    [8.8, 22.6],
    [8.8, 26.2],
    [6.4, 26.2],
    [6.4, 21.5],
    [1.45, 5.6],
  ];
  col.add(mats.brassNozzle, revolucionZ(nozPts, 32));

  // Cavidad oscura interior en la punta para que el agujero sea inequívoco incluso a contraluz
  const borePlug = cilindro(1.4, 1.4, 1.2, "z", 16);
  borePlug.translate(0, 0, 6.2);
  col.add(mats.rubber, borePlug);

  // 2. Collarín moleteado de latón y cámara óptica intermedia (z = 26.2 .. 42.0)
  const collarPts = [
    [0.0, 26.0],
    [11.2, 26.0],
    [11.8, 27.0],
    [11.8, 34.0],
    [10.8, 35.0],
    [10.8, 42.0],
    [0.0, 42.0],
  ];
  col.add(mats.brassNozzle, revolucionZ(collarPts, 28));

  // Anillo oscuro de contraste + lente ZnSe sutilmente visible en ventana lateral
  const waist = cilindro(11.3, 11.3, 4.2, "z", 28);
  waist.translate(0, 0, 38.5);
  col.add(mats.darkMetal, waist);

  // Anillo fino de acento azul petróleo (familia Agent3D)
  const accentRing = cilindro(12.2, 12.2, 2.8, "z", 28);
  accentRing.translate(0, 0, 43.2);
  col.add(mats.tealAccent, accentRing);

  // 3. Boquilla lateral de aire asistido (latón) + manguera curva hacia el carro
  const elbowBase = cilindro(3.8, 3.8, 6.5, "x", 16);
  elbowBase.translate(10.6, 0, 29.8);
  col.add(mats.brassNozzle, elbowBase);
  const elbowNut = cilindro(4.8, 4.8, 3.2, "x", 6);
  elbowNut.translate(14.0, 0, 29.8);
  col.add(mats.brassNozzle, elbowNut);
  const elbowUp = cilindro(3.1, 3.1, 8.2, "z", 14);
  elbowUp.translate(16.6, 0, 33.4);
  col.add(mats.brassNozzle, elbowUp);

  // Manguera flexible de aire asistido subiendo hasta el distribuidor del carro
  const hosePts = [
    [16.6, 0.0, 37.2],
    [21.2, 4.0, 50.0],
    [21.6, 13.0, 74.0],
    [16.5, 20.5, 95.0],
    [11.0, 20.0, 108.0],
  ];
  col.add(mats.ptfeTube, tuboCurvo(hosePts, 2.3, 22, 10));
  // Pequeña abrazadera guía lateral que sujeta la manguera al disipador
  const hoseClip = cajaRedondeada(9.0, 6.0, 5.0, 1.0, 1);
  hoseClip.translate(19.5, 11.5, 68.0);
  col.add(mats.darkMetal, hoseClip);

  // Racor rápido superior en el carro donde conecta la manguera de aire + soporte anodizado
  const fitTab = cajaRedondeada(14.0, 9.0, 14.0, 1.5, 1);
  fitTab.translate(11.0, 20.0, 99.5);
  col.add(mats.darkMetal, fitTab);
  const topFit = cilindro(4.0, 4.0, 6.0, "z", 12);
  topFit.translate(11.0, 20.0, 108.5);
  col.add(mats.brassNozzle, topFit);
  const topFitNut = cilindro(4.8, 4.8, 2.4, "z", 6);
  topFitNut.translate(11.0, 20.0, 106.4);
  col.add(mats.brassNozzle, topFitNut);

  // 4. Cuerpo disipador de aluminio anodizado con aletas (z = 44.5 .. 92.0)
  // Núcleo interior estrecho (14.5 mm radio)
  const core = cajaRedondeada(26.0, 26.0, 48.0, 4.2, 2);
  core.translate(0, 0, 68.5);
  col.add(mats.darkMetal, core);

  // 7 aletas horizontales de disipación claramente escalonadas
  for (let i = 0; i < 7; i++) {
    const fz = 48.5 + i * 6.4;
    const fin = cajaRedondeada(34.0, 34.0, 2.4, 3.4, 1);
    fin.translate(0, 0, fz);
    col.add(mats.aluminumBrushed, fin);
  }

  // Ventana frontal pequeña con brillo de lente ZnSe (puramente visual, sin haz)
  const winFrame = cajaRedondeada(12.0, 2.4, 10.0, 1.5, 1);
  winFrame.translate(0, -13.2, 54.0);
  col.add(mats.darkMetal, winFrame);
  const winGlass = cajaRedondeada(8.0, 1.6, 6.0, 0.8, 1);
  winGlass.translate(0, -14.0, 54.0);
  col.add(mats.lensGlass, winGlass);

  // 5. Ventilador axial compacto superior (40×40×12 mm en z = 92.5 .. 104.5)
  const fanHousing = cajaRedondeada(36.0, 36.0, 12.0, 4.0, 2);
  fanHousing.translate(0, 0, 98.5);
  col.add(mats.darkMetal, fanHousing);

  // Anillo exterior biselado en la entrada del ventilador
  const fanRing = new THREE.TorusGeometry(13.2, 1.55, 10, 24);
  fanRing.translate(0, 0, 104.5);
  col.add(mats.aluminumBrushed, fanRing);

  // Fondo oscuro circular del hueco del ventilador
  const fanRecess = cilindro(13.0, 13.0, 1.8, "z", 22);
  fanRecess.translate(0, 0, 103.8);
  col.add(mats.rubber, fanRecess);

  // Cubo y 7 aspas inclinadas del ventilador
  const fanHub = cilindro(4.6, 4.6, 2.6, "z", 14);
  fanHub.translate(0, 0, 104.2);
  col.add(mats.tealAccent, fanHub);
  for (let i = 0; i < 7; i++) {
    const a = (i * Math.PI * 2) / 7;
    const blade = cajaRedondeada(7.8, 2.4, 1.1, 0.3, 1);
    blade.rotateX(0.45);
    blade.rotateZ(a);
    blade.translate(Math.cos(a) * 8.4, Math.sin(a) * 8.4, 104.2);
    col.add(mats.bodyAccent, blade);
  }

  // 4 tornillos Allen en las esquinas del ventilador
  for (const sx of [-13.5, 13.5]) {
    for (const sy of [-13.5, 13.5]) {
      addTornilloAllen(col, mats, sx, sy, 104.6, "z", 1.8, 0.9, 1);
    }
  }
}
