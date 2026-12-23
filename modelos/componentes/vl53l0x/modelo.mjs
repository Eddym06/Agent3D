// Genera modelo.glb del sensor de tiempo de vuelo VL53L0X en su placa genérica. Milímetros; sensor a +Z, pines a -Y.
import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB, crearColector, crearMaterialesElectronica, cajaRedondeada, revolucionZ, rectRedondeado,
  addPlacaPCB, addPista, addVia, addPadPlano, addMarcoSerigrafia, addSerigrafia, addTiraPinesAcodada, addResistorSMD, addCapacitorSMD, addSOT,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const aqui = dirname(fileURLToPath(import.meta.url));
const F = JSON.parse(readFileSync(join(aqui, "ficha.json"), "utf8"));
const [W, H, T] = F.medidas.placa;
const [SX, SY] = F.medidas.sensor_en;
const [SL, SW, SH] = F.medidas.sensor;
const PAD_Y = -3.9;

const mats = crearMaterialesElectronica({ pcbColor: 0x2d2168, traceColor: 0x463699 });
// Tapa del sensor: resina casi negra, más lisa que la de un integrado. Ventanas: vidrio con filtro infrarrojo.
const tapa = new THREE.MeshStandardMaterial({ name: "sensorTapa", color: 0x14161a, roughness: 0.3, metalness: 0.12 });
const ventana = new THREE.MeshStandardMaterial({ name: "ventanaIR", color: 0x4a1230, roughness: 0.08, metalness: 0.35 });
const col = crearColector();

addPlacaPCB(col, mats, {
  width: W, height: H, thick: T, cornerR: 0.6, curveSegs: 14,
  holes: F.medidas.agujeros_en.map(([x, y]) => ({ x, y, r: F.medidas.agujero_montaje / 2, plated: false })),
});
// Corona de cobre estañado alrededor de cada agujero, en las dos caras
for (const [x, y] of F.medidas.agujeros_en) for (const cara of [1, -1]) {
  const g = new THREE.RingGeometry(1.52, 2.02, 36);
  if (cara < 0) g.rotateX(Math.PI);
  g.translate(x, y, cara > 0 ? T + 0.025 : -0.025);
  col.add(mats.solderSilver, g);
}

// ---- Sensor: base, tapa con dos pozos y sus ventanas hundidas ----
const z0 = T + 0.06, zTop = z0 + SH;
const pozos = [{ x: F.marcas.emisor.en[0] - SX, r: 0.34 }, { x: F.marcas.receptor.en[0] - SX, r: 0.5 }];
const base = new THREE.BoxGeometry(SL, SW, 0.34);
base.translate(SX, SY, z0 + 0.17);
col.add(mats.icBlack, base);
const contorno = rectRedondeado(SL - 0.12, SW - 0.12, 0.12);
for (const p of pozos) { const c = new THREE.Path(); c.absarc(p.x, 0, p.r, 0, Math.PI * 2, true); contorno.holes.push(c); }
const cuerpo = new THREE.ExtrudeGeometry(contorno, { depth: SH - 0.34 - 0.06, bevelEnabled: true, bevelThickness: 0.06, bevelSize: 0.06, bevelOffset: -0.06, bevelSegments: 2, curveSegments: 20 });
cuerpo.translate(SX, SY, z0 + 0.34);
col.add(tapa, cuerpo);
for (const p of pozos) {
  const v = new THREE.CircleGeometry(p.r + 0.05, 28);
  v.translate(SX + p.x, SY, zTop - 0.2);
  col.add(ventana, v);
}
// Doce contactos bajo el borde: cinco por lado largo y uno en cada extremo, con su filete de estaño
for (const lado of [-1, 1]) {
  for (let i = -2; i <= 2; i++) addPadPlano(col, mats.solderSilver, { x: SX + i * 0.8, y: SY + lado * (SW / 2 + 0.1), z: T, w: 0.5, h: 0.42, face: "top" });
  addPadPlano(col, mats.solderSilver, { x: SX + lado * (SL / 2 + 0.1), y: SY, z: T, w: 0.42, h: 0.5, face: "top" });
}

// ---- Alimentación y niveles ----
addSOT(col, mats, { x: -5.1, y: 2.35, z: T, h: 1.1 }); // regulador a 2,8 V
addSOT(col, mats, { x: 5.1, y: 2.35, z: T, len: 2.1, wid: 1.25, h: 0.95, span: 2.1, pitch: 0.65, legW: 0.24, arriba: [-1, 0, 1] }); // adaptador de nivel doble
for (const x of [-1.25, 1.25]) addCapacitorSMD(col, mats, { x, y: 4.55, z: T, face: "top", size: "0603" });
for (const x of [-7.6]) addCapacitorSMD(col, mats, { x, y: 1.5, z: T, face: "top", size: "0603", rotZ: Math.PI / 2 });
for (const x of [4.0, 6.4]) addResistorSMD(col, mats, { x, y: 4.55, z: T, face: "top", size: "0603" });
addResistorSMD(col, mats, { x: 7.6, y: 1.5, z: T, face: "top", size: "0603", rotZ: Math.PI / 2 });

// ---- Pines ----
addTiraPinesAcodada(col, mats, { count: 6, padY: PAD_Y, zBoardFront: T, pinCenterZ: F.pines.VIN.en[2], pinTipY: F.pines.VIN.en[1], housingBackY: PAD_Y - 4.05, solderSegs: 22 });

// ---- Serigrafía funcional ----
for (const [txt, p] of Object.entries(F.pines)) {
  addSerigrafia(col, mats.silkWhite, txt, { x: p.en[0], y: -2.62, z: T, height: 0.78, stroke: 0.12, rotZ: Math.PI / 2, align: "left", spacing: 0.24 });
  addSerigrafia(col, mats.silkWhite, txt, { x: p.en[0], y: -2.55, z: 0, height: 0.78, stroke: 0.12, rotZ: -Math.PI / 2, align: "left", face: "bot", spacing: 0.24 });
}
addMarcoSerigrafia(col, mats.silkWhite, { x: SX, y: SY, w: SL + 0.95, h: SW + 0.95, z: T, r: 0.2, stroke: 0.1 });

// ---- Cobre ----
const pistas = [
  [[-6.35, -3.9], [-7.6, -2.65], [-7.6, 0.7]], [[7.6, 0.7], [7.6, -2.65], [6.35, -3.9]],
];
for (const p of pistas) addPista(col, mats.pcbTrace, p, { z: T, width: 0.3, face: "top" });
// Detrás: cada señal sube a su vía; masa y entrada, más anchas
const VIAS = [[-5.08, 3.5], [-3.15, 1.9], [-1.6, 2.9], [1.6, 2.9], [3.15, 1.9], [5.08, 3.5], [-8.0, 3.6], [8.0, 3.6], [0, 1.6]];
const detras = [
  [[[-6.35, -3.9], [-5.08, -2.63], [-5.08, 3.5]], 0.5], [[[-3.81, -3.9], [-2.54, -2.63], [-2.54, 1.29], [-3.15, 1.9]], 0.5],
  [[[-1.27, -3.9], [0, -2.63], [0, 1.6], [-1.3, 2.9], [-1.6, 2.9]], 0.26], [[[1.27, -3.9], [2.54, -2.63], [2.54, -0.4], [1.6, 0.54], [1.6, 2.9]], 0.26],
  [[[3.81, -3.9], [5.08, -2.63], [5.08, -0.03], [3.15, 1.9]], 0.26], [[[6.35, -3.9], [7.62, -2.63], [7.62, 0.96], [5.08, 3.5]], 0.26],
  [[[-5.08, 3.5], [-4.2, 4.4], [4.2, 4.4], [5.08, 3.5]], 0.26],
];
for (const [p, width] of detras) addPista(col, mats.pcbTrace, p, { z: 0, width, face: "bot" });
for (const [x, y] of VIAS) addVia(col, mats, { x, y, zFront: T, rOuter: 0.3, rHole: 0.14 });

const escena = new THREE.Scene();
escena.add(col.buildGroup("body", F.nodos.body.en));
const vacio = (n, en) => { const o = new THREE.Object3D(); o.name = n; o.position.set(...en); escena.add(o); };
for (const [n, p] of Object.entries(F.pines)) vacio("pin_" + n, p.en);
for (const [n, m] of Object.entries(F.marcas)) vacio(n, m.en);
console.log(`modelo.glb: ${((await exportarGLB(escena, join(aqui, "modelo.glb"))) / 1024).toFixed(0)} kB`);
