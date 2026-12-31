/** Imagen de un paso como en un manual: lo ya montado en gris, lo que entra en su color y con su recorrido, sobre papel blanco. */
import { BufferGeometry, Color, Group, Line, LineBasicMaterial, LineDashedMaterial, LineSegments, type Material, Mesh, MeshStandardMaterial, type Object3D, Quaternion, Vector3 } from "three";
import type { Camera, Step } from "../../core/contract.gen";
import { lookOf } from "../../core/finish";
import { getScene } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { stage as cables } from "../cables/layer";
import { looksReady } from "../electronics/looks";
import { poseAt } from "../steps/path";
import { benchOpen, draw, steps } from "../steps/state";
import { setHover } from "../viewer/state";

interface Request { id: string; step: string; phase: number; width: number; height: number; camera: Camera }
/** Aclara el modelo de un componente que ya estaba montado. Devuelve cómo dejarlo como estaba. */
function fadeLook(look: Object3D): () => void {
  const back: (() => void)[] = [], made = new Map<Material, Material>(), paper = new Color(GREY);
  const pale = (m: Material) => {
    let own = made.get(m);
    if (!own) {
      own = m.clone();
      const c = own as Partial<MeshStandardMaterial>;
      c.color?.lerp(paper, 0.62);
      if (c.metalness !== undefined) c.metalness *= 0.3;
      if (c.roughness !== undefined) c.roughness = Math.max(c.roughness, 0.7);
      made.set(m, own);
    }
    return own;
  };
  look.traverse((o) => {
    if (!(o instanceof Mesh)) return;
    const was = o.material as Material | Material[];
    o.material = Array.isArray(was) ? was.map(pale) : pale(was);
    back.push(() => { o.material = was; });
  });
  return () => { back.forEach((f) => f()); made.forEach((m) => m.dispose()); };
}

const GREY = "#d3d8db", FAINT = "#7d868d", INK = "#14181b", PATH = "#17579c";

/** Prepara la escena, la captura y la deja como estaba, todo en el mismo turno: en pantalla no se ve pasar. */
export async function captureStep(r: Request): Promise<Blob | null> {
  const scene = getScene(), store = useStore.getState(), doc = store.document as Doc | null, session = store.session;
  const list = steps(), index = list.findIndex((s) => s.id === r.step), step = list[index] as Step | undefined;
  if (!scene || !doc || !session || !step || !benchOpen()) return null;
  const mine = new Set(step.parts), placed = new Set(list.slice(0, index).flatMap((s) => s.parts).filter((p) => !mine.has(p)));
  if ([...mine, ...placed].some((p) => !scene.partObject(p))) return null; // Las mallas aún no han llegado.
  const root = new Group(), trash: { dispose(): void }[] = [], keep = <T extends { dispose(): void }>(x: T) => { trash.push(x); return x; };
  const faint = keep(new LineBasicMaterial({ color: FAINT })), ink = keep(new LineBasicMaterial({ color: INK }));
  const hidden: { visible: boolean }[] = [], undo: (() => void)[] = [];
  let off = () => {}, image: Promise<Blob>;
  try {
    setHover(null);
    cables.override = { index, phase: 1 };
    store.patchSession({ section: { ...session.section, enabled: false }, selection: { parts: [], faces: [] } });
    for (const part of Object.values(doc.parts)) {
      const now = mine.has(part.id), shown = now || placed.has(part.id);
      scene.setTransientVisibility(part.id, shown && part.visible ? null : "hidden");
      if (!shown || !part.visible) continue;
      const at = now ? poseAt(doc, step, part.id, r.phase).pose : part.home!;
      scene.setTransientPose(part.id, at);
      const object = scene.partObject(part.id)!, [surface, edges] = object.children as [Mesh, LineSegments], more = object.children.slice(2);
      const thread = more.find((o) => o.userData.thread) as Mesh | undefined, look = more.find((o) => o !== thread);
      // Un componente de la biblioteca sale con su modelo, igual que en la escena, y no con la forma sencilla de los cálculos.
      if (look) { if (!now) undo.push(fadeLook(look)); path(part.id, part.geometry, now); continue; }
      const material = part.material ? doc.materials[part.material] : undefined;
      const own = now ? lookOf(part, material, 0.5) : { color: GREY, roughness: 0.9, metalness: 0, opacity: 1 };
      if (now && !material && !part.finish) own.roughness = 0.6;
      scene.setPartOverlay(part.id, { geometry: (thread ?? surface).geometry, material: keep(new MeshStandardMaterial({
        ...own, transparent: own.opacity < 1, depthWrite: own.opacity === 1,
        polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1,
      })) });
      const lines = new LineSegments(edges.geometry, now ? ink : faint);
      lines.position.copy(object.position);
      lines.quaternion.copy(object.quaternion);
      root.add(lines);
      path(part.id, part.geometry, now);
    }
    function path(id: string, geometry: string, now: boolean) {
      if (now && r.phase < 1 && (step!.path?.length ?? 0) > 0) {
        const c = new Vector3(...doc!.geometries[geometry]!.center_of_mass);
        const points = Array.from({ length: 33 }, (_, i) => {
          const { pose } = poseAt(doc!, { ...step!, turns: 0 }, id, i / 32);
          return c.clone().applyQuaternion(new Quaternion(...(pose.quat as [number, number, number, number]))).add(new Vector3(...pose.position!));
        });
        const far = points[0]!.distanceTo(points[32]!), dash = keep(new LineDashedMaterial({ color: PATH, dashSize: Math.max(far / 24, 0.5), gapSize: Math.max(far / 36, 0.3), depthTest: false }));
        const line = new Line(keep(new BufferGeometry().setFromPoints(points)), dash);
        line.computeLineDistances();
        line.renderOrder = 6;
        root.add(line);
      }
    }
    off = scene.addLayer("guide.step", root);
    const fresh = new Set(step.cables ?? []);
    root.parent?.children.find((x) => x.name === "cables")?.traverse((o) => { if (o.userData.cable && !fresh.has(o.userData.cable as string)) undo.push(fadeLook(o)); });
    for (const x of root.parent?.children ?? []) if (x !== root && x.visible && x.name !== "cables") { x.visible = false; hidden.push(x); }
    // `capture` dibuja antes de su primera espera: cuando devuelve la promesa, la escena ya se puede restaurar.
    image = scene.capture({ width: r.width, height: r.height, camera: r.camera, transparent: true });
  } finally {
    restore();
  }
  return image;

  function restore() {
    if (!scene || !doc) return;
    off();
    cables.override = null;
    hidden.forEach((x) => { x.visible = true; });
    undo.forEach((f) => f());
    for (const id of [...mine, ...placed]) scene.setPartOverlay(id, null);
    scene.clearTransientPoses();
    scene.clearTransientVisibility();
    trash.forEach((x) => x.dispose());
    useStore.getState().patchSession({ section: session!.section, selection: session!.selection });
    draw();
  }
}

export async function answer(r: Request) {
  try {
    await looksReady();
    const image = await captureStep(r);
    if (image) await fetch(`/api/x/guide/images/${r.id}`, { method: "POST", body: image });
  } catch (e) {
    console.error("No se pudo dibujar el paso", e);
  }
}
