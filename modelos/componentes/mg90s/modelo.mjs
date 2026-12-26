// componentes/mg90s/modelo.mjs
// Microservo MG90S de engranajes metálicos (180°). Unidades: mm, +Z arriba.
// Origen en el eje de salida, a la altura de la tapa del cuerpo; cuerpo hacia +X.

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
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

// ----------------------------------------------------------------------------
// Cotas (según ficha.json)
// ----------------------------------------------------------------------------
const BODY_L = 22.8;
const BODY_W = 12.2;
const BODY_H = 22.5; // z de -22.5 a 0
const BODY_CX = 5.4; // centrado entre agujeros (-8.5 y +19.3)
const BODY_X0 = BODY_CX - BODY_L / 2; // -6.0
const BODY_X1 = BODY_CX + BODY_L / 2; // +16.8

const EAR_L = 32.5;
const EAR_Z0 = -6.5;
const EAR_Z1 = -4.0;
const HOLE_R = 1.04; // diámetro real ~2.08 mm para tornillo M2
const HOLES = [
  [-8.5, 0],
  [19.3, 0],
];

const SEAM_TOP_Z = -4.0;
const SEAM_BOT_Z = -18.2;

const TURRET_Z1 = 4.0;
const SPLINE_R = 2.4; // diámetro 4.8
const SPLINE_Z0 = 4.06; // holgura limpia sobre torreta
const SPLINE_Z1 = 6.0;

const HORN_Z0 = 4.2;
const HORN_Z1 = 8.2;
const HORN_LEN = 19.0; // desde el eje hasta la punta

const PIN_X = -7.5;
const PIN_Z = -19.0;
const PINS = [
  { name: "GND", y: -1.3, matKey: "wireBrown" },
  { name: "VCC", y: 0.0, matKey: "wireRed" },
  { name: "SIG", y: 1.3, matKey: "wireOrange" },
];

// ----------------------------------------------------------------------------
// Materiales calibrados para fondo claro y oscuro
// ----------------------------------------------------------------------------
const mats = {
  bodyBlue: new THREE.MeshStandardMaterial({
    name: "bodyBlack",
    color: 0x1a1c20,
    roughness: 0.22,
    metalness: 0.08,
    transparent: true,
    opacity: 0.78,
  }),
  internalDark: new THREE.MeshStandardMaterial({
    name: "internalDark",
    color: 0x161a20,
    roughness: 0.72,
    metalness: 0.25,
  }),
  seamDark: new THREE.MeshStandardMaterial({
    name: "seamDark",
    color: 0x11151b,
    roughness: 0.82,
    metalness: 0.05,
  }),
  brass: new THREE.MeshStandardMaterial({
    name: "brass",
    color: 0xc59a45,
    roughness: 0.28,
    metalness: 0.88,
  }),
  solderSilver: new THREE.MeshStandardMaterial({
    name: "solderSilver",
    color: 0xcfd4dc,
    roughness: 0.24,
    metalness: 0.9,
  }),
  screwMetal: new THREE.MeshStandardMaterial({
    name: "screwMetal",
    color: 0x7c8490,
    roughness: 0.34,
    metalness: 0.84,
  }),
  wireBrown: new THREE.MeshStandardMaterial({
    name: "wireBrown",
    color: 0x5c361e,
    roughness: 0.58,
    metalness: 0.04,
  }),
  wireRed: new THREE.MeshStandardMaterial({
    name: "wireRed",
    color: 0xb62624,
    roughness: 0.54,
    metalness: 0.04,
  }),
  wireOrange: new THREE.MeshStandardMaterial({
    name: "wireOrange",
    color: 0xd96e1c,
    roughness: 0.52,
    metalness: 0.04,
  }),
  hornWhite: new THREE.MeshStandardMaterial({
    name: "hornWhite",
    color: 0xe3e4df,
    roughness: 0.44,
    metalness: 0.02,
  }),
};

// ----------------------------------------------------------------------------
// Utilidades geométricas
// ----------------------------------------------------------------------------
function addCaja(col, mat, dx, dy, dz, x, y, z, r = 0.25, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// Forma de una oreja con agujero redondo en (hx, 0) y ranura estrecha abierta al exterior
function makeEarShape(side) {
  // side: -1 (-X) o +1 (+X)
  const xBase = BODY_CX + side * (BODY_L / 2 - 0.6); // se empotra 0.6 mm en la pared del cuerpo
  const xTip = BODY_CX + side * (EAR_L / 2);
  const hx = side < 0 ? HOLES[0][0] : HOLES[1][0];
  const hw = BODY_W / 2;
  const rCorner = 1.6;
  const slotHalf = 0.62; // ranura de 1.24 mm abriendo el agujero de 2.08 mm

  const s = new THREE.Shape();
  if (side > 0) {
    s.moveTo(xBase, -hw);
    s.lineTo(xTip - rCorner, -hw);
    s.absarc(xTip - rCorner, -hw + rCorner, rCorner, -Math.PI / 2, 0, false);
    s.lineTo(xTip, -slotHalf);
    // Ranura hacia el agujero circular en (hx, 0)
    const ang = Math.asin(slotHalf / HOLE_R);
    s.lineTo(hx + HOLE_R * Math.cos(ang), -slotHalf);
    // Recorremos el agujero en sentido horario para abrir el hueco
    s.absarc(hx, 0, HOLE_R, -ang, -(Math.PI * 2 - ang), true);
    s.lineTo(xTip, slotHalf);
    s.lineTo(xTip, hw - rCorner);
    s.absarc(xTip - rCorner, hw - rCorner, rCorner, 0, Math.PI / 2, false);
    s.lineTo(xBase, hw);
    s.closePath();
  } else {
    s.moveTo(xBase, hw);
    s.lineTo(xTip + rCorner, hw);
    s.absarc(xTip + rCorner, hw - rCorner, rCorner, Math.PI / 2, Math.PI, false);
    s.lineTo(xTip, slotHalf);
    const ang = Math.asin(slotHalf / HOLE_R);
    s.lineTo(hx - HOLE_R * Math.cos(ang), slotHalf);
    s.absarc(hx, 0, HOLE_R, Math.PI - ang, Math.PI + ang, true);
    s.lineTo(xTip, -slotHalf);
    s.lineTo(xTip, -hw + rCorner);
    s.absarc(xTip + rCorner, -hw + rCorner, rCorner, Math.PI, Math.PI * 1.5, false);
    s.lineTo(xBase, -hw);
    s.closePath();
  }
  return s;
}

// Forma de torreta doble en planta (eje principal en 0,0 + engranaje secundario en +X)
function makeTurretShape(rMain, rSec, secX) {
  const dx = secX;
  const d = Math.abs(dx);
  const cosA = (rMain * rMain + d * d - rSec * rSec) / (2 * rMain * d);
  const aMain = Math.acos(THREE.MathUtils.clamp(cosA, -1, 1));
  const cosB = (rSec * rSec + d * d - rMain * rMain) / (2 * rSec * d);
  const aSec = Math.acos(THREE.MathUtils.clamp(cosB, -1, 1));

  const s = new THREE.Shape();
  s.absarc(0, 0, rMain, aMain, Math.PI * 2 - aMain, false);
  s.absarc(dx, 0, rSec, -Math.PI + aSec, Math.PI - aSec, false);
  s.closePath();
  return s;
}

// Engranaje / eje estriado en Z
function makeSplinedShaft(rBase, rTip, teeth, z0, z1) {
  const s = new THREE.Shape();
  const step = (Math.PI * 2) / teeth;
  for (let i = 0; i < teeth; i++) {
    const a0 = i * step;
    const a1 = a0 + step * 0.25;
    const a2 = a0 + step * 0.52;
    const a3 = a0 + step * 0.77;
    const pts = [
      [Math.cos(a0) * rBase, Math.sin(a0) * rBase],
      [Math.cos(a1) * rTip, Math.sin(a1) * rTip],
      [Math.cos(a2) * rTip, Math.sin(a2) * rTip],
      [Math.cos(a3) * rBase, Math.sin(a3) * rBase],
    ];
    if (i === 0) s.moveTo(pts[0][0], pts[0][1]);
    else s.lineTo(pts[0][0], pts[0][1]);
    s.lineTo(pts[1][0], pts[1][1]);
    s.lineTo(pts[2][0], pts[2][1]);
    s.lineTo(pts[3][0], pts[3][1]);
  }
  s.closePath();
  const g = new THREE.ExtrudeGeometry(s, {
    depth: z1 - z0,
    bevelEnabled: true,
    bevelThickness: 0.04,
    bevelSize: 0.02,
    bevelSegments: 1,
    curveSegments: 1,
  });
  g.translate(0, 0, z0);
  return g;
}

// ----------------------------------------------------------------------------
// 1. Nodo fijo: body
// ----------------------------------------------------------------------------
const colBody = crearColector();

// Cuerpo en tres tramos con ligeros chaflanes y juntas oscuras marcadas
// Tramo superior (tapa de engranajes): z = -3.95 a 0.0
const topH = 0 - (SEAM_TOP_Z + 0.08);
addCaja(colBody, mats.bodyBlue, BODY_L, BODY_W, topH, BODY_CX, 0, -topH / 2, 0.35, 2);

// Junta superior entre tapa y cuerpo central
addCaja(colBody, mats.seamDark, BODY_L - 0.12, BODY_W - 0.12, 0.28, BODY_CX, 0, SEAM_TOP_Z, 0.2, 1);

// Tramo central (motor y electrónica): z = -18.12 a -4.12
const midZ0 = SEAM_BOT_Z + 0.12;
const midZ1 = SEAM_TOP_Z - 0.12;
addCaja(colBody, mats.bodyBlue, BODY_L, BODY_W, midZ1 - midZ0, BODY_CX, 0, (midZ0 + midZ1) / 2, 0.32, 2);

// Costillas sutiles de refuerzo en las paredes laterales del cuerpo central
for (const sy of [-1, 1]) {
  for (const rx of [-2.4, 13.2]) {
    const rib = new THREE.BoxGeometry(0.9, 0.22, 11.4);
    rib.translate(rx, sy * (BODY_W / 2 + 0.03), -11.3);
    colBody.add(mats.bodyBlue, rib);
  }
}

// Junta inferior entre cuerpo central y tapa trasera
addCaja(colBody, mats.seamDark, BODY_L - 0.12, BODY_W - 0.12, 0.28, BODY_CX, 0, SEAM_BOT_Z, 0.2, 1);

// Tramo inferior (tapa de fondo): z = -22.5 a -18.32
const botZ0 = -BODY_H;
const botZ1 = SEAM_BOT_Z - 0.12;
addCaja(colBody, mats.bodyBlue, BODY_L, BODY_W, botZ1 - botZ0, BODY_CX, 0, (botZ0 + botZ1) / 2, 0.35, 2);

// Orejas de montaje con ranura pasante (z = -6.5 a -4.0)
for (const side of [-1, 1]) {
  const ear = new THREE.ExtrudeGeometry(makeEarShape(side), {
    depth: EAR_Z1 - EAR_Z0,
    bevelEnabled: false,
    curveSegments: 16,
  });
  ear.translate(0, 0, EAR_Z0);
  colBody.add(mats.bodyBlue, ear);
}

// Cartelas triangulares limpias bajo las orejas, pegadas al cuerpo
for (const side of [-1, 1]) {
  const xWall = side > 0 ? BODY_X1 : BODY_X0;
  const gShape = new THREE.Shape();
  gShape.moveTo(0, 0);
  gShape.lineTo(side * 2.1, 0);
  gShape.lineTo(0, -2.6);
  gShape.closePath();
  for (const sy of [-1, 1]) {
    const g = new THREE.ExtrudeGeometry(gShape, { depth: 1.0, bevelEnabled: false });
    g.rotateX(Math.PI / 2);
    g.translate(xWall, sy * (BODY_W / 2 - 1.15) + 0.5, EAR_Z0 + 0.05);
    colBody.add(mats.bodyBlue, g);
  }
}

// Interior opaco visible sutilmente tras el plástico translúcido (y proyecta sombra real)
// Motor cilíndrico en la parte derecha (+X)
const motorCan = cilindro(4.8, 4.8, 12.6, "z", 20);
motorCan.translate(10.8, 0, -13.8);
colBody.add(mats.internalDark, motorCan);
// Bloque interno de engranajes / potenciómetro bajo la torreta
addCaja(colBody, mats.internalDark, 10.6, 9.8, 13.0, 0.4, 0, -10.8, 0.6, 1);
// Pequeña placa interna y paquete de engranajes de latón visible por translucidez
const internalGear = cilindro(4.6, 4.6, 3.2, "z", 18);
internalGear.translate(0.0, 0, -2.1);
colBody.add(mats.brass, internalGear);
const internalGear2 = cilindro(2.8, 2.8, 2.8, "z", 16);
internalGear2.translate(6.0, 0, -2.3);
colBody.add(mats.brass, internalGear2);

// Torreta doble en la parte superior (+Z = 0 a 4.0)
// Base escalonada común
const baseTurret = new THREE.ExtrudeGeometry(makeTurretShape(5.85, 3.2, 5.9), {
  depth: 1.5,
  bevelEnabled: true,
  bevelThickness: 0.14,
  bevelSize: 0.12,
  bevelSegments: 1,
  curveSegments: 24,
});
baseTurret.translate(0, 0, -0.05);
colBody.add(mats.bodyBlue, baseTurret);

// Torreta principal del eje (z = 1.4 a 4.0)
const mainTurret = revolucionZ(
  [
    [5.35, 1.3],
    [5.35, 3.65],
    [5.02, 4.0],
    [2.72, 4.0],
    [2.72, 2.9],
    [2.05, 2.9],
  ],
  28
);
colBody.add(mats.bodyBlue, mainTurret);

// Casquillo de latón visible alrededor del eje dentro de la torreta
const bushing = new THREE.CylinderGeometry(2.68, 2.68, 0.9, 24, 1, true);
bushing.rotateX(Math.PI / 2);
bushing.translate(0, 0, 3.5);
colBody.add(mats.brass, bushing);
const bushingRing = new THREE.RingGeometry(2.42, 2.7, 24);
bushingRing.translate(0, 0, 3.96);
colBody.add(mats.brass, bushingRing);

// Torreta secundaria del engranaje contiguo (x = 5.9, z = 1.4 a 3.05)
const secTurret = revolucionZ(
  [
    [2.85, 1.3],
    [2.85, 2.75],
    [2.55, 3.05],
    [0.01, 3.05],
  ],
  20
);
secTurret.translate(5.9, 0, 0);
colBody.add(mats.bodyBlue, secTurret);

// Cuatro tornillos largos por debajo (cabezas empotradas en las cuatro esquinas de z = -22.5)
const screwXs = [BODY_X0 + 1.85, BODY_X1 - 1.85];
const screwYs = [-BODY_W / 2 + 1.75, BODY_W / 2 - 1.75];
for (const sx of screwXs) {
  for (const sy of screwYs) {
    // Rebaje circular oscuro en la tapa
    const recess = cilindro(1.38, 1.38, 0.16, "z", 14);
    recess.translate(sx, sy, -BODY_H + 0.04);
    colBody.add(mats.seamDark, recess);

    // Cabeza del tornillo largo (asoma ligeramente para verse bien)
    const head = cilindro(1.12, 1.0, 0.42, "z", 14);
    head.translate(sx, sy, -BODY_H + 0.14);
    colBody.add(mats.screwMetal, head);

    // Ranura en cruz simulada en la cabeza
    const slot1 = new THREE.BoxGeometry(1.35, 0.24, 0.14);
    slot1.translate(sx, sy, -BODY_H - 0.03);
    colBody.add(mats.seamDark, slot1);
    const slot2 = new THREE.BoxGeometry(0.24, 1.35, 0.14);
    slot2.translate(sx, sy, -BODY_H - 0.03);
    colBody.add(mats.seamDark, slot2);
  }
}

// Salida de goma del cable en -X (z = -19.0) y tres muñones de cable hasta sus pines
addCaja(colBody, mats.seamDark, 1.15, 4.35, 2.05, BODY_X0 - 0.28, 0, PIN_Z, 0.35, 2);

for (const p of PINS) {
  // Muñón aislado de color (sale desde la goma hasta cerca del pin)
  const wireLen = Math.abs(PIN_X - (BODY_X0 - 0.55)) - 0.32;
  const wire = cilindro(0.54, 0.54, wireLen, "x", 12);
  wire.translate(BODY_X0 - 0.55 - wireLen / 2, p.y, PIN_Z);
  colBody.add(mats[p.matKey], wire);

  // Punta metálica estañada exactamente en el pin (0.00 mm de distancia)
  const tipLen = 0.44;
  const tip = cilindro(0.32, 0.32, tipLen, "x", 10);
  tip.translate(PIN_X + tipLen / 2, p.y, PIN_Z);
  colBody.add(mats.solderSilver, tip);
}

// ----------------------------------------------------------------------------
// 2. Nodo móvil: eje (estriado de latón, z = 4.08 a 5.98)
// ----------------------------------------------------------------------------
const colEje = crearColector();
const splinedShaft = makeSplinedShaft(SPLINE_R - 0.3, SPLINE_R - 0.03, 21, SPLINE_Z0 + 0.06, SPLINE_Z1 - 0.06);
colEje.add(mats.brass, splinedShaft);

// Cavidad superior roscada donde entra el tornillo del brazo
const shaftInner = cilindro(1.1, 1.1, 0.28, "z", 12);
shaftInner.translate(0, 0, SPLINE_Z1 - 0.16);
colEje.add(mats.seamDark, shaftInner);

// ----------------------------------------------------------------------------
// 3. Nodo móvil: brazo (brazo blanco de un lado + agujeritos + tornillo)
// ----------------------------------------------------------------------------
const colBrazo = crearColector();

// Cubo cilíndrico central del brazo: empieza ligeramente más arriba (4.65) para lucir el estriado de latón
const hubOuterR = 3.55;
const hubInnerR = 2.66; // libra el estriado de 2.40 mm incluso tras biselar
const hubShape = new THREE.Shape();
hubShape.absarc(0, 0, hubOuterR, 0, Math.PI * 2, false);
const hubHole = new THREE.Path();
hubHole.absarc(0, 0, hubInnerR, 0, Math.PI * 2, true);
hubShape.holes.push(hubHole);

const hubGeo = new THREE.ExtrudeGeometry(hubShape, {
  depth: 2.65,
  bevelEnabled: true,
  bevelThickness: 0.12,
  bevelSize: 0.08,
  bevelSegments: 1,
  curveSegments: 24,
});
hubGeo.translate(0, 0, HORN_Z0 + 0.58);
colBrazo.add(mats.hornWhite, hubGeo);

// Labio superior del cubo que cubre el borde del eje
const hubCapShape = new THREE.Shape();
hubCapShape.absarc(0, 0, hubOuterR, 0, Math.PI * 2, false);
const screwHoleCap = new THREE.Path();
screwHoleCap.absarc(0, 0, 1.1, 0, Math.PI * 2, true);
hubCapShape.holes.push(screwHoleCap);
const hubCap = new THREE.ExtrudeGeometry(hubCapShape, {
  depth: 0.65,
  bevelEnabled: false,
  curveSegments: 24,
});
hubCap.translate(0, 0, HORN_Z1 - 0.9);
colBrazo.add(mats.hornWhite, hubCap);

// Ala del brazo hacia +X hasta HORN_LEN (19.0 mm) con 5 agujeritos pasantes
const armTipX = HORN_LEN - 2.05;
const armShape = new THREE.Shape();
const r0 = 3.05;
const r1 = 2.05;
armShape.moveTo(0, -r0);
armShape.lineTo(armTipX, -r1);
armShape.absarc(armTipX, 0, r1, -Math.PI / 2, Math.PI / 2, false);
armShape.lineTo(0, r0);
armShape.absarc(0, 0, r0, Math.PI / 2, Math.PI * 1.5, false);
armShape.closePath();

// Cinco agujeros reales pasantes para varilla de mando
for (const hx of [6.4, 8.8, 11.2, 13.6, 16.0]) {
  const hole = new THREE.Path();
  hole.absarc(hx, 0, 0.62, 0, Math.PI * 2, true);
  armShape.holes.push(hole);
}

const armGeo = new THREE.ExtrudeGeometry(armShape, {
  depth: 1.52,
  bevelEnabled: true,
  bevelThickness: 0.1,
  bevelSize: 0.06,
  bevelSegments: 1,
  curveSegments: 16,
});
armGeo.translate(0, 0, HORN_Z1 - 1.82);
colBrazo.add(mats.hornWhite, armGeo);

// Tornillo de cabeza plana en el centro del brazo (hasta z = 8.2 mm)
const hornScrewHead = revolucionZ(
  [
    [0.01, HORN_Z1 - 0.95],
    [1.05, HORN_Z1 - 0.95],
    [1.95, HORN_Z1 - 0.35],
    [1.95, HORN_Z1 - 0.12],
    [1.65, HORN_Z1],
    [0.01, HORN_Z1],
  ],
  18
);
colBrazo.add(mats.solderSilver, hornScrewHead);

// Ranura Phillips oscura en la cabeza del tornillo del brazo
const hs1 = new THREE.BoxGeometry(1.7, 0.3, 0.12);
hs1.translate(0, 0, HORN_Z1 - 0.01);
colBrazo.add(mats.seamDark, hs1);
const hs2 = new THREE.BoxGeometry(0.3, 1.7, 0.12);
hs2.translate(0, 0, HORN_Z1 - 0.01);
colBrazo.add(mats.seamDark, hs2);

// ----------------------------------------------------------------------------
// Escena y nodos según ficha.json
// ----------------------------------------------------------------------------
const scene = new THREE.Scene();

const bodyNode = colBody.buildGroup("body");
const ejeNode = colEje.buildGroup("eje");
const brazoNode = colBrazo.buildGroup("brazo");
scene.add(bodyNode, ejeNode, brazoNode);

// Pines vacíos
for (const p of PINS) {
  const n = new THREE.Object3D();
  n.name = "pin_" + p.name;
  n.position.set(PIN_X, p.y, PIN_Z);
  scene.add(n);
}

// Marcas vacías
const marcas = [
  ["tornillo_1", [-8.5, 0, -4.0]],
  ["tornillo_2", [19.3, 0, -4.0]],
  ["salida", [0, 0, 6.0]],
];
for (const [name, [x, y, z]] of marcas) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(x, y, z);
  scene.add(m);
}

const outPath = join(dir, "modelo.glb");
const bytes = await exportarGLB(scene, outPath);
console.log(`mg90s: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
