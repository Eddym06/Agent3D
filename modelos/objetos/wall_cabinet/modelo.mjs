// objetos/wall_cabinet/modelo.mjs
// Armario alto de cocina de dos puertas en verde salvia mate, costados y bajo de roble,
// tiradores finos de latón cepillado y tira de luz LED empotrada apagada.
// Unidades: mm. +Z arriba. Origen: centro de la cara trasera (y=0), z=0 a media altura. Frente a -Y.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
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
const [CAB_W, CAB_D, CAB_H] = FICHA.medidas.cuerpo; // [800, 340, 700]
const DOOR_T = FICHA.medidas.puerta_grosor; // 20 mm
const DOOR_GAP = FICHA.medidas.rendija_entre_puertas; // 3 mm

const SIDE_T = 18.0; // costados de roble de 18 mm
const BOT_T = 20.0; // tablero inferior de roble de 20 mm
const FRONT_CARCASS_Y = -CAB_D; // -340
const DOOR_BACK_Y = FRONT_CARCASS_Y - 2.0; // -342 (holgura real de 2 mm)
const DOOR_FRONT_Y = DOOR_BACK_Y - DOOR_T; // -362

// Puertas casi a paño con margen exterior fino de 2 mm por lado y 2 mm arriba/abajo
const DOOR_OUT_MARGIN = 2.0;
const DOOR_W = (CAB_W - DOOR_OUT_MARGIN * 2 - DOOR_GAP) * 0.5; // 396.5 mm cada puerta
const DOOR_H = CAB_H - DOOR_OUT_MARGIN * 2; // 696 mm

// ============================================================================
// 2. Texturas procedurales: salvia mate, roble natural y latón cepillado
// ============================================================================
function crearSalviaMate(size = 256) {
  const alb = new Uint8Array(size * size * 4);
  const rgh = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const fine = (hash2(x, y) - 0.5) * 4.0;
      const cloud =
        Math.sin((x / size) * Math.PI * 2 * 1.0 + 0.4) *
        Math.cos((y / size) * Math.PI * 2 * 1.0 - 0.7) *
        1.0;
      const v = fine + cloud;
      const i = (y * size + x) * 4;
      // Verde salvia cálido mate (lacado seda/supermate actual)
      alb[i] = Math.max(0, Math.min(255, Math.round(134 + v)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(150 + v)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(132 + v)));
      alb[i + 3] = 255;

      const rv = Math.max(185, Math.min(228, Math.round(206 + fine * 2.0)));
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

function crearRobleNatural(size = 256) {
  const alb = new Uint8Array(size * size * 4);
  const rgh = new Uint8Array(size * size * 4);
  const rowTone = new Float32Array(size);
  for (let y = 0; y < size; y++) {
    rowTone[y] = (hash2(13, y) - 0.5) * 14.0 + (hash2(37, y >> 1) - 0.5) * 9.0;
  }
  for (let y = 0; y < size; y++) {
    const vNorm = y / size;
    for (let x = 0; x < size; x++) {
      const uNorm = x / size;
      // Veta recta y fina de chapa de roble europeo (sin ondas tipo cebra)
      const warp = Math.sin(uNorm * Math.PI * 2 + vNorm * 0.6) * 0.014;
      const ring = Math.sin((vNorm + warp) * Math.PI * 18) * 3.5;
      const fiber = (hash2(x >> 3, y) - 0.5) * 9.0;
      const pore = hash2(x, y) > 0.96 ? -11.0 : 0.0;
      const fine = (hash2(x, y) - 0.5) * 3.0;
      const g = rowTone[y] * 0.55 + ring + fiber + pore + fine;

      const i = (y * size + x) * 4;
      // Roble europeo cálido natural
      alb[i] = Math.max(0, Math.min(255, Math.round(178 + g * 1.05)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(142 + g * 0.88)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(99 + g * 0.65)));
      alb[i + 3] = 255;

      const rv = Math.max(150, Math.min(216, Math.round(180 - ring * 1.6 + (pore < 0 ? 18 : 0) + fine)));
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

function crearLatonCepillado(size = 128) {
  const alb = new Uint8Array(size * size * 4);
  const rgh = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const streak = (hash2(5, y) - 0.5) * 12;
    for (let x = 0; x < size; x++) {
      const fine = (hash2(x, y) - 0.5) * 4;
      const v = streak + fine;
      const i = (y * size + x) * 4;
      alb[i] = Math.max(0, Math.min(255, Math.round(198 + v)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(166 + v * 0.9)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(108 + v * 0.7)));
      alb[i + 3] = 255;

      const rv = Math.max(58, Math.min(108, Math.round(80 - v * 1.4)));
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
// 3. Materiales
// ============================================================================
const tSage = crearSalviaMate(256);
const tOak = crearRobleNatural(256);
const tBrass = crearLatonCepillado(128);

const mats = {
  salvia: new THREE.MeshStandardMaterial({
    name: "verde_salvia_mate",
    map: tSage.map,
    roughnessMap: tSage.roughnessMap,
    roughness: 1.0,
    metalness: 0.04,
  }),
  roble: new THREE.MeshStandardMaterial({
    name: "roble_natural",
    map: tOak.map,
    roughnessMap: tOak.roughnessMap,
    roughness: 1.0,
    metalness: 0.03,
  }),
  laton: new THREE.MeshStandardMaterial({
    name: "laton_cepillado",
    map: tBrass.map,
    roughnessMap: tBrass.roughnessMap,
    roughness: 1.0,
    metalness: 0.90,
  }),
  sombra: new THREE.MeshStandardMaterial({
    name: "sombra_rendija",
    color: 0x202322,
    roughness: 0.92,
    metalness: 0.04,
  }),
  perfilAlu: new THREE.MeshStandardMaterial({
    name: "perfil_led_alu",
    color: 0x9aa0a6,
    roughness: 0.36,
    metalness: 0.80,
  }),
  difusorLed: new THREE.MeshStandardMaterial({
    name: "difusor_led_apagado",
    color: 0xd9d8d2,
    roughness: 0.42,
    metalness: 0.02,
  }),
};

// ============================================================================
// 4. Ensamblado
// ============================================================================
const col = crearColector();

// 4.1 Cuerpo interior oscuro (queda oculto pero asoma real por la rendija de 3 mm y holgura de 2 mm)
const innerBox = new THREE.BoxGeometry(CAB_W - SIDE_T * 2 - 4, CAB_D - 28, CAB_H - BOT_T - 24);
innerBox.translate(0, -CAB_D * 0.5, 4);
col.add(mats.sombra, innerBox);

// 4.2 Costados de roble (izquierdo y derecho, 18 mm de grosor, y = -340..0)
const sideL = cajaRedondeada(SIDE_T, CAB_D, CAB_H, 1.2, 1);
sideL.translate(-CAB_W * 0.5 + SIDE_T * 0.5, -CAB_D * 0.5, 0);
col.add(mats.roble, sideL);

const sideR = cajaRedondeada(SIDE_T, CAB_D, CAB_H, 1.2, 1);
sideR.translate(CAB_W * 0.5 - SIDE_T * 0.5, -CAB_D * 0.5, 0);
col.add(mats.roble, sideR);

// 4.3 Tablero superior de roble (entre los costados para evitar planos coincidentes)
const innerW = CAB_W - SIDE_T * 2;
const topPanel = cajaRedondeada(innerW, CAB_D, 18.0, 1.0, 1);
topPanel.translate(0, -CAB_D * 0.5, CAB_H * 0.5 - 9.0);
col.add(mats.roble, topPanel);

// 4.4 Cara inferior de roble con cajeado real para la tira de luz LED apagada
// Dividimos el fondo en dos bandas (delantera y trasera) + extremos para crear el canal real empotrado!
const LED_Y = -CAB_D + 96; // a 96 mm del borde frontal (ilumina justo la encimera)
const LED_W = 660;
const LED_D = 18;
const LED_Z_BOT = -CAB_H * 0.5; // -350

const botFrontD = Math.abs(-CAB_D - (LED_Y - LED_D * 0.5)); // 87 mm
const botFront = cajaRedondeada(innerW, botFrontD, BOT_T, 0.8, 1);
botFront.translate(0, -CAB_D + botFrontD * 0.5, LED_Z_BOT + BOT_T * 0.5);
col.add(mats.roble, botFront);

const botBackD = Math.abs(0 - (LED_Y + LED_D * 0.5)); // 235 mm
const botBack = cajaRedondeada(innerW, botBackD, BOT_T, 0.8, 1);
botBack.translate(0, -botBackD * 0.5, LED_Z_BOT + BOT_T * 0.5);
col.add(mats.roble, botBack);

// Tapas laterales del canal empotrado (cierran el hueco a izquierda y derecha de la tira LED)
const endW = (innerW - LED_W) * 0.5;
for (const side of [-1, 1]) {
  const cap = cajaRedondeada(endW, LED_D + 0.6, BOT_T, 0.4, 1);
  cap.translate(side * (LED_W * 0.5 + endW * 0.5), LED_Y, LED_Z_BOT + BOT_T * 0.5);
  col.add(mats.roble, cap);
}

// Fondo superior del cajeado
const channelBack = new THREE.BoxGeometry(LED_W + 4, LED_D + 4, 4.0);
channelBack.translate(0, LED_Y, LED_Z_BOT + 12.0);
col.add(mats.perfilAlu, channelBack);

// Perfil de aluminio empotrado con finas alas al ras de z = -350
for (const dy of [-LED_D * 0.5 + 1.2, LED_D * 0.5 - 1.2]) {
  const wing = cajaRedondeada(LED_W, 2.8, 10.5, 0.4, 1);
  wing.translate(0, LED_Y + dy, LED_Z_BOT + 5.6);
  col.add(mats.perfilAlu, wing);
}
// Difusor acrílico mate APAGADO (ligeramente remetido 2.5 mm dentro del perfil de aluminio)
const diffuser = cajaRedondeada(LED_W - 6, LED_D - 5.2, 4.0, 0.5, 1);
diffuser.translate(0, LED_Y, LED_Z_BOT + 4.8);
col.add(mats.difusorLed, diffuser);

// 4.5 Trasera limpia de cierre encajada ENTRE costados, techo y fondo (sin parpadeo en y = 0)
const backPanel = new THREE.BoxGeometry(innerW - 0.5, 8.0, CAB_H - BOT_T - 18.0 - 0.5);
backPanel.translate(0, -4.0, (BOT_T - 18.0) * 0.5);
col.add(mats.roble, backPanel);

// Pequeña banda de canto vertical delantero oscuro en la juntura central (detrás de la rendija de 3 mm)
const centerShadow = new THREE.BoxGeometry(24, 10, CAB_H - 12);
centerShadow.translate(0, FRONT_CARCASS_Y + 2.0, 0);
col.add(mats.sombra, centerShadow);

// 4.6 Dos puertas lisas verde salvia mate con canto biselado (rendija real de 3 mm)
const doorCX = DOOR_GAP * 0.5 + DOOR_W * 0.5;
for (const side of [-1, 1]) {
  const door = cajaRedondeada(DOOR_W, DOOR_T, DOOR_H, 2.4, 2);
  door.translate(side * doorCX, DOOR_BACK_Y - DOOR_T * 0.5, 0);
  col.add(mats.salvia, door);
}

// 4.7 Tiradores de barra finos de latón cepillado (verticales, parte inferior interior)
// Siguen el estilo actual: cerca de la rendija y cómodos para abrir desde abajo
const HANDLE_H = 148.0;
const HANDLE_CZ = -CAB_H * 0.5 + 112.0; // centro a z = -238
const HANDLE_X_OFF = 38.0; // a 38 mm del centro
const HANDLE_Y = DOOR_FRONT_Y - 8.5; // sobresale hasta y ≈ -373.7 (dentro de límite -375)

for (const side of [-1, 1]) {
  const hx = side * HANDLE_X_OFF;
  // Dos soportes cilíndricos finos que unen la barra a la puerta con pequeña arandela base
  for (const dz of [-HANDLE_H * 0.5 + 20, HANDLE_H * 0.5 - 20]) {
    const washer = cilindro(4.8, 4.8, 1.4, "y", 16);
    washer.translate(hx, DOOR_FRONT_Y - 0.6, HANDLE_CZ + dz);
    col.add(mats.laton, washer);

    const post = cilindro(2.8, 2.8, 8.2, "y", 14);
    post.translate(hx, DOOR_FRONT_Y - 4.3, HANDLE_CZ + dz);
    col.add(mats.laton, post);
  }
  // Barra vertical fina cilíndrica con extremos suavemente redondeados
  const bar = cajaRedondeada(6.4, 6.4, HANDLE_H, 2.8, 2);
  bar.translate(hx, HANDLE_Y, HANDLE_CZ);
  col.add(mats.laton, bar);
}

// ============================================================================
// 5. Exportación
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 1024 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);