// torno/piezas.mjs
// Materiales y piezas mecánicas procedurales para el torno CNC de bancada.
// Sistema de coordenadas: mm, +Z arriba, +X derecha (eje husillo), frente en -Y.

import * as THREE from "three";
import {
  crearMaterialesBase,
  hash2,
  extruirX,
  extruirY,
  extruirZ,
  cilindro,
  cajaRedondeada,
  rectRedondeado,
  tuboCurvo,
  addTornilloAllen,
} from "../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";

// ============================================================================
// Texturas procedurales compactas para torno (sin descargas, sin texto)
// ============================================================================
function crearTexturaFundicion({ size = 128 } = {}) {
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const idx = (y * size + x) * 4;
      const n1 = hash2(x, y);
      const n2 = hash2(x >> 1, y >> 1);
      const n3 = hash2((x + 31) >> 2, (y + 17) >> 2);
      const g = n1 * 0.5 + n2 * 0.35 + n3 * 0.15;
      const v = Math.max(95, Math.min(225, Math.round(148 + (g - 0.5) * 90)));
      data[idx] = v;
      data[idx + 1] = v;
      data[idx + 2] = v;
      data[idx + 3] = 255;
    }
  }
  const tex = new THREE.DataTexture(data, size, size, THREE.RGBAFormat);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(3, 3);
  tex.needsUpdate = true;
  return tex;
}

function crearTexturaRectificado({ w = 128, h = 64 } = {}) {
  const data = new Uint8Array(w * h * 4);
  for (let y = 0; y < h; y++) {
    const line = (hash2(7, y) - 0.5) * 28;
    for (let x = 0; x < w; x++) {
      const idx = (y * w + x) * 4;
      const micro = (hash2(x >> 3, y) - 0.5) * 14;
      const v = Math.max(40, Math.min(180, Math.round(68 + line + micro)));
      data[idx] = v;
      data[idx + 1] = v;
      data[idx + 2] = v;
      data[idx + 3] = 255;
    }
  }
  const tex = new THREE.DataTexture(data, w, h, THREE.RGBAFormat);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.needsUpdate = true;
  return tex;
}

export function crearMaterialesTorno() {
  const base = crearMaterialesBase();
  const castTex = crearTexturaFundicion();
  const groundTex = crearTexturaRectificado();

  return {
    ...base,
    // Fundición gris oscura texturizada (bancada, base del cabezal, carro, contrapunto)
    castIron: new THREE.MeshStandardMaterial({
      name: "castIron",
      color: 0x333941,
      roughness: 0.72,
      roughnessMap: castTex,
      metalness: 0.36,
    }),
    // Fundición más profunda (chasis inferior, canal de virutas, ranuras)
    castIronDark: new THREE.MeshStandardMaterial({
      name: "castIronDark",
      color: 0x22262c,
      roughness: 0.76,
      roughnessMap: castTex,
      metalness: 0.32,
    }),
    // Acero rectificado brillante (guías prismáticas, caña del contrapunto, punto giratorio, husillo)
    groundSteel: new THREE.MeshStandardMaterial({
      name: "groundSteel",
      color: 0xcbd0d6,
      roughness: 0.32,
      roughnessMap: groundTex,
      metalness: 0.92,
    }),
    // Acero torneado satinado para cuerpo del plato
    chuckSteel: new THREE.MeshStandardMaterial({
      name: "chuckSteel",
      color: 0xb4bbc3,
      roughness: 0.25,
      metalness: 0.88,
    }),
    // Acero templado pavonado / gris acero para garras y portaherramientas (un poco más legible en sombra)
    jawSteel: new THREE.MeshStandardMaterial({
      name: "jawSteel",
      color: 0x5d6775,
      roughness: 0.28,
      metalness: 0.84,
    }),
    // Acero pavonado oscuro para mango de cuchilla y bloques de torreta (evita masa negra)
    toolBlackOxide: new THREE.MeshStandardMaterial({
      name: "toolBlackOxide",
      color: 0x3b424d,
      roughness: 0.34,
      metalness: 0.78,
    }),
    // Plaquita de metal duro recubierta de TiN (dorado sobrio, muy reconocible)
    carbideGold: new THREE.MeshStandardMaterial({
      name: "carbideGold",
      color: 0xd9a232,
      roughness: 0.2,
      metalness: 0.9,
    }),
    // Acento industrial discreto: azul petróleo / pizarra
    tealAccent: new THREE.MeshStandardMaterial({
      name: "tealAccent",
      color: 0x2c6e7f,
      roughness: 0.42,
      metalness: 0.14,
    }),
    // Botón de marcha verde apagado
    greenAccent: new THREE.MeshStandardMaterial({
      name: "greenAccent",
      color: 0x3b7a4a,
      roughness: 0.45,
      metalness: 0.08,
    }),
    // Collar de seta de emergencia ámbar/amarillo industrial
    amberAccent: new THREE.MeshStandardMaterial({
      name: "amberAccent",
      color: 0xc99628,
      roughness: 0.44,
      metalness: 0.08,
    }),
    // Pantalla CNC apagada con sutil contraste de panel
    screenPanel: new THREE.MeshStandardMaterial({
      name: "screenPanel",
      color: 0x101820,
      roughness: 0.12,
      metalness: 0.15,
    }),
    // Rejilla / detalle gráfico minimalista de pantalla (sin letras ni logos)
    screenTrace: new THREE.MeshStandardMaterial({
      name: "screenTrace",
      color: 0x2f6578,
      roughness: 0.32,
      metalness: 0.1,
    }),
  };
}

// ============================================================================
// Geometrías y utilidades específicas de torno
// ============================================================================

// Extrusión centrada en X pero asegurando mapeo directo: shape(y, z) -> (x, y, z)
// Nota: extruirX del kit ya mapea shape.x -> Y, shape.y -> +Z.
export function revolucionX(pts, segs = 32) {
  // pts: [[radio, x], ...]
  const v2 = pts.map(([r, x]) => new THREE.Vector2(r, x));
  const g = new THREE.LatheGeometry(v2, segs);
  g.rotateZ(-Math.PI / 2);
  return g;
}

// Guía prismática invertida en V a lo largo de X (cima en zTop)
export function addGuiaV(col, mats, { xStart, xEnd, yCenter, zTop, baseW = 28, topFlat = 4, height = 14 }) {
  const len = xEnd - xStart;
  const xMid = (xStart + xEnd) / 2;
  const zBot = zTop - height;
  const hb = baseW / 2;
  const ht = topFlat / 2;

  const s = new THREE.Shape();
  s.moveTo(yCenter - hb, zBot);
  s.lineTo(yCenter + hb, zBot);
  s.lineTo(yCenter + hb, zBot + 3.0);
  s.lineTo(yCenter + ht, zTop);
  s.lineTo(yCenter - ht, zTop);
  s.lineTo(yCenter - hb, zBot + 3.0);
  s.closePath();

  const g = extruirX(s, len, 0.25, 1, 4);
  g.translate(xMid, 0, 0);
  col.add(mats.groundSteel, g);
}

// Guía plana rectificada a lo largo de X (cara superior en zTop)
export function addGuiaPlana(col, mats, { xStart, xEnd, yCenter, zTop, width = 32, height = 11 }) {
  const len = xEnd - xStart;
  const xMid = (xStart + xEnd) / 2;
  const g = cajaRedondeada(len, width, height, 0.6, 1);
  g.translate(xMid, yCenter, zTop - height / 2);
  col.add(mats.groundSteel, g);
}

// Husillo de bolas realista (eje satinado + rosca helicoidal fina continua, sin efecto muelle cebra)
export function addHusilloBolas(
  col,
  mats,
  { xStart = -15, xEnd = 740, y = -142, z = 132, rCore = 8.9, rCrest = 10.6, pitch = 6.8 }
) {
  const len = xEnd - xStart;
  const xMid = (xStart + xEnd) / 2;

  const shaft = cilindro(rCore, rCore, len, "x", 22);
  shaft.translate(xMid, y, z);
  col.add(mats.chuckSteel, shaft);

  // Hélice real de bolas con perfil fino y paso constante
  const turns = (len - 16) / pitch;
  const pts = [];
  const segsPerTurn = 6;
  const totalSegs = Math.floor(turns * segsPerTurn);
  const rHelix = (rCore + rCrest) / 2 - 0.15;
  for (let i = 0; i <= totalSegs; i++) {
    const t = i / segsPerTurn;
    const x = xStart + 8 + t * pitch;
    const a = t * Math.PI * 2;
    pts.push(new THREE.Vector3(x, y + Math.cos(a) * rHelix, z + Math.sin(a) * rHelix));
  }
  const curve = new THREE.CatmullRomCurve3(pts);
  const helixGeo = new THREE.TubeGeometry(curve, totalSegs * 2, (rCrest - rCore) * 0.62, 5, false);
  col.add(mats.groundSteel, helixGeo);
}

// Volante de 3 radios torneado (eje = "x" o "y")
export function addVolante(
  col,
  mats,
  { x = 0, y = 0, z = 0, axis = "y", dir = -1, radius = 26, rimR = 3.8, hubR = 9, hubLen = 12, handleLen = 18 }
) {
  const place = (g) => {
    if (axis === "y") {
      // Aro inicialmente en XY; al rotar PI/2 en X queda en XZ (normal Y)
      g.rotateX(Math.PI / 2);
    } else if (axis === "x") {
      // Normal X -> aro en YZ
      g.rotateY(Math.PI / 2);
    }
    g.translate(x, y, z);
    return g;
  };

  // Aro principal metálico brillante
  const rim = new THREE.TorusGeometry(radius, rimR, 12, 32);
  place(rim);
  col.add(mats.groundSteel, rim);

  // Cubo central oscuro
  const hub = cilindro(hubR, hubR * 1.08, hubLen, axis, 18);
  hub.translate(x, y, z);
  col.add(mats.darkMetal, hub);

  // Tapón frontal del cubo
  const cap = cilindro(hubR * 0.56, hubR * 0.56, hubLen + 2.2, axis, 14);
  cap.translate(x, y, z);
  col.add(mats.groundSteel, cap);

  // 3 radios curvados/inclinados
  for (let i = 0; i < 3; i++) {
    const a = (i * Math.PI * 2) / 3 + 0.35;
    const spokeLen = radius - hubR * 0.55;
    const spoke = cilindro(2.8, 3.6, spokeLen, "z", 10);
    // Colocar desde cubo hacia radio en plano local XY
    const rMid = hubR * 0.55 + spokeLen / 2;
    spoke.rotateX(Math.PI / 2); // ahora a lo largo de Y
    spoke.rotateZ(a);
    // Vector dirección del radio (rotateZ(a) lleva +Y a (-sin a, cos a))
    const dx = -Math.sin(a) * rMid;
    const dy = Math.cos(a) * rMid;
    spoke.translate(dx, dy, 0);
    place(spoke);
    col.add(mats.darkMetal, spoke);
  }

  // Maneta giratoria en el radio superior (ángulo = 0.35 en plano local XY -> +Y)
  const ha = 0.35;
  const hLocalX = -Math.sin(ha) * radius;
  const hLocalY = Math.cos(ha) * radius;
  const handle = cilindro(3.3, 2.5, handleLen, axis, 12);
  if (axis === "y") {
    handle.translate(x + hLocalX, y + dir * (rimR + handleLen / 2 - 1), z + hLocalY);
  } else if (axis === "x") {
    handle.translate(x + dir * (rimR + handleLen / 2 - 1), y + hLocalY, z + hLocalX);
  }
  col.add(mats.rubber, handle);

  // Remate metálico de la maneta
  const tip = cilindro(1.8, 2.3, 3.2, axis, 10);
  if (axis === "y") {
    tip.translate(x + hLocalX, y + dir * (rimR + handleLen), z + hLocalY);
  } else if (axis === "x") {
    tip.translate(x + dir * (rimR + handleLen), y + hLocalY, z + hLocalX);
  }
  col.add(mats.groundSteel, tip);
}

// Palanca con bola de baquelita/acento
export function addPalanca(col, mats, origin, end, { rRod = 2.6, rKnob = 6.2, knobMat = null } = {}) {
  const rod = tuboCurvo([origin, end], rRod, 8, 14);
  col.add(mats.groundSteel, rod);
  const knob = new THREE.SphereGeometry(rKnob, 32, 24);
  knob.translate(end[0], end[1], end[2]);
  col.add(knobMat ?? mats.tealAccent, knob);
}

// Manguera articulada de refrigerante Loc-Line (copas troncocónicas encajadas sin caras coincidentes)
export function addMangueraLocLine(
  col,
  mats,
  points,
  { rStart = 4.6, rEnd = 3.5, segCount = 10, nozzleMat = null, nozzleTipR = 1.8 } = {}
) {
  const curve = new THREE.CatmullRomCurve3(points.map((p) => new THREE.Vector3(...p)));
  const up = new THREE.Vector3(0, 1, 0);

  for (let i = 0; i < segCount; i++) {
    const t0 = i / segCount;
    const t1 = (i + 1) / segCount;
    const p0 = curve.getPoint(t0);
    const p1 = curve.getPoint(t1);
    const dir = p1.clone().sub(p0);
    const chord = dir.length();
    const uDir = dir.clone().normalize();
    const r0 = rStart + (rEnd - rStart) * t0;
    const r1 = rStart + (rEnd - rStart) * t1;
    const mat = i % 2 === 0 ? mats.bodyPrimary ?? mats.groundSteel : mats.tealAccent;

    // Cada eslabón entra con cuello estrecho (0.78*r) dentro de la boca ancha (1.08*r) del anterior,
    // con extremos desplazados axialmente para evitar caras coplanares o coincidentes.
    const back = i === 0 ? 0.4 : chord * 0.14;
    const fwd = chord * 0.08;
    const len = chord + back + fwd;
    const center = p0.clone().addScaledVector(uDir, (chord + fwd - back) * 0.5);
    const q = new THREE.Quaternion().setFromUnitVectors(up, uDir);

    const segGeo = new THREE.CylinderGeometry(r1 * 1.08, r0 * 0.78, len, 20);
    segGeo.applyQuaternion(q);
    segGeo.translate(center.x, center.y, center.z);
    col.add(mat, segGeo);
  }

  const cEnd = curve.getPoint(1);
  const cDir = curve.getTangent(1).normalize();
  const qNoz = new THREE.Quaternion().setFromUnitVectors(up, cDir);
  const nozLen = 9.0;
  const nozGeo = new THREE.CylinderGeometry(nozzleTipR, rEnd * 0.74, nozLen, 20);
  nozGeo.applyQuaternion(qNoz);
  const nozOffset = nozLen * 0.5 - 0.7;
  nozGeo.translate(cEnd.x + cDir.x * nozOffset, cEnd.y + cDir.y * nozOffset, cEnd.z + cDir.z * nozOffset);
  col.add(nozzleMat ?? mats.bodyAccent, nozGeo);
}

// Sector del cuerpo del plato (120°) con ranura radial en T real tallada entre sectores.
// Al repetir 3 veces a 0°, 120° y 240° alrededor de X, los huecos forman exactamente las 3 ranuras en T.
export function buildSectorPlato({
  rOuter = 79.5,
  rBore = 22.0,
  xBack = -62.0,
  xTBack = -18.0,
  xTStep = -9.0,
  xFront = 0.0,
  slotHalfNarrow = 10.3, // ranura delantera de 20.6 mm
  slotHalfWide = 14.2,   // escalón interior en T de 28.4 mm
}) {
  // Ángulo de inicio/fin de un sector entre la ranura en angle=0 (+Z) y la ranura en angle=120°
  const makeAnnulusSector = (rIn, rOut, halfGap, segs = 32) => {
    const s = new THREE.Shape();
    const ang = (theta, r) => [r * Math.sin(theta), r * Math.cos(theta)];
    // Límites de las dos ranuras paralelas al eje radial (0° y 120°)
    const aStartOut = Math.asin(Math.min(0.95, halfGap / rOut));
    const aEndOut = (2 * Math.PI) / 3 - aStartOut;
    const aStartIn = Math.asin(Math.min(0.95, halfGap / rIn));
    const aEndIn = (2 * Math.PI) / 3 - aStartIn;

    for (let i = 0; i <= segs; i++) {
      const th = aStartOut + (aEndOut - aStartOut) * (i / segs);
      const [py, pz] = ang(th, rOut);
      if (i === 0) s.moveTo(py, pz);
      else s.lineTo(py, pz);
    }
    for (let i = segs; i >= 0; i--) {
      const th = aStartIn + (aEndIn - aStartIn) * (i / segs);
      const [py, pz] = ang(th, rIn);
      s.lineTo(py, pz);
    }
    s.closePath();
    return s;
  };

  // Capa delantera (x = xTStep..xFront): garganta estrecha de la T con agujero avellanado real a 60°
  const sFront = makeAnnulusSector(rBore, rOuter, slotHalfNarrow);
  const holeAngle = Math.PI / 3; // 60° -> (y, z) = (r * sin 60°, r * cos 60°)
  const holeR = 54.0;
  const boltHole = new THREE.Path();
  boltHole.absarc(holeR * Math.sin(holeAngle), holeR * Math.cos(holeAngle), 5.6, 0, Math.PI * 2, true);
  sFront.holes.push(boltHole);
  const gFront = extruirX(sFront, xFront - xTStep, 0.45, 2, 24);
  gFront.translate((xFront + xTStep) / 2, 0, 0);

  // Capa intermedia (x = xTBack..xTStep): hombro ancho de la T
  const sMid = makeAnnulusSector(rBore, rOuter, slotHalfWide);
  const gMid = extruirX(sMid, xTStep - xTBack, 0.25, 1, 20);
  gMid.translate((xTStep + xTBack) / 2, 0, 0);

  return { gFront, gMid };
}

// Plaquita de metal duro romboidal (80° tipo CNMG estilizada) con la punta exacta en (0, 0, 0)
// Todo estrictamente en y <= 0 y x >= -0.05 (punta redondeada tangente a y = 0 y x = 0).
export function addPlaquitaYPortaherramientas(col, mats) {
  // ---- 1. Plaquita CNMG 80° dorada con la punta en (0, 0, 0) ----
  const rNose = 1.0;
  const side = 15.0;
  const thick = 5.4;
  // Ángulo de posición: flanco izquierdo casi paralelo a -Y con pequeño ángulo de ataque (6°),
  // y flanco derecho retirándose 86° hacia +X/-Y -> ángulo interior 80°, despeja tanto hombro (x<0) como cilindro (y>0)!
  const aLeft = -Math.PI / 2 - (6 * Math.PI) / 180; // dirección hacia (-0.10, -0.99)? No: queremos x>=0!
  // Corrección: para que todo quede en x >= 0 y y <= 0:
  // flanco izquierdo va en ángulo (-90° + 7°) = -83° -> (cos=-? no, sin/cos: cos(-83°)=+0.12, sin(-83°)=-0.99)
  // flanco derecho va en ángulo (-90° + 87°) = -3° -> (cos=0.998, sin=-0.052) -> interior 84° (clásico CNMG/WNMG!)
  const d1 = new THREE.Vector2(Math.cos((-83 * Math.PI) / 180), Math.sin((-83 * Math.PI) / 180));
  const d2 = new THREE.Vector2(Math.cos((-5 * Math.PI) / 180), Math.sin((-5 * Math.PI) / 180));

  const p0 = new THREE.Vector2(0, 0);
  const p1 = d1.clone().multiplyScalar(side);
  const p3 = d2.clone().multiplyScalar(side);
  const p2 = p1.clone().add(p3);

  // Redondeo limpio en las 4 esquinas usando interpolación cuadrática, desplazando el contorno
  // para que el vértice superior (p0) quede EXACTAMENTE en (0, 0) sin rebasar y=0 ni x=0.
  const pts = [p0, p1, p2, p3];
  const insertShape = new THREE.Shape();
  const chamfer = 1.6;
  for (let i = 0; i < 4; i++) {
    const prev = pts[(i + 3) % 4];
    const curr = pts[i];
    const next = pts[(i + 1) % 4];
    const vIn = prev.clone().sub(curr).normalize().multiplyScalar(i === 0 ? rNose : chamfer);
    const vOut = next.clone().sub(curr).normalize().multiplyScalar(i === 0 ? rNose : chamfer);
    const a = curr.clone().add(vIn);
    const b = curr.clone().add(vOut);
    if (i === 0) insertShape.moveTo(a.x, a.y);
    else insertShape.lineTo(a.x, a.y);
    // Punta en i=0 se mantiene exactamente tangente dentro de y<=0, x>=0
    const ctrl = i === 0 ? new THREE.Vector2(0.0, 0.0) : curr;
    insertShape.quadraticCurveTo(ctrl.x, ctrl.y, b.x, b.y);
  }
  insertShape.closePath();

  const insertGeo = extruirZ(insertShape, thick, 0.3, 2, 8);
  // El bevel expande hacia +Y y -X en 0.3 mm -> compensar para que la punta EXACTA quede en (0,0,0)!
  insertGeo.computeBoundingBox();
  const bb = insertGeo.boundingBox;
  insertGeo.translate(0 - bb.min.x, 0 - bb.max.y, -thick);
  // Re-comprobar: ahora x_min = 0.0, y_max = 0.0, z in [-thick, 0.0]
  col.add(mats.carbideGold, insertGeo);

  // Centro de la plaquita (para tornillo Torx y placa de apoyo)
  const cx = (p0.x + p2.x) / 2 - bb.min.x;
  const cy = (p0.y + p2.y) / 2 - bb.max.y;

  // Tornillo Torx oscuro en el centro de la plaquita
  const screw = cilindro(2.8, 2.2, 1.4, "z", 12);
  screw.translate(cx, cy, -0.35);
  col.add(mats.darkMetal, screw);
  const screwSocket = cilindro(1.3, 1.3, 0.6, "z", 6);
  screwSocket.translate(cx, cy, 0.15);
  col.add(mats.rubber, screwSocket);

  // Asiento (shim) de carburo bajo la plaquita
  const shimGeo = extruirZ(insertShape, 3.0, 0.15, 1, 6);
  shimGeo.scale(0.95, 0.95, 1);
  shimGeo.computeBoundingBox();
  shimGeo.translate(
    cx - (shimGeo.boundingBox.min.x + shimGeo.boundingBox.max.x) / 2 + 0.1,
    cy - (shimGeo.boundingBox.min.y + shimGeo.boundingBox.max.y) / 2 - 0.1,
    -thick - 2.9
  );
  col.add(mats.darkMetal, shimGeo);

  // ---- 2. Cabeza angulada y mango cuadrado 20x20 mm del portaherramientas ----
  // Cuello esculpido en XY que abraza la plaquita por detrás y la une al mango en x ∈ [6, 26], y ∈ [-106, -15]
  const neck = new THREE.Shape();
  neck.moveTo(2.4, -14.5);
  neck.lineTo(18.0, -5.2);
  neck.lineTo(25.8, -14.0);
  neck.lineTo(26.0, -106.0);
  neck.lineTo(6.0, -106.0);
  neck.lineTo(6.0, -24.0);
  neck.closePath();
  const neckGeo = extruirZ(neck, 19.5, 0.9, 2, 8);
  neckGeo.translate(0, 0, -24.2); // queda justo bajo la plaquita (top = -4.7)
  col.add(mats.toolBlackOxide, neckGeo);

  // Cuerpo trasero del mango (sube a z = -2.0 detrás de la cabeza para porte robusto)
  const shankBody = cajaRedondeada(20.0, 82.0, 22.0, 1.2, 2);
  shankBody.translate(16.0, -68.0, -13.2);
  col.add(mats.toolBlackOxide, shankBody);

  // Brida de apriete superior del mango (ligero resalte mecanizado)
  const clampPad = cajaRedondeada(18.0, 10.0, 3.2, 0.6, 1);
  clampPad.translate(12.2, -16.8, -3.5);
  col.add(mats.jawSteel, clampPad);
  addTornilloAllen(col, mats, 12.2, -16.8, -1.9, "z", 2.0, 1.2, 1);
}

// Rejilla simple de ventilación (lamas horizontales extruidas)
export function addRejillaVentilacion(
  col,
  mats,
  { x, y, z, width, height, count = 6, axis = "y", depth = 4.0 }
) {
  const step = height / (count + 1);
  for (let i = 1; i <= count; i++) {
    const lz = z - height / 2 + i * step;
    const slat =
      axis === "y"
        ? cajaRedondeada(width, depth, step * 0.44, 0.5, 1)
        : cajaRedondeada(depth, width, step * 0.44, 0.5, 1);
    slat.translate(x, y, lz);
    col.add(mats.darkMatte, slat);
  }
}

// Perfil de bancada con formas curvas y rebajes reales (extruido a lo largo de X)
export function buildCuerpoBancada({ zBot = 104, zTop = 148 }) {
  const s = new THREE.Shape();
  // Sección YZ de bancada real con cinturas laterales y canal central
  s.moveTo(-132, zBot);
  s.lineTo(132, zBot);
  s.lineTo(132, zBot + 16);
  s.lineTo(122, zBot + 24);
  s.lineTo(124, zTop - 2);
  s.lineTo(128, zTop);
  // Canal entre guía trasera V (108) y plana (52)
  s.lineTo(74, zTop);
  s.lineTo(68, zTop - 8);
  s.lineTo(36, zTop - 8);
  // Canal central hondo para virutas (-30..34)
  s.lineTo(32, zTop - 16);
  s.lineTo(-28, zTop - 16);
  s.lineTo(-32, zTop - 8);
  s.lineTo(-68, zTop - 8);
  s.lineTo(-74, zTop);
  s.lineTo(-128, zTop);
  s.lineTo(-124, zTop - 2);
  s.lineTo(-122, zBot + 24);
  s.lineTo(-132, zBot + 16);
  s.closePath();
  return s;
}

// Silueta redondeada del panel de control integrado
export function buildPanelControlBase(w, h, r) {
  return rectRedondeado(w, h, r);
}

// Re-export utilidades cómodas
export { extruirX, extruirY, extruirZ, cilindro, cajaRedondeada, addTornilloAllen, tuboCurvo };
