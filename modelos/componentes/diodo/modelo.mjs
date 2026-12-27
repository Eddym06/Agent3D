// componentes/diodo/modelo.mjs
// Diodo rectificador axial DO-41 (DO-204AL, tipo 1N4007). Unidades: mm, +Z arriba.
// Origen en el centro de la base del cuerpo (z = 0). A = ánodo (-X), K = cátodo (+X, banda plateada).

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const L = 4.7;            // cuerpo epoxi (4.10–5.21 mm)
const R = 1.30;           // D = 2.60 mm (2.00–2.70 mm)
const LEAD_D = 0.80;      // d = 0.80 mm (0.71–0.86 mm)
const LEAD_R = LEAD_D / 2;
const PITCH = 10.16;      // 0.4"
const HALF_P = PITCH / 2; // 5.08 mm
const Z_AXIS = R;         // base del cuerpo en z = 0
const Z_TIP = -3.2;
const BEND_R = 1.00;      // radio de doblado generoso para alambre grueso

// Materiales (3 mallas totales, tope 6)
const mCuerpo = new THREE.MeshStandardMaterial({
  name: "epoxi_negro",
  color: 0x24282f,
  roughness: 0.44,
  metalness: 0.06,
});
const mBanda = new THREE.MeshStandardMaterial({
  name: "banda_catodo",
  color: 0xcfd4dc,
  roughness: 0.30,
  metalness: 0.62,
});
const mPata = new THREE.MeshStandardMaterial({
  name: "solderSilver",
  color: 0xd0d4da,
  roughness: 0.20,
  metalness: 0.92,
});

const col = crearColector();

// 1. Cuerpo cilíndrico moldeado DO-41 con chaflanes suaves en ambos extremos
{
  const hl = L / 2;
  const pts = [
    [LEAD_R * 0.96, -hl - 0.08],
    [LEAD_R + 0.16, -hl - 0.06],
    [LEAD_R + 0.16, -hl],
    [R - 0.22, -hl],
    [R - 0.04, -hl + 0.14],
    [R, -hl + 0.28],
    [R, hl - 0.28],
    [R - 0.04, hl - 0.14],
    [R - 0.22, hl],
    [LEAD_R + 0.16, hl],
    [LEAD_R + 0.16, hl + 0.06],
    [LEAD_R * 0.96, hl + 0.08],
  ];
  const g = revolucionZ(pts, 24);
  g.rotateY(Math.PI / 2);
  g.translate(0, 0, Z_AXIS);
  col.add(mCuerpo, g);
}

// 2. Banda plateada del cátodo cerca del extremo +X (pin_K)
{
  const bw = 0.80;
  const bx = 1.54;
  const band = new THREE.CylinderGeometry(R + 0.018, R + 0.018, bw, 24, 1, true);
  band.rotateZ(Math.PI / 2);
  band.translate(bx, 0, Z_AXIS);
  col.add(mBanda, band);
}

// 3. Patas gruesas estañadas dobladas 90° con curva suave
for (const sgn of [-1, 1]) {
  const xBody = sgn * (L / 2 - 0.10);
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
    new THREE.Vector3(xLead, 0, Z_TIP + 0.14),
  );

  col.add(mPata, new THREE.TubeGeometry(c1, 1, LEAD_R, 12, false));
  col.add(mPata, new THREE.TubeGeometry(c2, 8, LEAD_R, 12, false));
  col.add(mPata, new THREE.TubeGeometry(c3, 1, LEAD_R, 12, false));

  // Punta achaflanada del corte de alambre
  const tip = new THREE.CylinderGeometry(LEAD_R, LEAD_R * 0.65, 0.14, 12);
  tip.rotateX(Math.PI / 2);
  tip.translate(xLead, 0, Z_TIP + 0.07);
  col.add(mPata, tip);
}

const scene = new THREE.Scene();
scene.add(col.buildGroup("body", [0, 0, 0]));

for (const [nombre, px] of [["A", -HALF_P], ["K", HALF_P]]) {
  const n = new THREE.Object3D();
  n.name = "pin_" + nombre;
  n.position.set(px, 0, Z_TIP);
  scene.add(n);
}

await exportarGLB(scene, join(dir, "modelo.glb"));
