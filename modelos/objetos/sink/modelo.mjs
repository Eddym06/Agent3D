// objetos/sink/modelo.mjs
// Fregadero de acero inoxidable satinado de un seno, encajado en la encimera.
// Unidades: mm. +Z arriba. Origen: centro del borde en z=0. Seno hacia -Z.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
  cilindro,
  cajaRedondeada,
  hash2,
} from "../../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(__dirname, "ficha.json"), "utf8"));
const OUT_GLB = join(__dirname, "modelo.glb");

// ============================================================================
// 1. Cotas (ficha.json)
// ============================================================================
const [RIM_W, RIM_D] = FICHA.medidas.borde; // [560, 440]
const [BOWL_W, BOWL_D, BOWL_DEPTH] = FICHA.medidas.seno; // [500, 380, 180]
const CORNER_R = FICHA.medidas.radio_esquinas; // 35 mm
const DRAIN_R = FICHA.medidas.desague_diametro * 0.5; // 45 mm
const RIM_T = FICHA.medidas.grosor_borde; // 2 mm
const FLANGE_W = (RIM_W - BOWL_W) * 0.5; // 30 mm cada lado

const DRAIN_X = 0.0;
const DRAIN_Y = 0.0; // centrado para coincidir con el fondo y las colisiones
const RIM_Z = 2.0; // nada por encima del borde (<= 4 mm límite)
const FLOOR_EDGE_Z = -BOWL_DEPTH + 4.0; // -176 mm en la transición al fondo
const FLOOR_DRAIN_Z = -BOWL_DEPTH - 2.0; // -182 mm en la boca del desagüe

// ============================================================================
// 2. Texturas procedurales: acero satinado con ligeras marcas de uso
// ============================================================================
function crearAceroSatinado(size = 256) {
  const alb = new Uint8Array(size * size * 4);
  const rgh = new Uint8Array(size * size * 4);

  const rowStreak = new Float32Array(size);
  for (let y = 0; y < size; y++) {
    rowStreak[y] = (hash2(3, y) - 0.5) * 9 + (hash2(17, y >> 1) - 0.5) * 4;
  }

  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const fine = (hash2(x, y) - 0.5) * 4.0;
      const streak = rowStreak[y] + (hash2(x >> 3, y) - 0.5) * 5.0;
      // Leve nube satinada para evitar aspecto plano de plástico
      const macro =
        Math.sin((x / size) * Math.PI * 2 * 2 + 0.5) *
        Math.cos((y / size) * Math.PI * 2 * 2 - 0.3) *
        3.0;
      const v = streak + fine + macro;
      const i = (y * size + x) * 4;

      alb[i] = Math.max(0, Math.min(255, Math.round(196 + v)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(195 + v)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(192 + v)));
      alb[i + 3] = 255;

      // Satinado: rugosidad media-baja con variación en las rayas
      const rv = Math.max(66, Math.min(132, Math.round(98 - v * 1.4)));
      rgh[i] = rv;
      rgh[i + 1] = rv;
      rgh[i + 2] = rv;
      rgh[i + 3] = 255;
    }
  }

  // Micro-rayas muy leves de uso diario (diagonales cortas y suaves)
  for (let s = 0; s < 42; s++) {
    let px = hash2(s * 13, 5) * size;
    let py = hash2(s * 7, 19) * size;
    const ang = (hash2(s, 31) - 0.5) * 2.4;
    const len = 8 + hash2(s, 43) * 26;
    const dx = Math.cos(ang);
    const dy = Math.sin(ang);
    const delta = hash2(s, 53) > 0.5 ? 10 : -8;
    for (let k = 0; k < len; k++) {
      const ix = (Math.floor(px) + size) % size;
      const iy = (Math.floor(py) + size) % size;
      const idx = (iy * size + ix) * 4;
      alb[idx] = Math.max(0, Math.min(255, alb[idx] + delta * 0.5));
      alb[idx + 1] = Math.max(0, Math.min(255, alb[idx + 1] + delta * 0.5));
      alb[idx + 2] = Math.max(0, Math.min(255, alb[idx + 2] + delta * 0.5));
      const newR = Math.max(55, Math.min(148, rgh[idx] - delta * 1.4));
      rgh[idx] = newR;
      rgh[idx + 1] = newR;
      rgh[idx + 2] = newR;
      px += dx;
      py += dy;
    }
  }

  const map = new THREE.DataTexture(alb, size, size, THREE.RGBAFormat);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.RepeatWrapping;
  map.magFilter = THREE.LinearFilter;
  map.minFilter = THREE.LinearMipmapLinearFilter;
  map.generateMipmaps = true;
  map.needsUpdate = true;

  const roughnessMap = new THREE.DataTexture(rgh, size, size, THREE.RGBAFormat);
  roughnessMap.wrapS = THREE.RepeatWrapping;
  roughnessMap.wrapT = THREE.RepeatWrapping;
  roughnessMap.magFilter = THREE.LinearFilter;
  roughnessMap.minFilter = THREE.LinearMipmapLinearFilter;
  roughnessMap.generateMipmaps = true;
  roughnessMap.needsUpdate = true;

  return { map, roughnessMap };
}

// ============================================================================
// 3. Muestreo del perímetro de rectángulo redondeado (antihorario)
// ============================================================================
function sampleRoundedRect(w, d, r, segsCorner = 8, segsStraight = 6) {
  const hw = w * 0.5;
  const hd = d * 0.5;
  const cr = Math.min(r, hw - 1, hd - 1);
  const pts = [];

  // 4 esquinas en sentido antihorario: (+,+), (-,+), (-,-), (+,-)
  const pushLine = (x0, y0, x1, y1, nx, ny, n) => {
    for (let i = 0; i < n; i++) {
      const t = i / n;
      pts.push({ x: x0 + (x1 - x0) * t, y: y0 + (y1 - y0) * t, nx, ny });
    }
  };
  const pushArc = (cx, cy, a0, a1, n) => {
    for (let i = 0; i < n; i++) {
      const a = a0 + ((a1 - a0) * i) / n;
      const ca = Math.cos(a);
      const sa = Math.sin(a);
      pts.push({ x: cx + ca * cr, y: cy + sa * cr, nx: ca, ny: sa });
    }
  };

  // Derecha (+X) subiendo
  pushLine(hw, -hd + cr, hw, hd - cr, 1, 0, segsStraight);
  // Esquina (+X, +Y)
  pushArc(hw - cr, hd - cr, 0, Math.PI * 0.5, segsCorner);
  // Fondo (+Y) hacia la izquierda
  pushLine(hw - cr, hd, -hw + cr, hd, 0, 1, segsStraight);
  // Esquina (-X, +Y)
  pushArc(-hw + cr, hd - cr, Math.PI * 0.5, Math.PI, segsCorner);
  // Izquierda (-X) bajando
  pushLine(-hw, hd - cr, -hw, -hd + cr, -1, 0, segsStraight);
  // Esquina (-X, -Y)
  pushArc(-hw + cr, -hd + cr, Math.PI, Math.PI * 1.5, segsCorner);
  // Frente (-Y) hacia la derecha
  pushLine(-hw + cr, -hd, hw - cr, -hd, 0, -1, segsStraight);
  // Esquina (+X, -Y)
  pushArc(hw - cr, -hd + cr, Math.PI * 1.5, Math.PI * 2, segsCorner);

  return pts;
}

/**
 * Construye una superficie cerrada en anillo a partir de una lista de anillos 3D
 * (cada anillo tiene la misma cantidad de vértices).
 * orientOutward = false => orienta normales hacia el interior/arriba del seno.
 */
function buildLoftMesh(rings, uTile = 1.0, flipWinding = false) {
  const nRings = rings.length;
  const nPerim = rings[0].length;
  const pos = [];
  const uv = [];
  const idx = [];

  for (let ir = 0; ir < nRings; ir++) {
    const ring = rings[ir];
    const v = ir / (nRings - 1);
    for (let ip = 0; ip <= nPerim; ip++) {
      const p = ring[ip % nPerim];
      pos.push(p.x, p.y, p.z);
      uv.push((ip / nPerim) * uTile, v);
    }
  }

  const stride = nPerim + 1;
  for (let ir = 0; ir < nRings - 1; ir++) {
    for (let ip = 0; ip < nPerim; ip++) {
      const a = ir * stride + ip;
      const b = a + 1;
      const c = (ir + 1) * stride + ip + 1;
      const d = (ir + 1) * stride + ip;
      if (flipWinding) {
        idx.push(a, c, b, a, d, c);
      } else {
        idx.push(a, b, c, a, c, d);
      }
    }
  }

  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}

// ============================================================================
// 4. Construcción del seno hueco con borde fino, esquinas y fondo redondeados
// ============================================================================
const perim = sampleRoundedRect(BOWL_W, BOWL_D, CORNER_R, 10, 6);

// Estaciones del perfil interior (recorrido: borde ext. inf -> labio ext. -> borde plano ->
// hombro redondeado -> pared ligeramente inclinada -> media caña del fondo -> boca del desagüe)
// o = desplazamiento radial respecto a la pared nominal (positivo hacia fuera, negativo hacia dentro)
const profile = [
  // Canto exterior enrollado hacia abajo
  { o: FLANGE_W, z: -0.2 },
  { o: FLANGE_W, z: 0.7 },
  { o: FLANGE_W - 0.8, z: 1.6 },
  { o: FLANGE_W - 2.4, z: RIM_Z },
  // Reborde superior plano fino con leve chaflán de drenaje
  { o: 6.0, z: RIM_Z },
  // Hombro interior redondeado (radio ~5 mm)
  { o: 3.2, z: 1.5 },
  { o: 1.0, z: 0.2 },
  { o: -0.5, z: -2.0 },
  { o: -1.4, z: -5.2 },
  // Pared interior vertical con leve salida (se estrecha 9 mm al fondo)
  { o: -4.2, z: -58.0 },
  { o: -7.2, z: -115.0 },
  { o: -9.5, z: -152.0 },
  // Media caña inferior (radio ~22 mm) hasta el fondo con pendiente hacia el desagüe
  { o: -11.0, z: -160.5 },
  { o: -14.2, z: -167.2 },
  { o: -19.2, z: -172.0 },
  { o: -25.8, z: -174.8 },
  { o: -32.5, z: FLOOR_EDGE_Z },
];

// Añadimos anillos que convergen hacia el círculo del desagüe (DRAIN_R = 45 mm)
// Con pendiente continua de -176 mm hasta -182 mm en el borde del desagüe
function makeInnerRings() {
  const rings = [];
  for (const st of profile) {
    rings.push(
      perim.map((p) => ({
        x: p.x + p.nx * st.o,
        y: p.y + p.ny * st.o,
        z: st.z,
      }))
    );
  }

  // Anillo base de inicio del fondo (t = 0) y transición suave al círculo del desagüe (t = 1)
  const edgeRing = rings[rings.length - 1];
  const nInterp = 5;
  for (let k = 1; k <= nInterp; k++) {
    const t = k / nInterp;
    // Ligera caída real hacia el centro (suave en esquinas, más marcada cerca del desagüe)
    const zDrop = FLOOR_EDGE_Z + (FLOOR_DRAIN_Z - FLOOR_EDGE_Z) * Math.pow(t, 1.15);
    const ring = edgeRing.map((ep) => {
      const dx = ep.x - DRAIN_X;
      const dy = ep.y - DRAIN_Y;
      const dist = Math.max(1e-4, Math.hypot(dx, dy));
      const tx = DRAIN_X + (dx / dist) * (DRAIN_R + 0.3);
      const ty = DRAIN_Y + (dy / dist) * (DRAIN_R + 0.3);
      return {
        x: ep.x + (tx - ep.x) * t,
        y: ep.y + (ty - ep.y) * t,
        z: zDrop,
      };
    });
    rings.push(ring);
  }

  // Labio hundido para el asiento de la válvula de desagüe
  const lipRing = rings[rings.length - 1];
  rings.push(
    lipRing.map((p) => {
      const dx = p.x - DRAIN_X;
      const dy = p.y - DRAIN_Y;
      const dist = Math.max(1e-4, Math.hypot(dx, dy));
      return {
        x: DRAIN_X + (dx / dist) * (DRAIN_R - 1.5),
        y: DRAIN_Y + (dy / dist) * (DRAIN_R - 1.5),
        z: FLOOR_DRAIN_Z - 3.5,
      };
    })
  );

  return rings;
}

// Carcasa exterior (espesor real de chapa ~2.2 mm, para que por debajo también se vea sólido)
function makeOuterRings() {
  const outerProfile = [
    { o: FLANGE_W, z: -0.2 },
    { o: FLANGE_W - 2.0, z: -0.2 },
    { o: 2.2, z: -0.2 },
    { o: 1.5, z: -5.2 },
    { o: -1.4, z: -58.0 },
    { o: -4.4, z: -115.0 },
    { o: -6.8, z: -153.0 },
    { o: -8.6, z: -162.0 },
    { o: -12.0, z: -169.0 },
    { o: -17.5, z: -174.2 },
    { o: -25.0, z: -177.2 },
    { o: -32.0, z: FLOOR_EDGE_Z - RIM_T },
  ];

  const rings = [];
  for (const st of outerProfile) {
    rings.push(
      perim.map((p) => ({
        x: p.x + p.nx * st.o,
        y: p.y + p.ny * st.o,
        z: st.z,
      }))
    );
  }
  const edgeRing = rings[rings.length - 1];
  rings.push(
    edgeRing.map((ep) => {
      const dx = ep.x - DRAIN_X;
      const dy = ep.y - DRAIN_Y;
      const dist = Math.max(1e-4, Math.hypot(dx, dy));
      return {
        x: DRAIN_X + (dx / dist) * DRAIN_R,
        y: DRAIN_Y + (dy / dist) * DRAIN_R,
        z: FLOOR_DRAIN_Z - RIM_T - 2.0,
      };
    })
  );
  return rings;
}

// ============================================================================
// 5. Materiales
// ============================================================================
const tSteel = crearAceroSatinado(256);

const mats = {
  acero: new THREE.MeshStandardMaterial({
    name: "acero_satinado",
    map: tSteel.map,
    roughnessMap: tSteel.roughnessMap,
    roughness: 1.0,
    metalness: 0.88,
  }),
  goma: new THREE.MeshStandardMaterial({
    name: "junta_goma",
    color: 0x202327,
    roughness: 0.92,
    metalness: 0.03,
  }),
  cavidad: new THREE.MeshStandardMaterial({
    name: "fondo_desague",
    color: 0x15171b,
    roughness: 0.95,
    metalness: 0.06,
  }),
  cesta: new THREE.MeshStandardMaterial({
    name: "cesta_desague",
    color: 0xbac0c7,
    roughness: 0.30,
    metalness: 0.90,
  }),
};

// ============================================================================
// 6. Ensamblado
// ============================================================================
const col = crearColector();

// 6.1 Seno hueco (cara interior/borde mirando hacia arriba e interior del seno)
// Con perímetro antihorario (CCW) moviéndose hacia abajo, (b-a) apunta CCW y (d-a) apunta abajo/adentro:
// cross(CCW, down/in) = UP/INWARD! => flipWinding = false
col.add(mats.acero, buildLoftMesh(makeInnerRings(), 4.0, false));

// 6.2 Carcasa exterior de la chapa (normales hacia fuera/abajo)
col.add(mats.acero, buildLoftMesh(makeOuterRings(), 4.0, true));

// 6.3 Junta oscura de sellado bajo el perímetro del borde (z = -0.6..0.0)
const gasketRings = [
  perim.map((p) => ({ x: p.x + p.nx * (FLANGE_W - 0.5), y: p.y + p.ny * (FLANGE_W - 0.5), z: -0.6 })),
  perim.map((p) => ({ x: p.x + p.nx * (FLANGE_W - 0.5), y: p.y + p.ny * (FLANGE_W - 0.5), z: 0.05 })),
  perim.map((p) => ({ x: p.x + p.nx * (FLANGE_W - 6.0), y: p.y + p.ny * (FLANGE_W - 6.0), z: 0.05 })),
  perim.map((p) => ({ x: p.x + p.nx * (FLANGE_W - 6.0), y: p.y + p.ny * (FLANGE_W - 6.0), z: -0.6 })),
];
col.add(mats.goma, buildLoftMesh(gasketRings, 2.0, false));

// 6.4 Válvula de desagüe y cesta con agujeros reales (bajo el fondo, dentro de z >= -205)
// Cazoleta inferior del sumidero (z = -202..-184)
const sumpPts = [
  [0, -201.5],
  [DRAIN_R - 4.0, -201.5],
  [DRAIN_R - 2.0, -199.0],
  [DRAIN_R - 1.5, FLOOR_DRAIN_Z - 1.0],
  [DRAIN_R + 1.5, FLOOR_DRAIN_Z - 1.0],
  [DRAIN_R + 1.5, -203.0],
  [0, -203.0],
];
const sumpGeo = revolucionZ(sumpPts, 36);
sumpGeo.translate(DRAIN_X, DRAIN_Y, 0);
col.add(mats.cavidad, sumpGeo);

// Fondo oscuro interior del desagüe (para que los agujeros de la cesta se vean profundos!)
const darkBottom = cilindro(DRAIN_R - 3.5, DRAIN_R - 3.5, 1.5, "z", 32);
darkBottom.translate(DRAIN_X, DRAIN_Y, -197.0);
col.add(mats.cavidad, darkBottom);

// Aro biselado inoxidable exterior del desagüe (Ø90 mm), asentado limpio sobre el fondo
const drainFlangePts = [
  [DRAIN_R - 6.5, FLOOR_DRAIN_Z - 5.5],
  [DRAIN_R - 6.5, FLOOR_DRAIN_Z - 2.6],
  [DRAIN_R - 4.8, FLOOR_DRAIN_Z - 0.9],
  [DRAIN_R - 0.8, FLOOR_DRAIN_Z + 0.25],
  [DRAIN_R + 2.6, FLOOR_DRAIN_Z + 0.35],
  [DRAIN_R + 3.2, FLOOR_DRAIN_Z - 0.3],
  [DRAIN_R - 6.5, FLOOR_DRAIN_Z - 5.5],
];
const drainFlange = revolucionZ(drainFlangePts, 36);
drainFlange.translate(DRAIN_X, DRAIN_Y, 0);
col.add(mats.cesta, drainFlange);

// Cesta coladora CON AGUJEROS REALES (usamos ExtrudeGeometry con Shape + holes!)
const basketShape = new THREE.Shape();
const BASKET_R = DRAIN_R - 7.0; // 38 mm
basketShape.absarc(0, 0, BASKET_R, 0, Math.PI * 2, false);

// Corona exterior de 12 ranuras radiales reales
const nOuterSlots = 12;
for (let i = 0; i < nOuterSlots; i++) {
  const a = (i / nOuterSlots) * Math.PI * 2;
  const slot = new THREE.Path();
  const r1 = 20.5;
  const r2 = 31.5;
  const da = 0.13;
  slot.absarc(Math.cos(a) * r1, Math.sin(a) * r1, 2.2, a + Math.PI / 2, a - Math.PI / 2, true);
  slot.lineTo(Math.cos(a - da) * r2, Math.sin(a - da) * r2);
  slot.absarc(Math.cos(a) * r2, Math.sin(a) * r2, 2.6, a - Math.PI / 2, a + Math.PI / 2, false);
  slot.closePath();
  basketShape.holes.push(slot);
}

// Corona interior de 6 agujeros redondos reales
for (let i = 0; i < 6; i++) {
  const a = (i / 6) * Math.PI * 2 + Math.PI / 6;
  const hole = new THREE.Path();
  hole.absarc(Math.cos(a) * 12.2, Math.sin(a) * 12.2, 2.8, 0, Math.PI * 2, true);
  basketShape.holes.push(hole);
}

const basketGeo = new THREE.ExtrudeGeometry(basketShape, {
  depth: 2.2,
  bevelEnabled: false,
  curveSegments: 8,
});
basketGeo.translate(DRAIN_X, DRAIN_Y, FLOOR_DRAIN_Z - 6.6);
col.add(mats.cesta, basketGeo);

// Pared lateral de la cesta (une la cesta perforada con el aro del desagüe)
const basketWallPts = [
  [BASKET_R - 0.5, FLOOR_DRAIN_Z - 6.6],
  [BASKET_R + 1.0, FLOOR_DRAIN_Z - 6.6],
  [BASKET_R + 1.2, FLOOR_DRAIN_Z - 2.6],
  [BASKET_R - 0.2, FLOOR_DRAIN_Z - 2.6],
  [BASKET_R - 0.5, FLOOR_DRAIN_Z - 6.6],
];
const basketWall = revolucionZ(basketWallPts, 32);
basketWall.translate(DRAIN_X, DRAIN_Y, 0);
col.add(mats.cesta, basketWall);

// Pomo central metálico de la cesta con su vástago
const pinPts = [
  [0, FLOOR_DRAIN_Z - 6.0],
  [2.4, FLOOR_DRAIN_Z - 6.0],
  [2.4, FLOOR_DRAIN_Z - 0.2],
  [4.8, FLOOR_DRAIN_Z + 0.5],
  [5.4, FLOOR_DRAIN_Z + 2.0],
  [4.2, FLOOR_DRAIN_Z + 3.2],
  [0, FLOOR_DRAIN_Z + 3.5],
];
const pinGeo = revolucionZ(pinPts, 20);
pinGeo.translate(DRAIN_X, DRAIN_Y, 0);
col.add(mats.cesta, pinGeo);

// Pequeño rebosadero rectangular redondeado en la pared trasera (+Y), inclinado con la pared
const ovY = BOWL_D * 0.5 - 3.2;
const ovZ = -34.0;
const wallTilt = -Math.atan2(8.1, 146.8); // sigue la caída leve de la pared trasera
const ovFrame = cajaRedondeada(48.0, 2.8, 16.0, 1.1, 2);
ovFrame.rotateX(wallTilt);
ovFrame.translate(0, ovY, ovZ);
col.add(mats.cesta, ovFrame);
for (let i = -3; i <= 3; i++) {
  const slot = new THREE.BoxGeometry(2.6, 3.0, 9.8);
  slot.rotateX(wallTilt);
  slot.translate(i * 5.4, ovY - 0.35, ovZ);
  col.add(mats.cavidad, slot);
}

// ============================================================================
// 7. Exportación
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 1024 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);