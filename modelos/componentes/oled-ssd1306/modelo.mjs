// Pantalla OLED I2C de 0,96" (128x64, SSD1306) con área activa de material "pantalla".
// Uso: node modelos/componentes/oled-ssd1306/modelo.mjs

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
  addTiraPinesRecta,
  addResistorSMD,
  addCapacitorSMD,
  cajaRedondeada,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const outDir = dirname(fileURLToPath(import.meta.url));
const outPath = join(outDir, "modelo.glb");

// Paleta PCB azul + vidrio negro brillante + FPC ámbar + material "pantalla" (11 mallas <= 12)
const base = crearMaterialesElectronica({
  pcbColor: 0x114980,
  traceColor: 0x1e6ab0,
});
const mats = {
  pcbMask: base.pcbMask,
  pcbTrace: base.pcbTrace,
  pcbEdge: base.pcbEdge,
  silkWhite: base.silkWhite,
  solderSilver: base.solderSilver,
  icBlack: base.icBlack,
  darkPlastic: base.darkPlastic,
  smdCapTan: base.smdCapTan,
  glassBezel: new THREE.MeshStandardMaterial({
    name: "glassBezel",
    color: 0x0e1116, // Cristal oscuro del módulo OLED
    roughness: 0.12,
    metalness: 0.14,
  }),
  fpcAmber: new THREE.MeshStandardMaterial({
    name: "fpcAmber",
    color: 0xc27b22, // Cinta flex Kapton ámbar
    roughness: 0.42,
    metalness: 0.12,
  }),
  pantalla: new THREE.MeshStandardMaterial({
    name: "pantalla",
    color: 0x102d47, // Área activa azul-cian (apagada: vidrio profundo; encendida: cian OLED)
    emissive: 0x04101c,
    emissiveIntensity: 0.7,
    roughness: 0.08,
    metalness: 0.14,
  }),
};

const W = 27.3;
const H = 27.8;
const T = 1.6;
const zTop = T;
const col = crearColector();

// 1. Placa PCB azul 27.3 x 27.8 x 1.6 mm con 4 taladros de esquina Ø2.2 mm
const holes = [
  { x: -11.65, y: -11.9, r: 1.1 },
  { x: 11.65, y: -11.9, r: 1.1 },
  { x: 11.65, y: 11.9, r: 1.1 },
  { x: -11.65, y: 11.9, r: 1.1 },
];
addPlacaPCB(col, mats, {
  width: W,
  height: H,
  thick: T,
  zBack: 0,
  cornerR: 1.4,
  holes,
});

// Helper local para vías usando darkPlastic como núcleo oscuro
function addViaLocal(x, y, rOuter = 0.34, rHole = 0.15) {
  for (const [zBase, face] of [
    [0, "bot"],
    [zTop, "top"],
  ]) {
    const dir = face === "bot" ? -1 : 1;
    const ring = new THREE.RingGeometry(rHole, rOuter, 10);
    if (face === "bot") ring.rotateX(Math.PI);
    ring.translate(x, y, zBase + dir * 0.026);
    col.add(mats.solderSilver, ring);

    const core = new THREE.CircleGeometry(rHole * 1.02, 10);
    if (face === "bot") core.rotateX(Math.PI);
    core.translate(x, y, zBase + dir * 0.024);
    col.add(mats.darkPlastic, core);
  }
}

// 2. Panel de cristal OLED en la cara superior (+Z)
const gW = 26.7;
const gH = 19.2;
const gThick = 1.45;
const gY = -1.6;

// Adhesivo fino oscuro bajo el cristal
const foam = new THREE.BoxGeometry(gW - 0.8, gH - 0.8, 0.28);
foam.translate(0, gY, zTop + 0.14);
col.add(mats.darkPlastic, foam);

// Cuerpo de cristal oscuro
const glass = cajaRedondeada(gW, gH, gThick, 0.18, 1);
glass.translate(0, gY, zTop + 0.26 + gThick / 2);
col.add(mats.glassBezel, glass);

// Área activa exacta 21.74 x 10.86 mm (material "pantalla")
const actW = 21.74;
const actH = 10.86;
const actGeo = new THREE.BoxGeometry(actW, actH, 0.06);
actGeo.translate(0, gY + 1.0, zTop + 0.26 + gThick + 0.02);
col.add(mats.pantalla, actGeo);

// Fina franja metálica COF en la zona inferior del cristal (más discreta, como la real)
const cofBar = new THREE.BoxGeometry(15.2, 0.75, 0.04);
cofBar.translate(0, gY - gH / 2 + 2.0, zTop + 0.26 + gThick + 0.015);
col.add(mats.solderSilver, cofBar);

// 3. Cinta flex Kapton ámbar (FPC) plegada suavemente en una sola pieza continua por el borde -Y
const fpcW = 12.2;
const fpcShape = new THREE.Shape();
// Perfil en plano (y, z) extruido a lo largo de X
fpcShape.moveTo(-10.8, zTop + 0.85);
fpcShape.lineTo(-13.8, zTop + 0.85);
fpcShape.absarc(-13.8, T * 0.5 + 0.1, 1.55, Math.PI / 2, (3 * Math.PI) / 2, false);
fpcShape.lineTo(-8.4, -0.14);
fpcShape.lineTo(-8.4, -0.02);
fpcShape.lineTo(-13.8, -0.02);
fpcShape.absarc(-13.8, T * 0.5 + 0.1, 1.32, (3 * Math.PI) / 2, Math.PI / 2, true);
fpcShape.lineTo(-10.8, zTop + 0.62);
fpcShape.closePath();

const fpcGeo = new THREE.ExtrudeGeometry(fpcShape, {
  depth: fpcW,
  bevelEnabled: false,
  curveSegments: 18,
});
// Girar para que shape.x -> Y, shape.y -> Z, depth -> X
fpcGeo.rotateY(Math.PI / 2);
fpcGeo.rotateX(Math.PI / 2);
fpcGeo.translate(-fpcW / 2, 0, 0);
col.add(mats.fpcAmber, fpcGeo);

// Contactos dorados/plateados al final del FPC en el dorso
for (let i = -7; i <= 7; i++) {
  const pad = new THREE.BoxGeometry(0.42, 1.0, 0.06);
  pad.translate(i * 0.72, -8.35, -0.04);
  col.add(mats.solderSilver, pad);
}

// 4. Tira de 4 pines macho (GND, VCC, SCL, SDA) apuntando hacia -Z en el borde +Y
const pinNames = ["GND", "VCC", "SCL", "SDA"];
addTiraPinesRecta(col, mats, {
  count: 4,
  pitch: 2.54,
  x: 0.0,
  y: 11.4,
  zBoardBack: 0,
  zBoardFront: zTop,
  pinLen: 8.5,
  side: "bot",
});

// Serigrafía de pines en cara superior (+Z) e inferior (-Z), con buen margen respecto al cristal
for (let i = 0; i < 4; i++) {
  const px = -3.81 + i * 2.54;
  addSerigrafia(col, mats.silkWhite, pinNames[i], {
    x: px,
    y: 9.2,
    z: zTop,
    height: 0.68,
    align: "center",
    spacing: 0.18,
  });
  addSerigrafia(col, mats.silkWhite, pinNames[i], {
    x: px,
    y: 8.95,
    z: 0,
    height: 0.68,
    align: "center",
    spacing: 0.18,
    face: "bot",
  });
}
// Pequeña marca pin 1 junto a GND en ambas caras
for (const [zf, dir] of [[zTop, 1], [0, -1]]) {
  const dot = new THREE.CircleGeometry(0.28, 12);
  if (dir < 0) dot.rotateX(Math.PI);
  dot.translate(-5.6, 11.4, zf + dir * 0.036);
  col.add(mats.silkWhite, dot);
}

// 5. Componentes SMD en la cara trasera (-Z): regulador SOT-23, selector I2C, R y C
// Regulador 3.3V SOT-23
const regX = -7.8;
const regY = 3.2;
const regBody = new THREE.BoxGeometry(2.9, 1.35, 1.0);
regBody.translate(regX, regY, -0.5);
col.add(mats.icBlack, regBody);
for (const [dx, dy] of [[-0.95, 0.95], [0.95, 0.95], [0, -0.95]]) {
  const p = new THREE.BoxGeometry(0.55, 0.65, 0.14);
  p.translate(regX + dx, regY + dy, -0.08);
  col.add(mats.solderSilver, p);
}

// Selector de dirección I2C (0x78 / 0x7A)
const jX = 5.4;
const jY = 4.2;
for (const dx of [-2.2, 0, 2.2]) {
  const p = new THREE.BoxGeometry(1.1, 1.4, 0.08);
  p.translate(jX + dx, jY, -0.04);
  col.add(mats.solderSilver, p);
}
// Resistencia 0 ohm soldada en 0x78 (izquierda)
addResistorSMD(col, mats, { x: jX - 1.1, y: jY, z: 0, face: "bot" });
addSerigrafia(col, mats.silkWhite, "0X78", {
  x: jX - 1.6,
  y: jY + 1.85,
  z: 0,
  height: 0.85,
  align: "center",
  face: "bot",
});
addSerigrafia(col, mats.silkWhite, "0X7A", {
  x: jX + 1.9,
  y: jY + 1.85,
  z: 0,
  height: 0.85,
  align: "center",
  face: "bot",
});

// Condensadores cerámicos MLCC y resistencias de pull-up
for (const [cx, cy, rot] of [
  [-8.0, -2.0, 0],
  [-4.2, -2.0, Math.PI / 2],
  [-1.2, -2.0, Math.PI / 2],
  [2.2, -2.0, 0],
  [6.2, -2.0, 0],
]) {
  addCapacitorSMD(col, mats, { x: cx, y: cy, z: 0, face: "bot", rotZ: rot });
}
for (const [rx, ry, rot] of [
  [-2.5, 4.2, 0],
  [-0.2, 4.2, 0],
  [2.1, 4.2, 0],
]) {
  addResistorSMD(col, mats, { x: rx, y: ry, z: 0, face: "bot", rotZ: Math.PI / 2 });
}

// Serigrafía trasera
addSerigrafia(col, mats.silkWhite, "IIC 128X64", {
  x: 0,
  y: -5.4,
  z: 0,
  height: 1.5,
  align: "center",
  face: "bot",
});
addSerigrafia(col, mats.silkWhite, "SSD1306", {
  x: 0,
  y: 1.2,
  z: 0,
  height: 1.35,
  align: "center",
  face: "bot",
});

// Pistas de cobre y vías en el dorso
for (const pts of [
  [[-3.81, 11.4], [-3.81, 6.2], [-7.8, 4.2]],
  [[-1.27, 11.4], [-1.27, 6.2]],
  [[1.27, 11.4], [1.27, 6.2]],
  [[3.81, 11.4], [3.81, 6.2], [5.4, 4.2]],
]) {
  addPista(col, mats.pcbTrace, pts, { z: 0, width: 0.34, face: "bot" });
}
for (const [vx, vy] of [
  [-10.2, 7.2],
  [10.2, 7.2],
  [-10.2, -5.8],
  [10.2, -5.8],
]) {
  addViaLocal(vx, vy);
}

// Exportar GLB
const root = new THREE.Group();
root.name = "oled_ssd1306";
root.add(col.buildGroup("body", [0, 0, 0]));

for (let i = 0; i < 4; i++) {
  const n = new THREE.Object3D();
  n.name = "pin_" + pinNames[i];
  n.position.set(-3.81 + i * 2.54, 11.4, -8.5);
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
