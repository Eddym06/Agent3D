// componentes/imu-mpu6050/modelo.mjs
// Acelerómetro y giróscopo MPU-6050 (GY-521). Unidades: mm, +Z arriba.
// Origen en el centro de la placa, cara inferior z = 0; chip mira a +Z; 8 pines salen a -Z.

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

const W = 21.0;
const H = 16.0;
const T = 1.6;
const HOLE_X = 7.5; // 15 mm entre centros
const HOLE_Y = 5.0;
const HOLE_R = 1.5;

const PINS = [
  ["VCC", -8.89],
  ["GND", -6.35],
  ["SCL", -3.81],
  ["SDA", -1.27],
  ["XDA", 1.27],
  ["XCL", 3.81],
  ["AD0", 6.35],
  ["INT", 8.89],
];
const PIN_Y = -6.5;
const PIN_Z = -8.5;

// Materiales (8 en body + 1 en pines = 9 mallas totales)
const mMask = new THREE.MeshStandardMaterial({ name: "pcbMask", color: 0x135ca8, roughness: 0.38, metalness: 0.08 });
const mEdge = new THREE.MeshStandardMaterial({ name: "pcbEdge", color: 0x9b8f64, roughness: 0.78, metalness: 0.02 });
const mSilk = new THREE.MeshStandardMaterial({ name: "silkWhite", color: 0xe6e8eb, roughness: 0.58, metalness: 0.02 });
const mIc = new THREE.MeshStandardMaterial({ name: "icBlack", color: 0x24282f, roughness: 0.44, metalness: 0.08 });
const mSolder = new THREE.MeshStandardMaterial({ name: "solderSilver", color: 0xd0d4da, roughness: 0.2, metalness: 0.92 });
const mPlastic = new THREE.MeshStandardMaterial({ name: "darkPlastic", color: 0x171a1f, roughness: 0.68, metalness: 0.03 });
const mSmdTan = new THREE.MeshStandardMaterial({ name: "smdCapTan", color: 0xb8864d, roughness: 0.36, metalness: 0.08 });
const mLedOn = new THREE.MeshStandardMaterial({ name: "led_on", color: 0x2ecc71, roughness: 0.24, metalness: 0.05, emissive: 0x0b3a1e });

const body = crearColector();
const pines = crearColector();

function buildPCB() {
  const shape = rectRedondeado(W, H, 1.0);
  for (const sx of [-HOLE_X, HOLE_X]) {
    const hole = new THREE.Path();
    hole.absarc(sx, HOLE_Y, HOLE_R + 0.06, 0, Math.PI * 2, true);
    shape.holes.push(hole);
  }

  const core = new THREE.ExtrudeGeometry(shape, { depth: T - 0.12, bevelEnabled: false, curveSegments: 10 });
  core.translate(0, 0, 0.06);
  body.add(mEdge, core);

  const maskTop = new THREE.ExtrudeGeometry(shape, { depth: 0.06, bevelEnabled: false, curveSegments: 10 });
  maskTop.translate(0, 0, T - 0.06);
  body.add(mMask, maskTop);

  const maskBot = new THREE.ExtrudeGeometry(shape, { depth: 0.06, bevelEnabled: false, curveSegments: 10 });
  body.add(mMask, maskBot);

  for (const sx of [-HOLE_X, HOLE_X]) {
    const ring = revolucionZ(
      [
        [HOLE_R, 0.0],
        [HOLE_R + 0.55, 0.0],
        [HOLE_R + 0.55, 0.05],
        [HOLE_R + 0.02, 0.05],
        [HOLE_R + 0.02, T - 0.05],
        [HOLE_R + 0.55, T - 0.05],
        [HOLE_R + 0.55, T],
        [HOLE_R, T],
        [HOLE_R, 0.0],
      ],
      18,
    );
    ring.translate(sx, HOLE_Y, 0);
    body.add(mSolder, ring);
  }
}

function buildTop() {
  // 1. Chip central MPU-6050 (QFN-24: 4 × 4 × 0.9 mm) en [0, 0.8]
  const cx = 0;
  const cy = 0.8;
  body.add(mIc, cajaRedondeada(4.0, 4.0, 0.88, 0.1, 1).translate(cx, cy, T + 0.46));
  body.add(mSilk, cilindro(0.26, 0.26, 0.05, "z", 10).translate(cx - 1.35, cy - 1.35, T + 0.92));
  addSerigrafia(body, mSilk, "6050", { x: cx, y: cy + 0.25, z: T + 0.92, height: 0.7, stroke: 0.09, align: "center", face: "top" });

  // 24 terminales QFN perimetrales
  for (let i = 0; i < 6; i++) {
    const o = -1.25 + i * 0.5;
    for (const s of [-1, 1]) {
      body.add(mSolder, new THREE.BoxGeometry(0.28, 0.55, 0.06).translate(cx + o, cy + s * 2.15, T + 0.03));
      body.add(mSolder, new THREE.BoxGeometry(0.55, 0.28, 0.06).translate(cx + s * 2.15, cy + o, T + 0.03));
    }
  }

  // 2. Cruz serigrafiada de ejes X e Y con puntas de flecha (esquina superior izquierda/centro)
  const ax = 0;
  const ay = 5.4;
  // Flecha +X
  body.add(mSilk, new THREE.BoxGeometry(3.4, 0.24, 0.04).translate(ax + 1.5, ay, T + 0.02));
  const xHead = new THREE.ConeGeometry(0.55, 0.95, 3);
  xHead.rotateZ(-Math.PI / 2);
  xHead.scale(1, 1, 0.05);
  xHead.translate(ax + 3.4, ay, T + 0.02);
  body.add(mSilk, xHead);
  addSerigrafia(body, mSilk, "X", { x: ax + 4.4, y: ay, z: T + 0.02, height: 1.0, stroke: 0.13, align: "center", face: "top" });

  // Flecha +Y (dentro de la placa y <= 8.0)
  body.add(mSilk, new THREE.BoxGeometry(0.24, 1.75, 0.04).translate(ax, ay + 0.8, T + 0.02));
  const yHead = new THREE.ConeGeometry(0.5, 0.85, 3);
  yHead.scale(1, 1, 0.05);
  yHead.translate(ax, ay + 1.85, T + 0.02);
  body.add(mSilk, yHead);
  addSerigrafia(body, mSilk, "Y", { x: ax - 1.15, y: ay + 1.45, z: T + 0.02, height: 1.0, stroke: 0.13, align: "center", face: "top" });

  // 3. Regulador LDO SOT-23-5 en (-7.6, -0.4)
  const rx = -7.6;
  const ry = -0.4;
  body.add(mIc, cajaRedondeada(2.9, 1.6, 1.1, 0.1, 1).translate(rx, ry, T + 0.56));
  for (const dx of [-0.95, 0, 0.95]) {
    body.add(mSolder, new THREE.BoxGeometry(0.45, 0.72, 0.06).translate(rx + dx, ry - 1.08, T + 0.03));
  }
  for (const dx of [-0.95, 0.95]) {
    body.add(mSolder, new THREE.BoxGeometry(0.45, 0.72, 0.06).translate(rx + dx, ry + 1.08, T + 0.03));
  }

  // 4. LED de encendido (led_on) en (7.8, 0.2)
  const lx = 7.8;
  const ly = 0.2;
  body.add(mSolder, new THREE.BoxGeometry(0.65, 0.85, 0.06).translate(lx - 0.75, ly, T + 0.03));
  body.add(mSolder, new THREE.BoxGeometry(0.65, 0.85, 0.06).translate(lx + 0.75, ly, T + 0.03));
  body.add(mSilk, new THREE.BoxGeometry(1.05, 0.82, 0.22).translate(lx, ly, T + 0.11));
  body.add(mLedOn, new THREE.BoxGeometry(0.92, 0.78, 0.38).translate(lx, ly, T + 0.38));
  addSerigrafia(body, mSilk, "PWR", { x: lx, y: ly + 1.45, z: T + 0.02, height: 0.72, stroke: 0.09, align: "center", face: "top" });

  // 5. Condensadores MLCC y resistencias SMD alrededor del QFN
  for (const [sx, sy, mat] of [
    [-4.3, 1.8, mSmdTan],
    [-4.3, -0.2, mSmdTan],
    [4.3, 1.8, mSmdTan],
    [4.3, -0.2, mSmdTan],
    [-4.3, 3.8, mIc],
    [4.3, 3.8, mIc],
  ]) {
    body.add(mat, new THREE.BoxGeometry(1.1, 0.78, 0.42).translate(sx, sy, T + 0.22));
    body.add(mSolder, new THREE.BoxGeometry(0.3, 0.8, 0.44).translate(sx - 0.65, sy, T + 0.22));
    body.add(mSolder, new THREE.BoxGeometry(0.3, 0.8, 0.44).translate(sx + 0.65, sy, T + 0.22));
  }

  // 6. Soldaduras y etiquetas rotadas 90° para los 8 pines
  for (const [name, px] of PINS) {
    addSoldadura(body, mSolder, { x: px, y: PIN_Y, z: T, rBase: 0.78, rTop: 0.32, height: 0.45, face: "top", segs: 10 });
    addSerigrafia(body, mSilk, name, {
      x: px,
      y: -3.55,
      z: T + 0.02,
      height: 0.72,
      stroke: 0.09,
      align: "center",
      face: "top",
      rotZ: Math.PI / 2,
    });
  }
}

function buildPins() {
  // Bloque plástico de la tira de 8 pines debajo de la placa (z = -2.54..0)
  pines.add(mPlastic, cajaRedondeada(20.32, 2.54, 2.54, 0.14, 1).translate(0, PIN_Y, -1.27));
  for (const [, px] of PINS) {
    pines.add(mSolder, new THREE.BoxGeometry(0.64, 0.64, 8.7).translate(px, PIN_Y, -4.15));
  }
}

buildPCB();
buildTop();
buildPins();

const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));
scene.add(pines.buildGroup("pines", [0, 0, 0]));

for (const [name, px] of PINS) {
  const pinNode = new THREE.Object3D();
  pinNode.name = "pin_" + name;
  pinNode.position.set(px, PIN_Y, PIN_Z);
  scene.add(pinNode);
}
const eyeNode = new THREE.Object3D();
eyeNode.name = "ojo";
eyeNode.position.set(0, 0, 2.2);
scene.add(eyeNode);

await exportarGLB(scene, join(dir, "modelo.glb"));
