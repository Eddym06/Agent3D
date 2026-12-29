/** Monta en la escena la fabricación de una pieza: máquina, material que queda y pieza real, y los lleva a cualquier instante. */
import {
  Box3, BoxGeometry, type BufferGeometry, Color, CylinderGeometry, DataTexture, DynamicDrawUsage, Group, InstancedBufferAttribute, InstancedBufferGeometry, Matrix4, Mesh, MeshDepthMaterial, MeshStandardMaterial,
  FloatType, Plane, Quaternion, RGBADepthPacking, RGFormat, Vector3, Vector4, type WebGLProgramParametersWithUniforms,
} from "three";
import { easeInOutCubic } from "../../core/motion";
import type { SceneApi, Vec3 } from "../../core/scene";
import type { Doc } from "../../core/store";
import { CASTER_LAYER } from "../viewer/ground";
import type { Stand } from "../viewer/stage";
import { type Basis, basisFor, box, cross, drill, type Field, type Hole, mill, Profile, silhouette, type Solid, toFrame, trace, type Way, wayVector } from "./field";
import { benchRig, Chips, Kit, latheRig, laserRig, millRig, type Rig, sawRig } from "./machines";
import { laserModel, latheFit, latheModel, millFit, millModel } from "./models";
import { printerModel } from "./printer";

export type Op = "mill" | "drill" | "turn" | "print" | "laser" | "saw" | "hand";
export interface Operation { n: number; op: Op; from: Way; title: string; note: string; tool: string; holes?: (Hole & { face: string })[] }
export interface Warning { code: string; text: string; faces: string[] }
export interface Option { process: string; fits: boolean; why: string }
export interface Piece {
  part: string; parts: string[]; quantity: number; name: string; material: string | null; process: "print" | "mill" | "turn" | "laser" | "saw" | "buy"; why: string; proposal: boolean; edited?: boolean; options: Option[];
  stock?: { shape: string; size: Vec3; low: Vec3; high: Vec3 }; frame?: { quat: [number, number, number, number] }; operations: Operation[]; wasted_percent?: number | null; warnings: Warning[];
}

const INTRO = 0.85; // s que tarda en colocarse la pieza entre operaciones

// --- Material que queda -------------------------------------------------------------------------

const patch = (body: string, head: string, colour: boolean, bend = "") => (sh: WebGLProgramParametersWithUniforms) => {
  if (bend) sh.vertexShader = sh.vertexShader.replace("#include <beginnormal_vertex>", `#include <beginnormal_vertex>\n${bend}`);
  sh.vertexShader = sh.vertexShader
    .replace("#include <common>", `#include <common>\n${head}\nvarying float vFresh;${colour ? "\nvarying vec3 vObjPos;\nvarying vec3 vObjNorm;" : ""}`)
    .replace("#include <begin_vertex>", colour ? `${body}\nvObjPos = transformed;\nvObjNorm = objectNormal;` : body /* Al calcular sombras no hay normal */);
  if (colour) sh.fragmentShader = sh.fragmentShader
    .replace("#include <common>", `#include <common>
varying float vFresh;
varying vec3 vObjPos;
varying vec3 vObjNorm;
uniform vec3 uFresh;
uniform float uWet;
float a3dHash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }`)
    .replace("#include <color_fragment>", `#include <color_fragment>
// Marcas de fresado: rayas rectas cada 0,6 mm, muy suaves. Se apagan cuando no caben en la pantalla, que si no hacen aguas.
// Son un adorno: no siguen el recorrido de la fresa ni dicen qué acabado saldrá.
float a3dLine = mix(vObjPos.z, vObjPos.y, step(0.65, abs(vObjNorm.z))) / 0.6;
float a3dMach = sin(a3dLine * 6.2832) * (1.0 - smoothstep(0.12, 0.4, fwidth(a3dLine)));
float a3dRawGrain = a3dHash(floor(vec2(vObjPos.x * 0.6, (vObjPos.y + vObjPos.z) * 4.5))) * 0.06 - 0.03;
vec3 a3dCutCol = uFresh * (1.0 + 0.02 * a3dMach);
vec3 a3dRawCol = diffuseColor.rgb * (1.0 + a3dRawGrain);
diffuseColor.rgb = mix(a3dRawCol, a3dCutCol, vFresh);`)
    .replace("#include <metalnessmap_fragment>", `#include <metalnessmap_fragment>
float a3dMachR = 0.24 + 0.03 * a3dMach;
float a3dRawR = clamp(roughnessFactor + (a3dHash(floor(vObjPos.xy * 1.8)) - 0.5) * 0.12, 0.50, 0.86);
roughnessFactor = mix(a3dRawR, a3dMachR, vFresh);
// Brillo húmedo sutil cuando cae taladrina
roughnessFactor = mix(roughnessFactor, roughnessFactor * 0.55, uWet * 0.65);`);
};
const COLUMN = ["attribute vec2 aCell; attribute vec3 aSpan; uniform vec3 uGrid; uniform vec4 uSkin;",
  `vec3 transformed = aSpan.y <= aSpan.x + 1e-4 ? vec3(0.0) : vec3(uGrid.xy + (aCell + position.xy) * uGrid.z, mix(aSpan.x, aSpan.y, position.z));
// Los costados del bloque siguen en bruto hasta que la fresa los corta.
vec2 a3dEdge = min(abs(transformed.xy - uSkin.xy), abs(transformed.xy - uSkin.zw));
float a3dOuter = abs(normal.x) > 0.5 ? step(a3dEdge.x, uGrid.z * 0.6) : abs(normal.y) > 0.5 ? step(a3dEdge.y, uGrid.z * 0.6) : 0.0;
vFresh = aSpan.y < aSpan.z - 1e-3 && normal.z > -0.5 ? 1.0 - a3dOuter : 0.0;`] as const;
/** Si a una celda se le mueve alguna esquina. Casi todas están lejos de un borde y no tienen que mirarlo. */
export const bends = (nudge: Float32Array, nu: number, i: number, j: number) =>
  [0, 1].some((dy) => [0, 1].some((dx) => { const n = 2 * ((j + dy) * (nu + 1) + i + dx); return nudge[n] !== 0 || nudge[n + 1] !== 0; }));
/** Lo mismo con las esquinas de cada celda sobre el borde de verdad (`Cells.nudge`): las paredes siguen la curva y no la escalera. */
const BENT = [`${COLUMN[0]} uniform highp sampler2D uNudge;
vec2 a3dCorner(vec2 at) { vec2 q = floor(aCell) + at; return fract(aCell.x) > 0.1 ? q + texelFetch(uNudge, ivec2(q + 0.5), 0).xy : q; }`,
  COLUMN[1].replace("(aCell + position.xy)", "a3dCorner(position.xy)")] as const;
const WALL = `if (abs(normal.z) < 0.5 && fract(aCell.x) > 0.1) {
  vec2 a3dAlong = abs(normal.x) > 0.5 ? a3dCorner(vec2(position.x, 1.0)) - a3dCorner(vec2(position.x, 0.0)) : a3dCorner(vec2(1.0, position.y)) - a3dCorner(vec2(0.0, position.y));
  vec2 a3dOut = vec2(a3dAlong.y, -a3dAlong.x);
  if (dot(a3dOut, a3dOut) > 1e-6) objectNormal = vec3(normalize(a3dOut) * (dot(a3dOut, normal.xy) < 0.0 ? -1.0 : 1.0), 0.0);
}`;
const SLICE = ["attribute vec3 aSlice; uniform vec3 uGrid;",
  `vec3 transformed = aSlice.y < 1e-4 ? vec3(0.0, 0.0, uGrid.x) : vec3(position.xy * aSlice.y, uGrid.x + (aSlice.x + position.z) * uGrid.y);
vFresh = aSlice.y < uGrid.z - 1e-3 ? 1.0 : 0.0;`] as const;

function solidMesh(k: Kit, base: BufferGeometry, count: number, attribute: string, data: Float32Array, extra: [string, Float32Array, number][], code: readonly [string, string], grid: Vector3, raw: Color, fresh: Color, rough: number, metal: number, skin = new Vector4(), nudge: DataTexture | null = null) {
  const g = k.keep(new InstancedBufferGeometry());
  g.index = base.index;
  g.setAttribute("position", base.getAttribute("position"));
  g.setAttribute("normal", base.getAttribute("normal"));
  for (const [name, values, size] of extra) g.setAttribute(name, new InstancedBufferAttribute(values, size));
  const live = new InstancedBufferAttribute(data, 3).setUsage(DynamicDrawUsage);
  g.setAttribute(attribute, live);
  g.instanceCount = count;
  const material = k.keep(new MeshStandardMaterial({ color: raw, roughness: rough, metalness: metal })), depth = k.keep(new MeshDepthMaterial({ depthPacking: RGBADepthPacking }));
  const wet = { value: 0 };
  const uniforms = { uGrid: { value: grid }, uFresh: { value: fresh }, uSkin: { value: skin }, uNudge: { value: nudge }, uWet: wet }, [head, body] = code, lit = patch(body, head, true, nudge ? WALL : ""), dark = patch(body, head, false), kind = nudge ? "-bent" : "";
  material.onBeforeCompile = (sh) => { Object.assign(sh.uniforms, uniforms); lit(sh); };
  depth.onBeforeCompile = (sh) => { Object.assign(sh.uniforms, uniforms); dark(sh); };
  material.customProgramCacheKey = () => `making-${attribute}${kind}`;
  depth.customProgramCacheKey = () => `making-depth-${attribute}${kind}`;
  material.userData.wet = wet;
  const mesh = new Mesh(g, material);
  mesh.customDepthMaterial = depth;
  mesh.castShadow = mesh.receiveShadow = true;
  mesh.frustumCulled = false;
  mesh.layers.enable(CASTER_LAYER);
  return { mesh, live, material };
}

/** Una rejilla de alturas que se puede llevar a cualquier instante. */
export interface Cells { basis: Basis; u0: number; v0: number; c: number; nu: number; nv: number; floor: Float32Array; start: Float32Array; now: Float32Array; /** Lo que se mueve cada esquina de la rejilla, en celdas: (nu + 1) × (nv + 1) pares. */ nudge?: Float32Array | null; seek(u: number): boolean }

export class Remains<F extends Cells = Field> {
  readonly mesh: Mesh;
  private cells: Uint32Array; private data: Float32Array; private live: InstancedBufferAttribute; readonly material: MeshStandardMaterial;
  constructor(k: Kit, readonly field: F, raw: Color, fresh: Color, rough: number, metal: number) {
    const f = field, on: number[] = [];
    for (let i = 0; i < f.start.length; i++) if (f.start[i]! > f.floor[i]! + 1e-3) on.push(i);
    this.cells = Uint32Array.from(on);
    this.data = new Float32Array(on.length * 3);
    const at = new Float32Array(on.length * 2), skin = new Vector4(Infinity, Infinity, -Infinity, -Infinity);
    on.forEach((c, i) => { at[i * 2] = c % f.nu; at[i * 2 + 1] = (c / f.nu) | 0; this.data[i * 3] = f.floor[c]!; this.data[i * 3 + 1] = this.data[i * 3 + 2] = f.start[c]!;
      skin.set(Math.min(skin.x, at[i * 2]!), Math.min(skin.y, at[i * 2 + 1]!), Math.max(skin.z, at[i * 2]! + 1), Math.max(skin.w, at[i * 2 + 1]! + 1)); });
    skin.multiplyScalar(f.c).add(new Vector4(f.u0, f.v0, f.u0, f.v0));
    if (f.nudge) for (let i = 0; i < on.length; i++) if (bends(f.nudge, f.nu, at[i * 2]!, at[i * 2 + 1]!)) at[i * 2]! += 0.25; // La marca viaja en los decimales
    const bent = f.nudge ? k.keep(new DataTexture(f.nudge, f.nu + 1, f.nv + 1, RGFormat, FloatType)) : null;
    if (bent) bent.needsUpdate = true;
    const base = k.keep(new BoxGeometry(1, 1, 1).translate(0.5, 0.5, 0.5));
    if (bent) base.setIndex([...base.index!.array].slice(0, 30)); // Sin la cara de abajo: apoya en la mesa y son miles
    const made = solidMesh(k, base, on.length, "aSpan", this.data, [["aCell", at, 2]], bent ? BENT : COLUMN, new Vector3(f.u0, f.v0, f.c), raw, fresh, rough, metal, skin, bent);
    this.mesh = made.mesh; this.live = made.live; this.material = made.material;
    this.mesh.matrixAutoUpdate = false;
    const { u, v, w } = f.basis;
    this.mesh.matrix.makeBasis(new Vector3(...u), new Vector3(...v), new Vector3(...w));
  }
  seek(u: number) {
    if (!this.field.seek(u)) return;
    for (let i = 0; i < this.cells.length; i++) this.data[i * 3 + 1] = this.field.now[this.cells[i]!]!;
    this.live.needsUpdate = true;
  }
}

class Bar {
  readonly mesh: Mesh;
  private data: Float32Array; private live: InstancedBufferAttribute;
  constructor(k: Kit, readonly profile: Profile, cx: number, cy: number, raw: Color, fresh: Color, metal: number) {
    this.data = new Float32Array(profile.n * 3);
    for (let i = 0; i < profile.n; i++) { this.data[i * 3] = i; this.data[i * 3 + 1] = profile.radius; }
    const base = k.keep(new CylinderGeometry(1, 1, 1, 72, 1).rotateX(Math.PI / 2).translate(0, 0, 0.5)), made = solidMesh(k, base, profile.n, "aSlice", this.data, [], SLICE, new Vector3(profile.z0, profile.dz, profile.radius), raw, fresh, 0.5, metal);
    this.mesh = made.mesh; this.live = made.live;
    this.mesh.position.set(cx, cy, 0);
  }
  seek(u: number) {
    if (!this.profile.seek(u)) return;
    for (let i = 0; i < this.profile.n; i++) this.data[i * 3 + 1] = this.profile.now[i]!;
    this.live.needsUpdate = true;
  }
}

// --- Escena -------------------------------------------------------------------------------------

interface Stop {
  op: Operation; seconds: number; rig: Rig;
  /** Del marco de la pieza al mundo. */
  quat: Quaternion; shift: Vector3;
  layers: Remains[]; bar?: Bar;
  /** Instante u (0..1, sin la colocación) → herramienta en el mundo. */
  drive(u: number, spin: number): { at: Vector3; r: number; cut: boolean };
  chips?: Chips; focus: Vector3; radius: number;
  extra?(u: number, spin: number): void;
}

const rotation = (b: Basis) => new Quaternion().setFromRotationMatrix(new Matrix4().makeBasis(new Vector3(...b.u), new Vector3(...b.v), new Vector3(...b.w)).transpose());
const clamp = (x: number, a: number, b: number) => Math.min(b, Math.max(a, x));

export class Show {
  private kit = new Kit(); private root = new Group(); private work = new Group(); private stops: Stop[] = []; private off: () => void = () => {};
  private frame: Quaternion; private spin = 0; private index = -1; private stand: Stand; private clip = new Plane(new Vector3(0, 0, -1), 0); private printed: MeshStandardMaterial | null = null; private gone = false;

  private constructor(private scene: SceneApi, doc: Doc, readonly piece: Piece) {
    this.frame = new Quaternion(...piece.frame!.quat);
    this.stand = { ground: new Box3(new Vector3(), new Vector3()), reach: new Box3(), moved: true };
    this.root.userData.stand = this.stand;
    this.root.add(this.work);
    this.veil(doc);
  }

  /** Solo se ve la pieza que se hace; al imprimir, ni ella: la dibuja la impresora. */
  private veil(doc: Doc) { for (const id of Object.keys(doc.parts)) this.scene.setTransientVisibility(id, id === this.piece.part && !this.printed ? null : "hidden"); }

  /** null si la malla aún no ha llegado. Cede el hilo entre operaciones para que la interfaz no se congele. */
  static async build(scene: SceneApi, doc: Doc, piece: Piece, alive: () => boolean): Promise<Show | null> {
    const surface = scene.partObject(piece.part)?.children[0] as Mesh | undefined;
    if (!surface?.geometry || !piece.stock || !piece.frame) return null;
    const show = new Show(scene, doc, piece);
    await show.prepare(doc, surface.geometry, alive);
    if (!alive()) { show.dispose(); return null; }
    show.veil(doc); // Mientras cargaban los modelos, la pantalla de la que se viene pudo volver a enseñarlo todo.
    show.off = scene.addLayer("making", show.root);
    return show;
  }

  get operations() { return this.stops.map((s) => ({ op: s.op, seconds: s.seconds })); }

  private async prepare(doc: Doc, geometry: BufferGeometry, alive: () => boolean) {
    const k = this.kit, { piece } = this, part = doc.parts[piece.part]!, m = part.material ? doc.materials[part.material] : undefined;
    const flat = geometry.index ? geometry.toNonIndexed() : geometry, tri = flat.getAttribute("position").clone().applyMatrix4(new Matrix4().makeRotationFromQuaternion(this.frame)).array as Float32Array;
    if (flat !== geometry) flat.dispose();
    const low = [Infinity, Infinity, Infinity] as Vec3, high = [-Infinity, -Infinity, -Infinity] as Vec3;
    for (let i = 0; i < tri.length; i++) { const a = i % 3; low[a] = Math.min(low[a]!, tri[i]!); high[a] = Math.max(high[a]!, tri[i]!); }
    const colour = new Color(part.color ?? m?.color ?? "#9aa3ab"), metal = m?.metalness ?? 0, isMetal = metal > 0.3;
    const raw = colour.clone().lerp(new Color(isMetal ? "#4a4643" : "#6f6250"), 0.42).multiplyScalar(0.86), fresh = colour.clone().lerp(new Color("#e4e8ea"), isMetal ? 0.3 : 0.12);
    const stock = piece.stock!, cur = { low: [...stock.low] as Vec3, high: [...stock.high] as Vec3 }, bounds = { low, high };
    const holes = piece.operations.flatMap((o) => (o.op === "drill" ? (o.holes ?? []).map((hole) => ({ hole, way: o.from })) : []));
    let solid: Solid = (x, y, z) => x >= stock.low[0] && x <= stock.high[0] && y >= stock.low[1] && y <= stock.high[1] && z >= stock.low[2] && z <= stock.high[2], first = true;

    for (const op of piece.operations) {
      await new Promise((r) => setTimeout(r));
      if (!alive()) return;
      const size = cur.high.map((h, i) => h - cur.low[i]!) as Vec3, s = Math.max(...size), k3 = "xyz".indexOf(op.from[1]!);
      let stop: Stop;
      if (op.op === "mill" || op.op === "drill") {
        const b = basisFor(op.from, size), all = box(b, cur.low, cur.high), tall = all.high[2] - all.low[2], mid = [(all.low[0] + all.high[0]) / 2, (all.low[1] + all.high[1]) / 2];
        const below = box(b, low, high).low[2] - all.low[2], grip = first && below > 0.5 ? below * 0.9 : Math.min(tall * 0.22, s * 0.1);
        // Todas las máquinas de la pieza a la misma escala: la del bloque entero.
        const scale = Math.max(...stock.size), fields: Field[] = [];
        if (op.op === "mill") { const cut = mill(tri, op.from, cur.low, cur.high, bounds, solid, holes, first && below > 0.5); solid = cut.after; if (!cut.field.empty) fields.push(cut.field); }
        else for (const h of op.holes ?? []) { const cut = drill(h, op.from, cur.low, cur.high, solid); solid = cut.after; if (!cut.field.empty) fields.push(cut.field); }
        const rig = await millModel(k, scale, grip, op.op === "drill", tall, millFit(stock.size, tall)).catch(() => millRig(k, scale, grip, op.op === "drill", tall)), shift = new Vector3(-mid[0]!, -mid[1]!, rig.bed - all.low[2]);
        rig.hold!((all.high[1] - all.low[1]) / 2, 0);
        const layers = fields.map((f) => new Remains(k, f, op.op === "drill" ? colour : raw, fresh, op.op === "drill" ? (m?.roughness ?? 0.6) : 0.72, op.op === "drill" ? metal * 0.8 : metal * 0.45)), hop = 0.22;
        const total = fields.reduce((t, f) => t + f.seconds, 0) + hop * Math.max(0, fields.length - 1), idle = new Vector3(0, 0, rig.bed + tall + scale * 0.35);
        const spot = (f: Field, u: number) => { const a = f.at(u); return { at: new Vector3(a.u, a.v, a.w).add(shift), r: a.r, cut: a.cut }; };
        stop = {
          op, rig, layers, shift, quat: rotation(b), seconds: fields.length ? clamp(total, 3, op.op === "mill" ? 13 : 9) : 1.5, focus: new Vector3(0, 0, rig.bed + tall * 0.7), radius: scale * 0.98,
          drive: (u) => {
            let t = u * total, now = { at: idle, r: scale * 0.05, cut: false };
            layers.forEach((l, i) => {
              const f = l.field;
              l.seek(clamp(t / f.seconds, 0, 1));
              if (t >= 0) {
                now = spot(f, clamp(t / f.seconds, 0, 1));
                const after = fields[i + 1];
                if (t > f.seconds && after) { const to = spot(after, 0), q = clamp((t - f.seconds) / hop, 0, 1); now = { at: now.at.clone().lerp(to.at, q), r: q > 0.5 ? to.r : now.r, cut: false }; }
              }
              t -= f.seconds + hop;
            });
            return now;
          },
        };
        if (op.op === "mill") {
          const side = op.from[0] === "+" ? "high" : "low";
          for (let a = 0; a < 3; a++) { if (a !== k3) { cur.low[a] = low[a]!; cur.high[a] = high[a]!; } else cur[side][a] = bounds[side][a]!; }
        }
        first = false;
      } else if (op.op === "turn") {
        const r = stock.size[0] / 2, cx = (stock.low[0] + stock.high[0]) / 2, cy = (stock.low[1] + stock.high[1]) / 2, { f, gap } = latheFit(r, stock.high[2] - stock.low[2]), z0 = stock.low[2] - gap, back = Math.max(r * 1.2, 6), len = stock.high[2] - z0;
        const n = 300, dz = (len + back) / n, radii = silhouette(tri, cx, cy, z0 - back, dz, n), profile = new Profile(z0 - back, dz, n, radii, r, low[2], high[2]);
        const rig = await latheModel(k, r, len, len > r * 7, f).catch(() => latheRig(k, r, len, len > r * 7)), shift = new Vector3(rig.front! - z0, cy, rig.bed - cx), bar = new Bar(k, profile, cx, cy, raw, fresh, metal * 0.6), axis = new Vector3(0, 0, rig.bed);
        const basis: Basis = { u: [0, 0, 1], v: [0, -1, 0], w: [1, 0, 0] }, before = solid;
        solid = (x, y, z) => { const i = Math.floor((z - z0 + back) / dz); return i >= 0 && i < n && z >= low[2] && z <= high[2] && Math.hypot(x - cx, y - cy) <= radii[i]! + 0.01 && before(x, y, z); };
        const slip = new Vector3(rig.front! + len * 0.5, 0, rig.bed);
        stop = {
          op, rig, layers: [], bar, shift, quat: rotation(basis), seconds: clamp(profile.seconds, 6, 13), focus: slip, radius: Math.max(len * 0.86, r * 4.4),
          drive: (u) => { bar.seek(u); const a = profile.at(u); return { at: new Vector3(a.z + shift.x, -Math.max(a.r, 0), axis.z), r: r * 0.05, cut: a.cut }; },
        };
        cur.low = [...low]; cur.high = [...high];
        first = false;
      } else if (op.op === "laser") {
        const f = trace(tri, stock.low, stock.high), sheet = new Remains(k, f, colour.clone().multiplyScalar(0.92), fresh, 0.5, metal * 0.7), rig = await laserModel(k, stock.size[0], stock.size[1], stock.size[2]).catch(() => laserRig(k, stock.size[0], stock.size[1]));
        const shift = new Vector3(-(stock.low[0] + stock.high[0]) / 2, -(stock.low[1] + stock.high[1]) / 2, rig.bed - stock.low[2]), fall = (f.seconds - 0.9) / f.seconds, home = sheet.mesh.matrix.clone();
        stop = {
          op, rig, layers: [sheet], shift, quat: rotation(f.basis), seconds: 8, focus: new Vector3(0, 0, rig.bed), radius: s * 0.72,
          drive: (u) => {
            sheet.seek(u);
            const q = clamp((u - fall) / (1 - fall), 0, 1), a = f.at(u);
            sheet.mesh.matrix.copy(home).premultiply(new Matrix4().makeTranslation(0, 0, -q * q * s * 0.3));
            sheet.material.transparent = q > 0; sheet.material.opacity = 1 - q; sheet.mesh.castShadow = q === 0;
            return { at: new Vector3(a.u, a.v, a.w).add(shift), r: s * 0.004, cut: a.cut };
          },
        };
      } else if (op.op === "print") {
        const own = (doc.ext as Record<string, { quat?: Record<string, [number, number, number, number]> }> | undefined)?.print?.quat?.[piece.part], quat = own ? new Quaternion(...own).multiply(this.frame.clone().invert()) : new Quaternion();
        const pts = new Float32Array(tri), v = new Vector3(), lo = new Vector3(Infinity, Infinity, Infinity), hi = lo.clone().negate();
        for (let i = 0; i < pts.length; i += 3) { v.fromArray(pts, i).applyQuaternion(quat); v.toArray(pts, i); lo.min(v); hi.max(v); }
        const tall = hi.z - lo.z, rig = await printerModel(k, hi.x - lo.x, hi.y - lo.y, tall), shift = new Vector3(-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, rig.bed - lo.z), cache = new Map<number, Vector3[]>();
        this.printed = k.keep(new MeshStandardMaterial({ color: colour, roughness: 0.6, metalness: 0, clippingPlanes: [this.clip], clipShadows: true, side: 2 }));
        const layer = Math.max(tall / 90, 0.3);
        this.printed.onBeforeCompile = (sh) => {
          sh.vertexShader = sh.vertexShader.replace("#include <common>", "#include <common>\nvarying float vUp;").replace("#include <project_vertex>", "#include <project_vertex>\nvUp = (modelMatrix * vec4(transformed, 1.0)).z;");
          sh.fragmentShader = sh.fragmentShader.replace("#include <common>", "#include <common>\nvarying float vUp;").replace("#include <color_fragment>", `#include <color_fragment>
diffuseColor.rgb *= gl_FrontFacing ? 0.9 + 0.1 * smoothstep(0.0, 0.35, abs(fract(vUp / ${layer.toFixed(4)}) - 0.5)) : 0.8;`)
            // Por dentro se ve el relleno del corte: un plano liso, no el hueco de la malla.
            .replace("#include <opaque_fragment>", "if (!gl_FrontFacing) outgoingLight = diffuseColor.rgb * 0.75;\n#include <opaque_fragment>");
        };
        const ring = (z: number) => {
          const key = Math.floor(z / layer), known = cache.get(key);
          if (known) return known;
          const h = (key + 0.5) * layer + lo.z, out: Vector3[] = [];
          for (let i = 0; i < pts.length; i += 9) for (let e = 0; e < 3; e++) {
            const a = i + e * 3, b = i + ((e + 1) % 3) * 3, za = pts[a + 2]!, zb = pts[b + 2]!;
            if ((za - h) * (zb - h) < 0) { const q = (h - za) / (zb - za); out.push(new Vector3(pts[a]! + (pts[b]! - pts[a]!) * q, pts[a + 1]! + (pts[b + 1]! - pts[a + 1]!) * q, 0)); }
          }
          const c = out.reduce((a, p) => a.add(p), new Vector3()).divideScalar(out.length || 1);
          out.sort((p, q) => Math.atan2(p.y - c.y, p.x - c.x) - Math.atan2(q.y - c.y, q.x - c.x));
          cache.set(key, out);
          return out;
        };
        let head = new Vector3(0, 0, rig.bed);
        stop = {
          op, rig, layers: [], shift, quat, seconds: 9, focus: new Vector3(0, 0, rig.bed + tall * 0.55), radius: Math.max(s * 1.02, tall * 1.02, 95), // Con una pieza pequeña también se reconoce la máquina
          drive: (u, spin) => {
            const z = tall * clamp(u / 0.94, 0, 1), done = u > 0.94;
            this.clip.constant = done ? 1e6 : rig.bed + z + 1e-3;
            const path = ring(Math.min(z, tall - layer * 0.6)), p = path[Math.floor(((spin * 0.09) % 1) * path.length)];
            head = new Vector3((p?.x ?? 0) + shift.x, (p?.y ?? 0) + shift.y, rig.bed + z + (done ? (u - 0.94) * 6 * s * 0.3 : 0)).lerp(head, 0.55).setZ(rig.bed + z + (done ? (u - 0.94) * 6 * s * 0.3 : 0));
            return { at: head, r: 0.2, cut: false };
          },
        };
      } else if (op.op === "saw") {
        const u: Vec3 = wayVector(op.from), w: Vec3 = k3 === 2 ? [1, 0, 0] : [0, 0, 1], b: Basis = { u, v: cross(w, u), w }, mine = box(b, low, high), all = box(b, stock.low, stock.high);
        const wide = mine.high[1] - mine.low[1], tall = mine.high[2] - mine.low[2], long = all.high[0] - all.low[0], rig = sawRig(k, wide, long, tall);
        const shift = new Vector3(-(all.low[0] + all.high[0]) / 2, -(mine.low[1] + mine.high[1]) / 2, rig.bed - mine.low[2]), kerf = long * 0.008, rest = (long - (mine.high[0] - mine.low[0])) / (mine.high[0] - mine.low[0]);
        // El sobrante de una barra es la misma sección: vale la propia malla, acortada.
        const scrap = new Mesh(geometry, k.keep(new MeshStandardMaterial({ color: raw, roughness: 0.6, metalness: metal * 0.6 }))), hold = new Group();
        scrap.quaternion.copy(this.frame); scrap.castShadow = scrap.receiveShadow = true;
        hold.add(scrap); hold.matrixAutoUpdate = false;
        rig.root.add(hold);
        const turn = new Matrix4().makeRotationFromQuaternion(rotation(b));
        stop = {
          op, rig, layers: [], shift, quat: rotation(b), seconds: 4.5, focus: new Vector3(0, 0, rig.bed + tall), radius: long * 0.62,
          drive: (q) => {
            const down = q < 0.6 ? easeInOutCubic(clamp((q - 0.12) / 0.48, 0, 1)) : 1 - easeInOutCubic(clamp((q - 0.62) / 0.3, 0, 1)), away = clamp((q - 0.6) / 0.3, 0, 1), x = mine.high[0] + shift.x + kerf;
            hold.matrix.makeTranslation(x + kerf + away * away * long * 0.1, shift.y, shift.z).multiply(new Matrix4().makeScale(rest, 1, 1)).multiply(new Matrix4().makeTranslation(-mine.low[0], 0, 0)).multiply(turn);
            hold.matrixWorldNeedsUpdate = true;
            return { at: new Vector3(x, 0, rig.bed + tall * 1.25 - down * tall * 1.3), r: wide * 0.2, cut: q > 0.16 && q < 0.6 };
          },
        };
      } else {
        const b = basisFor("+z", size), all = box(b, cur.low, cur.high), rig = benchRig(k, s), shift = new Vector3(-(all.low[0] + all.high[0]) / 2, -(all.low[1] + all.high[1]) / 2, rig.bed - all.low[2]);
        stop = { op, rig, layers: [], shift, quat: rotation(b), seconds: 2.5, focus: new Vector3(0, 0, rig.bed + (all.high[2] - all.low[2]) / 2), radius: s * 0.85, drive: () => ({ at: new Vector3(), r: 0, cut: false }) };
      }
      if (!["hand", "print"].includes(op.op)) { stop.chips = new Chips(k, op.op === "turn" ? stock.size[0] * 1.6 : op.op === "laser" ? s * 0.35 : Math.max(...stock.size) * 0.55, `#${fresh.getHexString()}`, isMetal, op.op === "laser"); this.root.add(stop.chips.mesh); }
      for (const l of stop.layers) this.work.add(l.mesh);
      if (stop.bar) this.work.add(stop.bar.mesh);
      stop.rig.root.visible = false;
      this.root.add(stop.rig.root);
      this.stops.push(stop);
    }
    if (this.printed) {
      // Al imprimir, la pieza crece: se dibuja aquí, cortada por la capa actual, y la del visor se aparta.
      const body = new Mesh(geometry, this.printed);
      body.quaternion.copy(this.frame);
      body.castShadow = body.receiveShadow = true;
      body.layers.enable(CASTER_LAYER);
      this.work.add(body);
    }
  }

  /** Lleva la escena a la operación `index`, fase 0..1. `dt` es tiempo real: mueve husillos y virutas. */
  draw(index: number, phase: number, dt: number, playing: boolean): boolean {
    const stop = this.stops[index];
    if (!stop || this.gone) return false;
    const total = stop.seconds + INTRO, t = phase * total, u = clamp((t - INTRO) / stop.seconds, 0, 1), before = this.stops[index - 1];
    if (index !== this.index) {
      this.stops.forEach((s, i) => { s.rig.root.visible = i === index; });
      // Lo que ya se quitó no se ve; lo que falta sigue entero.
      this.stops.forEach((s, i) => { if (i !== index) { s.layers.forEach((l) => { l.seek(0); l.mesh.visible = i > index; }); if (s.bar) { s.bar.seek(0); s.bar.mesh.visible = i > index; } } });
      stop.layers.forEach((l) => { l.mesh.visible = true; });
      if (stop.bar) stop.bar.mesh.visible = true;
      this.index = index;
      const { span } = stop.rig;
      this.stand.reach.set(new Vector3(-span.x * 0.6, -span.y * 0.6, 0), new Vector3(span.x * 0.6, span.y * 0.6, span.z));
      if (stop.bar) this.stand.reach.translate(new Vector3(stop.focus.x * 0.6, 0, 0));
    }
    if (playing) this.spin += dt;
    const parted = stop.bar && u >= stop.bar.profile.parted, drive = stop.drive(u, this.spin * (stop.op.op === "print" ? 4 : stop.op.op === "saw" ? 16 : 20));
    const at = drive.at.clone(), q = stop.quat.clone(), shift = stop.shift.clone();
    if (stop.bar && !parted) q.premultiply(new Quaternion().setFromAxisAngle(new Vector3(1, 0, 0), this.spin * 9));
    // Al girar alrededor del eje de la barra, su centro no se mueve.
    if (stop.bar) {
      const axis = new Vector3(...toFrame({ u: [1, 0, 0], v: [0, 1, 0], w: [0, 0, 1] }, stop.bar.mesh.position.x, stop.bar.mesh.position.y, 0));
      shift.copy(axis).applyQuaternion(q).negate().add(new Vector3(stop.shift.x, 0, stop.rig.bed));
      if (stop.rig.spin) stop.rig.spin.rotation.x = this.spin * 9;
    }
    const k = easeInOutCubic(clamp(t / INTRO, 0, 1));
    if (k < 1) {
      // La pieza sube, gira a su nueva postura y baja; la herramienta espera arriba.
      const from = before?.quat ?? stop.quat, to = q.clone(), centre = new Vector3().fromArray(this.piece.stock!.low).add(new Vector3().fromArray(this.piece.stock!.high)).multiplyScalar(0.5);
      const rest = centre.clone().applyQuaternion(to).add(shift);
      if (stop.bar) q.copy(to); else q.slerpQuaternions(from, to, k);
      const lift = Math.sin(k * Math.PI) * stop.radius * (before ? 0.35 : 0) + (before ? 0 : (1 - k) * stop.radius * (stop.bar ? 0 : 0.5));
      shift.copy(rest).sub(centre.clone().applyQuaternion(q)).add(new Vector3(stop.bar ? (1 - k) * stop.radius * 0.8 : 0, 0, lift));
      if (stop.op.op !== "print") at.add(stop.bar ? new Vector3(0, -(1 - k) * stop.radius * 0.5, 0) : new Vector3(0, 0, (1 - k) * stop.radius * 0.9));
    }
    stop.rig.tool(at, drive.r, this.spin * (stop.op.op === "saw" ? 14 : 22), drive.cut && playing);
    if (stop.rig.carried) shift.add(stop.rig.carried);
    this.work.quaternion.copy(q);
    this.work.position.copy(shift);
    const own = q.clone().multiply(this.frame);
    this.scene.setTransientPose(this.piece.part, { position: shift.toArray() as Vec3, quat: own.toArray() as [number, number, number, number] });
    if (this.printed && stop.op.op !== "print") this.clip.constant = index > this.stops.findIndex((s) => s.op.op === "print") ? 1e6 : -1e6;
    this.stand.moved = true;
    let busy = false;
    this.stops.forEach((s, i) => { if (s.chips) busy = s.chips.update(dt, i === index && playing && drive.cut ? at : null, drive.r) || busy; });
    this.scene.invalidate();
    return busy;
  }

  look(index: number, fov: number, aspect: number): { target: Vec3; position: Vec3 } | null {
    const s = this.stops[index];
    if (!s) return null;
    const half = (fov * Math.PI) / 360, narrow = Math.atan(Math.tan(half) * Math.min(aspect, 1)), d = (s.radius * 1.05) / Math.sin(narrow);
    const dir = s.bar ? new Vector3(0.38, -1, 0.62) : s.op.op === "saw" ? new Vector3(0.6, -1, 0.7) : s.op.op === "laser" ? new Vector3(0.45, -0.9, 0.95) : new Vector3(0.62, -1, 0.72), target = s.focus.clone();
    // La tarjeta tapa la esquina de arriba a la izquierda: el centro se corre un poco hacia el lado libre.
    if (!s.bar) target.addScaledVector(new Vector3(0, 0, 1).cross(dir).normalize(), -s.radius * 0.16);
    return { target: target.toArray() as Vec3, position: target.clone().addScaledVector(dir.normalize(), d).toArray() as Vec3 };
  }

  dispose() {
    this.gone = true;
    this.off();
    this.scene.clearTransientPoses();
    this.scene.clearTransientVisibility();
    this.kit.dispose();
  }
}
