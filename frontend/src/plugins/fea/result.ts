/** Resultado de un cálculo de resistencia. Formato A3DR, descrito en backend/agent3d/plugins/fea/results.py. */
import { BufferAttribute, BufferGeometry, DataTexture, LinearFilter, ShaderMaterial, SRGBColorSpace } from "three";
import type { Vec3 } from "../../core/scene";

export type FieldKey = "von_mises" | "displacement" | "plastic" | "layers" | "shape" | "temperature" | "lift";
export interface Spot { value: number; unit: string; point: Vec3; world_point: Vec3; face: string | null }
export interface Summary {
  study: string; title: string; part: string; part_name: string; material: string; material_name: string; model: "linear" | "plastic" | "hyperelastic" | "large";
  quality: "draft" | "normal" | "fine"; draft: boolean; max_von_mises: Spot & { mesh_dependent: boolean; why: "fixture" | "corner" | null }; max_away: Spot | null; max_displacement: Spot;
  strength: { yield: number | null; ultimate: number | null; basis: "yield" | "ultimate" | null }; factor: number | null; factor_away: number | null; max_stretch_percent: number | null;
  applied: Vec3; weight: number; reactions: { fixture?: string; name: string; force: Vec3; magnitude: number }[]; equilibrium_error_percent: number | null;
  plastic: { max_strain_percent: number; load_reached_percent: number; collapse_percent: number | null; gives_way_percent: number | null; permanent_mm: number | null } | null;
  layers: { normal: Vec3; max_tension: Spot; orientation_chosen: boolean; factor_if_half?: number; strength?: number; factor?: number } | null;
  flex?: { curve: [number, number][]; reach_mm: number; force_n: number; stiffness_n_mm: number | null; limit_percent: number | null; max_strain_percent: number | null } | null;
  joined?: { friction: number; escapes: string[]; pairs: { a: string; b: string; names: [string, string]; normal_n: number; shear_n: number; friction_used_percent: number | null; pressure_mpa: number; state: "holds" | "near" | "slips" | "apart" }[] };
  convergence: { levels: { elements: number; max_von_mises: number; max_away: number; max_displacement: number }[]; settled: boolean; message: string } | null;
  mesh: { nodes: number; elements: number; size_mm: number }; warnings: string[]; assumptions: string[]; physical_test: string; seconds: number;
}
/** Un resultado de formas: vibraciones. No lleva tensiones ni milímetros. */
export interface Mode { mode: number; direction_text: string; world_point: Vec3; mass_percent: { x: number; y: number; z: number } }
export interface ShapesSummary {
  kind: "modes"; study: string | null; title: string; part: string; draft: boolean; free: boolean; first_mode_hz: number; modes: Mode[];
  resonances: { mode: number }[]; crossings: { mode: number }[];
  mesh: Summary["mesh"]; warnings: string[]; assumptions: string[]; physical_test: string; seconds: number;
}
/** Con cuánta carga se dobla de golpe. Sin formas si nada la comprime. */
export interface BucklingSummary extends Pick<ShapesSummary, "mesh" | "warnings" | "assumptions" | "physical_test" | "seconds" | "part" | "draft"> {
  kind: "buckling"; load_factor: number | null; load_n: number | null; material_factor: number | null; governs: "buckling" | "material" | null; modes: { direction_text: string }[];
}
/** Temperatura final. Tensión y factor solo si el estudio sujeta la pieza. */
export interface ThermalSummary {
  kind: "thermal"; part: string; draft: boolean; max_temperature: Spot; min_temperature: Spot; softening: { temperature: number; exceeded: boolean; volume_percent: number };
  expansion: Spot | null; max_von_mises: Spot | null; max_away: Spot | null; factor: number | null; factor_away: number | null;
  heat: { index: number; kind: "temperature" | "power" | "air"; heat_w: number }[];
}
/** Cuánto se curva al soltarla de la cama. `basis` dice si se comprobó con piezas de verdad. */
export interface WarpSummary {
  kind: "warp"; part: string; warp_mm: number; basis: "measured" | "reference" | "estimated"; compensation?: { base: "supported" | "flat"; before_mm: number; left_mm: number; likely_mm: number } | null; worst: Spot; bed_pull: Spot; material_name: string; air: number; air_from?: { from: string; why: string };
  calibration: { factor: number; pieces: number; blind_error_percent?: number };
}
export interface ShapeInfo { title: string; value: number; unit: string }
export interface FieldInfo { key: FieldKey; unit: string; min: number; max: number }
export interface Result {
  id: string; title: string; geometry: string; design: string; created: number; summary: Summary; fields: FieldInfo[]; faces: string[];
  positions: Float32Array; displacement: Float32Array; values: Partial<Record<FieldKey, Float32Array>>; triangles: Uint32Array; owner: Uint32Array;
  /** Un resultado de formas: qué es cada una y sus desplazamientos, sin tamaño (máximo 1). */
  shapes?: ShapeInfo[]; forms?: Float32Array[];
}

const kindIn = (r: Result) => (r.summary as unknown as { kind?: string }).kind;
export const shapesOf = (r: Result | null): ShapesSummary | null => (r && kindIn(r) === "modes" ? (r.summary as unknown as ShapesSummary) : null);
export const bucklingOf = (r: Result | null): BucklingSummary | null => (r && kindIn(r) === "buckling" ? (r.summary as unknown as BucklingSummary) : null);
export const thermalOf = (r: Result | null): ThermalSummary | null => (r && kindIn(r) === "thermal" ? (r.summary as unknown as ThermalSummary) : null);
export const warpOf = (r: Result | null): WarpSummary | null => (r && kindIn(r) === "warp" ? (r.summary as unknown as WarpSummary) : null);
/** ¿Hay algo que pintar? Una pieza que nada comprime no tiene forma de pandear. */
export const drawable = (r: Result) => !!r.forms || r.fields.length > 0;

export function decodeResult(buffer: ArrayBuffer): Result {
  const view = new DataView(buffer);
  if (buffer.byteLength < 12 || new TextDecoder().decode(new Uint8Array(buffer, 0, 4)) !== "A3DR" || view.getUint32(4, true) !== 1) throw new Error("A3DR");
  const size = view.getUint32(8, true);
  const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 12, size))) as Omit<Result, "triangles"> & { vertices: number; triangles: number };
  const n = head.vertices, m = head.triangles;
  const forms = head.shapes?.length ?? 0;
  if (buffer.byteLength !== 12 + size + n * 4 * (6 + head.fields.length + 3 * forms) + m * 16) throw new Error("A3DR");
  let at = 12 + size;
  const floats = (k: number) => { const a = new Float32Array(buffer, at, k); at += k * 4; return a; };
  const positions = floats(n * 3), displacement = floats(n * 3), values: Result["values"] = {};
  for (const f of head.fields) values[f.key] = floats(n);
  const triangles = new Uint32Array(buffer, at, m * 3), owner = new Uint32Array(buffer, at + m * 12, m);
  at += m * 16;
  return { ...head, positions, displacement, values, triangles, owner, ...(forms ? { forms: head.shapes!.map(() => floats(n * 3)) } : {}) };
}

/** Un resultado con varias formas, enseñando una: se dibuja como un desplazamiento sin tamaño, que llega a 1. Los demás quedan igual. */
export function withShape(r: Result, shape: number): Result {
  const move = r.forms?.[Math.min(Math.max(shape, 1), r.forms.length) - 1];
  if (!move) return r;
  const size = Float32Array.from({ length: move.length / 3 }, (_, i) => Math.hypot(move[i * 3]!, move[i * 3 + 1]!, move[i * 3 + 2]!));
  return { ...r, displacement: move, values: { shape: size }, fields: [{ key: "shape", unit: "", min: 0, max: 1 }] };
}

// --- Colores ----------------------------------------------------------------------------------

/** Viridis: su claridad crece por igual a lo largo de la escala y se lee con cualquier daltonismo. */
export const SCALE = ["#440154", "#472d7b", "#3b528b", "#2c728e", "#21918c", "#28ae80", "#5ec962", "#addc30", "#fde725"] as const;
/** Por encima de la escala: el pico que depende de la malla no debe apagar el resto del mapa. */
export const OVER = "#fffdf0";
const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as Vec3;

export function colorAt(k: number): Vec3 {
  const x = Math.min(Math.max(k, 0), 1) * (SCALE.length - 1), i = Math.min(Math.floor(x), SCALE.length - 2), a = rgb(SCALE[i]!), b = rgb(SCALE[i + 1]!);
  return a.map((v, c) => Math.round(v + (b[c]! - v) * (x - i))) as Vec3;
}

/** Hasta dónde llega la escala: el máximo fiable, si el absoluto está en un borde fijo o una esquina viva. */
export function topOf(r: Result, key: FieldKey): { top: number; over: number | null } {
  const max = r.fields.find((f) => f.key === key)?.max ?? 0, away = r.summary.max_away?.value;
  if (key === "von_mises" && away && away < max * 0.97) return { top: away, over: max };
  return { top: max, over: null };
}

/** La tensión como parte del límite de la propia pieza: así se comparan materiales distintos. Null si alguna no tiene límite elástico. */
export function againstLimit(all: Result[]): Result[] | null {
  if (!all.every((r) => r.summary.strength?.basis === "yield" && r.summary.strength.yield && r.values.von_mises)) return null;
  return all.map((r) => {
    const k = 100 / r.summary.strength.yield!, away = r.summary.max_away;
    return {
      ...r, values: { ...r.values, von_mises: r.values.von_mises!.map((v) => v * k) }, fields: r.fields.map((f) => (f.key === "von_mises" ? { ...f, unit: "%", min: f.min * k, max: f.max * k } : f)),
      summary: { ...r.summary, max_away: away && { ...away, value: away.value * k } },
    };
  });
}

/** Una sola escala para varias piezas. En porcentaje no pasa de 100: lo que lo supera se ve aparte, y las demás no quedan a oscuras. */
export function topOfAll(all: Result[], key: FieldKey): { top: number; over: number | null; unit: string } {
  const unit = all[0]?.fields.find((f) => f.key === key)?.unit ?? "", top = Math.max(...all.map((r) => topOf(r, key).top), 0);
  return unit === "%" && top > 100 ? { top: 100, over: top, unit } : { top, over: null, unit };
}

/** Dónde empieza la escala. Una temperatura no parte de cero: entre 60 y 70 °C todo saldría del mismo color. */
export function lowOf(r: Result, key: FieldKey): number {
  const f = key === "temperature" ? r.fields.find((x) => x.key === key) : undefined;
  return f && f.max - f.min > 1e-3 ? f.min : 0;
}

/** Marcas de la leyenda: los extremos siempre y, entre ellos, números redondos. */
export function ticks(top: number, count = 5, low = 0): number[] {
  if (!(top > low)) return [top > 0 ? top : 0];
  const raw = (top - low) / count, p = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map((k) => k * p).find((s) => s >= raw)!;
  const out = [low];
  for (let v = (Math.floor(low / step) + 1) * step; v < top - step * 0.45; v += step) if (v > low + step * 0.45) out.push(+v.toPrecision(6));
  return [...out, top];
}

/** Cuánto exagerar para que la deformación se vea: el punto que más se mueve recorre un 8 % de la pieza. Número redondo. */
export function autoScale(r: Result): number {
  let lo = Infinity, hi = -Infinity, diagonal = 0;
  for (let c = 0; c < 3; c++) {
    lo = Infinity; hi = -Infinity;
    for (let i = c; i < r.positions.length; i += 3) { const v = r.positions[i]!; if (v < lo) lo = v; if (v > hi) hi = v; }
    diagonal += (hi - lo) ** 2;
  }
  const want = (0.08 * Math.sqrt(diagonal)) / Math.max(r.forms ? 1 : r.summary.max_displacement?.value ?? 0, 1e-12);
  if (want <= 1.5 || (!r.forms && !r.summary.max_displacement?.value)) return 1;
  const p = 10 ** Math.floor(Math.log10(want));
  return [5, 2, 1].map((k) => k * p).find((s) => s <= want)!;
}

// --- Dibujo -----------------------------------------------------------------------------------

/** Superficie con aristas vivas entre caras (sus nodos se duplican) y las líneas de esas aristas. */
export function buildGeometry(r: Result, key: FieldKey): { surface: BufferGeometry; edges: BufferGeometry } {
  const at = new Map<number, number>(), from: number[] = [], index = new Uint32Array(r.triangles.length), n = r.positions.length / 3;
  for (let i = 0; i < r.triangles.length; i++) {
    const v = r.triangles[i]!, code = r.owner[(i / 3) | 0]! * n + v;
    let k = at.get(code);
    if (k === undefined) { k = from.length; at.set(code, k); from.push(v); }
    index[i] = k;
  }
  const pick = (a: Float32Array, w: number) => { const out = new Float32Array(from.length * w); from.forEach((v, i) => { for (let c = 0; c < w; c++) out[i * w + c] = a[v * w + c]!; }); return out; };
  const surface = new BufferGeometry();
  surface.setAttribute("position", new BufferAttribute(pick(r.positions, 3), 3));
  surface.setAttribute("aMove", new BufferAttribute(pick(r.displacement, 3), 3));
  surface.setAttribute("aValue", new BufferAttribute(pick(r.values[key] ?? new Float32Array(n), 1), 1));
  surface.setIndex(new BufferAttribute(index, 1));
  surface.computeVertexNormals();
  // Una arista viva es la que comparten dos triángulos de caras distintas.
  const seen = new Map<number, number>(), pairs: number[] = [];
  for (let i = 0; i < r.triangles.length; i++) {
    const tri = (i / 3) | 0, a = r.triangles[i]!, b = r.triangles[tri * 3 + ((i + 1) % 3)]!, code = Math.min(a, b) * n + Math.max(a, b), other = seen.get(code);
    if (other === undefined) seen.set(code, r.owner[tri]!);
    else if (other !== r.owner[tri]) pairs.push(a, b);
  }
  const line = (src: Float32Array) => { const out = new Float32Array(pairs.length * 3); pairs.forEach((v, i) => { for (let c = 0; c < 3; c++) out[i * 3 + c] = src[v * 3 + c]!; }); return out; };
  const edges = new BufferGeometry();
  edges.setAttribute("position", new BufferAttribute(line(r.positions), 3));
  edges.setAttribute("aMove", new BufferAttribute(line(r.displacement), 3));
  return { surface, edges };
}

function ramp(): DataTexture {
  const n = 256, data = new Uint8Array(n * 4);
  for (let i = 0; i < n; i++) data.set([...colorAt(i / (n - 1)), 255], i * 4);
  const tex = new DataTexture(data, n, 1);
  tex.colorSpace = SRGBColorSpace;
  tex.magFilter = tex.minFilter = LinearFilter;
  tex.needsUpdate = true;
  return tex;
}

export const shared = { uScale: { value: 0 } };
const over = rgb(OVER).map((v) => (v / 255) ** 2.2);

/** El color dice el valor; la luz solo lo modela un poco, para que se pueda comparar con la leyenda. */
export function resultMaterial(top: number, low = 0): ShaderMaterial {
  const map = ramp();
  const m = new ShaderMaterial({
    uniforms: { ...shared, uLow: { value: low }, uTop: { value: Math.max(top - low, 1e-30) }, uMap: { value: map }, uOver: { value: over } },
    clipping: true, side: 2, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1,
    vertexShader: `
#include <clipping_planes_pars_vertex>
attribute vec3 aMove; attribute float aValue; uniform float uScale; varying float vValue; varying vec3 vN; varying vec3 vP;
void main() {
  vValue = aValue; vN = normalMatrix * normal;
  vec4 mvPosition = modelViewMatrix * vec4(position + aMove * uScale, 1.0);
  vP = mvPosition.xyz; gl_Position = projectionMatrix * mvPosition;
  #include <clipping_planes_vertex>
}`,
    fragmentShader: `
#include <clipping_planes_pars_fragment>
uniform float uTop; uniform float uLow; uniform sampler2D uMap; uniform vec3 uOver; varying float vValue; varying vec3 vN; varying vec3 vP;
void main() {
  #include <clipping_planes_fragment>
  if (!gl_FrontFacing) { gl_FragColor = vec4(vec3(0.30), 1.0); }
  else {
    float k = (vValue - uLow) / uTop;
    vec3 c = k > 1.02 ? uOver : texture2D(uMap, vec2(clamp(k, 0.0, 1.0) * (255.0 / 256.0) + 0.5 / 256.0, 0.5)).rgb;
    vec3 n = normalize(vN), l = normalize(vec3(0.35, 0.65, 0.7));
    float shade = 0.74 + 0.16 * max(dot(n, l), 0.0) + 0.12 * abs(dot(n, normalize(vP)));
    gl_FragColor = vec4(c * shade, 1.0);
  }
  #include <colorspace_fragment>
}`,
  });
  m.addEventListener("dispose", () => map.dispose());
  return m;
}

/** Líneas que se deforman con la pieza; con `still` se quedan en la forma sin carga. */
export function edgeMaterial(color: readonly [number, number, number], opacity: number, still: boolean): ShaderMaterial {
  return new ShaderMaterial({
    uniforms: { uScale: still ? { value: 0 } : shared.uScale, uColor: { value: color.map((v) => (v / 255) ** 2.2) }, uAlpha: { value: opacity } },
    transparent: true, depthWrite: false, clipping: true,
    vertexShader: `
#include <clipping_planes_pars_vertex>
attribute vec3 aMove; uniform float uScale;
void main() {
  vec4 mvPosition = modelViewMatrix * vec4(position + aMove * uScale, 1.0);
  gl_Position = projectionMatrix * mvPosition;
  #include <clipping_planes_vertex>
}`,
    fragmentShader: `
#include <clipping_planes_pars_fragment>
uniform vec3 uColor; uniform float uAlpha;
void main() {
  #include <clipping_planes_fragment>
  gl_FragColor = vec4(uColor, uAlpha);
  #include <colorspace_fragment>
}`,
  });
}
