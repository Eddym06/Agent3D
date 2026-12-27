// haas/piezas.mjs
// Materiales y piezas mecánicas procedurales para el centro de mecanizado vertical (tipo VF-2).
// Reutiliza fresadora/piezas.mjs, torno/piezas.mjs y kit-impresora.mjs.
// Unidades: mm, +Z arriba, +X derecha, frente en -Y.

import * as THREE from "three";
import {
  crearColector,
  exportarGLB,
  rectRedondeado,
  huecoRectRedondeado,
  extruirZ,
  extruirX,
  extruirY,
  revolucionZ,
  cilindro,
  cajaRedondeada,
  tuboCurvo,
  addTornilloAllen,
} from "../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";
import {
  crearMaterialesFresadora,
  addMesaRanurasT,
  addGuiaLinealHGR,
  addPatinLineal,
  addHusilloBolasEje,
  addServoMotor,
  addCadenaPortacables,
  addBridaMordaza,
  addRejillaVentilacion,
  revolucionX,
} from "../fresadora/piezas.mjs";

export {
  crearColector,
  exportarGLB,
  rectRedondeado,
  huecoRectRedondeado,
  extruirZ,
  extruirX,
  extruirY,
  revolucionZ,
  revolucionX,
  cilindro,
  cajaRedondeada,
  tuboCurvo,
  addTornilloAllen,
  addMesaRanurasT,
  addGuiaLinealHGR,
  addPatinLineal,
  addHusilloBolasEje,
  addServoMotor,
  addCadenaPortacables,
  addBridaMordaza,
  addRejillaVentilacion,
};

// ============================================================================
// Paleta de materiales: estética moderna de centro vertical industrial
// Carcasa clara y gris oscuro carbón, acento rojo oscuro discreto, sin marcas.
// ============================================================================
export function crearMaterialesHaas() {
  const base = crearMaterialesFresadora();
  const shellLight = new THREE.MeshStandardMaterial({
    name: "shellLight",
    color: 0xd2d5d7,
    roughness: 0.42,
    metalness: 0.08,
  });
  const shellCharcoal = new THREE.MeshStandardMaterial({
    name: "shellCharcoal",
    color: 0x35393f,
    roughness: 0.46,
    metalness: 0.22,
  });
  const redStripe = new THREE.MeshStandardMaterial({
    name: "redStripe",
    color: 0xa62626,
    roughness: 0.36,
    metalness: 0.12,
  });
  const windowGlass = new THREE.MeshStandardMaterial({
    name: "windowGlass",
    color: 0xdce6ee,
    roughness: 0.06,
    metalness: 0.06,
    transparent: true,
    opacity: 0.18,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
  const ledStrip = new THREE.MeshStandardMaterial({
    name: "ledStrip",
    color: 0xfafcff,
    emissive: 0xeef5ff,
    emissiveIntensity: 1.6,
    roughness: 0.2,
    metalness: 0.0,
  });

  // Consolidamos alias hacia una paleta limpia (~10 materiales reales) para
  // mantener las mallas totales muy por debajo del límite de 60.
  return {
    ...base,
    // Estructurales y carcasa
    shellLight,
    shellLightMid: shellLight,
    shellCharcoal,
    shellDark: base.darkMetal,
    headCast: base.castIron,
    // Metales unificados
    castIron: base.castIron,
    castIronDark: base.castIron,
    groundSteel: base.groundSteel,
    armAluminum: base.groundSteel,
    holderSteel: base.groundSteel,
    jawSteel: base.darkMetal,
    darkMetal: base.darkMetal,
    darkMatte: shellCharcoal,
    rubber: base.darkMetal,
    pocketNylon: shellCharcoal,
    bodyAccent: shellCharcoal,
    // Acentos y ópticos
    redStripe,
    brassNozzle: base.brassNozzle,
    tealAccent: redStripe,
    greenBtn: new THREE.MeshStandardMaterial({
      name: "greenBtn",
      color: 0x2e8546,
      roughness: 0.42,
      metalness: 0.08,
    }),
    amberCollar: base.brassNozzle,
    screenPanel: base.screenPanel,
    screenTrace: base.groundSteel,
    windowGlass,
    ledStrip,
  };
}

// ============================================================================
// Portaherramientas CAT40 real (cono 7:24 + tirante + brida en V + tuerca ER)
// Límites estrictos: z ∈ [-70, 96], x,y ∈ [-32, 32], <= 3.500 triángulos.
// La ranura en V de la brida está centrada EXACTAMENTE en z = -20.
// ============================================================================
export function addPortaherramientasCAT40(col, mats) {
  // Perfil de revolución CAT40 en coordenadas [[r, z], ...]
  // z = 0 es el plano de referencia (gauge line, r = 22.225 mm).
  // Cono 7:24: r(z) = 22.225 - z * (7/48)  (a z = 68.2 mm, r ≈ 12.28 mm).
  const bodyPts = [
    // Agujero interior inferior (desde r=7.5 en z=-70 hacia arriba)
    [7.5, -48.0],
    [7.5, -70.0],
    // Cara inferior de la tuerca ER y bisel exterior
    [18.8, -70.0],
    [21.0, -67.8],
    [21.0, -50.2],
    [19.4, -48.5],
    // Cuello cilíndrico entre tuerca y brida en V
    [19.4, -30.5],
    [22.5, -28.0],
    // Brida CAT40 inferior (z = -28..-23.5, r max 31.65 <= 32)
    [31.0, -28.0],
    [31.65, -27.2],
    [31.65, -24.2],
    // Ranura en V centrada EXACTAMENTE en z = -20 (fondo en r = 26.8 mm)
    [26.8, -20.8],
    [26.8, -19.2],
    // Brida CAT40 superior (z = -16.5..-8)
    [31.65, -15.8],
    [31.65, -9.2],
    [30.6, -8.0],
    // Escalón hacia el cono 7:24
    [23.3, -8.0],
    [22.225, 0.0],
    // Cono 7:24 hacia arriba (z = 0..68.2)
    [12.3, 68.2],
    [11.0, 68.2],
    // Tirante (pull stud / retention knob) z = 68.2..95.6
    [11.0, 71.0],
    [7.9, 71.0],
    [7.9, 78.5],
    [6.2, 79.5],
    [6.2, 85.0],
    [9.4, 88.2],
    [9.4, 93.4],
    [7.2, 95.6],
    [0.0, 95.6],
  ];
  const bodyGeo = revolucionZ(bodyPts, 28);
  col.add(mats.holderSteel, bodyGeo);

  // Tuerca oscura con 6 facetas/ranuras para distinguir giro (z = -69.5..-50.5)
  const nutBand = revolucionZ([
    [19.2, -68.8],
    [21.4, -66.8],
    [21.4, -52.2],
    [19.2, -50.2],
  ], 12);
  col.add(mats.darkMetal, nutBand);

  // Dos muescas oscuras asimétricas de chaveta en la brida CAT40 (evita pasar r=32)
  for (const s of [-1, 1]) {
    const slotW = s > 0 ? 11.2 : 13.0;
    const dog = cajaRedondeada(7.0, slotW, 14.0, 0.5, 1);
    dog.translate(s * 27.9, 0, -18.0);
    col.add(mats.darkMetal, dog);
  }

  // Anillo oscuro en el fondo del agujero central para dar profundidad
  const bore = cilindro(7.45, 7.45, 18.0, "z", 16);
  bore.translate(0, 0, -60.2);
  col.add(mats.darkMetal, bore);

  // Collarín oscuro del tirante para contraste técnico
  const studRing = cilindro(10.8, 10.8, 2.2, "z", 16);
  studRing.translate(0, 0, 69.8);
  col.add(mats.darkMetal, studRing);
}

// ============================================================================
// Funda individual del carrusel (pocket), boca hacia -Z en z = -88.
// Pivota 90° en su z = 0 para guardarse.
// Límites estrictos: z ∈ [-88, 12], x,y ∈ [-38, 38], <= 1.200 triángulos.
// ============================================================================
export function addFundaHerramienta(col, mats) {
  // Cuerpo hueco tubular-cónico de nailon técnico (boca en z=-88, fondo cerrado arriba en z=0)
  // Radio interior 24.5 mm para alojar limpiamente el cono CAT40 (r max 22.2 mm)
  const sleevePts = [
    [0.0, 0.0],
    [25.5, 0.0],
    [28.0, -3.5],
    [28.0, -73.0],
    [34.5, -75.5],
    [35.8, -77.5],
    [35.8, -86.2],
    [34.0, -88.0],
    [24.5, -88.0],
    [24.5, -76.0],
    [21.0, -10.0],
    [0.0, -10.0],
  ];
  const sleeveGeo = revolucionZ(sleevePts, 20);
  col.add(mats.pocketNylon, sleeveGeo);

  // Labio metálico protector en la boca de la funda (z = -87.8..-82.0)
  const rimPts = [
    [24.6, -87.6],
    [35.9, -87.6],
    [36.2, -85.0],
    [36.2, -82.0],
    [34.8, -82.0],
    [34.8, -85.8],
    [24.6, -85.8],
  ];
  col.add(mats.pocketNylon, revolucionZ(rimPts, 20));

  // Orejetas superiores de articulación (z = -2..11.5) que se conectan al carrusel
  for (const sy of [-1, 1]) {
    const ear = cajaRedondeada(18.0, 6.2, 13.5, 1.4, 1);
    ear.translate(0, sy * 13.5, 4.7);
    col.add(mats.pocketNylon, ear);
  }
  const pivotPin = cilindro(4.2, 4.2, 36.0, "y", 10);
  pivotPin.translate(0, 0, 5.5);
  col.add(mats.groundSteel, pivotPin);
}

// ============================================================================
// Brazo doble del cambiador SMTC en posición de agarre (alargado en X).
// Simétrico al girar 180° en Z. Garras centradas en x = ±280, y = 0, z = 0.
// Límites: z >= -14, x ∈ [-335, 335], y ∈ [-60, 60].
// ============================================================================
export function addBrazoDobleCambio(col, mats) {
  // Perfil XY del brazo mecanizado con dos bocas en C abiertas en ±Y opuestos (forma en S clásica SMTC)
  // Cada garra abraza el fondo de la ranura en V (r ≈ 26.8 mm). Dejamos r_inner = 27.6 mm (0.8 mm holgura limpia).
  const halfSpan = 280;
  const rInner = 27.6;
  const rOuter = 50.0;

  // Viga central recta simétrica entre x = -238 y x = +238
  const barProf = new THREE.Shape();
  barProf.moveTo(-244, -26);
  barProf.lineTo(-190, -34);
  barProf.lineTo(-56, -38);
  barProf.lineTo(0, -48);
  barProf.lineTo(56, -38);
  barProf.lineTo(190, -34);
  barProf.lineTo(244, -26);
  barProf.lineTo(244, 26);
  barProf.lineTo(190, 34);
  barProf.lineTo(56, 38);
  barProf.lineTo(0, 48);
  barProf.lineTo(-56, 38);
  barProf.lineTo(-190, 34);
  barProf.lineTo(-244, 26);
  barProf.closePath();

  const barGeo = extruirZ(barProf, 22.0, 1.5, 2, 10);
  barGeo.translate(0, 0, -11.0);
  col.add(mats.armAluminum, barGeo);

  // Rebajes oscuros decorativos / aligeramiento en ambas caras del brazo (simétricos)
  for (const sx of [-1, 1]) {
    const pocket = cajaRedondeada(112, 34, 24.0, 6.0, 2);
    pocket.translate(sx * 136, 0, 0);
    col.add(mats.darkMetal, pocket);

    // Perno de fijación y émbolo de retención a lo largo de la pala
    for (const px of [98, 174]) {
      const bolt = cilindro(4.2, 4.2, 25.2, "z", 12);
      bolt.translate(sx * px, 0, 0);
      col.add(mats.darkMetal, bolt);
    }
  }

  // Dos garras en C centradas en x = ±280 (rotadas 180° entre sí para abrazar al girar)
  for (const side of [-1, 1]) {
    const clawShape = new THREE.Shape();
    const startA = -Math.PI * 0.42;
    const endA = Math.PI * 0.72;
    const segs = 18;
    for (let i = 0; i <= segs; i++) {
      const a = startA + (endA - startA) * (i / segs);
      const px = Math.cos(a) * rOuter;
      const py = Math.sin(a) * rOuter;
      if (i === 0) clawShape.moveTo(px, py);
      else clawShape.lineTo(px, py);
    }
    for (let i = segs; i >= 0; i--) {
      const a = startA + (endA - startA) * (i / segs);
      clawShape.lineTo(Math.cos(a) * rInner, Math.sin(a) * rInner);
    }
    clawShape.closePath();

    const clawGeo = extruirZ(clawShape, 22.0, 1.4, 2, 12);
    clawGeo.translate(0, 0, -11.0);
    if (side < 0) clawGeo.rotateZ(Math.PI);
    clawGeo.translate(side * halfSpan, 0, 0);
    col.add(mats.armAluminum, clawGeo);

    // Uñas / pastillas oscuras de desgaste dentro de cada garra (r >= 27.3)
    const padAngle = 0.0;
    const pad = cajaRedondeada(10.0, 18.0, 15.0, 1.2, 1);
    const pr = rInner + 6.5;
    pad.translate(side * (halfSpan - Math.cos(padAngle) * pr), side * Math.sin(padAngle) * pr, 0);
    col.add(mats.darkMetal, pad);

    // Dedo/resorte de bloqueo en el dorso de la garra
    const latch = cajaRedondeada(16.0, 12.0, 12.0, 1.5, 1);
    latch.translate(side * (halfSpan + 36.0), side * 24.0, 0);
    col.add(mats.redStripe, latch);
  }

  // Cubo central reforzado y eje vertical que sube hacia el interior de changer
  // (Al bajar 115 mm en la pose 5, la cima en zLocal=195 queda en world z=1570,
  //  todavía dentro del cuerpo del cambiador que empieza en z=1532.)
  const hubBot = cilindro(46, 48, 22, "z", 28);
  hubBot.translate(0, 0, 0);
  col.add(mats.darkMetal, hubBot);

  const hubCap = cilindro(28, 32, 6, "z", 20);
  hubCap.translate(0, 0, -10.2); // z min = -13.2 >= -14
  col.add(mats.darkMetal, hubCap);

  // Eje cilíndrico rectificado (r = 26 mm, cabe holgado en el orificio r = 34 mm de changer)
  const shaft = cilindro(26, 26, 190, "z", 24);
  shaft.translate(0, 0, 105); // zLocal: 10..200 -> world: 1500..1690 (baja -115 -> 1385..1575)
  col.add(mats.groundSteel, shaft);

  // Anillo indicador / chavetero superior
  const collar = cilindro(27.5, 27.5, 8, "z", 24);
  collar.translate(0, 0, 20);
  col.add(mats.darkMetal, collar);
}

// ============================================================================
// Boquilla de refrigerante articulada cuya salida cae EXACTAMENTE en [tx, ty, tz]
// y apunta hacia [ax, ay, az].
// ============================================================================
export function addBoquillaRefrigeranteExacta(
  col,
  mats,
  { base, tip, aim, rBase = 8.0, rTip = 4.2, segCount = 5 }
) {
  const p0 = new THREE.Vector3(...base);
  const pTip = new THREE.Vector3(...tip);
  const pAim = new THREE.Vector3(...aim);
  const aimDir = pAim.clone().sub(pTip).normalize();

  // Punto de control intermedio alineado hacia atrás desde la boquilla para que el último tramo apunte EXACTO
  const mid1 = p0.clone().lerp(pTip, 0.45);
  const mid2 = pTip.clone().addScaledVector(aimDir, -24.0);
  const curve = new THREE.CatmullRomCurve3([p0, mid1, mid2, pTip]);
  const up = new THREE.Vector3(0, 1, 0);

  for (let i = 0; i < segCount; i++) {
    const t0 = i / segCount;
    const t1 = (i + 1) / segCount;
    const a = curve.getPoint(t0);
    const b = curve.getPoint(t1);
    const dir = b.clone().sub(a);
    const len = dir.length();
    const u = dir.clone().normalize();
    const r0 = rBase + (rTip * 1.35 - rBase) * t0;
    const r1 = rBase + (rTip * 1.35 - rBase) * t1;
    const q = new THREE.Quaternion().setFromUnitVectors(up, u);
    const seg = new THREE.CylinderGeometry(r1 * 1.05, r0 * 0.85, len + 2.0, 14);
    seg.applyQuaternion(q);
    const c = a.clone().lerp(b, 0.5);
    seg.translate(c.x, c.y, c.z);
    col.add(i % 2 === 0 ? mats.shellCharcoal : mats.armAluminum, seg);
  }

  // Boquilla final de latón: su cara de salida queda EXACTAMENTE en tip[] mirando a aim[]
  const nozLen = 14.0;
  const qNoz = new THREE.Quaternion().setFromUnitVectors(up, aimDir);
  const noz = new THREE.CylinderGeometry(rTip, rTip * 1.45, nozLen, 16);
  noz.applyQuaternion(qNoz);
  const cNoz = pTip.clone().addScaledVector(aimDir, -nozLen * 0.5);
  noz.translate(cNoz.x, cNoz.y, cNoz.z);
  col.add(mats.brassNozzle, noz);
}

// ============================================================================
// Sinfín helicoidal de virutas dentro de la canaleta del chip pan
// ============================================================================
export function addSinfinVirutas(
  col,
  mats,
  { xStart = -760, xEnd = 900, y = -280, z = 195, rShaft = 16, rFlight = 54, pitch = 110 }
) {
  const len = xEnd - xStart;
  const xMid = (xStart + xEnd) / 2;
  const shaft = cilindro(rShaft, rShaft, len, "x", 16);
  shaft.translate(xMid, y, z);
  col.add(mats.darkMetal, shaft);

  const turns = len / pitch;
  const segsPerTurn = 10;
  const total = Math.max(20, Math.floor(turns * segsPerTurn));
  const pts = [];
  for (let i = 0; i <= total; i++) {
    const t = i / segsPerTurn;
    const x = xStart + t * pitch;
    const a = t * Math.PI * 2;
    pts.push(new THREE.Vector3(x, y + Math.cos(a) * (rFlight * 0.78), z + Math.sin(a) * (rFlight * 0.78)));
  }
  const curve = new THREE.CatmullRomCurve3(pts);
  const spiral = new THREE.TubeGeometry(curve, total * 2, 10.5, 6, false);
  col.add(mats.castIron, spiral);
}

// ============================================================================
// Panel de control moderno en brazo articulado a la derecha (SIN texto ni logos)
// ============================================================================
export function addPanelControlBrazo(col, mats, { anchorX = 1035, anchorY = -720, anchorZ = 1680 }) {
  // Brida de anclaje al lateral derecho del panel frontal
  const basePlate = cajaRedondeada(26, 44, 150, 5.0, 2);
  basePlate.translate(anchorX, anchorY + 8, anchorZ);
  col.add(mats.shellCharcoal, basePlate);

  // Brazo pivotante horizontal + codo que lleva la consola hacia delante (-Y) y ligeramente al centro
  const pX = 1175;
  const pY = -915;
  const pZ = 1495;
  const armPts = [
    [anchorX + 6, anchorY - 4, anchorZ + 18],
    [anchorX + 95, anchorY - 68, anchorZ + 12],
    [pX, anchorY - 125, anchorZ - 18],
    [pX, pY + 55, pZ + 170],
  ];
  col.add(mats.shellCharcoal, tuboCurvo(armPts, 24, 18, 12));

  // Articulación superior de giro detrás del panel
  const joint = cilindro(30, 30, 52, "z", 18);
  joint.translate(pX, pY + 50, pZ + 140);
  col.add(mats.darkMetal, joint);

  // Colocación del cuerpo del panel orientado ligeramente hacia el operario
  const yaw = -0.34;
  const place = (g, lx = 0, ly = 0, lz = 0) => {
    g.translate(lx, ly, lz);
    g.rotateZ(yaw);
    g.translate(pX, pY, pZ);
    return g;
  };

  // Carcasa trasera/lateral redondeada (gris claro + banda oscura)
  const shellW = 300;
  const shellH = 440;
  const shellD = 78;
  const pShell = extruirY(rectRedondeado(shellW, shellH, 24), shellD, 8.0, 2, 12);
  col.add(mats.shellLight, place(pShell, 0, 14, 0));

  // Bisel frontal gris oscuro carbón
  const pBezel = extruirY(rectRedondeado(shellW - 22, shellH - 22, 16), 16, 3.0, 2, 10);
  col.add(mats.shellCharcoal, place(pBezel, 0, -24, 0));

  // Franja roja superior de acento (sin texto ni marca)
  const topStripe = cajaRedondeada(shellW - 46, 6.0, 8.0, 1.5, 1);
  col.add(mats.redStripe, place(topStripe, 0, -33.2, shellH / 2 - 26));

  // Pantalla panorámica superior de vidrio oscuro
  const scr = cajaRedondeada(236, 6.0, 162, 6.0, 2);
  col.add(mats.screenPanel, place(scr, 0, -32.2, 106));

  // Gráficos geométricos minimalistas de interfaz CNC (sin letras ni logotipos)
  const hdrBar = cajaRedondeada(222, 2.0, 12, 1.0, 1);
  col.add(mats.screenTrace, place(hdrBar, 0, -35.4, 174));
  for (let i = 0; i < 4; i++) {
    const row = cajaRedondeada(112, 2.0, 11, 1.0, 1);
    col.add(i === 0 ? mats.tealAccent : mats.screenTrace, place(row, -50, -35.4, 146 - i * 24));
  }
  const plotFrame = cajaRedondeada(82, 2.0, 86, 2.0, 1);
  col.add(mats.shellDark, place(plotFrame, 64, -35.0, 108));
  const plotLine = cajaRedondeada(56, 2.0, 5.0, 1.0, 1);
  col.add(mats.tealAccent, place(plotLine, 64, -35.8, 106));

  // Teclado numérico/membrana en matriz ordenada (sin texto)
  for (let r = 0; r < 5; r++) {
    for (let c = 0; c < 6; c++) {
      const btn = cajaRedondeada(22, 7.0, 18, 2.0, 1);
      const isAccent = (r === 0 && c < 2) || (r === 4 && c === 5);
      col.add(
        isAccent ? mats.shellLightMid : mats.shellDark,
        place(btn, -98 + c * 28, -33.0, -6 - r * 26)
      );
    }
  }

  // Rueda MPG / volante de jog grande a la derecha
  const dialBase = cilindro(36, 38, 12, "y", 24);
  col.add(mats.darkMetal, place(dialBase, 92, -34.0, -48));
  const dialKnob = cilindro(31, 31, 10, "y", 24);
  col.add(mats.groundSteel, place(dialKnob, 92, -41.0, -48));
  const dialCap = cilindro(24, 24, 4, "y", 20);
  col.add(mats.shellCharcoal, place(dialCap, 92, -46.0, -48));

  // Dos potenciómetros pequeños de avance / husillo
  for (const ox of [72, 112]) {
    const pot = cilindro(10, 11, 14, "y", 16);
    col.add(mats.darkMetal, place(pot, ox, -38.0, -108));
  }

  // Botón verde de arranque (Cycle Start) y rojo de parada (Feed Hold)
  const startBtn = cajaRedondeada(34, 9.0, 26, 3.0, 1);
  col.add(mats.greenBtn, place(startBtn, -96, -34.0, -166));
  const holdBtn = cajaRedondeada(34, 9.0, 26, 3.0, 1);
  col.add(mats.redStripe, place(holdBtn, -48, -34.0, -166));

  // Seta roja de parada de emergencia con collar ámbar
  const eCollar = cilindro(24, 24, 6, "y", 20);
  col.add(mats.amberCollar, place(eCollar, 24, -33.0, -166));
  const eStem = cilindro(11, 11, 14, "y", 16);
  col.add(mats.darkMetal, place(eStem, 24, -40.0, -166));
  const eHead = cilindro(21, 17, 12, "y", 20);
  col.add(mats.redStripe, place(eHead, 24, -49.0, -166));

  // Tapa trasera del panel de control (vista trasera 3/4)
  const rearBox = cajaRedondeada(180, 28, 260, 10.0, 2);
  col.add(mats.shellCharcoal, place(rearBox, 0, 56, 20));
  for (const rz of [-40, -24, -8, 8, 24]) {
    const slat = cajaRedondeada(140, 6.0, 6.0, 1.0, 1);
    col.add(mats.shellDark, place(slat, 0, 70, rz));
  }

  // Barra lateral de sujeción bajo la pantalla
  const grip = tuboCurvo(
    [
      [-120, -40, -220],
      [-120, -68, -220],
      [120, -68, -220],
      [120, -40, -220],
    ],
    8.5,
    18,
    10
  );
  col.add(mats.groundSteel, place(grip, 0, 0, 0));
}
