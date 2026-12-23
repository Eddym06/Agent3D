// fresadora/piezas.mjs
// Materiales y piezas mecánicas procedurales para la fresadora CNC de pórtico.
// Reutiliza torno/piezas.mjs y kit-impresora.mjs.
// Unidades: mm, +Z arriba, +X derecha, frente en -Y.

import * as THREE from "three";
import {
  rectRedondeado,
  revolucionZ,
  tuboCurvo,
} from "../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";
import {
  crearMaterialesTorno,
  extruirX,
  extruirY,
  extruirZ,
  cilindro,
  cajaRedondeada,
  addTornilloAllen,
  addRejillaVentilacion,
  addMangueraLocLine as addMangueraLocLineBase,
  revolucionX,
} from "../torno/piezas.mjs";

export function crearMaterialesFresadora() {
  // Misma familia visual que torno/: fundición oscura texturizada, acero rectificado,
  // dos tonos de gris claro cálido y acento azul petróleo discreto.
  return crearMaterialesTorno();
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
  revolucionX,
  tuboCurvo,
  addTornilloAllen,
  addRejillaVentilacion,
};

// ============================================================================
// Mesa fija con ranuras en T extruidas a lo largo de X
// ============================================================================
export function addMesaRanurasT(
  col,
  mats,
  {
    xCenter = 0,
    yCenter = 0,
    widthX = 410,
    depthY = 330,
    zTop = 175,
    thickness = 34,
    slotCount = 5,
    slotPitch = 64,
    throatW = 10.5,
    throatH = 6.5,
    cavityW = 19.0,
    cavityH = 7.5,
  } = {}
) {
  const halfY = depthY / 2;
  const zBot = zTop - thickness;
  const zThroatBot = zTop - throatH;
  const zCavityBot = zThroatBot - cavityH;

  // Centros de ranura centrados en Y
  const slotYs = [];
  for (let i = 0; i < slotCount; i++) {
    slotYs.push((i - (slotCount - 1) / 2) * slotPitch);
  }

  // Perfil YZ de la mesa con ranuras en T reales
  const s = new THREE.Shape();
  s.moveTo(-halfY, zBot);
  s.lineTo(halfY, zBot);
  s.lineTo(halfY, zTop - 2.0);
  s.lineTo(halfY - 2.0, zTop);

  // Recorrer ranuras de +Y hacia -Y
  for (let i = slotYs.length - 1; i >= 0; i--) {
    const sy = slotYs[i];
    s.lineTo(sy + throatW / 2, zTop);
    s.lineTo(sy + throatW / 2, zThroatBot);
    s.lineTo(sy + cavityW / 2, zThroatBot);
    s.lineTo(sy + cavityW / 2, zCavityBot);
    s.lineTo(sy - cavityW / 2, zCavityBot);
    s.lineTo(sy - cavityW / 2, zThroatBot);
    s.lineTo(sy - throatW / 2, zThroatBot);
    s.lineTo(sy - throatW / 2, zTop);
  }

  s.lineTo(-halfY + 2.0, zTop);
  s.lineTo(-halfY, zTop - 2.0);
  s.closePath();

  const tableGeo = extruirX(s, widthX, 0.4, 1, 4);
  tableGeo.translate(xCenter, yCenter, 0);
  col.add(mats.groundSteel, tableGeo);

  // Fondo oscuro en cada ranura en T para dar profundidad y contraste real
  for (const sy of slotYs) {
    const darkFloor = cajaRedondeada(widthX - 1.5, cavityW - 1.2, 1.8, 0.2, 1);
    darkFloor.translate(xCenter, yCenter + sy, zCavityBot + 0.9);
    col.add(mats.castIronDark, darkFloor);
  }

  // Canaleta perimetral de recogida de refrigerante (frente y detrás en fundición oscura)
  const rimF = cajaRedondeada(widthX + 16, 12, 18, 2.0, 1);
  rimF.translate(xCenter, yCenter - halfY - 6, zBot + 9);
  col.add(mats.castIronDark, rimF);
  const rimB = cajaRedondeada(widthX + 16, 12, 18, 2.0, 1);
  rimB.translate(xCenter, yCenter + halfY + 6, zBot + 9);
  col.add(mats.castIronDark, rimB);
}

// ============================================================================
// Guía lineal perfilada tipo HGR (a lo largo de X, Y o Z)
// ============================================================================
// axis: "x" (topDir = "+z" o "-y"), "y" (topDir = "+z"), "z" (topDir = "-y")
export function addGuiaLinealHGR(
  col,
  mats,
  {
    axis = "y",
    topDir = "+z",
    start = -155,
    end = 330,
    cx = 0,
    cy = 0,
    cz = 0,
    width = 24,
    height = 20,
    boltStep = 40,
  } = {}
) {
  const len = end - start;
  const mid = (start + end) / 2;
  const hw = width / 2;

  // Perfil 2D con gargantas laterales para patines (u = ancho, v = altura desde base 0 hasta height)
  const prof = new THREE.Shape();
  prof.moveTo(-hw, 0);
  prof.lineTo(hw, 0);
  prof.lineTo(hw, height * 0.42);
  prof.lineTo(hw - 2.6, height * 0.56);
  prof.lineTo(hw - 2.6, height * 0.72);
  prof.lineTo(hw, height * 0.84);
  prof.lineTo(hw - 1.2, height);
  prof.lineTo(-hw + 1.2, height);
  prof.lineTo(-hw, height * 0.84);
  prof.lineTo(-hw + 2.6, height * 0.72);
  prof.lineTo(-hw + 2.6, height * 0.56);
  prof.lineTo(-hw, height * 0.42);
  prof.closePath();

  let geo;
  if (axis === "y" && topDir === "+z") {
    // shape.x -> X, shape.y -> +Z, extruido en Y
    geo = extruirY(prof, len, 0.3, 1, 4);
    geo.translate(cx, mid, cz);
  } else if (axis === "x" && topDir === "-y") {
    // Queremos extruido en X, ancho en Z, altura hacia -Y
    // Partimos de extruirX: shape.x -> Y, shape.y -> +Z
    // Rotamos +90° alrededor de X para llevar +Z -> -Y y +Y -> +Z
    geo = extruirX(prof, len, 0.3, 1, 4);
    geo.rotateX(Math.PI / 2);
    geo.translate(mid, cy, cz);
  } else if (axis === "z" && topDir === "-y") {
    // Extruido en Z, ancho en X, altura hacia -Y
    geo = extruirZ(prof, len, 0.3, 1, 4);
    geo.translate(0, 0, -len / 2);
    geo.rotateX(-Math.PI); // +Y -> -Y, +Z -> -Z
    // Ahora shape.y (+Y) va hacia -Y; X sigue en X; Z centrado en 0
    geo.translate(cx, cy, mid);
  } else {
    geo = extruirY(prof, len, 0.3, 1, 4);
    geo.translate(cx, mid, cz);
  }
  col.add(mats.groundSteel, geo);

  // Tornillos Allen embutidos a lo largo de la guía
  const margin = Math.min(24, len * 0.12);
  const count = Math.max(2, Math.floor((len - 2 * margin) / boltStep) + 1);
  const step = count > 1 ? (len - 2 * margin) / (count - 1) : 0;
  for (let i = 0; i < count; i++) {
    const p = start + margin + i * step;
    if (axis === "y" && topDir === "+z") {
      addTornilloAllen(col, mats, cx, p, cz + height - 0.1, "z", 2.4, 0.9, 1);
    } else if (axis === "x" && topDir === "-y") {
      addTornilloAllen(col, mats, p, cy - height + 0.1, cz, "y", 2.4, 0.9, -1);
    } else if (axis === "z" && topDir === "-y") {
      addTornilloAllen(col, mats, cx, cy - height + 0.1, p, "y", 2.2, 0.8, -1);
    }
  }
}

// ============================================================================
// Patín lineal HGR con retenes azul petróleo y tornillería
// ============================================================================
export function addPatinLineal(
  col,
  mats,
  {
    axis = "y",
    topDir = "+z",
    cx = 0,
    cy = 0,
    cz = 0,
    length = 68,
    width = 48,
    height = 24,
  } = {}
) {
  const orient = (g) => {
    if (axis === "y" && topDir === "+z") {
      g.translate(cx, cy, cz);
    } else if (axis === "x" && topDir === "-y") {
      // Mapear local (lx, ly, lz) -> (ly, -lz, lx)
      const m = new THREE.Matrix4().set(
        0, 1, 0, cx,
        0, 0, -1, cy,
        1, 0, 0, cz,
        0, 0, 0, 1
      );
      g.applyMatrix4(m);
    } else if (axis === "z" && topDir === "-y") {
      // Mapear local (lx, ly, lz) -> (lx, -lz, ly)
      const m = new THREE.Matrix4().set(
        1, 0, 0, cx,
        0, 0, -1, cy,
        0, 1, 0, cz,
        0, 0, 0, 1
      );
      g.applyMatrix4(m);
    }
    return g;
  };

  const coreLen = length - 10;
  // Cuerpo principal oscuro mecanizado
  const body = cajaRedondeada(width, coreLen, height - 3, 2.0, 2);
  body.translate(0, 0, 3 + (height - 3) / 2);
  col.add(mats.darkMetal, orient(body));

  // Bridas laterales rebajadas
  const flange = cajaRedondeada(width + 8, coreLen - 6, height * 0.56, 1.5, 1);
  flange.translate(0, 0, 3 + height * 0.34);
  col.add(mats.castIronDark, orient(flange));

  // Tapas retenes de polvo en ambos extremos (acento azul petróleo)
  for (const s of [-1, 1]) {
    const cap = cajaRedondeada(width - 2, 5.2, height - 5, 1.2, 1);
    cap.translate(0, s * (coreLen / 2 + 2.1), 3 + (height - 5) / 2);
    col.add(mats.tealAccent, orient(cap));

    const wiper = cajaRedondeada(width - 6, 1.8, height - 7, 0.5, 1);
    wiper.translate(0, s * (coreLen / 2 + 4.8), 2.5 + (height - 7) / 2);
    col.add(mats.rubber, orient(wiper));
  }

  // 4 tornillos superiores en las esquinas
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      const head = cilindro(2.6, 2.6, 1.4, "z", 10);
      head.translate(sx * (width * 0.38), sy * (coreLen * 0.3), height + 0.6);
      col.add(mats.groundSteel, orient(head));
    }
  }
}

// ============================================================================
// Husillo de bolas genérico a lo largo de X, Y o Z
// ============================================================================
export function addHusilloBolasEje(
  col,
  mats,
  {
    axis = "x",
    start = -220,
    end = 220,
    cx = 0,
    cy = 0,
    cz = 0,
    rCore = 7.2,
    rCrest = 9.0,
    pitch = 7.5,
    coreMat = null,
  } = {}
) {
  const len = end - start;
  const mid = (start + end) / 2;

  const shaft = cilindro(rCore, rCore, len, axis, 20);
  if (axis === "x") shaft.translate(mid, cy, cz);
  else if (axis === "y") shaft.translate(cx, mid, cz);
  else shaft.translate(cx, cy, mid);
  col.add(coreMat ?? mats.groundSteel, shaft);

  const usable = len - 12;
  const turns = usable / pitch;
  const segsPerTurn = 5;
  const totalSegs = Math.max(12, Math.floor(turns * segsPerTurn));
  const rHelix = (rCore + rCrest) / 2 - 0.1;
  const pts = [];
  for (let i = 0; i <= totalSegs; i++) {
    const t = i / segsPerTurn;
    const p = start + 6 + t * pitch;
    const a = t * Math.PI * 2;
    const c = Math.cos(a) * rHelix;
    const s = Math.sin(a) * rHelix;
    if (axis === "x") pts.push(new THREE.Vector3(p, cy + c, cz + s));
    else if (axis === "y") pts.push(new THREE.Vector3(cx + c, p, cz + s));
    else pts.push(new THREE.Vector3(cx + c, cy + s, p));
  }
  const curve = new THREE.CatmullRomCurve3(pts);
  const helix = new THREE.TubeGeometry(curve, totalSegs * 2, (rCrest - rCore) * 0.62, 5, false);
  col.add(mats.groundSteel, helix);
}

// ============================================================================
// Servo motor AC industrial compacto (eje configurable)
// ============================================================================
export function addServoMotor(
  col,
  mats,
  {
    axis = "y",
    dir = 1,
    cx = 0,
    cy = 0,
    cz = 0,
    radius = 28,
    length = 72,
    flangeSize = 60,
  } = {}
) {
  const place = (g, offsetAlong = 0) => {
    if (axis === "x") {
      g.translate(cx + dir * offsetAlong, cy, cz);
    } else if (axis === "y") {
      g.translate(cx, cy + dir * offsetAlong, cz);
    } else {
      g.translate(cx, cy, cz + dir * offsetAlong);
    }
    return g;
  };

  const makeFlange = (w, h, t) => {
    if (axis === "x") return cajaRedondeada(t, w, h, 3.0, 2);
    if (axis === "y") return cajaRedondeada(w, t, h, 3.0, 2);
    return cajaRedondeada(w, h, t, 3.0, 2);
  };

  // Brida cuadrada delantera
  col.add(mats.darkMetal, place(makeFlange(flangeSize, flangeSize, 10), 5));

  // Cuerpo estriado/aleteado principal
  const bodyLen = length - 24;
  const body = cilindro(radius, radius, bodyLen, axis, 24);
  col.add(mats.castIronDark, place(body, 10 + bodyLen / 2));

  // 4 aristas longitudinales cuadradas de servomotor moderno
  const finSpan = flangeSize * 0.84;
  const coreSq =
    axis === "x"
      ? cajaRedondeada(bodyLen - 4, finSpan, finSpan, 6.0, 2)
      : axis === "y"
      ? cajaRedondeada(finSpan, bodyLen - 4, finSpan, 6.0, 2)
      : cajaRedondeada(finSpan, finSpan, bodyLen - 4, 6.0, 2);
  col.add(mats.darkMetal, place(coreSq, 10 + bodyLen / 2));

  // Tapa trasera de encoder con franja acento
  const cap = cilindro(radius * 0.94, radius * 0.98, 16, axis, 22);
  col.add(mats.bodyAccent, place(cap, 10 + bodyLen + 8));

  const ring = cilindro(radius * 0.99, radius * 0.99, 4.0, axis, 22);
  col.add(mats.tealAccent, place(ring, 10 + bodyLen + 2));

  // Conector cilíndrico en la parte superior trasera
  const conn = cilindro(6.8, 6.8, 12, "z", 12);
  if (axis === "z") {
    place(conn, length - 14);
    conn.translate(radius * 0.88, 0, 0);
  } else {
    place(conn, length - 18);
    conn.translate(0, 0, flangeSize * 0.48);
  }
  col.add(mats.rubber, conn);
}

// ============================================================================
// Cadena portacables articulada (recta o con lazo en U suave)
// ============================================================================
export function addCadenaPortacables(
  col,
  mats,
  {
    axis = "x",
    start = -180,
    end = 40,
    cx = 0,
    cy = 0,
    cz = 0,
    width = 26,
    linkH = 14,
    pitch = 16,
    loopDir = 1,
    returnLen = 0,
  } = {}
) {
  const addRun = (p0, p1, zVal) => {
    const len = Math.abs(p1 - p0);
    const sDir = p1 >= p0 ? 1 : -1;
    const count = Math.max(2, Math.floor(len / pitch));
    for (let i = 0; i < count; i++) {
      const p = p0 + sDir * (i + 0.5) * pitch;
      const isAlt = i % 2 === 0;
      const dx = axis === "x" ? pitch - 1.8 : width;
      const dy = axis === "x" ? width : pitch - 1.8;
      const link = cajaRedondeada(dx, dy, linkH, 1.3, 1);
      if (axis === "x") link.translate(p, cy, zVal);
      else link.translate(cx, p, zVal);
      col.add(isAlt ? mats.darkMetal : mats.rubber, link);

      const pin = cilindro(2.0, 2.0, width + 1.8, axis === "x" ? "y" : "x", 8);
      if (axis === "x") pin.translate(p, cy, zVal);
      else pin.translate(cx, p, zVal);
      col.add(i % 4 === 0 ? mats.tealAccent : mats.castIronDark, pin);
    }
  };

  // Tramo inferior recto
  addRun(start, end, cz);

  // Lazo en U plegado correctamente hacia arriba + tramo superior de retorno
  if (loopDir !== 0) {
    const rLoop = 17.5;
    const zArc = cz + rLoop;
    const zTop = cz + rLoop * 2;
    const sDir = end >= start ? 1 : -1;
    const arcCount = 6;
    for (let i = 0; i < arcCount; i++) {
      const th = ((i + 0.5) / arcCount) * Math.PI - Math.PI / 2; // -90° (abajo) -> +90° (arriba)
      const offAlong = Math.cos(th) * rLoop * sDir;
      const offZ = Math.sin(th) * rLoop;
      const link =
        axis === "x"
          ? cajaRedondeada(pitch - 2.2, width, linkH - 1, 1.2, 1)
          : cajaRedondeada(width, pitch - 2.2, linkH - 1, 1.2, 1);
      if (axis === "x") {
        link.rotateY(-sDir * (th + Math.PI / 2));
        link.translate(end + offAlong, cy, zArc + offZ);
      } else {
        link.rotateX(sDir * (th + Math.PI / 2));
        link.translate(cx, end + offAlong, zArc + offZ);
      }
      col.add(i % 2 === 0 ? mats.rubber : mats.darkMetal, link);
    }

    if (returnLen > 0) {
      addRun(end, end - sDir * returnLen, zTop);
      // Terminal de fijación en el extremo del tramo superior
      const endP = end - sDir * returnLen;
      const brk =
        axis === "x"
          ? cajaRedondeada(18, width + 6, linkH + 4, 1.5, 1)
          : cajaRedondeada(width + 6, 18, linkH + 4, 1.5, 1);
      if (axis === "x") brk.translate(endP, cy, zTop);
      else brk.translate(cx, endP, zTop);
      col.add(mats.castIronDark, brk);
    }
  }
}

// ============================================================================
// Manguera articulada de refrigerante Loc-Line (idéntica familia a torno/)
// ============================================================================
export function addMangueraLocLine(col, mats, points, { rStart = 4.6, rEnd = 3.2, segCount = 9 } = {}) {
  addMangueraLocLineBase(col, mats, points, {
    rStart,
    rEnd,
    segCount,
    nozzleMat: mats.brassNozzle,
    nozzleTipR: 1.6,
  });
}

// ============================================================================
// Perno T y brida de amarre para fijar la mordaza a la mesa
// ============================================================================
export function addBridaMordaza(col, mats, x, y, zTableTop) {
  const block = cajaRedondeada(18, 22, 13, 1.5, 1);
  block.translate(x, y, zTableTop + 6.5);
  col.add(mats.darkMetal, block);

  const washer = cilindro(6.8, 6.8, 2.2, "z", 14);
  washer.translate(x, y, zTableTop + 14.0);
  col.add(mats.groundSteel, washer);

  addTornilloAllen(col, mats, x, y, zTableTop + 15.1, "z", 4.6, 5.2, 1);
}

// ============================================================================
// Portaherramientas BT30 + pinza ER25 con ranuras y tuerca (cara inf. z = 0)
// Estrictamente z >= 0 y radio <= 23.0 mm (dentro de [-24, 24]).
// ============================================================================
export function addPortaherramientasER25(col, mats) {
  // 1. Tuerca ER25 exterior con 6 resaltes bien marcados para llave de gancho (z = 0..14.5)
  const nutPts = [
    [10.4, 0.0],
    [17.6, 0.0],
    [19.2, 1.8],
    [19.2, 13.0],
    [17.8, 14.6],
    [15.6, 14.6],
    [15.6, 2.0],
    [10.4, 2.0],
  ];
  col.add(mats.darkMetal, revolucionZ(nutPts, 36));

  // 6 almenas / resaltes exteriores para lectura clara del giro alrededor de Z (max r = 21.0 mm)
  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI * 2) / 6;
    const lug = cajaRedondeada(5.4, 3.8, 10.6, 0.55, 1);
    lug.rotateZ(a);
    lug.translate(Math.cos(a + Math.PI / 2) * 19.1, Math.sin(a + Math.PI / 2) * 19.1, 7.6);
    col.add(mats.chuckSteel, lug);
  }

  // 2. Pinza ER25 asomando en la cara inferior (z = 0.05..3.0) con agujero central oscuro
  const colletFace = revolucionZ([
    [9.8, 0.05],
    [12.2, 0.05],
    [12.8, 1.4],
    [12.8, 4.0],
    [9.8, 4.0],
  ], 28);
  col.add(mats.groundSteel, colletFace);

  // Cavidad interior oscura del agujero para herramienta (r = 9.9 mm)
  const bore = cilindro(9.9, 9.9, 15.6, "z", 24);
  bore.translate(0, 0, 8.0);
  col.add(mats.darkMetal, bore);

  // 6 ranuras de expansión visibles en la cara inferior (z = 0.1)
  for (let i = 0; i < 6; i++) {
    const a = (i * Math.PI * 2) / 6;
    const slit = cajaRedondeada(0.95, 5.4, 0.6, 0.1, 1);
    slit.rotateZ(a);
    slit.translate(Math.cos(a + Math.PI / 2) * 10.6, Math.sin(a + Math.PI / 2) * 10.6, 0.35);
    col.add(mats.darkMetal, slit);
  }

  // 3. Cuello y brida BT30 con ranura en V (z = 14.5..30.0, radio máx 22.8 mm)
  const flangePts = [
    [13.8, 14.5],
    [15.8, 14.5],
    [15.8, 18.2],
    [22.4, 18.8],
    [22.8, 19.6],
    [22.8, 22.2],
    [19.2, 24.0],
    [22.8, 25.8],
    [22.8, 29.0],
    [21.6, 30.0],
    [15.2, 30.0],
    [15.2, 42.0],
    [0.0, 42.0],
    [0.0, 14.5],
  ];
  col.add(mats.chuckSteel, revolucionZ(flangePts, 40));

  // Dos chavetas/muescas de arrastre opuestas (oscurecidas en el borde BT30)
  for (const s of [-1, 1]) {
    const dog = cajaRedondeada(6.4, 7.6, 7.2, 0.6, 1);
    dog.translate(s * 20.0, 0, 24.0);
    col.add(mats.darkMetal, dog);
  }
}
