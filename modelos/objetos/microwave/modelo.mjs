// objetos/microwave/modelo.mjs
// Microondas moderno de sobremesa en grafito claro, apagado, con reloj 10:24 encendido.
// Unidades: mm. +Z arriba. Origen: centro de la huella en z=0. Frente mirando a -Y.

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  exportarGLB,
  crearColector,
  extruirZ,
  rectRedondeado,
  huecoRectRedondeado,
  cilindro,
  cajaRedondeada,
  hash2,
} from "../../.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const FICHA = JSON.parse(readFileSync(join(__dirname, "ficha.json"), "utf8"));
const OUT_GLB = join(__dirname, "modelo.glb");

// ============================================================================
// 1. Cotas (ficha.json)
// ============================================================================
const [BODY_W, BODY_D, BODY_H] = FICHA.medidas.cuerpo; // [480, 350, 280]
const FOOT_H = FICHA.medidas.patas; // 8 mm
const [WIN_W, WIN_H] = FICHA.medidas.ventana; // [300, 170]

const BODY_Z0 = FOOT_H; // 8
const BODY_Z1 = FOOT_H + BODY_H; // 288
const BODY_CZ = (BODY_Z0 + BODY_Z1) * 0.5; // 148
const FRONT_Y = -BODY_D * 0.5; // -175
const BACK_Y = BODY_D * 0.5; // +175

// Puerta izquierda y panel de control derecho (con rendija real de 4 mm)
const DOOR_X0 = -236;
const DOOR_X1 = 126;
const DOOR_W = DOOR_X1 - DOOR_X0; // 362
const DOOR_CX = (DOOR_X0 + DOOR_X1) * 0.5; // -55
const DOOR_Z0 = 16;
const DOOR_Z1 = 280;
const DOOR_H = DOOR_Z1 - DOOR_Z0; // 264
const DOOR_CZ = (DOOR_Z0 + DOOR_Z1) * 0.5; // 148
const DOOR_T = 13.0;
const DOOR_FRONT_Y = FRONT_Y - DOOR_T; // -188

const PANEL_X0 = 130;
const PANEL_X1 = 236;
const PANEL_W = PANEL_X1 - PANEL_X0; // 106
const PANEL_CX = (PANEL_X0 + PANEL_X1) * 0.5; // 183
const PANEL_FRONT_Y = FRONT_Y - 10.0; // -185

// Ventana (300 x 170 mm) ligeramente desplazada a la izquierda para dejar sitio al tirador
const WIN_CX = -62;
const WIN_CZ = 148;

// ============================================================================
// 2. Texturas: grafito claro microtexturizado, acero cepillado y RGBA generadas
// ============================================================================
function loadRGBA(filename, w, h, repeat = false) {
  const buf = readFileSync(join(__dirname, filename));
  const data = new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength);
  const tex = new THREE.DataTexture(data, w, h, THREE.RGBAFormat);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.flipY = false;
  tex.wrapS = repeat ? THREE.RepeatWrapping : THREE.ClampToEdgeWrapping;
  tex.wrapT = repeat ? THREE.RepeatWrapping : THREE.ClampToEdgeWrapping;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  tex.generateMipmaps = true;
  tex.needsUpdate = true;
  return tex;
}

function crearGrafitoClaro(size = 256) {
  const alb = new Uint8Array(size * size * 4);
  const rgh = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      // Micrograno muy fino de pintura al polvo (sin bloques gruesos)
      const n1 = hash2(x, y) - 0.5;
      const g = n1 * 4.5;
      const i = (y * size + x) * 4;
      // Grafito claro satinado mate (tono cálido neutro que combina con salvia y roble)
      alb[i] = Math.max(0, Math.min(255, Math.round(118 + g)));
      alb[i + 1] = Math.max(0, Math.min(255, Math.round(121 + g)));
      alb[i + 2] = Math.max(0, Math.min(255, Math.round(124 + g)));
      alb[i + 3] = 255;

      const rv = Math.max(108, Math.min(156, Math.round(132 + n1 * 18)));
      rgh[i] = rv;
      rgh[i + 1] = rv;
      rgh[i + 2] = rv;
      rgh[i + 3] = 255;
    }
  }
  const map = new THREE.DataTexture(alb, size, size, THREE.RGBAFormat);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.RepeatWrapping;
  map.magFilter = THREE.LinearFilter;
  map.minFilter = THREE.LinearMipmapLinearFilter;
  map.generateMipmaps = true;
  map.needsUpdate = true;

  const roughnessMap = new THREE.DataTexture(rgh, size, size, THREE.RGBAFormat);
  roughnessMap.wrapS = THREE.RepeatWrapping;
  roughnessMap.wrapT = THREE.RepeatWrapping;
  roughnessMap.magFilter = THREE.LinearFilter;
  roughnessMap.minFilter = THREE.LinearMipmapLinearFilter;
  roughnessMap.generateMipmaps = true;
  roughnessMap.needsUpdate = true;
  return { map, roughnessMap };
}

function crearQuadFrontal(x0, z0, x1, z1, y, uMax = 1, vMax = 1) {
  // Normal hacia -Y; con flipY=false: u=0 izq(-X), u=1 der(+X), v=0 arriba(+Z), v=1 abajo(-Z)
  const pos = new Float32Array([
    x0, y, z0,
    x1, y, z0,
    x1, y, z1,
    x0, y, z1,
  ]);
  const uv = new Float32Array([
    0, vMax,
    uMax, vMax,
    uMax, 0,
    0, 0,
  ]);
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  g.setIndex([0, 1, 2, 0, 2, 3]);
  g.computeVertexNormals();
  return g;
}

// ============================================================================
// 3. Materiales
// ============================================================================
const tGraph = crearGrafitoClaro(256);
const tPanel = loadRGBA("panel.rgba", 320, 832, false);
const tHora = loadRGBA("hora.rgba", 256, 96, false);
const tTrama = loadRGBA("trama.rgba", 256, 256, true);

const mats = {
  cuerpo: new THREE.MeshStandardMaterial({
    name: "grafito_claro",
    map: tGraph.map,
    roughnessMap: tGraph.roughnessMap,
    roughness: 1.0,
    metalness: 0.28,
  }),
  puertaMarco: new THREE.MeshStandardMaterial({
    name: "marco_puerta",
    color: 0x26292e,
    roughness: 0.34,
    metalness: 0.14,
  }),
  trama: new THREE.MeshStandardMaterial({
    name: "trama_ventana",
    map: tTrama,
    roughness: 0.45,
    metalness: 0.35,
  }),
  panel: new THREE.MeshStandardMaterial({
    name: "panel_control",
    map: tPanel,
    roughness: 0.38,
    metalness: 0.08,
  }),
  hora: new THREE.MeshStandardMaterial({
    name: "hora",
    map: tHora,
    emissive: new THREE.Color(0xffffff),
    emissiveMap: tHora,
    emissiveIntensity: 0.95,
    roughness: 0.22,
    metalness: 0.05,
  }),
  acero: new THREE.MeshStandardMaterial({
    name: "acero_tirador",
    color: 0xc8cace,
    roughness: 0.26,
    metalness: 0.90,
  }),
  cavidad: new THREE.MeshStandardMaterial({
    name: "cavidad_rejilla",
    color: 0x16181c,
    roughness: 0.92,
    metalness: 0.05,
  }),
  goma: new THREE.MeshStandardMaterial({
    name: "goma_patas",
    color: 0x222529,
    roughness: 0.92,
    metalness: 0.03,
  }),
};

// ============================================================================
// 4. Ensamblado
// ============================================================================
const col = crearColector();

// 4.1 Cuerpo principal grafito claro (480 x 350 x 280 mm, z = 8..288)
const chassis = cajaRedondeada(BODY_W, BODY_D, BODY_H, 5.5, 3);
chassis.translate(0, 0, BODY_CZ);
col.add(mats.cuerpo, chassis);

// Ranura fina frontal oscura entre carcasa y puerta/panel (da sensación de puerta separada)
const frontShadow = cajaRedondeada(BODY_W - 10, 4.0, BODY_H - 12, 3.0, 2);
frontShadow.translate(0, FRONT_Y - 1.2, BODY_CZ);
col.add(mats.cavidad, frontShadow);

// 4.2 Patas de goma cilíndricas (8 mm altura exacta en z = 0..8.8)
for (const [fx, fy] of [[-194, -128], [194, -128], [-194, 128], [194, 128]]) {
  const foot = cilindro(17.0, 18.5, FOOT_H + 1.0, "z", 20);
  foot.translate(fx, fy, (FOOT_H + 1.0) * 0.5);
  col.add(mats.goma, foot);
}

// 4.3 Puerta frontal con ventana hueca de profundidad real (marco extruido con agujero)
const doorShape = rectRedondeado(DOOR_W, DOOR_H, 6.0);
// En coordenadas locales del shape: X relativo a DOOR_CX, Y relativo a DOOR_CZ
doorShape.holes.push(huecoRectRedondeado(WIN_CX - DOOR_CX, WIN_CZ - DOOR_CZ, WIN_W, WIN_H, 10.0));
const doorGeo = extruirZ(doorShape, DOOR_T - 2.0, 1.4, 2, 10);
doorGeo.rotateX(Math.PI / 2); // (x, y, z) -> (x, -z, y)
// Tras rotar: local z=0..totalH queda en y=0..-totalH; trasladamos a FRONT_Y - 2
doorGeo.translate(DOOR_CX, FRONT_Y - 2.0, DOOR_CZ);
col.add(mats.puertaMarco, doorGeo);

// Fondo oscuro con trama fina perforada DENTRO de la ventana (profundidad real ~7 mm)
const meshGeo = crearQuadFrontal(
  WIN_CX - WIN_W * 0.5 - 2,
  WIN_CZ - WIN_H * 0.5 - 2,
  WIN_CX + WIN_W * 0.5 + 2,
  WIN_CZ + WIN_H * 0.5 + 2,
  FRONT_Y - 4.2,
  12.0,
  7.0
);
col.add(mats.trama, meshGeo);

// Marco biselado fino metálico en el borde interior de la ventana
const winTrimShape = rectRedondeado(WIN_W + 6, WIN_H + 6, 11.5);
winTrimShape.holes.push(huecoRectRedondeado(0, 0, WIN_W, WIN_H, 9.5));
const winTrimGeo = extruirZ(winTrimShape, 2.2, 0.5, 1, 8);
winTrimGeo.rotateX(Math.PI / 2);
winTrimGeo.translate(WIN_CX, DOOR_FRONT_Y + 2.0, WIN_CZ);
col.add(mats.cuerpo, winTrimGeo);

// 4.4 Tirador vertical de acero cepillado (y max = -209, dentro de límite -215)
const HANDLE_X = 104;
const HANDLE_Z0 = 60;
const HANDLE_Z1 = 236;
const HANDLE_BAR_Y = DOOR_FRONT_Y - 19.0; // -207

// Soportes horizontales redondeados del tirador hacia la puerta
for (const sz of [HANDLE_Z0 + 18, HANDLE_Z1 - 18]) {
  const stand = cajaRedondeada(10.0, 22.0, 12.0, 2.5, 2);
  stand.translate(HANDLE_X, DOOR_FRONT_Y - 9.0, sz);
  col.add(mats.acero, stand);
}
// Barra vertical ergonómica de esquinas redondeadas
const handleBar = cajaRedondeada(13.0, 8.5, HANDLE_Z1 - HANDLE_Z0, 3.6, 2);
handleBar.translate(HANDLE_X, HANDLE_BAR_Y, (HANDLE_Z0 + HANDLE_Z1) * 0.5);
col.add(mats.acero, handleBar);

// 4.5 Panel de control derecho (106 x 264 mm)
const panelBlock = cajaRedondeada(PANEL_W, 10.0, DOOR_H, 5.0, 2);
panelBlock.translate(PANEL_CX, FRONT_Y - 5.0, DOOR_CZ);
col.add(mats.puertaMarco, panelBlock);

// Cara frontal texturizada con etiquetas en español (panel.rgba)
const panelFace = crearQuadFrontal(
  PANEL_X0 + 1.5,
  DOOR_Z0 + 1.5,
  PANEL_X1 - 1.5,
  DOOR_Z1 - 1.5,
  PANEL_FRONT_Y - 0.15,
  1,
  1
);
col.add(mats.panel, panelFace);

// Reloj digital encendido "10:24" (material obligatorio "hora")
// En panel.py (SW=640, SH=1664): caja del reloj en x=68..572, y=72..224
const mapPanelX = (px) => PANEL_X0 + 1.5 + (px / 640) * (PANEL_W - 3.0);
const mapPanelZ = (py) => DOOR_Z1 - 1.5 - (py / 1664) * (DOOR_H - 3.0);

const horaGeo = crearQuadFrontal(
  mapPanelX(76),
  mapPanelZ(218),
  mapPanelX(564),
  mapPanelZ(78),
  PANEL_FRONT_Y - 0.65,
  1,
  1
);
col.add(mats.hora, horaGeo);

// Mando giratorio físico (centro en py=820 del panel)
const DIAL_CZ = mapPanelZ(820);
const dialBody = cilindro(20.5, 22.0, 12.5, "y", 28);
dialBody.translate(PANEL_CX, PANEL_FRONT_Y - 6.0, DIAL_CZ);
col.add(mats.acero, dialBody);

const dialCap = cilindro(17.8, 18.2, 2.0, "y", 24);
dialCap.translate(PANEL_CX, PANEL_FRONT_Y - 12.4, DIAL_CZ);
col.add(mats.puertaMarco, dialCap);

// Pequeña marca indicadora en el mando giratorio (12 en punto)
const dialTick = cajaRedondeada(2.2, 2.4, 7.5, 0.5, 1);
dialTick.translate(PANEL_CX, PANEL_FRONT_Y - 13.0, DIAL_CZ + 10.5);
col.add(mats.acero, dialTick);

// Moldura metálica fina bajo el botón "Abrir" (sin tapar el texto pintado)
const openAccent = cajaRedondeada(
  mapPanelX(490) - mapPanelX(150),
  2.0,
  2.2,
  0.8,
  1
);
openAccent.translate(PANEL_CX, PANEL_FRONT_Y - 0.9, mapPanelZ(1432));
col.add(mats.acero, openAccent);

// 4.6 Rejilla lateral izquierda (-X) HECHA con hueco oscuro y lamas reales
const VENT_Z0 = 138;
const VENT_Z1 = 248;
const VENT_Y0 = -112;
const VENT_Y1 = 52;
const ventRecess = cajaRedondeada(4.0, VENT_Y1 - VENT_Y0, VENT_Z1 - VENT_Z0, 3.0, 1);
ventRecess.translate(-BODY_W * 0.5 + 1.2, (VENT_Y0 + VENT_Y1) * 0.5, (VENT_Z0 + VENT_Z1) * 0.5);
col.add(mats.cavidad, ventRecess);

const nSlats = 9;
for (let i = 0; i < nSlats; i++) {
  const z = VENT_Z0 + 8.0 + (i / (nSlats - 1)) * (VENT_Z1 - VENT_Z0 - 16.0);
  const slat = cajaRedondeada(3.2, VENT_Y1 - VENT_Y0 - 8.0, 4.2, 1.0, 1);
  slat.translate(-BODY_W * 0.5 + 0.1, (VENT_Y0 + VENT_Y1) * 0.5, z);
  col.add(mats.cuerpo, slat);
}

// 4.7 Trasera realista (+Y): chapa de servicio con respiradero pequeño
const backPlate = cajaRedondeada(BODY_W - 76, 4.5, BODY_H - 54, 4.0, 2);
backPlate.translate(0, BACK_Y + 0.8, BODY_CZ - 4.0);
col.add(mats.cuerpo, backPlate);

// Rejilla trasera superior derecha (donde suele ir el extractor)
const rearVent = cajaRedondeada(110, 3.2, 58, 3.0, 1);
rearVent.translate(-90, BACK_Y + 2.2, BODY_CZ + 42);
col.add(mats.cavidad, rearVent);
for (let i = 0; i < 6; i++) {
  const z = BODY_CZ + 19 + i * 9.2;
  const s = cajaRedondeada(102, 2.2, 3.4, 0.8, 1);
  s.translate(-90, BACK_Y + 2.8, z);
  col.add(mats.cuerpo, s);
}

// ============================================================================
// 5. Exportación
// ============================================================================
const scene = new THREE.Scene();
const body = col.buildGroup("body", FICHA.nodos.body.en);
scene.add(body);

const bytes = await exportarGLB(scene, OUT_GLB, { maxTextureSize: 1024 });
console.log(`Generado ${OUT_GLB} (${(bytes / 1024).toFixed(1)} kB)`);