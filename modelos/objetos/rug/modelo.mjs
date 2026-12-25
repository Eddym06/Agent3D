// objetos/rug/modelo.mjs
// Alfombra de lana tejida gruesa (2300 x 1600 x 14 mm), crema cálido con dibujo
// geométrico sobrio en gris azulado y terracota apagada, borde rematado y flecos
// cortos modelados en los dos lados estrechos.
// Unidades: mm. +Z arriba. Origen en el centro de la huella, apoyada en z=0.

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
const [W, D] = FICHA.medidas["tamaño"]; // [2300, 1600]
const THICK = FICHA.medidas.grosor; // 14 mm
const HW = W * 0.5; // 1150
const HD = D * 0.5 - 5.5; // 794.5 (deja sitio al borde rematado dentro de ±805)

// ============================================================================
// 2. Funciones de ruido suave e irregularidad orgánica
// ============================================================================
function smoothstep(a, b, x) {
  const t = Math.max(0, Math.min(1, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
}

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

function fbm(x, y) {
  return (
    vnoise(x, y) * 0.55 +
    vnoise(x * 2.1 + 11.3, y * 2.1 + 4.7) * 0.3 +
    vnoise(x * 4.3 + 27.1, y * 4.3 + 19.2) * 0.15
  );
}

// Irregularidad sutil de los bordes en XY (±2.4 mm)
function edgeWarpX(y) {
  return (fbm(0.5, (y + HD) / 260) - 0.5) * 4.8;
}
function edgeWarpY(x) {
  return (fbm((x + HW) / 310, 7.3) - 0.5) * 4.6;
}

// Ondulación suave de 3 a 4 mm en toda la alfombra (siempre >= 0 para apoyar en suelo)
function rugWaveZ(x, y) {
  const nx = x / HW;
  const ny = y / HD;
  const w1 = (Math.sin(nx * 2.6 + ny * 1.4 + 0.5) * 0.5 + 0.5) * 2.4;
  const w2 = (fbm(nx * 2.2 + 3.1, ny * 2.0 + 1.9) - 0.35) * 3.0;
  // Un par de esquinas/bordes levantan apenas 1-2 mm como lana real asentada
  const edgeLift = Math.pow(Math.max(Math.abs(nx), Math.abs(ny)), 4.0) *
    (0.4 + 1.2 * (fbm(nx * 3.0 + 9.0, ny * 3.0 + 2.0)));
  return Math.max(0, w1 * 0.65 + Math.max(0, w2) * 0.85 + edgeLift - 0.5);
}

// ============================================================================
// 3. Textura procedural: tejido grueso de lana + dibujo geométrico sobrio
// ============================================================================
function crearTexturaAlfombra(w = 1024, h = 768) {
  const alb = new Uint8Array(w * h * 4);
  const rgh = new Uint8Array(w * h * 4);
  const nrm = new Uint8Array(w * h * 4);
  const hfield = new Float32Array(w * h);

  // Paleta cálida de sala: crema, gris azulado, terracota apagada, topo suave
  const cCream = [232, 222, 204];
  const cCreamAlt = [213, 201, 180];
  const cSlate = [79, 99, 114]; // gris azulado
  const cSlateSoft = [115, 132, 144];
  const cTerra = [174, 98, 73]; // terracota apagada
  const cTaupe = [166, 152, 133];

  // Distancia a segmento (para dibujo geométrico limpio)
  function distSeg(px, py, ax, ay, bx, by) {
    const dx = bx - ax;
    const dy = by - ay;
    const l2 = dx * dx + dy * dy;
    const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / l2));
    return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
  }

  for (let iy = 0; iy < h; iy++) {
    const v = iy / (h - 1);
    const yMM = (v - 0.5) * D;
    for (let ix = 0; ix < w; ix++) {
      const u = ix / (w - 1);
      const xMM = (u - 0.5) * W;

      // Coordenadas en mm para simetría exacta
      const ax = Math.abs(xMM);
      const ay = Math.abs(yMM);

      // Tejido grueso (bouclé / lana trenzada): trama y urdimbre con slub orgánico
      const weftFreq = (iy * 0.42); // bandas de trama
      const warpFreq = (ix * 0.36); // hilos de urdimbre
      const cellX = Math.floor(warpFreq);
      const cellY = Math.floor(weftFreq);
      const fx = warpFreq - cellX;
      const fy = weftFreq - cellY;
      // Alternancia tipo sarga/espiga de lana
      const checker = (cellX + cellY) % 2;
      const slub = (hash2(cellX * 3 + 5, cellY * 7 + 11) - 0.5);
      const yarnArch = checker
        ? Math.sin(fy * Math.PI) * (0.65 + 0.35 * Math.sin(fx * Math.PI))
        : Math.sin(fx * Math.PI) * (0.65 + 0.35 * Math.sin(fy * Math.PI));
      const fiber = (hash2(ix, iy) - 0.5) * 0.14;
      const macroVar = (fbm(u * 6.0, v * 4.0) - 0.5) * 0.25;

      // Altura del tejido (para normal map y sombra de oclusión en surcos)
      const hVal = Math.max(0, Math.min(1, yarnArch * 0.78 + 0.12 + slub * 0.18 + fiber + macroVar * 0.2));
      hfield[iy * w + ix] = hVal;

      // Mezcla base crema con jaspeado cálido de lana
      let r = cCream[0] * (0.85 + 0.15 * slub) + (cCreamAlt[0] - cCream[0]) * (0.5 - 0.5 * yarnArch + macroVar * 0.8);
      let g = cCream[1] * (0.85 + 0.15 * slub) + (cCreamAlt[1] - cCream[1]) * (0.5 - 0.5 * yarnArch + macroVar * 0.8);
      let b = cCream[2] * (0.85 + 0.15 * slub) + (cCreamAlt[2] - cCream[2]) * (0.5 - 0.5 * yarnArch + macroVar * 0.8);

      // Leve desplazamiento orgánico en las líneas del dibujo (como tejido a mano)
      const jigX = (fbm(u * 18.0 + 2.0, v * 14.0 + 5.0) - 0.5) * 8.0;
      const jigY = (fbm(u * 14.0 + 9.0, v * 18.0 + 1.0) - 0.5) * 8.0;
      const px = ax + jigX;
      const py = ay + jigY;

      function blendColor(col, amt) {
        if (amt <= 0) return;
        const a = Math.min(1, amt);
        r = r * (1 - a) + col[0] * a;
        g = g * (1 - a) + col[1] * a;
        b = b * (1 - a) + col[2] * a;
      }

      // 1) Marco exterior sobrio en gris azulado y doble raya fina
      const inOuterBorderX = Math.abs(px - (HW - 115));
      const inOuterBorderY = Math.abs(py - (HD - 110));
      if (px <= HW - 95 && py <= HD - 90) {
        const lineOuter = Math.min(
          px > HW - 135 ? inOuterBorderX : 999,
          py > HD - 130 ? inOuterBorderY : 999
        );
        if (lineOuter < 14) {
          blendColor(cSlate, 0.88 * (1 - smoothstep(10, 14, lineOuter)));
        }
        // Bandas decorativas en los extremos estrechos (estilo kilim moderno)
        const endBand = Math.abs(px - (HW - 205));
        if (endBand < 24 && py < HD - 150) {
          blendColor(cTerra, 0.82 * (1 - smoothstep(18, 24, endBand)));
        }
        const endSub = Math.abs(px - (HW - 252));
        if (endSub < 8 && py < HD - 150) {
          blendColor(cSlateSoft, 0.78 * (1 - smoothstep(5, 8, endSub)));
        }
        const endSub2 = Math.abs(px - (HW - 160));
        if (endSub2 < 8 && py < HD - 150) {
          blendColor(cTaupe, 0.72 * (1 - smoothstep(5, 8, endSub2)));
        }
      }

      // 2) Rombos geométricos centrales sobrios (entrelazados)
      if (px < HW - 275 && py < HD - 145) {
        // Rombo grande central
        const dMain = Math.abs(px / 480 + py / 340 - 1.0) * 380;
        if (dMain < 14) {
          blendColor(cSlate, 0.88 * (1 - smoothstep(9, 14, dMain)));
        }
        // Rombo interior terracota
        const dInner = Math.abs(px / 250 + py / 180 - 1.0) * 210;
        if (dInner < 15) {
          blendColor(cTerra, 0.85 * (1 - smoothstep(10, 15, dInner)));
        }
        // Núcleo mínimo crema con punto gris azulado
        const dCore = px / 78 + py / 58;
        if (dCore < 1.0) {
          blendColor(cSlateSoft, 0.75 * (1 - smoothstep(0.75, 1.0, dCore)));
        }
        // Ejes geométricos sobrios que conectan el rombo principal con los extremos y bordes
        const dAxisX = distSeg(px, py, 480, 0, 565, 0);
        const dAxisY = distSeg(px, py, 0, 340, 0, HD - 145);
        if (dAxisX < 9) {
          blendColor(cSlate, 0.8 * (1 - smoothstep(6, 9, dAxisX)));
        }
        if (dAxisY < 9) {
          blendColor(cTaupe, 0.72 * (1 - smoothstep(6, 9, dAxisY)));
        }
        // Rombos secundarios en la misma línea central, simétricos y limpios
        const dOuterDiamond = Math.abs(px / 580 + py / 420 - 1.0) * 440;
        if (dOuterDiamond < 8 && px < 590 && py < 430) {
          blendColor(cTaupe, 0.62 * (1 - smoothstep(5, 8, dOuterDiamond)));
        }
        // Pequeños rombos laterales terracota
        const lx = Math.abs(px - 565);
        const ly = py;
        const dSide = lx / 95 + ly / 75;
        if (dSide < 1.0 && dSide > 0.68) {
          blendColor(cTerra, 0.8 * (1 - smoothstep(0.92, 1.0, dSide)));
        }
        const dSide2 = Math.abs(lx / 46 + ly / 36);
        if (dSide2 < 1.0) {
          blendColor(cSlate, 0.72 * (1 - smoothstep(0.75, 1.0, dSide2)));
        }
      }

      // Sombreado por profundidad de la hebra (da aspecto de lana tupida)
      const ao = 0.78 + 0.28 * hVal;
      const idx = (iy * w + ix) * 4;
      alb[idx] = Math.max(0, Math.min(255, Math.round(r * ao + (hash2(ix + 5, iy + 9) - 0.5) * 6)));
      alb[idx + 1] = Math.max(0, Math.min(255, Math.round(g * ao + (hash2(ix + 5, iy + 9) - 0.5) * 6)));
      alb[idx + 2] = Math.max(0, Math.min(255, Math.round(b * ao + (hash2(ix + 5, iy + 9) - 0.5) * 6)));
      alb[idx + 3] = 255;

      // Lana muy mate (rugosidad alta 0.86..0.98)
      const rv = Math.max(218, Math.min(252, Math.round(238 - hVal * 16 + (hash2(ix, iy) - 0.5) * 10)));
      rgh[idx] = rv;
      rgh[idx + 1] = rv;
      rgh[idx + 2] = rv;
      rgh[idx + 3] = 255;
    }
  }

  // Normal map derivado del heightfield del tejido
  const strength = 2.6;
  for (let iy = 0; iy < h; iy++) {
    const ym = Math.max(0, iy - 1);
    const yp = Math.min(h - 1, iy + 1);
    for (let ix = 0; ix < w; ix++) {
      const xm = Math.max(0, ix - 1);
      const xp = Math.min(w - 1, ix + 1);
      const dx = (hfield[iy * w + xp] - hfield[iy * w + xm]) * strength;
      const dy = (hfield[yp * w + ix] - hfield[ym * w + ix]) * strength;
      const nx = -dx;
      const ny = -dy;
      const nz = 1.0;
      const inv = 1.0 / Math.hypot(nx, ny, nz);
      const idx = (iy * w + ix) * 4;
      nrm[idx] = Math.round((nx * inv * 0.5 + 0.5) * 255);
      nrm[idx + 1] = Math.round((ny * inv * 0.5 + 0.5) * 255);
      nrm[idx + 2] = Math.round((nz * inv * 0.5 + 0.5) * 255);
      nrm[idx + 3] = 255;
    }
  }

  const map = new THREE.DataTexture(alb, w, h, THREE.RGBAFormat);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = THREE.ClampToEdgeWrapping;
  map.wrapT = THREE.ClampToEdgeWrapping;
  map.magFilter = THREE.LinearFilter;
  map.minFilter = THREE.LinearMipmapLinearFilter;
  map.generateMipmaps = true;
  map.needsUpdate = true;

  const roughnessMap = new THREE.DataTexture(rgh, w, h, THREE.RGBAFormat);
  roughnessMap.wrapS = THREE.ClampToEdgeWrapping;
  roughnessMap.wrapT = THREE.ClampToEdgeWrapping;
  roughnessMap.magFilter = THREE.LinearFilter;
  roughnessMap.minFilter = THREE.LinearMipmapLinearFilter;
  roughnessMap.generateMipmaps = true;
  roughnessMap.needsUpdate = true;

  const normalMap = new THREE.DataTexture(nrm, w, h, THREE.RGBAFormat);
  normalMap.wrapS = THREE.ClampToEdgeWrapping;
  normalMap.wrapT = THREE.ClampToEdgeWrapping;
  normalMap.magFilter = THREE.LinearFilter;
  normalMap.minFilter = THREE.LinearMipmapLinearFilter;
  normalMap.generateMipmaps = true;
  normalMap.needsUpdate = true;

  return { map, roughnessMap, normalMap };
}

// Textura simple de hilo torcido para borde rematado y flecos
function crearTexturaHilo(baseRGB, size = 128) {
  const alb = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const twist = Math.sin((x * 0.45 + y * 0.25)) * 0.5 + 0.5;
      const n = (hash2(x, y) - 0.5) * 14;
      const f = 0.82 + twist * 0.26;
      const i = (y * size + x) * 4;
      alb[i] = Math.max(0, Math.min(255, Math.round(baseRGB[0] * f + n)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(baseRGB[1] * f + n)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(baseRGB[2] * f + n)));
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
// 4. Geometrías de la alfombra (malla cerrada ondulada, bordes y flecos)
// ============================================================================
function buildRugBody(nx = 46, ny = 32) {
  const pos = [];
  const uv = [];
  const idx = [];

  // Rejilla superior + perímetro con canto redondeado + rejilla inferior
  // Usamos una misma rejilla XY de (nx+1) x (ny+1) para arriba y abajo y cosemos el borde.
  const row = nx + 1;

  function pointXY(ix, iy) {
    const u = ix / nx;
    const v = iy / ny;
    let x = (u - 0.5) * W;
    let y = (v - 0.5) * D;
    // Irregularidad aplicada progresivamente hacia los bordes
    const edgeFactorX = Math.pow(Math.abs(u - 0.5) * 2, 1.5);
    const edgeFactorY = Math.pow(Math.abs(v - 0.5) * 2, 1.5);
    x += edgeWarpX(y) * edgeFactorX;
    y += edgeWarpY(x) * edgeFactorY;
    return [x, y, u, v];
  }

  // Vértices superiores (0 .. row*(ny+1)-1)
  for (let iy = 0; iy <= ny; iy++) {
    for (let ix = 0; ix <= nx; ix++) {
      const [x, y, u, v] = pointXY(ix, iy);
      const wave = rugWaveZ(x, y);
      // Perfil suave en los últimos 30 mm de cada borde (borde mullido, no arista viva)
      const distEdge = Math.min(
        HW - Math.abs(x),
        HD - Math.abs(y)
      );
      const dome = smoothstep(-2, 34, distEdge);
      const z = wave + (THICK - 3.5) * (0.55 + 0.45 * dome) + 3.5;
      pos.push(x, y, z);
      uv.push(u, v);
    }
  }

  const topCount = (nx + 1) * (ny + 1);
  // Vértices inferiores (apoyados en z = max(0, wave*0.4) para que toque el suelo)
  for (let iy = 0; iy <= ny; iy++) {
    for (let ix = 0; ix <= nx; ix++) {
      const [x, y, u, v] = pointXY(ix, iy);
      const wave = rugWaveZ(x, y);
      const zBot = Math.max(0, wave * 0.55);
      pos.push(x, y, zBot);
      uv.push(u, v);
    }
  }

  // Caras superiores (normal +Z)
  for (let iy = 0; iy < ny; iy++) {
    for (let ix = 0; ix < nx; ix++) {
      const a = iy * row + ix;
      const b = a + 1;
      const c = (iy + 1) * row + ix + 1;
      const d = (iy + 1) * row + ix;
      idx.push(a, b, c, a, c, d);
    }
  }

  // Caras inferiores (normal -Z)
  for (let iy = 0; iy < ny; iy++) {
    for (let ix = 0; ix < nx; ix++) {
      const a = topCount + iy * row + ix;
      const b = a + 1;
      const c = topCount + (iy + 1) * row + ix + 1;
      const d = topCount + (iy + 1) * row + ix;
      idx.push(a, c, b, a, d, c);
    }
  }

  // Faldones laterales cerrando el contorno completo
  // Borde inferior (iy = 0, normal -Y)
  for (let ix = 0; ix < nx; ix++) {
    const t0 = ix;
    const t1 = ix + 1;
    const b0 = topCount + ix;
    const b1 = topCount + ix + 1;
    idx.push(b0, b1, t1, b0, t1, t0);
  }
  // Borde superior (iy = ny, normal +Y)
  for (let ix = 0; ix < nx; ix++) {
    const t0 = ny * row + ix;
    const t1 = t0 + 1;
    const b0 = topCount + t0;
    const b1 = topCount + t1;
    idx.push(b0, t1, b1, b0, t0, t1);
  }
  // Borde izquierdo (ix = 0, normal -X)
  for (let iy = 0; iy < ny; iy++) {
    const t0 = iy * row;
    const t1 = (iy + 1) * row;
    const b0 = topCount + t0;
    const b1 = topCount + t1;
    idx.push(b0, t1, b1, b0, t0, t1);
  }
  // Borde derecho (ix = nx, normal +X)
  for (let iy = 0; iy < ny; iy++) {
    const t0 = iy * row + nx;
    const t1 = (iy + 1) * row + nx;
    const b0 = topCount + t0;
    const b1 = topCount + t1;
    idx.push(b0, b1, t1, b0, t1, t0);
  }

  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}

// Borde rematado (cordón sobrehilado siguiendo la ondulación del perímetro)
function buildWhipstitchBorder(mat, col) {
  function makeCord(points, radius = 5.6, segs = 6) {
    const n = points.length;
    const pos = [];
    const uv = [];
    const idx = [];
    let arc = 0;
    for (let i = 0; i < n; i++) {
      const p = points[i];
      if (i > 0) arc += p.distanceTo(points[i - 1]);
      const p0 = points[Math.max(0, i - 1)];
      const p1 = points[Math.min(n - 1, i + 1)];
      const t = new THREE.Vector3().subVectors(p1, p0).normalize();
      const up = new THREE.Vector3(0, 0, 1);
      const side = new THREE.Vector3().crossVectors(t, up).normalize();
      const nrm = new THREE.Vector3().crossVectors(side, t).normalize();
      for (let j = 0; j <= segs; j++) {
        const a = (j / segs) * Math.PI * 2;
        const ca = Math.cos(a);
        const sa = Math.sin(a);
        pos.push(
          p.x + (side.x * ca + nrm.x * sa) * radius,
          p.y + (side.y * ca + nrm.y * sa) * radius * 1.15,
          Math.max(0.2, p.z + (side.z * ca + nrm.z * sa) * radius * 0.92)
        );
        uv.push(arc / 28, j / segs);
      }
    }
    const stride = segs + 1;
    for (let i = 0; i < n - 1; i++) {
      for (let j = 0; j < segs; j++) {
        const a = i * stride + j;
        const b = a + stride;
        const c = b + 1;
        const d = a + 1;
        idx.push(a, d, b, d, c, b);
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    g.setIndex(idx);
    g.computeVertexNormals();
    return g;
  }

  // Dos bordes largos (y = ±HD)
  for (const sy of [-1, 1]) {
    const pts = [];
    const N = 40;
    for (let i = 0; i <= N; i++) {
      const x = -HW + (i / N) * W;
      const y = sy * (HD - 2.0) + edgeWarpY(x) * 0.8;
      const z = rugWaveZ(x, y) + THICK * 0.44;
      pts.push(new THREE.Vector3(x, y, z));
    }
    col.add(mat, makeCord(pts, 5.2, 6));
  }

  // Dos remates estrechos donde nacen los flecos (x = ±HW)
  for (const sx of [-1, 1]) {
    const pts = [];
    const N = 28;
    for (let i = 0; i <= N; i++) {
      const y = -HD + (i / N) * (HD * 2);
      const x = sx * (HW - 1.5) + edgeWarpX(y) * 0.8;
      const z = rugWaveZ(x, y) + THICK * 0.44;
      pts.push(new THREE.Vector3(x, y, z));
    }
    col.add(mat, makeCord(pts, 5.2, 6));
  }
}

// Flecos cortos modelados en los dos lados estrechos (x = ±HW)
function buildFringes(mat, col) {
  const countPerSide = 62;
  const pos = [];
  const uv = [];
  const idx = [];
  let vOffset = 0;

  for (const sx of [-1, 1]) {
    for (let i = 0; i < countPerSide; i++) {
      const t = (i + 0.5) / countPerSide;
      const yBase = -HD + 22 + t * (HD * 2 - 44);
      const r1 = hash2(i * 13 + (sx > 0 ? 7 : 91), 3);
      const r2 = hash2(i * 29 + (sx > 0 ? 53 : 17), 11);
      const r3 = hash2(i * 41 + (sx > 0 ? 19 : 73), 23);

      const xBase = sx * (HW - 2) + edgeWarpX(yBase);
      const zBase = rugWaveZ(xBase, yBase) + 6.4;

      const len = 25 + r1 * 8.0; // dentro del límite ±1185 mm (1150 + 33 = 1183)
      const angle = (r2 - 0.5) * 0.34; // ligera abertura/desorden natural
      const wBase = 7.6 + r3 * 2.2;
      const hBase = 4.6;

      const dirX = sx * Math.cos(angle);
      const dirY = Math.sin(angle);
      const sideX = -dirY;
      const sideY = dirX;

      // 3 secciones a lo largo del fleco con caída suave al suelo
      const rings = 4;
      const segs = 4;
      for (let r = 0; r < rings; r++) {
        const s = r / (rings - 1);
        const dist = len * s;
        const cx = xBase + dirX * dist;
        const cy = yBase + dirY * dist;
        // Caída natural hacia z=0..2 mm en la punta
        const droop = Math.pow(s, 0.85);
        const cz = Math.max(1.2, zBase * (1 - droop) + (1.6 + r3 * 0.8) * droop);
        const rx = (wBase * (1 - 0.32 * s)) * 0.5;
        const rz = (hBase * (1 - 0.25 * s)) * 0.5;

        for (let j = 0; j < segs; j++) {
          const a = (j / segs) * Math.PI * 2 + Math.PI * 0.25;
          const ca = Math.cos(a);
          const sa = Math.sin(a);
          pos.push(
            cx + sideX * ca * rx,
            cy + sideY * ca * rx,
            Math.max(0.2, cz + sa * rz)
          );
          uv.push(j / segs, s * 2.0);
        }
      }

      // Caras laterales del mechón
      for (let r = 0; r < rings - 1; r++) {
        for (let j = 0; j < segs; j++) {
          const jn = (j + 1) % segs;
          const a = vOffset + r * segs + j;
          const b = vOffset + r * segs + jn;
          const c = vOffset + (r + 1) * segs + jn;
          const d = vOffset + (r + 1) * segs + j;
          idx.push(a, b, c, a, c, d);
        }
      }
      // Tapa de la punta
      const tipStart = vOffset + (rings - 1) * segs;
      idx.push(tipStart, tipStart + 1, tipStart + 2, tipStart, tipStart + 2, tipStart + 3);
      vOffset += rings * segs;
    }
  }

  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  col.add(mat, g);
}

// ============================================================================
// 5. Materiales y ensamblado
// ============================================================================
const tRug = crearTexturaAlfombra(512, 384);
const tYarn = crearTexturaHilo([224, 214, 195], 64);
const tBorder = crearTexturaHilo([208, 196, 175], 64);

const mats = {
  alfombra: new THREE.MeshStandardMaterial({
    name: "lana_tejida",
    map: tRug.map,
    normalMap: tRug.normalMap,
    normalScale: new THREE.Vector2(1.25, 1.25),
    roughness: 0.94,
    metalness: 0.0,
  }),
  borde: new THREE.MeshStandardMaterial({
    name: "borde_rematado",
    map: tBorder,
    roughness: 0.94,
    metalness: 0.0,
  }),
  flecos: new THREE.MeshStandardMaterial({
    name: "flecos_lana",
    map: tYarn,
    roughness: 0.95,
    metalness: 0.0,
  }),
};

const col = crearColector();
col.add(mats.alfombra, buildRugBody(46, 32));
buildWhipstitchBorder(mats.borde, col);
buildFringes(mats.flecos, col);

// ============================================================================
// 6. Exportación
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 1024 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);
