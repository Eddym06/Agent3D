// componentes/potenciometro/modelo.mjs
// Potenciómetro rotativo de panel de 16 mm, 10 kΩ (tipo WH148). Unidades: mm, +Z arriba.
// Origen en el centro del eje a la altura del plano de montaje (z = 0).
// Nodo móvil "eje" gira 300° (-150°..+150°) sobre +Z sin colisiones. Pin 2 = cursor.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const R_BODY = 8.25;     // Ø16.5 mm (16.0–16.9 mm)
const H_BODY = 9.30;     // profundidad de la caja hacia -Z
const R_BUSH = 3.50;     // rosca M7
const R_BUSH_IN = 3.05;  // diámetro interior hueco del casquillo
const H_BUSH = 6.50;     // longitud del casquillo roscado hacia +Z
const R_SHAFT = 2.85;    // eje Ø6 mm con holgura radial 0.20 mm dentro del casquillo
const H_SHAFT = 15.0;    // altura total del eje desde el plano de montaje
const PIN_PITCH = 5.0;
const PIN_Y = -10.8;
const Z_TIP = -13.5;

// Materiales (5 mallas totales: 4 en body + 1 en eje, tope 8)
const mCaja = new THREE.MeshStandardMaterial({
  name: "caja_metal",
  color: 0xa8b0ba,
  roughness: 0.34,
  metalness: 0.84,
});
const mRosca = new THREE.MeshStandardMaterial({
  name: "rosca_metal",
  color: 0xd0d5dc,
  roughness: 0.22,
  metalness: 0.88,
});
const mFenol = new THREE.MeshStandardMaterial({
  name: "placa_fenolica",
  color: 0x5c3c24,
  roughness: 0.72,
  metalness: 0.04,
});
const mPata = new THREE.MeshStandardMaterial({
  name: "solderSilver",
  color: 0xd0d4da,
  roughness: 0.20,
  metalness: 0.92,
});
const mEje = new THREE.MeshStandardMaterial({
  name: "eje_aluminio",
  color: 0xd2c9b4, // tono champán-latón sutil para distinguir el eje giratorio del casquillo
  roughness: 0.28,
  metalness: 0.86,
});

const colBody = crearColector();
const colEje = crearColector();

// 1. Caja metálica cilíndrica (z = -H_BODY..0) con labio de cierre inferior y pestañas laterales
{
  const housing = new THREE.CylinderGeometry(R_BODY, R_BODY, H_BODY - 0.7, 30);
  housing.rotateX(Math.PI / 2);
  housing.translate(0, 0, -(H_BODY - 0.7) / 2);
  colBody.add(mCaja, housing);

  // Pequeño reborde superior en el plano de montaje (z = -0.3..0)
  const topRim = new THREE.CylinderGeometry(R_BODY + 0.25, R_BODY + 0.25, 0.45, 30);
  topRim.rotateX(Math.PI / 2);
  topRim.translate(0, 0, -0.225);
  colBody.add(mCaja, topRim);

  // 4 pestañas de engarce alrededor de la caja (evitando la placa fenólica en -Y)
  for (const ang of [0, Math.PI / 2, Math.PI, -Math.PI / 2]) {
    if (ang === -Math.PI / 2) continue;
    const tab = new THREE.BoxGeometry(1.1, 2.2, 1.8);
    tab.translate(R_BODY + 0.15, 0, -(H_BODY - 1.4));
    tab.rotateZ(ang);
    colBody.add(mCaja, tab);
  }

  // Tetón antirrotación característico en el plano de montaje (y = -7.55 mm, separado de la tuerca M7)
  const lug = new THREE.BoxGeometry(2.4, 0.85, 2.0);
  lug.translate(0, -7.55, 1.0);
  colBody.add(mCaja, lug);
}

// 2. Placa fenólica base saliendo hacia -Y con las 3 patas en paso de 5 mm
{
  const wafer = new THREE.BoxGeometry(13.6, 6.2, 1.15);
  wafer.translate(0, -8.8, -(H_BODY - 0.575));
  colBody.add(mFenol, wafer);

  // Tapa metálica inferior ligeramente remetida sobre la placa fenólica (sin Z-fighting)
  const capBack = new THREE.CylinderGeometry(R_BODY - 0.35, R_BODY - 0.35, 0.55, 20);
  capBack.rotateX(Math.PI / 2);
  capBack.translate(0, 0, -H_BODY + 0.52);
  colBody.add(mCaja, capBack);
}

// 3. Rosca M7 hueca (anillos simulando filetes) + arandela + tuerca hexagonal
{
  // Tubo interior hueco del casquillo (z = 0..H_BUSH)
  const bushOuter = new THREE.CylinderGeometry(R_BUSH - 0.15, R_BUSH - 0.15, H_BUSH, 18, 1, true);
  bushOuter.rotateX(Math.PI / 2);
  bushOuter.translate(0, 0, H_BUSH / 2);
  colBody.add(mRosca, bushOuter);

  // Tapa anular superior del casquillo
  const topRing = new THREE.RingGeometry(R_BUSH_IN, R_BUSH - 0.15, 18);
  topRing.translate(0, 0, H_BUSH);
  colBody.add(mRosca, topRing);

  // 4 crestas finas de rosca visibles sobre la tuerca (z = 3.2..5.9)
  for (const zt of [3.2, 4.1, 5.0, 5.9]) {
    const thread = new THREE.TorusGeometry(R_BUSH - 0.08, 0.18, 4, 16);
    thread.translate(0, 0, zt);
    colBody.add(mRosca, thread);
  }

  // Arandela plana en el plano de montaje (z = 0.05..0.55)
  const washerShape = new THREE.Shape();
  washerShape.absarc(0, 0, 5.9, 0, Math.PI * 2, false);
  const wHole = new THREE.Path();
  wHole.absarc(0, 0, R_BUSH + 0.08, 0, Math.PI * 2, true);
  washerShape.holes.push(wHole);
  const washer = new THREE.ExtrudeGeometry(washerShape, {
    depth: 0.50,
    bevelEnabled: false,
    curveSegments: 16,
  });
  washer.translate(0, 0, 0.05);
  colBody.add(mRosca, washer);

  // Tuerca hexagonal M7 (10 mm entre caras → radio circunscrito ~5.77 mm, espesor 2.1 mm)
  const nutShape = new THREE.Shape();
  const rHex = 5.77;
  for (let i = 0; i < 6; i++) {
    const a = (Math.PI / 3) * i;
    const x = Math.cos(a) * rHex;
    const y = Math.sin(a) * rHex;
    if (i === 0) nutShape.moveTo(x, y);
    else nutShape.lineTo(x, y);
  }
  nutShape.closePath();
  const nHole = new THREE.Path();
  nHole.absarc(0, 0, R_BUSH + 0.05, 0, Math.PI * 2, true);
  nutShape.holes.push(nHole);
  const nut = new THREE.ExtrudeGeometry(nutShape, {
    depth: 2.1,
    bevelEnabled: false,
    curveSegments: 12,
  });
  nut.translate(0, 0, 0.55);
  colBody.add(mRosca, nut);
}

// 4. Tres patas metálicas saliendo hacia -Z en y = -10.8, paso 5.0 mm (2 = cursor)
for (const px of [-PIN_PITCH, 0, PIN_PITCH]) {
  const len = -(H_BODY - 1.0) - Z_TIP;
  const leg = new THREE.BoxGeometry(0.92, 0.36, len);
  leg.translate(px, PIN_Y, (-(H_BODY - 1.0) + Z_TIP) / 2);
  colBody.add(mPata, leg);

  // Pequeña oreja de unión en la placa fenólica
  const collar = new THREE.BoxGeometry(1.9, 0.5, 1.25);
  collar.translate(px, PIN_Y, -(H_BODY - 0.78));
  colBody.add(mPata, collar);
}

// 5. Eje giratorio partido (nodo "eje", gira -150°..+150° = 300° sobre +Z)
//    Empieza en z = H_BUSH + 0.08 (= 6.58 mm) para holgura total garantizada dentro del casquillo
{
  // Tronco cilíndrico base del eje (z = 6.58..10.2)
  const baseH = 3.62;
  const shaftBase = new THREE.CylinderGeometry(R_SHAFT, R_SHAFT, baseH, 26);
  shaftBase.rotateX(Math.PI / 2);
  shaftBase.translate(0, 0, H_BUSH + 0.08 + baseH / 2);
  colEje.add(mEje, shaftBase);

  // Dos mitades partidas superiores (z = 10.2..H_SHAFT) con ranura central de 1.0 mm para leer el ángulo de giro
  const topH = H_SHAFT - 10.2;
  const slotHalf = 0.50;
  for (const sgn of [-1, 1]) {
    const halfShape = new THREE.Shape();
    const ang = Math.acos(slotHalf / R_SHAFT);
    if (sgn > 0) {
      halfShape.absarc(0, 0, R_SHAFT, -ang, ang, false);
      halfShape.closePath();
    } else {
      halfShape.absarc(0, 0, R_SHAFT, Math.PI - ang, Math.PI + ang, false);
      halfShape.closePath();
    }
    const half = new THREE.ExtrudeGeometry(halfShape, {
      depth: topH,
      bevelEnabled: false,
      curveSegments: 13,
    });
    half.translate(0, 0, 10.2);
    colEje.add(mEje, half);
  }
}

const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body", [0, 0, 0]));
scene.add(colEje.buildGroup("eje", [0, 0, 0]));

for (const [nombre, px] of [["1", -PIN_PITCH], ["2", 0], ["3", PIN_PITCH]]) {
  const n = new THREE.Object3D();
  n.name = "pin_" + nombre;
  n.position.set(px, PIN_Y, Z_TIP);
  scene.add(n);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
