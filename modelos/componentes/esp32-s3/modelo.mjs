// Genera modelo.glb de una placa ESP32-S3 de 44 pines (forma DevKitC-1). Milímetros; antena a +Y, USB a -Y, pines a -Z.
import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB, crearColector, crearMaterialesElectronica, rectRedondeado,
  addPlacaPCB, addPista, addVia, addPadPlano, addMarcoSerigrafia, addSerigrafia, addResistorSMD, addCapacitorSMD, addLedSMD,
  addSOT, addQFN, addSOT223, addTiraPinesColumna, addMicroUSB, addPulsadorSMD, addLed5050,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const aqui = dirname(fileURLToPath(import.meta.url));
const F = JSON.parse(readFileSync(join(aqui, "ficha.json"), "utf8"));
const [W, L, T] = F.medidas.placa, M = F.medidas, X = M.entre_filas / 2;
const Y1 = F.pines["3V3"].en[1];

const mats = crearMaterialesElectronica({ pcbColor: 0x15171a, traceColor: 0x2b3036 });
mats.smdCapTan.color.set(0xa08a60);
mats.pcbEdge = mats.smdCapTan; // el canto comparte material con los condensadores: así caben los dos botones en 12 mallas
mats.cavityDark = mats.darkPlastic;
const rgb = new THREE.MeshStandardMaterial({ name: "led_rgb", color: 0xe9e4d2, roughness: 0.25 });
const rojo = new THREE.MeshStandardMaterial({ name: "led_encendido", color: 0xff3b2e, roughness: 0.3 });
const col = crearColector(), colBoot = crearColector(), colReset = crearColector();

// ---- Placa: los agujeros de los pines quedan llenos de estaño, así que no se taladran ----
addPlacaPCB(col, mats, { width: W, height: L, thick: T, cornerR: 0.8 });
for (const x of [-X, X]) addTiraPinesColumna(col, mats, { count: 22, x, yTop: Y1, zBoardFront: T, pinLen: 8.5 });

// ---- Módulo: placa propia, contactos en tres lados, chapa y antena ----
const [MW, ML, MH] = M.modulo, MT = 0.8;
const yAlto = L / 2 + M.antena_fuera, yBajo = yAlto - ML, zM = T + 0.08;
const pcbM = new THREE.ExtrudeGeometry(rectRedondeado(MW, ML, 0.15), { depth: MT, bevelEnabled: false });
pcbM.translate(0, yBajo + ML / 2, zM);
col.add(mats.pcbMask, pcbM);
const contacto = (x, y, lado) => { // media caña metalizada en el canto, con su filete en la placa
  const horizontal = lado !== 0;
  const g = new THREE.BoxGeometry(horizontal ? 0.12 : 0.9, horizontal ? 0.9 : 0.12, MT + 0.05); g.translate(x + lado * 0.03, y - (horizontal ? 0 : 0.03), zM + MT / 2); col.add(mats.solderSilver, g);
  const p = new THREE.PlaneGeometry(horizontal ? 0.8 : 0.9, horizontal ? 0.9 : 0.8); p.translate(x - lado * 0.36, y + (horizontal ? 0 : 0.36), zM + MT + 0.02); col.add(mats.solderSilver, p);
  addPadPlano(col, mats.solderSilver, { x: x + lado * 0.2, y: y - (horizontal ? 0 : 0.2), z: T, w: horizontal ? 0.6 : 0.95, h: horizontal ? 0.95 : 0.6, face: "top" });
};
for (let i = 0; i < 14; i++) for (const s of [-1, 1]) contacto((s * MW) / 2, yBajo + 1.5 + i * 1.27, s);
for (let i = 0; i < 12; i++) contacto((i - 5.5) * 1.27, yBajo, 0);
// Chapa: embutida, con el borde redondeado y la pestaña donde apoya
const CW = 15.8, CL = 17.6, cy = yBajo + 1.0 + CL / 2, zC = zM + MT, hC = MH - MT;
const chapa = new THREE.ExtrudeGeometry(rectRedondeado(CW, CL, 0.7), { depth: hC - 0.3, bevelEnabled: true, bevelThickness: 0.3, bevelSize: 0.3, bevelOffset: -0.3, bevelSegments: 4, curveSegments: 6 });
chapa.translate(0, cy, zC); col.add(mats.aluminumCap, chapa);
// Grabado láser genérico: un código de puntos y la banda de radio; sin marca
const grab = zC + hC - 0.02;
const semilla = (i, j) => ((i * 73 + j * 151 + i * j * 37) % 11) < 5;
for (let i = 0; i < 12; i++) for (let j = 0; j < 12; j++) if (i === 0 || j === 0 || semilla(i, j)) { const q = new THREE.PlaneGeometry(0.27, 0.27); q.translate(-5.6 + i * 0.27, cy - 6.0 + j * 0.27, grab + 0.03); col.add(mats.darkPlastic, q); }
addSerigrafia(col, mats.darkPlastic, "WIFI + BLE", { x: 0, y: cy + 4.6, z: grab, height: 1.5, stroke: 0.17 });
addSerigrafia(col, mats.darkPlastic, "2.4 GHZ", { x: 0, y: cy + 1.8, z: grab, height: 1.2, stroke: 0.15 });
// Antena en meandro
const ya = yBajo + ML - 5.2, meandro = [[-7.6, ya - 0.4], [-7.6, ya + 4.2]];
for (let i = 0, x = -5.4; i < 6; i++, x += 2.2) { const arriba = i % 2 === 0; meandro.push([x, arriba ? ya + 4.2 : ya + 0.9], [x, arriba ? ya + 0.9 : ya + 4.2]); }
meandro.push([7.8, ya + 4.2], [7.8, ya + 0.9]);
addPista(col, mats.smdCapTan, meandro, { z: zM + MT, width: 0.55, face: "top" });
addPista(col, mats.smdCapTan, [[-7.6, ya + 1.6], [-6.0, ya + 1.6], [-6.0, ya - 0.4]], { z: zM + MT, width: 0.55, face: "top" });

// ---- USB, botones, LED, regulador y puente ----
const yB = -L / 2;
for (const n of ["usb_uart", "usb"]) addMicroUSB(col, mats, { x: F.marcas[n].en[0], y: yB - 0.7, z: T });
for (const [n, c] of [["boton_boot", colBoot], ["boton_reset", colReset]]) {
  const [x, y] = F.nodos[n].en;
  addPulsadorSMD(col, mats, { x, y, z: T, rotZ: Math.PI / 2, colBoton: { add() {} } });
  addPulsadorSMD({ add() {} }, mats, { x: 0, y: 0, z: 0, colBoton: c });
}
addLed5050(col, mats, { x: F.marcas.led_color.en[0], y: F.marcas.led_color.en[1], z: T, matLuz: rgb });
addLedSMD(col, mats, { x: 7.6, y: 7.0, z: T, face: "top", size: "0603", matLens: rojo });
addSOT223(col, mats, { x: -5.2, y: 4.6, z: T });
addQFN(col, mats, { x: 5.2, y: -9.2, z: T, size: 5, perSide: 7 });
addSOT(col, mats, { x: 5.2, y: -17.6, z: T, len: 2.9, wid: 1.6 });
addSOT(col, mats, { x: -5.4, y: -17.6, z: T, len: 2.9, wid: 1.6 });
addSOT(col, mats, { x: -0.6, y: -17.9, z: T, len: 2.1, wid: 1.25, h: 0.95, span: 2.1, pitch: 0.65, legW: 0.24, arriba: [-1, 0, 1] });
const P = Math.PI / 2;
for (const [x, y, size, r] of [[-7.6, -2.2, "1206", 0], [-3.0, -2.2, "1206", 0], [-7.6, 9.9, "0805", 0], [-3.4, 9.9, "0805", 0], [1.2, -7.2, "0603", P], [1.2, -10.6, "0603", P], [5.2, -13.6, "0603", 0], [8.55, -8.0, "0603", P], [5.2, 5.6, "0603", 0], [-7.6, -8.6, "0805", 0]])
  addCapacitorSMD(col, mats, { x, y, z: T, face: "top", size, rotZ: r });
for (const [x, y, r] of [[2.6, 9.6, 0], [5.2, 9.6, 0], [7.6, 9.6, 0], [5.0, 7.4, 0], [-7.6, -11.4, 0], [-4.6, -11.4, 0], [-7.6, -13.4, 0], [-4.6, -13.4, 0], [8.55, -11.0, P], [8.2, -14.6, P], [1.2, -13.8, P], [-1.0, -13.8, P], [-1.0, -10.6, P], [-1.0, -7.2, P]])
  addResistorSMD(col, mats, { x, y, z: T, face: "top", size: "0603", rotZ: r });

// ---- Serigrafía funcional ----
const corto = (n) => n.replace(/_\d$/, "").replace(/^IO/, "").replace("GND", "G");
for (const [n, p] of Object.entries(F.pines)) {
  const s = Math.sign(p.en[0]);
  addSerigrafia(col, mats.silkWhite, corto(n), { x: s * 10.02, y: p.en[1], z: T, height: 0.74, stroke: 0.12, rotZ: P });
  addSerigrafia(col, mats.silkWhite, corto(n), { x: s * 9.5, y: p.en[1], z: 0, height: 1.25, stroke: 0.17, face: "bot", align: s < 0 ? "right" : "left" });
}
for (const [t, x, y, h] of [["BOOT", -2.15, -21.7, 0.85], ["RST", 2.15, -21.7, 0.85], ["UART", -7.75, -25.0, 0.95], ["USB", 7.75, -25.0, 0.95], ["RGB IO38", 5.2, -2.6, 0.85]])
  addSerigrafia(col, mats.silkWhite, t, { x, y, z: T, height: h, stroke: h * 0.15 });
addMarcoSerigrafia(col, mats.silkWhite, { x: 5.2, y: 1.2, w: 5.9, h: 5.9, z: T, r: 0.3, stroke: 0.12 });

// ---- Cobre insinuado ----
const pin = (n) => F.pines[n].en;
const delante = [
  [[-7.75, -25.8], [-7.75, -21.0], [-5.4, -19.0]], [[7.75, -25.8], [7.75, -21.0], [5.2, -19.0]],
  [[4.2, -12.2], [4.2, -15.0], [-0.2, -16.4]], [[3.0, -9.2], [1.2, -9.2]], [[-5.2, 1.2], [-5.2, -0.8]],
];
for (const p of delante) addPista(col, mats.pcbTrace, p, { z: T, width: 0.3, face: "top" });
const VIAS = [[-1.0, 1.0], [0.4, 3.4], [0.4, 6.0], [-1.2, -4.8], [2.4, -4.6], [-2.6, -7.6], [2.6, -15.6], [-2.9, -15.6]];
for (const [x, y] of VIAS) addVia(col, mats, { x, y, zFront: T, rOuter: 0.3, rHole: 0.14 });
const carril = [["IO4", 0], ["IO5", 1], ["IO6", 2], ["IO7", 3], ["IO15", 4], ["IO16", 5]];
for (const [n, i] of carril) { const y = pin(n)[1]; addPista(col, mats.pcbTrace, [[-5.2, y], [-3.6 + i * 0.7, y - 1.6], [-3.6 + i * 0.7, -6 - i * 0.8], [-1.8 + i * 0.7, -7.8 - i * 0.8], [5.6, -7.8 - i * 0.8]], { z: 0, width: 0.3, face: "bot" }); }

const escena = new THREE.Scene();
escena.add(col.buildGroup("body", F.nodos.body.en), colBoot.buildGroup("boton_boot", F.nodos.boton_boot.en), colReset.buildGroup("boton_reset", F.nodos.boton_reset.en));
const vacio = (n, en) => { const o = new THREE.Object3D(); o.name = n; o.position.set(...en); escena.add(o); };
for (const [n, p] of Object.entries(F.pines)) vacio("pin_" + n, p.en);
for (const [n, m] of Object.entries(F.marcas)) vacio(n, m.en);
console.log(`modelo.glb: ${((await exportarGLB(escena, join(aqui, "modelo.glb"))) / 1024).toFixed(0)} kB`);
