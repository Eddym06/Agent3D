// haas/piezas.mjs
// Materiales y piezas mecánicas procedurales para el centro de mecanizado vertical (tipo VF-2 actual).
// Reutiliza fresadora/piezas.mjs y kit-impresora.mjs.
// Sin marcas, logotipos ni texto. Unidades: mm, +Z arriba, +X derecha, frente en -Y.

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
// Texturas PBR reales (normalMap + roughnessMap 256×256) generadas en memoria
// para dar grano real de acero rectificado, fundición, chapa pintada y pavonado.
// ============================================================================
function hash2d(x, y) {
  let n = Math.imul(x, 374761393) + Math.imul(y, 668265263);
  n = Math.imul(n ^ (n >>> 13), 1274126177);
  return ((n ^ (n >>> 16)) >>> 0) / 4294967295;
}

function makeNormalFromHeight(h, size, strength = 2.0) {
  const data = new Uint8Array(size * size * 4);
  const at = (x, y) => h[((y + size) % size) * size + ((x + size) % size)];
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const dx = (at(x + 1, y) - at(x - 1, y)) * strength;
      const dy = (at(x, y + 1) - at(x, y - 1)) * strength;
      const inv = 1 / Math.hypot(dx, dy, 1);
      const i = (y * size + x) * 4;
      data[i] = Math.round((-dx * inv * 0.5 + 0.5) * 255);
      data[i + 1] = Math.round((-dy * inv * 0.5 + 0.5) * 255);
      data[i + 2] = Math.round((inv * 0.5 + 0.5) * 255);
      data[i + 3] = 255;
    }
  }
  const tex = new THREE.DataTexture(data, size, size, THREE.RGBAFormat);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.needsUpdate = true;
  return tex;
}

function makeRoughTex(vals, size) {
  const data = new Uint8Array(size * size * 4);
  for (let i = 0; i < size * size; i++) {
    const v = Math.max(20, Math.min(245, Math.round(vals[i] * 255)));
    data[i * 4] = data[i * 4 + 1] = data[i * 4 + 2] = v;
    data[i * 4 + 3] = 255;
  }
  const tex = new THREE.DataTexture(data, size, size, THREE.RGBAFormat);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.needsUpdate = true;
  return tex;
}

function blur2D(src, size, rx = 1, ry = 1) {
  const out = new Float32Array(size * size);
  const count = (2 * rx + 1) * (2 * ry + 1);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      let sum = 0;
      for (let dy = -ry; dy <= ry; dy++) {
        const yy = ((y + dy + size) % size) * size;
        for (let dx = -rx; dx <= rx; dx++) sum += src[yy + ((x + dx + size) % size)];
      }
      out[y * size + x] = sum / count;
    }
  }
  return out;
}

function buildPBRTextures() {
  const S = 256;
  // 1. Acero rectificado / cepillado fino direccional (sin grano ruidoso, solo trazos suaves de rectificadora)
  let hSteel = new Float32Array(S * S);
  let rSteel = new Float32Array(S * S);
  for (let y = 0; y < S; y++) {
    const band = (hash2d(11, y) - 0.5) * 0.32 + (hash2d(3, y >> 2) - 0.5) * 0.20;
    for (let x = 0; x < S; x++) {
      const streak = (hash2d(x >> 4, y) - 0.5) * 0.14;
      const idx = y * S + x;
      hSteel[idx] = 0.5 + band + streak;
      rSteel[idx] = 0.20 + band * 0.14 + streak * 0.10;
    }
  }
  hSteel = blur2D(hSteel, S, 4, 0);
  rSteel = blur2D(rSteel, S, 4, 0);
  const steelNormal = makeNormalFromHeight(hSteel, S, 0.45);
  const steelRough = makeRoughTex(rSteel, S);
  steelNormal.repeat.set(3, 3);
  steelRough.repeat.set(3, 3);

  // 2. Fundición y pintura polvo gris carbón (piel de naranja suave y limpia, sin ruido de píxel)
  let hCast = new Float32Array(S * S);
  let rCast = new Float32Array(S * S);
  for (let y = 0; y < S; y++) {
    for (let x = 0; x < S; x++) {
      const n1 = hash2d(x >> 1, y >> 1);
      const n2 = hash2d((x + 19) >> 2, (y + 37) >> 2);
      const n3 = hash2d((x + 53) >> 4, (y + 29) >> 4);
      const g = n1 * 0.35 + n2 * 0.40 + n3 * 0.25;
      const idx = y * S + x;
      hCast[idx] = g;
      rCast[idx] = 0.44 + (g - 0.5) * 0.12;
    }
  }
  hCast = blur2D(blur2D(hCast, S, 1, 1), S, 1, 1);
  rCast = blur2D(rCast, S, 2, 2);
  const castNormal = makeNormalFromHeight(hCast, S, 0.55);
  const castRough = makeRoughTex(rCast, S);
  castNormal.repeat.set(4, 4);
  castRough.repeat.set(4, 4);

  // 3. Chapa pintada satinada (muy fina y sedosa)
  let hPaint = new Float32Array(S * S);
  let rPaint = new Float32Array(S * S);
  for (let y = 0; y < S; y++) {
    for (let x = 0; x < S; x++) {
      const n1 = hash2d(x >> 2, y >> 2);
      const n2 = hash2d((x + 41) >> 4, (y + 13) >> 4);
      const g = n1 * 0.55 + n2 * 0.45;
      const idx = y * S + x;
      hPaint[idx] = g;
      rPaint[idx] = 0.30 + (g - 0.5) * 0.08;
    }
  }
  hPaint = blur2D(blur2D(hPaint, S, 2, 2), S, 1, 1);
  rPaint = blur2D(rPaint, S, 2, 2);
  const paintNormal = makeNormalFromHeight(hPaint, S, 0.25);
  const paintRough = makeRoughTex(rPaint, S);
  paintNormal.repeat.set(3, 3);
  paintRough.repeat.set(3, 3);

  return { steelNormal, steelRough, castNormal, castRough, paintNormal, paintRough };
}

// ============================================================================
// Paleta de materiales VF-2 actual (2020+) con mapas PBR reales suaves
// Consolidada a 12 materiales reales para mantener el total de mallas <= 60.
// ============================================================================
export function crearMaterialesHaas() {
  const base = crearMaterialesFresadora();
  const tex = buildPBRTextures();

  const shellLight = new THREE.MeshStandardMaterial({
    name: "shellLight",
    color: 0xd5dade,
    roughness: 0.92,
    roughnessMap: tex.paintRough,
    normalMap: tex.paintNormal,
    normalScale: new THREE.Vector2(0.08, 0.08),
    metalness: 0.14,
  });
  const shellCharcoal = new THREE.MeshStandardMaterial({
    name: "shellCharcoal",
    color: 0x2c3138,
    roughness: 0.94,
    roughnessMap: tex.castRough,
    normalMap: tex.castNormal,
    normalScale: new THREE.Vector2(0.11, 0.11),
    metalness: 0.28,
  });
  const redStripe = new THREE.MeshStandardMaterial({
    name: "redStripe",
    color: 0xb82424,
    roughness: 0.30,
    metalness: 0.14,
  });
  const greenBtn = new THREE.MeshStandardMaterial({
    name: "greenBtn",
    color: 0x268545,
    roughness: 0.36,
    metalness: 0.08,
  });
  const windowGlass = new THREE.MeshStandardMaterial({
    name: "windowGlass",
    color: 0xdce8f0,
    roughness: 0.05,
    metalness: 0.08,
    transparent: true,
    opacity: 0.14,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
  const ledStrip = new THREE.MeshStandardMaterial({
    name: "ledStrip",
    color: 0xfafcff,
    emissive: 0xf2f7ff,
    emissiveIntensity: 2.4,
    roughness: 0.16,
    metalness: 0.0,
  });
  const coolantHose = new THREE.MeshStandardMaterial({
    name: "coolantHose",
    color: 0x154b7a,
    roughness: 0.28,
    metalness: 0.06,
  });
  const nozzleOrange = new THREE.MeshStandardMaterial({
    name: "nozzleOrange",
    color: 0xe27714,
    roughness: 0.28,
    metalness: 0.10,
  });

  // Acero rectificado, pavonado y fundición con micro-relieve sutil y limpio
  base.groundSteel.color.setHex(0xcdd3d9);
  base.groundSteel.roughness = 0.95;
  base.groundSteel.roughnessMap = tex.steelRough;
  base.groundSteel.normalMap = tex.steelNormal;
  base.groundSteel.normalScale = new THREE.Vector2(0.09, 0.09);
  base.groundSteel.metalness = 0.92;

  base.darkMetal.color.setHex(0x202429);
  base.darkMetal.roughness = 0.85;
  base.darkMetal.roughnessMap = tex.steelRough;
  base.darkMetal.normalMap = tex.steelNormal;
  base.darkMetal.normalScale = new THREE.Vector2(0.06, 0.06);
  base.darkMetal.metalness = 0.72;

  base.castIron.color.setHex(0x363b42);
  base.castIron.roughness = 1.0;
  base.castIron.roughnessMap = tex.castRough;
  base.castIron.normalMap = tex.castNormal;
  base.castIron.normalScale = new THREE.Vector2(0.18, 0.18);
  base.castIron.metalness = 0.40;

  return {
    ...base,
    shellLight,
    shellLightMid: shellLight,
    shellCharcoal,
    shellDark: base.darkMetal,
    headCast: base.castIron,
    castIron: base.castIron,
    castIronDark: base.castIron,
    groundSteel: base.groundSteel,
    armAluminum: base.groundSteel,
    holderSteel: base.groundSteel,
    jawSteel: base.darkMetal,
    darkMetal: base.darkMetal,
    darkMatte: shellCharcoal,
    rubber: base.darkMetal,
    bodyAccent: shellCharcoal,
    tealAccent: shellCharcoal,
    redStripe,
    brassNozzle: nozzleOrange,
    amberCollar: nozzleOrange,
    greenBtn,
    screenPanel: base.screenPanel,
    screenTrace: base.groundSteel,
    windowGlass,
    ledStrip,
    coolantHose,
  };
}

// ============================================================================
// Tornillo Allen con cabeza cilíndrica biselada y hueco hexagonal REAL visible
// ============================================================================
export function addTornilloHueco(col, mats, x, y, z, axis = "z", r = 4.2, h = 4.2, dir = 1) {
  const head = cilindro(r, r * 0.96, h, axis, 12);
  const sock = cilindro(r * 0.56, r * 0.56, h * 0.55, axis, 6);
  const off = dir * (h * 0.5);
  const sOff = dir * (h * 0.78);
  if (axis === "z") {
    head.translate(x, y, z + off);
    sock.translate(x, y, z + sOff);
  } else if (axis === "y") {
    head.translate(x, y + off, z);
    sock.translate(x, y + sOff, z);
  } else {
    head.translate(x + off, y, z);
    sock.translate(x + sOff, y, z);
  }
  col.add(mats.darkMetal, head);
  col.add(mats.castIron, sock);
}

// ============================================================================
// Portaherramientas CAT40 real (cono 7:24 + tirante + brida en V + tuerca ER)
// Límites estrictos: z ∈ [-70, 96], x,y ∈ [-32, 32], <= 3.500 triángulos.
// La ranura en V de la brida está centrada EXACTAMENTE en z = -20.
// ============================================================================
export function addPortaherramientasCAT40(col, mats) {
  const bodyPts = [
    [7.5, -48.0],
    [7.5, -70.0],
    [18.8, -70.0],
    [21.0, -67.8],
    [21.0, -50.2],
    [19.4, -48.5],
    [19.4, -30.5],
    [22.5, -28.0],
    [31.0, -28.0],
    [31.65, -27.2],
    [31.65, -24.2],
    [26.8, -20.8],
    [26.8, -19.2],
    [31.65, -15.8],
    [31.65, -9.2],
    [30.6, -8.0],
    [23.3, -8.0],
    [22.225, 0.0],
    [12.3, 68.2],
    [11.0, 68.2],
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

  const nutBand = revolucionZ([
    [19.2, -68.8],
    [21.4, -66.8],
    [21.4, -52.2],
    [19.2, -50.2],
  ], 12);
  col.add(mats.darkMetal, nutBand);

  for (const s of [-1, 1]) {
    const slotW = s > 0 ? 11.2 : 13.0;
    const dog = cajaRedondeada(7.0, slotW, 14.0, 0.5, 1);
    dog.translate(s * 27.9, 0, -18.0);
    col.add(mats.darkMetal, dog);
  }

  const bore = cilindro(7.45, 7.45, 18.0, "z", 16);
  bore.translate(0, 0, -60.2);
  col.add(mats.darkMetal, bore);

  const studRing = cilindro(10.8, 10.8, 2.2, "z", 16);
  studRing.translate(0, 0, 69.8);
  col.add(mats.darkMetal, studRing);
}

// ============================================================================
// Carrusel paraguas horizontal de 20 herramientas (tipo VF-2 estándar)
// Eje vertical Z. Local z = 0 es la línea de calibre del cono.
// Contrato:
// - 20 horquillas en radio 290 mm, la #0 en +X, abiertas hacia fuera.
// - Abrazan la ranura en V (z = -20, fondo r = 26.8 mm) sin atravesar holder.
// - A más de 95 mm del eje, NADA por encima de z = -5.
// - Límites: x,y ∈ [-322, 322], z ∈ [-110, 330].
// ============================================================================
export function addCarruselParaguas20(col, mats, { radius = 290, pockets = 20 } = {}) {
  // 1. Plato principal de aluminio mecanizado (r <= 253 para librar holgadamente el cono y la brida en r=290±32)
  // Espesor z ∈ [-16.5, -6.5] -> estrictamente <= -5!
  const platePts = [
    [48.0, -16.5],
    [248.0, -16.5],
    [252.0, -14.5],
    [252.0, -8.5],
    [248.0, -6.5],
    [136.0, -6.5],
    [132.0, -8.5],
    [94.0, -8.5],
    [94.0, -6.5],
    [48.0, -6.5],
  ];
  col.add(mats.groundSteel, revolucionZ(platePts, 60));

  // 2. Anillo cilíndrico negro característico debajo del centro con brida mecanizada y 8 tornillos
  const lowerRingPts = [
    [92.0, -56.0],
    [108.0, -56.0],
    [112.0, -52.5],
    [112.0, -21.0],
    [118.0, -19.0],
    [118.0, -16.5],
    [92.0, -16.5],
  ];
  col.add(mats.darkMetal, revolucionZ(lowerRingPts, 40));

  // Cubo inferior con pista interior y 8 pernos Allen alrededor de r = 68
  const centerDisk = cilindro(88, 90, 9, "z", 32);
  centerDisk.translate(0, 0, -20.5);
  col.add(mats.shellCharcoal, centerDisk);
  const innerCap = cilindro(46, 48, 12, "z", 24);
  innerCap.translate(0, 0, -24.0);
  col.add(mats.groundSteel, innerCap);
  for (let i = 0; i < 8; i++) {
    const a = (i * Math.PI * 2) / 8;
    const b = cilindro(4.8, 4.8, 6.0, "z", 8);
    b.translate(Math.cos(a) * 68, Math.sin(a) * 68, -26.5);
    col.add(mats.darkMetal, b);
    // Ventanas / aligeramientos mecanizados oscuros en el plato de aluminio (r = 142, z = -17.2)
    const pock = cajaRedondeada(42, 24, 3.2, 4.0, 1);
    pock.rotateZ(a + Math.PI / 8);
    pock.translate(Math.cos(a + Math.PI / 8) * 142, Math.sin(a + Math.PI / 8) * 142, -16.2);
    col.add(mats.darkMetal, pock);
  }

  // 3. Cubo central superior (r <= 88 < 95!) que acopla hacia arriba con shuttle
  const hubPts = [
    [0.0, -6.5],
    [86.0, -6.5],
    [86.0, 8.0],
    [68.0, 12.0],
    [68.0, 26.0],
    [42.0, 30.0],
    [42.0, 84.0],
    [36.0, 88.0],
    [0.0, 88.0],
  ];
  col.add(mats.darkMetal, revolucionZ(hubPts, 28));

  // Anillo protector / pista de resortes en el plato (r = 166..182, z = -16.8..-6.0 -> bajo z=-5)
  const springRing = revolucionZ([
    [164.0, -6.5],
    [176.0, -6.5],
    [176.0, -16.8],
    [164.0, -16.8],
  ], 40);
  col.add(mats.shellCharcoal, springRing);

  // 4. Veinte horquillas extractoras radiales en r = 290, #0 en +X, abiertas hacia +X (radialmente hacia fuera)
  // Ranura en V de holder: z = -20, fondo r = 26.8 mm (z=-20.8..-19.2), se ensancha a r=31.65 en z=-24.2 y -15.8.
  // Arco interior en U de radio uniforme 33.0 mm (libra holgado la brida 31.65 y el bloque dog 31.4)
  const rIn = 33.0;
  const rOut = 39.5;
  const forkShape = new THREE.Shape();
  // En coords locales de la horquilla: (0,0) = eje de la herramienta, +X = hacia fuera del carrusel
  forkShape.moveTo(22.0, rOut);
  forkShape.lineTo(-42.0, 36.0);
  forkShape.lineTo(-46.0, 22.0);
  forkShape.lineTo(-46.0, -22.0);
  forkShape.lineTo(-42.0, -36.0);
  forkShape.lineTo(22.0, -rOut);
  forkShape.lineTo(26.5, -36.0);
  forkShape.lineTo(22.0, -rIn);
  forkShape.lineTo(0.0, -rIn);
  const segs = 16;
  for (let i = 0; i <= segs; i++) {
    const a = -Math.PI * 0.5 + (Math.PI * i) / segs;
    const ang = Math.PI - a;
    forkShape.lineTo(Math.cos(ang) * rIn, Math.sin(ang) * rIn);
  }
  forkShape.lineTo(22.0, rIn);
  forkShape.lineTo(26.5, 36.0);
  forkShape.closePath();

  const forkBaseGeo = extruirZ(forkShape, 2.2, 0.2, 1, 8);
  forkBaseGeo.translate(0, 0, -21.1); // z ∈ [-21.3, -18.7] centrado en z = -20

  // Geometría del brazo conector superior entre el plato (r=240) y el dorso de la horquilla (r=246)
  // Se mantiene en z ∈ [-16.5, -7.5] (estrictamente <= -5)
  const clampGeo = cajaRedondeada(26, 26, 9.0, 1.5, 1);
  // Muelle helicoidal / émbolo de retención radial bajo el plato (r=182..236, z=-19)
  const springGeo = cilindro(4.8, 4.8, 42, "x", 8);
  const springCoilGeo = cilindro(6.4, 6.4, 4.5, "x", 8);
  const rollerGeo = cilindro(5.2, 5.2, 6.5, "z", 10);

  for (let i = 0; i < pockets; i++) {
    const a = (i * Math.PI * 2) / pockets;
    const fx = Math.cos(a) * radius;
    const fy = Math.sin(a) * radius;

    const fg = forkBaseGeo.clone();
    fg.rotateZ(a);
    fg.translate(fx, fy, 0);
    col.add(mats.groundSteel, fg);

    // Soporte oscuro atornillado en la cola de la horquilla (r = 238, z = -12.0..-21.0)
    const cg = clampGeo.clone();
    cg.rotateZ(a);
    cg.translate(Math.cos(a) * 238, Math.sin(a) * 238, -12.0);
    col.add(mats.darkMetal, cg);

    // Rodillo/émbolo de acero brillante en la entrada del muelle de cada horquilla
    const rg = rollerGeo.clone();
    rg.translate(Math.cos(a) * 249, Math.sin(a) * 249, -19.5);
    col.add(mats.groundSteel, rg);

    // Varilla + espiras de muelle visibles bajo el plato (cada 2 huecos para mantener tris bajos)
    if (i % 2 === 0) {
      const sg = springGeo.clone();
      sg.rotateZ(a);
      sg.translate(Math.cos(a) * 204, Math.sin(a) * 204, -19.0);
      col.add(mats.darkMetal, sg);
      for (const dr of [190, 200, 210, 220]) {
        const sc = springCoilGeo.clone();
        sc.rotateZ(a);
        sc.translate(Math.cos(a) * dr, Math.sin(a) * dr, -19.0);
        col.add(mats.groundSteel, sc);
      }
    }

    // Dos pernos de horquilla + nervio radial bajo el plato
    const b1 = cilindro(3.6, 3.6, 4.8, "z", 6);
    b1.translate(Math.cos(a) * 244 + Math.sin(a) * 9, Math.sin(a) * 244 - Math.cos(a) * 9, -23.0);
    col.add(mats.darkMetal, b1);
    const b2 = cilindro(3.6, 3.6, 4.8, "z", 6);
    b2.translate(Math.cos(a) * 244 - Math.sin(a) * 9, Math.sin(a) * 244 + Math.cos(a) * 9, -23.0);
    col.add(mats.darkMetal, b2);

    if (i % 2 === 1) {
      const rib = cajaRedondeada(116, 6.5, 5.5, 1.0, 1);
      rib.rotateZ(a);
      rib.translate(Math.cos(a) * 172, Math.sin(a) * 172, -19.0);
      col.add(mats.shellCharcoal, rib);
    }
  }
}

// ============================================================================
// Cubierta telescópica de acero inoxidable (láminas escalonadas + rascadores oscuros)
// ============================================================================
export function addCubiertaTelescopicaZ(
  col,
  mats,
  { cx = 0, frontY = 408, width = 380, zBot = 820, zTop = 2120, leaves = 10 }
) {
  const hTotal = zTop - zBot;
  const leafH = hTotal / leaves;
  for (let i = 0; i < leaves; i++) {
    const z0 = zBot + i * leafH;
    const stepY = frontY - (leaves - 1 - i) * 1.4;
    const plate = cajaRedondeada(width, 5.5, leafH + 8, 1.2, 1);
    plate.translate(cx, stepY, z0 + leafH * 0.5);
    col.add(mats.groundSteel, plate);

    // Labio / rascador negro fino en el borde superior de cada lámina
    const wiper = cajaRedondeada(width + 3, 7.5, 4.2, 0.6, 1);
    wiper.translate(cx, stepY - 1.4, z0 + leafH);
    col.add(mats.darkMetal, wiper);
  }
  // Marcos laterales verticales de chapa oscura con tornillos
  for (const sx of [-1, 1]) {
    const trim = cajaRedondeada(18, 30, hTotal + 16, 2, 1);
    trim.translate(cx + sx * (width * 0.5 + 8), frontY + 4, zBot + hTotal * 0.5);
    col.add(mats.shellCharcoal, trim);
    for (let k = 0; k < 5; k++) {
      const bz = zBot + 70 + (k * (hTotal - 140)) / 4;
      const bolt = cilindro(3.8, 3.8, 4.0, "y", 6);
      bolt.translate(cx + sx * (width * 0.5 + 8), frontY - 11, bz);
      col.add(mats.darkMetal, bolt);
    }
  }
}

// ============================================================================
// Cubierta telescópica horizontal en Y (tapa guías y husillo de bolas Y bajo la mesa)
// Se mantiene estrictamente por debajo de zMax (z = 688) para no chocar nunca con saddle.
// ============================================================================
export function addCubiertaTelescopicaY(
  col,
  mats,
  { yStart = -418, yEnd = 385, width = 650, zTop = 684, leaves = 6 }
) {
  const span = yEnd - yStart;
  const leafL = span / leaves;
  for (let i = 0; i < leaves; i++) {
    const y0 = yStart + i * leafL;
    const stepZ = zTop - (i % 2) * 1.6 - Math.abs(i - (leaves - 1) * 0.5) * 1.0;
    const plate = cajaRedondeada(width, leafL + 6, 5.5, 1.0, 1);
    plate.translate(0, y0 + leafL * 0.5, stepZ - 2.8);
    col.add(mats.groundSteel, plate);

    if (i < leaves - 1) {
      const wiper = cajaRedondeada(width + 2, 5.0, 4.0, 0.5, 1);
      wiper.translate(0, y0 + leafL, stepZ - 0.6);
      col.add(mats.darkMetal, wiper);
    }
  }
  // Faldones laterales inclinados de acero cerrando los lados de la bancada Y
  for (const sx of [-1, 1]) {
    const skirt = cajaRedondeada(10, span, 44, 1.5, 1);
    skirt.translate(sx * (width * 0.5 + 2), (yStart + yEnd) * 0.5, zTop - 24);
    col.add(mats.shellCharcoal, skirt);
  }
}

export function addCubiertaTelescopicaX(
  col,
  mats,
  { xStart, xEnd, cy = 0, zBase = 710, depthY = 460, leaves = 4 }
) {
  const dir = xEnd >= xStart ? 1 : -1;
  const span = Math.abs(xEnd - xStart);
  const leafW = span / leaves;
  for (let i = 0; i < leaves; i++) {
    const lx = xStart + dir * (i + 0.5) * leafW;
    const lz = zBase + (leaves - 1 - i) * 5.0;
    const plate = cajaRedondeada(leafW + 10, depthY, 12, 1.5, 1);
    plate.translate(lx, cy, lz);
    col.add(mats.shellCharcoal, plate);

    const wiper = cajaRedondeada(6, depthY + 4, 14, 0.8, 1);
    wiper.translate(lx + dir * (leafW * 0.5), cy, lz + 2);
    col.add(mats.darkMetal, wiper);
  }
}

// ============================================================================
// Boquilla de refrigerante articulada tipo Loc-Line de perfil acampanado real:
// racor hexagonal + llave de paso con maneta + 12 eslabones perfilados por
// revolución (cintura estrecha + campana redondeada) + boquilla naranja exacta.
// ============================================================================
export function addBoquillaRefrigeranteExacta(
  col,
  mats,
  { base, tip, aim, rBase = 6.4, rTip = 3.5, segCount = 12 }
) {
  const p0 = new THREE.Vector3(...base);
  const pTip = new THREE.Vector3(...tip);
  const pAim = new THREE.Vector3(...aim);
  const aimDir = pAim.clone().sub(pTip).normalize();

  // 1. Racor hexagonal de acero + cuerpo de válvula de bola + maneta lateral (en z >= 112)
  const hexFit = cilindro(7.4, 7.4, 9.5, "z", 6);
  hexFit.translate(p0.x, p0.y, p0.z + 4.5);
  col.add(mats.groundSteel, hexFit);
  const valveBody = cilindro(6.0, 6.2, 9.0, "z", 12);
  valveBody.translate(p0.x, p0.y, p0.z - 2.5);
  col.add(mats.darkMetal, valveBody);
  // Maneta naranja de cierre en la válvula orientada hacia fuera
  const radDir = new THREE.Vector3(p0.x, p0.y, 0).normalize();
  const handle = cajaRedondeada(12.0, 3.2, 4.5, 0.8, 1);
  handle.rotateZ(Math.atan2(radDir.y, radDir.x));
  handle.translate(p0.x + radDir.x * 8.5, p0.y + radDir.y * 8.5, p0.z - 2.0);
  col.add(mats.brassNozzle, handle);

  // 2. Curva suave de cuello de cisne desde la válvula hasta la entrada de la boquilla
  const nozLen = 15.0;
  const pNozBase = pTip.clone().addScaledVector(aimDir, -nozLen);
  const mid1 = new THREE.Vector3(
    p0.x * 0.95 + pNozBase.x * 0.05,
    p0.y * 0.95 + pNozBase.y * 0.05,
    p0.z * 0.60 + pNozBase.z * 0.40
  );
  const mid2 = pNozBase.clone().addScaledVector(aimDir, -20.0);
  const curve = new THREE.CatmullRomCurve3([p0.clone().add(new THREE.Vector3(0, 0, -6)), mid1, mid2, pNozBase]);
  const upZ = new THREE.Vector3(0, 0, 1);

  // 3. Eslabones Loc-Line reales (perfil torneado: rótula inferior + cintura + campana)
  for (let i = 0; i < segCount; i++) {
    const t0 = i / segCount;
    const t1 = (i + 1) / segCount;
    const a = curve.getPoint(t0);
    const b = curve.getPoint(t1);
    const dir = b.clone().sub(a);
    const len = dir.length();
    const u = dir.clone().normalize();
    const r = rBase + (rTip * 1.48 - rBase) * ((t0 + t1) * 0.5);
    const q = new THREE.Quaternion().setFromUnitVectors(upZ, u);

    const linkGeo = revolucionZ(
      [
        [r * 0.68, -len * 0.12],
        [r * 0.82, len * 0.08],
        [r * 0.72, len * 0.28],
        [r * 1.02, len * 0.62],
        [r * 1.12, len * 0.82],
        [r * 1.04, len * 1.04],
        [r * 0.76, len * 1.08],
      ],
      10
    );
    linkGeo.applyQuaternion(q);
    linkGeo.translate(a.x, a.y, a.z);
    col.add(mats.coolantHose, linkGeo);
  }

  // 4. Boquilla final naranja Loc-Line perfilada acabando EXACTAMENTE en pTip
  const qNoz = new THREE.Quaternion().setFromUnitVectors(upZ, aimDir);
  const nozGeo = revolucionZ(
    [
      [rTip * 1.45, -nozLen],
      [rTip * 1.62, -nozLen * 0.78],
      [rTip * 1.25, -nozLen * 0.45],
      [rTip * 1.04, -1.8],
      [rTip * 0.92, 0.0],
      [rTip * 0.56, 0.0],
      [rTip * 0.56, -3.0],
    ],
    12
  );
  nozGeo.applyQuaternion(qNoz);
  nozGeo.translate(pTip.x, pTip.y, pTip.z);
  col.add(mats.brassNozzle, nozGeo);

  // Orificio interior oscuro en la boca de la boquilla
  const bore = cilindro(rTip * 0.54, rTip * 0.54, 2.0, "z", 10);
  bore.applyQuaternion(qNoz);
  const cBore = pTip.clone().addScaledVector(aimDir, -1.0);
  bore.translate(cBore.x, cBore.y, cBore.z);
  col.add(mats.darkMetal, bore);
}

// ============================================================================
// Sinfín helicoidal de virutas
// ============================================================================
export function addSinfinVirutas(
  col,
  mats,
  { xStart = -880, xEnd = 680, y = -290, z = 195, rShaft = 16, rFlight = 50, pitch = 115 }
) {
  const len = xEnd - xStart;
  const xMid = (xStart + xEnd) / 2;
  const shaft = cilindro(rShaft, rShaft, len, "x", 14);
  shaft.translate(xMid, y, z);
  col.add(mats.darkMetal, shaft);

  const turns = len / pitch;
  const segsPerTurn = 9;
  const total = Math.max(18, Math.floor(turns * segsPerTurn));
  const pts = [];
  for (let i = 0; i <= total; i++) {
    const t = i / segsPerTurn;
    const x = xStart + t * pitch;
    const a = t * Math.PI * 2;
    pts.push(new THREE.Vector3(x, y + Math.cos(a) * (rFlight * 0.78), z + Math.sin(a) * (rFlight * 0.78)));
  }
  const curve = new THREE.CatmullRomCurve3(pts);
  const spiral = new THREE.TubeGeometry(curve, total * 2, 9.5, 6, false);
  col.add(mats.castIron, spiral);
}

// ============================================================================
// Panel de control estilo VF-2 actual (NGC) montado SOBRE LA CARA DEL ALA DERECHA
// (x ≈ 560..1010, z ≈ 1000..1750, inclinado ligeramente hacia el operario).
// Sin marca, logotipo ni texto.
// ============================================================================
export function addPanelControlNGC(col, mats, { centerX = 785, frontY = -936, centerZ = 1390 } = {}) {
  const yaw = -0.10;
  const place = (g, lx = 0, ly = 0, lz = 0) => {
    g.translate(lx, ly, lz);
    g.rotateZ(yaw);
    g.translate(centerX, frontY, centerZ);
    return g;
  };

  // Carcasa principal integrada a la cara del ala derecha
  const shellW = 446;
  const shellH = 660;
  const shellD = 94;
  const pShell = extruirY(rectRedondeado(shellW, shellH, 14), shellD, 5.0, 2, 10);
  col.add(mats.shellLight, place(pShell, 0, -40, 20));

  // Brazo/respaldo oscuro sólido que pega el panel inclinado a la chapa del ala
  const backMount = cajaRedondeada(410, 46, 610, 10, 2);
  backMount.translate(centerX, frontY + 12, centerZ + 18);
  col.add(mats.shellCharcoal, backMount);

  // Placa frontal de acero inoxidable cepillado
  const face = cajaRedondeada(shellW - 18, 12, shellH - 24, 7, 2);
  col.add(mats.groundSteel, place(face, 0, -88, 22));

  // Franja roja fina superior de acento (sin rectángulo grueso ni logo)
  const accent = cajaRedondeada(shellW - 44, 3, 7, 1, 1);
  col.add(mats.redStripe, place(accent, 0, -95.2, 326));

  // --- Columna izquierda de mandos (2 botones, seta sobre amarillo, volante, 2 botones) ---
  const colX = -152;
  // Power On (verde) / Power Off (rojo)
  const pwrOn = cilindro(13, 14, 11, "y", 16);
  col.add(mats.greenBtn, place(pwrOn, colX - 24, -98, 240));
  const pwrOff = cilindro(13, 14, 11, "y", 16);
  col.add(mats.redStripe, place(pwrOff, colX + 24, -98, 240));

  // Seta roja de emergencia con collar amarillo grande
  const eCollar = cilindro(31, 31, 7, "y", 20);
  col.add(mats.amberCollar, place(eCollar, colX, -96, 146));
  const eStem = cilindro(11, 11, 14, "y", 16);
  col.add(mats.darkMetal, place(eStem, colX, -103, 146));
  const eHead = cilindro(22, 18, 13, "y", 20);
  col.add(mats.redStripe, place(eHead, colX, -111, 146));

  // Volante MPG (Handle Jog) plateado
  const dialBase = cilindro(38, 40, 12, "y", 24);
  col.add(mats.darkMetal, place(dialBase, colX, -99, 24));
  const dialKnob = cilindro(33, 33, 12, "y", 24);
  col.add(mats.groundSteel, place(dialKnob, colX, -107, 24));
  const dialCrank = cilindro(6, 6, 18, "y", 12);
  col.add(mats.darkMetal, place(dialCrank, colX - 16, -116, 14));

  // Cycle Start (verde) / Feed Hold (rojo)
  const startBtn = cilindro(14, 15, 12, "y", 16);
  col.add(mats.greenBtn, place(startBtn, colX - 24, -98, -104));
  const holdBtn = cilindro(14, 15, 12, "y", 16);
  col.add(mats.redStripe, place(holdBtn, colX + 24, -98, -104));

  // --- Pantalla grande arriba que ocupa casi todo el ancho útil ---
  const scrW = 290;
  const scrH = 260;
  const scrX = 56;
  const scrZ = 176;
  const scrBezel = cajaRedondeada(scrW + 14, 7, scrH + 14, 5, 1);
  col.add(mats.darkMetal, place(scrBezel, scrX, -94, scrZ));
  const scr = cajaRedondeada(scrW, 5, scrH, 3, 1);
  col.add(mats.screenPanel, place(scr, scrX, -96.5, scrZ));
  // Trazos geométricos mínimos de UI CNC (sin texto)
  const topBar = cajaRedondeada(scrW - 18, 2, 16, 1, 1);
  col.add(mats.screenTrace, place(topBar, scrX, -99.8, scrZ + scrH * 0.5 - 18));
  for (let i = 0; i < 4; i++) {
    const row = cajaRedondeada(128, 2, 14, 1, 1);
    col.add(i === 0 ? mats.greenBtn : mats.screenTrace, place(row, scrX - 66, -99.8, scrZ + 62 - i * 34));
  }
  const plot = cajaRedondeada(106, 2, 134, 2, 1);
  col.add(mats.shellCharcoal, place(plot, scrX + 74, -99.4, scrZ - 8));

  // --- Teclado completo debajo de la pantalla ---
  for (let r = 0; r < 7; r++) {
    for (let c = 0; c < 9; c++) {
      const btn = cajaRedondeada(22, 7, 20, 2, 1);
      const mat =
        r === 0 && c === 0
          ? mats.redStripe
          : (r === 1 && c < 4) || (r === 2 && c > 5)
            ? mats.shellLight
            : mats.shellCharcoal;
      col.add(mat, place(btn, -78 + c * 33.5, -97.5, 4 - r * 30.5));
    }
  }

  // --- Bandeja con ranuras debajo del panel ---
  const trayBase = cajaRedondeada(390, 128, 12, 2, 1);
  col.add(mats.groundSteel, place(trayBase, 0, -90, -342));
  const trayBack = cajaRedondeada(390, 12, 48, 2, 1);
  col.add(mats.shellCharcoal, place(trayBack, 0, -32, -318));
  for (let i = 0; i < 6; i++) {
    const slot = cajaRedondeada(34, 24, 5, 1, 1);
    col.add(mats.darkMetal, place(slot, -140 + i * 56, -126, -335));
  }
  // Manguera negra colgando bajo el panel (foto 01)
  const hosePts = [
    [-168, -68, -348],
    [-176, -92, -520],
    [-170, -96, -740],
    [-152, -78, -820],
    [-132, -58, -730],
    [-124, -46, -520],
    [-120, -40, -348],
  ];
  const hPtsWorld = hosePts.map(([lx, ly, lz]) => {
    const v = new THREE.Vector3(lx, ly, lz).applyAxisAngle(new THREE.Vector3(0, 0, 1), yaw);
    return [v.x + centerX, v.y + frontY, v.z + centerZ];
  });
  col.add(mats.darkMetal, tuboCurvo(hPtsWorld, 6.2, 32, 7));

  // Torreta luminosa verde discreta encima del panel (dentro de z <= 1850)
  const beaconBase = cilindro(15, 18, 16, "z", 14);
  col.add(mats.darkMetal, place(beaconBase, 184, -44, 358));
  const beaconTop = cilindro(14, 14, 32, "z", 14);
  col.add(mats.greenBtn, place(beaconTop, 184, -44, 380));
}

// ============================================================================
// Estante del ala izquierda según foto 01:
// - Chapa clara con estante estrecho arriba (soporte portaherramientas)
// - Bandeja grande con frente inclinado a media altura
// - Manguera de aire rizada negra colgando hacia abajo
// ============================================================================
export function addEstanteIzquierdo(col, mats, { x = -815, frontY = -936 } = {}) {
  // 1. Estante estrecho superior (soporte para portaherramientas)
  const rackTop = cajaRedondeada(460, 118, 92, 8, 2);
  rackTop.translate(x, frontY - 58, 1465);
  col.add(mats.shellLight, rackTop);
  const rackLip = cajaRedondeada(462, 16, 36, 3, 1);
  rackLip.translate(x, frontY - 110, 1495);
  col.add(mats.shellLight, rackLip);
  for (let i = 0; i < 6; i++) {
    const hole = cilindro(18, 18, 8, "z", 12);
    hole.translate(x - 175 + i * 70, frontY - 58, 1510);
    col.add(mats.darkMetal, hole);
  }

  // 2. Franja roja fina decorativa (NO rectángulo grande ni texto/marca)
  const thinStripe = cajaRedondeada(460, 6, 8, 1, 1);
  thinStripe.translate(x, frontY - 2, 1665);
  col.add(mats.redStripe, thinStripe);

  // 3. Bandeja grande a media altura con frente inclinado (foto 01 y 02)
  const shelfW = 460;
  const shelfTop = cajaRedondeada(shelfW, 250, 14, 3, 1);
  shelfTop.translate(x, frontY - 125, 1082);
  col.add(mats.groundSteel, shelfTop);
  const trayBot = cajaRedondeada(shelfW, 240, 14, 3, 1);
  trayBot.translate(x, frontY - 120, 818);
  col.add(mats.shellLight, trayBot);

  // Laterales trapezoidales del compartimento de la bandeja (conectan hacia -Y desde frontY)
  // extruirX mapea shape.x -> Y, shape.y -> +Z.
  const sideProf = new THREE.Shape();
  sideProf.moveTo(0, 0);
  sideProf.lineTo(-240, 0);
  sideProf.lineTo(-240, 72);
  sideProf.lineTo(-190, 264);
  sideProf.lineTo(0, 264);
  sideProf.closePath();
  for (const sx of [-1, 1]) {
    const sideGeo = extruirX(sideProf, 14, 1.5, 1, 4);
    sideGeo.translate(x + sx * (shelfW * 0.5 - 7), frontY, 818);
    col.add(mats.shellLight, sideGeo);
  }
  // Frente inclinado de la bandeja inferior
  const frontLip = cajaRedondeada(shelfW, 14, 86, 3, 1);
  frontLip.rotateX(0.28);
  frontLip.translate(x, frontY - 236, 852);
  col.add(mats.shellLight, frontLip);

  // 4. Manguera de aire rizada negra en espiral limpia (foto 01 y 02)
  const pts = [];
  const coilTurns = 11;
  const steps = 110;
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const baseX = x + 225 - t * 260;
    const baseY = frontY - 38;
    const baseZ = 825 - Math.sin(t * Math.PI) * 515 - t * 340;
    const ang = t * Math.PI * 2 * coilTurns;
    pts.push([
      baseX,
      baseY - 20 + Math.cos(ang) * 20,
      Math.max(115, baseZ + Math.sin(ang) * 20),
    ]);
  }
  col.add(mats.darkMetal, tuboCurvo(pts, 6.2, 180, 6));
}
