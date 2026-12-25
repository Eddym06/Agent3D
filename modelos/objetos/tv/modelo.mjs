// objetos/tv/modelo.mjs
// Televisor plano de 55 pulgadas, apagado, sin marcas ni texto.
// Panel muy fino con marco de 6 mm, pantalla negra con reflejo suave y tinte frío,
// trasera con volumen, rejillas modeladas, hueco de conexiones con puertos reales
// y dos patas de metal en V invertida.
// Unidades: mm. +Z arriba. Origen en el centro de la huella, apoyado en z=0. Mira a -Y.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  extruirZ,
  rectRedondeado,
  cajaRedondeada,
  cilindro,
  hash2,
} from "../../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(__dirname, "ficha.json"), "utf8"));
const OUT_GLB = join(__dirname, "modelo.glb");

// ============================================================================
// 1. Cotas (ficha.json)
// ============================================================================
const [PANEL_W, PANEL_H, PANEL_D] = FICHA.medidas.panel; // [1230, 710, 28]
const STAND_H = FICHA.medidas.altura_hasta_el_panel; // 65 mm
const LEG_DEPTH = FICHA.medidas.fondo_de_patas; // 250 mm

const BEZEL = 6.0; // marco de 6 mm
const CHIN = 11.0; // leve borde inferior sin texto
const PANEL_Z0 = STAND_H; // 65
const PANEL_Z1 = STAND_H + PANEL_H; // 775 (límite 780)
const PANEL_CZ = (PANEL_Z0 + PANEL_Z1) * 0.5; // 420
const FRONT_Y = -PANEL_D * 0.5; // -14
const RIM_BACK_Y = FRONT_Y + 9.0; // -5 (borde perimetral ultrafino)
const BACK_MAX_Y = PANEL_D * 0.5; // +14 (espesor total 28 mm)

// ============================================================================
// 2. Texturas procedurales: carcasa grafito mate y metal cepillado oscuro
// ============================================================================
function crearCarcasaGrafito(size = 128) {
  const alb = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const brush = (hash2(5, y) - 0.5) * 4.5;
    for (let x = 0; x < size; x++) {
      const n = (hash2(x, y) - 0.5) * 5.0 + brush;
      const i = (y * size + x) * 4;
      alb[i] = Math.max(0, Math.min(255, Math.round(42 + n)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(44 + n)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(48 + n)));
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

function crearMetalPatas(size = 96) {
  const alb = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const s = (hash2(11, y) - 0.5) * 8;
    for (let x = 0; x < size; x++) {
      const n = (hash2(x, y) - 0.5) * 3.5 + s;
      const i = (y * size + x) * 4;
      // Titanio/aluminio cepillado oscuro (contraste elegante con la pantalla)
      alb[i] = Math.max(0, Math.min(255, Math.round(108 + n)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(111 + n)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(116 + n)));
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
const tBack = crearCarcasaGrafito(128);
const tLeg = crearMetalPatas(96);

const mats = {
  pantalla: new THREE.MeshStandardMaterial({
    name: "pantalla_apagada",
    color: 0x111720, // negro profundo con tinte frío legible
    roughness: 0.11, // reflejo suave tipo cristal
    metalness: 0.34,
  }),
  marco: new THREE.MeshStandardMaterial({
    name: "marco_metal",
    color: 0x2e3238,
    roughness: 0.34,
    metalness: 0.68,
  }),
  trasera: new THREE.MeshStandardMaterial({
    name: "carcasa_trasera",
    map: tBack,
    roughness: 0.68,
    metalness: 0.14,
  }),
  cavidad: new THREE.MeshStandardMaterial({
    name: "cavidad_oscura",
    color: 0x15171b,
    roughness: 0.92,
    metalness: 0.05,
  }),
  patas: new THREE.MeshStandardMaterial({
    name: "patas_metal",
    map: tLeg,
    roughness: 0.34,
    metalness: 0.78,
  }),
  puertoMetal: new THREE.MeshStandardMaterial({
    name: "puerto_metal",
    color: 0x9fa6b0,
    roughness: 0.28,
    metalness: 0.85,
  }),
  goma: new THREE.MeshStandardMaterial({
    name: "goma_base",
    color: 0x202226,
    roughness: 0.92,
    metalness: 0.02,
  }),
};

// Auxiliar para crear barra/pata inclinada entre dos puntos 3D
function crearPataBarra(pA, pB, wX, dPerp) {
  const dir = new THREE.Vector3().subVectors(pB, pA);
  const len = dir.length();
  const mid = new THREE.Vector3().addVectors(pA, pB).multiplyScalar(0.5);
  const g = cajaRedondeada(wX, dPerp, len, 2.2, 2);
  const quat = new THREE.Quaternion().setFromUnitVectors(
    new THREE.Vector3(0, 0, 1),
    dir.clone().normalize()
  );
  g.applyQuaternion(quat);
  g.translate(mid.x, mid.y, mid.z);
  return g;
}

// ============================================================================
// 4. Ensamblado
// ============================================================================
const col = crearColector();

// 4.1 Marco perimetral ultrafino (1230 x 710 x 9 mm)
const frameGeo = extruirZ(rectRedondeado(PANEL_W, PANEL_H, 5.0), 8.2, 0.8, 1, 5);
frameGeo.rotateX(Math.PI / 2);
frameGeo.translate(0, RIM_BACK_Y - 0.8, PANEL_CZ);
col.add(mats.marco, frameGeo);

// 4.2 Pantalla negra apagada (marco de 6 mm izq/der/arriba, 11 mm abajo)
const scrW = PANEL_W - BEZEL * 2; // 1218
const scrH = PANEL_H - BEZEL - CHIN; // 693
const scrCZ = PANEL_Z0 + CHIN + scrH * 0.5;
const scrGeo = new THREE.BoxGeometry(scrW, 1.0, scrH);
scrGeo.translate(0, FRONT_Y - 0.4, scrCZ);
col.add(mats.pantalla, scrGeo);

// Pequeño sensor IR / módulo inferior centrado bajo el borde (sin texto ni LED encendido)
const irPod = cajaRedondeada(46, 10, 6.0, 1.5, 1);
irPod.translate(0, FRONT_Y + 6.0, PANEL_Z0 - 1.5);
col.add(mats.marco, irPod);

// 4.3 Trasera con volumen (carcasa principal escalonada con hombros suaves + bloque de electrónica)
const backUpper = cajaRedondeada(PANEL_W - 76, 11.0, PANEL_H - 92, 5.0, 2);
backUpper.translate(0, RIM_BACK_Y + 3.5, PANEL_CZ - 10);
col.add(mats.trasera, backUpper);

const backLower = cajaRedondeada(PANEL_W - 140, 19.0, 340, 6.5, 2);
backLower.translate(0, RIM_BACK_Y + 9.5, PANEL_Z0 + 188);
col.add(mats.trasera, backLower);

// Zona VESA central ligeramente marcada con 4 roscas metálicas discretas
const vesaPlate = cajaRedondeada(340, 3.0, 240, 3.0, 1);
vesaPlate.translate(0, BACK_MAX_Y - 1.5, PANEL_CZ - 40);
col.add(mats.trasera, vesaPlate);
for (const vx of [-100, 100]) {
  for (const vz of [-100, 100]) {
    const nut = cilindro(4.2, 4.2, 3.2, "y", 10);
    nut.translate(vx, BACK_MAX_Y - 0.5, PANEL_CZ - 40 + vz);
    col.add(mats.puertoMetal, nut);
  }
}

// 4.4 Rejillas de ventilación modeladas (superiores e inferiores)
for (const vx of [-280, 280]) {
  const ventZ = PANEL_Z1 - 94;
  const recess = cajaRedondeada(270, 4.5, 24, 2.2, 1);
  recess.translate(vx, RIM_BACK_Y + 7.2, ventZ);
  col.add(mats.cavidad, recess);
  for (let i = -3; i <= 3; i++) {
    const slat = cajaRedondeada(258, 3.0, 1.4, 0.3, 1);
    slat.translate(vx, RIM_BACK_Y + 9.0, ventZ + i * 3.0);
    col.add(mats.trasera, slat);
  }
}

// Rejilla lineal inferior de refrigeración/altavoces
const lowVent = cajaRedondeada(760, 4.0, 12, 1.8, 1);
lowVent.translate(0, BACK_MAX_Y - 1.0, PANEL_Z0 + 38);
col.add(mats.cavidad, lowVent);
for (let i = -2; i <= 2; i++) {
  const slat = cajaRedondeada(748, 2.6, 1.1, 0.2, 1);
  slat.translate(0, BACK_MAX_Y + 0.3, PANEL_Z0 + 38 + i * 2.1);
  col.add(mats.trasera, slat);
}

// 4.5 Hueco de conexiones en la trasera (derecha vista desde atrás -> x = +320)
const ioX = 320;
const ioZ = PANEL_Z0 + 185;
const ioBay = cajaRedondeada(180, 6.0, 118, 4.0, 2);
ioBay.translate(ioX, BACK_MAX_Y - 2.0, ioZ);
col.add(mats.cavidad, ioBay);

// Puertos metálicos reales: 3 HDMI, 2 USB, LAN, Óptico
const hdmiYs = [ioZ + 38, ioZ + 20, ioZ + 2];
for (const pz of hdmiYs) {
  const shell = cajaRedondeada(16, 3.5, 6.5, 0.7, 1);
  shell.translate(ioX - 42, BACK_MAX_Y + 0.2, pz);
  col.add(mats.puertoMetal, shell);
  const hole = new THREE.BoxGeometry(12.5, 4.0, 3.6);
  hole.translate(ioX - 42, BACK_MAX_Y + 0.5, pz);
  col.add(mats.cavidad, hole);
}
for (const pz of [ioZ - 20, ioZ - 38]) {
  const usb = cajaRedondeada(16, 3.5, 7.0, 0.6, 1);
  usb.translate(ioX - 42, BACK_MAX_Y + 0.2, pz);
  col.add(mats.puertoMetal, usb);
  const hole = new THREE.BoxGeometry(12.5, 4.0, 4.0);
  hole.translate(ioX - 42, BACK_MAX_Y + 0.5, pz);
  col.add(mats.cavidad, hole);
}
// Ethernet (RJ45)
const lan = cajaRedondeada(18, 4.0, 15, 0.9, 1);
lan.translate(ioX + 26, BACK_MAX_Y + 0.2, ioZ + 12);
col.add(mats.puertoMetal, lan);
const lanHole = new THREE.BoxGeometry(13.5, 4.5, 11.0);
lanHole.translate(ioX + 26, BACK_MAX_Y + 0.5, ioZ + 12);
col.add(mats.cavidad, lanHole);

// Toma de corriente AC empotrada (lado opuesto x = -320)
const acBay = cajaRedondeada(54, 6.0, 34, 3.5, 2);
acBay.translate(-320, BACK_MAX_Y - 2.0, ioZ - 20);
col.add(mats.cavidad, acBay);
for (const dx of [-6, 6]) {
  const pin = cilindro(2.0, 2.0, 5.0, "y", 8);
  pin.translate(-320 + dx, BACK_MAX_Y + 0.2, ioZ - 20);
  col.add(mats.puertoMetal, pin);
}

// 4.6 Dos patas de metal en V invertida (fondo total 250 mm -> y: -125..+125)
const legXPositions = [-430, 430];
const halfFootY = LEG_DEPTH * 0.5 - 6.0; // 119 (con puntera y almohadilla llega a ±125, dentro de ±130)

for (const lx of legXPositions) {
  // Soporte superior fijado bajo el panel
  const mount = cajaRedondeada(42, 34, 16, 2.6, 2);
  mount.translate(lx, 2.0, PANEL_Z0 + 3.0);
  col.add(mats.patas, mount);

  // Brazo delantero en V invertida
  const pTopF = new THREE.Vector3(lx, -4, PANEL_Z0 + 1);
  const pBotF = new THREE.Vector3(lx, -halfFootY, 5.5);
  col.add(mats.patas, crearPataBarra(pTopF, pBotF, 14.5, 13.0));

  // Brazo trasero en V invertida
  const pTopB = new THREE.Vector3(lx, 8, PANEL_Z0 + 1);
  const pBotB = new THREE.Vector3(lx, halfFootY, 5.5);
  col.add(mats.patas, crearPataBarra(pTopB, pBotB, 14.5, 13.0));

  // Almohadillas de goma negras planas en z = 0 exacto
  for (const fy of [-halfFootY, halfFootY]) {
    const pad = cajaRedondeada(18, 22, 4.0, 1.0, 1);
    pad.translate(lx, fy, 2.0);
    col.add(mats.goma, pad);
  }
}

// ============================================================================
// 5. Exportación
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);
