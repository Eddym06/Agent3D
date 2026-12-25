// objetos/curtains/modelo.mjs
// Par de cortinas de lino natural abiertas, con pliegues verticales profundos e
// irregulares que se abren hacia abajo, dobladillo cosido, ondas arriba, barra
// de latón mate con remates, 3 soportes de pared y anillas.
// Ambas caras modeladas con grosor real (tela con peso).
// Unidades: mm. +Z arriba. Cara trasera en y=0, z=0 a media altura, mira a -Y.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
  cilindro,
  hash2,
} from "../../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(__dirname, "ficha.json"), "utf8"));
const OUT_GLB = join(__dirname, "modelo.glb");

// ============================================================================
// 1. Cotas (ficha.json)
// ============================================================================
const [ROD_LEN, ROD_D] = FICHA.medidas.barra; // [2500, 28]
const ROD_R = ROD_D * 0.5; // 14 mm
const [PANEL_W, PANEL_H_REF] = FICHA.medidas.cada_cortina; // [480, 2350]
const GAP_CENTER = FICHA.medidas.hueco_central; // 1450

const ROD_Y = -98.0; // eje de la barra separado de la pared (y=0)
const ROD_Z = 1164.0; // centro de la barra (anillas caben dentro de z=1200)
const CURTAIN_TOP_Z = 1146.0; // borde superior agarrado directamente por las pinzas
const CURTAIN_BOT_Z = -1192.0; // longitud 2338 mm, dentro de z=-1200
const CURTAIN_H = CURTAIN_TOP_Z - CURTAIN_BOT_Z; // 2338 mm

// ============================================================================
// 2. Ruido suave para irregularidad orgánica en tela
// ============================================================================
function vnoise(x, y) {
  const xi = Math.floor(x);
  const yi = Math.floor(y);
  const xf = x - xi;
  const yf = y - yi;
  const u = xf * xf * (3 - 2 * xf);
  const v = yf * yf * (3 - 2 * yf);
  const a = hash2(xi, yi);
  const b = hash2(xi + 1, yi);
  const c = hash2(xi, yi + 1);
  const d = hash2(xi + 1, yi + 1);
  return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v;
}

// ============================================================================
// 3. Texturas procedurales: lino natural con trama irregular y latón cepillado
// ============================================================================
function crearLinoNatural(size = 256) {
  const alb = new Uint8Array(size * size * 4);
  const nrm = new Uint8Array(size * size * 4);
  const hfield = new Float32Array(size * size);

  for (let y = 0; y < size; y++) {
    const weftSlub = (hash2(19, y >> 1) - 0.5) * 0.35;
    for (let x = 0; x < size; x++) {
      const warpSlub = (hash2(x >> 1, 31) - 0.5) * 0.35;
      const w1 = Math.sin(x * 0.92) * 0.5 + 0.5;
      const w2 = Math.sin(y * 0.85) * 0.5 + 0.5;
      const weave = (x + y) % 2 === 0 ? w1 * 0.65 + w2 * 0.35 : w2 * 0.65 + w1 * 0.35;
      const macro = (vnoise(x / 48, y / 48) - 0.5) * 0.28;
      const fiber = (hash2(x, y) - 0.5) * 0.16;

      const h = Math.max(0, Math.min(1, 0.5 + (weave - 0.5) * 0.6 + (weftSlub + warpSlub) * 0.28 + fiber * 0.4));
      hfield[y * size + x] = h;

      // Lino natural cálido (avena/crudo) con slubs ligeramente más oscuros y claros
      const tone = 0.88 + h * 0.18 + macro * 0.12;
      const i = (y * size + x) * 4;
      alb[i] = Math.max(0, Math.min(255, Math.round(217 * tone)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(205 * tone)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(184 * tone)));
      alb[i + 3] = 255;
    }
  }

  const strength = 1.65;
  for (let y = 0; y < size; y++) {
    const ym = (y - 1 + size) % size;
    const yp = (y + 1) % size;
    for (let x = 0; x < size; x++) {
      const xm = (x - 1 + size) % size;
      const xp = (x + 1) % size;
      const dx = (hfield[y * size + xp] - hfield[y * size + xm]) * strength;
      const dy = (hfield[yp * size + x] - hfield[ym * size + x]) * strength;
      const nx = -dx;
      const ny = -dy;
      const nz = 1.0;
      const inv = 1.0 / Math.hypot(nx, ny, nz);
      const i = (y * size + x) * 4;
      nrm[i] = Math.round((nx * inv * 0.5 + 0.5) * 255);
      nrm[i + 1] = Math.round((ny * inv * 0.5 + 0.5) * 255);
      nrm[i + 2] = Math.round((nz * inv * 0.5 + 0.5) * 255);
      nrm[i + 3] = 255;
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

  const normalMap = new THREE.DataTexture(nrm, size, size, THREE.RGBAFormat);
  normalMap.wrapS = THREE.RepeatWrapping;
  normalMap.wrapT = THREE.RepeatWrapping;
  normalMap.magFilter = THREE.LinearFilter;
  normalMap.minFilter = THREE.LinearMipmapLinearFilter;
  normalMap.generateMipmaps = true;
  normalMap.needsUpdate = true;

  return { map, normalMap };
}

function crearLatonMate(size = 96) {
  const alb = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const streak = (hash2(11, y) - 0.5) * 10;
    for (let x = 0; x < size; x++) {
      const fine = (hash2(x, y) - 0.5) * 4;
      const v = streak + fine;
      const i = (y * size + x) * 4;
      alb[i] = Math.max(0, Math.min(255, Math.round(196 + v)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(166 + v * 0.85)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(108 + v * 0.6)));
      alb[i + 3] = 255;
    }
  }
  const map = new THREE.DataTexture(alb, size, size, THREE.RGBAFormat);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.RepeatWrapping;
  map.needsUpdate = true;
  return map;
}

// ============================================================================
// 4. Geometría de cada paño de lino (pliegues irregulares + dos caras reales)
// ============================================================================
function buildCurtainPanel(side, seed, nu = 52, nv = 38) {
  // side = -1 (izquierda) o +1 (derecha)
  const innerTopX = side * (GAP_CENTER * 0.5); // ±725
  const outerTopX = side * (GAP_CENTER * 0.5 + PANEL_W); // ±1205

  // Perfiles de pliegues irregulares (no son senos perfectos: 5 crestas con fase/amplitud propia)
  const numPleats = 4.6;
  const pleatOffsets = [];
  for (let k = 0; k < 8; k++) {
    pleatOffsets.push({
      amp: 0.72 + hash2(k * 7 + seed, 1) * 0.56,
      phase: (hash2(k * 13 + seed, 5) - 0.5) * 0.7,
      shift: (hash2(k * 19 + seed, 9) - 0.5) * 0.25,
    });
  }

  function samplePoint(u, v) {
    // u = 0 (borde interior cerca del hueco) -> 1 (borde exterior)
    // v = 0 (arriba, bajo la anilla) -> 1 (abajo, rozando el suelo)
    const drop = Math.pow(v, 0.92);

    // La tela se abre y relaja suavemente hacia abajo (más ancha abajo que arriba)
    const spreadInner = -side * (18 * Math.pow(v, 1.3) + 7 * vnoise(v * 2.8 + seed, 1.7));
    const spreadOuter = side * (52 * Math.pow(v, 1.2) + 15 * (vnoise(v * 2.5 + seed, 5.1) - 0.3));
    const xBase = (innerTopX + spreadInner) * (1 - u) + (outerTopX + spreadOuter) * u;

    // Deformación suave y CONTINUA (sin saltos discretos!) para pliegues de lino real
    const warpU =
      u * numPleats +
      0.26 * Math.sin(u * Math.PI * 1.9 + v * 1.3 + seed * 1.1) +
      0.16 * Math.sin(u * Math.PI * 3.7 - v * 0.9 + seed * 2.4) +
      0.18 * (vnoise(u * 3.8 + seed, v * 1.8) - 0.5) * (0.45 + 0.85 * v);

    // Envolvente continua de amplitud (ningún salto entre pliegues vecinos)
    const ampMod =
      0.88 +
      0.26 * Math.sin(u * Math.PI * 2.3 + seed * 0.8 + v * 0.7) +
      0.18 * (vnoise(u * 2.7 + seed * 1.7, v * 1.4 + 3.2) - 0.5);

    // Forma redondeada y pesada del pliegue (sin picos de acordeón)
    const wave =
      Math.cos(warpU * Math.PI * 2) * 0.88 +
      Math.sin(warpU * Math.PI * 2 * 2 + 0.45) * 0.14;

    // Profundidad de pliegue: ~42 mm arriba, abriéndose y cayendo hasta ~74 mm abajo
    const depthAmp = (42 + 32 * Math.pow(v, 0.82)) * ampMod;

    // Curva vertical suave (el borde inferior se adelanta/cae con peso)
    const swayY = (vnoise(u * 2.6 + seed, v * 1.6 + 3.0) - 0.5) * 20 * v;
    const xGather =
      Math.sin(warpU * Math.PI * 2) * (9 + 11 * v) * side * (0.6 - Math.abs(u - 0.5) * 0.35);

    const x = xBase + xGather;
    // Clamp suave de Y dentro de [-184, -4] (pared en y=0, límite -190)
    const yRaw = ROD_Y + wave * depthAmp * 0.76 + swayY - 8 * drop;
    const y = Math.max(-184.0, Math.min(-6.0, yRaw));

    // Onda en la parte superior bajo las anillas + ligero alabeo natural en el dobladillo
    const headerWave = (1 - smoothstep01(v, 0.0, 0.14)) * (wave * 4.0 - 1.0);
    const hemWave = smoothstep01(v, 0.85, 1.0) * (vnoise(u * 5.0 + seed, 9.2) - 0.5) * 9.0;
    const z = CURTAIN_TOP_Z - v * CURTAIN_H + headerWave + hemWave;

    // Dobladillo inferior más grueso (últimos ~65 mm)
    const hemThick = v > 0.962 ? 2.8 : 0.0;
    const topBandThick = v < 0.035 ? 2.2 : 0.0;
    const halfThick = 1.9 + hemThick + topBandThick;

    return { x, y, z, halfThick };
  }

  function smoothstep01(x, a, b) {
    const t = Math.max(0, Math.min(1, (x - a) / (b - a)));
    return t * t * (3 - 2 * t);
  }

  const row = nu + 1;
  const frontCount = (nu + 1) * (nv + 1);
  const pos = [];
  const uv = [];
  const idx = [];

  // Muestreamos la superficie media
  const grid = new Array(frontCount);
  for (let iv = 0; iv <= nv; iv++) {
    const v = iv / nv;
    for (let iu = 0; iu <= nu; iu++) {
      const u = iu / nu;
      grid[iv * row + iu] = samplePoint(u, v);
    }
  }

  // Normales suaves para separar cara frontal y trasera con grosor real
  const normals = new Array(frontCount);
  for (let iv = 0; iv <= nv; iv++) {
    for (let iu = 0; iu <= nu; iu++) {
      const pL = grid[iv * row + Math.max(0, iu - 1)];
      const pR = grid[iv * row + Math.min(nu, iu + 1)];
      const pU = grid[Math.max(0, iv - 1) * row + iu];
      const pD = grid[Math.min(nv, iv + 1) * row + iu];
      const tx = new THREE.Vector3(pR.x - pL.x, pR.y - pL.y, pR.z - pL.z);
      const tz = new THREE.Vector3(pD.x - pU.x, pD.y - pU.y, pD.z - pU.z);
      const n = new THREE.Vector3().crossVectors(tx, tz).normalize();
      // Garantizamos que la "cara frontal" mire hacia -Y
      if (n.y > 0) n.negate();
      normals[iv * row + iu] = n;
    }
  }

  // Vértices frontales (0..frontCount-1)
  for (let iv = 0; iv <= nv; iv++) {
    const v = iv / nv;
    for (let iu = 0; iu <= nu; iu++) {
      const u = iu / nu;
      const k = iv * row + iu;
      const p = grid[k];
      const n = normals[k];
      pos.push(p.x + n.x * p.halfThick, Math.max(-186, Math.min(-3, p.y + n.y * p.halfThick)), p.z + n.z * p.halfThick);
      uv.push(u * 3.8, v * 9.0);
    }
  }

  // Vértices traseros (frontCount..2*frontCount-1)
  for (let iv = 0; iv <= nv; iv++) {
    const v = iv / nv;
    for (let iu = 0; iu <= nu; iu++) {
      const u = iu / nu;
      const k = iv * row + iu;
      const p = grid[k];
      const n = normals[k];
      pos.push(p.x - n.x * p.halfThick, Math.max(-186, Math.min(-3, p.y - n.y * p.halfThick)), p.z - n.z * p.halfThick);
      uv.push(u * 3.8, v * 9.0);
    }
  }

  // Triángulos cara frontal
  for (let iv = 0; iv < nv; iv++) {
    for (let iu = 0; iu < nu; iu++) {
      const a = iv * row + iu;
      const b = a + 1;
      const c = (iv + 1) * row + iu + 1;
      const d = (iv + 1) * row + iu;
      // Determinar orientación respecto a la normal deseada (hacia -Y)
      if (side > 0) idx.push(a, c, b, a, d, c);
      else idx.push(a, b, c, a, c, d);
    }
  }

  // Triángulos cara trasera (inversa)
  for (let iv = 0; iv < nv; iv++) {
    for (let iu = 0; iu < nu; iu++) {
      const a = frontCount + iv * row + iu;
      const b = a + 1;
      const c = frontCount + (iv + 1) * row + iu + 1;
      const d = frontCount + (iv + 1) * row + iu;
      if (side > 0) idx.push(a, b, c, a, c, d);
      else idx.push(a, c, b, a, d, c);
    }
  }

  // Costuras/cantos laterales, superior e inferior cerrando la tela
  function addStrip(i0, i1, flip) {
    const f0 = i0;
    const f1 = i1;
    const b0 = frontCount + i0;
    const b1 = frontCount + i1;
    if (flip) idx.push(f0, b1, f1, f0, b0, b1);
    else idx.push(f0, f1, b1, f0, b1, b0);
  }
  for (let iu = 0; iu < nu; iu++) {
    addStrip(iu, iu + 1, side < 0); // arriba
    addStrip(nv * row + iu, nv * row + iu + 1, side > 0); // abajo
  }
  for (let iv = 0; iv < nv; iv++) {
    addStrip(iv * row, (iv + 1) * row, side > 0); // borde interior
    addStrip(iv * row + nu, (iv + 1) * row + nu, side < 0); // borde exterior
  }

  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}

// ============================================================================
// 5. Materiales y ensamblado
// ============================================================================
const tLinen = crearLinoNatural(256);
const tBrass = crearLatonMate(96);

const mats = {
  lino: new THREE.MeshStandardMaterial({
    name: "lino_natural",
    map: tLinen.map,
    normalMap: tLinen.normalMap,
    normalScale: new THREE.Vector2(0.55, 0.55),
    roughness: 0.92,
    metalness: 0.0,
    side: THREE.DoubleSide,
  }),
  laton: new THREE.MeshStandardMaterial({
    name: "laton_mate",
    map: tBrass,
    roughness: 0.34,
    metalness: 0.86,
  }),
};

const col = crearColector();

// 5.1 Dos paños de lino natural (con semillas distintas para asimetría real)
col.add(mats.lino, buildCurtainPanel(-1, 3, 52, 36));
col.add(mats.lino, buildCurtainPanel(1, 17, 52, 36));

// 5.2 Barra de latón mate (2500 mm, Ø28 mm)
const rod = cilindro(ROD_R, ROD_R, ROD_LEN, "x", 24);
rod.translate(0, ROD_Y, ROD_Z);
col.add(mats.laton, rod);

// Remates torneados en ambos extremos (llegan a ±1286 mm, dentro de ±1290)
const finialPts = [
  [0, 0],
  [ROD_R + 1.5, 0],
  [ROD_R + 2.5, 5],
  [ROD_R - 2.0, 9],
  [ROD_R + 8.5, 19],
  [ROD_R + 9.0, 25],
  [ROD_R + 3.5, 32],
  [0, 35],
];
for (const sx of [-1, 1]) {
  const finial = revolucionZ(finialPts, 20);
  finial.rotateY(sx > 0 ? Math.PI / 2 : -Math.PI / 2);
  finial.translate(sx * (ROD_LEN * 0.5 - 1), ROD_Y, ROD_Z);
  col.add(mats.laton, finial);
}

// 5.3 Soportes de pared en latón (izquierda, centro y derecha)
for (const bx of [-1218, 0, 1218]) {
  // Roseta circular a ras de pared (y = 0)
  const plate = cilindro(25, 23, 7, "y", 20);
  plate.translate(bx, -3.5, ROD_Z);
  col.add(mats.laton, plate);

  // Brazo cilíndrico desde la pared hasta el eje de la barra
  const arm = cilindro(7.2, 6.2, Math.abs(ROD_Y) - 4, "y", 14);
  arm.translate(bx, ROD_Y * 0.5 - 2, ROD_Z);
  col.add(mats.laton, arm);

  // Anillo/abrazo que sujeta la barra
  const cradle = new THREE.TorusGeometry(ROD_R + 2.8, 3.8, 10, 18);
  cradle.rotateY(Math.PI / 2);
  cradle.translate(bx, ROD_Y, ROD_Z);
  col.add(mats.laton, cradle);
}

// 5.4 Anillas de latón (9 por paño) + pequeña pinza vertical hacia la cabecera de tela
for (const side of [-1, 1]) {
  const innerX = side * (GAP_CENTER * 0.5 + 14);
  const outerX = side * (GAP_CENTER * 0.5 + PANEL_W - 14);
  const count = 9;
  for (let i = 0; i < count; i++) {
    const t = i / (count - 1);
    const rx = innerX * (1 - t) + outerX * t + (hash2(i * 7 + (side > 0 ? 1 : 9), 2) - 0.5) * 6.0;
    const ring = new THREE.TorusGeometry(21.5, 3.0, 8, 18);
    ring.rotateY(Math.PI / 2);
    ring.translate(rx, ROD_Y, ROD_Z);
    col.add(mats.laton, ring);

    // Enganche corto desde la parte inferior de la anilla al lino
    const clip = cilindro(2.8, 3.2, 18, "z", 8);
    clip.translate(rx, ROD_Y, ROD_Z - 24);
    col.add(mats.laton, clip);
  }
}

// ============================================================================
// 6. Exportación
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 1024 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);
