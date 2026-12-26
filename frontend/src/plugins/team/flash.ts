/** Destello breve, del color de la IA, sobre la pieza que acaba de cambiar. */
import { Color, DoubleSide, Group, type Material, Mesh, MeshBasicMaterial } from "three";
import { easeInOutCubic, reducedMotion } from "../../core/motion";
import { getScene, type SceneApi } from "../../core/scene";

const MS = 1500;
const PEAK = 0.62;
interface Glow { parts: { id: string; from: Mesh; copy: Mesh }[]; material: MeshBasicMaterial; start: number }

const layer = new Group();
let glows: Glow[] = [];
let stop: (() => void) | null = null;
let owner: SceneApi | null = null;
let remove: (() => void) | null = null;

/** El color de verdad de una variable CSS con `light-dark()`, según el tema de ahora. */
export function realColor(css: string): string {
  const probe = document.createElement("span");
  probe.style.color = css;
  document.body.append(probe);
  const out = getComputedStyle(probe).color;
  probe.remove();
  return out || "#ff9159";
}

function drop(g: Glow) {
  for (const p of g.parts) layer.remove(p.copy);
  g.material.dispose();
}

function step() {
  const now = performance.now();
  glows = glows.filter((g) => {
    const k = (now - g.start) / MS;
    if (k >= 1) { drop(g); return false; }
    // Sin movimiento, un tono fijo que aparece y se va; con él, se apaga poco a poco.
    g.material.opacity = reducedMotion() ? PEAK / 2 : PEAK * (1 - easeInOutCubic(k));
    for (const p of g.parts) { p.from.updateWorldMatrix(true, false); p.copy.matrix.copy(p.from.matrixWorld); }
    return true;
  });
  if (!glows.length) { stop?.(); stop = null; owner?.invalidate(); }
}

export function flash(ids: string[], css: string) {
  // La malla nueva llega un instante después que el cambio.
  window.setTimeout(() => light(ids, css), 120);
}

function light(ids: string[], css: string) {
  const scene = getScene();
  if (!scene || document.hidden) return;
  if (scene !== owner) {
    remove?.();
    glows.forEach(drop);
    glows = [];
    stop?.();
    stop = null;
    owner = scene;
    remove = scene.addLayer("team.flash", layer);
  }
  const material = new MeshBasicMaterial({ color: new Color(realColor(css)), transparent: true, opacity: PEAK, depthWrite: false, side: DoubleSide, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
  const parts: Glow["parts"] = [];
  for (const id of new Set(ids)) {
    // Una pieza que vuelve a cambiar empieza de nuevo, no se acumula.
    for (const g of glows) g.parts = g.parts.filter((p) => { if (p.id === id) layer.remove(p.copy); return p.id !== id; });
    scene.partObject(id)?.traverseVisible((o) => {
      if (!(o as Mesh).isMesh || !o.userData.part || !((o as Mesh).material as Material)) return;
      const from = o as Mesh, copy = new Mesh(from.geometry, material);
      copy.matrixAutoUpdate = false;
      copy.renderOrder = 5;
      parts.push({ id, from, copy });
      layer.add(copy);
    });
  }
  if (!parts.length) { material.dispose(); return; }
  glows.push({ parts, material, start: performance.now() });
  stop ??= scene.onFrame(step);
  step();
}

/** Aparta los destellos mientras se captura la escena. Devuelve cómo volver a ponerlos. */
export function hideFlashes(): () => void {
  layer.visible = false;
  return () => { layer.visible = true; };
}
