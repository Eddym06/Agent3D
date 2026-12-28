// modelos/componentes/interruptor/modelo.mjs
// Interruptor basculante pequeño de panel SPST tipo KCD11 (15.0 x 10.5 mm, 2 pines).
// La palanca móvil va en el nodo «palanca» (pivota alrededor de Y en [0, 0, 12.2]).
// Unidades: mm, +Z arriba, origen centrado con puntas de terminales en z = 0.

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

const OUT = dirname(fileURLToPath(import.meta.url));

const mats = {
  bodyBlack: new THREE.MeshStandardMaterial({
    name: "bodyBlack",
    color: 0x171a1f,
    roughness: 0.62,
    metalness: 0.04,
  }),
  rockerMat: new THREE.MeshStandardMaterial({
    name: "rockerMat",
    color: 0x20252b,
    roughness: 0.48,
    metalness: 0.05,
  }),
  cavityDark: new THREE.MeshStandardMaterial({
    name: "cavityDark",
    color: 0x0e1115,
    roughness: 0.88,
    metalness: 0.08,
  }),
  silkWhite: new THREE.MeshStandardMaterial({
    name: "silkWhite",
    color: 0xe6e8eb,
    roughness: 0.52,
    metalness: 0.02,
  }),
  lugSilver: new THREE.MeshStandardMaterial({
    name: "lugSilver",
    color: 0xd0d4da,
    roughness: 0.22,
    metalness: 0.90,
  }),
};

const colBody = crearColector();
const colRocker = crearColector();

function addCaja(col, mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// 1. Cuerpo plástico empotrado (13.2 x 8.8 x 6.2 mm, z = 5.0..11.2)
addCaja(colBody, mats.bodyBlack, 13.2, 8.8, 6.2, 0, 0, 8.1, 0.35, 1);

// Pestañas elásticas laterales (snap-in) en -X y +X
for (const sx of [-1, 1]) {
  // Base de la lengüeta
  addCaja(colBody, mats.bodyBlack, 0.65, 6.2, 1.4, sx * 6.95, 0, 6.1, 0.12, 1);
  // Cuña inclinada hacia fuera que engancha el panel
  const tab = new THREE.BoxGeometry(1.15, 5.8, 4.4);
  tab.rotateY(sx * -0.18);
  tab.translate(sx * 7.05, 0, 8.4);
  colBody.add(mats.bodyBlack, tab);
}

// Nervio divisor inferior entre los dos terminales
addCaja(colBody, mats.bodyBlack, 0.9, 7.6, 1.2, 0, 0, 4.6, 0.12, 1);

// 2. Bisel superior hueco (15.0 x 10.5 x 1.8 mm, z = 11.2..13.0)
const bezelShape = rectRedondeado(15.0, 10.5, 0.9);
const bezelHole = new THREE.Path();
const hw = 5.85, hh = 3.6;
bezelHole.moveTo(-hw, -hh);
bezelHole.lineTo(hw, -hh);
bezelHole.lineTo(hw, hh);
bezelHole.lineTo(-hw, hh);
bezelHole.closePath();
bezelShape.holes.push(bezelHole);

const bezelGeo = new THREE.ExtrudeGeometry(bezelShape, {
  depth: 1.8,
  bevelEnabled: true,
  bevelThickness: 0.18,
  bevelSize: 0.15,
  bevelSegments: 2,
  curveSegments: 10,
});
bezelGeo.translate(0, 0, 11.2);
colBody.add(mats.bodyBlack, bezelGeo);

// Fondo oscuro dentro de la cavidad del bisel (bien por debajo de la palanca para evitar choques)
addCaja(colBody, mats.cavityDark, 11.4, 7.0, 0.4, 0, 0, 11.3);

// 3. Dos terminales planos plateados con agujero para soldar (z = 0.0..5.2 mm)
for (const px of [-3.6, 3.6]) {
  // Forma 2D del terminal en (X, Z) con agujero ovalado en el medio
  const lug = new THREE.Shape();
  lug.moveTo(-1.35, 0.65);
  lug.lineTo(-0.75, 0.0);
  lug.lineTo(0.0, 0.0);
  lug.lineTo(0.75, 0.0);
  lug.lineTo(1.35, 0.65);
  lug.lineTo(1.35, 5.2);
  lug.lineTo(-1.35, 5.2);
  lug.closePath();

  const hole = new THREE.Path();
  hole.absarc(0, 2.2, 0.58, 0, Math.PI * 2, true);
  lug.holes.push(hole);

  const lGeo = new THREE.ExtrudeGeometry(lug, {
    depth: 0.56,
    bevelEnabled: false,
    curveSegments: 10,
  });
  lGeo.rotateX(Math.PI / 2);
  lGeo.translate(px, 0.28, 0.0);
  colBody.add(mats.lugSilver, lGeo);
}

// 4. Palanca basculante móvil en coordenadas locales de su pivote [0, 0, 12.2]
// Holgura holgada respecto al hueco interior (11.7 x 7.2 mm) para girar +-12° sin tocar.
const rShape = new THREE.Shape();
// Perfil lateral en (X, Z_local): ligeramente abombado hacia los extremos (forma de balancín)
rShape.moveTo(-4.8, 0.65);
rShape.lineTo(4.8, 0.65);
rShape.lineTo(5.05, 3.45);
rShape.quadraticCurveTo(0, 1.95, -5.05, 3.45);
rShape.closePath();

const rGeo = new THREE.ExtrudeGeometry(rShape, {
  depth: 5.8,
  bevelEnabled: true,
  bevelThickness: 0.22,
  bevelSize: 0.16,
  bevelSegments: 2,
  curveSegments: 24,
});
rGeo.rotateX(Math.PI / 2);
rGeo.translate(0, 2.9, 0);
colRocker.add(mats.rockerMat, rGeo);

// Marcas I y O blancas siguiendo la curva cóncava superior de la palanca
// En la curva cuadrática P0=(-5.05,3.45), P1=(0,1.95), P2=(5.05,3.45) + bevelSize 0.22:
const qZ = (x) => {
  const t = (x + 5.05) / 10.1;
  return (1 - t) * (1 - t) * 3.45 + 2 * (1 - t) * t * 1.95 + t * t * 3.45 + 0.21;
};
const markSlope = (x) => {
  const dz = (qZ(x + 0.1) - qZ(x - 0.1)) / 0.2;
  return Math.atan(dz);
};

// Trazo 'I' en x = -3.15
const iBar = new THREE.BoxGeometry(0.36, 2.2, 0.08);
iBar.rotateY(-markSlope(-3.15));
iBar.translate(-3.15, 0, qZ(-3.15));
colRocker.add(mats.silkWhite, iBar);

// Aro 'O' en x = +3.15
const oShape = new THREE.Shape();
oShape.absarc(0, 0, 1.05, 0, Math.PI * 2, false);
const oHole = new THREE.Path();
oHole.absarc(0, 0, 0.68, 0, Math.PI * 2, true);
oShape.holes.push(oHole);
const oGeo = new THREE.ExtrudeGeometry(oShape, { depth: 0.08, bevelEnabled: false, curveSegments: 20 });
oGeo.translate(0, 0, -0.04);
oGeo.rotateY(-markSlope(3.15));
oGeo.translate(3.15, 0, qZ(3.15));
colRocker.add(mats.silkWhite, oGeo);

// Escena y nodos
const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));

const palanca = colRocker.buildGroup("palanca");
palanca.position.set(0, 0, 12.2);
scene.add(palanca);

function addEmpty(name, x, y, z) {
  const n = new THREE.Object3D();
  n.name = name;
  n.position.set(x, y, z);
  scene.add(n);
}

addEmpty("pin_1", -3.6, 0, 0.0);
addEmpty("pin_2", 3.6, 0, 0.0);

const bytes = await exportarGLB(scene, join(OUT, "modelo.glb"));
console.log(`interruptor: ${(bytes / 1024).toFixed(1)} kB`);
