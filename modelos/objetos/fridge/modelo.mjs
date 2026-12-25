// objetos/fridge/modelo.mjs
// Nevera combi moderna de dos puertas (congelador abajo) en blanco cálido mate,
// cantos ligeramente curvos, goma y rendija entre puertas, tiradores verticales empotrados
// y zócalo con rejilla real. Sin pantalla ni dispensador.
// Unidades: mm. +Z arriba. Origen: centro de la huella en el suelo (z=0). Puertas miran a -Y.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  extruirY,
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
const [BODY_W, BODY_D, TOTAL_H] = FICHA.medidas.cuerpo; // [600, 650, 1850]
const DOOR_T = FICHA.medidas.puerta_grosor; // 55 mm
const FREEZER_H = FICHA.medidas.congelador_alto; // 620 mm

const FOOT_H = 22.0; // patas regulables en z = 0..22
const PLINTH_H = 58.0; // zócalo con rejilla en z = 22..80
const BODY_Z0 = FOOT_H + PLINTH_H; // 80
const BODY_Z1 = TOTAL_H; // 1850
const BODY_H = BODY_Z1 - BODY_Z0; // 1770

// Posición en Y ajustada exactamente al límite [-375, +330]
const BACK_Y = 325.0;
const FRONT_CARCASS_Y = -314.0; // fondo de la carcasa (639 mm de profundidad)
const GASKET_D = 5.0; // goma visible en la rendija
const DOOR_BACK_Y = FRONT_CARCASS_Y - GASKET_D; // -319
const DOOR_FRONT_Y = DOOR_BACK_Y - DOOR_T; // -374 (dentro del límite -375!)

// Puertas verticales (congelador abajo 620 mm, rendija de 14 mm, frigorífico arriba)
const FRZ_Z0 = BODY_Z0 + 2.0; // 82
const FRZ_Z1 = FRZ_Z0 + FREEZER_H; // 702
const DOOR_GAP = 14.0; // rendija clara con goma visible entre puertas
const FRD_Z0 = FRZ_Z1 + DOOR_GAP; // 716
const FRD_Z1 = BODY_Z1 - 6.0; // 1844

// ============================================================================
// 2. Texturas procedurales: blanco cálido mate + acero cepillado suave para detalles
// ============================================================================
function crearBlancoCalido(size = 256) {
  const alb = new Uint8Array(size * size * 4);
  const rgh = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      // Micrograno muy fino de esmalte satinado-mate (nunca plástico liso)
      const n1 = hash2(x, y) - 0.5;
      const g = n1 * 4.0;
      const i = (y * size + x) * 4;
      // Blanco cálido roto (tipo tiza/arena muy suave)
      alb[i] = Math.max(0, Math.min(255, Math.round(231 + g)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(228 + g)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(221 + g)));
      alb[i + 3] = 255;

      const rv = Math.max(106, Math.min(156, Math.round(130 + n1 * 18)));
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

function crearLateralCalido(size = 256) {
  const alb = new Uint8Array(size * size * 4);
  const rgh = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const n1 = hash2(x, y) - 0.5;
      const g = n1 * 4.5;
      const i = (y * size + x) * 4;
      // Lateral ligeramente más grisáceo-cálido (chapa texturizada mate)
      alb[i] = Math.max(0, Math.min(255, Math.round(218 + g)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(216 + g)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(210 + g)));
      alb[i + 3] = 255;

      const rv = Math.max(135, Math.min(182, Math.round(158 + n1 * 18)));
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
// 3. Constructor de puerta con cantos curvos y tirador vertical empotrado real
// ============================================================================
/**
 * Construye una puerta de cantos ligeramente curvos (RoundedBox) dividida limpiamente
 * alrededor del canal del tirador vertical empotrado en el lado izquierdo (+X o -X).
 * Aquí colocamos los tiradores en el borde izquierdo (-X) o derecho (+X)?
 * Por ergonomía estándar (bisagras a la derecha +X), el tirador va en el lado izquierdo (-X)!
 */
function buildDoorWithRecessedHandle(col, mats, z0, z1, hZ0, hZ1) {
  const bevel = 4.5;
  const w = BODY_W - 2.0 - bevel * 2; // 589 mm núcleo -> 598 mm exactos con bisel
  const hw = w * 0.5;
  const zMin = z0 + bevel;
  const zMax = z1 - bevel;
  const notchW = 24.0;
  const rOut = 5.0;
  const rIn = 6.0;

  // Contorno único continuo en el plano (X, Z) con muesca real para el tirador en -X:
  // cero costuras verticales en la cara frontal de la puerta!
  const sh = new THREE.Shape();
  sh.moveTo(-hw + rOut, zMin);
  sh.lineTo(hw - rOut, zMin);
  sh.quadraticCurveTo(hw, zMin, hw, zMin + rOut);
  sh.lineTo(hw, zMax - rOut);
  sh.quadraticCurveTo(hw, zMax, hw - rOut, zMax);
  sh.lineTo(-hw + rOut, zMax);
  sh.quadraticCurveTo(-hw, zMax, -hw, zMax - rOut);
  // Bajada hasta la muesca del tirador empotrado en -X
  sh.lineTo(-hw, hZ1 + rIn);
  sh.quadraticCurveTo(-hw, hZ1, -hw + rIn, hZ1);
  sh.lineTo(-hw + notchW - rIn, hZ1);
  sh.quadraticCurveTo(-hw + notchW, hZ1, -hw + notchW, hZ1 - rIn);
  sh.lineTo(-hw + notchW, hZ0 + rIn);
  sh.quadraticCurveTo(-hw + notchW, hZ0, -hw + notchW - rIn, hZ0);
  sh.lineTo(-hw + rIn, hZ0);
  sh.quadraticCurveTo(-hw, hZ0, -hw, hZ0 - rIn);
  sh.lineTo(-hw, zMin + rOut);
  sh.quadraticCurveTo(-hw, zMin, -hw + rOut, zMin);

  // Panel frontal continuo de puerta (32 mm delanteros con bisel suave de 4.5 mm)
  const frontDepth = 32.0;
  const frontGeo = extruirY(sh, frontDepth, bevel, 3, 10);
  frontGeo.translate(0, DOOR_FRONT_Y + frontDepth * 0.5, 0);
  col.add(mats.puerta, frontGeo);

  // Hoja trasera completa (25 mm traseros) que cierra el fondo del hueco del tirador
  const rearDepth = DOOR_T - frontDepth + 4.0;
  const rearGeo = cajaRedondeada(BODY_W - 4.0, rearDepth, (z1 - z0) - 2.0, 5.0, 2);
  rearGeo.translate(0, DOOR_BACK_Y - rearDepth * 0.5, (z0 + z1) * 0.5);
  col.add(mats.puerta, rearGeo);

  // Forro oscuro/satinado interior del canal del tirador empotrado
  const pocketCZ = (hZ0 + hZ1) * 0.5;
  const pocketH = hZ1 - hZ0 + bevel * 1.2;
  const liner = cajaRedondeada(19.0, 12.0, pocketH, 2.5, 2);
  liner.translate(-hw - bevel + 11.5, DOOR_FRONT_Y + frontDepth - 4.0, pocketCZ);
  col.add(mats.tiradorInterior, liner);

  // Fina moldura vertical de aluminio cepillado en el labio interior del agarre
  const trim = cajaRedondeada(3.0, 18.0, pocketH - 4.0, 1.0, 1);
  trim.translate(-hw + notchW - 2.0, DOOR_FRONT_Y + 15.0, pocketCZ);
  col.add(mats.aluminio, trim);
}

// ============================================================================
// 4. Materiales
// ============================================================================
const tFront = crearBlancoCalido(256);
const tSide = crearLateralCalido(256);

const mats = {
  puerta: new THREE.MeshStandardMaterial({
    name: "blanco_calido_puerta",
    map: tFront.map,
    roughnessMap: tFront.roughnessMap,
    roughness: 1.0,
    metalness: 0.08,
  }),
  carcasa: new THREE.MeshStandardMaterial({
    name: "blanco_calido_cuerpo",
    map: tSide.map,
    roughnessMap: tSide.roughnessMap,
    roughness: 1.0,
    metalness: 0.10,
  }),
  goma: new THREE.MeshStandardMaterial({
    name: "goma_junta",
    color: 0x3b3e42,
    roughness: 0.88,
    metalness: 0.03,
  }),
  zocalo: new THREE.MeshStandardMaterial({
    name: "zocalo_oscuro",
    color: 0x2c2f34,
    roughness: 0.72,
    metalness: 0.15,
  }),
  tiradorInterior: new THREE.MeshStandardMaterial({
    name: "interior_tirador",
    color: 0x4b4f54,
    roughness: 0.62,
    metalness: 0.18,
  }),
  aluminio: new THREE.MeshStandardMaterial({
    name: "acento_aluminio",
    color: 0xbec2c6,
    roughness: 0.30,
    metalness: 0.86,
  }),
  cavidad: new THREE.MeshStandardMaterial({
    name: "cavidad_rejilla",
    color: 0x16181c,
    roughness: 0.94,
    metalness: 0.05,
  }),
};

// ============================================================================
// 5. Ensamblado
// ============================================================================
const col = crearColector();

// 5.1 Carcasa principal (600 x 639 x 1770 mm, z = 80..1850)
const carcassD = BACK_Y - FRONT_CARCASS_Y; // 639
const carcass = cajaRedondeada(BODY_W, carcassD, BODY_H, 4.5, 2);
carcass.translate(0, (BACK_Y + FRONT_CARCASS_Y) * 0.5, (BODY_Z0 + BODY_Z1) * 0.5);
col.add(mats.carcasa, carcass);

// 5.2 Gomas magnéticas oscuras detrás de ambas puertas (visibles en la rendija real!)
const frzGasket = cajaRedondeada(BODY_W - 18, GASKET_D + 3.0, FREEZER_H - 14, 3.0, 1);
frzGasket.translate(0, FRONT_CARCASS_Y - GASKET_D * 0.5, (FRZ_Z0 + FRZ_Z1) * 0.5);
col.add(mats.goma, frzGasket);

const frdGasket = cajaRedondeada(BODY_W - 18, GASKET_D + 3.0, FRD_Z1 - FRD_Z0 - 14, 3.0, 1);
frdGasket.translate(0, FRONT_CARCASS_Y - GASKET_D * 0.5, (FRD_Z0 + FRD_Z1) * 0.5);
col.add(mats.goma, frdGasket);

// Franja divisoria oscura horizontal (pared entre congelador y nevera visible en la rendija)
const dividerStrip = cajaRedondeada(BODY_W - 16, 12.0, DOOR_GAP + 6.0, 1.5, 1);
dividerStrip.translate(0, FRONT_CARCASS_Y - 2.0, (FRZ_Z1 + FRD_Z0) * 0.5);
col.add(mats.goma, dividerStrip);

// 5.3 Dos puertas blanco cálido mate con cantos curvos y tiradores verticales empotrados
// Puerta del frigorífico (arriba: z = 716..1844, tirador en zona media-baja accesible)
buildDoorWithRecessedHandle(col, mats, FRD_Z0, FRD_Z1, 790, 1140);
// Puerta del congelador (abajo: z = 82..702, tirador en zona superior accesible)
buildDoorWithRecessedHandle(col, mats, FRZ_Z0, FRZ_Z1, 410, 646);

// 5.4 Zócalo inferior con rejilla de ventilación HECHA (z = 22..82)
const plinth = cajaRedondeada(BODY_W - 8.0, carcassD - 6.0, PLINTH_H + 2.0, 3.0, 1);
plinth.translate(0, (BACK_Y + FRONT_CARCASS_Y) * 0.5 - 3.0, FOOT_H + PLINTH_H * 0.5);
col.add(mats.zocalo, plinth);

// Faldón delantero bajo la puerta del congelador con lamas reales visibles
const kickY = DOOR_FRONT_Y + 14.0;
const kickPanel = cajaRedondeada(BODY_W - 10.0, 36.0, PLINTH_H + 2.0, 2.0, 1);
kickPanel.translate(0, kickY + 18.0, FOOT_H + PLINTH_H * 0.5);
col.add(mats.zocalo, kickPanel);

// Cavidad y 4 lamas horizontales reales de ventilación del condensador en el zócalo
const grillW = BODY_W - 88.0;
const grillRecess = cajaRedondeada(grillW, 8.0, 36.0, 2.0, 1);
grillRecess.translate(0, kickY + 1.5, FOOT_H + 27.0);
col.add(mats.cavidad, grillRecess);

for (let i = 0; i < 4; i++) {
  const slatZ = FOOT_H + 14.0 + i * 8.6;
  const slat = cajaRedondeada(grillW - 8.0, 5.0, 3.2, 0.8, 1);
  slat.translate(0, kickY - 0.8, slatZ);
  col.add(mats.tiradorInterior, slat);
}

// 5.5 Cuatro patas regulables de apoyo exacto en z = 0
for (const [fx, fy] of [[-245, -295], [245, -295], [-245, 265], [245, 265]]) {
  const foot = cilindro(20.0, 24.0, FOOT_H + 4.0, "z", 20);
  foot.translate(fx, fy, (FOOT_H + 4.0) * 0.5);
  col.add(mats.cavidad, foot);
}

// 5.6 Tapas discretas de bisagra en el lado derecho (+X) superior e intermedia
const topHinge = cajaRedondeada(42.0, 62.0, 10.0, 2.5, 1);
topHinge.translate(BODY_W * 0.5 - 32.0, FRONT_CARCASS_Y - 12.0, BODY_Z1 - 5.0);
col.add(mats.carcasa, topHinge);

const midHinge = cilindro(5.5, 5.5, DOOR_GAP + 2.0, "z", 14);
midHinge.translate(BODY_W * 0.5 - 24.0, FRONT_CARCASS_Y - 14.0, (FRZ_Z1 + FRD_Z0) * 0.5);
col.add(mats.aluminio, midHinge);

// 5.7 Panel trasero técnico limpio (+Y)
const rearCover = cajaRedondeada(BODY_W - 86, 6.0, 420, 3.0, 1);
rearCover.translate(0, BACK_Y + 0.5, BODY_Z0 + 250);
col.add(mats.zocalo, rearCover);

// ============================================================================
// 6. Exportación
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 1024 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);