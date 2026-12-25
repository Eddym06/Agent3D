// objetos/window/modelo.mjs
// Ventana de dos hojas cerrada en madera pintada de blanco cálido, con marco,
// alféizar con vuelo, junquillos, junta oscura, bisagras y manilla de latón mate.
// Cristal transparente (material "cristal"); nada detrás del cristal.
// Unidades: mm. +Z arriba. Cara trasera en y=0, z=0 a media altura, mira a -Y.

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
const [HOLE_W, HOLE_H] = FICHA.medidas.hueco; // [1400, 1500]
const FRAME_W = FICHA.medidas.marco; // 60 mm
const FRAME_D = FICHA.medidas.fondo; // 90 mm
const [SILL_W, SILL_D, SILL_H] = FICHA.medidas.alfeizar; // [1560, 140, 30]

const HW = HOLE_W * 0.5; // 700
const HH = HOLE_H * 0.5; // 750
const INNER_W = HOLE_W - FRAME_W * 2; // 1280
const INNER_H = HOLE_H - FRAME_W * 2; // 1380

// ============================================================================
// 2. Texturas procedurales: madera pintada blanco cálido y latón cepillado
// ============================================================================
function crearMaderaBlancoCalido(size = 256) {
  const alb = new Uint8Array(size * size * 4);
  const rgh = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const grain = Math.sin(y * 0.17) * 2.2 + (hash2(7, y >> 1) - 0.5) * 4.5;
    for (let x = 0; x < size; x++) {
      const fine = (hash2(x, y) - 0.5) * 3.0;
      const streak = (hash2(x >> 3, y) - 0.5) * 3.5;
      const v = grain + fine + streak;
      const i = (y * size + x) * 4;
      // Blanco cálido satinado de carpintería (no blanco puro plano)
      alb[i] = Math.max(0, Math.min(255, Math.round(234 + v * 0.7)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(229 + v * 0.7)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(218 + v * 0.65)));
      alb[i + 3] = 255;

      // Satinado suave (rugosidad ~0.36..0.48)
      const rv = Math.max(88, Math.min(126, Math.round(106 - v * 1.4)));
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

function crearLatonMate(size = 128) {
  const alb = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const streak = (hash2(13, y) - 0.5) * 9;
    for (let x = 0; x < size; x++) {
      const fine = (hash2(x, y) - 0.5) * 4;
      const v = streak + fine;
      const i = (y * size + x) * 4;
      alb[i] = Math.max(0, Math.min(255, Math.round(196 + v)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(166 + v * 0.9)));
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
// 3. Materiales
// ============================================================================
const tWood = crearMaderaBlancoCalido(192);
const tBrass = crearLatonMate(64);

const mats = {
  madera: new THREE.MeshStandardMaterial({
    name: "madera_blanca",
    map: tWood.map,
    roughness: 0.42,
    metalness: 0.0,
  }),
  junta: new THREE.MeshStandardMaterial({
    name: "junta_goma",
    color: 0x2f3134,
    roughness: 0.88,
    metalness: 0.02,
  }),
  laton: new THREE.MeshStandardMaterial({
    name: "laton_mate",
    map: tBrass,
    roughness: 0.34,
    metalness: 0.86,
  }),
  cristal: new THREE.MeshStandardMaterial({
    name: "cristal",
    color: 0xd9e8ee,
    transparent: true,
    opacity: 0.14,
    roughness: 0.06,
    metalness: 0.12,
    depthWrite: false,
  }),
};

// Auxiliar para crear marco rectangular con hueco centrado en plano XZ (extruido hacia -Y)
function crearMarcoXZ(outW, outH, border, depth, rOut = 3.0, rIn = 1.5, bevel = 1.6) {
  const shape = rectRedondeado(outW, outH, rOut);
  shape.holes.push(huecoRectRedondeado(0, 0, outW - border * 2, outH - border * 2, rIn));
  const g = extruirZ(shape, Math.max(1, depth - bevel * 2), bevel, 1, 3);
  // extruirZ va de z=0 a z=depth-2*bevel (+ bevel por cada lado)
  g.translate(0, 0, -(depth - bevel * 2) * 0.5);
  g.rotateX(Math.PI / 2); // ahora profundidad está en Y, ancho en X, alto en Z
  return g;
}

// Auxiliar para hoja con borde interior escalonado
function crearHojaConJunquillo(col, cx, cz, w, h, stileW, sashD, yCenter) {
  // Cuerpo de la hoja
  const sashGeo = crearMarcoXZ(w, h, stileW, sashD, 2.0, 1.0, 1.6);
  sashGeo.translate(cx, yCenter, cz);
  col.add(mats.madera, sashGeo);

  // Junquillo escalonado (cara interior -Y y exterior +Y)
  const innerW = w - stileW * 2;
  const innerH = h - stileW * 2;
  const beadW = 14;
  const beadD = 12;
  for (const sy of [-1, 1]) {
    const bead = crearMarcoXZ(innerW + 4, innerH + 4, beadW, beadD, 1.2, 0.8, 1.4);
    bead.translate(cx, yCenter + sy * (sashD * 0.5 - beadD * 0.5 + 1.5), cz);
    col.add(mats.madera, bead);
  }

  // Junta de goma fina entre junquillo y cristal
  const glassW = innerW - beadW * 2 + 12;
  const glassH = innerH - beadW * 2 + 12;
  const seal = crearMarcoXZ(glassW + 4, glassH + 4, 3.5, 11.0, 0.6, 0.4, 0.3);
  seal.translate(cx, yCenter, cz);
  col.add(mats.junta, seal);

  // Cristal transparente (sin nada detrás)
  const pane = new THREE.BoxGeometry(glassW, 4.0, glassH);
  pane.translate(cx, yCenter, cz);
  col.add(mats.cristal, pane);
}

// ============================================================================
// 4. Ensamblado
// ============================================================================
const col = crearColector();

// 4.1 Marco exterior fijo (1400 x 1500 x 90 mm, cara trasera en y = 0)
const outerFrame = crearMarcoXZ(HOLE_W, HOLE_H, FRAME_W, FRAME_D, 2.5, 1.5, 1.8);
outerFrame.translate(0, -FRAME_D * 0.5, 0);
col.add(mats.madera, outerFrame);

// Galce/rebaje interior del marco y junta perimetral oscura
const innerStop = crearMarcoXZ(INNER_W + 6, INNER_H + 6, 16, 14, 1.2, 0.8, 1.0);
innerStop.translate(0, -14.0, 0);
col.add(mats.madera, innerStop);

const frameSeal = crearMarcoXZ(INNER_W + 2, INNER_H + 2, 5.0, 4.0, 0.8, 0.6, 0.2);
frameSeal.translate(0, -22.5, 0);
col.add(mats.junta, frameSeal);

// 4.2 Dos hojas cerradas simétricas (con leve junta de 4 mm al centro)
const sashGap = 3.0;
const sashTotalW = INNER_W - 6; // 1274
const sashW = (sashTotalW - sashGap) * 0.5; // 635.5
const sashH = INNER_H - 6; // 1374
const sashD = 54.0;
const sashY = -52.0; // de y=-79 a y=-25
const stileW = 58.0;

crearHojaConJunquillo(col, -(sashW * 0.5 + sashGap * 0.5), 0, sashW, sashH, stileW, sashD, sashY);
crearHojaConJunquillo(col, +(sashW * 0.5 + sashGap * 0.5), 0, sashW, sashH, stileW, sashD, sashY);

// Parteluz/tapa-junta central (astrágalo moldurado) cubriendo la unión en la cara interior (-Y)
const astragal = cajaRedondeada(26, 12, sashH - 2, 2.2, 2);
astragal.translate(0, sashY - sashD * 0.5 - 3.5, 0);
col.add(mats.madera, astragal);

// Ranura fina de sombra bajo el encuentro en la cara exterior (+Y)
const backSeal = new THREE.BoxGeometry(5.0, 5.0, sashH - 4);
backSeal.translate(0, sashY + sashD * 0.5 - 1.5, 0);
col.add(mats.junta, backSeal);

// 4.3 Alféizar con vuelo (1560 x 140 x 30 mm) en la parte inferior (z = -780..-750)
// Cara trasera a ras de y = 0, vuelo delantero hacia y = -140
const sill = cajaRedondeada(SILL_W, SILL_D, SILL_H, 3.2, 2);
sill.translate(0, -SILL_D * 0.5, -HH - SILL_H * 0.5);
col.add(mats.madera, sill);

// Moldura inferior/gotero sutil bajo el borde delantero del alféizar
const sillLip = cajaRedondeada(SILL_W - 12, 24, 9, 2.0, 2);
sillLip.translate(0, -SILL_D + 18, -HH - SILL_H - 3.5);
col.add(mats.madera, sillLip);

// 4.4 Bisagras de latón mate (2 por hoja, lado exterior)
for (const sx of [-1, 1]) {
  for (const hz of [-440, 440]) {
    const hx = sx * (INNER_W * 0.5 - 6);
    const hy = sashY - sashD * 0.5 - 4.0;
    const barrel = cilindro(5.8, 5.8, 56, "z", 14);
    barrel.translate(hx, hy, hz);
    col.add(mats.laton, barrel);
    // Tapones redondeados
    for (const sz of [-29, 29]) {
      const cap = cilindro(6.4, 4.6, 5.0, "z", 12);
      cap.translate(hx, hy, hz + sz);
      col.add(mats.laton, cap);
    }
    // Pletina de fijación a la hoja y al marco
    const leafPlate = cajaRedondeada(18, 3.2, 48, 0.8, 1);
    leafPlate.translate(hx - sx * 9, hy + 2.2, hz);
    col.add(mats.laton, leafPlate);
  }
}

// 4.5 Manilla de latón mate en la hoja derecha (cara interior -Y)
const handleX = 34;
const handleZ = -40;
const handleFaceY = sashY - sashD * 0.5 - 2.0;

// Placa/roseta vertical con bordes redondeados
const rose = cajaRedondeada(30, 8.5, 68, 3.0, 2);
rose.translate(handleX, handleFaceY - 2.5, handleZ);
col.add(mats.laton, rose);

// Cuello cilíndrico giratorio
const neck = cilindro(9.5, 11.0, 18.0, "y", 16);
neck.translate(handleX, handleFaceY - 14.0, handleZ + 4);
col.add(mats.laton, neck);

// Eje horizontal corto hacia delante
const hub = cilindro(8.2, 8.2, 16.0, "y", 16);
hub.translate(handleX, handleFaceY - 28.0, handleZ + 4);
col.add(mats.laton, hub);

// Empuñadura curva/biselada hacia abajo (115 mm) con punta redondeada hacia fuera
const leverShape = new THREE.Shape();
leverShape.moveTo(-7.2, 0);
leverShape.lineTo(-5.8, -104);
leverShape.absarc(0, -104, 5.8, Math.PI, 0, false);
leverShape.lineTo(7.2, 0);
leverShape.absarc(0, 0, 7.2, 0, Math.PI, false);
const lever = extruirZ(leverShape, 12.0, 2.4, 2, 10);
lever.rotateX(Math.PI / 2);
lever.translate(handleX, handleFaceY - 30.0, handleZ + 4);
col.add(mats.laton, lever);

// ============================================================================
// 5. Exportación
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);
