// componentes/ir-obstacle-fc51/modelo.mjs
// Detector de obstáculos IR FC-51. Unidades: mm, +Z arriba.
// Origen en el centro de la placa, cara inferior z = 0; LED IR miran a +X; pines salen a -X.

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
const HOLE_X = -8.5; // ~7 mm desde el borde de los pines (-15.5)
const HOLE_R = 1.55;

const PINS = [
  ["OUT", -2.54],
  ["GND", 0.0],
  ["VCC", 2.54],
];
const PIN_X = -21.5;
const PIN_Z = 2.8;

// Materiales (9 en body + 3 en optica_y_pines = 12 mallas totales)
const mMask = new THREE.MeshStandardMaterial({
  name: "pcbMask",
  color: 0x135ca8,
  roughness: 0.38,
  metalness: 0.08,
});
const mEdge = new THREE.MeshStandardMaterial({
  name: "pcbEdge",
  color: 0x9b8f64,
  roughness: 0.78,
  metalness: 0.02,
});
const mSilk = new THREE.MeshStandardMaterial({
  name: "silkWhite",
  color: 0xe6e8eb,
  roughness: 0.58,
  metalness: 0.02,
});
const mIc = new THREE.MeshStandardMaterial({
  name: "icBlack",
  color: 0x24282f,
  roughness: 0.44,
  metalness: 0.08,
});
const mSolder = new THREE.MeshStandardMaterial({
  name: "solderSilver",
  color: 0xd0d4da,
  roughness: 0.2,
  metalness: 0.92,
});
const mPlastic = new THREE.MeshStandardMaterial({
  name: "darkPlastic",
  color: 0x171a1f,
  roughness: 0.68,
  metalness: 0.03,
});
const mPotBlue = new THREE.MeshStandardMaterial({
  name: "potBlue",
  color: 0x1e6fd9,
  roughness: 0.42,
  metalness: 0.05,
});
const mLedOn = new THREE.MeshStandardMaterial({
  name: "led_on",
  color: 0x2ecc71,
  roughness: 0.24,
  metalness: 0.05,
  emissive: 0x0b3a1e,
});
const mLedOut = new THREE.MeshStandardMaterial({
  name: "led_out",
  color: 0xe74c3c,
  roughness: 0.24,
  metalness: 0.05,
  emissive: 0x42100b,
});
const mIrClear = new THREE.MeshStandardMaterial({
  name: "irClear",
  color: 0xdce8f8,
  roughness: 0.1,
  metalness: 0.12,
  transparent: true,
  opacity: 0.72,
});
const mIrBlack = new THREE.MeshStandardMaterial({
  name: "irBlack",
  color: 0x111318,
  roughness: 0.08,
  metalness: 0.22,
});

const body = crearColector();
const extra = crearColector();

function buildPCB() {
  const shape = rectRedondeado(W, H, 1.0);
  const hole = new THREE.Path();
  hole.absarc(HOLE_X, 0, HOLE_R + 0.08, 0, Math.PI * 2, true);
  shape.holes.push(hole);

  // Núcleo FR-4
  const core = new THREE.ExtrudeGeometry(shape, { depth: T - 0.12, bevelEnabled: false, curveSegments: 10 });
  core.translate(0, 0, 0.06);
  body.add(mEdge, core);

  // Máscaras superior e inferior
  const maskTop = new THREE.ExtrudeGeometry(shape, { depth: 0.06, bevelEnabled: false, curveSegments: 10 });
  maskTop.translate(0, 0, T - 0.06);
  body.add(mMask, maskTop);

  const maskBot = new THREE.ExtrudeGeometry(shape, { depth: 0.06, bevelEnabled: false, curveSegments: 10 });
  body.add(mMask, maskBot);

  // Aro metalizado del agujero central
  const ring = revolucionZ(
    [
      [HOLE_R, 0.0],
      [HOLE_R + 0.65, 0.0],
      [HOLE_R + 0.65, 0.05],
      [HOLE_R + 0.02, 0.05],
      [HOLE_R + 0.02, T - 0.05],
      [HOLE_R + 0.65, T - 0.05],
      [HOLE_R + 0.65, T],
      [HOLE_R, T],
      [HOLE_R, 0.0],
    ],
    22,
  );
  ring.translate(HOLE_X, 0, 0);
  body.add(mSolder, ring);
}

function buildComponents() {
  // 1. Potenciómetro azul 3362P (en x = 1.0, mitad superior y = +3.3)
  const px = 1.0;
  const pyPot = 3.3;
  body.add(mPotBlue, cajaRedondeada(6.0, 6.0, 4.9, 0.28, 1).translate(px, pyPot, T + 2.45));
  body.add(mSilk, cilindro(2.0, 2.0, 0.45, "z", 20).translate(px, pyPot, T + 5.02));
  body.add(mPlastic, new THREE.BoxGeometry(2.4, 0.58, 0.35).translate(px, pyPot, T + 5.2));
  body.add(mPlastic, new THREE.BoxGeometry(0.58, 2.4, 0.35).translate(px, pyPot, T + 5.2));

  // 2. Comparador LM393 en SOIC-8 (en x = 1.0, mitad inferior y = -3.3, junto al potenciómetro)
  const ix = 1.0;
  const iyIc = -3.3;
  body.add(mIc, cajaRedondeada(4.9, 3.6, 1.4, 0.16, 1).translate(ix, iyIc, T + 0.72));
  body.add(mSilk, cilindro(0.32, 0.32, 0.05, "z", 10).translate(ix - 1.75, iyIc - 1.15, T + 1.44));
  for (let i = 0; i < 4; i++) {
    const lx = ix - 1.905 + i * 1.27;
    for (const s of [-1, 1]) {
      body.add(mSolder, new THREE.BoxGeometry(0.62, 1.1, 0.05).translate(lx, iyIc + s * 2.35, T + 0.025));
      body.add(mSolder, new THREE.BoxGeometry(0.42, 0.85, 0.22).translate(lx, iyIc + s * 2.1, T + 0.38));
      body.add(mSolder, new THREE.BoxGeometry(0.42, 0.48, 0.16).translate(lx, iyIc + s * 2.45, T + 0.1));
    }
  }

  // 3. Un LED a cada lado del agujero (x = -8.5, y = ±4.6)
  for (const [lx, ly, mat] of [
    [HOLE_X, 4.6, mLedOn],
    [HOLE_X, -4.6, mLedOut],
  ]) {
    body.add(mSolder, new THREE.BoxGeometry(0.7, 0.85, 0.06).translate(lx - 0.8, ly, T + 0.03));
    body.add(mSolder, new THREE.BoxGeometry(0.7, 0.85, 0.06).translate(lx + 0.8, ly, T + 0.03));
    body.add(mSilk, new THREE.BoxGeometry(1.1, 0.85, 0.24).translate(lx, ly, T + 0.12));
    body.add(mat, new THREE.BoxGeometry(0.95, 0.82, 0.42).translate(lx, ly, T + 0.42));
  }

  // 4. Resistencias SMD discretas alrededor del LM393 y LED
  for (const [rx, ry, rot] of [
    [-4.2, 4.6, Math.PI / 2],
    [-4.2, -4.6, Math.PI / 2],
    [7.4, 4.2, Math.PI / 2],
    [7.4, -4.2, Math.PI / 2],
    [7.4, 0.0, 0],
    [10.2, 0.0, 0],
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

  // 5. Bloque plástico del cabezal de 3 pines acodado centrado en las patas (x = -12.6)
  body.add(mPlastic, cajaRedondeada(2.54, 7.62, 2.54, 0.16, 1).translate(-12.6, 0, PIN_Z));

  // Soldaduras en la cara inferior para pines y LED IR
  for (const [, py] of PINS) {
    addSoldadura(body, mSolder, { x: -12.6, y: py, z: 0, rBase: 0.85, rTop: 0.35, height: 0.48, face: "bot", segs: 10 });
  }
  for (const ly of [3.2, -3.2]) {
    for (const dy of [-1.27, 1.27]) {
      addSoldadura(body, mSolder, { x: 12.6, y: ly + dy, z: 0, rBase: 0.78, rTop: 0.32, height: 0.45, face: "bot", segs: 10 });
    }
  }

  // Serigrafía funcional (rótulos de pines en cara inferior + marcas despejadas arriba)
  addSerigrafia(body, mSilk, "O", { x: -10.8, y: -2.54, z: T + 0.02, height: 0.7, stroke: 0.09, align: "center", face: "top" });
  addSerigrafia(body, mSilk, "G", { x: -10.8, y: 0.0, z: T + 0.02, height: 0.7, stroke: 0.09, align: "center", face: "top" });
  addSerigrafia(body, mSilk, "V", { x: -10.8, y: 2.54, z: T + 0.02, height: 0.7, stroke: 0.09, align: "center", face: "top" });
  addSerigrafia(body, mSilk, "OUT", { x: -9.5, y: -2.54, z: -0.02, height: 0.9, stroke: 0.11, align: "center", face: "bot" });
  addSerigrafia(body, mSilk, "GND", { x: -9.5, y: 0.0, z: -0.02, height: 0.9, stroke: 0.11, align: "center", face: "bot" });
  addSerigrafia(body, mSilk, "VCC", { x: -9.5, y: 2.54, z: -0.02, height: 0.9, stroke: 0.11, align: "center", face: "bot" });
  addSerigrafia(body, mSilk, "PWR", { x: HOLE_X, y: 6.0, z: T + 0.02, height: 0.72, stroke: 0.09, align: "center", face: "top" });
  addSerigrafia(body, mSilk, "OUT", { x: HOLE_X, y: -6.0, z: T + 0.02, height: 0.72, stroke: 0.09, align: "center", face: "top" });
  addSerigrafia(body, mSilk, "LM393", { x: ix, y: iyIc, z: T + 1.44, height: 0.8, stroke: 0.1, align: "center", face: "top" });
}

function buildOpticsAndPins() {
  // 3 pines acodados saliendo por -X hasta x = -21.5 mm, z = 2.8 mm
  for (const [, py] of PINS) {
    // Tramo vertical bajando a la placa
    extra.add(mSolder, new THREE.BoxGeometry(0.64, 0.64, PIN_Z + 0.2).translate(-12.6, py, (PIN_Z + 0.2) / 2 - 0.1));
    // Tramo horizontal hasta PIN_X = -21.5
    extra.add(mSolder, new THREE.BoxGeometry(-12.6 - PIN_X, 0.64, 0.64).translate((-12.6 + PIN_X) / 2, py, PIN_Z));
  }

  // Dos LED infrarrojos de 5 mm doblados 90° hacia +X (punta exacta en x = 21.0, z = 5.0)
  for (const [ly, mat] of [
    [3.2, mIrClear],
    [-3.2, mIrBlack],
  ]) {
    // Patas entrando al PCB en x = 12.6 y girando a +X en z = 5.0
    for (const dy of [-1.27, 1.27]) {
      extra.add(mSolder, cilindro(0.28, 0.28, 5.2, "z", 8).translate(12.6, ly + dy, 2.5));
      extra.add(mSolder, cilindro(0.28, 0.28, 2.4, "x", 8).translate(13.8, ly + dy, 5.0));
    }

    // Cuerpo del LED de 5 mm (de x = 14.2 a x = 21.0)
    const ledPts = [
      [2.85, 0.0],
      [2.85, 0.85],
      [2.5, 0.85],
      [2.5, 4.3],
      [2.35, 5.2],
      [1.85, 6.05],
      [1.05, 6.6],
      [0.0, 6.8],
    ];
    const ledGeo = revolucionZ(ledPts, 24);
    ledGeo.rotateY(Math.PI / 2);
    ledGeo.translate(14.2, ly, 5.0);
    extra.add(mat, ledGeo);
  }
}

buildPCB();
buildComponents();
buildOpticsAndPins();

const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));
scene.add(extra.buildGroup("optica_y_pines", [0, 0, 0]));

for (const [name, py] of PINS) {
  const pinNode = new THREE.Object3D();
  pinNode.name = "pin_" + name;
  pinNode.position.set(PIN_X, py, PIN_Z);
  scene.add(pinNode);
}

const eyeNode = new THREE.Object3D();
eyeNode.name = "ojo";
eyeNode.position.set(21.0, 0, 5.0);
scene.add(eyeNode);

const holeNode = new THREE.Object3D();
holeNode.name = "tornillo_1";
holeNode.position.set(HOLE_X, 0, T);
scene.add(holeNode);

await exportarGLB(scene, join(dir, "modelo.glb"));
