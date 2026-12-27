// componentes/mosfet/modelo.mjs
// MOSFET canal N en encapsulado TO-220AB (IRLZ44N: G-D-S mirando el frente -Y).
// Unidades: mm, +Z arriba. Origen en el centro de la base del cuerpo (z = 0).

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  addSerigrafia,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const W = 10.4;         // ancho TO-220AB (10.29–10.54 mm)
const D = 4.50;         // espesor total del cuerpo plástico (4.20–4.69 mm)
const H_BODY = 9.0;     // altura del bloque epoxi negro
const H_TOT = 15.0;     // altura total incluyendo lengüeta metálica (14.84–15.24 mm)
const TAB_T = 1.30;     // espesor de la lengüeta metálica (1.14–1.40 mm)
const HOLE_R = 1.825;   // Ø3.65 mm (3.54–3.78 mm)
const HOLE_Z = 12.2;    // centro vertical del agujero M3
const PITCH = 2.54;
const Z_TIP = -6.0;
const Y_FRONT = -D / 2; // -2.25 mm (frente marcado)
const Y_BACK = D / 2;   // +2.25 mm (dorso de la lengüeta metálica)

// Materiales (3 mallas totales, tope 6)
const mCuerpo = new THREE.MeshStandardMaterial({
  name: "epoxi_negro",
  color: 0x24282f,
  roughness: 0.44,
  metalness: 0.06,
});
const mMetal = new THREE.MeshStandardMaterial({
  name: "metal_estano",
  color: 0xccd1d8,
  roughness: 0.24,
  metalness: 0.90,
});
const mRotulo = new THREE.MeshStandardMaterial({
  name: "rotulo_laser",
  color: 0xd4d8de,
  roughness: 0.60,
  metalness: 0.04,
});

const col = crearColector();

// 1. Cuerpo epoxi negro TO-220 con sus muescas laterales características (extruido en Y de Y_FRONT a Y_BACK - TAB_T)
{
  const b = 0.18;
  const hw = W / 2 - b;
  const shape = new THREE.Shape();
  // Contorno en el plano XZ visto desde -Y (izquierda -X, derecha +X, abajo 0, arriba H_BODY)
  shape.moveTo(-hw, b);
  shape.lineTo(hw, b);
  shape.lineTo(hw, 5.1);
  // Muesca lateral derecha
  shape.lineTo(hw - 0.55, 5.55);
  shape.lineTo(hw - 0.55, 6.95);
  shape.lineTo(hw, 7.40);
  shape.lineTo(hw, H_BODY - b);
  shape.lineTo(-hw, H_BODY - b);
  shape.lineTo(-hw, 7.40);
  // Muesca lateral izquierda
  shape.lineTo(-hw + 0.55, 6.95);
  shape.lineTo(-hw + 0.55, 5.55);
  shape.lineTo(-hw, 5.1);
  shape.closePath();

  const bodyDepth = D - TAB_T + 0.08;
  const gBody = new THREE.ExtrudeGeometry(shape, {
    depth: bodyDepth - 2 * b,
    bevelEnabled: true,
    bevelThickness: b,
    bevelSize: b,
    bevelSegments: 1,
  });
  // Shape XY → XZ mirando al frente -Y: rotateX(PI/2) pone shape +Y en +Z y extrude +Z en -Y
  gBody.rotateX(Math.PI / 2);
  gBody.translate(0, Y_BACK - TAB_T + 0.08 - b, 0);
  col.add(mCuerpo, gBody);
}

// 2. Lengüeta metálica trasera (z = 0..H_TOT) con taladro real Ø3.65 mm y esquinas superiores achaflanadas
{
  const bt = 0.06;
  const hw = W / 2 - bt;
  const tab = new THREE.Shape();
  tab.moveTo(-hw, 0.2);
  tab.lineTo(hw, 0.2);
  tab.lineTo(hw, H_TOT - 1.1 - bt);
  tab.lineTo(hw - 1.1, H_TOT - bt);
  tab.lineTo(-hw + 1.1, H_TOT - bt);
  tab.lineTo(-hw, H_TOT - 1.1 - bt);
  tab.closePath();

  const hole = new THREE.Path();
  hole.absarc(0, HOLE_Z, HOLE_R + bt, 0, Math.PI * 2, true);
  tab.holes.push(hole);

  const gTab = new THREE.ExtrudeGeometry(tab, {
    depth: TAB_T - 2 * bt,
    bevelEnabled: true,
    bevelThickness: bt,
    bevelSize: bt,
    bevelSegments: 1,
    curveSegments: 24,
  });
  gTab.rotateX(Math.PI / 2);
  gTab.translate(0, Y_BACK - bt, 0);
  col.add(mMetal, gTab);
}

// 3. Tres patas que se estrechan (hombro ancho 1.24 mm → punta 0.78 mm): G (-2.54), D (0), S (+2.54)
{
  const leadT = 0.50;
  for (const px of [-PITCH, 0, PITCH]) {
    // Hombro superior (z = 0.25 .. -2.50)
    const sh = new THREE.Shape();
    sh.moveTo(-0.62, 0.25);
    sh.lineTo(0.62, 0.25);
    sh.lineTo(0.62, -1.95);
    sh.lineTo(0.39, -2.50);
    sh.lineTo(0.39, Z_TIP);
    sh.lineTo(-0.39, Z_TIP);
    sh.lineTo(-0.39, -2.50);
    sh.lineTo(-0.62, -1.95);
    sh.closePath();

    const gLeg = new THREE.ExtrudeGeometry(sh, { depth: leadT, bevelEnabled: false });
    gLeg.rotateX(Math.PI / 2);
    gLeg.translate(px, leadT / 2, 0);
    col.add(mMetal, gLeg);
  }
}

// 4. Rótulo láser en la cara frontal (-Y): IRLZ44N + G/D/S alineados sobre cada pata
{
  const colText = crearColector();
  addSerigrafia(colText, mRotulo, "IRLZ44N", {
    x: 0,
    y: 0.78,
    z: 0,
    height: 1.05,
    stroke: 0.11,
    face: "top",
  });
  for (const [lbl, px] of [["G", -PITCH], ["D", 0], ["S", PITCH]]) {
    addSerigrafia(colText, mRotulo, lbl, {
      x: px,
      y: -1.95,
      z: 0,
      height: 0.78,
      stroke: 0.085,
      face: "top",
    });
  }
  const textMesh = colText.buildGroup("rotulo_tmp").children[0];
  const gText = textMesh.geometry;
  gText.rotateX(Math.PI / 2);
  gText.translate(0, Y_FRONT - 0.03, H_BODY * 0.48);
  col.add(mRotulo, gText);
}

const scene = new THREE.Scene();
scene.add(col.buildGroup("body", [0, 0, 0]));

// Orden IRLZ44N (Infineon TO-220AB): 1=G (-2.54), 2=D (0), 3=S (+2.54)
for (const [nombre, px] of [["G", -PITCH], ["D", 0], ["S", PITCH]]) {
  const n = new THREE.Object3D();
  n.name = "pin_" + nombre;
  n.position.set(px, 0, Z_TIP);
  scene.add(n);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
