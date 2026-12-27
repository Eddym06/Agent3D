// componentes/led/modelo.mjs
// LED de 5 mm (T-1 3/4) rojo difuso. Unidades: mm, +Z arriba.
// Origen en el centro de la base (z = 0). A = ánodo (x = -1.27, más largo), K = cátodo (x = +1.27, lado plano en +X).

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const R_BODY = 2.50;     // Ø5.0 mm
const R_FLANGE = 2.95;   // Ø5.9 mm
const H_FLANGE = 1.00;   // espesor de la pestaña inferior
const H_TOTAL = 8.60;    // altura total
const Z_DOME_CENTER = H_TOTAL - R_BODY; // 6.10 mm
const FLAT_X = 2.50;     // recorte plano de la pestaña en el lado del cátodo (+X)

const PITCH = 2.54;
const HALF_P = PITCH / 2; // 1.27 mm
const LEAD_W = 0.50;
const Z_A_TIP = -5.0;    // ánodo más largo
const Z_K_TIP = -3.5;    // cátodo más corto

// Materiales (3 mallas totales, tope 6)
const mLed = new THREE.MeshStandardMaterial({
  name: "led_on",
  color: 0xd91818,
  emissive: 0x1e0202,
  emissiveIntensity: 0.25,
  roughness: 0.36,
  metalness: 0.02,
  transparent: true,
  opacity: 0.78,
  depthWrite: false,
});
const mMetal = new THREE.MeshStandardMaterial({
  name: "solderSilver",
  color: 0xd2d6dc,
  roughness: 0.22,
  metalness: 0.90,
});
const mDie = new THREE.MeshStandardMaterial({
  name: "die_chip",
  color: 0xc9a24b,
  roughness: 0.30,
  metalness: 0.75,
});

const colLed = crearColector();
const colMetal = crearColector();
const colDie = crearColector();

// 1. Pestaña inferior Ø5.9 mm con lado plano en el cátodo (+X)
{
  const shape = new THREE.Shape();
  const halfAng = Math.acos(FLAT_X / R_FLANGE); // ángulo donde corta el plano x = FLAT_X
  // Arco desde +halfAng hasta 2*PI - halfAng (sentido antihorario), dejando la cuerda vertical en +X
  shape.absarc(0, 0, R_FLANGE, halfAng, Math.PI * 2 - halfAng, false);
  shape.closePath();

  const flange = new THREE.ExtrudeGeometry(shape, {
    depth: H_FLANGE - 0.14,
    bevelEnabled: true,
    bevelThickness: 0.07,
    bevelSize: 0.07,
    bevelSegments: 1,
    curveSegments: 24,
  });
  flange.translate(0, 0, 0.07);
  colLed.add(mLed, flange);
}

// 2. Cuerpo cilíndrico Ø5.0 mm + domo hemisférico (z = H_FLANGE hasta H_TOTAL)
{
  const pts = [];
  pts.push([R_BODY + 0.06, H_FLANGE]);
  pts.push([R_BODY, H_FLANGE + 0.16]);
  pts.push([R_BODY, Z_DOME_CENTER]);
  const domeSteps = 14;
  for (let i = 1; i <= domeSteps; i++) {
    const a = (Math.PI / 2) * (i / domeSteps);
    pts.push([R_BODY * Math.cos(a), Z_DOME_CENTER + R_BODY * Math.sin(a)]);
  }
  colLed.add(mLed, revolucionZ(pts, 28));
}

// 3. Patas externas cuadradas 0.5 × 0.5 mm (A en -1.27 más larga, K en +1.27 más corta)
for (const [px, zTip] of [[-HALF_P, Z_A_TIP], [HALF_P, Z_K_TIP]]) {
  const len = 0.4 - zTip;
  const shaft = new THREE.BoxGeometry(LEAD_W, LEAD_W, len);
  shaft.translate(px, 0, (0.4 + zTip) / 2);
  colMetal.add(mMetal, shaft);
}

// 4. Armazón interior visible a través de la lente translúcida:
//    - Poste (ánodo, -X): barra más estrecha y vertical
{
  const postShape = new THREE.Shape();
  postShape.moveTo(-HALF_P - 0.25, 0.35);
  postShape.lineTo(-HALF_P + 0.25, 0.35);
  postShape.lineTo(-HALF_P + 0.25, 2.2);
  postShape.lineTo(-0.45, 3.0);
  postShape.lineTo(-0.45, 4.95);
  postShape.lineTo(-0.92, 4.95);
  postShape.lineTo(-0.92, 3.1);
  postShape.lineTo(-HALF_P - 0.25, 2.35);
  postShape.closePath();

  const post = new THREE.ExtrudeGeometry(postShape, { depth: 0.32, bevelEnabled: false });
  post.rotateX(Math.PI / 2);
  post.translate(0, 0.16, 0);
  colMetal.add(mMetal, post);
}

//    - Yunque (cátodo, +X): cabeza ancha tipo copa reflectora característica del LED de 5 mm
{
  const anvilShape = new THREE.Shape();
  anvilShape.moveTo(HALF_P - 0.25, 0.35);
  anvilShape.lineTo(HALF_P + 0.25, 0.35);
  anvilShape.lineTo(HALF_P + 0.25, 2.2);
  anvilShape.lineTo(1.25, 3.1);
  anvilShape.lineTo(1.25, 5.15);
  anvilShape.lineTo(0.35, 5.15);
  anvilShape.lineTo(-0.22, 4.15);
  anvilShape.lineTo(-0.22, 3.65);
  anvilShape.lineTo(0.55, 2.85);
  anvilShape.lineTo(HALF_P - 0.25, 2.15);
  anvilShape.closePath();

  const anvil = new THREE.ExtrudeGeometry(anvilShape, { depth: 0.34, bevelEnabled: false });
  anvil.rotateX(Math.PI / 2);
  anvil.translate(0, 0.17, 0);
  colMetal.add(mMetal, anvil);

  // Pequeño dado emisor asentado en el borde superior del yunque
  const die = new THREE.BoxGeometry(0.42, 0.34, 0.30);
  die.translate(0.55, 0, 5.10);
  colDie.add(mDie, die);
}

const bodyGroup = new THREE.Group();
bodyGroup.name = "body";

const mMetalMesh = colMetal.buildGroup("patas_tmp").children[0];
mMetalMesh.name = "patas";
bodyGroup.add(mMetalMesh);

const mDieMesh = colDie.buildGroup("die_tmp").children[0];
mDieMesh.name = "dado";
bodyGroup.add(mDieMesh);

const mLedMesh = colLed.buildGroup("led_tmp").children[0];
mLedMesh.name = "lente";
bodyGroup.add(mLedMesh);

const scene = new THREE.Scene();
scene.add(bodyGroup);

for (const [nombre, px, zTip] of [["A", -HALF_P, Z_A_TIP], ["K", HALF_P, Z_K_TIP]]) {
  const n = new THREE.Object3D();
  n.name = "pin_" + nombre;
  n.position.set(px, 0, zTip);
  scene.add(n);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
