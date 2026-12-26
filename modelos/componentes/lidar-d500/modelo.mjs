// componentes/lidar-d500/modelo.mjs
// LiDAR D500 (STL-19P) dToF 360°. Unidades: mm, +Z arriba.
// Origen en el eje de giro, cara inferior z = 0; cero óptico mira a +X; conector en -X.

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
  addTornilloPhillips,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

// ----------------------------------------------------------------------------
// Cotas (según backend/agent3d/plugins/electronics/library/lidar_d500/ficha.json)
// ----------------------------------------------------------------------------
const BASE_X = 54.0;
const BASE_Y = 46.3;
const CORNER_R = 5.0;

const HEAD_Z0 = 17.5; // Cabeza giratoria de 17.5 a 35.0 mm (holgura >= 0.5 mm sobre collar)
const HEAD_Z1 = 35.0;
const HEAD_R = 19.3; // Ø 38.6 mm
const LASER_Z = 28.0; // sensor.eye.at = [0, 0, 28], way = [1, 0, 0]

const MOUNT_HOLES = [
  [-22.0, -18.0],
  [22.0, -18.0],
  [-22.0, 18.0],
  [22.0, 18.0],
];
const HOLE_R = 1.55; // Ø 3.1 mm paso M3/M2.5

const PINS = [
  ["TX", -3.0],
  ["PWM", -1.0],
  ["GND", 1.0],
  ["VCC", 3.0],
];
const PIN_X = -29.0;
const PIN_Z = 6.0;

// ----------------------------------------------------------------------------
// Materiales (7 en body + 5 en cabeza = 12 mallas totales)
// ----------------------------------------------------------------------------
const mBase = new THREE.MeshStandardMaterial({
  name: "baseShell",
  color: 0x22262d,
  roughness: 0.6,
  metalness: 0.14,
});
const mTrim = new THREE.MeshStandardMaterial({
  name: "baseTrim",
  color: 0x3a414c,
  roughness: 0.34,
  metalness: 0.68,
});
const mJst = new THREE.MeshStandardMaterial({
  name: "jstWhite",
  color: 0xe4e2da,
  roughness: 0.52,
  metalness: 0.02,
});
const mMetal = new THREE.MeshStandardMaterial({
  name: "metalPin",
  color: 0xd0d4da,
  roughness: 0.22,
  metalness: 0.9,
});
const mSilk = new THREE.MeshStandardMaterial({
  name: "silkWhite",
  color: 0xe6e8eb,
  roughness: 0.58,
  metalness: 0.02,
});
const mCavity = new THREE.MeshStandardMaterial({
  name: "cavityDark",
  color: 0x101317,
  roughness: 0.9,
  metalness: 0.08,
});
const mLedOn = new THREE.MeshStandardMaterial({
  name: "led_on",
  color: 0x28b463,
  roughness: 0.22,
  metalness: 0.06,
  emissive: 0x062614,
});

const mHead = new THREE.MeshStandardMaterial({
  name: "headBody",
  color: 0x1e2229,
  roughness: 0.38,
  metalness: 0.48,
});
const mWindow = new THREE.MeshStandardMaterial({
  name: "opticalWindow",
  color: 0x11141a,
  roughness: 0.07,
  metalness: 0.22,
});
const mLensRx = new THREE.MeshStandardMaterial({
  name: "lensRx",
  color: 0x244f82,
  roughness: 0.06,
  metalness: 0.4,
});
const mLensTx = new THREE.MeshStandardMaterial({
  name: "lensTx",
  color: 0x9c2230,
  roughness: 0.06,
  metalness: 0.35,
});
const mHeadAccent = new THREE.MeshStandardMaterial({
  name: "headAccent",
  color: 0xc2c7ce,
  roughness: 0.26,
  metalness: 0.86,
});

const body = crearColector();
const cabeza = crearColector();

// ============================================================================
// BASE FIJA (nodo body)
// ============================================================================
function buildBase() {
  // 1. Placa base inferior metálica (z = 0..2.4 mm) con 4 taladros pasantes
  const plateShape = rectRedondeado(BASE_X - 0.4, BASE_Y - 0.4, CORNER_R);
  for (const [hx, hy] of MOUNT_HOLES) {
    const hole = new THREE.Path();
    hole.absarc(hx, hy, HOLE_R, 0, Math.PI * 2, true);
    plateShape.holes.push(hole);
  }
  const bottomPlate = new THREE.ExtrudeGeometry(plateShape, {
    depth: 2.0,
    bevelEnabled: true,
    bevelThickness: 0.2,
    bevelSize: 0.2,
    bevelSegments: 1,
    curveSegments: 8,
  });
  bottomPlate.translate(0, 0, 0.2);
  body.add(mTrim, bottomPlate);

  // 2. Cuerpo principal de la base (z = 2.2..14.6 mm) con bisel y taladros
  const mainShape = rectRedondeado(BASE_X - 0.8, BASE_Y - 0.8, CORNER_R - 0.3);
  for (const [hx, hy] of MOUNT_HOLES) {
    const hole = new THREE.Path();
    hole.absarc(hx, hy, HOLE_R + 0.1, 0, Math.PI * 2, true);
    mainShape.holes.push(hole);
  }
  const mainBody = new THREE.ExtrudeGeometry(mainShape, {
    depth: 11.6,
    bevelEnabled: true,
    bevelThickness: 0.45,
    bevelSize: 0.35,
    bevelSegments: 1,
    curveSegments: 8,
  });
  mainBody.translate(0, 0, 2.65);
  body.add(mBase, mainBody);

  // Ranura perimetral oscura entre cuerpo y tapa
  const seam = new THREE.ExtrudeGeometry(rectRedondeado(BASE_X - 0.6, BASE_Y - 0.6, CORNER_R - 0.2), {
    depth: 0.32,
    bevelEnabled: false,
    curveSegments: 8,
  });
  seam.translate(0, 0, 14.3);
  body.add(mCavity, seam);

  // 3. Tapa superior de la base (z = 14.6..16.6 mm)
  const deckShape = rectRedondeado(BASE_X - 1.2, BASE_Y - 1.2, CORNER_R - 0.4);
  for (const [hx, hy] of MOUNT_HOLES) {
    const hole = new THREE.Path();
    hole.absarc(hx, hy, HOLE_R + 1.5, 0, Math.PI * 2, true); // avellanado superior
    deckShape.holes.push(hole);
  }
  const deckGeo = new THREE.ExtrudeGeometry(deckShape, {
    depth: 1.5,
    bevelEnabled: true,
    bevelThickness: 0.25,
    bevelSize: 0.25,
    bevelSegments: 1,
    curveSegments: 8,
  });
  deckGeo.translate(0, 0, 14.85);
  body.add(mBase, deckGeo);

  // Cuello/anillo de rodamiento fijo (z = 16.3..17.0 mm, holgura 0.5 mm bajo HEAD_Z0)
  const collar = revolucionZ(
    [
      [12.0, 16.3],
      [19.9, 16.3],
      [20.2, 16.6],
      [20.0, 17.0],
      [18.8, 17.0],
      [18.5, 16.6],
      [12.0, 16.6],
    ],
    40,
  );
  body.add(mTrim, collar);

  // Fondo oscuro del pocillo bajo el rotor
  body.add(mCavity, cilindro(18.6, 18.6, 0.3, "z", 32).translate(0, 0, 16.45));

  // Casquillos metálicos en los 4 taladros de montaje
  for (const [hx, hy] of MOUNT_HOLES) {
    const bushing = revolucionZ(
      [
        [HOLE_R, 0.05],
        [HOLE_R + 1.15, 0.05],
        [HOLE_R + 1.15, 16.2],
        [HOLE_R + 0.35, 16.5],
        [HOLE_R, 16.2],
        [HOLE_R, 0.05],
      ],
      18,
    );
    bushing.translate(hx, hy, 0);
    body.add(mMetal, bushing);
  }

  // Tornillos Phillips en la placa inferior (enrasados en z = 0..0.05 mm)
  for (const [sx, sy] of [
    [-14.5, -14.5],
    [14.5, -14.5],
    [-14.5, 14.5],
    [14.5, 14.5],
  ]) {
    body.add(mMetal, cilindro(1.45, 1.45, 0.06, "z", 16).translate(sx, sy, 0.04));
    body.add(mCavity, new THREE.BoxGeometry(1.75, 0.34, 0.06).translate(sx, sy, 0.03));
    body.add(mCavity, new THREE.BoxGeometry(0.34, 1.75, 0.06).translate(sx, sy, 0.03));
  }

  // 4. Conector de 4 hilos (estilo ZH1.5T-4P adaptado al paso de 2 mm de la ficha) en -X
  body.add(mCavity, cajaRedondeada(1.8, 10.6, 6.2, 0.25, 1).translate(-BASE_X / 2 + 0.5, 0, PIN_Z));
  body.add(mJst, cajaRedondeada(2.4, 9.8, 5.2, 0.25, 1).translate(-BASE_X / 2 - 0.5, 0, PIN_Z));
  body.add(mCavity, cajaRedondeada(1.4, 8.6, 3.8, 0.12, 1).translate(-BASE_X / 2 - 1.15, 0, PIN_Z));
  body.add(mJst, cajaRedondeada(0.9, 1.4, 0.9, 0.1, 1).translate(-BASE_X / 2 - 1.0, -3.6, PIN_Z + 2.55));
  body.add(mJst, cajaRedondeada(0.9, 1.4, 0.9, 0.1, 1).translate(-BASE_X / 2 - 1.0, 3.6, PIN_Z + 2.55));

  // 4 terminales metálicos cuya punta exacta está en (-29, y, 6)
  for (const [, py] of PINS) {
    const pin = new THREE.BoxGeometry(2.6, 0.55, 0.55);
    pin.translate(PIN_X + 1.3, py, PIN_Z);
    body.add(mMetal, pin);
    const tip = new THREE.CylinderGeometry(0.18, 0.34, 0.45, 8);
    tip.rotateZ(Math.PI / 2);
    tip.translate(PIN_X + 0.22, py, PIN_Z);
    body.add(mMetal, tip);
  }

  // Nervios de refrigeración en lados +Y y -Y
  for (const side of [-1, 1]) {
    for (let i = -2; i <= 2; i++) {
      const rib = cajaRedondeada(4.8, 0.65, 7.6, 0.15, 1);
      rib.translate(i * 6.5, side * (BASE_Y / 2 - 0.18), 8.2);
      body.add(mTrim, rib);
    }
  }

  // LED de estado (led_on) en el hombro frontal-izquierdo (+X, -Y)
  body.add(mCavity, cilindro(1.15, 1.15, 0.5, "z", 16).translate(22.6, -10.5, 16.5));
  const ledLens = new THREE.SphereGeometry(0.85, 16, 12);
  ledLens.scale(1, 1, 0.55);
  ledLens.translate(22.6, -10.5, 16.65);
  body.add(mLedOn, ledLens);

  // Serigrafía funcional en la cara superior de la base
  // Flecha de cero (0°) apuntando a +X
  const arrowShaft = new THREE.BoxGeometry(3.2, 0.5, 0.08);
  arrowShaft.translate(22.5, 0, 16.64);
  body.add(mSilk, arrowShaft);
  const arrowHead = new THREE.ConeGeometry(1.0, 1.8, 3);
  arrowHead.rotateZ(-Math.PI / 2);
  arrowHead.scale(1, 1, 0.08);
  arrowHead.translate(24.7, 0, 16.64);
  body.add(mSilk, arrowHead);

  addSerigrafia(body, mSilk, "0", { x: 23.6, y: 2.8, z: 16.62, height: 2.0, stroke: 0.22, align: "center", face: "top" });
  addSerigrafia(body, mSilk, "CW", { x: 23.0, y: -3.2, z: 16.62, height: 1.7, stroke: 0.18, align: "center", face: "top" });

  // Etiquetas de los 4 pines en el borde -X de la tapa (separadas del collar)
  for (const [label, py] of PINS) {
    addSerigrafia(body, mSilk, label, {
      x: -23.3,
      y: py * 2.4,
      z: 16.62,
      height: 1.15,
      stroke: 0.13,
      align: "center",
      face: "top",
    });
  }
}

// ============================================================================
// CABEZA GIRATORIA (nodo cabeza, gira alrededor de Z en [0, 0, 0])
// ============================================================================
function buildHead() {
  // 1. Falda inferior de la torreta (z = 17.5..22.9 mm)
  const lowerSkirt = revolucionZ(
    [
      [0.0, HEAD_Z0],
      [18.2, HEAD_Z0],
      [HEAD_R, HEAD_Z0 + 0.8],
      [HEAD_R, 22.6],
      [18.8, 22.9],
      [17.6, 22.9],
      [17.6, 22.2],
      [0.0, 22.2],
    ],
    44,
  );
  cabeza.add(mHead, lowerSkirt);

  // 2. Banda óptica ahumada 360° (z = 22.7..33.1 mm) centrada en LASER_Z = 28.0 mm
  const band = revolucionZ(
    [
      [17.4, 22.7],
      [18.75, 22.7],
      [18.95, 23.0],
      [18.95, 32.8],
      [18.75, 33.1],
      [17.4, 33.1],
      [17.4, 22.7],
    ],
    44,
  );
  cabeza.add(mWindow, band);

  // 3. Tapa superior de aluminio anodizado (z = 33.0..35.0 mm) con ranura concéntrica
  const topCap = revolucionZ(
    [
      [17.6, 33.0],
      [18.8, 33.0],
      [HEAD_R, 33.3],
      [HEAD_R, 34.4],
      [18.4, HEAD_Z1],
      [15.4, HEAD_Z1],
      [15.2, 34.72],
      [14.7, 34.72],
      [14.5, HEAD_Z1],
      [7.2, HEAD_Z1],
      [6.8, 34.6],
      [0.0, 34.6],
    ],
    44,
  );
  cabeza.add(mHead, topCap);

  // Medallón central metálico en la corona (z = 34.55..34.96 mm)
  const centerDisc = revolucionZ(
    [
      [0.0, 34.55],
      [6.6, 34.55],
      [6.9, 34.78],
      [6.5, 34.96],
      [0.0, 34.96],
    ],
    32,
  );
  cabeza.add(mHeadAccent, centerDisc);

  // Marca de cero en la corona alineada con +X
  const tick = new THREE.BoxGeometry(3.8, 0.72, 0.14);
  tick.translate(11.6, 0, HEAD_Z1 - 0.02);
  cabeza.add(mHeadAccent, tick);

  for (let i = 0; i < 4; i++) {
    const a = (i * Math.PI) / 2 + Math.PI / 4;
    const dot = cilindro(0.7, 0.7, 0.16, "z", 10);
    dot.translate(Math.cos(a) * 11.4, Math.sin(a) * 11.4, HEAD_Z1 - 0.02);
    cabeza.add(mHeadAccent, dot);
  }

  // 4. Ventana y barriletes ópticos frontales (+X) integrados en la curva de la banda
  // Barrilete receptor (+Y, mayor diámetro, tono azulado AR)
  const rxBarrel = revolucionZ(
    [
      [2.45, 0.0],
      [3.15, 0.0],
      [3.15, 2.25],
      [2.75, 2.55],
      [2.35, 2.55],
      [2.35, 0.0],
    ],
    22,
  );
  rxBarrel.rotateY(Math.PI / 2);
  rxBarrel.translate(16.75, 3.5, LASER_Z);
  cabeza.add(mHeadAccent, rxBarrel);

  const rxLens = new THREE.SphereGeometry(2.35, 18, 12);
  rxLens.scale(0.32, 1, 1);
  rxLens.translate(18.88, 3.5, LASER_Z);
  cabeza.add(mLensRx, rxLens);

  // Barrilete emisor láser (-Y, menor diámetro, tono rubí)
  const txBarrel = revolucionZ(
    [
      [1.35, 0.0],
      [2.05, 0.0],
      [2.05, 2.25],
      [1.7, 2.55],
      [1.3, 2.55],
      [1.3, 0.0],
    ],
    20,
  );
  txBarrel.rotateY(Math.PI / 2);
  txBarrel.translate(16.75, -4.0, LASER_Z);
  cabeza.add(mHeadAccent, txBarrel);

  const txLens = new THREE.SphereGeometry(1.32, 16, 10);
  txLens.scale(0.35, 1, 1);
  txLens.translate(18.92, -4.0, LASER_Z);
  cabeza.add(mLensTx, txLens);
}

buildBase();
buildHead();

// ============================================================================
// Escena y nodos requeridos
// ============================================================================
const scene = new THREE.Scene();

const bodyGroup = body.buildGroup("body", [0, 0, 0]);
scene.add(bodyGroup);

const headGroup = cabeza.buildGroup("cabeza", [0, 0, 0]);
scene.add(headGroup);

for (const [name, py] of PINS) {
  const pinNode = new THREE.Object3D();
  pinNode.name = "pin_" + name;
  pinNode.position.set(PIN_X, py, PIN_Z);
  bodyGroup.add(pinNode);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
