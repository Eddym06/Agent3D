// componentes/arduino-nano/modelo.mjs
// Arduino Nano clásico (ATmega328P TQFP-32 a 45°) con Mini-USB hueco,
// dos tiras macho de 15 pines soldadas hacia abajo, ICSP 2x3, botón RESET móvil,
// 4 LEDs con material propio, regulador SOT-223 y FT232RL en el dorso.
// Unidades: mm. Origen: centro de la placa, cara inferior z = 0. Componentes en +Z, Mini-USB en -X, pines en -Z.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPista,
  addVia,
  addSoldadura,
  addResistorSMD,
  addCapacitorSMD,
  addLedSMD,
  addSOIC,
  addSOT223,
  rectRedondeado,
  cajaRedondeada,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(dir, "ficha.json"), "utf8"));

const [PCB_W, PCB_H, PCB_T] = FICHA.medidas.placa; // [45.0, 18.0, 1.6]
const Z_BACK = 0.0;
const Z_TOP = PCB_T; // 1.6

// ============================================================================
// 1. Texturas (generadas por textura.py)
// ============================================================================
function loadRgbaTexture(fileName, width, height) {
  const buf = readFileSync(join(dir, fileName));
  const data = new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength);
  const tex = new THREE.DataTexture(data, width, height, THREE.RGBAFormat);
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

const pcbTopTex = loadRgbaTexture("pcb_top.rgba", 1024, 410);
const chipTex = loadRgbaTexture("chip.rgba", 256, 256);

// ============================================================================
// 2. Materiales PBR (rugosidad de máscara >= 0.5)
// ============================================================================
const baseMats = crearMaterialesElectronica({
  pcbColor: 0x0a5866,
  traceColor: 0x167485,
});
baseMats.pcbMask.roughness = 0.55;

const mats = {
  ...baseMats,
  pcbTopTex: new THREE.MeshStandardMaterial({
    name: "pcbTopTex",
    map: pcbTopTex,
    roughness: 0.55,
    metalness: 0.08,
  }),
  chipTex: new THREE.MeshStandardMaterial({
    name: "chipTex",
    map: chipTex,
    roughness: 0.48,
    metalness: 0.06,
  }),
  brass: new THREE.MeshStandardMaterial({
    name: "brass",
    color: 0xc59a45,
    roughness: 0.28,
    metalness: 0.88,
  }),
  buttonCap: new THREE.MeshStandardMaterial({
    name: "buttonCap",
    color: 0xe6e8eb,
    roughness: 0.46,
    metalness: 0.02,
  }),
  tantalumYellow: new THREE.MeshStandardMaterial({
    name: "tantalumYellow",
    color: 0xd0a236,
    roughness: 0.42,
    metalness: 0.05,
  }),
  led_on: new THREE.MeshStandardMaterial({
    name: "led_on",
    color: 0x22c55e,
    emissive: 0x16a34a,
    emissiveIntensity: 0.35,
    roughness: 0.25,
    metalness: 0.05,
  }),
  led_l: new THREE.MeshStandardMaterial({
    name: "led_l",
    color: 0xf59e0b,
    emissive: 0xd97706,
    emissiveIntensity: 0.35,
    roughness: 0.25,
    metalness: 0.05,
  }),
  led_tx: new THREE.MeshStandardMaterial({
    name: "led_tx",
    color: 0xf59e0b,
    emissive: 0xd97706,
    emissiveIntensity: 0.2,
    roughness: 0.25,
    metalness: 0.05,
  }),
  led_rx: new THREE.MeshStandardMaterial({
    name: "led_rx",
    color: 0xf59e0b,
    emissive: 0xd97706,
    emissiveIntensity: 0.2,
    roughness: 0.25,
    metalness: 0.05,
  }),
};

const colBody = crearColector();
const colBtn = crearColector();

function boxAt(col, mat, w, d, h, x, y, zCenter) {
  const g = new THREE.BoxGeometry(w, d, h);
  g.translate(x, y, zCenter);
  col.add(mat, g);
}

// ============================================================================
// 3. PCB sándwich (FR-4 + máscara inferior + textura superior UV real)
// ============================================================================
function buildPcb() {
  const r = 0.6;
  const shape = rectRedondeado(PCB_W, PCB_H, r);

  // Núcleo FR-4 (0.05 a 1.55)
  const coreGeo = new THREE.ExtrudeGeometry(shape, {
    depth: PCB_T - 0.1,
    bevelEnabled: false,
    curveSegments: 6,
  });
  coreGeo.translate(0, 0, 0.05);
  colBody.add(mats.pcbEdge, coreGeo);

  // Máscara inferior (0.0 a 0.05)
  const botGeo = new THREE.ExtrudeGeometry(shape, {
    depth: 0.05,
    bevelEnabled: false,
    curveSegments: 6,
  });
  botGeo.translate(0, 0, 0.0);
  colBody.add(mats.pcbMask, botGeo);

  // Cara superior con textura nítida
  const topShapeGeo = new THREE.ShapeGeometry(shape, 6);
  const pos = topShapeGeo.attributes.position;
  const uv = new Float32Array(pos.count * 2);
  for (let i = 0; i < pos.count; i++) {
    const vx = pos.getX(i);
    const vy = pos.getY(i);
    uv[i * 2] = (vx + PCB_W / 2) / PCB_W;
    uv[i * 2 + 1] = (PCB_H / 2 - vy) / PCB_H;
  }
  topShapeGeo.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  topShapeGeo.translate(0, 0, Z_TOP);
  colBody.add(mats.pcbTopTex, topShapeGeo);

  // Borde de máscara superior
  const topEdgeGeo = new THREE.ExtrudeGeometry(shape, {
    depth: 0.048,
    bevelEnabled: false,
    curveSegments: 6,
  });
  topEdgeGeo.translate(0, 0, Z_TOP - 0.05);
  colBody.add(mats.pcbMask, topEdgeGeo);
}

// ============================================================================
// 4. Mini-USB tipo B hueco en -X (sobresale ~1.5 mm)
// ============================================================================
function buildMiniUSB() {
  const cx = -19.4;
  const xMin = cx - 4.6; // -24.0
  const xMax = cx + 4.6; // -14.8
  const yHalf = 3.8; // ancho 7.6 mm
  const h = 3.9; // z = 1.6 .. 5.5
  const t = 0.4;
  const z0 = Z_TOP;
  const z1 = z0 + h;

  boxAt(colBody, mats.aluminumCap, xMax - xMin, yHalf * 2, t, cx, 0, z1 - t / 2);
  boxAt(colBody, mats.aluminumCap, xMax - xMin, yHalf * 2, t, cx, 0, z0 + t / 2);
  boxAt(colBody, mats.aluminumCap, xMax - xMin, t, h - t * 2, cx, yHalf - t / 2, z0 + h / 2);
  boxAt(colBody, mats.aluminumCap, xMax - xMin, t, h - t * 2, cx, -yHalf + t / 2, z0 + h / 2);
  boxAt(colBody, mats.aluminumCap, t, yHalf * 2, h, xMax - t / 2, 0, z0 + h / 2);

  // Labio frontal abocardado
  boxAt(colBody, mats.aluminumCap, 0.35, yHalf * 2 + 0.35, 0.3, xMin + 0.15, 0, z1 + 0.1);
  boxAt(colBody, mats.aluminumCap, 0.35, yHalf * 2 + 0.35, 0.3, xMin + 0.15, 0, z0 + 0.15);
  boxAt(colBody, mats.aluminumCap, 0.35, 0.3, h + 0.2, xMin + 0.15, yHalf + 0.05, z0 + h / 2);
  boxAt(colBody, mats.aluminumCap, 0.35, 0.3, h + 0.2, xMin + 0.15, -yHalf - 0.05, z0 + h / 2);

  // Cavidad oscura interior
  boxAt(colBody, mats.cavityDark, xMax - xMin - 0.8, yHalf * 2 - t * 2 - 0.1, h - t * 2 - 0.1, cx + 0.4, 0, z0 + h / 2);

  // Lengüeta interior negra + 5 contactos metálicos dorados (bien visibles desde la boca)
  boxAt(colBody, mats.darkPlastic, 6.2, 4.4, 0.75, cx - 0.2, 0, z0 + h * 0.52);
  for (let i = -2; i <= 2; i++) {
    boxAt(colBody, mats.brass, 5.2, 0.34, 0.18, cx - 0.6, i * 0.8, z0 + h * 0.52 + 0.42);
  }

  // Pestañas latero-inferiores soldadas
  for (const sx of [xMin + 1.8, xMax - 1.5]) {
    for (const sy of [-yHalf - 0.25, yHalf + 0.25]) {
      boxAt(colBody, mats.solderSilver, 1.6, 0.8, 0.25, sx, sy, z0 + 0.12);
    }
  }
}

// ============================================================================
// 5. ATMEGA328P TQFP-32 rotado 45° + pads + patas gull-wing
// ============================================================================
// ATMEGA328P TQFP-32 rotado 45°, más cerca del Mini-USB
function buildATmega328P() {
  const cx = -2.2;
  const cy = 0.0;
  const body = 6.0;
  const bodyH = 1.05;
  const pitch = 0.72;
  const angle = Math.PI / 4;

  const bGeo = cajaRedondeada(body, body, bodyH, 0.12, 1);
  bGeo.rotateZ(angle);
  bGeo.translate(cx, cy, Z_TOP + 0.12 + bodyH / 2);
  colBody.add(mats.icBlack, bGeo);

  // Etiqueta láser superior (256x256, flipV para DataTexture)
  const lblSize = body - 0.45;
  const lblGeo = new THREE.PlaneGeometry(lblSize, lblSize);
  const uvAttr = lblGeo.attributes.uv;
  for (let i = 0; i < uvAttr.count; i++) {
    uvAttr.setY(i, 1.0 - uvAttr.getY(i));
  }
  lblGeo.rotateZ(angle);
  lblGeo.translate(cx, cy, Z_TOP + 0.12 + bodyH + 0.015);
  colBody.add(mats.chipTex, lblGeo);

  // 32 patas gull-wing (8 por lado) + pads plateados
  const cos = Math.cos(angle);
  const sin = Math.sin(angle);
  const rot = (lx, ly) => [cx + lx * cos - ly * sin, cy + lx * sin + ly * cos];

  for (let side = 0; side < 4; side++) {
    const a = side * (Math.PI / 2);
    const sc = Math.cos(a);
    const ss = Math.sin(a);
    for (let i = 0; i < 8; i++) {
      const along = (i - 3.5) * pitch;
      const padLocalX = body / 2 + 0.55;
      const [px, py] = rot(padLocalX * sc - along * ss, padLocalX * ss + along * sc);
      const padGeo = new THREE.BoxGeometry(0.95, 0.4, 0.04);
      padGeo.rotateZ(angle + a);
      padGeo.translate(px, py, Z_TOP + 0.02);
      colBody.add(mats.solderSilver, padGeo);

      const footLocalX = body / 2 + 0.42;
      const [fx, fy] = rot(footLocalX * sc - along * ss, footLocalX * ss + along * sc);
      const footGeo = new THREE.BoxGeometry(0.62, 0.28, 0.14);
      footGeo.rotateZ(angle + a);
      footGeo.translate(fx, fy, Z_TOP + 0.1);
      colBody.add(mats.solderSilver, footGeo);

      const kneeLocalX = body / 2 + 0.12;
      const [kx, ky] = rot(kneeLocalX * sc - along * ss, kneeLocalX * ss + along * sc);
      const kneeGeo = new THREE.BoxGeometry(0.2, 0.28, 0.46);
      kneeGeo.rotateZ(angle + a);
      kneeGeo.translate(kx, ky, Z_TOP + 0.33);
      colBody.add(mats.solderSilver, kneeGeo);
    }
  }
}

// ============================================================================
// 6. Tiras macho hacia abajo (2 x 15 pines) + soldaduras en cara superior
// ============================================================================
function buildMaleHeadersDown() {
  const insH = 2.5;
  const pinLen = 8.5;
  const tipH = 0.65;

  for (const y of [-7.62, 7.62]) {
    const stripGeo = cajaRedondeada(15 * 2.54 - 0.1, 2.48, insH, 0.14, 1);
    stripGeo.translate(0, y, -insH / 2);
    colBody.add(mats.darkPlastic, stripGeo);

    for (let i = 0; i < 15; i++) {
      const x = (i - 7) * 2.54;
      const shaftTop = Z_TOP + 0.72;
      const shaftBot = -pinLen + tipH;
      boxAt(colBody, mats.solderSilver, 0.64, 0.64, shaftTop - shaftBot, x, y, (shaftTop + shaftBot) / 2);

      const tip = new THREE.ConeGeometry(0.45, tipH, 4);
      tip.rotateX(-Math.PI / 2);
      tip.rotateZ(Math.PI / 4);
      tip.translate(x, y, -pinLen + tipH / 2);
      const nonIdx = tip.toNonIndexed();
      nonIdx.computeVertexNormals();
      colBody.add(mats.solderSilver, nonIdx);

      addSoldadura(colBody, mats.solderSilver, {
        x, y, z: Z_TOP, rBase: 0.9, rTop: 0.42, height: 0.7, face: "top", segs: 10,
      });
    }
  }
}

// ============================================================================
// 7. ICSP 2x3 macho en +X (hacia +Z)
// ============================================================================
function buildICSP() {
  const cx = 19.8;
  const insH = 2.5;
  const pinH = 6.0;
  const tipH = 0.55;

  const stripGeo = cajaRedondeada(5.0, 7.5, insH, 0.16, 1);
  stripGeo.translate(cx, 0, Z_TOP + insH / 2);
  colBody.add(mats.darkPlastic, stripGeo);

  for (const dx of [-1.27, 1.27]) {
    for (const dy of [-2.54, 0, 2.54]) {
      const px = cx + dx;
      const py = dy;
      boxAt(colBody, mats.solderSilver, 0.64, 0.64, pinH - tipH + 0.6, px, py, Z_TOP + (pinH - tipH) / 2 - 0.3);
      const tip = new THREE.ConeGeometry(0.45, tipH, 4);
      tip.rotateX(Math.PI / 2);
      tip.rotateZ(Math.PI / 4);
      tip.translate(px, py, Z_TOP + pinH - tipH / 2);
      const nonIdx = tip.toNonIndexed();
      nonIdx.computeVertexNormals();
      colBody.add(mats.solderSilver, nonIdx);

      addSoldadura(colBody, mats.solderSilver, {
        x: px, y: py, z: Z_BACK, rBase: 0.85, rTop: 0.4, height: 0.65, face: "bot", segs: 10,
      });
    }
  }
}

// ============================================================================
// 8. Pulsador RESET (base fija + chapa con hueco + nodo móvil boton_reset)
// ============================================================================
function buildResetButton() {
  const cx = 9.2;
  const cy = 0.0;
  boxAt(colBody, mats.darkPlastic, 3.9, 2.9, 1.15, cx, cy, Z_TOP + 0.575);
  // Chapa superior con agujero circular real para el botón
  const plateShape = rectRedondeado(4.0, 3.0, 0.2);
  const hole = new THREE.Path();
  hole.absarc(0, 0, 1.12, 0, Math.PI * 2, true);
  plateShape.holes.push(hole);
  const plateGeo = new THREE.ExtrudeGeometry(plateShape, { depth: 0.42, bevelEnabled: false, curveSegments: 16 });
  plateGeo.translate(cx, cy, Z_TOP + 1.15);
  colBody.add(mats.aluminumCap, plateGeo);
  for (const sx of [-2.2, 2.2]) {
    for (const sy of [-0.9, 0.9]) {
      boxAt(colBody, mats.solderSilver, 0.7, 0.65, 0.25, cx + sx, cy + sy, Z_TOP + 0.12);
    }
  }
  // Capuchón móvil con holgura real de 0.3 mm (recorrido 0..0.25 mm sin chocar)
  const cap = cilindro(0.92, 0.92, 1.15, "z", 18);
  cap.translate(cx, cy, Z_TOP + 1.15 + 0.32 + 1.15 / 2);
  colBtn.add(mats.buttonCap, cap);
}

// ============================================================================
// 9. LEDs, resonador y SMD en cara superior (+Z)
// ============================================================================
function buildTopComponents() {
  // Cuatro LED en columna ENTRE el botón RESET (9.2) y el ICSP (19.8)
  addLedSMD(colBody, mats, { x: 14.8, y: 2.55, z: Z_TOP, face: "top", size: "0603", matLens: mats.led_tx });
  addLedSMD(colBody, mats, { x: 14.8, y: 0.85, z: Z_TOP, face: "top", size: "0603", matLens: mats.led_rx });
  addLedSMD(colBody, mats, { x: 14.8, y: -0.85, z: Z_TOP, face: "top", size: "0603", matLens: mats.led_on });
  addLedSMD(colBody, mats, { x: 14.8, y: -2.55, z: Z_TOP, face: "top", size: "0603", matLens: mats.led_l });

  // Resonador cerámico junto al ATmega328P (entre chip y botón)
  boxAt(colBody, mats.aluminumCap, 3.2, 1.3, 0.85, 4.4, -1.6, Z_TOP + 0.425);
  for (const dx of [-1.05, 0, 1.05]) {
    boxAt(colBody, mats.solderSilver, 0.45, 1.36, 0.18, 4.4 + dx, -1.6, Z_TOP + 0.09);
  }

  addCapacitorSMD(colBody, mats, { x: -9.8, y: 2.4, z: Z_TOP, face: "top", size: "0603" });
  addResistorSMD(colBody, mats, { x: -11.4, y: 2.4, z: Z_TOP, face: "top", size: "0603" });
  addResistorSMD(colBody, mats, { x: -11.4, y: -2.4, z: Z_TOP, face: "top", size: "0603" });
  addCapacitorSMD(colBody, mats, { x: 12.6, y: 2.2, z: Z_TOP, face: "top", rotZ: Math.PI / 2, size: "0603" });
  addResistorSMD(colBody, mats, { x: 12.6, y: -2.1, z: Z_TOP, face: "top", rotZ: Math.PI / 2, size: "0603" });
  addCapacitorSMD(colBody, mats, { x: 5.2, y: 2.2, z: Z_TOP, face: "top", size: "0603" });
  addResistorSMD(colBody, mats, { x: 4.8, y: -3.2, z: Z_TOP, face: "top", size: "0603" });

  // Tántalo / diodo visible junto a los LEDs (fuera de la carcasa Mini-USB)
  boxAt(colBody, mats.tantalumYellow, 2.8, 1.45, 1.05, -10.5, -3.35, Z_TOP + 0.525);
  boxAt(colBody, mats.icBlack, 0.4, 1.47, 1.07, -9.3, -3.35, Z_TOP + 0.525);
  boxAt(colBody, mats.solderSilver, 0.45, 1.1, 0.32, -11.9, -3.35, Z_TOP + 0.16);
  boxAt(colBody, mats.solderSilver, 0.45, 1.1, 0.32, -9.1, -3.35, Z_TOP + 0.16);
}

// ============================================================================
// 10. Cara inferior (-Z): regulador SOT-223, chip USB SOIC, diodo, pistas y vías
// ============================================================================
function buildBottomComponents() {
  const botTraces = [
    [[-10.16, 7.62], [-10.16, 5.2], [-4.0, 5.2]],
    [[-15.24, 7.62], [-15.24, 4.4], [-9.0, 4.4]],
    [[-5.08, 7.62], [-5.08, 4.8], [3.0, 4.8]],
    [[2.54, 7.62], [2.54, 4.0], [10.0, 4.0]],
    [[7.62, -7.62], [7.62, -4.5], [15.0, -4.5]],
    [[-7.62, -7.62], [-7.62, -4.6], [-2.0, -4.6]],
    [[-12.7, -7.62], [-12.7, -5.0], [-16.0, -5.0]],
  ];
  for (const pts of botTraces) {
    addPista(colBody, mats.pcbTrace, pts, { z: Z_BACK, width: 0.28, face: "bot" });
  }

  const vias = [
    [-4.2, 2.6], [-1.0, 3.8], [4.5, 3.4], [9.2, 3.2], [13.5, 2.6],
    [-6.0, -3.2], [0.5, -3.8], [6.2, -3.5], [11.8, -3.2], [15.0, -2.5],
  ];
  for (const [vx, vy] of vias) {
    addVia(colBody, mats, { x: vx, y: vy, zBack: Z_BACK, zFront: Z_TOP });
  }

  // Regulador 5V SOT-223
  addSOT223(colBody, mats, { x: 8.2, y: 0.2, z: Z_BACK, face: "bot", rotZ: Math.PI / 2 });

  // Chip USB-a-serie (SOIC-16)
  addSOIC(colBody, mats, { pins: 16, x: -6.5, y: 0.0, z: Z_BACK, face: "bot", rotZ: 0 });

  // Condensadores tántalo amarillos de filtro
  for (const ty of [-1.8, 1.8]) {
    boxAt(colBody, mats.tantalumYellow, 3.2, 1.6, 1.15, 13.8, ty, Z_BACK - 0.575);
    boxAt(colBody, mats.solderSilver, 0.5, 1.2, 0.3, 12.2, ty, Z_BACK - 0.15);
    boxAt(colBody, mats.solderSilver, 0.5, 1.2, 0.3, 15.4, ty, Z_BACK - 0.15);
  }

  // Diodo Schottky SMA cerca del USB
  boxAt(colBody, mats.icBlack, 4.0, 2.2, 1.35, -14.2, -1.2, Z_BACK - 0.675);
  boxAt(colBody, mats.silkWhite, 0.45, 2.15, 0.06, -15.6, -1.2, Z_BACK - 1.38);
  boxAt(colBody, mats.solderSilver, 0.85, 1.5, 0.3, -16.4, -1.2, Z_BACK - 0.15);
  boxAt(colBody, mats.solderSilver, 0.85, 1.5, 0.3, -12.0, -1.2, Z_BACK - 0.15);

  addCapacitorSMD(colBody, mats, { x: 1.6, y: 2.4, z: Z_BACK, face: "bot", size: "0805" });
  addCapacitorSMD(colBody, mats, { x: 1.6, y: -2.4, z: Z_BACK, face: "bot", size: "0805" });
  addResistorSMD(colBody, mats, { x: 3.6, y: 0.0, z: Z_BACK, face: "bot", rotZ: Math.PI / 2, size: "0805" });
  addCapacitorSMD(colBody, mats, { x: -13.0, y: 2.4, z: Z_BACK, face: "bot", size: "0805" });
}

// ============================================================================
// 11. Construcción y exportación GLB
// ============================================================================
buildPcb();
buildMiniUSB();
buildATmega328P();
buildMaleHeadersDown();
buildICSP();
buildResetButton();
buildTopComponents();
buildBottomComponents();

const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));
scene.add(colBtn.buildGroup("boton_reset"));

for (const [name, info] of Object.entries(FICHA.pines)) {
  const n = new THREE.Object3D();
  n.name = `pin_${name}`;
  n.position.set(...info.en);
  scene.add(n);
}

const outPath = join(dir, "modelo.glb");
const bytes = await exportarGLB(scene, outPath);
console.log(`arduino-nano: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
