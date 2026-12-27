// componentes/boton/modelo.mjs
// Pulsador táctil 6 × 6 mm (tipo Omron B3F-1000). Unidades: mm, +Z arriba.
// Origen en el centro de la base (z = 0). 1–2 unidos (y = -2.25), 3–4 unidos (y = +2.25).
// Nodo móvil "tecla" baja 0.25 mm en -Z sin chocar con el cuerpo ni la tapa.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  rectRedondeado,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const BASE = 6.0;
const HALF = BASE / 2;   // 3.0 mm
const H_BASE = 2.95;     // cuerpo plástico negro
const T_LID = 0.45;      // tapa metálica estampada (z = 2.95..3.40)
const H_LID_TOP = H_BASE + T_LID; // 3.40 mm
const H_TOT = 4.30;      // altura total hasta la cima del botón
const BTN_R = 1.72;      // Ø3.44 mm
const HOLE_R = 1.98;     // Ø3.96 mm (holgura radial 0.26 mm para movimiento limpio)
const PIN_X = 3.25;      // paso X = 6.5 mm
const PIN_Y = 2.25;      // paso Y = 4.5 mm
const Z_TIP = -3.2;

// Materiales (4 mallas totales: 3 en body + 1 en tecla, tope 6)
const mNegro = new THREE.MeshStandardMaterial({
  name: "plastico_negro",
  color: 0x1d2026,
  roughness: 0.62,
  metalness: 0.04,
});
const mTecla = new THREE.MeshStandardMaterial({
  name: "tecla_negra",
  color: 0x262a32,
  roughness: 0.46,
  metalness: 0.06,
});
const mTapa = new THREE.MeshStandardMaterial({
  name: "tapa_metal",
  color: 0xc2c8d0,
  roughness: 0.28,
  metalness: 0.88,
});
const mPata = new THREE.MeshStandardMaterial({
  name: "solderSilver",
  color: 0xd0d4da,
  roughness: 0.20,
  metalness: 0.92,
});

const colBody = crearColector();
const colTecla = crearColector();

// 1. Base negra de 6 × 6 mm con rebajes para las 4 patas y 4 remaches en las esquinas
{
  // Bloque principal hasta z = H_BASE (con esquinas verticales redondeadas ligeras)
  const baseShape = rectRedondeado(BASE, BASE, 0.25);
  const gBase = new THREE.ExtrudeGeometry(baseShape, {
    depth: H_BASE - 0.10,
    bevelEnabled: false,
    curveSegments: 2,
  });
  gBase.translate(0, 0, 0.10);
  colBody.add(mNegro, gBase);

  // Pequeños tacos/patitas de apoyo en las esquinas tocando z = 0
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      const foot = new THREE.BoxGeometry(1.1, 1.1, 0.14);
      foot.translate(sx * 2.1, sy * 2.1, 0.07);
      colBody.add(mNegro, foot);
    }
  }

  // 4 remaches plásticos termosellados que atraviesan las esquinas de la tapa metálica
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      const rivet = new THREE.CylinderGeometry(0.46, 0.54, 0.26, 10);
      rivet.rotateX(Math.PI / 2);
      rivet.translate(sx * 2.22, sy * 2.22, H_LID_TOP + 0.08);
      colBody.add(mNegro, rivet);
    }
  }
}

// 2. Tapa metálica estampada con agujero central para el pulsador y pestañas laterales dobladas hacia abajo
{
  const lidShape = rectRedondeado(BASE + 0.16, BASE + 0.16, 0.35);
  const centerHole = new THREE.Path();
  centerHole.absarc(0, 0, HOLE_R, 0, Math.PI * 2, true);
  lidShape.holes.push(centerHole);

  const lid = new THREE.ExtrudeGeometry(lidShape, {
    depth: T_LID,
    bevelEnabled: false,
    curveSegments: 10,
  });
  lid.translate(0, 0, H_BASE);
  colBody.add(mTapa, lid);

  // Dos pestañas laterales de sujeción en ±Y abrazando la base negra
  for (const sy of [-1, 1]) {
    const clip = new THREE.BoxGeometry(1.85, 0.24, 2.0);
    clip.translate(0, sy * (HALF + 0.08), H_BASE - 0.90);
    colBody.add(mTapa, clip);
  }

  // Cuello realzado alrededor del agujero del botón (aro delgado con holgura radial)
  const collarShape = new THREE.Shape();
  collarShape.absarc(0, 0, HOLE_R + 0.36, 0, Math.PI * 2, false);
  const collarHole = new THREE.Path();
  collarHole.absarc(0, 0, HOLE_R, 0, Math.PI * 2, true);
  collarShape.holes.push(collarHole);
  const collar = new THREE.ExtrudeGeometry(collarShape, {
    depth: 0.18,
    bevelEnabled: false,
    curveSegments: 10,
  });
  collar.translate(0, 0, H_LID_TOP);
  colBody.add(mTapa, collar);
}

// 3. Cuatro patas en gancho (kinked snap-in) en 6.5 × 4.5 mm
//    Terminales: 1 (+X,-Y), 2 (-X,-Y) unidos internamente; 3 (-X,+Y), 4 (+X,+Y) unidos internamente
{
  const legW = 0.68; // ancho en Y
  const legT = 0.32; // espesor en X
  for (const sx of [-1, 1]) {
    for (const sy of [-1, 1]) {
      const py = sy * PIN_Y;
      // Perfil XZ en el plano de la pata (izquierda -> derecha si sx = +1, reflejado si sx = -1)
      const pts = [
        [2.75, 1.35],
        [3.35, 1.35],
        [3.72, 0.45],  // gancho/codo exterior de retención
        [3.72, -0.35],
        [3.25, -1.05], // vuelve al paso exacto 3.25 mm
        [3.25, Z_TIP],
      ];
      const sh = new THREE.Shape();
      const s = (x) => sx * x;
      // Contorno cerrado dando espesor legT a lo largo de X
      sh.moveTo(s(pts[0][0]), pts[0][1]);
      for (let i = 1; i < pts.length; i++) sh.lineTo(s(pts[i][0]), pts[i][1]);
      sh.lineTo(s(pts[pts.length - 1][0] - legT), pts[pts.length - 1][1]);
      for (let i = pts.length - 2; i >= 0; i--) {
        sh.lineTo(s(pts[i][0] - legT), pts[i][1] - (i === 0 ? legT : 0));
      }
      sh.closePath();

      const gLeg = new THREE.ExtrudeGeometry(sh, { depth: legW, bevelEnabled: false });
      gLeg.rotateX(Math.PI / 2);
      gLeg.translate(0, py + legW / 2, 0);
      colBody.add(mPata, gLeg);
    }
  }
}

// 4. Botón negro redondo en nodo separado "tecla" (recorrido -0.25 mm en Z)
//    Empieza en z = 3.22 (por encima del cuerpo negro H_BASE = 2.95 mm → 0.27 mm de holgura vertical, 0.02 mm libre incluso pulsado!)
{
  const btnBaseZ = H_BASE + 0.27; // 3.22 mm (al bajar 0.25 mm queda en 2.97 mm > 2.95 mm = CERO colisión)
  const btnH = H_TOT - btnBaseZ - 0.12;
  const gBtn = new THREE.CylinderGeometry(BTN_R - 0.08, BTN_R, btnH, 18);
  gBtn.rotateX(Math.PI / 2);
  gBtn.translate(0, 0, btnBaseZ + btnH / 2);
  colTecla.add(mTecla, gBtn);

  // Corona superior ligeramente abombada / achaflanada
  const cap = new THREE.CylinderGeometry(BTN_R - 0.22, BTN_R - 0.08, 0.12, 18);
  cap.rotateX(Math.PI / 2);
  cap.translate(0, 0, H_TOT - 0.06);
  colTecla.add(mTecla, cap);
}

const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body", [0, 0, 0]));
scene.add(colTecla.buildGroup("tecla", [0, 0, 0]));

// Pines: 1–2 unidos (lado -Y), 3–4 unidos (lado +Y)
for (const [nombre, px, py] of [
  ["1", PIN_X, -PIN_Y],
  ["2", -PIN_X, -PIN_Y],
  ["3", -PIN_X, PIN_Y],
  ["4", PIN_X, PIN_Y],
]) {
  const n = new THREE.Object3D();
  n.name = "pin_" + nombre;
  n.position.set(px, py, Z_TIP);
  scene.add(n);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
