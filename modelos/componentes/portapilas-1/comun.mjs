// componentes/portapilas-1/comun.mjs
// Generador compartido para portapilas abiertos AA (1, 2 y 4 celdas).
// Unidades: mm, +Z arriba, origen en el centro de la base (cara inferior z = 0).

import * as THREE from "three";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import {
  exportarGLB,
  crearColector,
  rectRedondeado,
  cilindro,
  cajaRedondeada,
  tuboCurvo,
} from "../../.agents/skills/componentes-electronicos/scripts/kit-electronica.mjs";

const BODY_L = 58.5; // x de -29.25 a +29.25
const BODY_H = 14.65; // deja margen para el relieve "+" y "-" hasta z = 15.0
const WALL_END = 2.6; // pared exterior en ambos extremos (x interno en +-26.65)
const X_OUT = BODY_L / 2; // 29.25
const X_IN = X_OUT - WALL_END; // 26.65
const CELL_Z = 8.3;
const CELL_R = 7.4; // diámetro hueco 14.8 (pila 14.2 entra con holgura)
const WALL_SIDE = 1.15;

// Materiales compartidos
export function crearMaterialesPortapilas() {
  return {
    holderBlack: new THREE.MeshStandardMaterial({
      name: "holderBlack",
      color: 0x1b1f24,
      roughness: 0.62,
      metalness: 0.04,
    }),
    contactNickel: new THREE.MeshStandardMaterial({
      name: "contactNickel",
      color: 0xcfd4dc,
      roughness: 0.24,
      metalness: 0.9,
    }),
    wireRed: new THREE.MeshStandardMaterial({
      name: "wireRed",
      color: 0xb62624,
      roughness: 0.54,
      metalness: 0.04,
    }),
    wireBlack: new THREE.MeshStandardMaterial({
      name: "wireBlack",
      color: 0x121417,
      roughness: 0.62,
      metalness: 0.04,
    }),
    solderSilver: new THREE.MeshStandardMaterial({
      name: "solderSilver",
      color: 0xd8dce2,
      roughness: 0.2,
      metalness: 0.92,
    }),
  };
}

function addCaja(col, mat, dx, dy, dz, x, y, z, r = 0, segs = 1) {
  const g = r > 0 ? cajaRedondeada(dx, dy, dz, r, segs) : new THREE.BoxGeometry(dx, dy, dz);
  g.translate(x, y, z);
  col.add(mat, g);
}

// Signo "+" o "-" en relieve sobre el plástico
function addRelieveSigno(col, mat, signo, x, y, z, size = 3.2, thick = 0.42, height = 0.35) {
  const h = new THREE.BoxGeometry(size, thick, height);
  h.translate(x, y, z + height / 2);
  col.add(mat, h);
  if (signo === "+") {
    const v = new THREE.BoxGeometry(thick, size, height);
    v.translate(x, y, z + height / 2);
    col.add(mat, v);
  }
}

// Muelle cónico helicoidal en el extremo negativo de una celda
function addMuelleConico(col, mat, cy, xWall, dirIn) {
  // xWall: pared interior (+X o -X); dirIn: +1 (mira a +X) o -1 (mira a -X)
  // El muelle parte pegado a la placa en xWall + dirIn*0.3 y termina en x = +-25.25
  const pts = [];
  const turns = 4.2;
  const steps = 46;
  const rStart = 4.6;
  const rEnd = 1.65;
  const len = 3.1; // holgura realista de muelle sin comprimir hasta ligeramente por dentro de 25.25
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const ang = t * turns * Math.PI * 2;
    const r = rStart + (rEnd - rStart) * t;
    const px = xWall + dirIn * (0.28 + t * len);
    const py = cy + Math.cos(ang) * r;
    const pz = CELL_Z + Math.sin(ang) * r;
    pts.push([px, py, pz]);
  }
  col.add(mat, tuboCurvo(pts, 0.32, 44, 6));
}

// Placa metálica plana contra la pared interior (base común para muelle y positivo)
function addPlacaContacto(col, mat, cy, xWall, dirIn, isPos) {
  const plateT = 0.35;
  const plateW = 9.4;
  const plateH = 9.6;
  const px = xWall + dirIn * (plateT / 2 + 0.05);
  addCaja(col, mat, plateT, plateW, plateH, px, cy, CELL_Z, 0.08, 1);

  if (isPos) {
    // Resalte metálico estampado que alcanza x = +-25.25 (centro de la pila)
    const bumpLen = Math.abs((dirIn > 0 ? -25.25 : 25.25) - (xWall + dirIn * plateT));
    const bx = xWall + dirIn * (plateT + bumpLen / 2);
    const bump = cilindro(2.85, 2.35, Math.max(0.8, bumpLen), "x", 16);
    if (dirIn < 0) bump.rotateZ(Math.PI);
    bump.translate(bx, cy, CELL_Z);
    col.add(mat, bump);
  }
}

// Tira metálica de unión a lo largo de la pared interior (eje Y)
function addPuenteY(col, mat, xWall, dirIn, y1, y2, z = CELL_Z, h = 4.6) {
  const lo = Math.min(y1, y2);
  const hi = Math.max(y1, y2);
  const t = 0.32;
  const px = xWall + dirIn * (t / 2 + 0.06);
  addCaja(col, mat, t, hi - lo + 2.0, h, px, (lo + hi) / 2, z, 0, 1);
}

// Retorno plano de cobre/níquel pegado a la pared lateral interior desde +X hasta -X
function addRetornoLateral(col, mat, yWall, xFrom = X_IN - 0.1, xTo = -X_IN + 0.1, z = 2.4) {
  const len = Math.abs(xFrom - xTo);
  addCaja(col, mat, len, 0.28, 1.8, (xFrom + xTo) / 2, yWall, z, 0, 1);
  // Bajadas verticales en los dos extremos hasta z = 2.4
  addCaja(col, mat, 0.28, 1.8, CELL_Z - z + 0.9, xFrom, yWall, (CELL_Z + z) / 2, 0, 1);
  addCaja(col, mat, 0.28, 1.8, CELL_Z - z + 0.9, xTo, yWall, (CELL_Z + z) / 2, 0, 1);
}

// Construye un nodo contactos_* según el arreglo de polaridades y tipo de unión
function buildContactos(mats, nodeName, variantKey, cellYs, posDirs, bodyW) {
  const col = crearColector();
  const mat = mats.contactNickel;
  const n = cellYs.length;
  const yReturnPos = bodyW / 2 - WALL_SIDE - 0.22; // cara interior lateral +Y para retorno

  // 1. Contactos individuales en cada celda
  for (let i = 0; i < n; i++) {
    const cy = cellYs[i];
    const posAtPlusX = posDirs[i] === "+X";
    if (posAtPlusX) {
      addPlacaContacto(col, mat, cy, X_IN, -1, true);
      addPlacaContacto(col, mat, cy, -X_IN, +1, false);
      addMuelleConico(col, mat, cy, -X_IN, +1);
    } else {
      addPlacaContacto(col, mat, cy, -X_IN, +1, true);
      addPlacaContacto(col, mat, cy, X_IN, -1, false);
      addMuelleConico(col, mat, cy, X_IN, -1);
    }
  }

  // 2. Chapas de unión según la variante
  if (variantKey === "unica") {
    // 1 pila: +X es positivo, retorna a -X para salir al cable rojo
    addRetornoLateral(col, mat, yReturnPos);
    addPuenteY(col, mat, -X_IN, +1, cellYs[0], 2.0, 4.0, 2.2); // hacia salida POS (y=2)
    addPuenteY(col, mat, -X_IN, +1, cellYs[0], -2.0, 4.0, 2.2); // hacia salida NEG (y=-2)
  } else if (variantKey === "serie") {
    // Conecta positivo de celda i con negativo de celda i+1 (caen en la misma pared!)
    for (let i = 0; i < n - 1; i++) {
      const sameWall = posDirs[i] === "+X" ? X_IN : -X_IN;
      const dirIn = sameWall > 0 ? -1 : +1;
      addPuenteY(col, mat, sameWall, dirIn, cellYs[i], cellYs[i + 1]);
    }
    // NEG sale de celda 1 (siempre en -X); POS sale de última celda
    const lastIsMinusX = posDirs[n - 1] === "-X";
    if (!lastIsMinusX) {
      addRetornoLateral(col, mat, yReturnPos);
      addPuenteY(col, mat, X_IN, -1, cellYs[n - 1], yReturnPos);
      addPuenteY(col, mat, -X_IN, +1, yReturnPos, 2.0, 4.0, 2.2);
    } else {
      addPuenteY(col, mat, -X_IN, +1, cellYs[n - 1], 2.0, 4.0, 2.2);
    }
    addPuenteY(col, mat, -X_IN, +1, cellYs[0], -2.0, 4.0, 2.2);
  } else if (variantKey === "paralelo") {
    // Todos los positivos juntos en +X, todos los negativos juntos en -X
    addPuenteY(col, mat, X_IN, -1, cellYs[0], cellYs[n - 1]);
    addPuenteY(col, mat, -X_IN, +1, cellYs[0], cellYs[n - 1]);
    // Retorno de +X hacia salida POS en -X
    addPuenteY(col, mat, X_IN, -1, cellYs[n - 1], yReturnPos);
    addRetornoLateral(col, mat, yReturnPos);
    addPuenteY(col, mat, -X_IN, +1, yReturnPos, 2.0, 4.0, 2.2);
  } else if (variantKey === "mixto") {
    // 4 pilas: (1 || 2) en serie con (3 || 4)
    // Celdas 1,2: +X; celdas 3,4: -X
    // Paralelo 1 y 2 en -X (NEG)
    addPuenteY(col, mat, -X_IN, +1, cellYs[0], cellYs[1]);
    // Unión serie-paralelo de los cuatro en +X
    addPuenteY(col, mat, X_IN, -1, cellYs[0], cellYs[3]);
    // Paralelo 3 y 4 en -X (POS)
    addPuenteY(col, mat, -X_IN, +1, cellYs[2], cellYs[3]);
    // Bajadas limpias a las salidas de cable
    addPuenteY(col, mat, -X_IN, +1, cellYs[0], -2.0, 4.0, 2.0);
    addPuenteY(col, mat, -X_IN, +1, cellYs[3], 2.0, 4.0, 2.0);
  }

  // Pequeñas orejetas internas de soldadura en las entradas de cable rojo (+2) y negro (-2)
  for (const wy of [-2.0, 2.0]) {
    addCaja(col, mat, 0.9, 1.8, 1.8, -X_IN + 0.3, wy, 4.0, 0.1, 1);
  }

  return col.buildGroup(nodeName);
}

// Forma de una pared lateral / tabique con escotadura superior para sacar la pila
function makeSideWallShape(hWall = BODY_H) {
  const s = new THREE.Shape();
  s.moveTo(-X_OUT, 0);
  s.lineTo(X_OUT, 0);
  s.lineTo(X_OUT, hWall - 0.5);
  s.lineTo(X_OUT - 0.5, hWall);
  // Escotadura central cómoda para los dedos
  s.lineTo(13.5, hWall);
  s.quadraticCurveTo(9.0, hWall, 7.2, 8.2);
  s.lineTo(-7.2, 8.2);
  s.quadraticCurveTo(-9.0, hWall, -13.5, hWall);
  s.lineTo(-X_OUT + 0.5, hWall);
  s.lineTo(-X_OUT, hWall - 0.5);
  s.closePath();
  return s;
}

// Construye un portapilas completo a partir de su carpeta (lee ficha.json y soporta --solo)
export async function construirPortapilas(dir) {
  const ficha = JSON.parse(readFileSync(join(dir, "ficha.json"), "utf8"));
  const [bodyL, bodyW, bodyH] = ficha.medidas.cuerpo;
  const baseT = ficha.medidas.base_grosor; // 1.5 mm
  const holeR = ficha.medidas.agujero_diametro / 2; // 1.6 mm (3.2 mm)
  const cellYs = Object.entries(ficha.marcas)
    .filter(([k]) => k.startsWith("celda_"))
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([, v]) => v.en[1]);
  const screwMarks = Object.entries(ficha.marcas)
    .filter(([k]) => k.startsWith("tornillo_"))
    .map(([, v]) => [v.en[0], v.en[1]]);
  const wallH = BODY_H; // 14.65 mm para que relieves queden <= 15.0 mm

  // Leer bandera --solo <variante>
  const soloIdx = process.argv.indexOf("--solo");
  const soloVar = soloIdx >= 0 ? process.argv[soloIdx + 1] : null;

  const mats = crearMaterialesPortapilas();
  const colBody = crearColector();

  // 1. Base con dos agujeros avellanados reales (z = 0 a 1.5)
  const baseShape = rectRedondeado(bodyL, bodyW, 1.4);
  for (const [hx, hy] of screwMarks) {
    const hole = new THREE.Path();
    hole.absarc(hx, hy, holeR, 0, Math.PI * 2, true);
    baseShape.holes.push(hole);
  }
  const baseGeo = new THREE.ExtrudeGeometry(baseShape, {
    depth: baseT,
    bevelEnabled: false,
    curveSegments: 16,
  });
  colBody.add(mats.holderBlack, baseGeo);

  // Anillo avellanado cónico en la cara superior de cada agujero de montaje
  for (const [hx, hy] of screwMarks) {
    const csk = new THREE.CylinderGeometry(holeR + 1.15, holeR + 0.02, 0.9, 20, 1, true);
    csk.rotateX(Math.PI / 2);
    csk.index?.array.reverse?.();
    csk.computeVertexNormals();
    csk.translate(hx, hy, baseT - 0.44);
    colBody.add(mats.holderBlack, csk);
  }

  // 2. Paredes de extremo en -X y +X
  for (const side of [-1, 1]) {
    const ex = side * (X_OUT - WALL_END / 2);
    addCaja(colBody, mats.holderBlack, WALL_END, bodyW, wallH, ex, 0, wallH / 2, 0.45, 2);
  }

  // 3. Paredes laterales exteriores con escotadura central
  const sideWallShape = makeSideWallShape(wallH);
  for (const sy of [-1, 1]) {
    const g = new THREE.ExtrudeGeometry(sideWallShape, {
      depth: WALL_SIDE,
      bevelEnabled: false,
      curveSegments: 10,
    });
    g.rotateX(Math.PI / 2);
    const yPos = sy > 0 ? bodyW / 2 : -bodyW / 2 + WALL_SIDE;
    g.translate(0, yPos, 0);
    colBody.add(mats.holderBlack, g);
  }

  // 4. Tabiques interiores entre celdas (para 2 y 4 pilas), librando los agujeros de tornillo
  for (let i = 0; i < cellYs.length - 1; i++) {
    const divY = (cellYs[i] + cellYs[i + 1]) / 2;
    const clearXs = screwMarks.filter(([, hy]) => Math.abs(hy - divY) < 2.2).map(([hx]) => hx).sort((a, b) => a - b);
    const dShape = makeSideWallShape(wallH - 0.8);
    if (clearXs.length > 0) {
      // Reescribe el borde inferior con arcos para dejar despejadas las cabezas de tornillo
      const s = new THREE.Shape();
      const hW = wallH - 0.8;
      s.moveTo(-X_OUT, 0);
      for (const cx of clearXs) {
        const rClear = 3.1;
        s.lineTo(cx - rClear, 0);
        s.absarc(cx, 1.5, rClear, Math.PI, 0, true);
        s.lineTo(cx + rClear, 0);
      }
      s.lineTo(X_OUT, 0);
      s.lineTo(X_OUT, hW - 0.5);
      s.lineTo(X_OUT - 0.5, hW);
      s.lineTo(13.5, hW);
      s.quadraticCurveTo(9.0, hW, 7.2, 8.2);
      s.lineTo(-7.2, 8.2);
      s.quadraticCurveTo(-9.0, hW, -13.5, hW);
      s.lineTo(-X_OUT + 0.5, hW);
      s.lineTo(-X_OUT, hW - 0.5);
      s.closePath();
      const g = new THREE.ExtrudeGeometry(s, { depth: 0.95, bevelEnabled: false, curveSegments: 10 });
      g.rotateX(Math.PI / 2);
      g.translate(0, divY + 0.475, 0);
      colBody.add(mats.holderBlack, g);
    } else {
      const g = new THREE.ExtrudeGeometry(dShape, { depth: 0.95, bevelEnabled: false, curveSegments: 10 });
      g.rotateX(Math.PI / 2);
      g.translate(0, divY + 0.475, 0);
      colBody.add(mats.holderBlack, g);
    }
  }

  // 5. Cunas curvas y pestañas flexibles superiores para sujetar cada pila AA
  for (const cy of cellYs) {
    // Dos pares de pestañas que abrazan la pila por encima de su ecuador (z = 8.3)
    for (const tx of [-17.5, 17.5]) {
      for (const sy of [-1, 1]) {
        const yTab = cy + sy * (CELL_R - 0.35);
        const tab = new THREE.BoxGeometry(4.2, 0.85, 2.2);
        tab.rotateX(sy * 0.42);
        tab.translate(tx, yTab, CELL_Z + 4.4);
        colBody.add(mats.holderBlack, tab);
      }
    }

    // Dos nervios de cuna curva por celda apoyados en la base (rotateY(PI/2): +X -> -Z abajo)
    for (const rx of [-7.5, 7.5]) {
      const saddle = new THREE.Shape();
      const rIn = CELL_R + 0.05;
      const rOut = CELL_R + 0.85;
      const a0 = -Math.PI * 0.34;
      const a1 = Math.PI * 0.34;
      saddle.absarc(0, 0, rIn, a0, a1, false);
      saddle.absarc(0, 0, rOut, a1, a0, true);
      saddle.closePath();
      const g = new THREE.ExtrudeGeometry(saddle, { depth: 1.4, bevelEnabled: false, curveSegments: 16 });
      g.rotateY(Math.PI / 2);
      g.translate(rx - 0.7, cy, CELL_Z);
      colBody.add(mats.holderBlack, g);
    }
  }

  // 6. Relieves "+" y "-" junto a la salida de cables (-X) y en portapilas-1 dentro de la cuna
  addRelieveSigno(colBody, mats.holderBlack, "+", -X_OUT + 1.3, 4.4, wallH, 2.2, 0.44, 0.32);
  addRelieveSigno(colBody, mats.holderBlack, "-", -X_OUT + 1.3, -4.4, wallH, 2.2, 0.44, 0.32);
  if (cellYs.length === 1) {
    addRelieveSigno(colBody, mats.holderBlack, "+", 20.5, 0, baseT, 3.6, 0.65, 0.35);
    addRelieveSigno(colBody, mats.holderBlack, "-", -20.5, 0, baseT, 3.6, 0.65, 0.35);
  }

  // 7. Salida de cables rojo (+2) y negro (-2) por -X hasta los pines en x = -33, z = 4
  const pinPOS = ficha.pines.POS.en;
  const pinNEG = ficha.pines.NEG.en;
  for (const [pinPos, wireMat] of [
    [pinPOS, mats.wireRed],
    [pinNEG, mats.wireBlack],
  ]) {
    const startX = -X_OUT + 0.4;
    const tipX = pinPos[0];
    const metalLen = 0.55;
    const wireLen = Math.abs(tipX - startX) - metalLen;
    const wire = cilindro(0.72, 0.72, wireLen, "x", 12);
    wire.translate(startX - wireLen / 2, pinPos[1], pinPos[2]);
    colBody.add(wireMat, wire);

    // Pasacables / relieve de goma moldeado en la pared
    const boot = cilindro(1.05, 1.05, 0.7, "x", 12);
    boot.translate(-X_OUT - 0.15, pinPos[1], pinPos[2]);
    colBody.add(mats.holderBlack, boot);

    // Punta metálica estañada justo en pin_POS / pin_NEG (0.00 mm)
    const tip = cilindro(0.42, 0.42, metalLen + 0.1, "x", 10);
    tip.translate(tipX + (metalLen + 0.1) / 2, pinPos[1], pinPos[2]);
    colBody.add(mats.solderSilver, tip);
  }

  // ----------------------------------------------------------------------------
  // Escena y nodos
  // ----------------------------------------------------------------------------
  const scene = new THREE.Scene();
  scene.add(colBody.buildGroup("body"));

  for (const [nodeName, spec] of Object.entries(ficha.variantes)) {
    const vKey = nodeName.replace(/^contactos_/, "");
    if (soloVar && vKey !== soloVar) continue;
    scene.add(buildContactos(mats, nodeName, vKey, cellYs, spec.positivo_de_cada_celda, bodyW));
  }

  // Pines vacíos
  for (const [name, p] of Object.entries(ficha.pines)) {
    const n = new THREE.Object3D();
    n.name = "pin_" + name;
    n.position.set(...p.en);
    scene.add(n);
  }

  // Marcas vacías
  for (const [name, m] of Object.entries(ficha.marcas)) {
    const n = new THREE.Object3D();
    n.name = name;
    n.position.set(...m.en);
    scene.add(n);
  }

  const outPath = join(dir, "modelo.glb");
  const bytes = await exportarGLB(scene, outPath);
  const tag = soloVar ? ` [solo ${soloVar}]` : "";
  console.log(`${ficha.componente}${tag}: exportado ${outPath} (${(bytes / 1024).toFixed(1)} kB)`);
}
