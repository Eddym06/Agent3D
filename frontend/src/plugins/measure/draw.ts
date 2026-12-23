/** Cotas en la escena: líneas y etiquetas de tamaño constante en pantalla. Al estar en la escena, salen también en las capturas. */
import {
  CanvasTexture, Color, DoubleSide, Group, LinearFilter, Mesh, MeshBasicMaterial, type Object3D, OrthographicCamera, PerspectiveCamera, Quaternion, Sprite, SpriteMaterial, SRGBColorSpace, Vector2, Vector3, type Camera, type WebGLRenderer,
} from "three";
import { Line2 } from "three/addons/lines/Line2.js";
import { LineGeometry } from "three/addons/lines/LineGeometry.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { num } from "../../core/i18n";
import type { SceneApi, Vec3 } from "../../core/scene";
import type { Doc } from "../../core/store";
import { mounted } from "../viewer/state";
import { edgesOf, type EntityRef } from "./pick";
import type { Reading } from "./state";

export interface Ink { line: string; paper: string; text: string }

/** Cifras con sentido: ni «40,00000» ni «0». */
export const digits = (v: number) => (Math.abs(v) >= 1000 ? 1 : Math.abs(v) >= 1 ? 2 : 3);
export function format(r: Pick<Reading, "kind" | "value" | "unit"> & { exact?: boolean; diameter_mm?: number }): string {
  if (r.value === null) return "";
  const v = r.kind === "radius" ? (r.diameter_mm ?? r.value * 2) : r.value;
  const text = r.unit === "deg" ? `${num(v, 2)}°` : `${num(v, digits(v))} ${r.unit === "mm2" ? "mm²" : "mm"}`;
  return `${r.exact === false ? "≈ " : ""}${r.kind === "radius" ? "Ø " : ""}${text}`;
}

const size = new Vector2(), at = new Vector3();
/** mm por píxel CSS en el punto de un objeto, para la cámara y el tamaño con que se dibuja ahora (también en una captura). */
function unit(renderer: WebGLRenderer, camera: Camera, object: Object3D): number {
  renderer.getSize(size);
  if (camera instanceof OrthographicCamera) return (camera.top - camera.bottom) / camera.zoom / size.y;
  const c = camera as PerspectiveCamera, deep = Math.max(-at.setFromMatrixPosition(object.matrixWorld).applyMatrix4(camera.matrixWorldInverse).z, 1e-3);
  return (2 * deep * Math.tan((c.fov * Math.PI) / 360)) / size.y;
}

function sprite(canvas: HTMLCanvasElement, width: number, height: number, trash: (() => void)[], order: number): Sprite {
  const map = new CanvasTexture(canvas);
  map.colorSpace = SRGBColorSpace;
  map.minFilter = map.magFilter = LinearFilter;
  map.generateMipmaps = false;
  const material = new SpriteMaterial({ map, depthTest: false, depthWrite: false, toneMapped: false, transparent: true }), s = new Sprite(material);
  s.renderOrder = order;
  s.onBeforeRender = (r, _s, camera) => { const k = unit(r as WebGLRenderer, camera, s); s.scale.set(width * k, height * k, 1); s.updateMatrixWorld(); s.modelViewMatrix.multiplyMatrices(camera.matrixWorldInverse, s.matrixWorld); };
  trash.push(() => { map.dispose(); material.dispose(); });
  return s;
}

const RATIO = 3;
function label(text: string, ink: Ink, trash: (() => void)[], strong: boolean): Sprite {
  const c = document.createElement("canvas"), g = c.getContext("2d")!, font = `500 ${12 * RATIO}px "Spline Sans Mono Variable", Consolas, monospace`;
  g.font = font;
  const w = Math.ceil(g.measureText(text).width / RATIO) + 16, h = 22;
  c.width = w * RATIO; c.height = h * RATIO;
  g.scale(RATIO, RATIO);
  g.beginPath();
  g.roundRect(1, 1, w - 2, h - 2, 6);
  g.fillStyle = strong ? ink.line : ink.paper; g.fill();
  g.lineWidth = 1.25; g.strokeStyle = ink.line; g.stroke();
  g.scale(1 / RATIO, 1 / RATIO);
  g.font = font; g.fillStyle = strong ? ink.paper : ink.text; g.textBaseline = "middle"; g.textAlign = "center";
  g.fillText(text, c.width / 2, c.height / 2 + RATIO);
  return sprite(c, w, h, trash, 12);
}

function dot(p: Vec3, ink: Ink, trash: (() => void)[], px = 9): Sprite {
  const c = document.createElement("canvas"), g = c.getContext("2d")!;
  c.width = c.height = 48;
  g.beginPath(); g.arc(24, 24, 21, 0, Math.PI * 2);
  g.fillStyle = ink.line; g.fill();
  g.lineWidth = 6; g.strokeStyle = ink.paper; g.stroke();
  const s = sprite(c, px, px, trash, 11);
  s.position.set(...p);
  return s;
}

function stroke(points: number[], ink: Ink, trash: (() => void)[], width = 2, dashed = false): Line2 {
  const geometry = new LineGeometry().setPositions(points);
  const material = new LineMaterial({ color: new Color(ink.line).getHex(), linewidth: width, depthTest: false, depthWrite: false, transparent: true, toneMapped: false, dashed, dashSize: 1, gapSize: 0.7 });
  const line = new Line2(geometry, material);
  line.computeLineDistances();
  line.renderOrder = 10;
  line.frustumCulled = false;
  trash.push(() => { geometry.dispose(); material.dispose(); });
  return line;
}

export interface Drawn { group: Group; dispose(): void }

/** Resalta lo elegido o lo que hay bajo el puntero. */
export function highlight(scene: SceneApi, doc: Doc, ref: EntityRef, ink: Ink, strong: boolean): Drawn | null {
  const object = scene.partObject(ref.part), gid = doc.parts[ref.part]?.geometry, group = new Group(), trash: (() => void)[] = [];
  if (!object || !gid) return null;
  object.updateWorldMatrix(true, false);
  if (ref.face) {
    const shape = mounted.stage?.faceShape(ref.part, ref.face);
    if (!shape || !strong) return null; // Al pasar por encima, el visor ya marca el contorno.
    const material = new MeshBasicMaterial({ color: ink.line, transparent: true, opacity: 0.3, side: DoubleSide, depthWrite: false, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
    const mesh = new Mesh(shape, material);
    mesh.frustumCulled = false;
    group.add(mesh);
    trash.push(() => material.dispose());
  } else if (ref.edge) {
    const e = edgesOf(gid)?.find((x) => x.id === ref.edge);
    if (!e) return null;
    group.add(stroke(e.line, ink, trash, strong ? 4 : 3.5));
  } else if (ref.point) group.add(dot(ref.point, ink, trash, strong ? 11 : 13));
  group.applyMatrix4(object.matrixWorld);
  return { group, dispose: () => trash.forEach((f) => f()) };
}

const v = (p: Vec3) => new Vector3(...p);
const mid = (a: Vec3, b: Vec3) => v(a).add(v(b)).multiplyScalar(0.5);

/** Arco entre dos brazos, y su punto medio. */
export function arc(p: Vec3, apex: Vec3, q: Vec3, share = 0.45): { line: number[]; middle: Vector3 } {
  const o = v(apex), a = v(p).sub(o), b = v(q).sub(o), r = Math.min(a.length(), b.length()) * share, from = a.clone().normalize(), to = b.clone().normalize();
  const full = new Quaternion().setFromUnitVectors(from, to), line: number[] = [];
  if (from.dot(to) < -1 + 1e-9) full.setFromAxisAngle(from.clone().cross(Math.abs(from.z) < 0.9 ? new Vector3(0, 0, 1) : new Vector3(1, 0, 0)).normalize(), Math.PI);
  let middle = new Vector3();
  for (let i = 0; i <= 32; i++) {
    const x = from.clone().applyQuaternion(new Quaternion().slerp(full, i / 32)).multiplyScalar(r).add(o);
    if (i === 16) middle = x;
    line.push(x.x, x.y, x.z);
  }
  return { line, middle };
}

export function dimension(r: Reading, refs: EntityRef[], doc: Doc, scene: SceneApi, ink: Ink, strong: boolean): Drawn {
  const group = new Group(), trash: (() => void)[] = [], [a, b, c] = r.points, tag = label(format(r), ink, trash, strong);
  if (r.kind === "angle" && a && b && c) {
    const { line, middle } = arc(a, b, c);
    group.add(stroke([...a, ...b, ...c], ink, trash, 1.25), stroke(line, ink, trash, 2.25), dot(b, ink, trash, 7));
    tag.position.copy(middle);
  } else if (r.kind === "length" && refs[0]?.edge) {
    const own = highlight(scene, doc, refs[0], ink, false);
    if (own) { group.add(own.group); trash.push(own.dispose); }
    tag.position.set(...(r.at ?? a!));
  } else if (a && b) {
    group.add(stroke([...a, ...b], ink, trash), dot(a, ink, trash), dot(b, ink, trash));
    if (r.center) group.add(dot(r.center, ink, trash, 6));
    tag.position.copy(mid(a, b));
  } else if (a) {
    group.add(dot(a, ink, trash));
    tag.position.set(...a);
  }
  if (r.value !== null) group.add(tag);
  // Con una pieza movida solo a la vista (explosión, armado, simulación) la cota no diría la verdad: se esconde.
  const parts = [...new Set(refs.map((x) => x.part))];
  const still = () => parts.every((id) => {
    const o = scene.partObject(id), pose = doc.parts[id]?.pose;
    return !!o?.visible && !!pose && at.set(...(pose.position as Vec3)).distanceToSquared(o.position) < 1e-6 && Math.abs(o.quaternion.dot(new Quaternion(...(pose.quat as [number, number, number, number])))) > 1 - 1e-9;
  });
  group.traverse((x) => {
    const m = (x as Mesh).material as { opacity: number } | undefined, before = x.onBeforeRender;
    if (m) x.onBeforeRender = (...args) => { before.apply(x, args); m.opacity = still() ? 1 : 0; };
  });
  return { group, dispose: () => trash.forEach((f) => f()) };
}
