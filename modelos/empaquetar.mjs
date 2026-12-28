// node empaquetar.mjs <modelo.glb> <salida.glb>: mismas piezas y texturas, con posiciones de 16 bits, normales de 8 e índices cortos. Three.js lo lee sin descompresor.
import { readFileSync, writeFileSync } from "node:fs";
const [src, dst] = process.argv.slice(2), b = readFileSync(src), jl = b.readUInt32LE(12), j = JSON.parse(b.subarray(20, 20 + jl)), bin = b.subarray(28 + jl), out = [], views = []; let size = 0, worst = 0;
const put = (buf, more = {}) => { const pad = (4 - (size % 4)) % 4; out.push(Buffer.alloc(pad)); size += pad; views.push({ buffer: 0, byteOffset: size, byteLength: buf.length, ...more }); out.push(buf); size += buf.length; return views.length - 1; };
const N = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 }, KIND = { 5120: [Int8Array, 1], 5121: [Uint8Array, 1], 5123: [Uint16Array, 2], 5125: [Uint32Array, 4], 5126: [Float32Array, 4] };
const read = (i) => { const a = j.accessors[i], v = j.bufferViews[a.bufferView], n = N[a.type], [K, w] = KIND[a.componentType], st = v.byteStride ?? n * w, o = (v.byteOffset ?? 0) + (a.byteOffset ?? 0), r = new K(a.count * n), d = new DataView(bin.buffer, bin.byteOffset); const g = { 5120: "getInt8", 5121: "getUint8", 5123: "getUint16", 5125: "getUint32", 5126: "getFloat32" }[a.componentType]; for (let k = 0; k < a.count; k++) for (let c = 0; c < n; c++) r[k * n + c] = d[g](o + k * st + c * w, true); return r; };
const accessors = [], acc = (arr, componentType, type, more, stride) => { accessors.push({ bufferView: put(Buffer.from(arr.buffer, arr.byteOffset, arr.byteLength), { target: type === "SCALAR" ? 34963 : 34962, ...(stride ? { byteStride: stride } : {}) }), componentType, count: arr.length / (stride ? stride / arr.BYTES_PER_ELEMENT : N[type]), type, ...more }); return accessors.length - 1; };
const seen = new Set();
// Un nodo que solo se ha desplazado puede venir como matriz: la aplicación y el comprobador lo quieren como `translation`
for (const n of j.nodes) if (n.matrix && n.matrix.slice(0, 12).every((x, i) => x === (i % 5 ? 0 : 1))) { n.translation = n.matrix.slice(12, 15); delete n.matrix; }
for (const n of j.nodes) {
  if (n.mesh === undefined) continue;
  if (seen.has(n.mesh) || n.matrix || n.translation || n.rotation || n.scale || n.children) throw new Error("Malla repetida, movida o con hijos: " + n.name);
  seen.add(n.mesh);
  const prims = j.meshes[n.mesh].primitives, all = prims.map((p) => read(p.attributes.POSITION)), lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
  for (const p of all) p.forEach((x, i) => { lo[i % 3] = Math.min(lo[i % 3], x); hi[i % 3] = Math.max(hi[i % 3], x); });
  const mid = lo.map((x, i) => (x + hi[i]) / 2), half = Math.max(...lo.map((x, i) => (hi[i] - x) / 2)) || 1;
  n.translation = mid; n.scale = [half, half, half]; worst = Math.max(worst, half / 32767 / 2);
  prims.forEach((p, k) => {
    const pos = all[k], c = pos.length / 3, q = new Int16Array(c * 4), nor = read(p.attributes.NORMAL), m = new Int8Array(c * 4), at = { min: [32767, 32767, 32767], max: [-32767, -32767, -32767] };
    for (let i = 0; i < c; i++) for (let a = 0; a < 3; a++) { const v = Math.round(((pos[i * 3 + a] - mid[a]) / half) * 32767); q[i * 4 + a] = v; at.min[a] = Math.min(at.min[a], v); at.max[a] = Math.max(at.max[a], v); m[i * 4 + a] = Math.round(nor[i * 3 + a] * 127); }
    const attributes = { POSITION: acc(q, 5122, "VEC3", { normalized: true, ...at }, 8), NORMAL: acc(m, 5120, "VEC3", { normalized: true }, 4) };
    const mat = j.materials[p.material], textured = n.name?.startsWith("pantalla") /* ahí dibuja la aplicación */ || mat.normalTexture || mat.occlusionTexture || mat.emissiveTexture || mat.pbrMetallicRoughness?.baseColorTexture || mat.pbrMetallicRoughness?.metallicRoughnessTexture;
    if (textured && p.attributes.TEXCOORD_0 !== undefined) attributes.TEXCOORD_0 = acc(read(p.attributes.TEXCOORD_0), 5126, "VEC2");
    if (p.attributes.COLOR_0 !== undefined) { // Color por vértice: un byte por canal, con alfa para que quede alineado
      const color = read(p.attributes.COLOR_0), n3 = color.length / c, rgba = new Uint8Array(c * 4).fill(255);
      for (let i = 0; i < c; i++) for (let a = 0; a < n3; a++) rgba[i * 4 + a] = Math.round(color[i * n3 + a] * 255);
      attributes.COLOR_0 = acc(rgba, 5121, "VEC4", { normalized: true });
    }
    const ix = p.indices === undefined ? Uint32Array.from({ length: c }, (_, i) => i) : read(p.indices);
    p.attributes = attributes; p.indices = c < 65536 ? acc(Uint16Array.from(ix), 5123, "SCALAR") : acc(Uint32Array.from(ix), 5125, "SCALAR");
  });
}
for (const im of j.images ?? []) { const v = j.bufferViews[im.bufferView]; im.bufferView = put(Buffer.from(bin.subarray(v.byteOffset ?? 0, (v.byteOffset ?? 0) + v.byteLength))); }
Object.assign(j, { accessors, bufferViews: views }); for (const k of ["extensionsUsed", "extensionsRequired"]) j[k] = [...new Set([...(j[k] ?? []), "KHR_mesh_quantization"])];
j.asset = { version: "2.0", generator: "Agent3D" };
out.push(Buffer.alloc((4 - (size % 4)) % 4)); size += (4 - (size % 4)) % 4; j.buffers = [{ byteLength: size }];
let head = Buffer.from(JSON.stringify(j)); head = Buffer.concat([head, Buffer.alloc((4 - (head.length % 4)) % 4, 32)]);
const h = Buffer.alloc(20); h.write("glTF"); h.writeUInt32LE(2, 4); h.writeUInt32LE(28 + head.length + size, 8); h.writeUInt32LE(head.length, 12); h.write("JSON", 16);
const t = Buffer.alloc(8); t.writeUInt32LE(size); t.write("BIN\0", 4);
writeFileSync(dst, Buffer.concat([h, head, t, ...out])); console.log(`${src}: ${Math.round(b.length / 1024)} → ${Math.round((28 + head.length + size) / 1024)} kB, redondeo máximo ${worst.toFixed(4)} mm`);
