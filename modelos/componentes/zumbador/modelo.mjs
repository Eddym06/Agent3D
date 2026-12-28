// Módulo de zumbador pasivo de 12 mm (tipo KY-006) con PCB negra y tira de 3 pines.
// Uso: node modelos/componentes/zumbador/modelo.mjs

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPlacaPCB,
  addPista,
  addSerigrafia,
  addSoldadura,
  addTiraPinesRecta,
  revolucionZ,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const outDir = dirname(fileURLToPath(import.meta.url));
const outPath = join(outDir, "modelo.glb");

// Paleta PCB negra mate clásica + latón para el disco piezoeléctrico interior (9 mallas <= 12)
const base = crearMaterialesElectronica({
  pcbColor: 0x1b1e23,
  traceColor: 0x2c323b,
});
const mats = {
  pcbMask: base.pcbMask,
  pcbTrace: base.pcbTrace,
  pcbEdge: base.pcbEdge,
  silkWhite: base.silkWhite,
  solderSilver: base.solderSilver,
  icBlack: base.icBlack,
  darkPlastic: base.darkPlastic,
  buzzerShell: new THREE.MeshStandardMaterial({
    name: "buzzerShell",
    color: 0x14171b, // Cápsula plástica negra satinada
    roughness: 0.34,
    metalness: 0.05,
  }),
  piezoBrass: new THREE.MeshStandardMaterial({
    name: "piezoBrass",
    color: 0xd0a84a, // Disco piezoeléctrico de latón brillante tras el orificio
    roughness: 0.24,
    metalness: 0.88,
  }),
};

const W = 15.0;
const H = 18.5;
const T = 1.6;
const zTop = T;
const col = crearColector();

// 1. Placa PCB negra 15.0 x 18.5 x 1.6 mm con 2 taladros de montaje Ø2.2 mm
const holes = [
  { x: -5.4, y: -6.9, r: 1.1 },
  { x: 5.4, y: -6.9, r: 1.1 },
];
addPlacaPCB(col, mats, {
  width: W,
  height: H,
  thick: T,
  zBack: 0,
  cornerR: 1.2,
  holes,
});

// 2. Cápsula cilíndrica del zumbador pasivo (Ø12.0 mm, alto 8.5 mm) centrada en (0, 2.5)
const bx = 0.0;
const by = 2.5;
const br = 6.0;
const bh = 8.5;

// Perfil hueco superior con junta inferior, labio nítido y cavidad acústica real Ø2.8 mm
const buzzerProfile = [
  [0.01, zTop],
  [br, zTop],
  [br, zTop + 0.35],
  [br - 0.16, zTop + 0.42],
  [br - 0.16, zTop + 0.6],
  [br, zTop + 0.68],
  [br, zTop + bh - 0.18],
  [br - 0.16, zTop + bh],
  [br - 0.9, zTop + bh],
  [br - 1.05, zTop + bh - 0.15],
  [1.65, zTop + bh - 0.15],
  [1.4, zTop + bh - 0.38],
  [1.4, zTop + bh - 2.1],
  [0.01, zTop + bh - 2.1],
];
const buzzerGeo = revolucionZ(buzzerProfile, 44);
buzzerGeo.translate(bx, by, 0);
col.add(mats.buzzerShell, buzzerGeo);

// Disco piezoeléctrico de latón visible en el fondo del orificio acústico
const piezoDisk = cilindro(1.36, 1.36, 0.16, "z", 24);
piezoDisk.translate(bx, by, zTop + bh - 2.0);
col.add(mats.piezoBrass, piezoDisk);

// Aro concéntrico sutil en la cara superior del zumbador
const topRing = new THREE.TorusGeometry(4.2, 0.08, 6, 36);
topRing.translate(bx, by, zTop + bh - 0.21);
col.add(mats.icBlack, topRing);

// Marca de polaridad "+" en la cara superior del zumbador
addSerigrafia(col, mats.silkWhite, "+", {
  x: bx + 3.2,
  y: by - 1.4,
  z: zTop + bh - 0.14,
  height: 1.5,
  align: "center",
});

// Marco circular serigrafiado bajo el zumbador
const baseRing = new THREE.RingGeometry(br + 0.15, br + 0.32, 40);
baseRing.translate(bx, by, zTop + 0.036);
col.add(mats.silkWhite, baseRing);

// 2 patas pasantes del zumbador (paso 7.6 mm) con soldaduras en la cara inferior
for (const side of [-1, 1]) {
  const px = bx + side * 3.8;
  const padBot = new THREE.RingGeometry(0.45, 1.18, 16);
  padBot.rotateX(Math.PI);
  padBot.translate(px, by, -0.02);
  col.add(mats.solderSilver, padBot);
  addSoldadura(col, mats.solderSilver, {
    x: px,
    y: by,
    z: 0,
    face: "bot",
    rBase: 1.05,
    height: 1.15,
  });
  // Símbolo +/- en el dorso
  addSerigrafia(col, mats.silkWhite, side > 0 ? "+" : "-", {
    x: px,
    y: by + 2.0,
    z: 0,
    height: 1.4,
    align: "center",
    face: "bot",
  });
}

// 3. Tira de 3 pines macho (GND/-, NC, S) en -Y, separada de la cápsula
addTiraPinesRecta(col, mats, {
  count: 3,
  pitch: 2.54,
  x: 0.0,
  y: -6.9,
  zBoardBack: 0,
  zBoardFront: zTop,
  pinLen: 8.5,
  side: "top",
});

// Serigrafía de pines (-, NC, S) bien visible en cara superior e inferior
for (const [label, px] of [
  ["-", -2.54],
  ["NC", 0.0],
  ["S", 2.54],
]) {
  addSerigrafia(col, mats.silkWhite, label, {
    x: px,
    y: -4.65,
    z: zTop,
    height: 0.9,
    align: "center",
  });
  addSerigrafia(col, mats.silkWhite, label, {
    x: px,
    y: -4.65,
    z: 0,
    height: 0.9,
    align: "center",
    face: "bot",
  });
}

// 4. Pistas de cobre (cara inferior)
addPista(col, mats.pcbTrace, [[-2.54, -6.9], [-3.8, -2.0], [-3.8, by]], {
  z: 0,
  width: 0.55,
  face: "bot",
});
addPista(col, mats.pcbTrace, [[2.54, -6.9], [3.8, -2.0], [3.8, by]], {
  z: 0,
  width: 0.55,
  face: "bot",
});

// Rótulo funcional en el dorso
addSerigrafia(col, mats.silkWhite, "PASSIVE", {
  x: 0,
  y: 6.4,
  z: 0,
  height: 1.35,
  align: "center",
  face: "bot",
});

// Exportar GLB
const root = new THREE.Group();
root.name = "zumbador";
root.add(col.buildGroup("body", [0, 0, 0]));

for (const [name, px, py, pz] of [
  ["GND", -2.54, -6.9, 10.1],
  ["NC", 0.0, -6.9, 10.1],
  ["S", 2.54, -6.9, 10.1],
]) {
  const n = new THREE.Object3D();
  n.name = "pin_" + name;
  n.position.set(px, py, pz);
  root.add(n);
}

for (let i = 0; i < holes.length; i++) {
  const m = new THREE.Object3D();
  m.name = `tornillo_${i + 1}`;
  m.position.set(holes[i].x, holes[i].y, zTop);
  root.add(m);
}

await exportarGLB(root, outPath);
console.log("Exportado:", outPath);
