// objetos/mug/modelo.mjs
// Taza de cerámica gris azulada con esmalte satinado, base de gres sin esmaltar,
// asa ergonómica fundida al cuerpo y café con anillo de crema.
// Unidades: milímetros (mm). +Z arriba. Asa hacia +X. Origen en (0, 0, 0) sobre la mesa.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  hash2,
} from "../../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(__dirname, "ficha.json"), "utf8"));
const OUT_GLB = join(__dirname, "modelo.glb");

// ============================================================================
// 1. Cotas (ficha.json)
// ============================================================================
const DIAM = FICHA.medidas.diametro; // 84
const R_OUT = DIAM / 2; // 42
const HIGH = FICHA.medidas.alto; // 95
const WALL = FICHA.medidas.pared; // 4
const R_IN = R_OUT - WALL; // 38
const TOTAL_W = FICHA.medidas.ancho_con_asa; // 118 -> x = -42 .. +76
const COFFEE_Z = FICHA.medidas.nivel_cafe; // 78
const HANDLE_OUT_X = -R_OUT + TOTAL_W; // +76 mm (exterior del asa)
const FOOT_GLAZE_Z = 10.5; // transición suave de base piedra a esmalte gris azulado

// ============================================================================
// 2. Utilidades de textura procedural sutil (ruido suave en mosaico)
// ============================================================================
function smoothNoise(u, v, freqX, freqY, seed = 0) {
  const x = u * freqX;
  const y = v * freqY;
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const fx = x - ix;
  const fy = y - iy;
  const sx = fx * fx * (3 - 2 * fx);
  const sy = fy * fy * (3 - 2 * fy);
  const wrap = (a, f) => ((a % f) + f) % f;
  const a00 = hash2(wrap(ix, freqX) + seed * 13, wrap(iy, freqY) + seed * 7);
  const a10 = hash2(wrap(ix + 1, freqX) + seed * 13, wrap(iy, freqY) + seed * 7);
  const a01 = hash2(wrap(ix, freqX) + seed * 13, wrap(iy + 1, freqY) + seed * 7);
  const a11 = hash2(wrap(ix + 1, freqX) + seed * 13, wrap(iy + 1, freqY) + seed * 7);
  const top = a00 + (a10 - a00) * sx;
  const bot = a01 + (a11 - a01) * sx;
  return top + (bot - top) * sy;
}

function fbmTile(u, v, seed = 0) {
  return (
    smoothNoise(u, v, 4, 4, seed) * 0.45 +
    smoothNoise(u, v, 8, 8, seed + 1) * 0.30 +
    smoothNoise(u, v, 16, 16, seed + 2) * 0.16 +
    smoothNoise(u, v, 32, 32, seed + 3) * 0.09
  );
}

function makeTexture(data, w, h, srgb = true) {
  const tex = new THREE.DataTexture(data, w, h, THREE.RGBAFormat);
  if (srgb) tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  return tex;
}

// Cerámica gris azulada satinada con ligera variación de esmalte (bandas de torno)
function crearTexturasCeramica(w = 512, h = 256) {
  const alb = new Uint8Array(w * h * 4);
  const rgh = new Uint8Array(w * h * 4);
  for (let y = 0; y < h; y++) {
    const v = y / (h - 1);
    // Suave anillo de torno en el esmalte
    const wheel = Math.sin(v * Math.PI * 16) * 0.5 + Math.sin(v * Math.PI * 7 + 1.1) * 0.5;
    // Ligerísimo aclarado en el borde superior (efecto esmalte que fluye)
    const rimTint = Math.pow(Math.max(0, (v - 0.88) / 0.12), 1.6);
    for (let x = 0; x < w; x++) {
      const u = x / w;
      const n = fbmTile(u, v, 11) - 0.5;
      // Motas minerales muy sutiles (evita puntos alargados)
      const speck = hash2(x + 5, y + 17) > 0.9965 ? -10 : 0;
      const delta = n * 14 + wheel * 2.8 + speck;

      // Gris azulado sobrio y cálido (#687b88 aprox.)
      const r = Math.max(0, Math.min(255, Math.round(106 + delta + rimTint * 18)));
      const g = Math.max(0, Math.min(255, Math.round(124 + delta + rimTint * 16)));
      const b = Math.max(0, Math.min(255, Math.round(138 + delta + rimTint * 13)));

      const i = (y * w + x) * 4;
      alb[i] = r;
      alb[i + 1] = g;
      alb[i + 2] = b;
      alb[i + 3] = 255;

      // Esmalte satinado: rugosidad ~0.27..0.37
      const rv = Math.max(64, Math.min(104, Math.round(80 + n * 22 + wheel * 3)));
      rgh[i] = rv;
      rgh[i + 1] = rv;
      rgh[i + 2] = rv;
      rgh[i + 3] = 255;
    }
  }
  return {
    map: makeTexture(alb, w, h, true),
    roughnessMap: makeTexture(rgh, w, h, false),
  };
}

// Gres sin esmaltar color piedra para la base (rugoso y cálido)
function crearTexturasBase(w = 256, h = 128) {
  const alb = new Uint8Array(w * h * 4);
  const rgh = new Uint8Array(w * h * 4);
  for (let y = 0; y < h; y++) {
    const v = y / (h - 1);
    for (let x = 0; x < w; x++) {
      const u = x / w;
      const n = fbmTile(u, v, 37) - 0.5;
      const grit = (hash2(x + 19, y + 71) - 0.5) * 18;
      const speck = hash2(x * 5 + 3, y * 5 + 29) > 0.965 ? -34 : 0;
      const r = Math.max(0, Math.min(255, Math.round(192 + n * 22 + grit * 0.55 + speck)));
      const g = Math.max(0, Math.min(255, Math.round(181 + n * 20 + grit * 0.52 + speck)));
      const b = Math.max(0, Math.min(255, Math.round(166 + n * 18 + grit * 0.48 + speck)));
      const i = (y * w + x) * 4;
      alb[i] = r;
      alb[i + 1] = g;
      alb[i + 2] = b;
      alb[i + 3] = 255;

      // Mate mineral (0.86..0.96)
      const rv = Math.max(216, Math.min(248, Math.round(232 + n * 18 + grit * 0.5)));
      rgh[i] = rv;
      rgh[i + 1] = rv;
      rgh[i + 2] = rv;
      rgh[i + 3] = 255;
    }
  }
  return {
    map: makeTexture(alb, w, h, true),
    roughnessMap: makeTexture(rgh, w, h, false),
  };
}

// Café oscuro con anillo claro de crema en la orilla
function crearTexturaCafe(size = 256) {
  const alb = new Uint8Array(size * size * 4);
  const rgh = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const dy = (y / (size - 1)) * 2 - 1;
    for (let x = 0; x < size; x++) {
      const dx = (x / (size - 1)) * 2 - 1;
      const r = Math.hypot(dx, dy);
      const ang = Math.atan2(dy, dx);
      const u = (ang + Math.PI) / (2 * Math.PI);
      const n = fbmTile(u, Math.min(1, r), 53) - 0.5;
      const fine = (hash2(x + 9, y + 41) - 0.5) * 0.08;

      // Anillo de crema cerca del borde (r = 0.74 .. 0.99)
      const edgeRing =
        Math.exp(-Math.pow((r - 0.90) / 0.10, 2)) * 0.92 +
        Math.exp(-Math.pow((r - 0.80) / 0.12, 2)) * (0.28 + n * 0.45);
      const crema = Math.max(0, Math.min(1, edgeRing + fine * 0.6));

      // Base espresso oscuro (#1c120b) -> crema ámbar cálida (#9c6e42)
      const cr = Math.round(28 + crema * (162 - 28) + n * 10);
      const cg = Math.round(17 + crema * (114 - 17) + n * 8);
      const cb = Math.round(11 + crema * (66 - 11) + n * 5);

      const i = (y * size + x) * 4;
      alb[i] = Math.max(0, Math.min(255, cr));
      alb[i + 1] = Math.max(0, Math.min(255, cg));
      alb[i + 2] = Math.max(0, Math.min(255, cb));
      alb[i + 3] = 255;

      // Líquido brillante en el centro (0.06), crema ligeramente menos brillante (0.28)
      const rv = Math.max(14, Math.min(82, Math.round(16 + crema * 56)));
      rgh[i] = rv;
      rgh[i + 1] = rv;
      rgh[i + 2] = rv;
      rgh[i + 3] = 255;
    }
  }
  const map = makeTexture(alb, size, size, true);
  map.wrapS = THREE.ClampToEdgeWrapping;
  map.wrapT = THREE.ClampToEdgeWrapping;
  const roughnessMap = makeTexture(rgh, size, size, false);
  roughnessMap.wrapS = THREE.ClampToEdgeWrapping;
  roughnessMap.wrapT = THREE.ClampToEdgeWrapping;
  return { map, roughnessMap };
}

// ============================================================================
// 3. Geometría de revolución (cuerpo + base piedra) y asa orgánica fundida
// ============================================================================
function buildLatheZ(pts, radialSegs = 64, { planarBottom = false } = {}) {
  const vecs = pts.map(([r, z]) => new THREE.Vector2(Math.max(0, r), z));
  const geo = new THREE.LatheGeometry(vecs, radialSegs);
  // Rota alrededor de X para llevar Y -> +Z (mantiene orientación derecha)
  geo.rotateX(Math.PI / 2);
  geo.computeVertexNormals();

  // Promedia las normales en la costura radial (phi=0 y phi=2pi) para eliminar la línea vertical
  const nAttr = geo.getAttribute("normal");
  const pCount = pts.length;
  for (let ip = 0; ip < pCount; ip++) {
    const i0 = 0 * pCount + ip;
    const i1 = radialSegs * pCount + ip;
    const nx = nAttr.getX(i0) + nAttr.getX(i1);
    const ny = nAttr.getY(i0) + nAttr.getY(i1);
    const nz = nAttr.getZ(i0) + nAttr.getZ(i1);
    const len = Math.hypot(nx, ny, nz) || 1;
    nAttr.setXYZ(i0, nx / len, ny / len, nz / len);
    nAttr.setXYZ(i1, nx / len, ny / len, nz / len);
  }
  nAttr.needsUpdate = true;

  // Mapeo UV planar en la cara inferior de la base para evitar estiramiento radial en el polo
  if (planarBottom) {
    const pos = geo.getAttribute("position");
    const uv = geo.getAttribute("uv");
    for (let i = 0; i < pos.count; i++) {
      const px = pos.getX(i);
      const py = pos.getY(i);
      const pz = pos.getZ(i);
      if (pz < 2.4 && Math.hypot(px, py) < 31.6) {
        uv.setXY(i, 0.5 + px / 80.0, 0.5 + py / 80.0);
      }
    }
    uv.needsUpdate = true;
  }

  return geo;
}

// Perfil exterior de la base piedra (z = 0 .. FOOT_GLAZE_Z)
// Incluye hueco inferior ligeramente elevado (aro de apoyo en z = 0)
const basePts = [
  [0.0, 2.2],
  [26.0, 2.2],
  [29.5, 1.8],
  [31.0, 0.45],
  [31.8, 0.0], // contacto interior con mesa
  [34.8, 0.0], // aro de apoyo plano en mesa (z=0 exacto)
  [35.6, 0.4],
  [37.2, 2.2],
  [39.0, 5.2],
  [40.4, 8.2],
  [41.05, FOOT_GLAZE_Z - 0.1],
  [40.85, FOOT_GLAZE_Z],
];

// Perfil esmaltado (desde el escalón sutil en FOOT_GLAZE_Z, sube, borde redondeado y baja por dentro)
const glazedPts = [
  [40.82, FOOT_GLAZE_Z - 0.3],
  [41.32, FOOT_GLAZE_Z + 0.15], // sutil labio del esmalte sobre el gres
  [41.55, 15.0],
  [41.88, 28.0],
  [42.0, 48.0],
  [42.0, 74.0],
  [41.92, 87.0],
  [41.78, 91.8],
  [41.45, 93.6],
  [40.75, 94.7],
  [39.95, 95.0], // corona del borde redondeado (4 mm de pared)
  [39.15, 94.7],
  [38.45, 93.6],
  [38.15, 91.8],
  [38.05, 86.0],
  [38.0, 50.0],
  [37.85, 22.0],
  [37.2, 14.0],
  [35.2, 9.2],
  [31.0, 6.8],
  [24.0, 6.0],
  [0.0, 5.9],
];

// Asa ergonómica en sección ovalada achatada con ensanchamiento suave en los arranques
function buildHandleGeometry(tubSegs = 48, radSegs = 22) {
  // Puntos de control en plano XZ (y=0). Empiezan justo dentro de la pared (x ~ 39.8)
  // sin atravesar el interior (r_in = 38.0), salen con elegancia hasta x ~ 70 (borde ext ~ 76)
  const curve = new THREE.CatmullRomCurve3(
    [
      new THREE.Vector3(39.4, 0, 75.5),
      new THREE.Vector3(46.0, 0, 76.2),
      new THREE.Vector3(58.5, 0, 74.8),
      new THREE.Vector3(68.2, 0, 66.5),
      new THREE.Vector3(71.0, 0, 53.0),
      new THREE.Vector3(67.5, 0, 38.0),
      new THREE.Vector3(58.2, 0, 27.6),
      new THREE.Vector3(47.0, 0, 23.0),
      new THREE.Vector3(39.3, 0, 21.8),
    ],
    false,
    "centripetal",
    0.5
  );

  const positions = [];
  const uvs = [];
  const indices = [];

  const upRef = new THREE.Vector3(0, 1, 0); // normal del plano XZ -> eje +Y
  for (let i = 0; i <= tubSegs; i++) {
    const t = i / tubSegs;
    const p = curve.getPoint(t);
    const tangent = curve.getTangent(t).normalize();
    // Normal en el plano XZ perpendicular a la tangente
    const inPlaneN = new THREE.Vector3().crossVectors(upRef, tangent).normalize();

    // Ensanchamiento suave en los dos extremos (t cercano a 0 y 1) para fundirse con la pared
    const endDist = Math.min(t, 1 - t);
    const f = Math.max(0, 1 - endDist / 0.22);
    const flare = f * f * (3 - 2 * f);
    // Sección tipo "cinta" ergonómica: más ancha lateralmente (Y), más fina radialmente
    const halfRadial = 4.6 + flare * 3.0; // espesor en el plano XZ (mm)
    const halfWidth = 7.4 + flare * 2.8; // ancho en Y (mm)

    // Ajuste ligero de inclinación en la unión con el cilindro para abrazar la curvatura
    for (let j = 0; j <= radSegs; j++) {
      const phi = (j / radSegs) * Math.PI * 2;
      const cosP = Math.cos(phi);
      const sinP = Math.sin(phi);
      // Sección ovalada muy suave (sin arista marcada en la raíz)
      const sr = Math.sign(cosP) * Math.pow(Math.abs(cosP), 0.96);
      const sy = Math.sign(sinP) * Math.pow(Math.abs(sinP), 0.96);

      let vx = p.x + inPlaneN.x * (sr * halfRadial);
      let vy = p.y + sy * halfWidth;
      let vz = p.z + inPlaneN.z * (sr * halfRadial);

      // Clamping de seguridad en la raíz para nunca atravesar el interior (r_in = 38.0)
      if (t < 0.08 || t > 0.92) {
        const rXY = Math.hypot(vx, vy);
        if (rXY < R_IN + 1.2) {
          const s = (R_IN + 1.2) / Math.max(0.01, rXY);
          vx *= s;
          vy *= s;
        }
      }

      positions.push(vx, vy, vz);
      uvs.push(j / radSegs, t);
    }
  }

  const ring = radSegs + 1;
  for (let i = 0; i < tubSegs; i++) {
    for (let j = 0; j < radSegs; j++) {
      const a = i * ring + j;
      const b = (i + 1) * ring + j;
      const c = (i + 1) * ring + (j + 1);
      const d = i * ring + (j + 1);
      indices.push(a, d, b, b, d, c);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

// Superficie de café con suave menisco cóncavo en el borde contra la pared cerámica
function buildCoffeeGeometry(radialSegs = 64, rings = 12) {
  const rMax = R_IN + 0.15; // entra 0.15 mm en la pared para evitar rendija
  const positions = [];
  const uvs = [];
  const indices = [];

  for (let ir = 0; ir <= rings; ir++) {
    const f = ir / rings;
    const rad = f * rMax;
    // Menisco capilar sutil subiendo ~0.7 mm en el borde
    const meniscus = Math.pow(f, 8.0) * 0.7;
    const z = COFFEE_Z + meniscus;
    for (let ia = 0; ia <= radialSegs; ia++) {
      const a = (ia / radialSegs) * Math.PI * 2;
      const x = Math.cos(a) * rad;
      const y = Math.sin(a) * rad;
      positions.push(x, y, z);
      uvs.push(0.5 + (Math.cos(a) * f) * 0.5, 0.5 + (Math.sin(a) * f) * 0.5);
    }
  }

  const stride = radialSegs + 1;
  for (let ir = 0; ir < rings; ir++) {
    for (let ia = 0; ia < radialSegs; ia++) {
      const a = ir * stride + ia;
      const b = (ir + 1) * stride + ia;
      const c = (ir + 1) * stride + (ia + 1);
      const d = ir * stride + (ia + 1);
      indices.push(a, b, d, b, c, d);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

// ============================================================================
// 4. Materiales
// ============================================================================
const texCeramica = crearTexturasCeramica(512, 256);
const texBase = crearTexturasBase(256, 128);
const texCafe = crearTexturaCafe(256);

const mats = {
  ceramica: new THREE.MeshStandardMaterial({
    name: "ceramica_satinada",
    map: texCeramica.map,
    roughnessMap: texCeramica.roughnessMap,
    roughness: 1.0,
    metalness: 0.04,
  }),
  basePiedra: new THREE.MeshStandardMaterial({
    name: "base_piedra",
    map: texBase.map,
    roughnessMap: texBase.roughnessMap,
    roughness: 1.0,
    metalness: 0.0,
  }),
  cafe: new THREE.MeshStandardMaterial({
    name: "cafe",
    map: texCafe.map,
    roughnessMap: texCafe.roughnessMap,
    roughness: 1.0,
    metalness: 0.05,
  }),
};

// ============================================================================
// 5. Ensamblado y exportación
// ============================================================================
const col = crearColector();
col.add(mats.basePiedra, buildLatheZ(basePts, 64, { planarBottom: true }));
col.add(mats.ceramica, buildLatheZ(glazedPts, 64));
col.add(mats.ceramica, buildHandleGeometry(48, 24));
col.add(mats.cafe, buildCoffeeGeometry(64, 12));

const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);
