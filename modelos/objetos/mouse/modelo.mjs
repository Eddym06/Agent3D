// objetos/mouse/modelo.mjs
// Ratón inalámbrico ergonómico para mano derecha, grafito mate, curvas continuas,
// botones separados con ranura hueca, rueda dentada en su hueco, botones laterales
// y deslizadores PTFE. Unidades: mm. +Z arriba. Botones hacia +Y.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  extruirZ,
  rectRedondeado,
  cilindro,
  cajaRedondeada,
  hash2,
} from "../../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(__dirname, "ficha.json"), "utf8"));
const OUT_GLB = join(__dirname, "modelo.glb");

// ============================================================================
// 1. Cotas principales (ficha.json: 66 x 116 x 41 mm)
// ============================================================================
const W = FICHA.medidas.cuerpo[0]; // 66 -> x: [-33, +33]
const L = FICHA.medidas.cuerpo[1]; // 116 -> y: [-58, +58]
const H = FICHA.medidas.cuerpo[2]; // 41 -> z: [0, 41]
const SKATE_H = 1.0; // altura de deslizadores PTFE apoyados en z = 0

function smoothstep(a, b, x) {
  const t = Math.max(0, Math.min(1, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
}

// ============================================================================
// 2. Funciones de forma ergonómica continua (silueta ancha y redondeada)
//    v = 0 -> atrás (-Y = -58), v = 1 -> delante (+Y = +58)
// ============================================================================
// Silueta ancha y redondeada sin pico en los extremos
function mouseWidthAt(v) {
  const s = Math.max(0.002, Math.sin(v * Math.PI));
  const endCap = Math.pow(s, 0.28);
  const waist = 1.0 - 0.11 * Math.exp(-Math.pow((v - 0.50) / 0.18, 2));
  const rear = 1.0 + 0.06 * Math.exp(-Math.pow((v - 0.27) / 0.20, 2));
  const half = Math.min(32.5, 31.2 * endCap * waist * rear);

  const thumbScoop = 2.4 * Math.exp(-Math.pow((v - 0.52) / 0.18, 2)) * endCap;
  const pinkyFlare = 2.2 * Math.exp(-Math.pow((v - 0.42) / 0.24, 2)) * endCap;
  return [-half + thumbScoop, half + pinkyFlare];
}

// Altura del lomo en cada estación v ∈ [0, 1]
function mouseSpineZ(v) {
  const s = Math.max(0.002, Math.sin(v * Math.PI));
  const endDrop = Math.pow(s, 0.28);
  const dFront = Math.max(0, (v - 0.38) / 0.62);
  const dRear = Math.max(0, (0.38 - v) / 0.38);
  const frontDrop = Math.pow(dFront, 1.85) * 23.0;
  const rearDrop = Math.pow(dRear, 2.05) * 26.5;
  const baseZ = H - frontDrop - rearDrop;
  const edgeFloor = SKATE_H + 3.0;
  return Math.max(edgeFloor, edgeFloor + (baseZ - edgeFloor) * Math.min(1, endDrop * 1.15));
}

// Desplazamiento X del punto más alto (cresta sutilmente hacia -X para mano derecha)
function mouseApexU(v) {
  return -0.18 + 0.06 * smoothstep(0.60, 1.0, v);
}

// Altura suave C∞ en todo el ancho (sin arista central!)
function mouseTopZ(u, v) {
  const zSpine = mouseSpineZ(v);
  const endFactor = Math.pow(Math.max(0, Math.sin(v * Math.PI)), 0.45);
  const zEdge = SKATE_H + 3.0 + 7.5 * endFactor;

  const uApex = mouseApexU(v);
  const du = u - uApex;
  const span = du < 0 ? 1.0 + uApex : 1.0 - uApex;
  const q = Math.min(1.0, Math.abs(du) / Math.max(0.3, span));
  // Perfil cuadrático redondeado en el ápice (derivada 0 en du=0 => sin cresta aguda)
  const q2 = q * q;
  const dome = Math.pow(Math.max(0, 1 - q2), 0.78);

  // Inclinación transversal suave para mano derecha (botón izq ligeramente más alto)
  const tilt = -u * 2.1 * (1 - q2) * endFactor;
  return Math.max(SKATE_H + 2.0, zEdge + (zSpine - zEdge) * dome + tilt);
}

function mouseXY(u, v) {
  const [xL, xR] = mouseWidthAt(v);
  const y = -L / 2 + v * L;
  const x = xL + ((u + 1) * 0.5) * (xR - xL);
  return [x, y];
}

// ============================================================================
// 3. Texturas procedurales: grafito mate micro-texturizado y goma con relieve
// ============================================================================
function makeDataTex(data, w, h, srgb = true) {
  const tex = new THREE.DataTexture(data, w, h, THREE.RGBAFormat);
  if (srgb) tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  return tex;
}

function crearTexturasGrafito(size = 128, base = [54, 58, 64], roughBase = 162) {
  const alb = new Uint8Array(size * size * 4);
  const rgh = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const n1 = hash2(x, y) - 0.5;
      const n2 = hash2(x >> 1, y >> 1) - 0.5;
      const g = n1 * 7 + n2 * 4;
      const i = (y * size + x) * 4;
      alb[i] = Math.max(0, Math.min(255, Math.round(base[0] + g)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(base[1] + g)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(base[2] + g)));
      alb[i + 3] = 255;

      const rv = Math.max(120, Math.min(220, Math.round(roughBase + n1 * 20)));
      rgh[i] = rv;
      rgh[i + 1] = rv;
      rgh[i + 2] = rv;
      rgh[i + 3] = 255;
    }
  }
  return { map: makeDataTex(alb, size, size, true), roughnessMap: makeDataTex(rgh, size, size, false) };
}

function crearTexturasGomaLateral(size = 128) {
  const alb = new Uint8Array(size * size * 4);
  const rgh = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const s1 = Math.sin((x + y) * 1.15);
      const s2 = Math.sin((x - y) * 1.15);
      const ridge = Math.max(0, s1 * s2);
      const n = (hash2(x, y) - 0.5) * 5;
      const i = (y * size + x) * 4;
      const v = Math.round(35 + ridge * 13 + n);
      alb[i] = Math.max(0, Math.min(255, v));
      alb[i + 1] = Math.max(0, Math.min(255, v + 2));
      alb[i + 2] = Math.max(0, Math.min(255, v + 4));
      alb[i + 3] = 255;

      const rv = Math.max(198, Math.min(246, Math.round(234 - ridge * 22)));
      rgh[i] = rv;
      rgh[i + 1] = rv;
      rgh[i + 2] = rv;
      rgh[i + 3] = 255;
    }
  }
  return { map: makeDataTex(alb, size, size, true), roughnessMap: makeDataTex(rgh, size, size, false) };
}

// ============================================================================
// 4. Carcasa cerrada continua (unión sin huecos + faldones bien orientados)
// ============================================================================
const SPLIT_V = 0.59;
const SLOT_HALF_X = 1.6;
const WELL_X = 0.0;
const WELL_W = 8.4;
const WELL_Y0 = 17.5;
const WELL_Y1 = 44.5;

// Calcula el punto del faldón lateral para ángulo theta ∈ [0, 2π) y altura tz ∈ [0, 1]
// Usamos un lazo cerrado continuo alrededor de todo el ratón: evita costuras y caras invertidas!
function buildClosedSideBand(vSamples = 48, zSegs = 6, zBottom = SKATE_H) {
  const ringPts = [];
  // Lado izquierdo (-X) de atrás (-Y) a delante (+Y)
  for (let i = 0; i < vSamples; i++) {
    ringPts.push([-1, i / vSamples]);
  }
  // Borde delantero (+Y) de izq (-X) a der (+X)
  const capSamples = 12;
  for (let i = 0; i < capSamples; i++) {
    ringPts.push([-1 + (2 * i) / capSamples, 1.0]);
  }
  // Lado derecho (+X) de delante (+Y) a atrás (-Y)
  for (let i = 0; i < vSamples; i++) {
    ringPts.push([1, 1.0 - i / vSamples]);
  }
  // Borde trasero (-Y) de der (+X) a izq (-X)
  for (let i = 0; i < capSamples; i++) {
    ringPts.push([1 - (2 * i) / capSamples, 0.0]);
  }

  const N = ringPts.length;
  const pos = [];
  const uv = [];
  const idx = [];

  for (let i = 0; i <= N; i++) {
    const [u, v] = ringPts[i % N];
    const [xTop, yTop] = mouseXY(u, v);
    const zTop = mouseTopZ(u, v);
    const lenXY = Math.hypot(xTop, yTop) || 1;
    const nx = xTop / lenXY;
    const ny = yTop / lenXY;

    for (let iz = 0; iz <= zSegs; iz++) {
      const tz = iz / zSegs;
      // Suave recogido inferior ergonómico (2.6 mm)
      const tuck = Math.pow(1 - tz, 1.8) * 2.6;
      const x = xTop - nx * tuck;
      const y = yTop - ny * tuck;
      const z = zBottom + tz * (zTop - zBottom);
      pos.push(x, y, z);
      uv.push((i / N) * 6.0, tz * 1.4);
    }
  }

  const row = zSegs + 1;
  // ringPts va en sentido horario visto desde +Z (-X subiendo -> +Y -> +X bajando -> -Y).
  // Con a=(i, iz), b=(i, iz+1), c=(i+1, iz+1), d=(i+1, iz): normal exterior = (a, b, c) y (a, c, d)
  for (let i = 0; i < N; i++) {
    for (let iz = 0; iz < zSegs; iz++) {
      const a = i * row + iz;
      const b = i * row + iz + 1;
      const c = (i + 1) * row + iz + 1;
      const d = (i + 1) * row + iz;
      idx.push(a, b, c, a, c, d);
    }
  }

  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}

function buildShellPatch({ uSegs = 30, vSegs = 26, uMin = -1, uMax = 1, vMin = 0, vMax = 1, zOffset = 0, skirtThick = 0 }) {
  const pos = [];
  const uv = [];
  const idx = [];

  for (let iv = 0; iv <= vSegs; iv++) {
    const tv = iv / vSegs;
    const v = vMin + tv * (vMax - vMin);
    for (let iu = 0; iu <= uSegs; iu++) {
      const tu = iu / uSegs;
      const u = uMin + tu * (uMax - uMin);
      const [x, y] = mouseXY(u, v);
      const z = mouseTopZ(u, v) + zOffset;
      pos.push(x, y, z);
      uv.push(tu * 2.0, tv * 2.0);
    }
  }

  const row = uSegs + 1;
  for (let iv = 0; iv < vSegs; iv++) {
    for (let iu = 0; iu < uSegs; iu++) {
      const a = iv * row + iu;
      const b = a + 1;
      const c = (iv + 1) * row + iu + 1;
      const d = (iv + 1) * row + iu;
      idx.push(a, b, c, a, c, d);
    }
  }

  if (skirtThick > 0) {
    // Falda frontal en vMax (borde hacia la ranura de los botones)
    for (let iu = 0; iu < uSegs; iu++) {
      const i0 = vSegs * row + iu;
      const i1 = vSegs * row + iu + 1;
      const x0 = pos[i0 * 3], y0 = pos[i0 * 3 + 1], z0 = pos[i0 * 3 + 2];
      const x1 = pos[i1 * 3], y1 = pos[i1 * 3 + 1], z1 = pos[i1 * 3 + 2];
      const b = pos.length / 3;
      pos.push(x0, y0, z0, x1, y1, z1, x1, y1, z1 - skirtThick, x0, y0, z0 - skirtThick);
      uv.push(0, 0, 0.1, 0, 0.1, 0.1, 0, 0.1);
      idx.push(b, b + 3, b + 2, b, b + 2, b + 1);
    }
  }

  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}

function buildButtonPlate(side) {
  const uSegs = 20;
  const vSegs = 24;
  const pos = [];
  const uv = [];
  const idx = [];
  const thickness = 2.8;

  const vStart = SPLIT_V + 0.011;
  const vEnd = 0.996;

  for (let iv = 0; iv <= vSegs; iv++) {
    const tv = iv / vSegs;
    const v = vStart + tv * (vEnd - vStart);
    const [xL, xR] = mouseWidthAt(v);
    const y = -L / 2 + v * L;
    const inWheelY = y > WELL_Y0 - 1.0 && y < WELL_Y1 + 1.0;

    const innerXAbs = inWheelY
      ? WELL_W * 0.5 + 0.75 * Math.sin(Math.max(0, Math.min(1, (y - (WELL_Y0 - 1.0)) / (WELL_Y1 - WELL_Y0 + 2.0))) * Math.PI)
      : SLOT_HALF_X * 0.55;
    const xInner = side * Math.min(innerXAbs, Math.abs(side < 0 ? xL : xR) - 0.5);
    const xOuter = side < 0 ? xL + 0.1 : xR - 0.1;

    for (let iu = 0; iu <= uSegs; iu++) {
      const tu = iu / uSegs;
      const x = xInner + tu * (xOuter - xInner);
      const u = Math.max(-1, Math.min(1, -1 + (2 * (x - xL)) / Math.max(0.1, xR - xL)));
      const edgeBevel = smoothstep(0.0, 0.12, tu) * smoothstep(0.0, 0.07, tv) * smoothstep(0.0, 0.07, 1 - tv);
      const z = mouseTopZ(u, v) - (1 - edgeBevel) * 0.4 + 0.25;
      pos.push(x, y, z);
      uv.push(tu * 1.4, tv * 1.4);
    }
  }

  const row = uSegs + 1;
  for (let iv = 0; iv < vSegs; iv++) {
    for (let iu = 0; iu < uSegs; iu++) {
      const a = iv * row + iu;
      const b = a + 1;
      const c = (iv + 1) * row + iu + 1;
      const d = (iv + 1) * row + iu;
      if (side > 0) idx.push(a, b, c, a, c, d);
      else idx.push(a, c, b, a, d, c);
    }
  }

  const addSkirt = (i0, i1, reverse) => {
    const x0 = pos[i0 * 3], y0 = pos[i0 * 3 + 1], z0 = pos[i0 * 3 + 2];
    const x1 = pos[i1 * 3], y1 = pos[i1 * 3 + 1], z1 = pos[i1 * 3 + 2];
    const b = pos.length / 3;
    pos.push(x0, y0, z0, x1, y1, z1, x1, y1, z1 - thickness, x0, y0, z0 - thickness);
    uv.push(0, 0, 0.1, 0, 0.1, 0.1, 0, 0.1);
    if (!reverse) idx.push(b, b + 1, b + 2, b, b + 2, b + 3);
    else idx.push(b, b + 2, b + 1, b, b + 3, b + 2);
  };
  for (let iv = 0; iv < vSegs; iv++) {
    addSkirt(iv * row, (iv + 1) * row, side < 0);
    addSkirt(iv * row + uSegs, (iv + 1) * row + uSegs, side > 0);
  }
  for (let iu = 0; iu < uSegs; iu++) {
    addSkirt(iu, iu + 1, side > 0);
    addSkirt(vSegs * row + iu, vSegs * row + iu + 1, side < 0);
  }

  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}

// Forma 2D de la placa base exactamente alineada con el borde inferior del faldón
function makeBottomShape(tuck = 2.6, samples = 48) {
  const s = new THREE.Shape();
  const makePt = (u, v) => {
    const [x, y] = mouseXY(u, v);
    const len = Math.hypot(x, y) || 1;
    return [x - (x / len) * tuck, y - (y / len) * tuck];
  };
  for (let i = 0; i <= samples; i++) {
    const [x, y] = makePt(-1, i / samples);
    if (i === 0) s.moveTo(x, y);
    else s.lineTo(x, y);
  }
  for (let i = samples; i >= 0; i--) {
    const [x, y] = makePt(1, i / samples);
    s.lineTo(x, y);
  }
  s.closePath();
  return s;
}

// ============================================================================
// 5. Materiales
// ============================================================================
const tBody = crearTexturasGrafito(128, [54, 58, 64], 158);
const tBtn = crearTexturasGrafito(128, [46, 50, 56], 148);
const tGrip = crearTexturasGomaLateral(128);

const mats = {
  cuerpo: new THREE.MeshStandardMaterial({
    name: "grafito_mate",
    map: tBody.map,
    roughnessMap: tBody.roughnessMap,
    roughness: 1.0,
    metalness: 0.08,
  }),
  botones: new THREE.MeshStandardMaterial({
    name: "botones_grafito",
    map: tBtn.map,
    roughnessMap: tBtn.roughnessMap,
    roughness: 1.0,
    metalness: 0.06,
  }),
  goma: new THREE.MeshStandardMaterial({
    name: "goma_agarre",
    map: tGrip.map,
    roughnessMap: tGrip.roughnessMap,
    roughness: 1.0,
    metalness: 0.02,
  }),
  cavidad: new THREE.MeshStandardMaterial({
    name: "cavidad_interna",
    color: 0x1c1e22,
    roughness: 0.9,
    metalness: 0.05,
  }),
  metalRueda: new THREE.MeshStandardMaterial({
    name: "metal_rueda",
    color: 0x9aa0a8,
    roughness: 0.28,
    metalness: 0.85,
  }),
  deslizador: new THREE.MeshStandardMaterial({
    name: "ptfe_skate",
    color: 0x45494f,
    roughness: 0.22,
    metalness: 0.05,
  }),
};

// ============================================================================
// 6. Ensamblado
// ============================================================================
const col = crearColector();

// 6.1 Lomo trasero continuo
col.add(mats.cuerpo, buildShellPatch({ uSegs: 32, vSegs: 26, vMin: 0.0, vMax: SPLIT_V, skirtThick: 2.6 }));

// 6.2 Piso oscuro interior bajo botones y rueda (ranura realmente hueca y sin rendija de luz)
col.add(
  mats.cavidad,
  buildShellPatch({ uSegs: 18, vSegs: 14, uMin: -0.995, uMax: 0.995, vMin: SPLIT_V - 0.015, vMax: 0.985, zOffset: -1.8 })
);

// 6.3 Dos botones principales con ranura hueca central y hueco de rueda
col.add(mats.botones, buildButtonPlate(-1));
col.add(mats.botones, buildButtonPlate(1));

// 6.4 Banda lateral continua con textura fina de goma (sin costuras ni caras invertidas)
col.add(mats.goma, buildClosedSideBand(48, 6, SKATE_H));

// 6.5 Base plana perfectamente alineada con el faldón lateral
const baseGeo = extruirZ(makeBottomShape(2.55, 48), 2.2, 0.2, 1, 8);
baseGeo.translate(0, 0, SKATE_H);
col.add(mats.cuerpo, baseGeo);

// 6.6 Rueda de goma con 22 dientes dentro de su hueco real
const wheelY = (WELL_Y0 + WELL_Y1) * 0.5;
const wheelZ = mouseTopZ(0, (wheelY + L / 2) / L) - 5.8;
const wheelR = 11.4;
const wheelW = 6.0;

const hub = cilindro(wheelR - 1.35, wheelR - 1.35, wheelW + 0.5, "x", 28);
hub.translate(WELL_X, wheelY, wheelZ);
col.add(mats.metalRueda, hub);

const tire = cilindro(wheelR - 0.35, wheelR - 0.35, wheelW - 0.9, "x", 28);
tire.translate(WELL_X, wheelY, wheelZ);
col.add(mats.goma, tire);

for (let i = 0; i < 22; i++) {
  const ang = (i / 22) * Math.PI * 2;
  const tooth = cajaRedondeada(wheelW - 1.1, 1.35, 1.15, 0.2, 1);
  tooth.rotateX(ang);
  tooth.translate(WELL_X, wheelY + Math.sin(ang) * (wheelR - 0.15), wheelZ + Math.cos(ang) * (wheelR - 0.15));
  col.add(mats.goma, tooth);
}

// 6.7 Dos botones laterales en -X (asentados dentro de la pared lateral)
const sideBtns = [
  { y: -3.5, len: 14.5 },
  { y: 12.5, len: 13.5 },
];
for (const sb of sideBtns) {
  const v = (sb.y + L / 2) / L;
  const [xL] = mouseXY(-1, v);
  const zBtn = SKATE_H + 17.5;
  const btn = cajaRedondeada(4.2, sb.len, 4.4, 1.1, 2);
  btn.rotateZ(0.03);
  btn.translate(xL + 0.7, sb.y, zBtn);
  col.add(mats.botones, btn);
}

// 6.8 Deslizadores PTFE inferiores (z = 0 exacto) y cavidad óptica
const frontSkate = new THREE.Shape();
frontSkate.moveTo(-19, 30);
frontSkate.quadraticCurveTo(0, 46, 19, 30);
frontSkate.lineTo(15.5, 23.5);
frontSkate.quadraticCurveTo(0, 36, -15.5, 23.5);
frontSkate.closePath();
col.add(mats.deslizador, extruirZ(frontSkate, SKATE_H, 0.12, 1, 10));

const rearSkate = new THREE.Shape();
rearSkate.moveTo(-21, -34);
rearSkate.quadraticCurveTo(0, -49, 21, -34);
rearSkate.lineTo(17, -27);
rearSkate.quadraticCurveTo(0, -39, -17, -27);
rearSkate.closePath();
col.add(mats.deslizador, extruirZ(rearSkate, SKATE_H, 0.12, 1, 10));

const sensorRing = extruirZ(rectRedondeado(13, 17, 4), 0.7, 0.15, 1, 8);
sensorRing.translate(0, -4, SKATE_H - 0.1);
col.add(mats.deslizador, sensorRing);
const sensorHole = cilindro(3.6, 3.6, 0.6, "z", 16);
sensorHole.translate(0, -4, SKATE_H - 0.25);
col.add(mats.cavidad, sensorHole);

// ============================================================================
// 7. Exportación
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);
