// componentes/limit-switch/modelo.mjs
// Microinterruptor final de carrera (SS-5GL / KW12). Unidades: mm, +Z arriba.
// Origen en el centro de la base del cuerpo (z = 0); palanca arriba (+Z); 3 patas hacia -Z.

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
  addSerigrafia,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

const W = 19.8;
const D = 6.4;
const H = 10.2;
const HOLE_X = 4.75; // 9.5 mm entre centros
const HOLE_Z = 2.9;
const HOLE_R = 1.2;

const PINS = [
  ["COM", -8.8],
  ["NO", 0.0],
  ["NC", 8.8],
];
const PIN_Z = -3.9;

const PIVOT = [-7.5, 0, 11.25];

// Materiales (4 en body + 2 en palanca + 1 en pines = 7 mallas totales)
const mBody = new THREE.MeshStandardMaterial({ name: "switchBlack", color: 0x1b1e23, roughness: 0.62, metalness: 0.04 });
const mPlunger = new THREE.MeshStandardMaterial({ name: "plungerRed", color: 0xc0392b, roughness: 0.42, metalness: 0.04 });
const mSilk = new THREE.MeshStandardMaterial({ name: "silkWhite", color: 0xe6e8eb, roughness: 0.58, metalness: 0.02 });
const mMetal = new THREE.MeshStandardMaterial({ name: "metalBlade", color: 0xd0d4da, roughness: 0.22, metalness: 0.92 });
const mSteel = new THREE.MeshStandardMaterial({ name: "leverSteel", color: 0xc4cad2, roughness: 0.26, metalness: 0.88 });
const mPivot = new THREE.MeshStandardMaterial({ name: "hingeDark", color: 0x454c56, roughness: 0.38, metalness: 0.72 });

const body = crearColector();
const palanca = crearColector();
const pines = crearColector();

function buildBody() {
  // Cuerpo negro con 2 taladros pasantes en Y (9.5 mm entre centros)
  const s = rectRedondeado(W, H, 0.55);
  for (const hx of [-HOLE_X, HOLE_X]) {
    const hole = new THREE.Path();
    hole.absarc(hx, HOLE_Z - H / 2, HOLE_R, 0, Math.PI * 2, true);
    s.holes.push(hole);
  }
  const caseGeo = new THREE.ExtrudeGeometry(s, {
    depth: D - 0.3,
    bevelEnabled: true,
    bevelThickness: 0.15,
    bevelSize: 0.15,
    bevelSegments: 1,
    curveSegments: 8,
  });
  caseGeo.translate(0, 0, -(D - 0.3) / 2);
  caseGeo.rotateX(Math.PI / 2);
  caseGeo.translate(0, 0, H / 2);
  body.add(mBody, caseGeo);

  // Pequeña ranura/tapa lateral
  body.add(mPivot, new THREE.BoxGeometry(W - 0.6, 0.16, 0.12).translate(0, -D / 2, 5.2));
  body.add(mPivot, new THREE.BoxGeometry(W - 0.6, 0.16, 0.12).translate(0, D / 2, 5.2));

  // Resalte/orejeta de bisagra metálica en PIVOT ([-7.5, 0, 11.25])
  for (const sy of [-2.25, 2.25]) {
    body.add(mBody, cajaRedondeada(2.4, 0.85, 1.9, 0.15, 1).translate(PIVOT[0], sy, H + 0.75));
  }
  // Eje de giro (pasador metálico en Y, radio 0.45 para dejar holgura en el casquillo)
  body.add(mMetal, cilindro(0.45, 0.45, 5.6, "y", 12).translate(PIVOT[0], 0, PIVOT[2]));

  // Pulsador interno rojo (en x = -2.2, sobresale ligeramente)
  body.add(mPlunger, cajaRedondeada(2.0, 2.6, 1.15, 0.2, 1).translate(-2.2, 0, H + 0.35));

  // Serigrafía vertical en la cara frontal -Y (COM, NO, NC)
  for (const [label, px] of PINS) {
    const tCol = crearColector();
    addSerigrafia(tCol, mSilk, label, {
      x: 0,
      y: 0,
      z: 0,
      height: 1.05,
      stroke: 0.14,
      align: "center",
      face: "top",
    });
    const grp = tCol.buildGroup("txt", [0, 0, 0]);
    grp.traverse((m) => {
      if (m.isMesh) {
        m.geometry.rotateX(Math.PI / 2);
        m.geometry.translate(px * 0.82, -D / 2 - 0.02, 1.15);
        body.add(mSilk, m.geometry);
      }
    });
  }
}

function buildLever() {
  // Todo en coordenadas locales respecto a PIVOT = [-7.5, 0, 10.8]
  // La palanca va hacia +X hasta local x = 14.5 (global x = +7.0, encima de sensor.eye)
  // Holgura vertical >= 1.8 mm sobre el cuerpo para girar 0..6° sin chocar
  // Casquillo hueco de bisagra (radio int 0.62 > pin 0.45, ancho 3.2 < hueco 3.65, z min 10.4 > body 10.2)
  const sleeve = revolucionZ(
    [
      [0.62, -1.6],
      [0.85, -1.6],
      [0.85, 1.6],
      [0.62, 1.6],
      [0.62, -1.6],
    ],
    14,
  );
  sleeve.rotateX(Math.PI / 2);
  palanca.add(mPivot, sleeve);

  // Brazo recto inclinado ligeramente hacia arriba para despeje limpio
  const armLen = 14.6;
  const arm = new THREE.BoxGeometry(armLen, 3.2, 0.42);
  arm.translate(armLen / 2, 0, 1.05);
  arm.rotateY(-0.08);
  palanca.add(mSteel, arm);

  // Pequeña curva hacia atrás en la bisagra (holgura >= 0.7 mm del pasador)
  palanca.add(mSteel, new THREE.BoxGeometry(0.45, 3.2, 0.9).translate(1.12, 0, 0.52));

  // Punta enrollada (dedo/patín de contacto) centrada en global x = +7.0 (local x = 14.5)
  const curl = cilindro(0.9, 0.9, 3.2, "y", 16);
  curl.translate(14.5, 0, 2.15);
  palanca.add(mSteel, curl);
}

function buildPins() {
  // 3 terminales planos con punta exacta en (x, 0, -3.9)
  for (const [, px] of PINS) {
    const blade = new THREE.BoxGeometry(1.9, 0.5, 3.9);
    blade.translate(px, 0, -1.95);
    pines.add(mMetal, blade);
    const tip = new THREE.CylinderGeometry(0.18, 0.3, 0.32, 8);
    tip.rotateX(Math.PI / 2);
    tip.translate(px, 0, PIN_Z + 0.16);
    pines.add(mMetal, tip);
  }
}

buildBody();
buildLever();
buildPins();

const scene = new THREE.Scene();
scene.add(body.buildGroup("body", [0, 0, 0]));
scene.add(palanca.buildGroup("palanca", PIVOT));
scene.add(pines.buildGroup("pines", [0, 0, 0]));

for (const [name, px] of PINS) {
  const pinNode = new THREE.Object3D();
  pinNode.name = "pin_" + name;
  pinNode.position.set(px, 0, PIN_Z);
  scene.add(pinNode);
}
const eyeNode = new THREE.Object3D();
eyeNode.name = "ojo";
eyeNode.position.set(7.0, 0, 10.4);
scene.add(eyeNode);

await exportarGLB(scene, join(dir, "modelo.glb"));

// Convierte matrices de pura traslación en `translation` estándar glTF para que componente.py no las marque como rotadas
import { readFileSync, writeFileSync } from "node:fs";
{
  const glbPath = join(dir, "modelo.glb");
  const buf = readFileSync(glbPath);
  const jsonLen = buf.readUInt32LE(12);
  const doc = JSON.parse(buf.subarray(20, 20 + jsonLen).toString("utf8"));
  for (const n of doc.nodes ?? []) {
    const m = n.matrix;
    if (m && m[0] === 1 && m[5] === 1 && m[10] === 1 && m[15] === 1 && !m[1] && !m[2] && !m[4] && !m[6] && !m[8] && !m[9]) {
      n.translation = [m[12], m[13], m[14]];
      delete n.matrix;
    }
  }
  const rest = buf.subarray(20 + jsonLen);
  let jb = Buffer.from(JSON.stringify(doc), "utf8");
  const pad = (4 - (jb.length % 4)) % 4;
  if (pad) jb = Buffer.concat([jb, Buffer.alloc(pad, 0x20)]);
  const out = Buffer.alloc(12 + 8 + jb.length + rest.length);
  out.writeUInt32LE(0x46546c67, 0);
  out.writeUInt32LE(2, 4);
  out.writeUInt32LE(out.length, 8);
  out.writeUInt32LE(jb.length, 12);
  out.writeUInt32LE(0x4e4f534a, 16);
  jb.copy(out, 20);
  rest.copy(out, 20 + jb.length);
  writeFileSync(glbPath, out);
}
