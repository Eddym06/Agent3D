// objetos/monitor/modelo.mjs
// Monitor de sobremesa de 27 pulgadas, encendido, con trasera curva, rejilla de ventilación,
// hueco de conexiones, brazo de aluminio con pasa-cables y base delgada de metal.
// Unidades: mm. +Z arriba. Pantalla al frente hacia -Y.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  extruirZ,
  rectRedondeado,
  huecoRectRedondeado,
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
const [PANEL_W, PANEL_H] = FICHA.medidas.panel; // [613, 362]
const [SCR_W, SCR_H] = FICHA.medidas.pantalla_visible; // [597, 336]
const EDGE_T = FICHA.medidas.grosor_borde; // 8 mm
const CENTER_T = FICHA.medidas.grosor_centro; // 45 mm
const TOTAL_H = FICHA.medidas.alto_total; // 515 mm
const [BASE_W, BASE_D, BASE_T] = FICHA.medidas.base; // [240, 200, 8]

const FOOT_H = 1.0; // almohadillas de goma bajo la base metálica (z = 0 exacto)
const PANEL_Z1 = TOTAL_H; // 515
const PANEL_Z0 = PANEL_Z1 - PANEL_H; // 153
const PANEL_CZ = (PANEL_Z0 + PANEL_Z1) * 0.5; // 334
// Plano frontal de la pantalla (panel centrado ligeramente adelantado en Y para no salirse de +110)
const FRONT_Y = -20.0;
const BACK_EDGE_Y = FRONT_Y + EDGE_T; // -12.0
const BACK_MAX_Y = FRONT_Y + CENTER_T; // +25.0

// Centrado vertical del área activa de pantalla (deja un marco inferior ligeramente mayor: 18 mm)
const SCR_CZ = PANEL_Z0 + 18.0 + SCR_H * 0.5; // 339.0 mm (margen sup 8 mm, inf 18 mm, lat 8 mm)

// ============================================================================
// 2. Texturas procedurales: aluminio cepillado, chasis grafito, pantalla.rgba
// ============================================================================
function loadScreenTexture() {
  const buf = readFileSync(join(__dirname, "pantalla.rgba"));
  const data = new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength);
  const tex = new THREE.DataTexture(data, 1024, 576, THREE.RGBAFormat);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.flipY = false;
  tex.wrapS = THREE.ClampToEdgeWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  return tex;
}

function crearTexturaAluminio(size = 128) {
  const alb = new Uint8Array(size * size * 4);
  const rgh = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const streak = (hash2(3, y) - 0.5) * 6;
    for (let x = 0; x < size; x++) {
      const n = (hash2(x, y) - 0.5) * 4 + streak;
      const i = (y * size + x) * 4;
      alb[i] = Math.max(0, Math.min(255, Math.round(182 + n)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(185 + n)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(190 + n)));
      alb[i + 3] = 255;

      const rv = Math.max(70, Math.min(108, Math.round(84 + n * 1.4)));
      rgh[i] = rv;
      rgh[i + 1] = rv;
      rgh[i + 2] = rv;
      rgh[i + 3] = 255;
    }
  }
  const map = new THREE.DataTexture(alb, size, size, THREE.RGBAFormat);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.RepeatWrapping;
  map.needsUpdate = true;

  const roughnessMap = new THREE.DataTexture(rgh, size, size, THREE.RGBAFormat);
  roughnessMap.wrapS = THREE.RepeatWrapping;
  roughnessMap.wrapT = THREE.RepeatWrapping;
  roughnessMap.needsUpdate = true;
  return { map, roughnessMap };
}

function crearTexturaCarcasaTrasera(size = 128) {
  const alb = new Uint8Array(size * size * 4);
  const rgh = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const n1 = hash2(x, y) - 0.5;
      const n2 = hash2(x >> 1, y >> 1) - 0.5;
      const g = n1 * 7 + n2 * 4;
      const i = (y * size + x) * 4;
      // Grafito cálido mate (nunca negro absoluto)
      alb[i] = Math.max(0, Math.min(255, Math.round(52 + g)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(56 + g)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(62 + g)));
      alb[i + 3] = 255;

      const rv = Math.max(138, Math.min(198, Math.round(166 + n1 * 20)));
      rgh[i] = rv;
      rgh[i + 1] = rv;
      rgh[i + 2] = rv;
      rgh[i + 3] = 255;
    }
  }
  const map = new THREE.DataTexture(alb, size, size, THREE.RGBAFormat);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.RepeatWrapping;
  map.needsUpdate = true;

  const roughnessMap = new THREE.DataTexture(rgh, size, size, THREE.RGBAFormat);
  roughnessMap.wrapS = THREE.RepeatWrapping;
  roughnessMap.wrapT = THREE.RepeatWrapping;
  roughnessMap.needsUpdate = true;
  return { map, roughnessMap };
}

// ============================================================================
// 3. Geometrías: pantalla plana (-Y) y trasera curva suave (8 -> 45 mm)
// ============================================================================
function crearQuadPantalla(x0, z0, x1, z1, y) {
  // Normal apunta hacia -Y: (x0,y,z0) -> (x1,y,z0) -> (x1,y,z1) -> (x0,y,z1)
  // Con flipY=false: u=0 izq (-X), u=1 der (+X), v=0 arriba (+Z), v=1 abajo (-Z)
  const pos = new Float32Array([
    x0, y, z0,
    x1, y, z0,
    x1, y, z1,
    x0, y, z1,
  ]);
  const uv = new Float32Array([
    0, 1,
    1, 1,
    1, 0,
    0, 0,
  ]);
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  g.setIndex([0, 1, 2, 0, 2, 3]);
  g.computeVertexNormals();
  return g;
}

function backSurfaceY(x, z) {
  const nx = Math.min(1, Math.abs(x) / (PANEL_W * 0.5));
  const nz = Math.min(1, Math.abs(z - PANEL_CZ) / (PANEL_H * 0.5));
  // Curva continua tipo concha: fina en todo el perímetro (8 mm), abultada suavemente en el centro (45 mm)
  const rx = Math.cos(nx * Math.PI * 0.5);
  const rz = Math.cos(nz * Math.PI * 0.5);
  const bulge = Math.pow(Math.max(0, rx * rz), 0.72);
  return BACK_EDGE_Y + (BACK_MAX_Y - BACK_EDGE_Y) * bulge;
}

function buildCurvedBackShell(nxSegs = 40, nzSegs = 28) {
  const pos = [];
  const uv = [];
  const idx = [];
  const hw = PANEL_W * 0.5;
  const hh = PANEL_H * 0.5;

  for (let iz = 0; iz <= nzSegs; iz++) {
    const tz = iz / nzSegs;
    const z = PANEL_CZ - hh + tz * PANEL_H;
    for (let ix = 0; ix <= nxSegs; ix++) {
      const tx = ix / nxSegs;
      const x = -hw + tx * PANEL_W;
      const y = backSurfaceY(x, z);
      pos.push(x, y, z);
      uv.push(tx * 2.0, tz * 1.5);
    }
  }

  const row = nxSegs + 1;
  // Normal apunta hacia +Y: (+X) x (-Z) = +Y => (a, c, b) y (a, d, c)
  for (let iz = 0; iz < nzSegs; iz++) {
    for (let ix = 0; ix < nxSegs; ix++) {
      const a = iz * row + ix;
      const b = a + 1;
      const c = (iz + 1) * row + ix + 1;
      const d = (iz + 1) * row + ix;
      idx.push(a, c, b, a, d, c);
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
// 4. Materiales
// ============================================================================
const tAlu = crearTexturaAluminio(128);
const tBack = crearTexturaCarcasaTrasera(128);
const tScr = loadScreenTexture();

const mats = {
  aluminio: new THREE.MeshStandardMaterial({
    name: "aluminio_cep",
    map: tAlu.map,
    roughnessMap: tAlu.roughnessMap,
    roughness: 1.0,
    metalness: 0.78,
  }),
  carcasa: new THREE.MeshStandardMaterial({
    name: "carcasa_grafito",
    map: tBack.map,
    roughnessMap: tBack.roughnessMap,
    roughness: 1.0,
    metalness: 0.12,
  }),
  marco: new THREE.MeshStandardMaterial({
    name: "marco_fino",
    color: 0x202328,
    roughness: 0.42,
    metalness: 0.12,
  }),
  cavidad: new THREE.MeshStandardMaterial({
    name: "cavidad_rejilla",
    color: 0x16181c,
    roughness: 0.92,
    metalness: 0.05,
  }),
  goma: new THREE.MeshStandardMaterial({
    name: "goma_base",
    color: 0x24272c,
    roughness: 0.9,
    metalness: 0.02,
  }),
  puertoMetal: new THREE.MeshStandardMaterial({
    name: "puerto_metal",
    color: 0x9aa2ae,
    roughness: 0.28,
    metalness: 0.85,
  }),
  pantalla: new THREE.MeshStandardMaterial({
    name: "pantalla",
    map: tScr,
    emissive: new THREE.Color(0xffffff),
    emissiveMap: tScr,
    emissiveIntensity: 0.62,
    roughness: 0.16,
    metalness: 0.04,
  }),
};

// ============================================================================
// 5. Ensamblado
// ============================================================================
const col = crearColector();

// 5.1 Marco perimetral fino (613 x 362 x 8 mm) con esquinas redondeadas
const frameGeo = extruirZ(rectRedondeado(PANEL_W, PANEL_H, 8.0), EDGE_T, 0.8, 2, 10);
frameGeo.rotateX(Math.PI / 2);
// Tras rotateX(PI/2): local (x, y, z) -> (x, -z, y); centramos Y entre FRONT_Y y BACK_EDGE_Y
frameGeo.translate(0, BACK_EDGE_Y, PANEL_CZ);
col.add(mats.marco, frameGeo);

// 5.2 Trasera curva suave (desde 8 mm en bordes hasta 45 mm en el centro)
col.add(mats.carcasa, buildCurvedBackShell(40, 28));

// 5.3 Pantalla activa encendida mirando a -Y (material "pantalla", 597 x 336 mm)
const scrGeo = crearQuadPantalla(
  -SCR_W * 0.5,
  SCR_CZ - SCR_H * 0.5,
  SCR_W * 0.5,
  SCR_CZ + SCR_H * 0.5,
  FRONT_Y - 0.12
);
col.add(mats.pantalla, scrGeo);

// Sutil indicador LED blanco cálido en la esquina inferior derecha del marco
const led = cilindro(1.1, 1.1, 0.4, "y", 10);
led.translate(PANEL_W * 0.5 - 26, FRONT_Y - 0.05, PANEL_Z0 + 8.5);
col.add(mats.aluminio, led);

// 5.4 Rejilla superior trasera de ventilación (hueco oscuro nítido con lamas reales)
const ventY = backSurfaceY(0, PANEL_Z1 - 44);
const ventRecess = cajaRedondeada(224, 4.6, 13.5, 2.2, 2);
ventRecess.translate(0, ventY - 0.6, PANEL_Z1 - 44);
col.add(mats.cavidad, ventRecess);
for (let i = -3; i <= 3; i++) {
  const slat = cajaRedondeada(212, 2.6, 0.9, 0.25, 1);
  slat.translate(0, ventY + 0.5, PANEL_Z1 - 44 + i * 1.75);
  col.add(mats.carcasa, slat);
}

// 5.5 Hueco de conexiones en la trasera inferior (bajo el soporte) con puertos reales
const ioZ = PANEL_Z0 + 68;
const ioY = backSurfaceY(0, ioZ);
const ioFrame = cajaRedondeada(146, 8.0, 32.0, 3.5, 2);
ioFrame.translate(0, ioY - 2.6, ioZ);
col.add(mats.cavidad, ioFrame);

// Conectores metálicos visibles dentro del hueco de conexiones (AC, HDMI, DP, USB-C x2)
const ports = [
  { x: -46, w: 18, h: 11 }, // Alimentación
  { x: -16, w: 15, h: 5.5 }, // HDMI
  { x: 10, w: 16.5, h: 5.5 }, // DP
  { x: 34, w: 9, h: 3.4 }, // USB-C
  { x: 50, w: 9, h: 3.4 }, // USB-C
];
for (const p of ports) {
  const outer = cajaRedondeada(p.w, 3.0, p.h, 0.8, 1);
  outer.translate(p.x, ioY + 0.5, ioZ - 2);
  col.add(mats.puertoMetal, outer);
  const inner = cajaRedondeada(p.w - 2.4, 3.4, Math.max(1.2, p.h - 2.0), 0.3, 1);
  inner.translate(p.x, ioY + 0.7, ioZ - 2);
  col.add(mats.cavidad, inner);
}

// 5.6 Base delgada de metal (240 x 200 x 8 mm) con almohadillas de goma en z = 0 exacto
const baseMetal = extruirZ(rectRedondeado(BASE_W, BASE_D, 14.0), BASE_T - FOOT_H, 1.2, 3, 12);
baseMetal.translate(0, 0, FOOT_H);
col.add(mats.aluminio, baseMetal);

// 4 almohadillas de goma discretas bajo la base (z = 0..FOOT_H)
for (const [fx, fy] of [[-98, -78], [98, -78], [-98, 78], [98, 78]]) {
  const pad = cilindro(10.0, 10.0, FOOT_H + 0.2, "z", 18);
  pad.translate(fx, fy, (FOOT_H + 0.2) * 0.5);
  col.add(mats.goma, pad);
}

// 5.7 Columna vertical de aluminio con hueco pasa-cables real y brazo VESA
const colShape = rectRedondeado(88, 340, 14.0);
colShape.holes.push(huecoRectRedondeado(0, -82, 42, 68, 14.0));
const colGeo = extruirZ(colShape, 18.0, 2.2, 2, 10);
colGeo.rotateX(Math.PI / 2);
// Local (x, y, z) -> (x, -z, y); centramos Y en +80..+98 (dentro de límite +110)
colGeo.translate(0, 88.0, 178.0);
col.add(mats.aluminio, colGeo);

// Brazo horizontal conector desde la columna hasta la trasera curva del monitor
const arm = cajaRedondeada(76.0, 72.0, 48.0, 4.0, 2);
arm.translate(0, 46.0, PANEL_CZ - 6.0);
col.add(mats.aluminio, arm);

// Placa de acople oscura en la entrada al chasis curvo
const vesaPad = cajaRedondeada(94.0, 14.0, 74.0, 5.0, 2);
vesaPad.translate(0, BACK_MAX_Y - 5.5, PANEL_CZ - 6.0);
col.add(mats.marco, vesaPad);

// ============================================================================
// 6. Exportación
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 1024 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);
