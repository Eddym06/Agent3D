// componentes/pir-hc-sr501/modelo.mjs
// Sensor PIR HC-SR501. Unidades: mm, +Z arriba.
// Origen en el centro de la placa, cara inferior z = 0; cúpula mira a +Z; pines salen a -Z.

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

const W = 32.0;
const H = 24.0;
const T = 1.6;
const HOLE_X = 14.0; // 28 mm entre centros
const HOLE_R = 1.05; // M2

const PINS = [
  ["VCC", -2.54],
  ["OUT", 0.0],
  ["GND", 2.54],
];
const PIN_Y = -10.0;
const PIN_Z = -9.0;

// Materiales (11 mallas en body <= 12)
const mMask = new THREE.MeshStandardMaterial({ name: "pcbMask", color: 0x1b6e42, roughness: 0.42, metalness: 0.06 });
const mEdge = new THREE.MeshStandardMaterial({ name: "pcbEdge", color: 0x9b8f64, roughness: 0.78, metalness: 0.02 });
const mSilk = new THREE.MeshStandardMaterial({ name: "silkWhite", color: 0xe6e8eb, roughness: 0.58, metalness: 0.02 });
const mDome = new THREE.MeshStandardMaterial({ name: "fresnelWhite", color: 0xf1f3f5, roughness: 0.34, metalness: 0.02 });
const mIc = new THREE.MeshStandardMaterial({ name: "icBlack", color: 0x24282f, roughness: 0.44, metalness: 0.08 });
const mSolder = new THREE.MeshStandardMaterial({ name: "solderSilver", color: 0xd0d4da, roughness: 0.2, metalness: 0.92 });
const mPlastic = new THREE.MeshStandardMaterial({ name: "darkPlastic", color: 0x171a1f, roughness: 0.68, metalness: 0.03 });
const mPotOrange = new THREE.MeshStandardMaterial({ name: "potOrange", color: 0xe67e22, roughness: 0.4, metalness: 0.04 });
const mJumperYellow = new THREE.MeshStandardMaterial({ name: "jumperYellow", color: 0xf1c40f, roughness: 0.42, metalness: 0.04 });
const mCapMetal = new THREE.MeshStandardMaterial({ name: "aluminumCap", color: 0xc2c7ce, roughness: 0.28, metalness: 0.86 });
const mSmdTan = new THREE.MeshStandardMaterial({ name: "smdCapTan", color: 0xb8864d, roughness: 0.36, metalness: 0.08 });

const body = crearColector();

function buildPCB() {
  const shape = rectRedondeado(W, H, 1.2);
  for (const sx of [-HOLE_X, HOLE_X]) {
    const hole = new THREE.Path();
    hole.absarc(sx, 0, HOLE_R + 0.05, 0, Math.PI * 2, true);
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
    ring.translate(sx, 0, 0);
    body.add(mSolder, ring);
  }
}

function buildFresnelDome() {
  // Base cuadrada redondeada de la cúpula (23.2 x 23.2 mm sobre z = 1.6 mm)
  const flange = cajaRedondeada(23.2, 23.2, 2.8, 1.4, 2);
  flange.translate(0, 0, T + 1.4);
  body.add(mDome, flange);

  // Anillo base cilíndrico de transición (Ø 22.8 mm)
  body.add(mDome, cilindro(11.35, 11.45, 2.4, "z", 32).translate(0, 0, T + 3.8));

  // Cúpula hemisférica de Fresnel con facetas planas marcadas (ápice en z = 20.0 mm)
  const baseZ = T + 4.0; // z = 5.6 mm
  const apexH = 20.0 - baseZ; // 14.4 mm
  const rDome = 11.05;
  const ico = new THREE.IcosahedronGeometry(1, 2);
  const pos = ico.attributes.position;
  const kept = [];
  for (let i = 0; i < pos.count; i += 3) {
    const za = pos.getZ(i);
    const zb = pos.getZ(i + 1);
    const zc = pos.getZ(i + 2);
    const zAvg = (za + zb + zc) / 3;
    if (zAvg < -0.04) continue; // descartar semiesfera inferior
    for (let k = 0; k < 3; k++) {
      let x = pos.getX(i + k);
      let y = pos.getY(i + k);
      let z = Math.max(0, pos.getZ(i + k));
      // Ligerísima compresión radial por anillos para simular las facetas Fresnel
      const rLen = Math.hypot(x, y, z);
      x /= rLen;
      y /= rLen;
      z /= rLen;
      kept.push(x * rDome, y * rDome, z * apexH + baseZ);
    }
  }
  const domeGeo = new THREE.BufferGeometry();
  domeGeo.setAttribute("position", new THREE.Float32BufferAttribute(kept, 3));
  domeGeo.computeVertexNormals();
  // Normalizar tope exacto en z = 20.0 mm
  domeGeo.computeBoundingBox();
  const maxZ = domeGeo.boundingBox.max.z;
  if (Math.abs(maxZ - 20.0) > 0.01) {
    domeGeo.translate(0, 0, 20.0 - maxZ);
  }
  body.add(mDome, domeGeo);

  // Pequeños anillos/nervios de Fresnel concéntricos sobre la cúpula para máxima lectura
  for (const [f, tube] of [
    [0.32, 0.2],
    [0.6, 0.18],
    [0.84, 0.16],
  ]) {
    const ringR = Math.cos(f * Math.PI * 0.48) * rDome;
    const ringZ = Math.sin(f * Math.PI * 0.48) * apexH + baseZ;
    const torus = new THREE.TorusGeometry(ringR, tube, 6, 28);
    torus.translate(0, 0, ringZ);
    body.add(mDome, torus);
  }
}

function buildBottom() {
  // 1. Dos potenciómetros naranjas icónicos (sensibilidad y tiempo) en +Y, mirando a -Z
  for (const [px, label, lx] of [
    [-5.4, "TX", -10.8],
    [5.4, "SX", 10.8],
  ]) {
    body.add(mPotOrange, cajaRedondeada(6.8, 6.8, 4.4, 0.28, 1).translate(px, 8.0, -2.2));
    body.add(mSilk, cilindro(2.15, 2.15, 0.42, "z", 18).translate(px, 8.0, -4.52));
    body.add(mPlastic, new THREE.BoxGeometry(2.55, 0.58, 0.34).translate(px, 8.0, -4.68));
    body.add(mPlastic, new THREE.BoxGeometry(0.58, 2.55, 0.34).translate(px, 8.0, -4.68));
    addSerigrafia(body, mSilk, label, { x: lx, y: 8.0, z: -0.02, height: 1.0, stroke: 0.12, align: "center", face: "bot" });
  }

  // 2. Chip BISS0001 (SOIC-16) en el centro de la cara inferior
  body.add(mIc, cajaRedondeada(10.0, 3.9, 1.4, 0.16, 1).translate(0, -0.5, -0.72));
  body.add(mSilk, cilindro(0.32, 0.32, 0.05, "z", 10).translate(-4.1, -1.7, -1.44));
  for (let i = 0; i < 8; i++) {
    const lx = -4.445 + i * 1.27;
    for (const s of [-1, 1]) {
      body.add(mSolder, new THREE.BoxGeometry(0.55, 1.15, 0.05).translate(lx, -0.5 + s * 2.55, -0.025));
      body.add(mSolder, new THREE.BoxGeometry(0.4, 0.9, 0.2).translate(lx, -0.5 + s * 2.25, -0.38));
    }
  }

  // 3. Tira de 3 pines rectos saliendo hacia -Z en y = -10.0 (puntas exactas en z = -9.0)
  body.add(mPlastic, cajaRedondeada(7.62, 2.54, 2.54, 0.16, 1).translate(0, PIN_Y, -1.27));
  for (const [name, px] of PINS) {
    body.add(mSolder, new THREE.BoxGeometry(0.64, 0.64, 9.2).translate(px, PIN_Y, -4.4));
    addSoldadura(body, mSolder, { x: px, y: PIN_Y, z: T, rBase: 0.8, rTop: 0.32, height: 0.45, face: "top", segs: 10 });
    addSerigrafia(body, mSilk, name, { x: px, y: PIN_Y + 2.4, z: -0.02, height: 0.85, stroke: 0.1, align: "center", face: "bot" });
  }

  // 4. Puente amarillo selector de disparo (H/L) en (+10.5, -7.2)
  const jx = 10.2;
  const jy = -7.2;
  body.add(mPlastic, cajaRedondeada(2.54, 7.62, 2.5, 0.14, 1).translate(jx, jy, -1.25));
  for (const dy of [-2.54, 0, 2.54]) {
    body.add(mSolder, new THREE.BoxGeometry(0.62, 0.62, 5.8).translate(jx, jy + dy, -2.9));
  }
  // Capuchón amarillo uniendo H (0 y +2.54)
  body.add(mJumperYellow, cajaRedondeada(2.6, 5.2, 5.2, 0.2, 1).translate(jx, jy + 1.27, -4.1));
  addSerigrafia(body, mSilk, "H", { x: jx - 3.0, y: jy + 2.4, z: -0.02, height: 1.0, stroke: 0.13, align: "center", face: "bot" });
  addSerigrafia(body, mSilk, "L", { x: jx - 3.0, y: jy - 2.4, z: -0.02, height: 1.0, stroke: 0.13, align: "center", face: "bot" });

  // 5. Cuatro condensadores en las esquinas del dorso (-Z)
  for (const [cx, cy] of [
    [-12.2, 8.6],
    [12.2, 8.6],
    [-11.8, -7.8],
    [13.4, -7.2],
  ]) {
    body.add(mPlastic, cajaRedondeada(3.6, 3.6, 0.35, 0.14, 1).translate(cx, cy, -0.175));
    body.add(mCapMetal, cilindro(1.55, 1.55, 4.2, "z", 16).translate(cx, cy, -2.4));
  }

  // Condensadores MLCC y resistencias SMD discretas
  for (const [cx, cy] of [
    [-9.5, 1.5],
    [-9.5, -1.8],
    [9.8, 2.2],
    [9.8, -1.2],
    [0, -5.6],
    [3.2, -5.6],
  ]) {
    body.add(mSmdTan, new THREE.BoxGeometry(1.1, 0.85, 0.48).translate(cx, cy, -0.25));
    body.add(mSolder, new THREE.BoxGeometry(0.3, 0.87, 0.5).translate(cx - 0.65, cy, -0.25));
    body.add(mSolder, new THREE.BoxGeometry(0.3, 0.87, 0.5).translate(cx + 0.65, cy, -0.25));
  }

  // Serigrafía de pines de la PCB (cara inferior)
  addSerigrafia(body, mSilk, "BISS0001", { x: 0, y: -0.5, z: -1.44, height: 0.72, stroke: 0.09, align: "center", face: "bot" });
}

buildPCB();
buildFresnelDome();
buildBottom();

const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));

for (const [name, px] of PINS) {
  const pinNode = new THREE.Object3D();
  pinNode.name = "pin_" + name;
  pinNode.position.set(px, PIN_Y, PIN_Z);
  scene.add(pinNode);
}
const eyeNode = new THREE.Object3D();
eyeNode.name = "ojo";
eyeNode.position.set(0, 0, 20.0);
scene.add(eyeNode);

await exportarGLB(scene, join(dir, "modelo.glb"));
