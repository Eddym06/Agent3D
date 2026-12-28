// modelos/componentes/nema17/modelo.mjs
// Motor paso a paso bipolar NEMA 17 de 40 mm (42,3 × 42,3 × 40,0 mm, eje en D Ø5 mm móvil,
// resalte Ø22 mm, 4 agujeros M3 a 31 mm y conector JST-PH 6 pines / 4 activos).
// Unidades: mm, +Z arriba (eje), conector JST-PH saliendo hacia -Y.

import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import * as THREE from "three";
import {
  exportarGLB,
  crearColector,
  addSerigrafia,
  addTornilloPhillips,
  cajaRedondeada,
  cilindro,
  revolucionZ,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const W = 42.3;
const HW = W / 2;
const H_TOTAL = 40.0;
const CH = 5.0; // Chaflán característico de las 4 esquinas del NEMA 17

const mats = {
  aluSilver: new THREE.MeshStandardMaterial({
    name: "aluSilver",
    color: 0xc4c9d0, // Tapas delantera y trasera de aluminio mecanizado
    roughness: 0.28,
    metalness: 0.88,
  }),
  statorBlack: new THREE.MeshStandardMaterial({
    name: "statorBlack",
    color: 0x22262d, // Núcleo central de láminas de acero al silicio pintadas en negro mate
    roughness: 0.56,
    metalness: 0.25,
  }),
  steelShaft: new THREE.MeshStandardMaterial({
    name: "steelShaft",
    color: 0xd4d8de, // Eje de acero rectificado brillante
    roughness: 0.16,
    metalness: 0.94,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x101318, // Interior de taladros M3, ranuras de laminación y boca del conector
    roughness: 0.88,
    metalness: 0.08,
  }),
  jstWhite: new THREE.MeshStandardMaterial({
    name: "jstWhite",
    color: 0xe4e6e8, // Conector JST-PH blanco roto
    roughness: 0.44,
    metalness: 0.02,
  }),
  brassPin: new THREE.MeshStandardMaterial({
    name: "brassPin",
    color: 0xcda44f, // Contactos metálicos interiores del JST-PH
    roughness: 0.24,
    metalness: 0.9,
  }),
  silkWhite: new THREE.MeshStandardMaterial({
    name: "silkWhite",
    color: 0xe6e8eb, // Grabado láser lateral
    roughness: 0.58,
    metalness: 0.02,
  }),
};

function addCaja(col, mat, dx, dy, dz, x, y, z) {
  const g = new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// Forma octogonal-cuadrada NEMA 17 con esquinas achaflanadas
function crearSeccionNema(w, ch, withHoles = false) {
  const hw = w / 2;
  const s = new THREE.Shape();
  s.moveTo(-hw + ch, -hw);
  s.lineTo(hw - ch, -hw);
  s.lineTo(hw, -hw + ch);
  s.lineTo(hw, hw - ch);
  s.lineTo(hw - ch, hw);
  s.lineTo(-hw + ch, hw);
  s.lineTo(-hw, hw - ch);
  s.lineTo(-hw, -hw + ch);
  s.closePath();

  if (withHoles) {
    for (const [hx, hy] of [[-15.5, 15.5], [15.5, 15.5], [-15.5, -15.5], [15.5, -15.5]]) {
      const hole = new THREE.Path();
      hole.absarc(hx, hy, 1.5, 0, Math.PI * 2, true);
      s.holes.push(hole);
    }
  }
  return s;
}

const body = crearColector();

// 1. Tapa trasera de aluminio (z = 0 a 8,0 mm)
const botShape = crearSeccionNema(W, CH, false);
const botGeo = new THREE.ExtrudeGeometry(botShape, {
  depth: 7.7,
  bevelEnabled: true,
  bevelThickness: 0.25,
  bevelSize: 0.12,
  bevelSegments: 1,
});
botGeo.translate(0, 0, 0.25);
body.add(mats.aluSilver, botGeo);

// 4 tornillos de ensamblaje visibles en la cara trasera (cabezas Allen/Phillips con rebaje)
for (const [sx, sy] of [[-15.5, 15.5], [15.5, 15.5], [-15.5, -15.5], [15.5, -15.5]]) {
  const head = cilindro(2.4, 2.4, 0.45, "z", 16);
  head.translate(sx, sy, -0.18);
  body.add(mats.steelShaft, head);
  const recess = cilindro(1.15, 1.15, 0.16, "z", 6);
  recess.translate(sx, sy, -0.38);
  body.add(mats.cavityDark, recess);
}
// Aro del rodamiento trasero en el centro de la cara inferior
const rearBearing = cilindro(5.5, 5.5, 0.25, "z", 24);
rearBearing.translate(0, 0, -0.05);
body.add(mats.cavityDark, rearBearing);
const rearCap = cilindro(2.5, 2.5, 0.35, "z", 20);
rearCap.translate(0, 0, -0.08);
body.add(mats.steelShaft, rearCap);

// 2. Núcleo laminado central negro (z = 8,2 a 31,8 mm) con ranuras finas de junta
const midShape = crearSeccionNema(W - 0.35, CH - 0.1, false);
const midGeo = new THREE.ExtrudeGeometry(midShape, {
  depth: 23.6,
  bevelEnabled: false,
});
midGeo.translate(0, 0, 8.2);
body.add(mats.statorBlack, midGeo);

// Dos anillos oscuros marcando la junta entre las tapas de aluminio y el núcleo negro
for (const jz of [8.1, 31.9]) {
  const jShape = crearSeccionNema(W - 0.9, CH - 0.2, false);
  const jGeo = new THREE.ExtrudeGeometry(jShape, { depth: 0.3, bevelEnabled: false });
  jGeo.translate(0, 0, jz - 0.15);
  body.add(mats.cavityDark, jGeo);
}

// 3. Tapa frontal de aluminio (z = 32,0 a 40,0 mm) con 4 taladros M3 reales en ±15,5 mm
const topShape = crearSeccionNema(W, CH, true);
const topGeo = new THREE.ExtrudeGeometry(topShape, {
  depth: 7.75,
  bevelEnabled: true,
  bevelThickness: 0.25,
  bevelSize: 0.12,
  bevelSegments: 1,
});
topGeo.translate(0, 0, 32.0);
body.add(mats.aluSilver, topGeo);

// Fondo oscuro en el interior de los 4 taladros M3 ciegos
for (const [hx, hy] of [[-15.5, 15.5], [15.5, 15.5], [-15.5, -15.5], [15.5, -15.5]]) {
  const hPlug = cilindro(1.48, 1.48, 2.0, "z", 14);
  hPlug.translate(hx, hy, 33.2);
  body.add(mats.cavityDark, hPlug);
  // Chaflán metálico de entrada al taladro M3
  const ring = new THREE.RingGeometry(1.5, 2.05, 16);
  ring.translate(hx, hy, 40.02);
  body.add(mats.steelShaft, ring);
}

// 4. Resalte circular centrador frontal hueco (pilot boss Ø22 × 2,0 mm) con pared lisa y arista viva
const bossOuterWall = new THREE.CylinderGeometry(10.95, 10.95, 2.0, 48, 1, true);
bossOuterWall.rotateX(Math.PI / 2);
bossOuterWall.translate(0, 0, 41.0);
body.add(mats.aluSilver, bossOuterWall);
const bossTopFace = new THREE.RingGeometry(5.4, 10.95, 48);
bossTopFace.translate(0, 0, 42.0);
body.add(mats.aluSilver, bossTopFace);
// Sello oscuro y aro brillante interior del rodamiento (hueco para el eje Ø5 mm con holgura > 0,15 mm)
const sealRing = new THREE.RingGeometry(3.65, 5.45, 36);
sealRing.translate(0, 0, 41.96);
body.add(mats.cavityDark, sealRing);
const innerRace = new THREE.RingGeometry(2.68, 3.68, 32);
innerRace.translate(0, 0, 42.0);
body.add(mats.steelShaft, innerRace);

// 5. Conector JST-PH de 6 pines (paso 2,0 mm) en el costado -Y de la tapa trasera
const CON_W = 14.0;
const CON_H = 6.2;
const CON_D = 5.0;
const CON_YC = -HW - CON_D / 2 + 0.4;
const CON_ZC = 4.2;

// Caja exterior blanca con cavidad real
const jstBack = cajaRedondeada(CON_W, 1.6, CON_H, 0.25, 1);
jstBack.translate(0, -HW - 0.4, CON_ZC);
body.add(mats.jstWhite, jstBack);

// 4 paredes perimetrales formando boca hueca hacia -Y
addCaja(body, mats.jstWhite, CON_W, CON_D - 1.2, 0.75, 0, CON_YC - 0.4, CON_ZC + CON_H / 2 - 0.37); // techo
addCaja(body, mats.jstWhite, CON_W, CON_D - 1.2, 0.75, 0, CON_YC - 0.4, CON_ZC - CON_H / 2 + 0.37); // suelo
addCaja(body, mats.jstWhite, 0.9, CON_D - 1.2, CON_H, -CON_W / 2 + 0.45, CON_YC - 0.4, CON_ZC);       // pared -X
addCaja(body, mats.jstWhite, 0.9, CON_D - 1.2, CON_H, CON_W / 2 - 0.45, CON_YC - 0.4, CON_ZC);        // pared +X

// Fondo oscuro interior de la boca JST-PH y 2 nervios guía de polarización
addCaja(body, mats.cavityDark, CON_W - 1.8, 0.5, CON_H - 1.5, 0, -HW - 1.2, CON_ZC);
for (const rx of [-3.2, 3.2]) {
  addCaja(body, mats.jstWhite, 0.65, CON_D - 1.6, 0.75, rx, CON_YC - 0.5, CON_ZC + CON_H / 2 - 0.85);
}

// 4 pines metálicos activos (posiciones 1, 3, 4, 6 -> -5, -1, +1, +5 mm)
const ACTIVE_PINS = [
  ["A+", -5.0],
  ["B+", -1.0],
  ["A-", 1.0],
  ["B-", 5.0],
];
for (const [, px] of ACTIVE_PINS) {
  addCaja(body, mats.brassPin, 0.52, 4.4, 0.52, px, -HW - 2.6, CON_ZC);
}

// 6. Etiqueta láser lateral sobre el núcleo negro (+X)
const lbl = new THREE.Group();
const lblCol = crearColector();
addSerigrafia(lblCol, mats.silkWhite, "NEMA 17", { x: 0, y: 2.2, z: 0, height: 3.4, stroke: 0.36 });
addSerigrafia(lblCol, mats.silkWhite, "1.8 DEG  1.7A", { x: 0, y: -2.6, z: 0, height: 2.0, stroke: 0.22 });
const lblGrp = lblCol.buildGroup("lbl", [0, 0, 0]);
lblGrp.traverse((o) => {
  if (o.isMesh && o.geometry) {
    const g = o.geometry.clone();
    g.rotateX(Math.PI / 2);
    g.rotateZ(Math.PI / 2);
    g.translate(HW - 0.14, 0, 20.0);
    body.add(mats.silkWhite, g);
  }
});

// 7. Eje en D Ø5 mm giratorio en su propio nodo "eje" (pivot en [0, 0, 42.0])
const shaftCol = crearColector();
// Base cilíndrica que entra ligeramente en el rodamiento (z local: -0,5 a +2,0)
const baseCyl = cilindro(2.5, 2.5, 2.5, "z", 24);
baseCyl.translate(0, 0, 0.75);
shaftCol.add(mats.steelShaft, baseCyl);

// Sección principal en D (z local: +2,0 a +22,0 -> total z = 64,0 mm)
const rS = 2.5;
const dCut = 2.0; // Plano mecanizado a 0,5 mm del borde (4,5 mm entre cara plana y opuesta)
const dShape = new THREE.Shape();
const aStart = Math.acos(dCut / rS);
dShape.absarc(0, 0, rS, aStart, Math.PI * 2 - aStart, false);
dShape.closePath();
const dGeo = new THREE.ExtrudeGeometry(dShape, {
  depth: 19.65,
  bevelEnabled: true,
  bevelThickness: 0.35,
  bevelSize: 0.25,
  bevelSegments: 1,
});
dGeo.translate(0, 0, 2.0);
shaftCol.add(mats.steelShaft, dGeo);

// Escena
const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));
scene.add(shaftCol.buildGroup("eje", [0, 0, 42.0]));

const pines = new THREE.Group();
pines.name = "pines";
for (const [name, px] of ACTIVE_PINS) {
  const n = new THREE.Object3D();
  n.name = `pin_${name}`;
  n.position.set(px, -25.8, CON_ZC);
  pines.add(n);
}
scene.add(pines);

for (const [name, pos] of [
  ["tornillo_1", [-15.5, 15.5, 40.0]],
  ["tornillo_2", [15.5, 15.5, 40.0]],
  ["tornillo_3", [-15.5, -15.5, 40.0]],
  ["tornillo_4", [15.5, -15.5, 40.0]],
]) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...pos);
  scene.add(m);
}

await exportarGLB(scene, resolve(HERE, "modelo.glb"));
console.log("OK nema17 -> modelo.glb");
