// componentes/line-tcrt5000/modelo.mjs
// Sensor de línea TCRT5000. Unidades: mm, +Z arriba.
// Origen en el centro de la placa, cara inferior z = 0; sensor cuelga hacia -Z en x = 11; pines salen a -X.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  rectRedondeado,
  revolucionZ,
  cilindro,
  cajaRedondeada,
  addSerigrafia,
  addSoldadura,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const W = 31.0;
const H = 14.0;
const T = 1.6;
const HOLE_X = 0.6;
const HOLE_R = 1.55;

const PINS = [
  ["AO", -3.81],
  ["DO", -1.27],
  ["GND", 1.27],
  ["VCC", 3.81],
];
const PIN_X = -21.5;
const PIN_Z = 2.8;

// Materiales (10 en body + 1 en pines = 11 mallas totales)
const mMask = new THREE.MeshStandardMaterial({ name: "pcbMask", color: 0x135ca8, roughness: 0.38, metalness: 0.08 });
const mEdge = new THREE.MeshStandardMaterial({ name: "pcbEdge", color: 0x9b8f64, roughness: 0.78, metalness: 0.02 });
const mSilk = new THREE.MeshStandardMaterial({ name: "silkWhite", color: 0xe6e8eb, roughness: 0.58, metalness: 0.02 });
const mIc = new THREE.MeshStandardMaterial({ name: "icBlack", color: 0x24282f, roughness: 0.44, metalness: 0.08 });
const mSolder = new THREE.MeshStandardMaterial({ name: "solderSilver", color: 0xd0d4da, roughness: 0.2, metalness: 0.92 });
const mPlastic = new THREE.MeshStandardMaterial({ name: "darkPlastic", color: 0x171a1f, roughness: 0.68, metalness: 0.03 });
const mPotBlue = new THREE.MeshStandardMaterial({ name: "potBlue", color: 0x1e6fd9, roughness: 0.42, metalness: 0.05 });
const mTcrtBlue = new THREE.MeshStandardMaterial({ name: "tcrtBlue", color: 0x2b7bd6, roughness: 0.14, metalness: 0.16 });
const mLedOn = new THREE.MeshStandardMaterial({ name: "led_on", color: 0x2ecc71, roughness: 0.24, metalness: 0.05, emissive: 0x0b3a1e });
const mLedOut = new THREE.MeshStandardMaterial({ name: "led_out", color: 0xe74c3c, roughness: 0.24, metalness: 0.05, emissive: 0x42100b });

const body = crearColector();
const pines = crearColector();

function buildPCB() {
  const shape = rectRedondeado(W, H, 1.0);
  const hole = new THREE.Path();
  hole.absarc(HOLE_X, 0, HOLE_R + 0.08, 0, Math.PI * 2, true);
  shape.holes.push(hole);

  const core = new THREE.ExtrudeGeometry(shape, { depth: T - 0.12, bevelEnabled: false, curveSegments: 10 });
  core.translate(0, 0, 0.06);
  body.add(mEdge, core);

  const maskTop = new THREE.ExtrudeGeometry(shape, { depth: 0.06, bevelEnabled: false, curveSegments: 10 });
  maskTop.translate(0, 0, T - 0.06);
  body.add(mMask, maskTop);

  const maskBot = new THREE.ExtrudeGeometry(shape, { depth: 0.06, bevelEnabled: false, curveSegments: 10 });
  body.add(mMask, maskBot);

  const ring = revolucionZ(
    [
      [HOLE_R, 0.0],
      [HOLE_R + 0.62, 0.0],
      [HOLE_R + 0.62, 0.05],
      [HOLE_R + 0.02, 0.05],
      [HOLE_R + 0.02, T - 0.05],
      [HOLE_R + 0.62, T - 0.05],
      [HOLE_R + 0.62, T],
      [HOLE_R, T],
      [HOLE_R, 0.0],
    ],
    22,
  );
  ring.translate(HOLE_X, 0, 0);
  body.add(mSolder, ring);
}

function buildTop() {
  // Potenciómetro azul en x = -5.6
  const px = -5.6;
  body.add(mPotBlue, cajaRedondeada(6.8, 6.8, 4.6, 0.28, 1).translate(px, 0, T + 2.3));
  body.add(mSilk, cilindro(2.15, 2.15, 0.45, "z", 20).translate(px, 0, T + 4.72));
  body.add(mPlastic, new THREE.BoxGeometry(2.6, 0.62, 0.35).translate(px, 0, T + 4.9));
  body.add(mPlastic, new THREE.BoxGeometry(0.62, 2.6, 0.35).translate(px, 0, T + 4.9));

  // Comparador LM393 SOIC-8 en x = 5.6
  const ix = 5.6;
  body.add(mIc, cajaRedondeada(4.9, 3.9, 1.4, 0.16, 1).translate(ix, 0, T + 0.72));
  body.add(mSilk, cilindro(0.32, 0.32, 0.05, "z", 10).translate(ix - 1.75, -1.25, T + 1.44));
  for (let i = 0; i < 4; i++) {
    const lx = ix - 1.905 + i * 1.27;
    for (const s of [-1, 1]) {
      body.add(mSolder, new THREE.BoxGeometry(0.62, 1.2, 0.05).translate(lx, s * 2.55, T + 0.025));
      body.add(mSolder, new THREE.BoxGeometry(0.42, 0.95, 0.22).translate(lx, s * 2.25, T + 0.38));
      body.add(mSolder, new THREE.BoxGeometry(0.42, 0.52, 0.16).translate(lx, s * 2.65, T + 0.1));
    }
  }

  // LEDs indicadores (led_on y led_out)
  for (const [lx, ly, mat] of [
    [-10.2, 5.2, mLedOn],
    [-10.2, -5.2, mLedOut],
  ]) {
    body.add(mSolder, new THREE.BoxGeometry(0.68, 0.85, 0.06).translate(lx - 0.78, ly, T + 0.03));
    body.add(mSolder, new THREE.BoxGeometry(0.68, 0.85, 0.06).translate(lx + 0.78, ly, T + 0.03));
    body.add(mSilk, new THREE.BoxGeometry(1.05, 0.82, 0.24).translate(lx, ly, T + 0.12));
    body.add(mat, new THREE.BoxGeometry(0.92, 0.78, 0.4).translate(lx, ly, T + 0.4));
  }

  // Resistencias SMD discretas
  for (const [rx, ry, rot] of [
    [0.6, 5.0, 0],
    [0.6, -5.0, 0],
    [5.6, 5.0, 0],
    [5.6, -5.0, 0],
    [13.4, 5.0, Math.PI / 2],
    [13.4, -5.0, Math.PI / 2],
  ]) {
    const rBody = new THREE.BoxGeometry(1.1, 0.8, 0.42);
    const rCapL = new THREE.BoxGeometry(0.32, 0.82, 0.44);
    const rCapR = new THREE.BoxGeometry(0.32, 0.82, 0.44);
    rCapL.translate(-0.68, 0, 0);
    rCapR.translate(0.68, 0, 0);
    for (const [g, m] of [
      [rBody, mIc],
      [rCapL, mSolder],
      [rCapR, mSolder],
    ]) {
      if (rot) g.rotateZ(rot);
      g.translate(rx, ry, T + 0.22);
      body.add(m, g);
    }
  }

  // Bloque plástico del cabezal de 4 pines acodado en x = -12.6
  body.add(mPlastic, cajaRedondeada(2.54, 10.16, 2.54, 0.16, 1).translate(-12.6, 0, PIN_Z));

  // Soldaduras de los 4 pines del TCRT5000 en la cara superior (x = 11 ± 1.27, y = ±2.8)
  for (const dx of [-1.27, 1.27]) {
    for (const dy of [-2.8, 2.8]) {
      addSoldadura(body, mSolder, { x: 11.0 + dx, y: dy, z: T, rBase: 0.78, rTop: 0.32, height: 0.45, face: "top", segs: 10 });
    }
  }

  // Soldaduras de la tira de 4 pines abajo
  for (const [, py] of PINS) {
    addSoldadura(body, mSolder, { x: -12.6, y: py, z: 0, rBase: 0.85, rTop: 0.35, height: 0.48, face: "bot", segs: 10 });
  }

  // Serigrafía
  addSerigrafia(body, mSilk, "LM393", { x: 5.6, y: 0.0, z: T + 1.44, height: 0.8, stroke: 0.1, align: "center", face: "top" });
  addSerigrafia(body, mSilk, "PWR", { x: -9.4, y: 6.25, z: T + 0.02, height: 0.68, stroke: 0.09, align: "center", face: "top" });
  addSerigrafia(body, mSilk, "DO", { x: -9.4, y: -6.25, z: T + 0.02, height: 0.68, stroke: 0.09, align: "center", face: "top" });
  addSerigrafia(body, mSilk, "AO", { x: -9.4, y: -3.81, z: -0.02, height: 0.85, stroke: 0.11, align: "center", face: "bot" });
  addSerigrafia(body, mSilk, "DO", { x: -9.4, y: -1.27, z: -0.02, height: 0.85, stroke: 0.11, align: "center", face: "bot" });
  addSerigrafia(body, mSilk, "GND", { x: -9.4, y: 1.27, z: -0.02, height: 0.85, stroke: 0.11, align: "center", face: "bot" });
  addSerigrafia(body, mSilk, "VCC", { x: -9.4, y: 3.81, z: -0.02, height: 0.85, stroke: 0.11, align: "center", face: "bot" });
}

function buildTcrt5000() {
  // Cuerpo negro TCRT5000 colgando hacia -Z en x = 11.0, de z = 0 hasta z = -7.0 mm
  const cx = 11.0;
  // Reborde superior de asiento contra la PCB
  body.add(mPlastic, cajaRedondeada(6.2, 10.6, 0.7, 0.22, 1).translate(cx, 0, -0.35));
  // Bloque principal superior (z = -5.6..0.0)
  body.add(mPlastic, cajaRedondeada(5.8, 10.2, 5.6, 0.32, 1).translate(cx, 0, -2.8));
  // Falda inferior con tabique central y dos huecos ópticos (z = -7.0..-5.6)
  body.add(mPlastic, new THREE.BoxGeometry(5.8, 1.35, 1.4).translate(cx, 0, -6.3)); // tabique
  body.add(mPlastic, new THREE.BoxGeometry(5.8, 0.9, 1.4).translate(cx, -4.65, -6.3));
  body.add(mPlastic, new THREE.BoxGeometry(5.8, 0.9, 1.4).translate(cx, 4.65, -6.3));
  body.add(mPlastic, new THREE.BoxGeometry(1.05, 10.2, 1.4).translate(cx - 2.38, 0, -6.3));
  body.add(mPlastic, new THREE.BoxGeometry(1.05, 10.2, 1.4).translate(cx + 2.38, 0, -6.3));

  // Emisor IR AZUL (+Y, y = +2.45) y fototransistor NEGRO (-Y, y = -2.45) mirando a -Z
  const rxDome = new THREE.SphereGeometry(1.68, 18, 12);
  rxDome.scale(1, 1, 0.6);
  rxDome.translate(cx, -2.45, -5.95);
  body.add(mIc, rxDome);

  const txDome = new THREE.SphereGeometry(1.68, 18, 12);
  txDome.scale(1, 1, 0.6);
  txDome.translate(cx, 2.45, -5.95);
  body.add(mTcrtBlue, txDome);

  // Pequeños resaltes guía en las esquinas inferiores
  for (const sy of [-4.6, 4.6]) {
    body.add(mPlastic, cilindro(0.55, 0.55, 0.4, "z", 10).translate(cx, sy, -6.8));
  }
}

function buildPins() {
  for (const [, py] of PINS) {
    pines.add(mSolder, new THREE.BoxGeometry(0.64, 0.64, PIN_Z + 0.2).translate(-12.6, py, (PIN_Z + 0.2) / 2 - 0.1));
    pines.add(mSolder, new THREE.BoxGeometry(-12.6 - PIN_X, 0.64, 0.64).translate((-12.6 + PIN_X) / 2, py, PIN_Z));
  }
}

buildPCB();
buildTop();
buildTcrt5000();
buildPins();

const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));
scene.add(pines.buildGroup("pines", [0, 0, 0]));

for (const [name, py] of PINS) {
  const pinNode = new THREE.Object3D();
  pinNode.name = "pin_" + name;
  pinNode.position.set(PIN_X, py, PIN_Z);
  scene.add(pinNode);
}
const eyeNode = new THREE.Object3D();
eyeNode.name = "ojo";
eyeNode.position.set(11.0, 0, -7.0);
scene.add(eyeNode);

await exportarGLB(scene, join(dir, "modelo.glb"));
