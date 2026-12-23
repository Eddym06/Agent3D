// .agents/skills/modelos-impresoras/scripts/kit-impresora.mjs
// Módulo reutilizable para construir y exportar modelos 3D procedurales de impresoras 3D (GLB) en Node + Three.js.
// Sistema de coordenadas obligatorio: milímetros (mm), +Z arriba, +X derecha, frente mirando a -Y.

import * as THREE from "three";
import { GLTFExporter } from "three/examples/jsm/exporters/GLTFExporter.js";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries, mergeVertices } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { writeFileSync } from "node:fs";
import { deflateSync } from "node:zlib";

// ============================================================================
// 1. Codificador PNG puro en Node + Shims mínimos para GLTFExporter
// ============================================================================
function crc32(buf) {
  let c = 0xffffffff;
  for (let i = 0; i < buf.length; i++) {
    c ^= buf[i];
    for (let k = 0; k < 8; k++) c = (c >>> 1) ^ (0xedb88320 & -(c & 1));
  }
  return (c ^ 0xffffffff) >>> 0;
}

function pngChunk(type, data) {
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length, 0);
  const t = Buffer.from(type, "ascii");
  const crcBuf = Buffer.alloc(4);
  crcBuf.writeUInt32BE(crc32(Buffer.concat([t, data])), 0);
  return Buffer.concat([len, t, data, crcBuf]);
}

function encodePNG(width, height, rgba) {
  const sig = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(width, 0);
  ihdr.writeUInt32BE(height, 4);
  ihdr[8] = 8;
  ihdr[9] = 6; // RGBA
  const stride = width * 4;
  const raw = Buffer.alloc((stride + 1) * height);
  for (let y = 0; y < height; y++) {
    raw[y * (stride + 1)] = 0;
    Buffer.from(rgba.buffer, rgba.byteOffset + y * stride, stride).copy(
      raw,
      y * (stride + 1) + 1
    );
  }
  const idat = deflateSync(raw, { level: 6 });
  return Buffer.concat([
    sig,
    pngChunk("IHDR", ihdr),
    pngChunk("IDAT", idat),
    pngChunk("IEND", Buffer.alloc(0)),
  ]);
}

export function instalarShimsNode() {
  if (typeof globalThis.FileReader === "undefined") {
    globalThis.FileReader = class FileReader {
      readAsArrayBuffer(blob) {
        blob.arrayBuffer().then((buf) => {
          this.result = buf;
          this.onloadend?.({ target: this });
          this.onload?.({ target: this });
        });
      }
      readAsDataURL(blob) {
        blob.arrayBuffer().then((buf) => {
          const mime = blob.type || "application/octet-stream";
          this.result = `data:${mime};base64,${Buffer.from(buf).toString("base64")}`;
          this.onloadend?.({ target: this });
          this.onload?.({ target: this });
        });
      }
    };
  }

  if (typeof globalThis.ImageData === "undefined") {
    globalThis.ImageData = class ImageData {
      constructor(data, width, height) {
        this.data = data;
        this.width = width;
        this.height = height;
      }
    };
  }

  if (typeof globalThis.OffscreenCanvas === "undefined") {
    globalThis.OffscreenCanvas = class OffscreenCanvas {
      constructor(w, h) {
        this._w = w;
        this._h = h;
        this._flipY = false;
        this._rgba = new Uint8ClampedArray(Math.max(1, w * h * 4));
      }
      get width() {
        return this._w;
      }
      set width(v) {
        this._w = v;
        this._rgba = new Uint8ClampedArray(Math.max(1, this._w * this._h * 4));
      }
      get height() {
        return this._h;
      }
      set height(v) {
        this._h = v;
        this._rgba = new Uint8ClampedArray(Math.max(1, this._w * this._h * 4));
      }
      getContext() {
        const self = this;
        return {
          fillStyle: "#000000",
          translate() {},
          scale(x, y) {
            if (y < 0) self._flipY = true;
          },
          fillRect(rx, ry, rw, rh) {
            const hex = this.fillStyle.startsWith("#") ? this.fillStyle.slice(1) : "000000";
            const r = parseInt(hex.slice(0, 2), 16) || 0;
            const g = parseInt(hex.slice(2, 4), 16) || 0;
            const b = parseInt(hex.slice(4, 6), 16) || 0;
            const d = self._rgba;
            for (let y = ry; y < Math.min(self._h, ry + rh); y++) {
              for (let x = rx; x < Math.min(self._w, rx + rw); x++) {
                const i = (y * self._w + x) * 4;
                d[i] = r;
                d[i + 1] = g;
                d[i + 2] = b;
                d[i + 3] = 255;
              }
            }
          },
          getImageData(sx, sy, sw, sh) {
            const out = new Uint8ClampedArray(sw * sh * 4);
            for (let y = 0; y < sh; y++) {
              const srcRow = ((sy + y) * self._w + sx) * 4;
              out.set(self._rgba.subarray(srcRow, srcRow + sw * 4), y * sw * 4);
            }
            return new ImageData(out, sw, sh);
          },
          drawImage(img, dx = 0, dy = 0, dw = self._w, dh = self._h) {
            const srcW = img.width;
            const srcH = img.height;
            const srcData = img._rgba || img.data;
            if (!srcData) return;
            for (let y = 0; y < dh; y++) {
              const sy = Math.min(srcH - 1, Math.floor((y * srcH) / dh));
              const ty = self._flipY ? dh - 1 - y : y;
              for (let x = 0; x < dw; x++) {
                const sx = Math.min(srcW - 1, Math.floor((x * srcW) / dw));
                const si = (sy * srcW + sx) * 4;
                const di = ((dy + ty) * self._w + (dx + x)) * 4;
                self._rgba[di] = srcData[si];
                self._rgba[di + 1] = srcData[si + 1];
                self._rgba[di + 2] = srcData[si + 2];
                self._rgba[di + 3] = srcData[si + 3];
              }
            }
          },
          putImageData(imgData) {
            const { width, height, data } = imgData;
            if (width !== self._w || height !== self._h) {
              self._w = width;
              self._h = height;
              self._rgba = new Uint8ClampedArray(width * height * 4);
            }
            if (!self._flipY) {
              self._rgba.set(data);
            } else {
              const row = width * 4;
              for (let y = 0; y < height; y++) {
                const src = (height - 1 - y) * row;
                self._rgba.set(data.subarray(src, src + row), y * row);
              }
            }
          },
        };
      }
      async convertToBlob({ type = "image/png" } = {}) {
        const png = encodePNG(this._w, this._h, this._rgba);
        return new Blob([png], { type });
      }
    };
  }
}

export async function exportarGLB(scene, outPath, opts = {}) {
  instalarShimsNode();
  const exporter = new GLTFExporter();
  const glbBuffer = await new Promise((resolve, reject) => {
    exporter.parse(
      scene,
      (result) => resolve(result),
      (err) => reject(err),
      { binary: true, maxTextureSize: opts.maxTextureSize ?? 512 }
    );
  });
  const buf = Buffer.from(glbBuffer);
  writeFileSync(outPath, buf);
  return buf.byteLength;
}

// ============================================================================
// 2. Texturas procedurales compactas (sin descargas, sin texto ni logos)
// ============================================================================
export function hash2(x, y) {
  let n = Math.imul(x, 374761393) + Math.imul(y, 668265263);
  n = (n ^ (n >>> 13)) * 1274126177;
  return ((n ^ (n >>> 16)) >>> 0) / 4294967295;
}

export function crearTexturasPEI({
  size = 384,
  xMin = -131,
  xMax = 131,
  yMin = -146,
  yMax = 141,
  borderHalfX = 125.5,
  borderHalfY = 125.5,
} = {}) {
  const albedo = new Uint8Array(size * size * 4);
  const rough = new Uint8Array(size * size * 4);

  for (let py = 0; py < size; py++) {
    for (let px = 0; px < size; px++) {
      const idx = (py * size + px) * 4;
      const xMm = xMin + (px / (size - 1)) * (xMax - xMin);
      const yMm = yMin + (py / (size - 1)) * (yMax - yMin);

      const n1 = hash2(px, py);
      const n2 = hash2(px >> 1, py >> 1);
      const n3 = hash2((px + 97) >> 2, (py + 41) >> 2);
      const sparkle = n1 > 0.935 ? (n1 - 0.935) * 11.0 : 0.0;
      const grain = n1 * 0.52 + n2 * 0.33 + n3 * 0.15 - 0.5;

      const ax = Math.abs(xMm);
      const ay = Math.abs(yMm);
      const inBox = ax <= borderHalfX + 0.6 && ay <= borderHalfY + 0.6;
      const onBorder =
        inBox &&
        (Math.abs(ax - borderHalfX) < 0.65 || Math.abs(ay - borderHalfY) < 0.65);

      const cInX = borderHalfX - 6.0;
      const cInY = borderHalfY - 6.0;
      const onCorner =
        (Math.abs(ax - cInX) < 0.55 && ay >= cInY - 8.5 && ay <= cInY) ||
        (Math.abs(ay - cInY) < 0.55 && ax >= cInX - 8.5 && ax <= cInX);

      let r = 49 + grain * 17 + sparkle * 36;
      let g = 45 + grain * 15 + sparkle * 31;
      let b = 39 + grain * 13 + sparkle * 21;

      if (onBorder) {
        r = 122;
        g = 112;
        b = 93;
      } else if (onCorner) {
        r = 95;
        g = 87;
        b = 74;
      }

      albedo[idx] = Math.max(0, Math.min(255, Math.round(r)));
      albedo[idx + 1] = Math.max(0, Math.min(255, Math.round(g)));
      albedo[idx + 2] = Math.max(0, Math.min(255, Math.round(b)));
      albedo[idx + 3] = 255;

      const rgVal = Math.max(
        92,
        Math.min(242, Math.round(178 + grain * 56 - sparkle * 80))
      );
      rough[idx] = rgVal;
      rough[idx + 1] = rgVal;
      rough[idx + 2] = rgVal;
      rough[idx + 3] = 255;
    }
  }

  const map = new THREE.DataTexture(albedo, size, size, THREE.RGBAFormat);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = THREE.ClampToEdgeWrapping;
  map.wrapT = THREE.ClampToEdgeWrapping;
  map.needsUpdate = true;

  const roughnessMap = new THREE.DataTexture(rough, size, size, THREE.RGBAFormat);
  roughnessMap.wrapS = THREE.ClampToEdgeWrapping;
  roughnessMap.wrapT = THREE.ClampToEdgeWrapping;
  roughnessMap.needsUpdate = true;

  return { map, roughnessMap };
}

export function crearTexturaCepillado({ w = 128, h = 64 } = {}) {
  const data = new Uint8Array(w * h * 4);
  for (let y = 0; y < h; y++) {
    const streak = (hash2(17, y) - 0.5) * 34;
    for (let x = 0; x < w; x++) {
      const idx = (y * w + x) * 4;
      const micro = (hash2(x >> 2, y) - 0.5) * 14;
      const v = Math.max(68, Math.min(218, Math.round(118 + streak + micro)));
      data[idx] = v;
      data[idx + 1] = v;
      data[idx + 2] = v;
      data[idx + 3] = 255;
    }
  }
  const tex = new THREE.DataTexture(data, w, h, THREE.RGBAFormat);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.needsUpdate = true;
  return tex;
}

// ============================================================================
// 3. Paleta base de materiales físicos calibrada para fondo claro y oscuro
// ============================================================================
export function crearMaterialesBase(peiOpts = {}) {
  const peiTex = crearTexturasPEI(peiOpts);
  const brushedTex = crearTexturaCepillado();

  return {
    // Dos tonos diferenciados de gris claro cálido arquitectónico (nunca blanco quemado sobre fondo claro)
    bodyPrimary: new THREE.MeshStandardMaterial({
      name: "bodyPrimary",
      color: 0xc3c1bc, // Gris claro cálido sobrio (carcasa principal)
      roughness: 0.48,
      metalness: 0.06,
    }),
    bodySecondary: new THREE.MeshStandardMaterial({
      name: "bodySecondary",
      color: 0xa6a49f, // Segundo tono gris cálido más profundo (carcasa secundaria / columnas / tapas)
      roughness: 0.44,
      metalness: 0.14,
    }),
    bodyAccent: new THREE.MeshStandardMaterial({
      name: "bodyAccent",
      color: 0x82807c, // Gris titanio cálido satinado (collarines, biseles, respaldos)
      roughness: 0.4,
      metalness: 0.24,
    }),
    darkMatte: new THREE.MeshStandardMaterial({
      name: "darkMatte",
      color: 0x2b2e33, // Plástico técnico grafito mate
      roughness: 0.56,
      metalness: 0.06,
    }),
    rubber: new THREE.MeshStandardMaterial({
      name: "rubber",
      color: 0x17191d, // Goma mate / silicona / correas / fundas
      roughness: 0.88,
      metalness: 0.02,
    }),
    steelPolished: new THREE.MeshStandardMaterial({
      name: "steelPolished",
      color: 0xc8cdd4, // Acero inoxidable pulido (sin quemarse bajo luz fuerte)
      roughness: 0.19,
      metalness: 0.9,
    }),
    aluminumBrushed: new THREE.MeshStandardMaterial({
      name: "aluminumBrushed",
      color: 0xaeb4bc, // Aluminio cepillado sobrio
      roughness: 0.4,
      roughnessMap: brushedTex,
      metalness: 0.78,
    }),
    pulleyMetal: new THREE.MeshStandardMaterial({
      name: "pulleyMetal",
      color: 0x4b5058, // Metal mecanizado oscuro/satinado para poleas (nunca blanco quemado)
      roughness: 0.46,
      metalness: 0.72,
    }),
    darkMetal: new THREE.MeshStandardMaterial({
      name: "darkMetal",
      color: 0x25282e, // Aluminio anodizado negro / tornillería pavonada
      roughness: 0.36,
      metalness: 0.78,
    }),
    brassNozzle: new THREE.MeshStandardMaterial({
      name: "brassNozzle",
      color: 0xcf9f3e, // Latón satinado para la boquilla
      roughness: 0.22,
      metalness: 0.9,
    }),
    peiPlate: new THREE.MeshStandardMaterial({
      name: "peiPlate",
      color: 0xffffff,
      map: peiTex.map,
      roughness: 0.84,
      roughnessMap: peiTex.roughnessMap,
      metalness: 0.28,
    }),
    peiEdge: new THREE.MeshStandardMaterial({
      name: "peiEdge",
      color: 0x3b3630, // Canto de chapa PEI
      roughness: 0.62,
      metalness: 0.34,
    }),
    glassScreen: new THREE.MeshStandardMaterial({
      name: "glassScreen",
      color: 0x070a0e, // Vidrio oscuro de pantalla táctil apagada
      roughness: 0.05,
      metalness: 0.16,
    }),
    glassClear: new THREE.MeshStandardMaterial({
      name: "glassClear",
      color: 0xe6e8ea, // Vidrio templado neutro y nítido para puertas/tapas de CoreXY cerradas
      roughness: 0.06,
      metalness: 0.05,
      transparent: true,
      opacity: 0.12,
      depthWrite: false,
    }),
    ptfeTube: new THREE.MeshStandardMaterial({
      name: "ptfeTube",
      color: 0xe3e7ec, // Tubo PTFE satinado
      roughness: 0.34,
      metalness: 0.02,
    }),
    redAccent: new THREE.MeshStandardMaterial({
      name: "redAccent",
      color: 0xa8322a, // Interruptor trasero / detalle mecánico sutil
      roughness: 0.46,
      metalness: 0.05,
    }),
  };
}

// Paleta oscura neutra para impresoras cerradas tipo grafito/pizarra (evita dominantes azuladas)
export function crearMaterialesOscuros(peiOpts = {}) {
  const base = crearMaterialesBase(peiOpts);
  return {
    ...base,
    darkMatte: new THREE.MeshStandardMaterial({
      name: "darkMatte",
      color: 0x2c2d2f, // Plástico técnico grafito neutro mate
      roughness: 0.56,
      metalness: 0.06,
    }),
    rubber: new THREE.MeshStandardMaterial({
      name: "rubber",
      color: 0x18181a, // Goma mate / silicona / correas / fundas neutras
      roughness: 0.88,
      metalness: 0.02,
    }),
    pulleyMetal: new THREE.MeshStandardMaterial({
      name: "pulleyMetal",
      color: 0x4e4f52, // Metal mecanizado neutro satinado para poleas
      roughness: 0.46,
      metalness: 0.72,
    }),
    darkMetal: new THREE.MeshStandardMaterial({
      name: "darkMetal",
      color: 0x262729, // Aluminio anodizado neutro / tornillería pavonada
      roughness: 0.36,
      metalness: 0.78,
    }),
    shellPanel: new THREE.MeshStandardMaterial({
      name: "shellPanel",
      color: 0x525254, // Paneles exteriores gris grafito neutro satinado
      roughness: 0.48,
      metalness: 0.14,
    }),
    shellPanelInset: new THREE.MeshStandardMaterial({
      name: "shellPanelInset",
      color: 0x474749, // Zona embutida con contraste tonal sutil
      roughness: 0.52,
      metalness: 0.12,
    }),
    shellFrame: new THREE.MeshStandardMaterial({
      name: "shellFrame",
      color: 0x3a3a3c, // Columnas, zócalo, marco de puerta y bisel superior
      roughness: 0.44,
      metalness: 0.18,
    }),
    shellTrim: new THREE.MeshStandardMaterial({
      name: "shellTrim",
      color: 0x6d6d70, // Biseles finos, tiradores y detalles satinados
      roughness: 0.36,
      metalness: 0.3,
    }),
    chamberWall: new THREE.MeshStandardMaterial({
      name: "chamberWall",
      color: 0x646466, // Revestimiento interior medio neutro para lectura a través del vidrio
      roughness: 0.58,
      metalness: 0.1,
    }),
    headCover: new THREE.MeshStandardMaterial({
      name: "headCover",
      color: 0x7f7f82, // Tapa frontal del cabezal algo más clara para destacar
      roughness: 0.38,
      metalness: 0.16,
    }),
    carbonFiber: new THREE.MeshStandardMaterial({
      name: "carbonFiber",
      color: 0x242426, // Tubos de fibra de carbono en tono neutro
      roughness: 0.34,
      metalness: 0.24,
    }),
    ledStrip: new THREE.MeshStandardMaterial({
      name: "ledStrip",
      color: 0xfff6e5,
      emissive: 0xffe8bf,
      emissiveIntensity: 1.5,
      roughness: 0.22,
      metalness: 0.0,
    }),
    lcdPanel: new THREE.MeshStandardMaterial({
      name: "lcdPanel",
      color: 0x141517, // Pantalla LCD monocroma apagada neutra (sin texto ni logos)
      roughness: 0.1,
      metalness: 0.2,
    }),
  };
}

// ============================================================================
// 4. Colector y fusión por material (mantiene <= 60 mallas y GLB ligero)
// ============================================================================
export function crearColector() {
  const map = new Map();
  return {
    add(mat, geom) {
      const g = geom;
      if (!g.attributes.normal) g.computeVertexNormals();
      if (!g.attributes.uv) {
        const count = g.attributes.position.count;
        const uv = new Float32Array(count * 2);
        const pos = g.attributes.position;
        for (let i = 0; i < count; i++) {
          uv[i * 2] = (pos.getX(i) + pos.getZ(i)) * 0.01;
          uv[i * 2 + 1] = (pos.getY(i) + pos.getZ(i)) * 0.01;
        }
        g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
      }
      if (!g.index) {
        const count = g.attributes.position.count;
        const idxArr = count > 65535 ? new Uint32Array(count) : new Uint16Array(count);
        for (let i = 0; i < count; i++) idxArr[i] = i;
        g.setIndex(new THREE.BufferAttribute(idxArr, 1));
      }
      for (const k of Object.keys(g.attributes)) {
        if (k !== "position" && k !== "normal" && k !== "uv") {
          g.deleteAttribute(k);
        }
      }
      if (!map.has(mat)) map.set(mat, []);
      map.get(mat).push(g);
    },
    buildGroup(name, pos = [0, 0, 0]) {
      const grp = new THREE.Group();
      grp.name = name;
      grp.position.set(pos[0], pos[1], pos[2]);
      for (const [mat, list] of map.entries()) {
        const rawMerged = mergeGeometries(list, false);
        if (!rawMerged) {
          throw new Error(`Error al fusionar mallas en ${name} (${mat.name})`);
        }
        const merged = mergeVertices(rawMerged, 1e-3);
        rawMerged.dispose();
        const mesh = new THREE.Mesh(merged, mat);
        mesh.name = `${name}_${mat.name}`;
        grp.add(mesh);
        list.forEach((g) => g.dispose());
      }
      return grp;
    },
  };
}

// ============================================================================
// 5. Primitivas geométricas de producto (extrusiones, revoluciones, domos, cables)
// ============================================================================
export function rectRedondeado(w, h, r) {
  const s = new THREE.Shape();
  const hw = w / 2;
  const hh = h / 2;
  const cr = Math.min(r, hw - 0.01, hh - 0.01);
  s.moveTo(-hw + cr, -hh);
  s.lineTo(hw - cr, -hh);
  s.absarc(hw - cr, -hh + cr, cr, -Math.PI / 2, 0, false);
  s.lineTo(hw, hh - cr);
  s.absarc(hw - cr, hh - cr, cr, 0, Math.PI / 2, false);
  s.lineTo(-hw + cr, hh);
  s.absarc(-hw + cr, hh - cr, cr, Math.PI / 2, Math.PI, false);
  s.lineTo(-hw, -hh + cr);
  s.absarc(-hw + cr, -hh + cr, cr, Math.PI, Math.PI * 1.5, false);
  return s;
}

export function huecoRectRedondeado(cx, cy, w, h, r) {
  const p = new THREE.Path();
  const hw = w / 2;
  const hh = h / 2;
  const cr = Math.min(r, hw - 0.01, hh - 0.01);
  p.moveTo(cx - hw + cr, cy - hh);
  p.absarc(cx - hw + cr, cy - hh + cr, cr, -Math.PI / 2, -Math.PI, true);
  p.lineTo(cx - hw, cy + hh - cr);
  p.absarc(cx - hw + cr, cy + hh - cr, cr, Math.PI, Math.PI / 2, true);
  p.lineTo(cx + hw - cr, cy + hh);
  p.absarc(cx + hw - cr, cy + hh - cr, cr, Math.PI / 2, 0, true);
  p.lineTo(cx + hw, cy - hh + cr);
  p.absarc(cx + hw - cr, cy - hh + cr, cr, 0, -Math.PI / 2, true);
  p.closePath();
  return p;
}

// Extrusión con bisel a lo largo de +Z desde z = 0 hasta z = totalH (nota: bevelSize expande el contorno XY!)
export function extruirZ(shape, totalH, bevel = 1.5, bevelSegs = 3, curveSegs = 12) {
  const b = Math.min(bevel, totalH * 0.42);
  const depth = Math.max(0.05, totalH - 2 * b);
  const g = new THREE.ExtrudeGeometry(shape, {
    depth,
    bevelEnabled: b > 0.01,
    bevelThickness: b,
    bevelSize: b,
    bevelSegments: bevelSegs,
    curveSegments: curveSegs,
  });
  g.translate(0, 0, b);
  return g;
}

// Extrusión centrada en X (plano 2D de la forma: shape.x -> Y, shape.y -> +Z)
export function extruirX(shapeYZ, totalW, bevel = 1.2, bevelSegs = 3, curveSegs = 12) {
  const g = extruirZ(shapeYZ, totalW, bevel, bevelSegs, curveSegs);
  g.translate(0, 0, -totalW / 2);
  g.rotateY(Math.PI / 2);
  g.rotateX(Math.PI / 2);
  return g;
}

// Extrusión centrada en Y (plano 2D de la forma: shape.x -> X, shape.y -> +Z)
export function extruirY(shapeXZ, totalD, bevel = 1.2, bevelSegs = 3, curveSegs = 12) {
  const g = extruirZ(shapeXZ, totalD, bevel, bevelSegs, curveSegs);
  g.translate(0, 0, -totalD / 2);
  g.rotateX(Math.PI / 2);
  return g;
}

// Revolución alrededor de +Z: pts = [[radio, z], ...]
export function revolucionZ(pts, segs = 24) {
  const v2 = pts.map(([r, z]) => new THREE.Vector2(r, z));
  const g = new THREE.LatheGeometry(v2, segs);
  g.rotateX(Math.PI / 2);
  return g;
}

export function cilindro(rTop, rBot, len, axis = "z", segs = 18) {
  const g = new THREE.CylinderGeometry(rTop, rBot, len, segs);
  if (axis === "z") g.rotateX(Math.PI / 2);
  else if (axis === "x") g.rotateZ(-Math.PI / 2);
  return g;
}

export function cajaRedondeada(dx, dy, dz, r = 1.5, segs = 3) {
  const cr = Math.min(r, dx * 0.45, dy * 0.45, dz * 0.45);
  return new RoundedBoxGeometry(dx, dy, dz, segs, cr);
}

// Tapa frontal con doble curvatura suave real (superelipsoide continuo sin aristas vivas ni caras planas)
export function tapaAbombada({
  width = 53.6,
  height = 48.2,
  depth = 12.0,
  dome = 4.2,
  segsU = 36,
  segsV = 28,
  recess = null, // { zOffset, innerR, outerR, depth }
} = {}) {
  // Partimos de una esfera continua para tener normales 100% suaves en todo el contorno sin pliegues de caja
  const g = new THREE.SphereGeometry(1, segsU, segsV);
  const pos = g.attributes.position;
  const hw = width / 2;
  const hd = depth / 2;
  const hh = height / 2;
  const spow = (v, p) => Math.sign(v) * Math.pow(Math.abs(v), p);

  for (let i = 0; i < pos.count; i++) {
    const sx = pos.getX(i);
    const sy = pos.getY(i);
    const sz = pos.getZ(i);

    // Superelipsoide suave: contorno redondeado en XZ (p=0.34), frente abombado continuo en -Y (p=0.68)
    let x = hw * spow(sx, 0.34);
    let z = hh * spow(sz, 0.34);
    let y = sy < 0 ? -hd * Math.pow(-sy, 0.66) : hd * Math.pow(sy, 0.32);

    // Ligero estrechamiento ergonómico hacia el mentón inferior (z < 0)
    if (z < 0) {
      const chinT = Math.min(1, -z / hh);
      x *= 1 - 0.055 * chinT * chinT;
    }

    // Curvatura extra suave en el frente (-Y) y cavidad circular limpia si se pide
    if (sy < 0) {
      const nx = Math.min(1, Math.abs(x) / hw);
      const nz = Math.min(1, Math.abs(z) / hh);
      const crown = Math.cos(nx * (Math.PI / 2)) * Math.cos(nz * (Math.PI / 2));
      y -= dome * 0.35 * crown * (-sy);

      if (recess) {
        const rd = Math.hypot(x, z - (recess.zOffset ?? 0));
        const rIn = recess.innerR ?? 10.2;
        const rOut = recess.outerR ?? 13.0;
        if (rd <= rIn) {
          y += recess.depth;
        } else if (rd < rOut) {
          const t = (rOut - rd) / (rOut - rIn);
          const smooth = t * t * (3 - 2 * t);
          y += recess.depth * smooth;
        }
      }
    }

    pos.setXYZ(i, x, y, z);
  }
  pos.needsUpdate = true;
  g.computeVertexNormals();
  return g;
}

export function tuboCurvo(points, radius, tubSegs = 32, radSegs = 10) {
  const curve = new THREE.CatmullRomCurve3(
    points.map((p) => new THREE.Vector3(p[0], p[1], p[2]))
  );
  return new THREE.TubeGeometry(curve, tubSegs, radius, radSegs, false);
}

// ============================================================================
// 6. Piezas mecánicas reutilizables (tornillos, guías MGN, correas, poleas)
// ============================================================================
export function addTornilloAllen(col, mats, x, y, z, axis = "z", r = 1.6, h = 0.7, dir = 1) {
  const head = cilindro(r, r, h, axis, 12);
  const offset = (dir * h) / 2;
  if (axis === "z") head.translate(x, y, z + offset);
  else if (axis === "y") head.translate(x, y + offset, z);
  else head.translate(x + offset, y, z);
  col.add(mats.darkMetal, head);

  const socket = cilindro(r * 0.46, r * 0.46, 0.28, axis, 6);
  const sOff = dir * (h + 0.04);
  if (axis === "z") socket.translate(x, y, z + sOff);
  else if (axis === "y") socket.translate(x, y + sOff, z);
  else socket.translate(x + sOff, y, z);
  col.add(mats.rubber, socket);
}

// Guía lineal perfilada tipo MGN a lo largo del eje X (cara frontal mirando a -Y)
export function addGuiaLinealMGNX(
  col,
  mats,
  { length = 306, yFront = 23.0, depth = 6.8, zCenter = 49.0, height = 12.0, boltStep = 25 } = {}
) {
  const hh = height / 2;
  const yBack = yFront + depth;
  const mgn = new THREE.Shape();
  mgn.moveTo(yBack, zCenter - hh);
  mgn.lineTo(yFront + 0.5, zCenter - hh);
  mgn.lineTo(yFront, zCenter - hh + 0.6);
  mgn.lineTo(yFront, zCenter - hh * 0.6);
  mgn.lineTo(yFront + 1.6, zCenter - hh * 0.43);
  mgn.lineTo(yFront, zCenter - hh * 0.27);
  mgn.lineTo(yFront, zCenter + hh * 0.27);
  mgn.lineTo(yFront + 1.6, zCenter + hh * 0.43);
  mgn.lineTo(yFront, zCenter + hh * 0.6);
  mgn.lineTo(yFront, zCenter + hh - 0.6);
  mgn.lineTo(yFront + 0.5, zCenter + hh);
  mgn.lineTo(yBack, zCenter + hh);
  mgn.closePath();

  col.add(mats.steelPolished, extruirX(mgn, length, 0.25, 1, 4));

  const lim = Math.floor((length / 2 - 12) / boltStep) * boltStep;
  for (let bx = -lim; bx <= lim; bx += boltStep) {
    addTornilloAllen(col, mats, bx, yFront, zCenter, "y", 1.5, 0.45, -1);
  }
}

// Correa GT2 dentada a lo largo de Y
export function addCorreaGT2Y(
  col,
  mats,
  { x = 0, yCenter = 0, z = 45.8, width = 7.0, length = 348, thick = 2.4, pitch = 8 } = {}
) {
  const belt = cajaRedondeada(width, length, thick, 0.4, 1);
  belt.translate(x, yCenter, z);
  col.add(mats.rubber, belt);

  const half = length / 2 - 10;
  for (let by = -half; by <= half; by += pitch) {
    const tooth = new THREE.BoxGeometry(width - 0.2, 1.8, 0.7);
    tooth.translate(x, yCenter + by, z + thick / 2 + 0.2);
    col.add(mats.darkMatte, tooth);
  }
}

// Polea metálica mecanizada con bridas y eje (tono oscuro/satinado para evitar reflejos quemados)
export function addPoleaConBridas(
  col,
  mats,
  { x = 0, y = 0, z = 0, axis = "x", radius = 6.2, width = 9.5, flangeR = 7.6 } = {}
) {
  const body = cilindro(radius, radius, width, axis, 20);
  body.translate(x, y, z);
  col.add(mats.pulleyMetal, body);

  const fOff = width / 2 + 0.55;
  for (const s of [-1, 1]) {
    const fl = cilindro(flangeR, flangeR, 1.1, axis, 20);
    if (axis === "x") fl.translate(x + s * fOff, y, z);
    else if (axis === "y") fl.translate(x, y + s * fOff, z);
    else fl.translate(x, y, z + s * fOff);
    col.add(mats.darkMetal, fl);
  }

  const axle = cilindro(2.2, 2.2, width + 3.4, axis, 12);
  axle.translate(x, y, z);
  col.add(mats.darkMetal, axle);
}

// Rotor de ventilador con aspas inclinadas (sin apariencia de emblema de marca)
export function addRotorVentilador(
  col,
  mats,
  {
    x = 0,
    y = 0,
    z = 0,
    radius = 20,
    axis = "y",
    bladeCount = 7,
    hubRatio = 0.31,
    thickness = 2.2,
    bladeThick = 1.2,
    pitch = 0.45,
  } = {}
) {
  const hubR = radius * hubRatio;
  const hub = cilindro(hubR, hubR, thickness, axis, 18);
  hub.translate(x, y, z);
  col.add(mats.darkMetal, hub);

  const bladeLen = radius - hubR - 0.8;
  const bladeMid = hubR + bladeLen * 0.48;
  const bladeW = radius * 0.25;
  for (let i = 0; i < bladeCount; i++) {
    const a = (i / bladeCount) * Math.PI * 2;
    const b = new THREE.BoxGeometry(bladeW, bladeThick, bladeLen);
    if (axis === "y") {
      b.rotateY(pitch);
      b.translate(0, 0, bladeMid);
      b.rotateY(a);
    } else if (axis === "x") {
      b.rotateZ(Math.PI / 2);
      b.rotateX(pitch);
      b.translate(0, 0, bladeMid);
      b.rotateX(a);
    } else {
      b.rotateX(Math.PI / 2);
      b.rotateZ(pitch);
      b.translate(bladeMid, 0, 0);
      b.rotateZ(a);
    }
    b.translate(x, y, z);
    col.add(mats.darkMatte, b);
  }
}

// Husillo trapezoidal Z (p. ej. T8) con rosca fina y realista (sin efecto "escalera")
export function addHusilloZ(
  col,
  mats,
  {
    x = 0,
    y = 0,
    zStart = 40,
    zEnd = 340,
    rOuter = 4.0,
    rInner = 3.35,
    pitch = 3.6,
    ribHeight = 1.25,
    segs = 12,
  } = {}
) {
  const len = zEnd - zStart;
  const core = cilindro(rInner, rInner, len, "z", segs);
  core.translate(x, y, zStart + len / 2);
  col.add(mats.pulleyMetal, core);

  const rings = Math.floor(len / pitch);
  for (let i = 1; i < rings; i++) {
    const rz = zStart + i * pitch;
    const rib = new THREE.CylinderGeometry(rOuter, rOuter, ribHeight, segs, 1, false);
    rib.rotateX(Math.PI / 2);
    rib.translate(x, y, rz);
    col.add(mats.aluminumBrushed, rib);
  }
}
