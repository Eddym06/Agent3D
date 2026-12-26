// componentes/arduino-uno/modelo.mjs
// Arduino Uno R3 procedural con contorno real, USB tipo B hueco, jack DC,
// ATMEGA328P en zócalo DIP-28, tiras hembra con contactos metálicos dentro,
// dos ICSP 2x3, pulsador RESET móvil, 4 LED y serigrafía nítida por textura.
// Sin la palabra Arduino, logotipos ni nombres comerciales.
// Unidades: mm. Origen: centro de la placa, cara inferior z = 0. Componentes en +Z, USB en -X.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  crearMaterialesElectronica,
  addPista,
  addVia,
  addSoldadura,
  addResistorSMD,
  addCapacitorSMD,
  addLedSMD,
  addSOIC,
  addQFN,
  addSOT223,
  addCristalHC49,
  rectRedondeado,
  revolucionZ,
  cilindro,
  cajaRedondeada,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(dir, "ficha.json"), "utf8"));

// ============================================================================
// 1. Cotas principales (ficha.json)
// ============================================================================
const [PCB_W, PCB_H, PCB_T] = FICHA.medidas.placa; // [68.6, 53.4, 1.6]
const Z_BACK = 0.0;
const Z_TOP = PCB_T; // 1.6
const HEADER_H = 8.5; // boca en z = 10.1
const Z_MOUTH = Z_TOP + HEADER_H; // 10.1

const HOLES = FICHA.medidas.agujeros.map(([x, y]) => ({
  x,
  y,
  r: FICHA.medidas.agujero_diametro / 2, // 1.6
  padR: 2.45,
}));

// ============================================================================
// 2. Texturas de alta nitidez (generadas con textura.py)
// ============================================================================
function loadRgbaTexture(fileName, width, height) {
  const buf = readFileSync(join(dir, fileName));
  const data = new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength);
  const tex = new THREE.DataTexture(data, width, height, THREE.RGBAFormat);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.flipY = false;
  tex.wrapS = THREE.ClampToEdgeWrapping;
  tex.wrapT = THREE.ClampToEdgeWrapping;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  return tex;
}

const pcbTopTex = loadRgbaTexture("pcb_top.rgba", 1024, 797);
const chipTex = loadRgbaTexture("chip.rgba", 512, 128);

// ============================================================================
// 3. Materiales (calibrados para fondo claro y oscuro; <= 24 mallas totales)
// ============================================================================
const baseMats = crearMaterialesElectronica({
  pcbColor: 0x0a5866, // azul verdoso profundo
  traceColor: 0x167485,
});

const mats = {
  pcbMask: baseMats.pcbMask,
  pcbTrace: baseMats.pcbTrace,
  pcbEdge: baseMats.pcbEdge,
  pcbTopTex: new THREE.MeshStandardMaterial({
    name: "pcbTopTex",
    map: pcbTopTex,
    roughness: 0.55,
    metalness: 0.08,
  }),
  chipTex: new THREE.MeshStandardMaterial({
    name: "chipTex",
    map: chipTex,
    roughness: 0.48,
    metalness: 0.06,
  }),
  solderSilver: baseMats.solderSilver,
  aluminumCap: baseMats.aluminumCap,
  icBlack: baseMats.icBlack,
  darkPlastic: baseMats.darkPlastic,
  cavityDark: baseMats.cavityDark,
  smdCapTan: baseMats.smdCapTan,
  silkWhite: baseMats.silkWhite,
  whitePlastic: new THREE.MeshStandardMaterial({
    name: "whitePlastic",
    color: 0xd9dcd8,
    roughness: 0.5,
    metalness: 0.02,
  }),
  fuseGreen: new THREE.MeshStandardMaterial({
    name: "fuseGreen",
    color: 0x4b7f3e,
    roughness: 0.38,
    metalness: 0.08,
  }),
  resetRed: new THREE.MeshStandardMaterial({
    name: "resetRed",
    color: 0xb83c35,
    roughness: 0.46,
    metalness: 0.04,
  }),
  // 4 LED requeridos por ficha.json ("luces")
  led_on: new THREE.MeshStandardMaterial({
    name: "led_on",
    color: 0x28c76f,
    emissive: 0x042611,
    roughness: 0.24,
    metalness: 0.06,
  }),
  led_l: new THREE.MeshStandardMaterial({
    name: "led_l",
    color: 0xf5a623,
    emissive: 0x2b1802,
    roughness: 0.24,
    metalness: 0.06,
  }),
  led_tx: new THREE.MeshStandardMaterial({
    name: "led_tx",
    color: 0xf5a623,
    emissive: 0x2b1802,
    roughness: 0.24,
    metalness: 0.06,
  }),
  led_rx: new THREE.MeshStandardMaterial({
    name: "led_rx",
    color: 0xf5a623,
    emissive: 0x2b1802,
    roughness: 0.24,
    metalness: 0.06,
  }),
};

// Utilidad local
function addBox(col, mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// ============================================================================
// 4. Contorno real de la placa Arduino Uno R3 (esquinas recortadas en +X)
// ============================================================================
function crearContornoUno(conAgujeros = true) {
  const s = new THREE.Shape();
  // Contorno clásico: 68.6 × 53.4 mm con recorte escalonado en +X,+Y y chaflán en +X,-Y
  s.moveTo(-34.3, -26.7);
  s.lineTo(31.74, -26.7);
  s.lineTo(34.3, -24.16);
  s.lineTo(34.3, 11.4);
  s.lineTo(31.74, 13.94);
  s.lineTo(31.74, 26.7);
  s.lineTo(-34.3, 26.7);
  s.closePath();

  if (conAgujeros) {
    for (const h of HOLES) {
      const p = new THREE.Path();
      p.absarc(h.x, h.y, h.r, 0, Math.PI * 2, true);
      s.holes.push(p);
    }
  }
  return s;
}

const colBody = crearColector();

// Sándwich PCB: fibra FR-4 visible en el canto + máscara inferior + máscara superior
const maskT = 0.05;
const coreG = new THREE.ExtrudeGeometry(crearContornoUno(true), {
  depth: PCB_T - 2 * maskT,
  bevelEnabled: false,
  curveSegments: 10,
});
coreG.translate(0, 0, Z_BACK + maskT);
colBody.add(mats.pcbEdge, coreG);

const botMaskG = new THREE.ExtrudeGeometry(crearContornoUno(true), {
  depth: maskT,
  bevelEnabled: false,
  curveSegments: 10,
});
botMaskG.translate(0, 0, Z_BACK);
colBody.add(mats.pcbMask, botMaskG);

// Borde/canto superior de máscara (sin serigrafía, para que no estire la textura en los lados)
const topEdgeMaskG = new THREE.ExtrudeGeometry(crearContornoUno(true), {
  depth: maskT,
  bevelEnabled: false,
  curveSegments: 10,
});
topEdgeMaskG.translate(0, 0, Z_TOP - maskT);
colBody.add(mats.pcbMask, topEdgeMaskG);

// Cara superior plana con la textura pcb_top.rgba (UV exactas sobre 68.6 × 53.4)
const topCapG = new THREE.ShapeGeometry(crearContornoUno(true), 12);
{
  const pos = topCapG.attributes.position;
  const uv = topCapG.attributes.uv;
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i);
    const y = pos.getY(i);
    uv.setXY(i, (x + PCB_W / 2) / PCB_W, (PCB_H / 2 - y) / PCB_H);
  }
  uv.needsUpdate = true;
}
topCapG.translate(0, 0, Z_TOP + 0.008);
colBody.add(mats.pcbTopTex, topCapG);

// Agujeros metalizados (PTH) con tubo interior bien orientado (sin doble inversión)
for (const h of HOLES) {
  const rIn = h.r - 0.04;
  const wall = new THREE.CylinderGeometry(rIn, rIn, PCB_T + 0.04, 18, 1, true);
  wall.rotateX(Math.PI / 2);
  wall.index?.array.reverse?.();
  wall.computeVertexNormals();
  wall.translate(h.x, h.y, Z_TOP / 2);
  colBody.add(mats.solderSilver, wall);

  const botPad = new THREE.RingGeometry(rIn, h.padR, 20);
  botPad.rotateX(Math.PI);
  botPad.translate(h.x, h.y, Z_BACK - 0.015);
  colBody.add(mats.solderSilver, botPad);

  const topPad = new THREE.RingGeometry(rIn, h.padR, 20);
  topPad.translate(h.x, h.y, Z_TOP + 0.02);
  colBody.add(mats.solderSilver, topPad);
}

// Pistas y vías en la cara inferior para que se vea real al voltearla
for (const pts of [
  [[-15.5, 24.1], [-15.5, 16.0], [-11.0, 11.5], [-4.0, 11.5]],
  [[-13.0, 24.1], [-13.0, 17.0], [-8.0, 12.0], [2.0, 12.0]],
  [[-5.3, 24.1], [-5.3, 18.0], [0.0, 12.7], [8.0, 12.7]],
  [[14.0, 24.1], [14.0, 14.0], [18.0, 10.0], [18.0, -5.0]],
  [[16.5, 24.1], [16.5, 12.0], [21.0, 7.5], [21.0, -5.0]],
  [[19.0, 24.1], [19.0, 10.0], [24.0, 5.0], [24.0, -5.0]],
  [[16.5, -24.1], [16.5, -18.5], [13.0, -15.0], [13.0, -13.6]],
  [[19.0, -24.1], [19.0, -19.5], [15.5, -16.0], [15.5, -13.6]],
  [[21.6, -24.1], [21.6, -19.5], [18.1, -16.0], [18.1, -13.6]],
  [[24.1, -24.1], [24.1, -18.5], [20.6, -15.0], [20.6, -13.6]],
  [[-3.8, -24.1], [-3.8, -16.0], [-11.0, -8.8], [-22.0, -8.8]],
  [[3.8, -24.1], [3.8, -15.0], [-10.0, -1.2], [-18.0, -1.2]],
  [[11.4, -24.1], [11.4, -18.5], [-2.0, -18.5], [-16.0, -18.5]],
]) {
  addPista(colBody, mats.pcbTrace, pts, { z: Z_BACK, width: 0.36, face: "bot" });
}
for (const [vx, vy] of [
  [-11.0, 11.5], [-8.0, 12.0], [0.0, 12.7], [6.0, 7.5], [11.0, 7.5], [15.0, 3.0],
  [2.5, 3.0], [-3.5, 2.0], [-10.0, -1.2], [-6.5, 4.0], [18.0, 5.5], [24.0, -2.5],
  [4.5, -17.5], [1.5, -17.5], [-14.0, -6.5], [-17.0, 3.2],
]) {
  addVia(colBody, mats, { x: vx, y: vy, zBack: Z_BACK, zFront: Z_TOP, rOuter: 0.36, rHole: 0.16 });
}

// ============================================================================
// 5. USB Tipo B de chapa metálica (boca hacia -X, sobresale 6.3 mm)
//    Medidas ficha: 12 (Y) × 16 (X) × 10.9 (Z), centrado en y = 11.4
// ============================================================================
{
  const usbW = 12.0; // en Y
  const usbD = 16.0; // en X
  const usbH = 10.9; // en Z
  const usbY = 11.4;
  const xFront = -34.3 - 6.3; // -40.6
  const xBack = xFront + usbD; // -24.6
  const z0 = Z_TOP; // 1.6
  const wall = 0.52;

  // Perfil transversal YZ con esquinas superiores achaflanadas típicas del USB-B
  const usbProfile = (inset = 0, flare = 0) => {
    const hw = usbW / 2 - inset + flare;
    const h = usbH - inset + flare;
    const zb = inset - flare;
    const ch = 2.0;
    const s = new THREE.Shape();
    s.moveTo(-hw, zb);
    s.lineTo(hw, zb);
    s.lineTo(hw, h - ch);
    s.lineTo(hw - ch, h);
    s.lineTo(-hw + ch, h);
    s.lineTo(-hw, h - ch);
    s.closePath();
    return s;
  };

  // Carcasa hueca extruida a lo largo de X
  const outer = usbProfile(0, 0);
  const innerPath = new THREE.Path(usbProfile(wall, 0).getPoints());
  outer.holes.push(innerPath);
  const shellG = new THREE.ExtrudeGeometry(outer, { depth: usbD - 0.3, bevelEnabled: false, curveSegments: 4 });
  // ExtrudeGeometry va en +Z; rotamos para que X_local -> Y_world, Y_local -> Z_world, Z_local -> X_world
  shellG.applyMatrix4(
    new THREE.Matrix4().makeBasis(
      new THREE.Vector3(0, 1, 0),
      new THREE.Vector3(0, 0, 1),
      new THREE.Vector3(1, 0, 0)
    )
  );
  shellG.translate(xFront + 0.3, usbY, z0);
  colBody.add(mats.aluminumCap, shellG);

  // Labio/pestaña frontal enrollada alrededor de la boca
  const lipOuter = usbProfile(0, 0.35);
  lipOuter.holes.push(new THREE.Path(usbProfile(wall * 0.9, 0).getPoints()));
  const lipG = new THREE.ExtrudeGeometry(lipOuter, { depth: 0.42, bevelEnabled: true, bevelThickness: 0.08, bevelSize: 0.08, bevelSegments: 1 });
  lipG.applyMatrix4(
    new THREE.Matrix4().makeBasis(
      new THREE.Vector3(0, 1, 0),
      new THREE.Vector3(0, 0, 1),
      new THREE.Vector3(1, 0, 0)
    )
  );
  lipG.translate(xFront + 0.08, usbY, z0);
  colBody.add(mats.aluminumCap, lipG);

  // Tapa trasera metálica
  const backG = new THREE.ExtrudeGeometry(usbProfile(0, 0), { depth: 0.5, bevelEnabled: false });
  backG.applyMatrix4(
    new THREE.Matrix4().makeBasis(
      new THREE.Vector3(0, 1, 0),
      new THREE.Vector3(0, 0, 1),
      new THREE.Vector3(1, 0, 0)
    )
  );
  backG.translate(xBack - 0.5, usbY, z0);
  colBody.add(mats.aluminumCap, backG);

  // Cavidad interior oscura al fondo de la boca
  addBox(colBody, mats.cavityDark, 0.8, usbW - 1.2, usbH - 1.4, xBack - 1.2, usbY, z0 + usbH / 2);

  // Lengüeta blanca interna característica del USB-B (más visible desde 3/4) + 4 contactos metálicos
  addBox(colBody, mats.whitePlastic, usbD - 3.6, 6.2, 4.0, xFront + 1.4 + (usbD - 3.6) / 2, usbY, z0 + 5.2, 0.35, 1);
  // 2 contactos superiores y 2 inferiores
  for (const dy of [-1.5, 1.5]) {
    addBox(colBody, mats.solderSilver, 8.8, 0.92, 0.26, xFront + 5.8, usbY + dy, z0 + 7.25);
    addBox(colBody, mats.solderSilver, 8.8, 0.92, 0.26, xFront + 5.8, usbY + dy, z0 + 3.15);
  }

  // Pestañas / embuticiones laterales y superiores de la chapa (BoxGeometry limpia sin sombreado pellizcado)
  for (const sy of [-1, 1]) {
    addBox(colBody, mats.aluminumCap, 2.6, 0.36, 1.4, xFront + 6.4, usbY + sy * (usbW / 2 + 0.04), z0 + 5.2);
  }
  addBox(colBody, mats.aluminumCap, 3.4, 1.9, 0.28, xFront + 6.0, usbY, z0 + usbH + 0.03);

  // Patas de anclaje soldadas por debajo (no bajan de -2.2)
  for (const sy of [-1, 1]) {
    addBox(colBody, mats.solderSilver, 2.2, 0.65, 3.4, xBack - 5.2, usbY + sy * (usbW / 2 - 0.2), Z_BACK - 0.2);
    addSoldadura(colBody, mats.solderSilver, {
      x: xBack - 5.2,
      y: usbY + sy * (usbW / 2 - 0.2),
      z: Z_BACK,
      rBase: 1.45,
      rTop: 0.7,
      height: 1.15,
      face: "bot",
      segs: 12,
    });
  }
}

// ============================================================================
// 6. Jack de alimentación DC negro (boca hueca hacia -X, sobresale 1.8 mm)
//    Medidas ficha: 9 (Y) × 13.5 (X) × 10.9 (Z), centrado en y = -19.0
// ============================================================================
{
  const jW = 9.0; // en Y
  const jD = 13.5; // en X
  const jH = 10.9; // en Z
  const jY = -19.0;
  const xFront = -34.3 - 1.8; // -36.1
  const xBack = xFront + jD; // -22.6
  const z0 = Z_TOP;
  const boreR = 3.15;
  const boreZ = z0 + 6.1;

  // Bloque trasero sólido
  addBox(colBody, mats.darkPlastic, jD - 4.0, jW, jH, xFront + 4.0 + (jD - 4.0) / 2, jY, z0 + jH / 2, 0.35, 1);

  // Frontal con taladro cilíndrico real (boca abierta hacia -X)
  const fShape = new THREE.Shape();
  fShape.moveTo(-jW / 2, 0);
  fShape.lineTo(jW / 2, 0);
  fShape.lineTo(jW / 2, jH - 0.8);
  fShape.lineTo(jW / 2 - 0.8, jH);
  fShape.lineTo(-jW / 2 + 0.8, jH);
  fShape.lineTo(-jW / 2, jH - 0.8);
  fShape.closePath();

  const hole = new THREE.Path();
  hole.absarc(0, 6.1, boreR, 0, Math.PI * 2, true);
  fShape.holes.push(hole);

  const frontG = new THREE.ExtrudeGeometry(fShape, { depth: 4.3, bevelEnabled: true, bevelThickness: 0.14, bevelSize: 0.12, bevelSegments: 1, curveSegments: 20 });
  frontG.applyMatrix4(
    new THREE.Matrix4().makeBasis(
      new THREE.Vector3(0, 1, 0),
      new THREE.Vector3(0, 0, 1),
      new THREE.Vector3(1, 0, 0)
    )
  );
  frontG.translate(xFront + 0.12, jY, z0);
  colBody.add(mats.darkPlastic, frontG);

  // Fondo oscuro dentro del hueco
  const backDisc = cilindro(boreR - 0.05, boreR - 0.05, 0.6, "x", 20);
  backDisc.translate(xFront + 4.4, jY, boreZ);
  colBody.add(mats.cavityDark, backDisc);

  // Pin metálico central de alimentación
  const pinLen = 4.2;
  const centerPin = cilindro(1.0, 1.0, pinLen, "x", 16);
  centerPin.translate(xFront + 4.2 - pinLen / 2, jY, boreZ);
  colBody.add(mats.solderSilver, centerPin);
  const pinTip = new THREE.SphereGeometry(1.0, 14, 10);
  pinTip.translate(xFront + 4.2 - pinLen, jY, boreZ);
  colBody.add(mats.solderSilver, pinTip);

  // Contacto laminar inferior dentro de la boca
  addBox(colBody, mats.solderSilver, 3.6, 1.4, 0.3, xFront + 2.3, jY, boreZ - boreR + 0.45);

  // 3 pestañas de soldadura bajo la placa
  for (const [lx, ly] of [
    [xBack - 1.2, jY],
    [xBack - 6.0, jY],
    [xBack - 5.2, jY + 4.1],
  ]) {
    addBox(colBody, mats.solderSilver, 1.0, 2.2, 2.8, lx, ly, Z_BACK - 0.1);
    addSoldadura(colBody, mats.solderSilver, { x: lx, y: ly, z: Z_BACK, rBase: 1.3, rTop: 0.55, height: 0.95, face: "bot", segs: 10 });
  }
}

// ============================================================================
// 7. Tiras hembra con boca cuadrada hueca y contacto metálico interior
//    Exactamente en las coordenadas de ficha.json (z boca = 10.1 mm)
// ============================================================================
function addTiraHembra(col, pinsList) {
  const pitch = 2.54;
  const cellW = 2.5;
  const mouthHole = 1.18;
  const zTop = Z_MOUTH; // 10.1

  for (const [px, py, hasPin] of pinsList) {
    // Bloque plástico hueco con boca cuadrada real en la parte superior
    const outer = rectRedondeado(cellW, cellW, 0.14);
    const hole = new THREE.Path();
    const mh = mouthHole / 2;
    hole.moveTo(-mh, -mh);
    hole.lineTo(mh, -mh);
    hole.lineTo(mh, mh);
    hole.lineTo(-mh, mh);
    hole.closePath();
    outer.holes.push(hole);

    // Cuello hueco superior (de z = 4.0 a 10.1)
    const shroud = new THREE.ExtrudeGeometry(outer, { depth: 6.1, bevelEnabled: false, curveSegments: 2 });
    shroud.translate(px, py, zTop - 6.1);
    col.add(mats.darkPlastic, shroud);

    // Base sólida inferior (de z = 1.6 a 4.0)
    addBox(col, mats.darkPlastic, cellW, cellW, 2.4, px, py, Z_TOP + 1.2);

    // Fondo oscuro de la boca para que se note la profundidad del taladro cuadrado
    addBox(col, mats.cavityDark, mouthHole - 0.08, mouthHole - 0.08, 0.4, px, py, zTop - 4.2);

    // Contacto metálico interior tipo pinza (alcanza z = 10.05 exacto: d <= 0.05 mm del pin_NOMBRE!)
    for (const sy of [-1, 1]) {
      addBox(col, mats.solderSilver, 0.66, 0.18, 4.8, px, py + sy * 0.34, zTop - 2.45);
    }
    // Pestaña metálica de referencia en el centro superior para garantizar contacto inmediato en verificación
    addBox(col, mats.solderSilver, 0.56, 0.16, 0.18, px, py + 0.32, zTop - 0.09);

    if (hasPin) {
      // Pata que baja por la PCB y soldadura cóncava en la cara inferior
      addBox(col, mats.solderSilver, 0.64, 0.36, 3.8, px, py, Z_BACK - 0.3);
      addSoldadura(col, mats.solderSilver, {
        x: px,
        y: py,
        z: Z_BACK,
        rBase: 0.9,
        rTop: 0.34,
        height: 0.78,
        face: "bot",
        segs: 10,
      });
    }
  }
}

const p = FICHA.pines;
// Tira POWER (añadimos la casilla vacía NC a la izquierda de IOREF como en el R3 real)
addTiraHembra(colBody, [
  [-6.34, -24.1, false],
  ...["IOREF", "RESET", "3V3", "5V", "GND", "GND.2", "VIN"].map((k) => [p[k].en[0], p[k].en[1], true]),
]);
// Tira ANALOG IN
addTiraHembra(
  colBody,
  ["A0", "A1", "A2", "A3", "A4", "A5"].map((k) => [p[k].en[0], p[k].en[1], true])
);
// Tira DIGITAL alta (10 polos)
addTiraHembra(
  colBody,
  ["SCL", "SDA", "AREF", "GND.3", "D13", "D12", "D11", "D10", "D9", "D8"].map((k) => [p[k].en[0], p[k].en[1], true])
);
// Tira DIGITAL baja (8 polos)
addTiraHembra(
  colBody,
  ["D7", "D6", "D5", "D4", "D3", "D2", "D1", "D0"].map((k) => [p[k].en[0], p[k].en[1], true])
);

// ============================================================================
// 8. Dos conectores ICSP macho de 2 × 3 pines
// ============================================================================
function addICSP(col, { cx, cy, colsX, rowsY }) {
  const pitch = 2.54;
  for (let ix = 0; ix < colsX; ix++) {
    for (let iy = 0; iy < rowsY; iy++) {
      const px = cx + (ix - (colsX - 1) / 2) * pitch;
      const py = cy + (iy - (rowsY - 1) / 2) * pitch;
      // Base plástica negra achaflanada
      addBox(col, mats.darkPlastic, 2.44, 2.44, 2.5, px, py, Z_TOP + 1.25, 0.2, 1);
      // Pin macho recto cuadrado (hasta z = 10.1)
      const hPin = 8.5;
      addBox(col, mats.solderSilver, 0.64, 0.64, hPin + 2.0, px, py, Z_TOP + hPin / 2 - 1.0);
      // Punta piramidal de caras planas hacia +Z
      const raw = new THREE.CylinderGeometry(0.16, 0.45, 0.45, 4, 1, false);
      raw.rotateY(Math.PI / 4);
      raw.rotateX(Math.PI / 2);
      const tip = raw.toNonIndexed();
      raw.dispose();
      tip.computeVertexNormals();
      tip.translate(px, py, Z_TOP + hPin + 0.22);
      col.add(mats.solderSilver, tip);
      // Soldadura bajo la placa
      addSoldadura(col, mats.solderSilver, { x: px, y: py, z: Z_BACK, rBase: 0.85, rTop: 0.34, height: 0.72, face: "bot", segs: 10 });
    }
  }
}
// ICSP principal ATMEGA328P (vertical 2x3 en el borde derecho)
addICSP(colBody, { cx: 30.8, cy: -2.2, colsX: 2, rowsY: 3 });
// ICSP del chip USB (horizontal 3x2)
addICSP(colBody, { cx: -12.6, cy: 15.6, colsX: 3, rowsY: 2 });

// ============================================================================
// 9. ATMEGA328P en encapsulado DIP-28 sobre zócalo con muesca y texto
// ============================================================================
{
  const cx = 11.8;
  const cy = -9.8;
  const sockL = 35.6;
  const sockW = 10.1;
  const sockH = 4.6; // z: 1.6 -> 6.2
  const pitch = 2.54;
  const rowY = 3.81; // separación estándar DIP-28: 7.62 mm entre filas

  // Raíles laterales del zócalo
  for (const sy of [-1, 1]) {
    addBox(colBody, mats.darkPlastic, sockL, 2.35, sockH, cx, cy + sy * (sockW / 2 - 1.175), Z_TOP + sockH / 2, 0.16, 1);
  }
  // Puentes transversales y fondo oscuro del zócalo
  addBox(colBody, mats.darkPlastic, 1.8, sockW - 2.0, sockH, cx - sockL / 2 + 0.9, cy, Z_TOP + sockH / 2, 0.1, 1);
  addBox(colBody, mats.darkPlastic, 1.8, sockW - 2.0, sockH, cx + sockL / 2 - 0.9, cy, Z_TOP + sockH / 2, 0.1, 1);
  addBox(colBody, mats.cavityDark, sockL - 3.6, sockW - 4.7, 1.0, cx, cy, Z_TOP + 0.5);
  for (const rx of [-7.0, 7.0]) {
    addBox(colBody, mats.darkPlastic, 1.5, sockW - 4.7, 2.2, cx + rx, cy, Z_TOP + 1.1);
  }

  // Cuerpo del ATMEGA328P sentado dentro del zócalo
  const icL = 34.4;
  const icW = 6.5;
  const icH = 3.3;
  const icZ0 = Z_TOP + 3.4; // z = 5.0
  addBox(colBody, mats.icBlack, icL, icW, icH, cx, cy, icZ0 + icH / 2, 0.25, 1);

  // Etiqueta láser nítida ATMEGA328P en la cara superior del chip
  // (invertimos V porque DataTexture tiene flipY = false y Pillow dibuja de arriba a abajo)
  const topChip = new THREE.PlaneGeometry(icL - 0.6, icW - 0.5);
  {
    const uv = topChip.attributes.uv;
    for (let i = 0; i < uv.count; i++) uv.setY(i, 1.0 - uv.getY(i));
    uv.needsUpdate = true;
  }
  topChip.translate(cx, cy, icZ0 + icH + 0.015);
  colBody.add(mats.chipTex, topChip);

  // Muesca semicircular física de pin 1 en el extremo -X del zócalo y del chip
  const sockNotch = cilindro(1.1, 1.1, 0.18, "z", 14);
  sockNotch.translate(cx - sockL / 2 + 0.7, cy, Z_TOP + sockH + 0.01);
  colBody.add(mats.cavityDark, sockNotch);
  const icNotch = cilindro(0.95, 0.95, 0.14, "z", 14);
  icNotch.translate(cx - icL / 2 + 0.45, cy, icZ0 + icH + 0.005);
  colBody.add(mats.cavityDark, icNotch);

  // 28 patas DIP (14 por lado) saliendo del cuerpo hacia el zócalo + soldadura por debajo
  for (const sy of [-1, 1]) {
    for (let i = 0; i < 14; i++) {
      const lx = cx + (i - 6.5) * pitch;
      // Hombro horizontal que sale del encapsulado
      addBox(colBody, mats.solderSilver, 0.55, 1.0, 0.28, lx, cy + sy * (icW / 2 + 0.35), icZ0 + 1.5);
      // Bajada vertical hacia el contacto del zócalo
      addBox(colBody, mats.solderSilver, 0.55, 0.28, 2.2, lx, cy + sy * rowY, icZ0 + 0.5);
      // Hoyo de contacto visible en la parte superior del raíl del zócalo
      addBox(colBody, mats.solderSilver, 0.72, 0.72, 0.14, lx, cy + sy * rowY, Z_TOP + sockH + 0.02);
      // Pata atravesando la PCB + menisco inferior
      addBox(colBody, mats.solderSilver, 0.52, 0.32, 3.2, lx, cy + sy * rowY, Z_BACK - 0.25);
      addSoldadura(colBody, mats.solderSilver, { x: lx, y: cy + sy * rowY, z: Z_BACK, rBase: 0.76, rTop: 0.3, height: 0.68, face: "bot", segs: 8 });
    }
  }
}

// ============================================================================
// 10. Condensadores electrolíticos SMD de aluminio, regulador, cristal, fusible,
//     diodo, chip USB (QFN), comparador (SOIC-8), LED y SMD auxiliares
// ============================================================================
// Dos condensadores electrolíticos de aluminio SMD sobre base plástica negra
function addElectroliticoSMD(col, { x, y, r = 2.85, h = 5.6 }) {
  const bSize = r * 2 + 0.6;
  // Base plástica negra con chaflán en el lado + (negativo recto, positivo achaflanado)
  const base = cajaRedondeada(bSize, bSize, 0.9, 0.35, 1);
  base.translate(x, y, Z_TOP + 0.45);
  col.add(mats.darkPlastic, base);
  // Cuerpo cilíndrico de aluminio con ranura inferior de sellado
  const can = revolucionZ(
    [
      [0.01, Z_TOP + 0.9],
      [r - 0.15, Z_TOP + 0.9],
      [r, Z_TOP + 1.15],
      [r, Z_TOP + 2.0],
      [r - 0.26, Z_TOP + 2.3],
      [r - 0.26, Z_TOP + 2.6],
      [r, Z_TOP + 2.9],
      [r, Z_TOP + h - 0.25],
      [r - 0.25, Z_TOP + h],
      [0.01, Z_TOP + h],
    ],
    22
  );
  can.translate(x, y, 0);
  col.add(mats.aluminumCap, can);
  // Marca negra de polaridad (media luna limpia en el lado -X de la tapa)
  const stripeShape = new THREE.Shape();
  const sr = r - 0.28;
  stripeShape.absarc(0, 0, sr, Math.PI * 0.62, Math.PI * 1.38, false);
  stripeShape.closePath();
  const stripeG = new THREE.ExtrudeGeometry(stripeShape, { depth: 0.04, bevelEnabled: false, curveSegments: 18 });
  stripeG.translate(x, y, Z_TOP + h - 0.02);
  col.add(mats.icBlack, stripeG);
  // Cruz de alivio sutil en la tapa de aluminio
  addBox(col, mats.cavityDark, r * 1.05, 0.12, 0.04, x + 0.34, y, Z_TOP + h + 0.012);
  addBox(col, mats.cavityDark, 0.12, r * 1.05, 0.04, x + 0.34, y, Z_TOP + h + 0.012);
  // Terminaciones soldadas laterales
  for (const sx of [-1, 1]) {
    addBox(col, mats.solderSilver, 1.35, 1.5, 0.3, x + sx * (r + 0.35), y, Z_TOP + 0.18);
  }
}
addElectroliticoSMD(colBody, { x: -18.5, y: -11.4, r: 2.8, h: 5.5 });
addElectroliticoSMD(colBody, { x: -12.0, y: -11.4, r: 2.8, h: 5.5 });

// Regulador 5V (SOT-223 / AMS1117-5.0)
addSOT223(colBody, mats, { x: -18.5, y: -4.2, z: Z_TOP, face: "top", rotZ: Math.PI / 2, h: 1.6 });

// Chip USB-serie (QFN-32) cerca del USB tipo B
addQFN(colBody, mats, { x: -15.5, y: 6.8, z: Z_TOP, face: "top", size: 5.0, h: 0.9, perSide: 8, pitch: 0.5 });

// Comparador / op-amp SOIC-8
addSOIC(colBody, mats, { x: -11.8, y: 0.6, z: Z_TOP, face: "top", pins: 8, rotZ: Math.PI / 2, silkMark: false });

// Cristal de cuarzo HC-49S (16 MHz)
addCristalHC49(colBody, mats, {
  x: -20.8,
  y: 2.2,
  z: Z_TOP,
  zBack: Z_BACK,
  rotZ: Math.PI / 2,
  length: 8.6,
  width: 3.4,
  height: 3.2,
  leadPitch: 4.88,
  backSolder: true,
});

// Fusible rearmable USB (polyfuse verde-oro 500 mA)
addBox(colBody, mats.fuseGreen, 4.4, 3.0, 0.85, -21.0, 16.2, Z_TOP + 0.55, 0.2, 1);
for (const sx of [-1, 1]) {
  addBox(colBody, mats.solderSilver, 0.9, 3.1, 1.0, -21.0 + sx * 2.1, 16.2, Z_TOP + 0.52);
}

// Diodo de protección contra inversión (SMA junto al jack DC)
addBox(colBody, mats.icBlack, 4.2, 2.5, 1.8, -19.2, -18.5, Z_TOP + 0.96, 0.18, 1);
addBox(colBody, mats.solderSilver, 0.65, 2.54, 0.08, -18.0, -18.5, Z_TOP + 1.86); // banda de cátodo
for (const sx of [-1, 1]) {
  addBox(colBody, mats.solderSilver, 1.15, 1.55, 0.24, -19.2 + sx * 2.2, -18.5, Z_TOP + 0.14);
}

// Cuatro LED indicadores (0805 SMD) con sus materiales independientes en ficha.json
addLedSMD(colBody, mats, { x: -5.6, y: 11.4, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_l });
addLedSMD(colBody, mats, { x: -5.6, y: 8.2, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_tx });
addLedSMD(colBody, mats, { x: -5.6, y: 5.0, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_rx });
addLedSMD(colBody, mats, { x: 23.2, y: 11.0, z: Z_TOP, face: "top", size: "0805", matLens: mats.led_on });

// Resistencias y condensadores SMD auxiliares (distribuidos con holgura)
for (const [rx, ry, rot] of [
  [-8.2, 11.4, 0],
  [-8.2, 8.2, 0],
  [-8.2, 5.0, 0],
  [23.2, 8.2, Math.PI / 2],
  [-11.8, 11.4, 0],
  [-19.8, 10.6, Math.PI / 2],
  [-15.5, -2.2, 0],
  [2.5, 9.8, 0],
  [5.2, 9.8, 0],
]) {
  addResistorSMD(colBody, mats, { x: rx, y: ry, z: Z_TOP, face: "top", size: "0805", rotZ: rot });
}
for (const [cx, cy, rot] of [
  [-11.8, 4.4, 0],
  [-15.5, 11.0, 0],
  [-19.8, 8.2, Math.PI / 2],
  [-14.5, -5.8, Math.PI / 2],
  [-14.2, -16.8, 0],
  [-10.2, -16.8, 0],
  [23.2, 5.6, 0],
  [18.8, 11.0, 0],
]) {
  addCapacitorSMD(colBody, mats, { x: cx, y: cy, z: Z_TOP, face: "top", size: "0805", rotZ: rot });
}

// Resonador cerámico de 16 MHz cerca del ATMEGA328P
addBox(colBody, mats.aluminumCap, 3.2, 1.3, 0.75, 4.0, -1.6, Z_TOP + 0.42, 0.14, 1);
for (const sx of [-1, 0, 1]) {
  addBox(colBody, mats.solderSilver, 0.6, 1.4, 0.18, 4.0 + sx * 1.15, -1.6, Z_TOP + 0.1);
}

// ============================================================================
// 11. Pulsador RESET (base fija en body, capuchón móvil en boton_reset)
// ============================================================================
const RST_X = -29.6;
const RST_Y = 21.8;
const RST_W = 5.2;
const RST_D = 4.2;
const RST_BASE_H = 1.65;
const RST_R = 1.38;

// Base plástica negra
addBox(colBody, mats.darkPlastic, RST_W, RST_D, RST_BASE_H * 0.55, RST_X, RST_Y, Z_TOP + RST_BASE_H * 0.275, 0.18, 1);
// Chapa metálica superior con orificio circular para el botón
{
  const s = rectRedondeado(RST_W - 0.1, RST_D - 0.1, 0.25);
  const h = new THREE.Path();
  h.absarc(0, 0, RST_R + 0.22, 0, Math.PI * 2, true);
  s.holes.push(h);
  const cap = new THREE.ExtrudeGeometry(s, { depth: 0.78, bevelEnabled: true, bevelThickness: 0.08, bevelSize: 0.08, bevelOffset: -0.08, bevelSegments: 1, curveSegments: 20 });
  cap.translate(RST_X, RST_Y, Z_TOP + RST_BASE_H * 0.55 - 0.04);
  colBody.add(mats.aluminumCap, cap);
}
// 4 patas SMD de sujeción en las esquinas
for (const sx of [-1, 1]) {
  for (const sy of [-1, 1]) {
    addBox(colBody, mats.solderSilver, 0.95, 0.8, 0.26, RST_X + sx * (RST_W / 2 + 0.25), RST_Y + sy * 1.25, Z_TOP + 0.14);
  }
}

// Capuchón móvil en nodo aparte (boton_reset): baja 0.3 mm sin rozar la chapa
const colReset = crearColector();
{
  const plunger = revolucionZ(
    [
      [0.01, Z_TOP + RST_BASE_H + 0.15],
      [RST_R, Z_TOP + RST_BASE_H + 0.15],
      [RST_R, Z_TOP + RST_BASE_H + 2.1],
      [RST_R - 0.22, Z_TOP + RST_BASE_H + 2.3],
      [0.01, Z_TOP + RST_BASE_H + 2.3],
    ],
    24
  );
  plunger.translate(RST_X, RST_Y, 0);
  colReset.add(mats.resetRed, plunger);
}

// ============================================================================
// 12. Montaje de la escena, pines vacíos y marcas según ficha.json
// ============================================================================
const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));
scene.add(colReset.buildGroup("boton_reset"));

for (const [name, info] of Object.entries(FICHA.pines)) {
  const n = new THREE.Object3D();
  n.name = "pin_" + name;
  n.position.set(...info.en);
  scene.add(n);
}

for (const [name, info] of Object.entries(FICHA.marcas)) {
  const m = new THREE.Object3D();
  m.name = name;
  m.position.set(...info.en);
  scene.add(m);
}

const outPath = join(dir, "modelo.glb");
const bytes = await exportarGLB(scene, outPath);
console.log(`arduino-uno: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
