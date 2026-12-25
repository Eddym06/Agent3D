// objetos/faucet/modelo.mjs
// Grifo monomando de cocina, de caño alto y curvo en acero cepillado.
// Unidades: mm. +Z arriba. Base en (0, 0, 0). Caño hacia -Y, palanca hacia +X.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
  cilindro,
  hash2,
} from "../../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(__dirname, "ficha.json"), "utf8"));
const OUT_GLB = join(__dirname, "modelo.glb");

// ============================================================================
// 1. Cotas (ficha.json)
// ============================================================================
const BASE_R = FICHA.medidas.base_diametro * 0.5; // 26 mm
const TOTAL_H = FICHA.medidas.alto; // 350 mm
const REACH_Y = FICHA.medidas.alcance_del_cano; // 210 mm
const SPOUT_R = FICHA.medidas.cano_diametro * 0.5; // 13 mm
const BODY_R = 20.5; // Radio del cuerpo cilíndrico principal

// ============================================================================
// 2. Texturas procedurales: acero inoxidable cepillado (brillo alargado)
// ============================================================================
function crearAceroCepillado({ w = 256, h = 256 } = {}) {
  const alb = new Uint8Array(w * h * 4);
  const rgh = new Uint8Array(w * h * 4);

  // Perfiles de raya largos y finos (sin bandas sinusoidales periódicas)
  const rowBias = new Float32Array(h);
  for (let y = 0; y < h; y++) {
    rowBias[y] =
      (hash2(7, y) - 0.5) * 10 +
      (hash2(23, y >> 1) - 0.5) * 5;
  }

  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const fine = (hash2(x, y) - 0.5) * 3.5;
      const streak = rowBias[y] + (hash2(x >> 3, y) - 0.5) * 6.0;
      const v = streak + fine;
      const i = (y * w + x) * 4;

      // Acero inoxidable cálido real (ligero matiz champán/níquel muy sutil)
      alb[i] = Math.max(0, Math.min(255, Math.round(206 + v)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(204 + v)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(199 + v)));
      alb[i + 3] = 255;

      // Rugosidad modulada en el sentido del cepillado para brillo alargado
      const rv = Math.max(44, Math.min(98, Math.round(70 - v * 1.8 + fine * 0.7)));
      rgh[i] = rv;
      rgh[i + 1] = rv;
      rgh[i + 2] = rv;
      rgh[i + 3] = 255;
    }
  }

  const map = new THREE.DataTexture(alb, w, h, THREE.RGBAFormat);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.RepeatWrapping;
  map.magFilter = THREE.LinearFilter;
  map.minFilter = THREE.LinearMipmapLinearFilter;
  map.generateMipmaps = true;
  map.needsUpdate = true;

  const roughnessMap = new THREE.DataTexture(rgh, w, h, THREE.RGBAFormat);
  roughnessMap.wrapS = THREE.RepeatWrapping;
  roughnessMap.wrapT = THREE.RepeatWrapping;
  roughnessMap.magFilter = THREE.LinearFilter;
  roughnessMap.minFilter = THREE.LinearMipmapLinearFilter;
  roughnessMap.generateMipmaps = true;
  roughnessMap.needsUpdate = true;

  return { map, roughnessMap };
}

// ============================================================================
// 3. Geometrías suaves personalizadas
// ============================================================================

/**
 * Genera un tubo continuo liso (un solo mesh sin escalones ni costuras)
 * a partir de una polilínea 3D con marco paralelo (parallel transport)
 * para evitar giros bruscos en curvas en U.
 */
function crearTuboContinuo(points, radiusFn, radSegs = 28, uvScaleLen = 1.0, uvScaleRad = 1.0) {
  const n = points.length;
  const tangents = [];
  for (let i = 0; i < n; i++) {
    const pPrev = points[Math.max(0, i - 1)];
    const pNext = points[Math.min(n - 1, i + 1)];
    tangents.push(new THREE.Vector3().subVectors(pNext, pPrev).normalize());
  }

  // Como el caño vive en el plano YZ (x = 0), la normal de plano es +X constante:
  // sin torsión alguna ni costuras.
  const binormal = new THREE.Vector3(1, 0, 0);

  // Distancia acumulada para UV longitudinal limpia
  const arcLen = [0];
  for (let i = 1; i < n; i++) {
    arcLen.push(arcLen[i - 1] + points[i].distanceTo(points[i - 1]));
  }
  const totalLen = Math.max(1e-5, arcLen[n - 1]);

  const pos = [];
  const uv = [];
  const idx = [];

  for (let i = 0; i < n; i++) {
    const p = points[i];
    const t = tangents[i];
    const normal = new THREE.Vector3().crossVectors(t, binormal).normalize();
    const r = typeof radiusFn === "function" ? radiusFn(i / (n - 1), i) : radiusFn;
    const vCoord = (arcLen[i] / totalLen) * uvScaleLen;

    for (let j = 0; j <= radSegs; j++) {
      const ang = (j / radSegs) * Math.PI * 2;
      const ca = Math.cos(ang);
      const sa = Math.sin(ang);
      const vx = p.x + (binormal.x * ca + normal.x * sa) * r;
      const vy = p.y + (binormal.y * ca + normal.y * sa) * r;
      const vz = p.z + (binormal.z * ca + normal.z * sa) * r;
      pos.push(vx, vy, vz);
      uv.push((j / radSegs) * uvScaleRad, vCoord);
    }
  }

  const stride = radSegs + 1;
  for (let i = 0; i < n - 1; i++) {
    for (let j = 0; j < radSegs; j++) {
      const a = i * stride + j;
      const b = a + stride;
      const c = b + 1;
      const d = a + 1;
      // (a, d, b) apunta hacia fuera cuando (d-a)x(b-a) = radial_deriv x tangent
      idx.push(a, d, b, d, c, b);
    }
  }

  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}

/**
 * Crea un anillo/corona cilíndrica hueca (para el aireador y juntas).
 */
function crearAnilloHuecoZ(rOut, rIn, z0, z1, segs = 28) {
  const pts = [
    [rIn, z0],
    [rOut, z0],
    [rOut, z1],
    [rIn, z1],
    [rIn, z0],
  ];
  return revolucionZ(pts, segs);
}

/**
 * Crea una palanca plana de bordes redondeados en el plano X-Y/Z,
 * extendida a lo largo de +Z (desde z=0 en el eje del cartucho hasta z=len).
 */
function crearPalancaEstilizada(len = 92, baseR = 6.2, tipW = 8.4, thickness = 4.6) {
  const shape = new THREE.Shape();
  // Perfil redondeado fino en XY (se extruye a lo largo de Z)
  const w0 = baseR * 0.78;
  const w1 = tipW * 0.5;
  shape.moveTo(-w0, 0);
  shape.lineTo(-w1, len - w1);
  shape.absarc(0, len - w1, w1, Math.PI, 0, true);
  shape.lineTo(w0, 0);
  shape.absarc(0, 0, w0, 0, Math.PI, true);

  const g = new THREE.ExtrudeGeometry(shape, {
    depth: thickness - 1.6,
    bevelEnabled: true,
    bevelThickness: 0.8,
    bevelSize: 0.8,
    bevelSegments: 3,
    curveSegments: 14,
  });
  g.translate(0, 0, -(thickness - 1.6) * 0.5);
  return g;
}

// ============================================================================
// 4. Materiales (comparten una única textura cepillada para reducir peso)
// ============================================================================
const tSteel = crearAceroCepillado({ w: 256, h: 256 });

const mats = {
  acero: new THREE.MeshStandardMaterial({
    name: "acero_cepillado",
    map: tSteel.map,
    roughnessMap: tSteel.roughnessMap,
    roughness: 1.0,
    metalness: 0.90,
  }),
  goma: new THREE.MeshStandardMaterial({
    name: "goma_junta",
    color: 0x22252a,
    roughness: 0.92,
    metalness: 0.04,
  }),
  cavidad: new THREE.MeshStandardMaterial({
    name: "cavidad_aireador",
    color: 0x16191e,
    roughness: 0.94,
    metalness: 0.08,
  }),
  rejilla: new THREE.MeshStandardMaterial({
    name: "rejilla_aireador",
    color: 0x8e959e,
    roughness: 0.36,
    metalness: 0.72,
  }),
};

// ============================================================================
// 5. Ensamblado
// ============================================================================
const col = crearColector();

// 5.1 Arandela / junta de goma negra en la base (z = 0..2.2 mm)
const gasketPts = [
  [0, 0.0],
  [BASE_R - 0.8, 0.0],
  [BASE_R + 0.2, 0.9],
  [BASE_R + 0.2, 2.0],
  [BASE_R - 2.2, 2.4],
  [0, 2.4],
];
col.add(mats.goma, revolucionZ(gasketPts, 40));

// 5.2 Base redonda escalonada + cuerpo principal con uniones redondeadas
// Perfil continuo desde la base (z=1.8) hasta el hombro giratorio (z=156)
const bodyPts = [
  [BASE_R - 2.5, 1.8],
  [BASE_R - 0.2, 2.0],
  [BASE_R, 2.8],
  [BASE_R, 6.2],
  [BASE_R - 0.6, 8.2],
  [BASE_R - 2.2, 9.6],
  // Media caña suave de transición entre la base (r=26) y el cuerpo (r=20.5)
  [22.4, 11.2],
  [21.1, 13.8],
  [BODY_R, 17.5],
  [BODY_R, 108.0],
  // Ranura fina de giro (sutil junta del collarín giratorio)
  [BODY_R - 0.8, 109.2],
  [BODY_R - 0.8, 110.8],
  [BODY_R, 112.0],
  [BODY_R, 143.0],
  // Hombro redondeado que recoge el caño hacia r=13.4
  [BODY_R - 0.4, 146.5],
  [BODY_R - 1.6, 150.0],
  [BODY_R - 3.6, 152.8],
  [SPOUT_R + 2.2, 155.0],
  [SPOUT_R + 0.6, 156.8],
  [SPOUT_R + 0.2, 158.0],
  [0, 158.0],
];
col.add(mats.acero, revolucionZ(bodyPts, 44));

// Anillo sutil oscuro dentro de la ranura de giro del cuerpo
col.add(mats.goma, crearAnilloHuecoZ(BODY_R - 0.4, BODY_R - 1.5, 109.3, 110.7, 36));

// Collarín de refuerzo en la entrada del caño (transición limpia sin escalón)
const collarPts = [
  [SPOUT_R - 0.2, 154.0],
  [SPOUT_R + 2.8, 154.0],
  [SPOUT_R + 2.8, 156.2],
  [SPOUT_R + 2.0, 158.0],
  [SPOUT_R + 0.4, 159.4],
  [SPOUT_R - 0.2, 159.4],
];
col.add(mats.acero, revolucionZ(collarPts, 36));

// 5.3 Caño alto continuo en arco semicircular (un solo tubo liso!)
// Eje del tramo vertical: y = 0, desde z = 152 hasta z = 232
// Arco semicircular de radio R_ARC = REACH_Y / 2 = 105 mm -> centro (0, -105, 232)
// Cúspide del tubo: z = 232 + 105 = 337; borde exterior: 337 + 13 = 350 mm exacto!
const R_ARC = REACH_Y * 0.5; // 105 mm
const ARC_CZ = TOTAL_H - SPOUT_R - R_ARC; // 232 mm
const SPOUT_START_Z = 152.0; // entra dentro del collarín sin rendija
const TIP_Z = 200.0; // caída vertical limpia de 32 mm sobre el extremo del arco

const spoutPts = [];
// Tramo vertical ascendente
const N_UP = 14;
for (let i = 0; i <= N_UP; i++) {
  const z = SPOUT_START_Z + (i / N_UP) * (ARC_CZ - SPOUT_START_Z);
  spoutPts.push(new THREE.Vector3(0, 0, z));
}
// Arco semicircular continuo (sin el punto inicial repetido)
const N_ARC = 40;
for (let i = 1; i <= N_ARC; i++) {
  const a = (i / N_ARC) * Math.PI; // 0 -> PI
  const y = -R_ARC + R_ARC * Math.cos(a);
  const z = ARC_CZ + R_ARC * Math.sin(a);
  spoutPts.push(new THREE.Vector3(0, y, z));
}
// Tramo vertical descendente hacia la boquilla
const N_DN = 8;
for (let i = 1; i <= N_DN; i++) {
  const z = ARC_CZ - (i / N_DN) * (ARC_CZ - TIP_Z);
  spoutPts.push(new THREE.Vector3(0, -REACH_Y, z));
}

const spoutGeo = crearTuboContinuo(spoutPts, SPOUT_R, 32, 3.0, 2.0);
col.add(mats.acero, spoutGeo);

// 5.4 Boquilla con aireador y rejilla hueca real en (0, -REACH_Y, TIP_Z)
// Perfil recorrido de abajo arriba para que las normales apunten correctamente hacia fuera
const nozzlePts = [
  [SPOUT_R - 2.0, TIP_Z + 3.0],
  [SPOUT_R - 2.8, TIP_Z + 3.0],
  [SPOUT_R - 2.8, TIP_Z - 4.4],
  [SPOUT_R - 2.2, TIP_Z - 5.0],
  [SPOUT_R - 0.8, TIP_Z - 5.0],
  [SPOUT_R + 0.15, TIP_Z - 3.8],
  [SPOUT_R + 0.45, TIP_Z + 1.2],
  [SPOUT_R + 0.45, TIP_Z + 11.2],
  [SPOUT_R - 2.0, TIP_Z + 12.0],
];
const nozzleGeo = revolucionZ(nozzlePts, 36);
nozzleGeo.translate(0, -REACH_Y, 0);
col.add(mats.acero, nozzleGeo);

// Fondo oscuro hueco dentro de la boquilla (4.5 mm metido hacia arriba)
const aeratorBack = cilindro(SPOUT_R - 2.6, SPOUT_R - 2.6, 2.0, "z", 28);
aeratorBack.translate(0, -REACH_Y, TIP_Z + 2.2);
col.add(mats.cavidad, aeratorBack);

// Junta negra interior del aireador (sin asomar por el canto exterior)
const aeratorSeal = crearAnilloHuecoZ(SPOUT_R - 2.75, SPOUT_R - 3.7, TIP_Z - 3.8, TIP_Z - 1.8, 28);
aeratorSeal.translate(0, -REACH_Y, 0);
col.add(mats.goma, aeratorSeal);

// Rejilla real concéntrica + cruceta fina (a z = TIP_Z - 3.4 mm)
for (const rRing of [3.2, 6.2, 9.0]) {
  const ring = crearAnilloHuecoZ(rRing + 0.45, rRing - 0.45, TIP_Z - 3.6, TIP_Z - 2.0, 24);
  ring.translate(0, -REACH_Y, 0);
  col.add(mats.rejilla, ring);
}
for (let k = 0; k < 4; k++) {
  const bar = new THREE.BoxGeometry(18.6, 0.75, 1.5);
  bar.rotateZ((k * Math.PI) / 4);
  bar.translate(0, -REACH_Y, TIP_Z - 2.8);
  col.add(mats.rejilla, bar);
}

// 5.5 Conjunto de palanca lateral monomando en +X (z = 76 mm)
const VALVE_Z = 76.0;

// Cuello lateral con faldón acampanado suave que abraza el cuerpo cilíndrico
const bossPts = [
  [17.6, 11.5], // embebido dentro del cuerpo (r=20.5)
  [17.6, 18.8],
  [16.8, 20.6],
  [15.6, 22.8],
  [14.9, 25.8],
  [14.6, 30.0],
  [14.6, 40.0],
  [13.4, 41.8],
  [0, 41.8],
];
const bossGeo = revolucionZ(bossPts, 36);
bossGeo.rotateY(Math.PI / 2); // +Z local -> +X mundo
bossGeo.translate(0, 0, VALVE_Z);
col.add(mats.acero, bossGeo);

// Tapa/tambor giratorio del cartucho monomando (con leve ranura oscura)
const hubSeal = crearAnilloHuecoZ(13.8, 12.2, 41.5, 43.0, 28);
hubSeal.rotateY(Math.PI / 2);
hubSeal.translate(0, 0, VALVE_Z);
col.add(mats.goma, hubSeal);

const hubPts = [
  [0, 42.6],
  [14.2, 42.6],
  [14.6, 44.0],
  [14.6, 62.0],
  [14.2, 63.8],
  [12.6, 65.0],
  [0, 65.0],
];
const hubGeo = revolucionZ(hubPts, 36);
hubGeo.rotateY(Math.PI / 2);
hubGeo.translate(0, 0, VALVE_Z);
col.add(mats.acero, hubGeo);

// Pequeño casquillo/hombro redondeado en el arranque de la palanca sobre el tambor
const leverCollar = cilindro(5.2, 6.4, 5.2, "z", 20);
leverCollar.translate(54.0, 0, VALVE_Z + 12.5);
col.add(mats.acero, leverCollar);

// Palanca fina de bordes redondeados saliendo hacia arriba con leve ángulo exterior
const leverBase = crearPalancaEstilizada(86.0, 5.8, 8.6, 4.4);
leverBase.rotateX(Math.PI / 2); // +Y -> +Z, +Z -> -Y
leverBase.rotateZ(Math.PI / 2); // espesor a lo largo de X, ancho a lo largo de Y
leverBase.rotateY(0.08); // leve apertura elegante hacia +X
leverBase.translate(54.0, 0, VALVE_Z + 1.0);
col.add(mats.acero, leverBase);

// ============================================================================
// 6. Exportación
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 1024 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);