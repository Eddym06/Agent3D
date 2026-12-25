// objetos/keyboard/modelo.mjs
// Teclado mecánico compacto TKL de 87 teclas (sin bloque numérico), distribución española con Ñ.
// Textura de leyendas renderizada con Pillow + Segoe UI en teclas.rgba (1024x512).
// Unidades: mm. +Z arriba. Usuario en -Y. Sin cable.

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
const LAYOUT = JSON.parse(readFileSync(join(__dirname, "layout.json"), "utf8"));
const OUT_GLB = join(__dirname, "modelo.glb");

// ============================================================================
// 1. Cotas (ficha.json: 358 x 132 mm, alto delante ~17, detrás ~34)
// ============================================================================
const [BODY_W, BODY_D] = FICHA.medidas.cuerpo; // [358, 132]
const FOOT_H = 1.6;
const CORNER_R = 7.0;

// Inclinación del chasis (plano de la placa interior donde apoyan las teclas)
const PLATE_Z_FRONT = 8.4; // en y = -66
const PLATE_Z_REAR = 23.2; // en y = +66
const SLOPE_RAD = Math.atan2(PLATE_Z_REAR - PLATE_Z_FRONT, BODY_D);
const plateZAt = (y) => PLATE_Z_FRONT + ((y + BODY_D / 2) / BODY_D) * (PLATE_Z_REAR - PLATE_Z_FRONT);

// Hueco interior de la bandeja donde se ve la placa entre teclas
const WELL_W = 350.0;
const WELL_D = 123.0;

// ============================================================================
// 2. Texturas: chasis claro mate y atlas teclas.rgba (Pillow + Segoe UI)
// ============================================================================
function loadKeycapTexture() {
  const buf = readFileSync(join(__dirname, "teclas.rgba"));
  const data = new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength);
  const tex = new THREE.DataTexture(data, LAYOUT.width, LAYOUT.height, THREE.RGBAFormat);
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

function crearTexturasChasis(size = 128) {
  const alb = new Uint8Array(size * size * 4);
  const rgh = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const n1 = hash2(x, y) - 0.5;
      const n2 = hash2(x >> 1, y >> 1) - 0.5;
      const g = n1 * 7 + n2 * 4;
      const i = (y * size + x) * 4;
      // Chasis claro cálido (aluminio anodizado / PBT piedra clara)
      alb[i] = Math.max(0, Math.min(255, Math.round(216 + g)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(214 + g)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(207 + g)));
      alb[i + 3] = 255;

      const rv = Math.max(120, Math.min(185, Math.round(146 + n1 * 18)));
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
// 3. Mapeo UV y constructor de teclas esculpidas cóncavas con esquinas suaves
// ============================================================================
const [UV_X0, UV_Y0, UV_X1, UV_Y1] = LAYOUT.uvBounds;
function keyXYToUV(x, y) {
  const u = (x - UV_X0) / (UV_X1 - UV_X0);
  const v = (UV_Y1 - y) / (UV_Y1 - UV_Y0);
  return [Math.max(0.001, Math.min(0.999, u)), Math.max(0.001, Math.min(0.999, v))];
}

// Perfiles escalonados de altura y ángulo (estilo Cherry/OEM suave)
const PROFILES = {
  R1: { h: 10.2, tiltDeg: 0.0 },   // Fila F y Números (más alta)
  R2: { h: 8.6, tiltDeg: -3.5 },   // QWERTY
  R3: { h: 7.9, tiltDeg: -1.5 },   // Fila guía ASDF+Ñ
  R4: { h: 8.5, tiltDeg: 2.0 },    // ZXCV y espacio (inclinación sutil)
};

function addSculptedKeycap(col, mat, k) {
  const { x0, x1, y0, y1, profile } = k;
  const prof = PROFILES[profile] || PROFILES.R3;
  const cx = (x0 + x1) * 0.5;
  const cy = (y0 + y1) * 0.5;
  const hw = (x1 - x0) * 0.5;
  const hd = (y1 - y0) * 0.5;

  // Base ligeramente flotando ~0.8 mm sobre la placa para que se vean los huecos reales
  const zBase = plateZAt(cy) + 0.8;
  const zTopBase = zBase + prof.h;
  const tiltRad = (prof.tiltDeg * Math.PI) / 180;

  // Reducción superior (paredes inclinadas tipo tecla mecánica real)
  const insetX = Math.min(2.35, hw * 0.28);
  const insetY = 2.45;
  const rTop = 1.6;
  const rBot = 1.2;

  // Construimos un anillo octogonal redondeado (12 puntos) en base y en tope + malla cóncava
  const pos = [];
  const uv = [];
  const idx = [];

  // UV de esquina segura (color plano del faldón de esta tecla)
  const [skU, skV] = keyXYToUV(x0 + 0.6, y0 + 0.6);

  const pushV = (x, y, z, u, v) => {
    pos.push(x, y, z);
    uv.push(u, v);
    return pos.length / 3 - 1;
  };

  // Altura superior en (lx, ly) dentro del rectángulo superior con depresión cóncava
  const topZLocal = (x, y) => {
    const nx = Math.max(-1, Math.min(1, (x - cx) / Math.max(0.5, hw - insetX)));
    const ny = Math.max(-1, Math.min(1, (y - cy) / Math.max(0.5, hd - insetY)));
    // Hundimiento cilíndrico-esférico suave (más marcado en teclas 1u, suave en barra espaciadora)
    const dishX = (hw < 18 ? 0.55 : 0.18) * (1 - nx * nx);
    const dishY = 0.72 * (1 - ny * ny);
    const dish = dishX * (1 - Math.abs(ny) * 0.35) + dishY * 0.55;
    return zTopBase + (y - cy) * Math.tan(tiltRad) - dish;
  };

  // 1. Cara superior en cuadrícula 4x4 para mostrar la concavidad y esquinas redondeadas
  const NX = 4;
  const NY = 4;
  const topStart = pos.length / 3;
  const thw = hw - insetX;
  const thd = hd - insetY;

  for (let iy = 0; iy <= NY; iy++) {
    const ty = iy / NY;
    const ny = -1 + 2 * ty;
    for (let ix = 0; ix <= NX; ix++) {
      const tx = ix / NX;
      const nx = -1 + 2 * tx;
      // Redondeo suave en las 4 esquinas exteriores
      let x = cx + nx * thw;
      let y = cy + ny * thd;
      if (Math.abs(nx) === 1 && Math.abs(ny) === 1) {
        x -= Math.sign(nx) * rTop * 0.42;
        y -= Math.sign(ny) * rTop * 0.42;
      }
      const z = topZLocal(x, y);
      // Mapeo UV expandido suavemente para que la leyenda sea fiel y nítida
      const mapX = cx + (x - cx) * (hw / Math.max(0.5, thw));
      const mapY = cy + (y - cy) * (hd / Math.max(0.5, thd));
      const [u, v] = keyXYToUV(mapX, mapY);
      pushV(x, y, z, u, v);
    }
  }

  const stride = NX + 1;
  for (let iy = 0; iy < NY; iy++) {
    for (let ix = 0; ix < NX; ix++) {
      const a = topStart + iy * stride + ix;
      const b = a + 1;
      const c = a + stride + 1;
      const d = a + stride;
      idx.push(a, b, c, a, c, d);
    }
  }

  // 2. Faldones laterales inclinados (color sólido de la propia tecla, sin estirar letras)
  // Recolectamos el perímetro superior en sentido antihorario
  const perimTop = [];
  for (let ix = 0; ix <= NX; ix++) perimTop.push([ix, 0]);
  for (let iy = 1; iy <= NY; iy++) perimTop.push([NX, iy]);
  for (let ix = NX - 1; ix >= 0; ix--) perimTop.push([ix, NY]);
  for (let iy = NY - 1; iy >= 1; iy--) perimTop.push([0, iy]);

  const botVert = (ix, iy) => {
    const nx = -1 + (2 * ix) / NX;
    const ny = -1 + (2 * iy) / NY;
    let x = cx + nx * hw;
    let y = cy + ny * hd;
    if (Math.abs(nx) === 1 && Math.abs(ny) === 1) {
      x -= Math.sign(nx) * rBot * 0.42;
      y -= Math.sign(ny) * rBot * 0.42;
    }
    const z = plateZAt(y) + 0.8;
    return [x, y, z];
  };

  for (let p = 0; p < perimTop.length; p++) {
    const [ix0, iy0] = perimTop[p];
    const [ix1, iy1] = perimTop[(p + 1) % perimTop.length];
    const ti0 = topStart + iy0 * stride + ix0;
    const ti1 = topStart + iy1 * stride + ix1;

    const tx0 = pos[ti0 * 3], ty0 = pos[ti0 * 3 + 1], tz0 = pos[ti0 * 3 + 2];
    const tx1 = pos[ti1 * 3], ty1 = pos[ti1 * 3 + 1], tz1 = pos[ti1 * 3 + 2];
    const [bx0, by0, bz0] = botVert(ix0, iy0);
    const [bx1, by1, bz1] = botVert(ix1, iy1);

    const s0 = pushV(bx0, by0, bz0, skU, skV);
    const s1 = pushV(bx1, by1, bz1, skU, skV);
    const s2 = pushV(tx1, ty1, tz1, skU, skV);
    const s3 = pushV(tx0, ty0, tz0, skU, skV);
    idx.push(s0, s1, s2, s0, s2, s3);
  }

  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  col.add(mat, g);
}

// ============================================================================
// 4. Construcción del chasis inclinado, placa interior y patas de goma
// ============================================================================
const tCase = crearTexturasChasis(128);
const tKeys = loadKeycapTexture();

const mats = {
  chasis: new THREE.MeshStandardMaterial({
    name: "chasis_claro",
    map: tCase.map,
    roughnessMap: tCase.roughnessMap,
    roughness: 1.0,
    metalness: 0.14,
  }),
  placa: new THREE.MeshStandardMaterial({
    name: "placa_interruptores",
    color: 0x2f333a,
    roughness: 0.56,
    metalness: 0.50,
  }),
  teclas: new THREE.MeshStandardMaterial({
    name: "teclas_es",
    map: tKeys,
    roughness: 0.72,
    metalness: 0.02,
  }),
  goma: new THREE.MeshStandardMaterial({
    name: "goma_patas",
    color: 0x26292e,
    roughness: 0.90,
    metalness: 0.02,
  }),
};

const col = crearColector();

// 4.1 Cuerpo principal inclinado (su cara superior queda BAJO la placa oscura!)
const wedge = new THREE.Shape();
const yF = -BODY_D / 2;
const yR = BODY_D / 2;
const zBotF = FOOT_H;
const zBotR = FOOT_H + 12.8;
const zTopF = PLATE_Z_FRONT - 1.2; // deja expuesta la placa oscura en y=-66
const zTopR = PLATE_Z_REAR - 1.2;  // deja expuesta la placa oscura en y=+66

// Perfil en coordenadas (y, z)
wedge.moveTo(yF + 1.5, zBotF);
wedge.lineTo(yR - 1.5, zBotR);
wedge.quadraticCurveTo(yR, zBotR + 0.5, yR, zBotR + 2.5);
wedge.lineTo(yR, zTopR - 1.5);
wedge.quadraticCurveTo(yR, zTopR, yR - 1.5, zTopR);
wedge.lineTo(yF + 1.5, zTopF);
wedge.quadraticCurveTo(yF, zTopF, yF, zTopF - 1.5);
wedge.lineTo(yF, zBotF + 1.8);
wedge.quadraticCurveTo(yF, zBotF, yF + 1.5, zBotF);

// Extrusión centrada en X (cuerpo inferior macizo sin hueco)
const rawCase = new THREE.ExtrudeGeometry(wedge, {
  depth: BODY_W - 2.4,
  bevelEnabled: true,
  bevelThickness: 1.2,
  bevelSize: 1.2,
  bevelSegments: 3,
  curveSegments: 8,
});
rawCase.translate(0, 0, -(BODY_W - 2.4) / 2);
// Map (shape.x=y, shape.y=z, extrude.z=x) -> (x, y, z)
{
  const pos = rawCase.getAttribute("position");
  const out = new Float32Array(pos.count * 3);
  for (let i = 0; i < pos.count; i++) {
    const sy = pos.getX(i); // shape X = world Y
    const sz = pos.getY(i); // shape Y = world Z
    const sx = pos.getZ(i); // depth Z = world X
    out[i * 3] = sx;
    out[i * 3 + 1] = sy;
    out[i * 3 + 2] = sz;
  }
  rawCase.setAttribute("position", new THREE.BufferAttribute(out, 3));
  rawCase.computeVertexNormals();
}
// Verify normals point outward? Determinant of (x,y,z) <- (z, x, y) is +1 (even permutation)!
// So winding order is preserved cleanly!
// Drop the top face slightly by trimming a recessed upper bezel: we build the dark plate on top of a lower block
// and a crisp rectangular perimeter bezel around it so the tray is genuinely recessed!
col.add(mats.chasis, rawCase);

// Marco superior perimetral inclinado (rodea el hueco de teclas y crea el reborde claro real)
const bezelShape = rectRedondeado(BODY_W, BODY_D, CORNER_R);
bezelShape.holes.push(huecoRectRedondeado(0, 0, WELL_W, WELL_D, 2.8));
const bezelGeo = extruirZ(bezelShape, 8.2, 0.9, 2, 10);
bezelGeo.translate(0, 0, -2.0);
bezelGeo.rotateX(SLOPE_RAD);
bezelGeo.translate(0, 0, plateZAt(0) - 0.6);
col.add(mats.chasis, bezelGeo);

// Placa oscura interior donde asientan las teclas (visible a través de los huecos reales!)
const plateGeo = new THREE.BoxGeometry(WELL_W + 1.2, WELL_D + 1.2, 1.4);
plateGeo.rotateX(SLOPE_RAD);
plateGeo.translate(0, 0, plateZAt(0) - 0.35);
col.add(mats.placa, plateGeo);

// 4.2 Patas frontales de goma y patas traseras elevadoras con puntera de goma (sin z-fighting en z = 0)
const frontFeetX = [-152, 152];
for (const fx of frontFeetX) {
  const f = cajaRedondeada(26, 9, FOOT_H + 0.8, 0.4, 1);
  f.translate(fx, -54, (FOOT_H + 0.8) / 2);
  col.add(mats.goma, f);
}

// Patas traseras plegables desplegadas (la pieza clara empieza en z=2.0, solo la goma toca z=0)
const rearFeetX = [-140, 140];
for (const fx of rearFeetX) {
  const tipH = 2.2;
  const legZ0 = tipH - 0.2;
  const legH = zBotR + 0.8 - legZ0;
  const leg = cajaRedondeada(18, 12, legH, 0.9, 2);
  leg.translate(fx, 49, legZ0 + legH / 2);
  col.add(mats.chasis, leg);
  const tip = cajaRedondeada(18.6, 12.6, tipH, 0.5, 1);
  tip.translate(fx, 49, tipH / 2);
  col.add(mats.goma, tip);
}

// 4.3 Las 87 teclas mecánicas esculpidas en su posición exacta
for (const k of LAYOUT.keys) {
  addSculptedKeycap(col, mats.teclas, k);
}

// ============================================================================
// 5. Exportación
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 1024 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);
