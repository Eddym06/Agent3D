// componentes/sharp-gp2y0a21/modelo.mjs
// Sensor de distancia IR Sharp GP2Y0A21. Unidades: mm, +Z arriba.
// Origen en el centro del cuerpo, cara trasera z = 0; lentes miran a +Z; JST en -Y.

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
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

// Cotas (según ficha.json y hoja GP2Y0A21YK0F)
const W = 29.5;
const D = 13.0;
const H = 13.5;
const EAR_SPAN = 44.6; // orejas con agujeros a ±18.5 mm (37 mm entre centros)
const HOLE_X = 18.5;
const HOLE_R = 1.6; // Ø 3.2 mm para M3
const EAR_H = 1.65;

const PINS = [
  ["VO", -2.0],
  ["GND", 0.0],
  ["VCC", 2.0],
];
const PIN_Y = -8.0;
const PIN_Z = 3.0;

// Materiales (9 mallas en body + 1 malla en orejas = 10 mallas totales)
const mShell = new THREE.MeshStandardMaterial({
  name: "shellBlack",
  color: 0x1b1f25,
  roughness: 0.42,
  metalness: 0.08,
});
const mTrim = new THREE.MeshStandardMaterial({
  name: "shellMatte",
  color: 0x262b33,
  roughness: 0.7,
  metalness: 0.05,
});
const mLens = new THREE.MeshStandardMaterial({
  name: "irLens",
  color: 0x101218,
  roughness: 0.06,
  metalness: 0.28,
});
const mLensRx = new THREE.MeshStandardMaterial({
  name: "rxLens",
  color: 0x1a2638,
  roughness: 0.08,
  metalness: 0.32,
});
const mJst = new THREE.MeshStandardMaterial({
  name: "jstWhite",
  color: 0xe6e3da,
  roughness: 0.5,
  metalness: 0.02,
});
const mMetal = new THREE.MeshStandardMaterial({
  name: "metalPin",
  color: 0xd0d4da,
  roughness: 0.2,
  metalness: 0.92,
});
const mCavity = new THREE.MeshStandardMaterial({
  name: "cavityDark",
  color: 0x0d0f13,
  roughness: 0.92,
  metalness: 0.06,
});
const mSilk = new THREE.MeshStandardMaterial({
  name: "silkWhite",
  color: 0xe6e8eb,
  roughness: 0.58,
  metalness: 0.02,
});
const mBackMetal = new THREE.MeshStandardMaterial({
  name: "backShield",
  color: 0x8e959e,
  roughness: 0.38,
  metalness: 0.75,
});

const body = crearColector();
const orejas = crearColector();

// ============================================================================
// CUERPO PRINCIPAL (29.5 x 13.0 x 13.5 mm)
// ============================================================================
function buildBody() {
  // 1. Base de la carcasa (z = 0.08..10.2 mm)
  const mainBox = cajaRedondeada(W, D, 10.12, 0.85, 2);
  mainBox.translate(0, 0, 5.14);
  body.add(mShell, mainBox);

  // Escalón superior / tapa óptica (z = 9.8..13.0 mm)
  const topDeck = cajaRedondeada(W - 0.6, D - 0.6, 3.2, 0.55, 2);
  topDeck.translate(0, 0, 11.4);
  body.add(mTrim, topDeck);

  // Borde/bisel central entre las dos lentes (z = 12.6..13.35 mm)
  body.add(mShell, cajaRedondeada(7.2, 10.4, 0.75, 0.25, 1).translate(0, 0, 13.0));

  // Dos lentes circulares en x = -10 (emisor IR) y x = +10 (receptor PSD), cima en z = 13.5 mm
  for (const [lx, lensMat, rOuter, rGlass] of [
    [-10.0, mLens, 4.9, 3.8],
    [10.0, mLensRx, 4.9, 3.8],
  ]) {
    // Aro biselado de la lente
    const bezel = revolucionZ(
      [
        [rGlass, 12.6],
        [rOuter + 0.35, 12.6],
        [rOuter + 0.2, 13.32],
        [rOuter - 0.2, 13.48],
        [rGlass - 0.15, 13.48],
        [rGlass - 0.25, 12.95],
        [rGlass, 12.6],
      ],
      32,
    );
    bezel.translate(lx, 0, 0);
    body.add(mShell, bezel);

    // Cavidad oscura interior
    body.add(mCavity, cilindro(rGlass - 0.1, rGlass - 0.1, 0.35, "z", 24).translate(lx, 0, 12.8));

    // Lente convexa de infrarrojo (cima exacta en z = 13.50 mm)
    const dome = new THREE.SphereGeometry(rGlass - 0.15, 24, 14);
    dome.scale(1, 1, 0.22);
    dome.translate(lx, 0, 12.7);
    body.add(lensMat, dome);
  }

  // Blindaje metálico en la cara trasera (z = 0.00..0.14 mm, sin Z-fighting)
  body.add(mBackMetal, new THREE.BoxGeometry(22.0, 9.6, 0.14).translate(0, 0, 0.07));
  // 2 pestañas de ajuste metálicas en el blindaje trasero
  body.add(mMetal, new THREE.BoxGeometry(2.0, 0.9, 0.16).translate(-11.4, 0, 0.08));
  body.add(mMetal, new THREE.BoxGeometry(2.0, 0.9, 0.16).translate(11.4, 0, 0.08));

  // Conector blanco JST PH de 3 pines hueco real en la cara -Y (z centrada en 3.0)
  // Pared trasera (y = -6.5..-6.95), techo, suelo y laterales
  body.add(mJst, new THREE.BoxGeometry(8.0, 0.45, 4.6).translate(0, -6.72, PIN_Z));
  body.add(mJst, new THREE.BoxGeometry(8.0, 2.8, 0.65).translate(0, -7.9, PIN_Z + 1.98));
  body.add(mJst, new THREE.BoxGeometry(8.0, 2.8, 0.65).translate(0, -7.9, PIN_Z - 1.98));
  body.add(mJst, new THREE.BoxGeometry(0.75, 2.8, 4.6).translate(-3.62, -7.9, PIN_Z));
  body.add(mJst, new THREE.BoxGeometry(0.75, 2.8, 4.6).translate(3.62, -7.9, PIN_Z));
  // Fondo oscuro interior detrás de los pines
  body.add(mCavity, new THREE.BoxGeometry(6.5, 0.12, 3.3).translate(0, -6.96, PIN_Z));
  // Guías superiores del enchufe JST
  body.add(mJst, new THREE.BoxGeometry(1.1, 1.8, 0.45).translate(-2.2, -7.7, PIN_Z + 2.45));
  body.add(mJst, new THREE.BoxGeometry(1.1, 1.8, 0.45).translate(2.2, -7.7, PIN_Z + 2.45));

  // 3 pines metálicos visibles dentro de la boca hueca, punta exacta en (x, -8, 3)
  for (const [, px] of PINS) {
    const pin = new THREE.BoxGeometry(0.55, 1.15, 0.55);
    pin.translate(px, -7.45, PIN_Z);
    body.add(mMetal, pin);
    const tip = new THREE.CylinderGeometry(0.18, 0.32, 0.36, 8);
    tip.rotateX(Math.PI / 2);
    tip.translate(px, PIN_Y, PIN_Z);
    body.add(mMetal, tip);
  }

  // Serigrafía funcional discreta en el puente central superior
  addSerigrafia(body, mSilk, "IR", {
    x: 0,
    y: 2.3,
    z: 13.38,
    height: 1.85,
    stroke: 0.2,
    align: "center",
    face: "top",
  });
  addSerigrafia(body, mSilk, "O", { x: -2.0, y: -3.1, z: 13.38, height: 1.05, stroke: 0.13, align: "center", face: "top" });
  addSerigrafia(body, mSilk, "G", { x: 0.0, y: -3.1, z: 13.38, height: 1.05, stroke: 0.13, align: "center", face: "top" });
  addSerigrafia(body, mSilk, "+", { x: 2.0, y: -3.1, z: 13.38, height: 1.05, stroke: 0.13, align: "center", face: "top" });
  addSerigrafia(body, mSilk, "10-80", { x: 0, y: -0.4, z: 13.38, height: 0.9, stroke: 0.11, align: "center", face: "top" });
}

// ============================================================================
// OREJAS DE MONTAJE (nodo hermano orejas para que body mida 29.5 x 13 x 13.5)
// ============================================================================
function buildEars() {
  for (const side of [-1, 1]) {
    const earW = 8.4; // desde x = ±14.2 hasta ±22.6
    const earH = 8.0;
    const s = rectRedondeado(earW, earH, 3.2);
    const hole = new THREE.Path();
    hole.absarc(side * 0.4, 0, HOLE_R, 0, Math.PI * 2, true);
    s.holes.push(hole);
    const geo = new THREE.ExtrudeGeometry(s, {
      depth: EAR_H,
      bevelEnabled: true,
      bevelThickness: 0.15,
      bevelSize: 0.15,
      bevelSegments: 1,
      curveSegments: 10,
    });
    geo.translate(side * (HOLE_X - 0.4), 0, 0.15);
    orejas.add(mTrim, geo);
  }
  void EAR_SPAN;
}

buildBody();
buildEars();

// ============================================================================
// Escena y nodos requeridos
// ============================================================================
const scene = new THREE.Scene();

const bodyGroup = body.buildGroup("body", [0, 0, 0]);
scene.add(bodyGroup);

const earsGroup = orejas.buildGroup("orejas", [0, 0, 0]);
scene.add(earsGroup);

for (const [name, px] of PINS) {
  const pinNode = new THREE.Object3D();
  pinNode.name = "pin_" + name;
  pinNode.position.set(px, PIN_Y, PIN_Z);
  scene.add(pinNode);
}
for (const [name, x] of [
  ["emisor", -10],
  ["receptor", 10],
]) {
  const mark = new THREE.Object3D();
  mark.name = name;
  mark.position.set(x, 0, H);
  scene.add(mark);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
