/** Cables en la escena. Cada fotograma miran dónde están sus piezas: arrastre, juntas, simulación, pasos y explosión incluidos. */
import { Group, Mesh, MeshBasicMaterial, MeshStandardMaterial, Plane, Quaternion, SphereGeometry, TorusGeometry, Vector3 } from "three";
import type { Cable, Step } from "../../core/contract.gen";
import { getScene, type Vec3 } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { stepProgress } from "../steps/progress";
import { at, type Curve, curve, sections } from "./path";
import { pointWorld } from "./state";
import { Tube } from "./tube";

/** Para dibujar un paso concreto sin moverse de él: lo usa la guía. */
export const stage: { override: { index: number; phase: number } | null } = { override: null };

export interface Paint { accent: number; danger: number }
const X = new Vector3(0, 0, 1), dir = new Vector3(), turn = new Quaternion();

/** Cuánto se ve de un cable, de 0 a 1, según el banco y el paso. */
export function shownShare(cable: Pick<Cable, "id" | "points">, doc: Pick<Doc, "parts" | "steps">, mode: string, now: { index: number; phase: number } | null): number {
  const own = cable.points.map((p) => p.anchor?.part).filter((p): p is string => !!p && !!doc.parts[p]);
  // En la cama de impresión y en Resistencia las piezas no están montadas.
  if (mode === "produce" || mode === "strength" || (own.length > 0 && own.every((p) => !doc.parts[p]!.visible))) return 0;
  if (!now) return 1;
  const steps = doc.steps as Step[], mine = steps.findIndex((s) => s.cables?.includes(cable.id));
  if (mine >= 0) return mine < now.index ? 1 : mine > now.index ? 0 : now.phase;
  const placed = new Set(steps.slice(0, now.index + 1).flatMap((s) => s.parts)), pending = new Set(steps.flatMap((s) => s.parts));
  return own.every((p) => placed.has(p) || !pending.has(p)) ? 1 : 0;
}

class Strand {
  readonly group = new Group();
  private tube = new Tube();
  private material: MeshStandardMaterial;
  private metal = new MeshStandardMaterial({ color: "#aab1b6", roughness: 0.35, metalness: 0.7 });
  private rings: Mesh[] = [];
  private ring: TorusGeometry;
  private drawn = "";
  private tense = false;
  private limits: Record<string, number>;
  private clamps: boolean[];
  readonly mesh: Mesh;
  /** El cable abierto se adivina también por dentro de las piezas. */
  private through?: Mesh;

  constructor(readonly cable: Required<Cable>, doc: Doc, private paint: Paint, private open: boolean) {
    this.material = new MeshStandardMaterial({ color: cable.color, roughness: 0.55, emissive: paint.accent, emissiveIntensity: 0 });
    this.mesh = new Mesh(this.tube.geometry, this.material);
    this.mesh.castShadow = this.mesh.receiveShadow = true;
    const r = cable.diameter / 2;
    this.ring = new TorusGeometry(r * 1.12, Math.max(r * 0.3, 0.25), 10, 24);
    this.clamps = cable.points.map((p) => !!p.clamp);
    this.rings = cable.points.map((p) => { const m = new Mesh(this.ring, this.metal); m.visible = !!p.clamp; m.castShadow = true; return m; });
    this.group.add(this.mesh, ...this.rings);
    this.group.userData.cable = cable.id;
    if (open) {
      this.through = new Mesh(this.tube.geometry, new MeshBasicMaterial({ color: paint.accent, transparent: true, opacity: 0.28, depthTest: false, depthWrite: false, toneMapped: false }));
      this.through.renderOrder = 7;
      this.group.add(this.through);
    }
    const home = curve(cable.points.map((p) => pointWorld(p, doc, "home")));
    this.limits = home ? Object.fromEntries(Object.entries(sections(home, this.clamps)).map(([k, v]) => [k, v * (1 + cable.slack) + 0.5])) : {};
  }

  refresh(doc: Doc, mode: string, exploded: boolean, now: { index: number; phase: number } | null, cut: Plane | null) {
    const share = shownShare(this.cable, doc, mode, now), spots = this.cable.points.map((p) => pointWorld(p, doc));
    this.group.visible = share > 0;
    if (!share) return;
    this.material.clippingPlanes = this.metal.clippingPlanes = cut ? [cut] : null;
    const key = spots.map((p) => p?.map((v) => v.toFixed(4)).join() ?? "x").join(";");
    this.tube.show(share);
    this.rings.forEach((m, i) => { m.visible = this.clamps[i]! && spots[i] !== null && share >= 1; });
    // El realce es para editarlo: en los demás bancos y en las imágenes de la guía el cable lleva su color.
    const lit = this.open && mode === "assemble";
    this.material.emissiveIntensity = lit && !this.tense ? 0.45 : 0;
    if (this.through) this.through.visible = lit;
    if (key === this.drawn) return;
    this.drawn = key;
    const c = curve(spots);
    this.mesh.visible = c !== null;
    if (!c) return;
    this.tube.write(c, this.cable.diameter / 2);
    this.tube.show(share);
    this.place(c);
    // Con las piezas entrando o separadas a la vista, la longitud no significa nada.
    const live = !now && !exploded ? sections(c, this.clamps) : {};
    this.tense = Object.entries(live).some(([k, v]) => v > (this.limits[k] ?? Infinity));
    // Tirante: se ve en rojo mientras la junta lo estire más de lo que da de sí.
    this.material.color.set(this.tense ? this.paint.danger : this.cable.color);
  }

  private place(c: Curve) {
    this.rings.forEach((m, i) => {
      const k = c.source.indexOf(i);
      if (k < 0) return;
      const { p, d } = k < c.h.length ? at(c, k, 0) : at(c, k - 1, 1);
      m.position.set(...p);
      m.quaternion.copy(turn.setFromUnitVectors(X, dir.set(...d).normalize()));
    });
  }

  dispose() { (this.through?.material as MeshBasicMaterial | undefined)?.dispose(); this.tube.dispose(); this.material.dispose(); this.metal.dispose(); this.ring.dispose(); }
}

/** Un empalme: varios cables que comparten la punta. Solo se ve cuando ya está tendido alguno de los suyos. */
class Joint {
  readonly mesh: Mesh;
  private geometry: SphereGeometry;
  private material = new MeshStandardMaterial({ color: "#b9bfc4", roughness: 0.4, metalness: 0.6 });
  constructor(private strands: Strand[], private point: Cable["points"][number]) {
    this.geometry = new SphereGeometry(Math.max(...strands.map((s) => s.cable.diameter)) * 0.72, 16, 12);
    this.mesh = new Mesh(this.geometry, this.material);
    this.mesh.castShadow = true;
  }
  refresh(doc: Doc, cut: Plane | null) {
    const at = pointWorld(this.point, doc);
    this.mesh.visible = at !== null && this.strands.some((s) => s.group.visible);
    this.material.clippingPlanes = cut ? [cut] : null;
    if (at) this.mesh.position.set(...at);
  }
  dispose() { this.geometry.dispose(); this.material.dispose(); }
}

/** Puntas que comparten dos cables o más. */
export function shared(cables: Pick<Cable, "id" | "points">[]): { point: Cable["points"][number]; cables: string[] }[] {
  const spots = new Map<string, { point: Cable["points"][number]; cables: string[] }>();
  for (const c of cables) for (const p of [c.points[0], c.points.at(-1)]) {
    if (!p?.anchor?.point) continue;
    const key = `${p.anchor.part}/${p.anchor.point.map((v) => v.toFixed(1)).join()}`, spot = spots.get(key) ?? { point: p, cables: [] };
    spot.cables.push(c.id);
    spots.set(key, spot);
  }
  return [...spots.values()].filter((s) => s.cables.length > 1);
}

/** El grupo se pone al día justo antes de cada dibujo, también en las capturas. */
class Bundle extends Group {
  constructor(private before: () => void) { super(); }
  override updateMatrixWorld(force?: boolean) { this.before(); super.updateMatrixWorld(force); }
}

export function bundle(doc: Doc, paint: Paint, open: string | null): { group: Group; dispose(): void } {
  const strands = (Object.values(doc.cables) as Required<Cable>[]).map((c) => new Strand(c, doc, paint, c.id === open));
  const joints = shared(Object.values(doc.cables)).map((j) => new Joint(strands.filter((s) => j.cables.includes(s.cable.id)), j.point));
  const cut = new Plane();
  const group = new Bundle(() => {
    const { session, document } = useStore.getState(), p = stepProgress.getState(), s = session?.section;
    if (s?.enabled) { cut.normal.set(...(s.normal as Vec3)).negate(); cut.constant = s.offset!; }
    const now = stage.override ?? (p.active ? { index: p.index, phase: p.phase } : null);
    const plane = s?.enabled ? cut : null;
    for (const x of strands) x.refresh((document as Doc | null) ?? doc, session?.mode ?? "", (session?.explode ?? 0) > 0, now, plane);
    for (const j of joints) j.refresh((document as Doc | null) ?? doc, plane);
  });
  group.add(...strands.map((s) => s.group), ...joints.map((j) => j.mesh));
  return { group, dispose: () => { strands.forEach((s) => s.dispose()); joints.forEach((j) => j.dispose()); } };
}

/** Bola de tamaño constante en pantalla, siempre a la vista. */
export function bead(p: Vec3, color: number, px: number, solid = true): { mesh: Mesh; dispose(): void } {
  const geometry = new SphereGeometry(1, 20, 14), material = new MeshBasicMaterial({ color, depthTest: false, toneMapped: false, transparent: true, opacity: solid ? 1 : 0.6 }), mesh = new Mesh(geometry, material);
  mesh.position.set(...p);
  mesh.renderOrder = 9;
  mesh.onBeforeRender = (_r, _s, camera) => {
    const scene = getScene(), c = scene?.camera(), h = scene?.three.canvas.clientHeight || 1;
    if (!c) return;
    const far = c.projection === "orthographic" ? new Vector3(...(c.position as Vec3)).distanceTo(new Vector3(...(c.target as Vec3))) : camera.position.distanceTo(mesh.position);
    mesh.scale.setScalar(((2 * far * Math.tan(((c.fov ?? 35) * Math.PI) / 360)) / h) * px);
    mesh.updateMatrixWorld();
    mesh.modelViewMatrix.multiplyMatrices(camera.matrixWorldInverse, mesh.matrixWorld);
  };
  return { mesh, dispose: () => { geometry.dispose(); material.dispose(); } };
}
