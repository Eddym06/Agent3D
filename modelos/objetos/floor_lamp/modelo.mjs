// objetos/floor_lamp/modelo.mjs
// Lámpara de pie de tres patas de roble torneado con herrajes y casquillos de latón,
// pantalla de lino natural abierta por arriba y por abajo (con grosor real, costura,
// aro metálico y material "pantalla" con luz cálida suave), bombilla y portalámparas dentro.
// Unidades: mm. +Z arriba. Origen en el centro de la huella, apoyada en z=0.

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
const TOTAL_H = FICHA.medidas.alto; // 1520 mm
const [SHADE_D_TOP, SHADE_D_BOT] = FICHA.medidas.pantalla_diametro; // [380, 460]
const SHADE_H = FICHA.medidas.pantalla_alto; // 300 mm
const LEG_SPAN = FICHA.medidas.apertura_de_patas; // 560 mm

const SHADE_R_TOP = SHADE_D_TOP * 0.5; // 190
const SHADE_R_BOT = SHADE_D_BOT * 0.5; // 230
const SHADE_Z1 = TOTAL_H; // 1520
const SHADE_Z0 = TOTAL_H - SHADE_H; // 1220
const FOOT_R = LEG_SPAN * 0.5; // 280 (dentro de ±300)
const HUB_Z = 1192.0; // centro del herraje donde convergen las tres patas

// ============================================================================
// 2. Texturas procedurales: roble cálido, latón cepillado y lino para pantalla
// ============================================================================
function crearRobleCalido(size = 256) {
  const alb = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      // Veta longitudinal de roble con poros suaves
      const warp = Math.sin(y * 0.045 + Math.sin(x * 0.09) * 1.6) * 8.0;
      const ring = Math.sin((x + warp) * 0.42) * 0.5 + 0.5;
      const fine = (hash2(x, y >> 2) - 0.5) * 12;
      const pore = hash2(x, y) > 0.96 ? -18 : 0;
      const v = (ring - 0.5) * 26 + fine + pore;
      const i = (y * size + x) * 4;
      alb[i] = Math.max(0, Math.min(255, Math.round(168 + v)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(126 + v * 0.8)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(82 + v * 0.6)));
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

function crearLatonMate(size = 96) {
  const alb = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const s = (hash2(13, y) - 0.5) * 10;
    for (let x = 0; x < size; x++) {
      const f = (hash2(x, y) - 0.5) * 4;
      const v = s + f;
      const i = (y * size + x) * 4;
      alb[i] = Math.max(0, Math.min(255, Math.round(198 + v)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(167 + v * 0.86)));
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

function crearLinoPantalla(size = 256) {
  const alb = new Uint8Array(size * size * 4);
  const emi = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    const v = y / (size - 1);
    // Gradiente sutil cálido en la luz propia (más luminosa al centro donde está la bombilla)
    const glowGrad = 0.55 + 0.55 * Math.exp(-Math.pow((v - 0.48) / 0.36, 2));
    const weft = (hash2(9, y >> 1) - 0.5) * 0.25;
    for (let x = 0; x < size; x++) {
      const warp = (hash2(x >> 1, 21) - 0.5) * 0.25;
      const weave = ((x + y) % 2 === 0 ? 0.55 : 0.45) + (hash2(x, y) - 0.5) * 0.18 + (weft + warp) * 0.4;
      const tone = 0.9 + weave * 0.14;
      const i = (y * size + x) * 4;
      // Lino crema cálido
      alb[i] = Math.max(0, Math.min(255, Math.round(230 * tone)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(216 * tone)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(190 * tone)));
      alb[i + 3] = 255;

      // Mapa emisivo modulado por la trama y la altura de la bombilla
      const eg = glowGrad * (0.86 + weave * 0.24);
      emi[i] = Math.max(0, Math.min(255, Math.round(255 * eg * 0.95)));
      emi[i + 1] = Math.max(0, Math.min(255, Math.round(210 * eg * 0.95)));
      emi[i + 2] = Math.max(0, Math.min(255, Math.round(148 * eg * 0.95)));
      emi[i + 3] = 255;
    }
  }
  const map = new THREE.DataTexture(alb, size, size, THREE.RGBAFormat);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.ClampToEdgeWrapping;
  map.needsUpdate = true;

  const emissiveMap = new THREE.DataTexture(emi, size, size, THREE.RGBAFormat);
  emissiveMap.colorSpace = THREE.SRGBColorSpace;
  emissiveMap.wrapS = THREE.RepeatWrapping;
  emissiveMap.wrapT = THREE.ClampToEdgeWrapping;
  emissiveMap.needsUpdate = true;

  return { map, emissiveMap };
}

// ============================================================================
// 3. Materiales
// ============================================================================
const tOak = crearRobleCalido(256);
const tBrass = crearLatonMate(96);
const tShade = crearLinoPantalla(256);

const mats = {
  roble: new THREE.MeshStandardMaterial({
    name: "roble_calido",
    map: tOak,
    roughness: 0.62,
    metalness: 0.0,
  }),
  laton: new THREE.MeshStandardMaterial({
    name: "laton_mate",
    map: tBrass,
    roughness: 0.34,
    metalness: 0.86,
  }),
  pantalla: new THREE.MeshStandardMaterial({
    name: "pantalla",
    map: tShade.map,
    emissive: new THREE.Color(0xffd79e),
    emissiveMap: tShade.emissiveMap,
    emissiveIntensity: 0.55,
    roughness: 0.92,
    metalness: 0.0,
    side: THREE.DoubleSide,
  }),
  bombilla: new THREE.MeshStandardMaterial({
    name: "bombilla_calida",
    color: 0xfff5e0,
    emissive: new THREE.Color(0xffdfa8),
    emissiveIntensity: 1.0,
    roughness: 0.25,
    metalness: 0.0,
  }),
  goma: new THREE.MeshStandardMaterial({
    name: "goma_pie",
    color: 0x242321,
    roughness: 0.92,
    metalness: 0.0,
  }),
  cable: new THREE.MeshStandardMaterial({
    name: "cable_tela",
    color: 0x3b352f,
    roughness: 0.92,
    metalness: 0.0,
  }),
};

// ============================================================================
// 4. Ensamblado
// ============================================================================
const col = crearColector();

// 4.1 Pantalla de lino abierta por arriba y por abajo, con grosor real y cantos rematados
const wallT = 4.2;
const shadePts = [
  [SHADE_R_BOT - wallT, SHADE_Z0],
  [SHADE_R_BOT - 1.2, SHADE_Z0 - 1.0],
  [SHADE_R_BOT, SHADE_Z0 + 0.5],
  [SHADE_R_TOP, SHADE_Z1 - 0.5],
  [SHADE_R_TOP - 1.2, SHADE_Z1 + 1.0],
  [SHADE_R_TOP - wallT, SHADE_Z1],
  [SHADE_R_BOT - wallT, SHADE_Z0],
];
col.add(mats.pantalla, revolucionZ(shadePts, 52));

// Costura vertical discreta en la trasera (+Y) siguiendo la inclinación exacta de la pantalla
const seamDir = new THREE.Vector3(0, SHADE_R_TOP - SHADE_R_BOT, SHADE_H);
const seamLen = seamDir.length();
const seam = new THREE.BoxGeometry(3.6, 1.4, seamLen);
seam.rotateX(+Math.atan2(SHADE_R_BOT - SHADE_R_TOP, SHADE_H));
seam.translate(0, (SHADE_R_TOP + SHADE_R_BOT) * 0.5 + 0.2, (SHADE_Z0 + SHADE_Z1) * 0.5);
col.add(mats.pantalla, seam);

// Radio interior real de la pantalla a altura z (para que los aros queden dentro sin atravesar)
function shadeInnerR(z) {
  const t = (z - SHADE_Z0) / SHADE_H;
  return SHADE_R_BOT + (SHADE_R_TOP - SHADE_R_BOT) * t - wallT;
}

// Aros metálicos de latón dentro de la pantalla (inferior y superior)
const rRingBot = shadeInnerR(SHADE_Z0 + 26.0) - 3.0;
const rRingTop = shadeInnerR(SHADE_Z1 - 14.0) - 3.0;
for (const [r, z] of [
  [rRingBot, SHADE_Z0 + 26.0],
  [rRingTop, SHADE_Z1 - 14.0],
]) {
  const ring = new THREE.TorusGeometry(r, 2.6, 10, 48);
  ring.translate(0, 0, z);
  col.add(mats.laton, ring);
}

// 4.2 Estructura interior: vástago central, radios (araña), portalámparas y bombilla
// Cuerpo central de latón que une las patas y sostiene el portalámparas
const hubPts = [
  [0, HUB_Z - 36],
  [24, HUB_Z - 36],
  [28, HUB_Z - 26],
  [30, HUB_Z],
  [28, HUB_Z + 26],
  [22, HUB_Z + 38],
  [11, HUB_Z + 42],
  [11, HUB_Z + 112],
  [0, HUB_Z + 112],
];
col.add(mats.laton, revolucionZ(hubPts, 28));

// 3 varillas radiales (araña) del portalámparas al aro inferior de la pantalla
const spiderZ = SHADE_Z0 + 26.0;
const spiderRing = new THREE.TorusGeometry(22.0, 3.0, 8, 24);
spiderRing.translate(0, 0, spiderZ);
col.add(mats.laton, spiderRing);

for (let i = 0; i < 3; i++) {
  const ang = (i * 2 * Math.PI) / 3 + Math.PI * 0.5;
  const rLen = rRingBot - 20.0;
  const spoke = cilindro(2.4, 2.4, rLen, "x", 8);
  spoke.translate(21.0 + rLen * 0.5, 0, spiderZ);
  spoke.rotateZ(ang);
  col.add(mats.laton, spoke);
}

// Portalámparas E27 en latón
const socketPts = [
  [0, 1296],
  [18, 1296],
  [20, 1304],
  [20, 1344],
  [22, 1348],
  [22, 1354],
  [18, 1356],
  [0, 1356],
];
col.add(mats.laton, revolucionZ(socketPts, 24));

// Bombilla cálida tipo A60 mate dentro de la pantalla
const bulbPts = [
  [0, 1354],
  [14, 1354],
  [17, 1368],
  [24, 1384],
  [31, 1404],
  [30, 1420],
  [22, 1434],
  [10, 1441],
  [0, 1442],
];
col.add(mats.bombilla, revolucionZ(bulbPts, 24));

// 4.3 Tres patas torneadas de roble con herrajes y casquillos de latón
const topLegR = 26.0;
const topLegZ = HUB_Z - 4.0;
const botLegZ = 4.0;

for (let i = 0; i < 3; i++) {
  // Orientación: una pata atrás (+Y), dos delante a ±120° para buena estabilidad visual
  const ang = Math.PI * 0.5 + (i * Math.PI * 2) / 3;
  const pTop = new THREE.Vector3(Math.cos(ang) * topLegR, Math.sin(ang) * topLegR, topLegZ);
  const pBot = new THREE.Vector3(Math.cos(ang) * FOOT_R, Math.sin(ang) * FOOT_R, botLegZ);
  const dir = new THREE.Vector3().subVectors(pBot, pTop);
  const len = dir.length();
  const quat = new THREE.Quaternion().setFromUnitVectors(
    new THREE.Vector3(0, 0, 1),
    dir.clone().normalize()
  );

  // Herraje/bisagra de latón en el encuentro con el núcleo central
  const clevis = cilindro(19.5, 20.5, 58.0, "z", 18);
  clevis.translate(0, 0, 22.0);
  clevis.applyQuaternion(quat);
  clevis.translate(pTop.x, pTop.y, pTop.z);
  col.add(mats.laton, clevis);

  // Perfil torneado de la pata de roble (más gruesa arriba, afinada con elegancia abajo)
  const oakPts = [
    [0, 46],
    [18.8, 46],
    [19.2, 120],
    [18.4, 280],
    [16.8, 520],
    [14.8, 760],
    [12.6, 980],
    [11.2, len - 78],
    [0, len - 78],
  ];
  const legGeo = revolucionZ(oakPts, 20);
  legGeo.applyQuaternion(quat);
  legGeo.translate(pTop.x, pTop.y, pTop.z);
  col.add(mats.roble, legGeo);

  // Anillo torneado sutil de latón a modo de detalle en el arranque del roble
  const trimPts = [
    [18.6, 44],
    [20.2, 46],
    [20.2, 54],
    [18.8, 56],
  ];
  const trim = revolucionZ(trimPts, 20);
  trim.applyQuaternion(quat);
  trim.translate(pTop.x, pTop.y, pTop.z);
  col.add(mats.laton, trim);

  // Casquillo/contera de latón inferior
  const ferrulePts = [
    [0, len - 80],
    [11.8, len - 80],
    [11.4, len - 54],
    [10.2, len - 18],
    [9.2, len + 2],
    [0, len + 2],
  ];
  const ferrule = revolucionZ(ferrulePts, 18);
  ferrule.applyQuaternion(quat);
  ferrule.translate(pTop.x, pTop.y, pTop.z);
  col.add(mats.laton, ferrule);

  // Taco de goma plano apoyado en z = 0 exacto
  const pad = cilindro(9.6, 10.6, 4.5, "z", 14);
  pad.translate(pBot.x, pBot.y, 2.25);
  col.add(mats.goma, pad);
}

// 4.4 Cable textil discreto bajando desde el núcleo central hasta el suelo
const cordPts = [];
const N_CORD = 20;
for (let i = 0; i <= N_CORD; i++) {
  const t = i / N_CORD;
  const z = (HUB_Z - 32) * (1 - t) + 3.0 * t;
  const x = Math.sin(t * Math.PI * 1.4) * 14.0 * Math.sin(t * Math.PI);
  const y = 8.0 + Math.pow(t, 1.8) * 110.0;
  cordPts.push(new THREE.Vector3(x, y, Math.max(3.0, z)));
}
cordPts.push(new THREE.Vector3(8.0, 148.0, 3.0));
cordPts.push(new THREE.Vector3(24.0, 180.0, 3.0));
const cordCurve = new THREE.CatmullRomCurve3(cordPts);
const cordGeo = new THREE.TubeGeometry(cordCurve, 24, 3.0, 8, false);
const cordPos = cordGeo.attributes.position;
for (let i = 0; i < cordPos.count; i++) {
  if (cordPos.getZ(i) < 0.2) cordPos.setZ(i, 0.2);
}
cordPos.needsUpdate = true;
cordGeo.computeVertexNormals();
col.add(mats.cable, cordGeo);

// Pequeño prensaestopas de latón bajo el núcleo central
const strain = cilindro(6.2, 5.2, 16.0, "z", 12);
strain.translate(0, 8.0, HUB_Z - 42);
col.add(mats.laton, strain);

// ============================================================================
// 5. Exportación
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 512 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);
