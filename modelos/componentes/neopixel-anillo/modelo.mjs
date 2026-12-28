// modelos/componentes/neopixel-anillo/modelo.mjs
// Anillo de 16 LED RGB direccionables 5050 (tipo WS2812B), Ø exterior 44.5 mm / Ø interior 31.7 mm.
// Cada LED tiene su propio material led_0..led_15 para poder encenderlos por separado.
// Unidades: mm, +Z arriba, origen en el centro inferior (z = 0).

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addVia,
  addSerigrafia,
  addLed5050,
  addCapacitorSMD,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const OUT = dirname(fileURLToPath(import.meta.url));

const R_OUT = 44.5 / 2; // 22.25
const R_IN = 31.7 / 2;  // 15.85
const R_LED = (R_OUT + R_IN) / 2; // 19.05
const T = 1.6;
const Z_TOP = T;

const baseMats = crearMaterialesElectronica();
const mats = {
  pcbMask: new THREE.MeshStandardMaterial({
    name: "pcbMask",
    color: 0x1b1e23,
    roughness: 0.56,
    metalness: 0.06,
  }),
  pcbEdge: baseMats.pcbEdge,
  silkWhite: baseMats.silkWhite,
  solderSilver: baseMats.solderSilver,
  smdCapTan: baseMats.smdCapTan,
  cavityDark: baseMats.cavityDark,
};

// 16 materiales individuales led_0..led_15 (con suave matiz arcoíris en reposo / encendidos)
const ledMats = [];
for (let i = 0; i < 16; i++) {
  const hue = (i / 16);
  const c = new THREE.Color().setHSL(hue, 0.86, 0.52);
  const m = new THREE.MeshStandardMaterial({
    name: `led_${i}`,
    color: c,
    emissive: c.clone().multiplyScalar(0.24),
    emissiveIntensity: 0.6,
    roughness: 0.20,
    metalness: 0.04,
  });
  ledMats.push(m);
}

const col = crearColector();

// 1. PCB circular en sándwich (FR-4 + máscara negra arriba y abajo)
function makeRingGeo(rOut, rIn, depth, segs = 64) {
  const s = new THREE.Shape();
  s.absarc(0, 0, rOut, 0, Math.PI * 2, false);
  const h = new THREE.Path();
  h.absarc(0, 0, rIn, 0, Math.PI * 2, true);
  s.holes.push(h);
  return new THREE.ExtrudeGeometry(s, { depth, bevelEnabled: false, curveSegments: segs });
}

// Helper ligero de LED 5050 RGB direccionable (mantiene la boca redonda y reduce mucho el peso GLB)
function addLed5050Ligero(x, y, z, rotZ, matLuz) {
  const s = 5.0;
  const h = 1.55;
  const rLens = 1.85;
  const body = new THREE.Shape();
  body.moveTo(-s / 2, -s / 2);
  body.lineTo(s / 2, -s / 2);
  body.lineTo(s / 2, s / 2);
  body.lineTo(-s / 2, s / 2);
  body.closePath();
  const cav = new THREE.Path();
  cav.absarc(0, 0, rLens, 0, Math.PI * 2, true);
  body.holes.push(cav);

  const bGeo = new THREE.ExtrudeGeometry(body, { depth: h, bevelEnabled: false, curveSegments: 14 });
  bGeo.rotateZ(rotZ);
  bGeo.translate(x, y, z);
  col.add(mats.silkWhite, bGeo);

  // Lente circular emisiva (material propio led_N)
  const lGeo = new THREE.CircleGeometry(rLens + 0.02, 16);
  lGeo.translate(0, 0, h - 0.18);
  lGeo.rotateZ(rotZ);
  lGeo.translate(x, y, z);
  col.add(matLuz, lGeo);

  // Marca triangular/chaflán de orientación pin 1 en la esquina superior izquierda del 5050
  const notch = new THREE.BoxGeometry(0.75, 0.75, 0.08);
  notch.rotateZ(Math.PI / 4);
  notch.translate(-s / 2 + 0.35, s / 2 - 0.35, h + 0.01);
  notch.rotateZ(rotZ);
  notch.translate(x, y, z);
  col.add(mats.cavityDark, notch);

  // 4 pads laterales estañados (dos a cada lado)
  for (const sx of [-1, 1]) {
    for (const sy of [-1.45, 1.45]) {
      const pGeo = new THREE.BoxGeometry(0.6, 1.0, 0.35);
      pGeo.translate(sx * (s / 2 + 0.15), sy, 0.18);
      pGeo.rotateZ(rotZ);
      pGeo.translate(x, y, z);
      col.add(mats.solderSilver, pGeo);
    }
  }
}

// Núcleo FR-4
const core = makeRingGeo(R_OUT, R_IN, T - 0.10, 48);
core.translate(0, 0, 0.05);
col.add(mats.pcbEdge, core);

// Máscara superior e inferior
const maskTop = makeRingGeo(R_OUT, R_IN, 0.05, 48);
maskTop.translate(0, 0, T - 0.05);
col.add(mats.pcbMask, maskTop);

const maskBot = makeRingGeo(R_OUT, R_IN, 0.05, 48);
maskBot.translate(0, 0, 0.0);
col.add(mats.pcbMask, maskBot);

// 2. 16 LEDs direccionables 5050 repartidos uniformemente (arrancando en +Y y en sentido horario)
for (let i = 0; i < 16; i++) {
  const ang = Math.PI / 2 - (i * Math.PI * 2) / 16;
  const lx = Math.cos(ang) * R_LED;
  const ly = Math.sin(ang) * R_LED;
  addLed5050Ligero(lx, ly, Z_TOP, ang - Math.PI / 2, ledMats[i]);
}

// 3. Cuatro pads pasantes en el arco inferior (-Y), centrados entre LEDs consecutivos
// Ángulos entre LEDs en la mitad inferior: -123.75°, -101.25°, -78.75°, -56.25°
const padDefs = [
  { name: "5V", deg: -123.75, label: "5V" },
  { name: "GND", deg: -101.25, label: "GND" },
  { name: "DIN", deg: -78.75, label: "DI" },
  { name: "DOUT", deg: -56.25, label: "DO" },
];
const pinsOut = {};
for (const p of padDefs) {
  const rad = (p.deg * Math.PI) / 180;
  const px = +(Math.cos(rad) * R_LED).toFixed(2);
  const py = +(Math.sin(rad) * R_LED).toFixed(2);
  pinsOut[p.name] = [px, py, 1.65];

  addVia(col, mats, { x: px, y: py, z: Z_TOP, rOuter: 1.15, rHole: 0.55 });
  addVia(col, mats, { x: px, y: py, z: 0.0, rOuter: 1.15, rHole: 0.55, face: "bot" });

  // Serigrafía en la cara inferior junto al pad (hacia el borde interior)
  const lx = Math.cos(rad) * (R_LED - 2.35);
  const ly = Math.sin(rad) * (R_LED - 2.35);
  addSerigrafia(col, mats.silkWhite, p.label, {
    x: lx,
    y: ly,
    z: -0.04,
    height: 1.05,
    stroke: 0.14,
    face: "bot",
    align: "center",
  });
}

// 4. Condensadores SMD de desacoplo en la cara trasera (evitando el arco de pines y la leyenda superior)
for (const deg of [165, 135, 45, 15, -15, -150]) {
  const ang = (deg * Math.PI) / 180;
  const cx = Math.cos(ang) * R_LED;
  const cy = Math.sin(ang) * R_LED;
  addCapacitorSMD(col, mats, { x: cx, y: cy, z: 0.0, face: "bot", len: 1.6, wid: 0.9, h: 0.65, rotZ: ang });
}

// Serigrafía trasera informativa en arco libre superior (+Y)
addSerigrafia(col, mats.silkWhite, "WS2812B 16", { x: 0, y: 19.05, z: -0.04, height: 1.25, stroke: 0.16, face: "bot", align: "center" });

// Escena y nodos
const scene = new THREE.Scene();
scene.add(col.buildGroup("body"));

for (const [name, pos] of Object.entries(pinsOut)) {
  const n = new THREE.Object3D();
  n.name = "pin_" + name;
  n.position.set(...pos);
  scene.add(n);
}

const bytes = await exportarGLB(scene, join(OUT, "modelo.glb"));
console.log(`neopixel-anillo: ${(bytes / 1024).toFixed(1)} kB`);
