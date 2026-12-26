// componentes/pila-aa/modelo.mjs
// Pila alcalina AA (LR6) de 1,5 V sin marca comercial. Unidades: mm, +Z arriba, positivo a +X.

import * as THREE from "three";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  revolucionZ,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const dir = dirname(fileURLToPath(import.meta.url));

// ----------------------------------------------------------------------------
// Cotas (según ficha.json)
// ----------------------------------------------------------------------------
const R = 14.2 / 2; // 7.10 mm
const HALF_L = 50.5 / 2; // 25.25 mm
const X_NEG = -HALF_L; // -25.25
const X_POS = HALF_L; // +25.25
const BTN_R = 5.3 / 2; // 2.65 mm
const BTN_H = 1.2; // x de 24.05 a 25.25
const X_SHOULDER = X_POS - BTN_H; // 24.05
const BASE_R = 9.5 / 2; // 4.75 mm

// ----------------------------------------------------------------------------
// Textura procedural de la funda metálica (sin marcas, dos zonas sobrias)
// u = dirección axial (-X -> +X), v = ángulo alrededor del cilindro
// ----------------------------------------------------------------------------
const VEC_GLIFOS = {
  A: [[[0.06, 0.0], [0.5, 1.0], [0.94, 0.0]], [[0.22, 0.32], [0.78, 0.32]]],
  V: [[[0.06, 1.0], [0.5, 0.0], [0.94, 1.0]]],
  "1": [[[0.28, 0.8], [0.54, 1.0], [0.54, 0.0]], [[0.24, 0.0], [0.82, 0.0]]],
  "5": [[[0.86, 1.0], [0.18, 1.0], [0.14, 0.56], [0.64, 0.56], [0.88, 0.4], [0.88, 0.16], [0.66, 0.0], [0.28, 0.0], [0.1, 0.14]]],
  ".": [[[0.45, 0.04], [0.55, 0.04]]],
  "+": [[[0.5, 0.18], [0.5, 0.82]], [[0.14, 0.5], [0.86, 0.5]]],
  "-": [[[0.16, 0.5], [0.84, 0.5]]],
};

function makeWrapTextures() {
  const W = 1024; // axial (-X a +X) para máxima nitidez
  const H = 512; // circunferencia
  const rgba = new Uint8Array(W * H * 4);
  const rough = new Uint8Array(W * H * 4);

  const setPx = (x, y, r, g, b, a = 1) => {
    if (x < 0 || x >= W) return;
    const yy = ((y % H) + H) % H;
    const i = (yy * W + x) * 4;
    if (a >= 0.999) {
      rgba[i] = r;
      rgba[i + 1] = g;
      rgba[i + 2] = b;
      rgba[i + 3] = 255;
    } else {
      const ia = 1 - a;
      rgba[i] = Math.round(rgba[i] * ia + r * a);
      rgba[i + 1] = Math.round(rgba[i + 1] * ia + g * a);
      rgba[i + 2] = Math.round(rgba[i + 2] * ia + b * a);
      rgba[i + 3] = 255;
    }
  };

  const setRough = (x, y, val) => {
    if (x < 0 || x >= W) return;
    const yy = ((y % H) + H) % H;
    const i = (yy * W + x) * 4;
    rough[i] = val;
    rough[i + 1] = val;
    rough[i + 2] = val;
    rough[i + 3] = 255;
  };

  // División de las dos zonas (cobre en positivo +X, grafito en negativo -X)
  const splitX = Math.floor(W * 0.66);

  for (let y = 0; y < H; y++) {
    const brush = Math.sin(y * 0.72) * 3.5 + Math.sin(y * 2.3) * 2.0;
    for (let x = 0; x < W; x++) {
      const micro = (((x * 37 + y * 17) ^ (x * 13)) & 7) - 3.5;
      const d = brush + micro * 0.45;

      let r, g, b, rv;
      if (x >= splitX && x < splitX + 10) {
        // Banda fina champán-dorado separando ambas zonas
        r = 216 + d;
        g = 190 + d;
        b = 132 + d * 0.7;
        rv = 58;
      } else if (x >= splitX + 10) {
        // Zona positiva: cobre-bronce metálico sobrio
        r = 188 + d * 1.05;
        g = 114 + d * 0.75;
        b = 46 + d * 0.45;
        rv = 64 + micro * 1.8;
      } else {
        // Zona negativa: grafito satinado oscuro
        r = 32 + d * 0.55;
        g = 36 + d * 0.6;
        b = 43 + d * 0.65;
        rv = 78 + micro * 1.8;
      }

      // Ligeros bordes oscurecidos en los labios enrollados de los extremos
      const edge = Math.min(x, W - 1 - x);
      if (edge < 20) {
        const f = 0.65 + (edge / 20) * 0.35;
        r *= f;
        g *= f;
        b *= f;
      }

      setPx(
        x,
        y,
        Math.max(0, Math.min(255, Math.round(r))),
        Math.max(0, Math.min(255, Math.round(g))),
        Math.max(0, Math.min(255, Math.round(b)))
      );
      setRough(x, y, Math.max(40, Math.min(180, Math.round(rv))));
    }
  }

  // Segmento con antialiasing circular suave
  const drawSeg = (x1, y1, x2, y2, radius, color) => {
    const [cr, cg, cb] = color;
    const minX = Math.max(0, Math.floor(Math.min(x1, x2) - radius - 2));
    const maxX = Math.min(W - 1, Math.ceil(Math.max(x1, x2) + radius + 2));
    const minY = Math.floor(Math.min(y1, y2) - radius - 2);
    const maxY = Math.ceil(Math.max(y1, y2) + radius + 2);
    const dx = x2 - x1;
    const dy = y2 - y1;
    const lenSq = dx * dx + dy * dy;
    for (let y = minY; y <= maxY; y++) {
      for (let x = minX; x <= maxX; x++) {
        let t = lenSq > 0 ? ((x - x1) * dx + (y - y1) * dy) / lenSq : 0;
        t = Math.max(0, Math.min(1, t));
        const px = x1 + t * dx;
        const py = y1 + t * dy;
        const dist = Math.hypot(x - px, y - py);
        if (dist <= radius + 0.8) {
          const a = Math.max(0, Math.min(1, (radius + 0.8 - dist) / 1.4));
          setPx(x, y, cr, cg, cb, a);
        }
      }
    }
  };

  // Dibuja texto vectorial nítido leyendo de -X a +X (u creciente)
  // Tras rotateY(PI/2), +v va hacia ARRIBA cuando se mira desde -Y
  const drawTextVec = (text, xStart, yCenter, charW, charH, strokeR, color, flipV = true) => {
    let cx = xStart;
    for (const ch of text) {
      const strokes = VEC_GLIFOS[ch];
      const wAdv = ch === "." ? charW * 0.42 : charW * 1.18;
      if (strokes) {
        const w = ch === "." ? charW * 0.25 : charW;
        for (const poly of strokes) {
          for (let i = 0; i < poly.length - 1; i++) {
            const [ax, ay] = poly[i];
            const [bx, by] = poly[i + 1];
            const x1 = cx + ax * w;
            const x2 = cx + bx * w;
            const y1 = yCenter + (flipV ? (ay - 0.5) * charH : (0.5 - ay) * charH);
            const y2 = yCenter + (flipV ? (by - 0.5) * charH : (0.5 - by) * charH);
            drawSeg(x1, y1, x2, y2, strokeR, color);
          }
        }
      }
      cx += wAdv;
    }
  };

  const ivory = [236, 236, 230];
  const goldSoft = [228, 196, 132];
  const darkInk = [32, 24, 18];

  // Ángulos tras rotateY(PI/2):
  //   px = r*cos(a), py = r*sin(a) -> tras rotateY(PI/2): X = z, Y = y = r*sin(a), Z = -x = -r*cos(a)
  //   v = 0.0 -> +Z (arriba), v = 0.25 -> -Y (frente), v = 0.5 -> -Z (abajo), v = 0.75 -> +Y (atrás)
  // Mirando desde -Y (frente, v=0.25): +X a la derecha, +Z arriba (v decrece hacia +Z -> flipV=false).
  // Mirando desde +Z (cenital, v=0.0): +X a la derecha, +Y arriba (v decrece hacia -Y -> flipV=true).
  for (const [yc, flipV] of [
    [Math.floor(H * 0.0), false],
    [Math.floor(H * 0.25), false],
    [Math.floor(H * 0.5), false],
    [Math.floor(H * 0.75), false],
  ]) {
    drawTextVec("+", splitX + 115, yc, 110, 52, 8.0, darkInk, flipV);
    drawTextVec("-", 42, yc, 110, 52, 8.0, ivory, flipV);
    drawTextVec("AA", 215, yc, 106, 62, 8.0, ivory, flipV);
    drawTextVec("1.5V", 482, yc - 1, 42, 32, 3.8, goldSoft, flipV);
  }

  const colorTex = new THREE.DataTexture(rgba, W, H, THREE.RGBAFormat);
  colorTex.colorSpace = THREE.SRGBColorSpace;
  colorTex.wrapS = THREE.ClampToEdgeWrapping;
  colorTex.wrapT = THREE.RepeatWrapping;
  colorTex.needsUpdate = true;

  const roughTex = new THREE.DataTexture(rough, W, H, THREE.RGBAFormat);
  roughTex.wrapS = THREE.ClampToEdgeWrapping;
  roughTex.wrapT = THREE.RepeatWrapping;
  roughTex.needsUpdate = true;

  return { colorTex, roughTex };
}

// ----------------------------------------------------------------------------
// Materiales (4 mallas <= 6)
// ----------------------------------------------------------------------------
const { colorTex, roughTex } = makeWrapTextures();

const mats = {
  metalNickel: new THREE.MeshStandardMaterial({
    name: "metalNickel",
    color: 0xd2d6dc,
    roughness: 0.2,
    metalness: 0.92,
  }),
  wrapFoil: new THREE.MeshStandardMaterial({
    name: "wrapFoil",
    map: colorTex,
    roughnessMap: roughTex,
    roughness: 0.85, // multiplicado por roughTex (~0.25-0.32)
    metalness: 0.62,
  }),
  insulatorRing: new THREE.MeshStandardMaterial({
    name: "insulatorRing",
    color: 0x16191e,
    roughness: 0.72,
    metalness: 0.04,
  }),
};

// ----------------------------------------------------------------------------
// Construcción (perfil de revolución a lo largo de Z, luego rotado a +X)
// ----------------------------------------------------------------------------
const colBody = crearColector();
const SEGS = 48;

// 1. Funda metálica exterior con labios enrollados en ambos extremos
// Recorremos de -X (abajo) a +X (arriba) para normales hacia fuera.
// La textura u=0..1 va a lo largo del parámetro del perfil, así que creamos
// un cilindro/Lathe de UV exactas axiales para la funda.
const wrapProfile = [
  [5.45, X_NEG + 0.3],
  [6.35, X_NEG + 0.04],
  [6.78, X_NEG + 0.06],
  [7.04, X_NEG + 0.42],
  [R, X_NEG + 0.95],
  [R, X_NEG + 15.0],
  [R - 0.04, 8.2], // leve surco en la unión de colores
  [R, 8.4],
  [R, X_SHOULDER - 0.75],
  [7.02, X_SHOULDER - 0.22],
  [6.68, X_SHOULDER + 0.04],
  [6.15, X_SHOULDER + 0.08],
  [5.35, X_SHOULDER + 0.02],
];

const wrapGeo = revolucionZ(wrapProfile, SEGS).toNonIndexed();
// Remapeo exacto de UV sin salto en la costura: v = ángulo desde -Z (abajo), corrigiendo triángulos que cruzan 0 <-> 1
{
  const pos = wrapGeo.attributes.position;
  const uv = wrapGeo.attributes.uv;
  for (let i = 0; i < pos.count; i += 3) {
    const vs = [];
    for (let k = 0; k < 3; k++) {
      const idx = i + k;
      const px = pos.getX(idx);
      const py = pos.getY(idx);
      const pz = pos.getZ(idx);
      const u = THREE.MathUtils.clamp((pz - X_NEG) / (X_SHOULDER - X_NEG), 0, 1);
      // En local antes de rotateY(PI/2): +X local -> -Z mundo, -X local -> +Z mundo, +Y local -> +Y mundo
      let ang = Math.atan2(-py, -px); // 0 en +Z mundo, PI/2 en -Y mundo (frente), PI en -Z mundo (abajo)
      if (ang < 0) ang += Math.PI * 2;
      const v = ang / (Math.PI * 2);
      uv.setXY(idx, u, v);
      vs.push(v);
    }
    if (Math.max(...vs) - Math.min(...vs) > 0.5) {
      for (let k = 0; k < 3; k++) {
        if (vs[k] < 0.5) uv.setY(i + k, vs[k] + 1.0);
      }
    }
  }
  uv.needsUpdate = true;
}
wrapGeo.rotateY(Math.PI / 2); // +Z -> +X
colBody.add(mats.wrapFoil, wrapGeo);

// 2. Anillo aislante negro alrededor del botón positivo
const ringGeo = revolucionZ(
  [
    [5.48, X_SHOULDER - 0.04],
    [5.48, X_SHOULDER + 0.14],
    [5.25, X_SHOULDER + 0.22],
    [2.78, X_SHOULDER + 0.22],
    [2.78, X_SHOULDER + 0.02],
  ],
  36
);
ringGeo.rotateY(Math.PI / 2);
colBody.add(mats.insulatorRing, ringGeo);

// 3. Terminal positivo (placa base + botón redondeado con pequeño bisel)
const posGeo = revolucionZ(
  [
    [5.28, X_SHOULDER + 0.04],
    [3.35, X_SHOULDER + 0.18],
    [2.78, X_SHOULDER + 0.24],
    [BTN_R, X_SHOULDER + 0.36],
    [BTN_R, X_POS - 0.28],
    [BTN_R - 0.28, X_POS - 0.04],
    [BTN_R - 0.58, X_POS],
    [0.01, X_POS],
  ],
  36
);
posGeo.rotateY(Math.PI / 2);
colBody.add(mats.metalNickel, posGeo);

// 4. Base negativa metálica niquelada (con aro perimetral y placa central plana)
const negGeo = revolucionZ(
  [
    [0.01, X_NEG],
    [BASE_R - 0.45, X_NEG],
    [BASE_R, X_NEG + 0.14],
    [BASE_R + 0.35, X_NEG + 0.22],
    [5.65, X_NEG + 0.28],
    [5.65, X_NEG + 0.48],
  ],
  36
);
negGeo.rotateY(Math.PI / 2);
colBody.add(mats.metalNickel, negGeo);

// ----------------------------------------------------------------------------
// Escena y nodos según ficha.json
// ----------------------------------------------------------------------------
const scene = new THREE.Scene();
scene.add(colBody.buildGroup("body"));

for (const [name, x] of [
  ["pin_POS", X_POS],
  ["pin_NEG", X_NEG],
]) {
  const n = new THREE.Object3D();
  n.name = name;
  n.position.set(x, 0, 0);
  scene.add(n);
}

const outPath = join(dir, "modelo.glb");
const bytes = await exportarGLB(scene, outPath, { maxTextureSize: 1024 });
console.log(`pila-aa: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
