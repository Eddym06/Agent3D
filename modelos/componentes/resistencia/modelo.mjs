// componentes/resistencia/modelo.mjs
// Resistencia axial de 1/4 W (tipo CFR-25), 220 Ω ±5 %. Unidades: mm, +Z arriba.
// Origen en el centro de la base del cuerpo donde toca la placa (z = 0).

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

// Cotas (Yageo CFR-25 normal 1/4 W)
const L = 6.3;           // longitud total del cuerpo (x: -3.15..+3.15)
const R_END = 1.20;      // radio exterior en los bulbos (D = 2.4 mm)
const R_MID = 1.02;      // radio en la cintura (estimado, forma de hueso)
const LEAD_D = 0.55;     // diámetro de pata
const LEAD_R = LEAD_D / 2;
const PITCH = 10.16;     // paso 0.4" (4 × 2.54 mm)
const HALF_P = PITCH / 2; // 5.08 mm
const Z_AXIS = R_END;    // centro axial: la base del cuerpo toca z = 0
const Z_TIP = -3.2;      // punta inferior de la pata bajo la placa
const BEND_R = 0.85;     // radio de curvatura al doblar las patas

// Función de radio del cuerpo en forma de hueso para t ∈ [-L/2, +L/2]
function radioCuerpo(x) {
  const u = Math.abs(x) / (L / 2); // 0 en centro, 1 en extremos
  if (u >= 1.0) return 0;
  // Cierre hemisférico muy breve en los extremos (u: 0.80..1.0)
  if (u > 0.80) {
    const k = (u - 0.80) / 0.20; // 0..1
    const base = R_END * Math.sqrt(Math.max(0, 1 - k * k * 0.92));
    return Math.max(LEAD_R * 1.15, base);
  }
  // Bulbos suaves en u ≈ 0.65..0.80 y cintura plana/cóncava en el centro
  if (u < 0.38) {
    return R_MID;
  }
  // Transición suave (smoothstep) entre R_MID (0.38) y R_END (0.64)
  if (u < 0.64) {
    const s = (u - 0.38) / (0.64 - 0.38);
    const sm = s * s * (3 - 2 * s);
    return R_MID + (R_END - R_MID) * sm;
  }
  return R_END;
}

// Construye un tramo de revolución sobre el eje X (de x0 a x1) con el perfil de radio dado
function bandaSobreX(x0, x1, offset, segsX, segsR) {
  const pts = [];
  for (let i = 0; i <= segsX; i++) {
    const x = x0 + ((x1 - x0) * i) / segsX;
    pts.push([radioCuerpo(x) + offset, x]);
  }
  // revolucionZ genera en torno a +Z usando [r, z]; la giramos a +X y la subimos a Z_AXIS
  const g = revolucionZ(pts, segsR);
  g.rotateY(Math.PI / 2);
  g.translate(0, 0, Z_AXIS);
  return g;
}

// Materiales (6 mallas en total)
const mCuerpo = new THREE.MeshStandardMaterial({
  name: "cuerpo_beis",
  color: 0xdab885, // epoxi beis cálido típico de película de carbón
  roughness: 0.34,
  metalness: 0.04,
});
const mPata = new THREE.MeshStandardMaterial({
  name: "solderSilver",
  color: 0xd0d4da,
  roughness: 0.20,
  metalness: 0.92,
});
const mBanda1 = new THREE.MeshStandardMaterial({
  name: "banda_1",
  color: 0xc42020, // rojo (2)
  roughness: 0.32,
  metalness: 0.05,
});
const mBanda2 = new THREE.MeshStandardMaterial({
  name: "banda_2",
  color: 0xc42020, // rojo (2)
  roughness: 0.32,
  metalness: 0.05,
});
const mBanda3 = new THREE.MeshStandardMaterial({
  name: "banda_3",
  color: 0x6c3a1e, // marrón (×10)
  roughness: 0.34,
  metalness: 0.05,
});
const mBanda4 = new THREE.MeshStandardMaterial({
  name: "banda_4",
  color: 0xcfa030, // dorado (±5 %)
  roughness: 0.28,
  metalness: 0.80,
});

const bodyGroup = new THREE.Group();
bodyGroup.name = "body";

// 1. Cuerpo principal con forma de hueso (revolución completa de -L/2 a +L/2)
{
  const pts = [];
  const N = 26;
  pts.push([LEAD_R * 0.95, -L / 2]);
  for (let i = 0; i <= N; i++) {
    const x = -L / 2 + (L * i) / N;
    const r = Math.max(LEAD_R * 1.12, radioCuerpo(x));
    pts.push([r, x]);
  }
  pts.push([LEAD_R * 0.95, L / 2]);
  const gCuerpo = revolucionZ(pts, 22);
  gCuerpo.rotateY(Math.PI / 2);
  gCuerpo.translate(0, 0, Z_AXIS);
  const meshCuerpo = new THREE.Mesh(gCuerpo, mCuerpo);
  meshCuerpo.name = "cuerpo";
  bodyGroup.add(meshCuerpo);
}

// 2. Bandas de color (mallas y materiales aparte llamados banda_1..banda_4)
const BANDAS = [
  ["banda_1", -2.30, -1.72, 3, mBanda1],
  ["banda_2", -1.16, -0.58, 1, mBanda2],
  ["banda_3", -0.14, 0.44, 1, mBanda3],
  ["banda_4", 1.62, 2.22, 3, mBanda4],
];
for (const [nombre, x0, x1, segsX, mat] of BANDAS) {
  const gBanda = bandaSobreX(x0, x1, 0.018, segsX, 22);
  const m = new THREE.Mesh(gBanda, mat);
  m.name = nombre;
  bodyGroup.add(m);
}

// 3. Patas de alambre estañado dobladas para soldar (tramos rectos ligeros + curva suave de 90°)
{
  const col = crearColector();
  for (const sgn of [-1, 1]) {
    const xBody = sgn * (L / 2 - 0.15);
    const xBendStart = sgn * (HALF_P - BEND_R);
    const xLead = sgn * HALF_P;
    const zBendEnd = Z_AXIS - BEND_R;

    const c1 = new THREE.LineCurve3(
      new THREE.Vector3(xBody, 0, Z_AXIS),
      new THREE.Vector3(xBendStart, 0, Z_AXIS),
    );
    const c2 = new THREE.QuadraticBezierCurve3(
      new THREE.Vector3(xBendStart, 0, Z_AXIS),
      new THREE.Vector3(xLead, 0, Z_AXIS),
      new THREE.Vector3(xLead, 0, zBendEnd),
    );
    const c3 = new THREE.LineCurve3(
      new THREE.Vector3(xLead, 0, zBendEnd),
      new THREE.Vector3(xLead, 0, Z_TIP + 0.12),
    );

    col.add(mPata, new THREE.TubeGeometry(c1, 1, LEAD_R, 12, false));
    col.add(mPata, new THREE.TubeGeometry(c2, 8, LEAD_R, 12, false));
    col.add(mPata, new THREE.TubeGeometry(c3, 1, LEAD_R, 12, false));

    // Punta ligeramente achaflanada del corte del alambre en Z_TIP
    const tip = new THREE.CylinderGeometry(LEAD_R * 0.65, LEAD_R, 0.14, 12);
    tip.rotateX(Math.PI / 2);
    tip.rotateX(Math.PI);
    tip.translate(xLead, 0, Z_TIP + 0.07);
    col.add(mPata, tip);
  }
  const gPatas = col.buildGroup("patas_tmp").children[0].geometry;
  const meshPatas = new THREE.Mesh(gPatas, mPata);
  meshPatas.name = "patas";
  bodyGroup.add(meshPatas);
}

const scene = new THREE.Scene();
scene.add(bodyGroup);

// Nodos vacíos en las puntas exactas de cada pin
for (const [nombre, px] of [["1", -HALF_P], ["2", HALF_P]]) {
  const n = new THREE.Object3D();
  n.name = "pin_" + nombre;
  n.position.set(px, 0, Z_TIP);
  scene.add(n);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
