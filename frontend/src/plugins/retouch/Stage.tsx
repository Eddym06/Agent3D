/** Cómo se ve un retoque en la escena: lo nuevo marcado, lo que desaparece como un velo rojo, y la forma de antes a un toque. */
import { useEffect } from "react";
import { BufferAttribute, BufferGeometry, DoubleSide, Group, LineBasicMaterial, LineSegments, Matrix4, Mesh, MeshBasicMaterial, MeshStandardMaterial, PlaneGeometry, Quaternion, Vector3 } from "three";
import { lookOf } from "../../core/finish";
import { type SceneApi, withScene } from "../../core/scene";
import { type Store, useStore } from "../../core/store";
import { themedHex, useSettledTheme } from "../motion/theme";
import { decodeMesh, type PartMesh } from "../viewer/mesh";
import { useViewer } from "../viewer/state";
import { noteOf, prepare, subject, useRetouch } from "./state";

const cache = new Map<string, Promise<PartMesh | null>>();
export function mesh(id: string): Promise<PartMesh | null> {
  let p = cache.get(id);
  if (!p) {
    if (cache.size > 24) cache.delete(cache.keys().next().value!);
    p = fetch(`/api/geometry/${id}/mesh`).then(async (r) => (r.ok ? decodeMesh(await r.arrayBuffer()) : null)).catch(() => null);
    cache.set(id, p);
  }
  return p;
}
/** Solo unas caras de la malla. */
export function only(m: PartMesh, ids: string[]): BufferGeometry {
  const want = new Set(ids), all = m.surface.index!.array, out: number[] = [], g = new BufferGeometry();
  for (const [id, start, count] of m.faces) if (want.has(id)) for (let i = start; i < start + count; i++) out.push(all[i]!);
  g.setAttribute("position", m.surface.getAttribute("position"));
  g.setAttribute("normal", m.surface.getAttribute("normal"));
  g.setIndex(new BufferAttribute(new Uint32Array(out), 1));
  return g;
}

interface Show { part: string; shape: string | null; before: string; after: string; fresh: string[]; gone: string[]; color: string }
/** Qué enseñar ahora: lo que se prepara, cómo era antes del último cambio, o lo que acaba de hacer la IA. */
function showing(s: Store, r: ReturnType<typeof useRetouch.getState>): Show | null {
  const parts = s.document?.parts;
  if (r.draft && r.result && parts?.[r.draft.params.part]) {
    const x = r.result;
    return { part: r.draft.params.part, shape: r.before ? null : x.geometry_after, before: x.geometry_before, after: x.geometry_after, fresh: r.before ? [] : x.new_faces, gone: r.before ? [] : x.gone_faces, color: "--accent" };
  }
  const part = r.before ? subject(s)?.part : r.flash?.part, entry = r.before && part ? noteOf(s.document, part)?.log.at(-1) : r.flash?.entry;
  if (!part || !entry || !parts?.[part]) return null;
  const now = parts[part].geometry;
  return r.before ? { part, shape: entry.before, before: entry.before, after: now, fresh: [], gone: [], color: "--agent" }
    : { part, shape: null, before: entry.before, after: now, fresh: entry.new_faces ?? [], gone: entry.gone_faces ?? [], color: "--agent" };
}

function mount(scene: SceneApi, x: Show) {
  const s = useStore.getState(), part = s.document!.parts[x.part]!, group = new Group(), off = scene.addLayer("retouch", group), trash: { dispose(): void }[] = [];
  const pose = scene.partObject(x.part);
  if (pose) { pose.updateWorldMatrix(true, false); group.applyMatrix4(pose.matrixWorld); }
  let alive = true, covered = false;
  const film = (g: BufferGeometry, color: string, opacity: number) => {
    const m = new MeshBasicMaterial({ color: themedHex(color), transparent: true, opacity, side: DoubleSide, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
    trash.push(g, m);
    group.add(new Mesh(g, m));
  };
  void Promise.all([x.shape ? mesh(x.shape) : null, x.fresh.length ? mesh(x.after) : null, x.gone.length ? mesh(x.before) : null]).then(([shape, after, before]) => {
    if (!alive) return;
    if (shape) {
      const mat = part.material ? s.document!.materials[part.material] : undefined;
      const look = lookOf(part, mat, 0.8), material = new MeshStandardMaterial({ ...look, transparent: look.opacity < 1, depthWrite: look.opacity === 1 });
      const lines = new LineBasicMaterial({ color: themedHex("--text"), transparent: true, opacity: 0.45 });
      trash.push(material, lines);
      scene.setPartOverlay(x.part, { geometry: shape.surface, material });
      covered = true;
      group.add(new LineSegments(shape.edges, lines));
    }
    if (after) film(only(after, x.fresh), x.color, 0.5);
    if (before) film(only(before, x.gone), "--danger", 0.28);
    scene.invalidate();
  });
  return () => {
    alive = false;
    off();
    if (covered) scene.setPartOverlay(x.part, null);
    trash.forEach((t) => t.dispose());
  };
}

/** Caja de la pieza en el mundo, para situar el corte. */
export function worldBox(s: Store, id: string): [Vector3, Vector3] | null {
  const part = s.document?.parts[id], g = part && s.document!.geometries[part.geometry];
  if (!g) return null;
  const m = new Matrix4().compose(new Vector3(...part.pose.position), new Quaternion(...part.pose.quat), new Vector3(1, 1, 1));
  const lo = new Vector3(Infinity, Infinity, Infinity), hi = lo.clone().negate(), p = new Vector3();
  for (let i = 0; i < 8; i++) {
    p.set((i & 1 ? g.bbox_max : g.bbox_min)[0]!, (i & 2 ? g.bbox_max : g.bbox_min)[1]!, (i & 4 ? g.bbox_max : g.bbox_min)[2]!).applyMatrix4(m);
    lo.min(p); hi.max(p);
  }
  return [lo, hi];
}

export function RetouchStage() {
  const r = useRetouch(), theme = useSettledTheme(), key = useStore((s) => JSON.stringify(showing(s, r))), part = useStore((s) => subject(s)?.part);
  const cut = r.cut, placing = r.draft?.command === "shape.add_hole";
  useEffect(() => {
    const x = JSON.parse(key) as Show | null;
    return x ? withScene((scene) => mount(scene, x)) : undefined;
  }, [key, theme]);
  // Con un agujero a medio poner, pulsar otro punto lo lleva allí.
  useEffect(() => {
    if (!placing) return;
    return withScene((scene) => {
      const at = (x: number, y: number) => { const hit = scene.pick(x, y); return hit && hit.part === useRetouch.getState().draft?.params.part ? hit : null; };
      const probe = {
        move: (x: number, y: number) => !!at(x, y), leave() {},
        click(x: number, y: number) { const hit = at(x, y), d = useRetouch.getState().draft; if (hit && d) prepare({ ...d, params: { ...d.params, at: hit.point } }); },
      };
      useViewer.setState({ probe, hover: null });
      return () => { if (useViewer.getState().probe === probe) useViewer.setState({ probe: null }); };
    });
  }, [placing]);
  useEffect(() => {
    const box = cut && part ? worldBox(useStore.getState(), part) : null;
    if (!cut || !box) return;
    return withScene((scene) => {
      const size = box[1].clone().sub(box[0]), [u, v] = [[1, 2], [0, 2], [0, 1]][cut.axis]!, pad = Math.max(size.x, size.y, size.z) * 0.12;
      const g = new PlaneGeometry(size.getComponent(u!) + pad, size.getComponent(v!) + pad), m = new MeshBasicMaterial({ color: themedHex("--accent"), transparent: true, opacity: 0.55, side: DoubleSide, depthWrite: false }), plane = new Mesh(g, m);
      plane.position.copy(box[0]).add(box[1]).multiplyScalar(0.5).setComponent(cut.axis, box[0].getComponent(cut.axis) + size.getComponent(cut.axis) * cut.at);
      if (cut.axis === 0) plane.rotation.set(Math.PI / 2, Math.PI / 2, 0); else if (cut.axis === 1) plane.rotation.x = Math.PI / 2;
      const off = scene.addLayer("retouch.cut", plane);
      return () => { off(); g.dispose(); m.dispose(); };
    });
  }, [cut, part, theme]);
  return null;
}
