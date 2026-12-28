// modelos/componentes/receptor-ir/modelo.mjs
// Módulo receptor de infrarrojos 38 kHz VS1838B (formato KY-022, 15.5 x 18.5 x 1.6 mm).
// Sin marcas comerciales. 11 materiales exactos = 11 mallas.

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
  addCapacitorSMD,
  addLedSMD,
  cajaRedondeada,
  cilindro,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const W = 15.5;
const H = 18.5;
const T = 1.6;
const PITCH = 2.54;

const base = crearMaterialesElectronica({
  pcbColor: 0x1b2026, // máscara negra mate clásica del KY-022
  traceColor: 0x2d3540,
});

const mats = {
  pcbMask: base.pcbMask,
  pcbTrace: base.pcbTrace,
  pcbEdge: base.pcbEdge,
  silkWhite: base.silkWhite,
  aluminumCap: base.aluminumCap,
  solderSilver: base.solderSilver,
  icBlack: base.icBlack,
  darkPlastic: base.darkPlastic,
  cavityDark: base.cavityDark,
  smdCapTan: base.smdCapTan,
  irDome: new THREE.MeshStandardMaterial({
    name: "irDome",
    color: 0x160f1c, // filtro IR oscuro con leve matiz violáceo satinado
    roughness: 0.14,
    metalness: 0.08,
  }),
  led_rx: new THREE.MeshStandardMaterial({
    name: "led_rx",
    color: 0xef4444,
    emissive: 0x2a0808,
    roughness: 0.25,
    metalness: 0.05,
  }),
};

const col = crearColector();

// ============================================================================
// 1. Placa PCB con 2 agujeros de montaje Ø 2.2 mm
// ============================================================================
const holes = [
  { x: -5.2, y: -2.0, r: 1.1 },
  { x: 5.2, y: -2.0, r: 1.1 },
];

addPlacaPCB(col, mats, {
  width: W,
  height: H,
  thick: T,
  zBack: 0,
  cornerR: 1.0,
  holes,
  padRingR: 1.9,
  holeSegs: 20,
});

// ============================================================================
// 2. Cápsula receptora IR VS1838B con jaula metálica y domo frontal (+Y)
//    Vista frontal desde el domo con patas abajo:
//      Patas: OUT (+2.54), GND (0), VCC (-2.54) o según la serigrafía del PCB.
//      En el KY-022 estándar se rutean a la tira: - (GND), + (VCC), S (OUT).
// ============================================================================
{
  const cx = 0;
  const cy = 5.4;
  const bodyW = 6.4;
  const bodyD = 5.6;
  const bodyH = 7.4;

  // Bloque epoxi interior oscuro
  const core = cajaRedondeada(bodyW - 0.5, bodyD - 0.4, bodyH - 0.3, 0.22, 1);
  core.translate(cx, cy, T + bodyH / 2 + 0.05);
  col.add(mats.irDome, core);

  // Domo semiesférico del fotodiodo IR apuntando hacia +Y (sobresaliendo nítidamente)
  const dome = new THREE.SphereGeometry(2.45, 24, 16, 0, Math.PI * 2, 0, Math.PI * 0.56);
  dome.rotateX(Math.PI / 2);
  dome.translate(cx, cy + bodyD / 2 - 0.15, T + bodyH * 0.52);
  col.add(mats.irDome, dome);

  // Jaula metálica de blindaje EMI (estampada, con ventanas laterales y marco frontal)
  const wallT = 0.28;
  // Tapa superior metálica con escalón estampado
  const topCap = new THREE.BoxGeometry(bodyW, bodyD, wallT);
  topCap.translate(cx, cy, T + bodyH - wallT / 2 + 0.1);
  col.add(mats.aluminumCap, topCap);
  const topRib = new THREE.BoxGeometry(bodyW * 0.55, bodyD * 0.55, 0.12);
  topRib.translate(cx, cy - 0.2, T + bodyH + 0.14);
  col.add(mats.cavityDark, topRib);
  // Tapa trasera (-Y)
  const backCap = new THREE.BoxGeometry(bodyW, wallT, bodyH);
  backCap.translate(cx, cy - bodyD / 2 + wallT / 2, T + bodyH / 2 + 0.05);
  col.add(mats.aluminumCap, backCap);
  // Laterales metálicos con ventana oscura donde asoma el epoxi
  for (const s of [-1, 1]) {
    const side = new THREE.BoxGeometry(wallT, bodyD, bodyH);
    side.translate(cx + s * (bodyW / 2 - wallT / 2), cy, T + bodyH / 2 + 0.05);
    col.add(mats.aluminumCap, side);
    // Recorte/ranura lateral característica de la jaula estampada
    const notch = new THREE.BoxGeometry(0.14, 1.8, 3.8);
    notch.translate(cx + s * (bodyW / 2 + 0.02), cy + 0.2, T + bodyH * 0.48);
    col.add(mats.irDome, notch);
    // Marco frontal estrecho alrededor del domo
    const lip = new THREE.BoxGeometry(0.65, wallT, bodyH);
    lip.translate(cx + s * (bodyW / 2 - 0.32), cy + bodyD / 2 - wallT / 2, T + bodyH / 2 + 0.05);
    col.add(mats.aluminumCap, lip);
    const tab = new THREE.BoxGeometry(bodyW, wallT, 1.0);
    tab.translate(cx, cy + bodyD / 2 - wallT / 2, T + (s > 0 ? bodyH - 0.45 : 0.65));
    col.add(mats.aluminumCap, tab);
  }
  // Diagonal superior clásica de la jaula VS1838B (tiras de chapa sobre la ventana oscura)
  for (const s of [-1, 1]) {
    const diag = new THREE.BoxGeometry(bodyW * 0.74, 0.28, 0.08);
    diag.rotateZ(s * Math.PI / 4);
    diag.translate(cx, cy - 0.2, T + bodyH + 0.21);
    col.add(mats.aluminumCap, diag);
  }
  // Base trasera metálica de agarre a la jaula
  const flange = new THREE.BoxGeometry(bodyW + 0.2, 0.3, 1.2);
  flange.translate(cx, cy - bodyD / 2 + 0.1, T + 0.7);
  col.add(mats.aluminumCap, flange);

  // Tres patillas pasantes del VS1838B (soldadas en Y = 2.0)
  for (const dx of [-2.54, 0, 2.54]) {
    // Tramo vertical bajando a la placa
    const legV = new THREE.BoxGeometry(0.55, 0.45, 3.2);
    legV.translate(dx, 2.0, 0.2);
    col.add(mats.solderSilver, legV);
    // Codo corto hacia la cápsula
    const legH = new THREE.BoxGeometry(0.55, 1.0, 0.45);
    legH.translate(dx, 2.4, T + 0.3);
    col.add(mats.solderSilver, legH);
    // Soldadura en cara inferior
    addPadPlano(col, mats.solderSilver, { x: dx, y: 2.0, z: 0, w: 1.5, h: 1.5, face: "bot" });
    addSoldadura(col, mats.solderSilver, { x: dx, y: 2.0, z: 0, rBase: 0.75, rTop: 0.3, h: 1.05, face: "bot", segs: 10 });
  }
}

// ============================================================================
// 3. Tira de 3 pines acodada hacia -Y (- / + / S => GND, VCC, S)
// ============================================================================
{
  const yPad = -6.8;
  const yTip = -13.2;
  const zBend = 4.14;
  const pinW = 0.64;

  // Bloque plástico negro 3x1 apoyado sobre la PCB
  const block = cajaRedondeada(3 * PITCH + 0.2, 2.5, 2.5, 0.14, 1);
  block.translate(0, yPad + 0.4, zBend);
  col.add(mats.darkPlastic, block);

  for (const px of [-PITCH, 0, PITCH]) {
    addPadPlano(col, mats.solderSilver, { x: px, y: yPad, z: 0, w: 1.75, h: 1.75, face: "bot" });
    addPadPlano(col, mats.solderSilver, { x: px, y: yPad, z: T, w: 1.65, h: 1.65, face: "top" });
    addSoldadura(col, mats.solderSilver, { x: px, y: yPad, z: 0, rBase: 0.85, rTop: 0.34, h: 1.15, face: "bot", segs: 10 });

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

    // Punta biselada piramidal maciza alineada con la sección cuadrada de 0.64 mm
    const tip = new THREE.CylinderGeometry(0.14, pinW * 0.707, 0.42, 4);
    tip.rotateY(Math.PI / 4);
    tip.rotateX(-Math.PI / 2);
    tip.translate(px, yTip + 0.21, zBend);
    col.add(mats.solderSilver, tip);
  }
}

// ============================================================================
// 4. LED indicador de recepción (led_rx), resistencia limitadora y condensador
// ============================================================================
addLedSMD(col, mats, {
  x: 4.8,
  y: 1.8,
  z: T,
  face: "top",
  rotZ: Math.PI / 2,
  matLens: mats.led_rx,
  matBody: mats.silkWhite,
});
addResistorSMD(col, mats, { x: 4.8, y: 4.6, z: T, face: "top", rotZ: Math.PI / 2 });
addCapacitorSMD(col, mats, { x: -4.8, y: 3.4, z: T, face: "top", rotZ: Math.PI / 2 });

// ============================================================================
// 5. Pistas de cobre y vías (cara superior e inferior)
// ============================================================================
addPista(col, mats.pcbTrace, [[-2.54, -6.8], [-2.54, 2.0]], { z: 0, width: 0.4, face: "bot" });
addPista(col, mats.pcbTrace, [[0.0, -6.8], [0.0, 2.0]], { z: 0, width: 0.4, face: "bot" });
addPista(col, mats.pcbTrace, [[2.54, -6.8], [2.54, 2.0]], { z: 0, width: 0.4, face: "bot" });
addPista(col, mats.pcbTrace, [[2.54, 2.0], [4.8, 2.0]], { z: T, width: 0.28, face: "top" });
addPista(col, mats.pcbTrace, [[-2.54, 2.0], [-4.8, 2.0], [-4.8, 3.4]], { z: T, width: 0.28, face: "top" });

addVia(col, mats, { x: -5.4, y: 6.2, zBack: 0, zFront: T, rOuter: 0.42, rHole: 0.2 });
addVia(col, mats, { x: 5.4, y: 6.2, zBack: 0, zFront: T, rOuter: 0.42, rHole: 0.2 });

// ============================================================================
// 6. Serigrafía clara (sin marcas comerciales)
// ============================================================================
addSerigrafia(col, mats.silkWhite, "-", { x: -2.54, y: -4.4, z: T, height: 1.25, stroke: 0.14, face: "top", align: "center" });
addSerigrafia(col, mats.silkWhite, "+", { x: 0.0, y: -4.4, z: T, height: 1.25, stroke: 0.14, face: "top", align: "center" });
addSerigrafia(col, mats.silkWhite, "S", { x: 2.54, y: -4.4, z: T, height: 1.25, stroke: 0.14, face: "top", align: "center" });

addSerigrafia(col, mats.silkWhite, "R1", { x: 6.35, y: 4.8, z: T, height: 0.72, stroke: 0.09, face: "top", align: "center" });
addSerigrafia(col, mats.silkWhite, "C1", { x: -6.35, y: 3.4, z: T, height: 0.72, stroke: 0.09, face: "top", align: "center" });

// Dorso
addSerigrafia(col, mats.silkWhite, "VS1838B", { x: 0, y: 6.4, z: 0, height: 1.35, stroke: 0.15, face: "bot", align: "center" });
addSerigrafia(col, mats.silkWhite, "38KHZ IR", { x: 0, y: 4.4, z: 0, height: 1.0, stroke: 0.12, face: "bot", align: "center" });
addSerigrafia(col, mats.silkWhite, "2.7-5.5V", { x: 0, y: -1.1, z: 0, height: 0.72, stroke: 0.09, face: "bot", align: "center" });
addSerigrafia(col, mats.silkWhite, "G", { x: -2.54, y: -4.4, z: 0, height: 1.0, stroke: 0.12, face: "bot", align: "center" });
addSerigrafia(col, mats.silkWhite, "V", { x: 0.0, y: -4.4, z: 0, height: 1.0, stroke: 0.12, face: "bot", align: "center" });
addSerigrafia(col, mats.silkWhite, "S", { x: 2.54, y: -4.4, z: 0, height: 1.0, stroke: 0.12, face: "bot", align: "center" });

// ============================================================================
// 7. Escena, nodos pin_*, marcas tornillo_* y exportación GLB
// ============================================================================
const scene = new THREE.Scene();
scene.name = "receptor-ir";

scene.add(col.buildGroup("body"));

function addEmpty(name, x, y, z) {
  const obj = new THREE.Object3D();
  obj.name = name;
  obj.position.set(x, y, z);
  scene.add(obj);
}

addEmpty("pin_GND", -2.54, -13.2, 4.14);
addEmpty("pin_VCC", 0.0, -13.2, 4.14);
addEmpty("pin_S", 2.54, -13.2, 4.14);

holes.forEach((h, idx) => addEmpty(`tornillo_${idx + 1}`, h.x, h.y, T));

await exportarGLB(scene, join(dir, "modelo.glb"));
