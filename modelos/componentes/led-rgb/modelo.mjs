// modelos/componentes/led-rgb/modelo.mjs
// Módulo LED RGB de 5 mm de cátodo común KY-016 / HW-479 (15.0 x 19.0 x 1.6 mm).
// Sin marcas comerciales. 12 materiales exactos = 12 mallas.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPlacaPCB,
  addPista,
  addVia,
  addPadPlano,
  addSerigrafia,
  addSoldadura,
  addResistorSMD,
  cajaRedondeada,
  revolucionZ,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const W = 15.0;
const H = 19.0;
const T = 1.6;
const PITCH = 2.54;

const base = crearMaterialesElectronica({
  pcbColor: 0x1b2026, // máscara negra mate clásica del KY-016
  traceColor: 0x2d3540,
});

const mats = {
  pcbMask: base.pcbMask,
  pcbTrace: base.pcbTrace,
  pcbEdge: base.pcbEdge,
  silkWhite: base.silkWhite,
  solderSilver: base.solderSilver,
  icBlack: base.icBlack,
  darkPlastic: base.darkPlastic,
  cavityDark: base.cavityDark,
  led_r: new THREE.MeshStandardMaterial({
    name: "led_r",
    color: 0xef4444,
    emissive: 0x300808,
    roughness: 0.25,
    metalness: 0.05,
  }),
  led_g: new THREE.MeshStandardMaterial({
    name: "led_g",
    color: 0x22c55e,
    emissive: 0x062812,
    roughness: 0.25,
    metalness: 0.05,
  }),
  led_b: new THREE.MeshStandardMaterial({
    name: "led_b",
    color: 0x3b82f6,
    emissive: 0x0a1c38,
    roughness: 0.25,
    metalness: 0.05,
  }),
  ledDome: new THREE.MeshStandardMaterial({
    name: "ledDome",
    color: 0xedf2f7,
    roughness: 0.16,
    metalness: 0.02,
    transparent: true,
    opacity: 0.44,
    depthWrite: false,
  }),
};

const col = crearColector();

// ============================================================================
// 1. Placa PCB con 2 agujeros de montaje Ø 2.2 mm
// ============================================================================
const holes = [
  { x: -5.0, y: -2.2, r: 1.1 },
  { x: 5.0, y: -2.2, r: 1.1 },
];

addPlacaPCB(col, mats, {
  width: W,
  height: H,
  thick: T,
  zBack: 0,
  cornerR: 1.0,
  holes,
  padRingR: 1.85,
  holeSegs: 20,
});

// ============================================================================
// 2. LED RGB de 5 mm (cátodo común, 4 patas) con domo translúcido y chips R/G/B
// ============================================================================
{
  const cx = 0;
  const cy = 3.8;
  const zBase = T + 1.6; // separación sobre la PCB igual a un montaje real

  // 4 patillas metálicas pasantes desde el LED hacia la PCB
  const leadXs = [-1.905, -0.635, 0.635, 1.905];
  for (let i = 0; i < 4; i++) {
    const lx = leadXs[i];
    const leg = new THREE.BoxGeometry(0.46, 0.46, zBase + 3.0);
    leg.translate(lx, cy, (zBase + 1.0 - 2.4) / 2);
    col.add(mats.solderSilver, leg);

    // Poste interior reflector dentro del domo (el cátodo común lleva cazoleta más ancha)
    const postH = 2.95;
    const postW = i === 0 ? 0.62 : 0.42;
    const post = new THREE.BoxGeometry(postW, 0.42, postH);
    post.translate(lx * 0.65, cy, zBase + postH / 2);
    col.add(mats.solderSilver, post);

    addPadPlano(col, mats.solderSilver, { x: lx, y: cy, z: 0, w: 1.1, h: 1.4, face: "bot" });
    addSoldadura(col, mats.solderSilver, { x: lx, y: cy, z: 0, rBase: 0.56, rTop: 0.25, h: 0.95, face: "bot", segs: 8 });
  }

  // Barra plana común del cátodo + tres emisores internos R, G, B apoyados sobre sus postes
  const dieSpecs = [
    [leadXs[1] * 0.65, 0.0, mats.led_r],
    [leadXs[2] * 0.65, 0.0, mats.led_g],
    [leadXs[3] * 0.65, 0.0, mats.led_b],
  ];
  for (const [dx, dy, mat] of dieSpecs) {
    const die = new THREE.BoxGeometry(0.56, 0.56, 0.36);
    die.translate(cx + dx, cy + dy, zBase + 3.12);
    col.add(mat, die);
  }

  // Domo T-1 3/4 de 5 mm translúcido con reborde inferior
  const prof = [];
  prof.push([0.02, zBase]);
  prof.push([2.9, zBase]);
  prof.push([2.9, zBase + 0.95]);
  prof.push([2.5, zBase + 1.05]);
  prof.push([2.5, zBase + 5.6]);
  for (let i = 1; i <= 10; i++) {
    const a = (i / 10) * (Math.PI / 2);
    prof.push([Math.max(0.02, 2.5 * Math.cos(a)), zBase + 5.6 + 2.5 * Math.sin(a)]);
  }
  const dome = revolucionZ(prof, 32);
  dome.translate(cx, cy, 0);
  col.add(mats.ledDome, dome);
}

// ============================================================================
// 3. 3 Resistencias SMD limitadoras (R1, R2, R3) — 150 Ω típicas (marca 151)
// ============================================================================
for (const [rx, label] of [[-2.1, "R1"], [0.0, "R2"], [2.1, "R3"]]) {
  addResistorSMD(col, mats, { x: rx, y: -0.6, z: T, face: "top", rotZ: Math.PI / 2, pkg: "0805" });
  addSerigrafia(col, mats.silkWhite, label, { x: rx, y: -2.35, z: T, height: 0.56, stroke: 0.08, face: "top", align: "center" });
}

// ============================================================================
// 4. Tira acodada de 4 pines hacia -Y (-, R, G, B)
// ============================================================================
{
  const yPad = -6.8;
  const yTip = -13.2;
  const zBend = 4.14;
  const pinW = 0.64;
  const pinXs = [-3.81, -1.27, 1.27, 3.81];

  const block = cajaRedondeada(4 * PITCH + 0.2, 2.5, 2.5, 0.14, 1);
  block.translate(0, yPad + 0.4, zBend);
  col.add(mats.darkPlastic, block);

  for (const px of pinXs) {
    addPadPlano(col, mats.solderSilver, { x: px, y: yPad, z: 0, w: 1.75, h: 1.75, face: "bot" });
    addPadPlano(col, mats.solderSilver, { x: px, y: yPad, z: T, w: 1.65, h: 1.65, face: "top" });
    addSoldadura(col, mats.solderSilver, { x: px, y: yPad, z: 0, rBase: 0.84, rTop: 0.34, h: 1.15, face: "bot", segs: 10 });

    const vLen = zBend + 2.6;
    const vPin = new THREE.BoxGeometry(pinW, pinW, vLen);
    vPin.translate(px, yPad, -2.6 + vLen / 2);
    col.add(mats.solderSilver, vPin);

    const elbow = new THREE.BoxGeometry(pinW, pinW, pinW);
    elbow.translate(px, yPad, zBend);
    col.add(mats.solderSilver, elbow);

    const hLen = Math.abs(yTip - yPad) - 0.4;
    const hPin = new THREE.BoxGeometry(pinW, hLen, pinW);
    hPin.translate(px, yPad - hLen / 2, zBend);
    col.add(mats.solderSilver, hPin);

    const tip = new THREE.CylinderGeometry(0.14, pinW * 0.707, 0.42, 4);
    tip.rotateY(Math.PI / 4);
    tip.rotateX(-Math.PI / 2);
    tip.translate(px, yTip + 0.21, zBend);
    col.add(mats.solderSilver, tip);
  }
}

// ============================================================================
// 5. Pistas de cobre y vías
// ============================================================================
addPista(col, mats.pcbTrace, [[-3.81, -6.8], [-3.81, 0.8], [-1.905, 3.8]], { z: 0, width: 0.42, face: "bot" });
addPista(col, mats.pcbTrace, [[-1.27, -6.8], [-2.1, -1.6]], { z: T, width: 0.28, face: "top" });
addPista(col, mats.pcbTrace, [[1.27, -6.8], [0.0, -1.6]], { z: T, width: 0.28, face: "top" });
addPista(col, mats.pcbTrace, [[3.81, -6.8], [2.1, -1.6]], { z: T, width: 0.28, face: "top" });
addPista(col, mats.pcbTrace, [[-1.27, -6.8], [-0.635, 3.8]], { z: 0, width: 0.3, face: "bot" });
addPista(col, mats.pcbTrace, [[1.27, -6.8], [0.635, 3.8]], { z: 0, width: 0.3, face: "bot" });
addPista(col, mats.pcbTrace, [[3.81, -6.8], [1.905, 3.8]], { z: 0, width: 0.3, face: "bot" });

addVia(col, mats, { x: -5.8, y: 3.8, zBack: 0, zFront: T, rOuter: 0.4, rHole: 0.18 });
addVia(col, mats, { x: 5.8, y: 3.8, zBack: 0, zFront: T, rOuter: 0.4, rHole: 0.18 });

// ============================================================================
// 6. Serigrafía clara (sin marcas comerciales)
// ============================================================================
for (const [label, px] of [["-", -3.81], ["R", -1.27], ["G", 1.27], ["B", 3.81]]) {
  addSerigrafia(col, mats.silkWhite, label, { x: px, y: -4.4, z: T, height: 1.15, stroke: 0.13, face: "top", align: "center" });
  addSerigrafia(col, mats.silkWhite, label, { x: px, y: -4.4, z: 0, height: 1.0, stroke: 0.12, face: "bot", align: "center" });
}

addSerigrafia(col, mats.silkWhite, "RGB LED", { x: 0, y: 7.4, z: T, height: 1.0, stroke: 0.12, face: "top", align: "center" });

// Dorso
addSerigrafia(col, mats.silkWhite, "RGB 5MM CC", { x: 0, y: 6.8, z: 0, height: 1.15, stroke: 0.13, face: "bot", align: "center" });
addSerigrafia(col, mats.silkWhite, "3X 150 OHM", { x: 0, y: -0.9, z: 0, height: 0.8, stroke: 0.1, face: "bot", align: "center" });
addSerigrafia(col, mats.silkWhite, "COM - GND", { x: 0, y: -2.5, z: 0, height: 0.72, stroke: 0.09, face: "bot", align: "center" });

// ============================================================================
// 7. Escena, nodos pin_*, marcas tornillo_* y exportación GLB
// ============================================================================
const scene = new THREE.Scene();
scene.name = "led-rgb";

scene.add(col.buildGroup("body"));

function addEmpty(name, x, y, z) {
  const obj = new THREE.Object3D();
  obj.name = name;
  obj.position.set(x, y, z);
  scene.add(obj);
}

addEmpty("pin_GND", -3.81, -13.2, 4.14);
addEmpty("pin_R", -1.27, -13.2, 4.14);
addEmpty("pin_G", 1.27, -13.2, 4.14);
addEmpty("pin_B", 3.81, -13.2, 4.14);

holes.forEach((h, idx) => addEmpty(`tornillo_${idx + 1}`, h.x, h.y, T));

await exportarGLB(scene, join(dir, "modelo.glb"));
