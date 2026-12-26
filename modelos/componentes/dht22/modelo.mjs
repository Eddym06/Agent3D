// componentes/dht22/modelo.mjs
// Sensor de temperatura y humedad DHT22. Unidades: mm, +Z arriba.
// Origen en el centro de la cara trasera z = 0; rejilla mira a +Z; patas salen a -Y.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  rectRedondeado,
  cajaRedondeada,
  addSerigrafia,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const W = 15.1;
const L = 25.1; // y de -12.55 a +12.55
const H = 7.7; // z de 0 a 7.7
const BODY_Y0 = -12.55;
const BODY_Y1 = 7.55; // de 7.55 a 12.55 está la pestaña superior escalonada con taladro
const HOLE_Y = 10.0;
const HOLE_R = 1.5;

const PINS = [
  ["VCC", -3.81],
  ["DATA", -1.27],
  ["NC", 1.27],
  ["GND", 3.81],
];
const PIN_Y = -20.0;
const PIN_Z = 1.5;

// Materiales (6 en body + 1 en pines = 7 mallas totales)
const mWhite = new THREE.MeshStandardMaterial({ name: "shellWhite", color: 0xf0f2f4, roughness: 0.42, metalness: 0.02 });
const mCavity = new THREE.MeshStandardMaterial({ name: "cavityDark", color: 0x181c22, roughness: 0.88, metalness: 0.06 });
const mPcb = new THREE.MeshStandardMaterial({ name: "innerPcb", color: 0x1e6b3f, roughness: 0.46, metalness: 0.06 });
const mSensor = new THREE.MeshStandardMaterial({ name: "innerSensor", color: 0xc29b61, roughness: 0.38, metalness: 0.25 });
const mChip = new THREE.MeshStandardMaterial({ name: "innerChip", color: 0x22262d, roughness: 0.45, metalness: 0.08 });
const mGray = new THREE.MeshStandardMaterial({ name: "silkGray", color: 0x6c757d, roughness: 0.58, metalness: 0.02 });
const mPin = new THREE.MeshStandardMaterial({ name: "solderSilver", color: 0xd0d4da, roughness: 0.2, metalness: 0.92 });

const body = crearColector();
const pines = crearColector();

function buildHousing() {
  // 1. Pestaña superior con taladro Ø3 mm (y = 7.0..12.55, z = 0..2.8 mm)
  const tabShape = new THREE.Shape();
  const hw = W / 2;
  tabShape.moveTo(-hw + 1.0, 6.5);
  tabShape.lineTo(hw - 1.0, 6.5);
  tabShape.lineTo(hw - 1.0, L / 2 - 1.6);
  tabShape.quadraticCurveTo(hw - 1.0, L / 2, hw - 2.6, L / 2);
  tabShape.lineTo(-hw + 2.6, L / 2);
  tabShape.quadraticCurveTo(-hw + 1.0, L / 2, -hw + 1.0, L / 2 - 1.6);
  tabShape.closePath();
  const tabHole = new THREE.Path();
  tabHole.absarc(0, HOLE_Y, HOLE_R, 0, Math.PI * 2, true);
  tabShape.holes.push(tabHole);
  body.add(
    mWhite,
    new THREE.ExtrudeGeometry(tabShape, { depth: 2.5, bevelEnabled: true, bevelThickness: 0.15, bevelSize: 0.15, bevelSegments: 1, curveSegments: 10 }).translate(0, 0, 0.15),
  );

  // 2. Caja trasera y paredes laterales huecas (z = 0..6.4 mm, y = -12.55..+7.55)
  const boxL = BODY_Y1 - BODY_Y0; // 20.1 mm
  const boxCy = (BODY_Y0 + BODY_Y1) / 2; // -2.5 mm

  // Pared trasera maciza (z = 0..1.1 mm)
  body.add(mWhite, cajaRedondeada(W, boxL, 1.1, 0.35, 1).translate(0, boxCy, 0.55));
  // Pared izquierda y derecha
  body.add(mWhite, cajaRedondeada(1.35, boxL, H - 0.3, 0.28, 1).translate(-W / 2 + 0.68, boxCy, (H - 0.3) / 2));
  body.add(mWhite, cajaRedondeada(1.35, boxL, H - 0.3, 0.28, 1).translate(W / 2 - 0.68, boxCy, (H - 0.3) / 2));
  // Pared inferior (-Y) y pared superior (+Y)
  body.add(mWhite, cajaRedondeada(W, 1.5, H - 0.3, 0.28, 1).translate(0, BODY_Y0 + 0.75, (H - 0.3) / 2));
  body.add(mWhite, cajaRedondeada(W, 1.5, H - 0.3, 0.28, 1).translate(0, BODY_Y1 - 0.75, (H - 0.3) / 2));

  // 3. Carátula frontal con rejilla de VERDAD (4 columnas × 6 filas de huecos pasantes, z = 6.3..7.7 mm)
  const faceShape = rectRedondeado(W - 0.4, boxL - 0.4, 0.8);
  const cols = 4;
  const rows = 6;
  const holeW = 2.05;
  const holeH = 1.65;
  const gapX = 0.72;
  const gapY = 0.85;
  const gridW = cols * holeW + (cols - 1) * gapX;
  const gridH = rows * holeH + (rows - 1) * gapY;
  const gx0 = -gridW / 2;
  const gy0 = -gridH / 2;

  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const x0 = gx0 + c * (holeW + gapX);
      const y0 = gy0 + r * (holeH + gapY);
      const hole = new THREE.Path();
      hole.moveTo(x0, y0);
      hole.lineTo(x0 + holeW, y0);
      hole.lineTo(x0 + holeW, y0 + holeH);
      hole.lineTo(x0, y0 + holeH);
      hole.closePath();
      faceShape.holes.push(hole);
    }
  }
  const frontFace = new THREE.ExtrudeGeometry(faceShape, {
    depth: 1.2,
    bevelEnabled: true,
    bevelThickness: 0.1,
    bevelSize: 0.1,
    bevelSegments: 1,
    curveSegments: 8,
  });
  frontFace.translate(0, boxCy, 6.4); // cima exacta en z = 7.7 mm
  body.add(mWhite, frontFace);

  // 4. Interior visible a través de los huecos de la rejilla (más cerca del frente para leerse en 3/4)
  body.add(mCavity, new THREE.BoxGeometry(W - 2.6, boxL - 2.8, 1.2).translate(0, boxCy, 3.2));
  // PCB verde interior
  body.add(mPcb, new THREE.BoxGeometry(11.2, 15.8, 0.8).translate(0, boxCy, 4.3));
  // Sensor capacitivo de humedad (plaquita ocre/oro rectangular arriba)
  body.add(mSensor, new THREE.BoxGeometry(5.6, 5.2, 1.1).translate(0, boxCy + 3.2, 5.1));
  // Chip/termistor negro abajo
  body.add(mChip, new THREE.BoxGeometry(4.2, 4.2, 1.0).translate(0, boxCy - 3.6, 5.0));

  // Pequeña línea de unión lateral en z = 2.6 mm
  body.add(mGray, new THREE.BoxGeometry(W + 0.04, boxL - 1.2, 0.12).translate(0, boxCy, 2.6));

  // Numeración alineada con cada pin (1 = VCC en x = -3.81, 4 = GND en x = +3.81)
  for (let i = 0; i < PINS.length; i++) {
    addSerigrafia(body, mGray, String(i + 1), {
      x: PINS[i][1],
      y: BODY_Y0 + 2.0,
      z: -0.02,
      height: 1.3,
      stroke: 0.16,
      align: "center",
      face: "bot",
    });
  }
}

function buildPins() {
  for (const [, px] of PINS) {
    // Pata plana desde dentro del cuerpo (-12.55) hasta -20.0 mm
    pines.add(mPin, new THREE.BoxGeometry(0.62, BODY_Y0 - PIN_Y + 0.8, 0.5).translate(px, (BODY_Y0 + PIN_Y) / 2 + 0.4, PIN_Z));
    // Punta biselada exacta en y = -20.0 mm
    const tip = new THREE.CylinderGeometry(0.18, 0.3, 0.38, 8);
    tip.rotateX(Math.PI / 2);
    tip.translate(px, PIN_Y, PIN_Z);
    pines.add(mPin, tip);
  }
}

buildHousing();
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
eyeNode.position.set(0, 0, H);
scene.add(eyeNode);

await exportarGLB(scene, join(dir, "modelo.glb"));
