// componentes/mg996r/modelo.mjs
// Servo estándar MG996R con engranajes metálicos, disco de aluminio 25T y cable de tres hilos.
// Unidades: mm, +Z arriba. Origen en el eje de salida, a la altura de la cubierta; cuerpo hacia +X.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { exportarGLB, crearColector, revolucionZ, cilindro, cajaRedondeada, rectRedondeado, tuboCurvo, addEtiquetaTextura } from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(dir, "ficha.json"), "utf8"));

// ----- Cotas (ficha.json) -----
const [L, W] = FICHA.medidas.cuerpo;
const [X0, X1] = FICHA.medidas.cuerpo_x;
const CX = (X0 + X1) / 2;
const BOTTOM = -36.6;
const SEAM_LOW = -32.4, SEAM_HIGH = -12.7;
const [EAR_Z0, EAR_Z1] = FICHA.medidas.orejas_z;
const EAR_L = FICHA.medidas.orejas_largo, EAR_W = 19.0;
const [HOLE_DX, HOLE_DY] = FICHA.medidas.tornillos_oreja;
const NOTCH_R = 2.25;
const PIN_X = -21.5, WIRE_Z = -32, PLUG_Y = -10;

// ----- Materiales -----
const m = (name, color, roughness, metalness) => new THREE.MeshStandardMaterial({ name, color, roughness, metalness });
const mats = {
  case: m("case", 0x2b2f36, 0.4, 0.12),
  caseSide: m("caseSide", 0x272b31, 0.55, 0.08),
  seam: m("seam", 0x07080a, 0.9, 0.0),
  brass: m("brass", 0xd4a640, 0.26, 0.92),
  steel: m("steel", 0xaeb4bd, 0.3, 0.9),
  alu: m("alu", 0xd3d7dd, 0.32, 0.88),
  aluRing: m("aluRing", 0xa9afb8, 0.22, 0.9),
  wireBrown: m("wireBrown", 0x6a3b1f, 0.5, 0.03),
  wireRed: m("wireRed", 0xbe2a22, 0.48, 0.03),
  wireOrange: m("wireOrange", 0xe8801a, 0.46, 0.03),
  plug: m("plug", 0x17191d, 0.6, 0.03),
};
const rgba = readFileSync(join(dir, "etiqueta.rgba"));
const tex = new THREE.DataTexture(new Uint8Array(rgba), 512, 384, THREE.RGBAFormat);
Object.assign(tex, { colorSpace: THREE.SRGBColorSpace, flipY: false, magFilter: THREE.LinearFilter, minFilter: THREE.LinearMipmapLinearFilter, generateMipmaps: true, needsUpdate: true });
mats.label = new THREE.MeshStandardMaterial({ name: "label", map: tex, roughness: 0.34, metalness: 0.05 });

// ----- Utilidades -----
const box = (col, mat, dx, dy, dz, x, y, z, r = 0) => {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, 2) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
};
const cyl = (col, mat, r, z0, z1, x = 0, y = 0, segs = 28, rTop = r) => {
  const g = cilindro(rTop, r, z1 - z0, "z", segs);
  g.translate(x, y, (z0 + z1) / 2);
  col.add(mat, g);
};
// Tramo de carcasa en planta, con las esquinas verticales redondeadas y un chaflán arriba y abajo
function slab(col, mat, z0, z1, inset = 0, r = 1.2, bevel = 0.3) {
  const s = rectRedondeado(L - 2 * inset - 2 * bevel, W - 2 * inset - 2 * bevel, r);
  const g = new THREE.ExtrudeGeometry(s, { depth: z1 - z0 - 2 * bevel, bevelEnabled: bevel > 0, bevelThickness: bevel, bevelSize: bevel, bevelSegments: 2, curveSegments: 6 });
  g.translate(CX, 0, z0 + bevel);
  col.add(mat, g);
}
// Perfil en XZ extruido a lo ancho (Y): la tapa superior con su rampa
function side(col, mat, pts, width, bevel = 0.3) {
  const s = new THREE.Shape();
  pts.forEach(([x, z], i) => (i ? s.lineTo(x, z) : s.moveTo(x, z)));
  s.closePath();
  const g = new THREE.ExtrudeGeometry(s, { depth: width - 2 * bevel, bevelEnabled: true, bevelThickness: bevel, bevelSize: bevel, bevelOffset: -bevel, bevelSegments: 2 });
  g.rotateX(Math.PI / 2);
  g.translate(0, width / 2 - bevel, 0);
  col.add(mat, g);
}

// ----- 1. Cuerpo -----
const body = crearColector();
slab(body, mats.case, BOTTOM + 0.4, SEAM_LOW - 0.14);
slab(body, mats.seam, SEAM_LOW - 0.2, SEAM_LOW + 0.2, 0.3, 1.0, 0);
slab(body, mats.caseSide, SEAM_LOW + 0.14, SEAM_HIGH - 0.14);
slab(body, mats.seam, SEAM_HIGH - 0.2, SEAM_HIGH + 0.2, 0.3, 1.0, 0);
// Tapa de engranajes: cubierta plana junto al eje y rampa hacia +X
side(body, mats.case, [[X0, SEAM_HIGH + 0.14], [X0, -2.4], [X0 + 1.8, 0], [10.6, 0], [X1, -4.7], [X1, SEAM_HIGH + 0.14]], W, 0.45);
// Pedestal plano del rótulo
side(body, mats.case, [[10.2, -2.6], [10.6, 0], [24.6, 0], [26.2, -1.4], [26.2, -5]], 15.2, 0.3);
addEtiquetaTextura(body, mats.label, { x: 17.6, y: 0, z: 0.03, w: 13.2, h: 11.4 });
// Segundo apoyo del tren de engranajes, junto al extremo
cyl(body, mats.case, 2.9, -5, -1.9, 28.0, 0);
cyl(body, mats.seam, 1.1, -1.9, -1.86, 28.0, 0, 16);

// Torreta del eje: base ancha, cono y junta con el rodamiento de bolas
body.add(mats.case, revolucionZ([[7.4, -0.4], [7.4, 0.7], [7.15, 1.0], [6.3, 1.1], [5.6, 2.0], [5.2, 2.15], [3.9, 2.15], [3.9, 1.7], [3.2, 1.7]], 40));
body.add(mats.steel, revolucionZ([[3.9, 1.7], [3.9, 2.3], [3.75, 2.42], [3.15, 2.42], [3.15, 1.7]], 32));

// Tornillos largos del fondo, en las cuatro esquinas
for (const x of [X0 + 2.4, X1 - 2.4]) for (const y of [-W / 2 + 2.4, W / 2 - 2.4]) {
  cyl(body, mats.seam, 1.85, BOTTOM + 0.34, BOTTOM + 0.4, x, y, 20);
  cyl(body, mats.steel, 1.5, BOTTOM + 0.02, BOTTOM + 0.4, x, y, 20, 1.6);
  box(body, mats.seam, 2.0, 0.34, 0.04, x, y, BOTTOM);
  box(body, mats.seam, 0.34, 2.0, 0.04, x, y, BOTTOM);
}

// Moldura en relieve de las caras largas: el marco que deja el molde alrededor de cada panel
for (const y of [-W / 2, W / 2]) {
  for (const z of [SEAM_LOW + 1.1, SEAM_HIGH - 1.1]) box(body, mats.case, L - 3.4, 0.24, 0.5, CX, y, z);
  for (const x of [X0 + 1.9, X1 - 1.9]) box(body, mats.case, 0.5, 0.24, SEAM_HIGH - SEAM_LOW - 2.2 + 0.5, x, y, (SEAM_LOW + SEAM_HIGH) / 2);
}

// Prensaestopas del cable, en la cara -X
box(body, mats.plug, 0.9, 7.0, 4.2, X0 - 0.25, 0, WIRE_Z, 0.3);

// ----- 2. Orejas con sus ranuras en U y el nervio de arriba -----
const ears = crearColector();
function ear(dirX) {
  const tip = CX + (dirX * EAR_L) / 2, root = CX + dirX * (L / 2 - 0.8), hole = CX + (dirX * HOLE_DX) / 2;
  const hw = EAR_W / 2, y = HOLE_DY / 2;
  // Se dibuja en coordenadas locales u = distancia desde la punta hacia dentro, y se refleja
  const s = new THREE.Shape();
  const X = (u) => tip - dirX * u;
  const uh = Math.abs(tip - hole), ur = Math.abs(tip - root);
  const pts = [];
  pts.push([ur, -hw], [0.8, -hw], [0, -hw + 0.8]);
  for (const c of [-y, y]) {
    pts.push([0, c - NOTCH_R]);
    for (let i = 0; i <= 12; i++) {
      const a = -Math.PI / 2 + (Math.PI * i) / 12;
      pts.push([uh + NOTCH_R * Math.cos(a), c + NOTCH_R * Math.sin(a)]);
    }
    pts.push([0, c + NOTCH_R]);
  }
  pts.push([0, hw - 0.8], [0.8, hw], [ur, hw]);
  if (dirX > 0) pts.reverse(); // el espejo invierte el sentido del contorno
  pts.forEach(([u, v], i) => (i ? s.lineTo(X(u), v) : s.moveTo(X(u), v)));
  s.closePath();
  const g = new THREE.ExtrudeGeometry(s, { depth: EAR_Z1 - EAR_Z0 - 0.4, bevelEnabled: true, bevelThickness: 0.2, bevelSize: 0.2, bevelOffset: -0.2, bevelSegments: 1 });
  g.translate(0, 0, EAR_Z0 + 0.2);
  ears.add(mats.case, g);
  // Nervio central, en cuña contra la pared
  const wall = dirX > 0 ? X1 : X0;
  side(ears, mats.case, [[wall - dirX * 0.2, EAR_Z1 - 0.1], [wall + dirX * 4.6, EAR_Z1 - 0.1], [wall + dirX * 4.6, EAR_Z1 + 0.5], [wall - dirX * 0.2, EAR_Z1 + 1.5]], 1.5, 0.15);
}
ear(-1);
ear(1);

// ----- 3. Eje estriado de 25 dientes (metal) -----
const eje = crearColector();
{
  const n = FICHA.medidas.estriado_dientes, rT = FICHA.medidas.estriado_diametro / 2, rB = rT - 0.32;
  const [z0, z1] = FICHA.medidas.estriado_z;
  const s = new THREE.Shape();
  for (let i = 0; i < n; i++) {
    for (const [f, r] of [[0, rB], [0.32, rT], [0.55, rT], [0.87, rB]]) {
      const a = ((i + f) / n) * Math.PI * 2, p = [r * Math.cos(a), r * Math.sin(a)];
      i === 0 && f === 0 ? s.moveTo(...p) : s.lineTo(...p);
    }
  }
  s.closePath();
  const hole = new THREE.Path();
  hole.absarc(0, 0, 1.25, 0, Math.PI * 2, true);
  s.holes.push(hole);
  const g = new THREE.ExtrudeGeometry(s, { depth: z1 - z0, bevelEnabled: false, curveSegments: 10 });
  g.translate(0, 0, z0);
  eje.add(mats.brass, g);
  cyl(eje, mats.seam, 1.25, z0, z1 - 0.8, 0, 0, 14);
}

// ----- 4. Disco de aluminio 25T con 4 taladros M3 y tornillo central -----
const brazo = crearColector();
{
  const [z0, z1] = FICHA.medidas.disco_z;
  const R = FICHA.medidas.disco_diametro / 2, T = FICHA.medidas.disco_espesor, PCD = FICHA.medidas.disco_taladros_circulo / 2;
  const zd = z1 - T;
  // Cubo hueco que abraza el estriado (holgura para que no se toquen las mallas)
  brazo.add(mats.alu, revolucionZ([[3.1, z0], [4.3, z0], [4.5, z0 + 0.2], [4.5, zd]], 40));
  brazo.add(mats.alu, revolucionZ([[3.1, 6.45], [3.1, z0]], 40));
  const disc = new THREE.Shape();
  disc.absarc(0, 0, R - 0.3, 0, Math.PI * 2, false);
  const punch = (x, y, r) => { const h = new THREE.Path(); h.absarc(x, y, r, 0, Math.PI * 2, true); disc.holes.push(h); };
  for (let i = 0; i < 4; i++) punch(PCD * Math.cos((i * Math.PI) / 2), PCD * Math.sin((i * Math.PI) / 2), 1.25);
  punch(0, 0, 1.55);
  const g = new THREE.ExtrudeGeometry(disc, { depth: T, bevelEnabled: false, curveSegments: 24 });
  g.translate(0, 0, zd);
  brazo.add(mats.alu, g);
  // Canto torneado (de revolución, para que no salga a facetas) con su chaflán arriba y abajo
  for (const pts of [[[R - 0.3, zd], [R, zd + 0.3]], [[R, zd + 0.3], [R, z1 - 0.3]], [[R, z1 - 0.3], [R - 0.3, z1]]]) brazo.add(mats.alu, revolucionZ(pts, 64));
  // Marcas de torneado y avellanado de cada taladro
  for (const [a, b] of [[4.4, 4.7], [9.0, 9.35]]) { const ring = new THREE.RingGeometry(a, b, 56); ring.translate(0, 0, z1 + 0.012); brazo.add(mats.aluRing, ring); }
  for (let i = 0; i < 4; i++) {
    const ring = new THREE.RingGeometry(1.25, 1.75, 24);
    ring.translate(PCD * Math.cos((i * Math.PI) / 2), PCD * Math.sin((i * Math.PI) / 2), z1 + 0.014);
    brazo.add(mats.aluRing, ring);
  }
  // Tornillo M3 de cabeza alomada con cruz
  brazo.add(mats.steel, revolucionZ([[0.01, z1], [2.75, z1], [2.75, z1 + 0.55], [2.35, z1 + 1.05], [1.5, z1 + 1.35], [0.01, z1 + 1.45]], 28));
  box(brazo, mats.seam, 2.7, 0.55, 0.3, 0, 0, z1 + 1.34);
  box(brazo, mats.seam, 0.55, 2.7, 0.3, 0, 0, z1 + 1.34);
}

// ----- 5. Cable plano de tres hilos y conector hembra -----
const cable = crearColector();
// Sale recto de la goma y se abre hacia -Y para que se vea; el conector queda a la altura del prensaestopas
for (const [name, y, mat] of [["GND", -1, mats.wireBrown], ["VCC", 0, mats.wireRed], ["SIG", 1, mats.wireOrange]]) {
  const a = y * 1.35, b = PLUG_Y + y * 2.54;
  cable.add(mat, tuboCurvo([[X0 - 0.5, a, WIRE_Z], [X0 - 1.8, a, WIRE_Z], [X0 - 3.6, (a + b) / 2 - 0.6, WIRE_Z - 1.2], [PIN_X + 6.9, b, WIRE_Z], [PIN_X + 5.6, b, WIRE_Z]], 0.66, 32, 10));
  // Boca de cada vía y ventanita de arriba, con la lengüeta del terminal hundida dentro
  box(cable, mats.seam, 0.06, 1.5, 1.5, PIN_X, b, WIRE_Z);
  box(cable, mats.brass, 0.1, 0.7, 0.7, PIN_X, b, WIRE_Z);
  box(cable, mats.seam, 2.0, 1.5, 0.04, PIN_X + 2.2, b, WIRE_Z + 1.31);
  box(cable, mats.brass, 1.1, 0.8, 0.04, PIN_X + 2.0, b, WIRE_Z + 1.33);
}
box(cable, mats.plug, 6.2, 7.9, 2.6, PIN_X + 3.12, PLUG_Y, WIRE_Z, 0.3);

// ----- Escena -----
const scene = new THREE.Scene();
const bodyNode = body.buildGroup("body");
bodyNode.add(eje.buildGroup("eje"));
scene.add(bodyNode, ears.buildGroup("orejas"), brazo.buildGroup("brazo"), cable.buildGroup("cable"));
for (const [name, x] of Object.entries(FICHA.pines)) {
  const n = new THREE.Object3D();
  n.name = "pin_" + name;
  n.position.set(...x.en);
  scene.add(n);
}
for (const [name, x] of Object.entries(FICHA.marcas)) {
  const n = new THREE.Object3D();
  n.name = name;
  n.position.set(...x.en);
  scene.add(n);
}
const out = join(dir, "modelo.glb");
console.log(`mg996r: ${((await exportarGLB(scene, out)) / 1024).toFixed(1)} kB`);
