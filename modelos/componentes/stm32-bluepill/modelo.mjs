// STM32 Blue Pill (53 × 22,8 mm): micro-USB, STM32F103 en LQFP48, puentes BOOT, pulsador, dos cristales y 2×20 pines hacia -Z.
// Unidades: mm. Origen: centro de la placa, cara inferior z = 0. Se dibuja con el USB hacia -Y y se gira al final para que mire a -X.
import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { addCapacitorSMD, addLedSMD, addMicroUSB, addPista, addPlacaPCB, addPulsadorSMD, addResistorSMD, addSerigrafia, addTiraPinesColumna, addVia, cajaRedondeada, crearColector, crearMaterialesElectronica, exportarGLB } from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url)), FICHA = JSON.parse(readFileSync(join(dir, "ficha.json"), "utf8"));
const [L, W, T] = FICHA.medidas.placa;
const mats = {
  ...crearMaterialesElectronica({ pcbColor: 0x1d4f9c, traceColor: 0x2a63b8 }),
  gold: new THREE.MeshStandardMaterial({ name: "gold", color: 0xc59a45, roughness: 0.28, metalness: 0.88 }),
  yellow: new THREE.MeshStandardMaterial({ name: "yellow", color: 0xe3b622, roughness: 0.55, metalness: 0.02 }),
  chipText: new THREE.MeshStandardMaterial({ name: "chipText", color: 0x8d9299, roughness: 0.6, metalness: 0.05 }),
  led_on: new THREE.MeshStandardMaterial({ name: "led_on", color: 0xd93838, emissive: 0x2b0505, roughness: 0.24, metalness: 0.06 }),
  led_l: new THREE.MeshStandardMaterial({ name: "led_l", color: 0x4fae5a, emissive: 0x06230a, roughness: 0.24, metalness: 0.06 }),
};
const body = crearColector(), col = { add: (mat, g) => body.add(mat, g.rotateZ(-Math.PI / 2)) };
const box = (mat, dx, dy, dz, x, y, z, r = 0, giro = 0) => { const g = r ? cajaRedondeada(dx, dy, dz, r, 1) : new THREE.BoxGeometry(dx, dy, dz); g.rotateZ(giro); g.translate(x, y, z + dz / 2); col.add(mat, g); };
const text = (s, x, y, height, rotZ = 0, mat = mats.silkWhite, z = T) => addSerigrafia(col, mat, s, { x, y, z, height, stroke: height * 0.13, rotZ });

addPlacaPCB(col, mats, { width: W, height: L, thick: T, cornerR: 0.8 });
const right = "B12 B13 B14 B15 A8 A9 A10 A11 A12 A15 B3 B4 B5 B6 B7 B8 B9 5V G 3.3".split(" "), left = "G G 3.3 R B11 B10 B1 B0 A7 A6 A5 A4 A3 A2 A1 A0 C15 C14 C13 VB".split(" ");
for (const [names, x] of [[right, 7.62], [left, -7.62]]) {
  addTiraPinesColumna(col, mats, { count: 20, x, yTop: 24.13, pinLen: 8.5 });
  names.forEach((n, i) => text(n, x + Math.sign(x) * 2.45, -24.13 + 2.54 * i, 0.95, Math.PI / 2));
}
// Pistas en abanico desde el chip y vías
for (let i = 2; i < 18; i += 2) for (const s of [-1, 1]) { const y = -24.13 + 2.54 * i, near = Math.max(-3.2, Math.min(3.2, y * 0.2)); addPista(col, mats.pcbTrace, [[s * 6.2, y], [s * 5.4, y], [s * 4.6, near]], { z: T, width: 0.2, face: "top" }); addVia(col, mats, { x: s * 5.6, y: y + 1.27, zBack: 0, zFront: T, rOuter: 0.3, rHole: 0.14 }); }

addMicroUSB(col, mats, { x: 0, y: -L / 2 - 0.9, z: T });

// STM32F103 en LQFP48 de 7 × 7 mm, girado 45° como en la placa
const cy = 1.0, rot = Math.PI / 4, at = (u, v) => [u * Math.cos(rot) - v * Math.sin(rot), cy + u * Math.sin(rot) + v * Math.cos(rot)];
box(mats.icBlack, 7, 7, 1.4, 0, cy, T + 0.1, 0.12, rot);
for (let side = 0; side < 4; side++) for (let i = 0; i < 12; i++) {
  const a = (side * Math.PI) / 2, u = (i - 5.5) * 0.5, r = 3.95, [x, y] = at(u * Math.cos(a) - r * Math.sin(a), u * Math.sin(a) + r * Math.cos(a));
  box(mats.solderSilver, 0.22, 1.0, 0.14, x, y, T + 0.02, 0, rot + a);
}
const dot = new THREE.CircleGeometry(0.4, 16); { const [x, y] = at(-2.6, 2.6); dot.translate(x, y, T + 1.515); col.add(mats.chipText, dot); }
{ const [x, y] = at(0, 0.7), [a, b] = at(0, -0.8); text("STM32F103", x, y, 0.75, rot, mats.chipText, T + 1.48); text("C8T6", a, b, 0.75, rot, mats.chipText, T + 1.48); }

// Cristal de 8 MHz (caja metálica) y el cilindro de 32 kHz
box(mats.aluminumCap, 3.6, 9.6, 3.4, -2.9, 12.6, T + 0.05, 1.3); text("8.000", -2.9, 12.6, 1.0, Math.PI / 2, mats.chipText, T + 3.43);
{ const g = new THREE.CylinderGeometry(1.0, 1.0, 6.0, 20); g.translate(3.2, 13.2, T + 1.05); g.rotateX(0); col.add(mats.aluminumCap, g); for (const s of [-0.4, 0.4]) box(mats.solderSilver, 0.25, 2.4, 0.2, 3.2 + s, 9.2, T + 0.1); }

// Puentes BOOT0 y BOOT1: 2 × 3 patas y sus dos capuchones amarillos
for (let i = 0; i < 2; i++) for (let k = 0; k < 3; k++) box(mats.gold, 0.6, 0.6, 5.6, 3.4 - 2.54 * i, -16.3 + 2.54 * k, T);
box(mats.darkPlastic, 5.0, 7.5, 1.6, 2.13, -13.76, T, 0.2);
for (let i = 0; i < 2; i++) box(mats.yellow, 2.2, 4.8, 3.6, 3.4 - 2.54 * i, -15.03, T + 1.65, 0.25);
text("BOOT", 2.1, -9.3, 0.9);

const button = crearColector(), moved = { add: (mat, g) => button.add(mat, g.rotateZ(-Math.PI / 2)) };
addPulsadorSMD(col, mats, { x: -3.6, y: -15.6, z: T, w: 3.4, d: 3.0, h: 1.4, r: 0.8, colBoton: moved, zBoton: 0.6 });
text("RESET", -3.6, -13.2, 0.8);

addLedSMD(col, mats, { x: -3.4, y: 19.4, z: T, size: "0603", matLens: mats.led_on, face: "top" }); text("PWR", -3.4, 21.0, 0.8);
addLedSMD(col, mats, { x: 3.4, y: 19.4, z: T, size: "0603", matLens: mats.led_l, face: "top" }); text("PC13", 3.4, 21.0, 0.8);
for (const [x, y] of [[-4.6, -8.2], [-2.8, -8.2], [-1.0, -8.2], [0, 17.6], [0, 19.4], [-4.8, 6.6], [4.8, 6.6]]) addResistorSMD(col, mats, { x, y, z: T, size: "0603", face: "top", rotZ: Math.PI / 2 });
for (const [x, y] of [[-4.9, -4.6], [4.9, -4.6], [0.2, 8.6], [0.2, 10.6], [0.2, 12.6], [5.0, 16.4]]) addCapacitorSMD(col, mats, { x, y, z: T, size: "0603", face: "top", rotZ: Math.PI / 2 });

// Cuatro patas de depuración en la punta contraria al USB
["3V3", "DIO", "CLK", "GND"].forEach((_, i) => { const x = -3.81 + 2.54 * i; box(mats.gold, 0.6, 5.5, 0.6, x, 25.4 + 1.6, T + 0.95); box(mats.gold, 0.6, 0.6, 1.6, x, 24.0, T); });
box(mats.darkPlastic, 10.1, 2.4, 2.4, 0, 24.9, T, 0.2);

const scene = new THREE.Scene();
scene.add(body.buildGroup("body"));
scene.add(button.buildGroup("boton_rst"));
for (const [name, info] of Object.entries(FICHA.pines)) { const n = new THREE.Object3D(); n.name = "pin_" + name; n.position.set(...info.en); scene.add(n); }
const bytes = await exportarGLB(scene, join(dir, "modelo.glb"));
console.log(`stm32-bluepill: ${(bytes / 1024).toFixed(0)} kB`);
