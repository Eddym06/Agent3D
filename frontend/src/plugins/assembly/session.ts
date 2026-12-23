/** Une el tirador, el encaje y los choques con la escena. Vive mientras el visor esté montado. */
import { type BufferGeometry, Mesh, MeshBasicMaterial, MeshStandardMaterial, PerspectiveCamera, Quaternion, SphereGeometry, Vector2, Vector3 } from "three";
import { call, CommandError, run } from "../../core/api";
import type { Joint, Pose } from "../../core/contract.gen";
import { num } from "../../core/i18n";
import { easeOutExpo, motionScale } from "../../core/motion";
import type { SceneApi } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { css } from "../viewer/stage";
import { latest, setHover, visibleSelection } from "../viewer/state";
import { Gizmo, type Handle, type Motion } from "./gizmo";
import { applyRigid, centerOf, drivingJoint, jointHandle, type Rigid, snapTo, still } from "./rigid";
import { commitTransient, type FitPreview, fitParams, type Pair, setTool, useAssembly } from "./state";

const AXES = [["x", "#d8453e"], ["y", "#4f9a3a"], ["z", "#2f78d4"]] as const;
const DEG = 180 / Math.PI;

/** Lo que puede mover el tirador ahora mismo; el panel muestra lo mismo. */
export function moveTarget(): { ids: string[]; joint: Joint | null } {
  const doc = useStore.getState().document, { byJoint, commands } = useAssembly.getState();
  const ids = visibleSelection().filter((id) => doc?.parts[id]?.visible);
  const joint = doc && ids.length === 1 && byJoint && commands.has("joints.set_value") ? drivingJoint(doc, ids[0]!) : null;
  return { ids: ids.filter((id) => !doc?.parts[id]?.locked), joint };
}

/** Dónde se dibuja el tirador de una junta: en la pieza si avanza; en el eje, a su altura, si gira. */
function jointPivot(doc: Doc, joint: Joint, ids: string[]): Vector3 {
  const { drive, origin, axis } = jointHandle(doc, joint), center = centerOf(doc, ids);
  return drive === "slide" ? center : origin.clone().addScaledVector(axis, center.sub(origin).dot(axis));
}

const signed = (v: number, digits: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${num(Math.abs(v), digits)}`;

export function mountAssembly(scene: SceneApi) {
  const stops: (() => void)[] = [];
  stops.push(mountMove(scene), mountFit(scene), mountFocus(scene));
  return () => stops.forEach((f) => f());
}

function mountMove(scene: SceneApi) {
  let motion: Rigid = still(new Vector3()), ids: string[] = [], joint: Joint | null = null, startValue = 0, sent = 0, busy = false;
  const sendJoint = latest((value: number) => run("joints.set_value", { joint: joint!.id, value }));

  const readout = (text: string) => {
    const p = scene.project(motion.pivot.clone().add(motion.shift).toArray());
    useAssembly.setState({ readout: { text, x: p.x, y: p.y } });
  };

  const gizmo = new Gizmo(scene, {
    start: () => {
      const doc = useStore.getState().document!;
      ({ ids, joint } = moveTarget());
      motion = still(joint ? jointPivot(doc, joint, ids) : centerOf(doc, ids));
      startValue = sent = joint?.value ?? 0;
      scene.clearTransientPoses();
    },
    move: (m) => {
      if (joint) return moveJoint(m);
      const { step, turn } = useAssembly.getState(), doc = useStore.getState().document!;
      const mm = m.fine ? 0 : step;
      if (m.handle.kind === "spin") {
        const deg = snapTo(m.amount * DEG, m.fine ? 0 : turn);
        motion.turn = new Quaternion().setFromAxisAngle(m.handle.dir, deg / DEG);
        readout(`${signed(deg, 1)}°`);
      } else if (m.handle.kind === "slide") {
        const d = snapTo(m.amount, mm);
        motion.shift = m.handle.dir.clone().multiplyScalar(d);
        readout(`${signed(d, 2)} mm`);
      } else {
        // En un plano se ajusta por separado en cada uno de sus dos ejes.
        const [u, v] = handles.filter((h) => h.kind === "slide" && h.id !== m.handle.id.replace("plane.", "slide.")).map((h) => h.dir) as [Vector3, Vector3];
        const a = snapTo(m.shift.dot(u), mm), b = snapTo(m.shift.dot(v), mm);
        motion.shift = u.clone().multiplyScalar(a).addScaledVector(v, b);
        readout(`${signed(a, 2)}  ${signed(b, 2)} mm`);
      }
      for (const id of ids) if (doc.parts[id]) scene.setTransientPose(id, applyRigid(motion, doc.parts[id]!.pose!));
      gizmo.setPivot(motion.pivot.clone().add(motion.shift));
    },
    end: () => void finish(),
    cancel: () => {
      useAssembly.setState({ readout: null });
      if (joint && sent !== startValue) void sendJoint(startValue);
      scene.clearTransientPoses();
      refresh();
    },
  });
  let handles: Handle[] = [];

  function moveJoint(m: Motion) {
    const { step, turn } = useAssembly.getState(), spin = m.handle.kind === "spin", l = joint!.limits;
    const by = spin ? snapTo(m.amount * DEG, m.fine ? 0 : turn) : snapTo(m.amount, m.fine ? 0 : step);
    const value = Math.min(Math.max(startValue + by, l?.lower ?? -Infinity), l?.upper ?? Infinity);
    if (!spin) { motion.shift = m.handle.dir.clone().multiplyScalar(value - startValue); gizmo.setPivot(motion.pivot.clone().add(motion.shift)); }
    readout(spin ? `${num(value, 1)}°` : `${num(value, 2)} mm`);
    if (value === sent) return;
    sent = value;
    void sendJoint(value);
  }

  async function finish() {
    useAssembly.setState({ readout: null });
    const doc = useStore.getState().document;
    if (!joint && doc && (motion.shift.lengthSq() > 1e-12 || Math.abs(motion.turn.w) < 1 - 1e-12)) {
      const poses: Record<string, Pose> = {};
      for (const id of ids) if (doc.parts[id]) poses[id] = applyRigid(motion, doc.parts[id]!.pose!);
      busy = true;
      await commitTransient("parts.move", { poses }, ids);
      busy = false;
    }
    refresh();
  }

  function refresh() {
    if (gizmo.dragging || busy) return;
    const s = useStore.getState(), a = useAssembly.getState(), doc = s.document;
    const on = doc && a.tool === "move" && s.session?.mode === "assemble" && (s.session.explode ?? 0) < 1e-3;
    const target = on ? moveTarget() : null;
    if (!doc || !target?.ids.length) { handles = []; gizmo.setHandles([]); return; }
    if (target.joint) {
      const h = jointHandle(doc, target.joint);
      handles = [{ id: `joint.${h.drive}`, kind: h.drive, dir: h.axis, color: jointColor(), full: true }];
      gizmo.setPivot(jointPivot(doc, target.joint, target.ids));
    } else {
      const q = a.space === "local" ? new Quaternion(...doc.parts[target.ids[0]!]!.pose!.quat!) : new Quaternion();
      handles = AXES.flatMap(([id, color], i) => {
        const dir = new Vector3().setComponent(i, 1).applyQuaternion(q);
        return (["plane", "spin", "slide"] as const).map((kind) => ({ id: `${kind}.${id}`, kind, dir, color }));
      });
      gizmo.setPivot(centerOf(doc, target.ids));
    }
    gizmo.setHandles(handles);
  }
  const jointColor = () => `#${css("--accent").getHexString()}`;

  gizmo.onHover = (inside) => { if (inside) setHover(null); };
  const paint = () => gizmo.setColors(css("--accent"), css("--surface"));
  paint();
  refresh();
  const offs = [
    useStore.subscribe((s, p) => {
      if (s.ui.theme !== p.ui.theme) requestAnimationFrame(paint);
      if (s.document !== p.document || s.session?.selection !== p.session?.selection || s.session?.mode !== p.session?.mode || s.session?.explode !== p.session?.explode) {
        if (gizmo.dragging && !joint && (s.document?.id !== p.document?.id || ids.some((id) => s.document?.parts[id] !== p.document?.parts[id]))) gizmo.abort();
        refresh();
      }
    }),
    useAssembly.subscribe((s, p) => { if (s.tool !== p.tool || s.space !== p.space || s.byJoint !== p.byJoint || s.commands !== p.commands) { if (s.tool !== p.tool) gizmo.abort(); refresh(); } }),
  ];
  return () => { offs.forEach((f) => f()); gizmo.dispose(); };
}

/** Enseña el encaje antes de aplicarlo: la pieza va hasta allí como pose temporal. */
function mountFit(scene: SceneApi) {
  let ticket = 0, shown: string[] = [], stop = () => {};
  const clear = () => {
    stop();
    for (const id of shown) scene.setTransientPose(id, null);
    shown = [];
  };
  const show = (preview: FitPreview) => {
    const doc = useStore.getState().document!, entries = Object.entries(preview.poses).filter(([id]) => doc.parts[id]);
    const from = new Map(entries.map(([id]) => {
      const o = scene.partObject(id);
      return [id, { position: o?.position.clone() ?? new Vector3(), quat: o?.quaternion.clone() ?? new Quaternion() }];
    }));
    stop();
    for (const id of shown) if (!preview.poses[id]) scene.setTransientPose(id, null);
    shown = entries.map(([id]) => id);
    const ms = 420 * motionScale();
    let elapsed = 0;
    const off = scene.onFrame((dt) => {
      elapsed += dt * 1000;
      const k = ms ? easeOutExpo(Math.min(elapsed / ms, 1)) : 1;
      for (const [id, pose] of entries) {
        const f = from.get(id)!;
        scene.setTransientPose(id, k >= 1 ? pose : {
          position: f.position.clone().lerp(new Vector3(...pose.position!), k).toArray(),
          quat: f.quat.clone().slerp(new Quaternion(...pose.quat!), k).toArray() as Pose["quat"],
        });
      }
      if (k >= 1) off();
    });
    stop = off;
  };
  const refresh = async () => {
    const mine = ++ticket, { tool } = useAssembly.getState();
    const params = tool === "fit" ? fitParams() : null;
    if (!params) { clear(); if (useAssembly.getState().preview || useAssembly.getState().fitError) useAssembly.setState({ preview: null, fitError: null }); return; }
    try {
      const { result } = await call<FitPreview>("parts.snap_preview", params, { quiet: true });
      if (mine !== ticket) return;
      useAssembly.setState({ preview: result, fitError: null });
      show(result);
    } catch (e) {
      if (!(e instanceof CommandError)) throw e;
      if (mine !== ticket) return;
      clear();
      useAssembly.setState({ preview: null, fitError: [e.error.message, e.error.hint].filter(Boolean).join(" ") });
    }
  };
  const offs = [
    useStore.subscribe((s, p) => { if (useAssembly.getState().tool === "fit" && (s.session?.selection.faces !== p.session?.selection.faces || s.document !== p.document)) void refresh(); }),
    useAssembly.subscribe((s, p) => { if (s.tool !== p.tool || s.fit !== p.fit) void refresh(); }),
  ];
  return () => { ticket++; offs.forEach((f) => f()); clear(); };
}

/** Señala un choque: las dos piezas translúcidas, el resto atenuado y una marca donde se tocan. */
function mountFocus(scene: SceneApi) {
  let undo = () => {};
  const show = (pair: Pair | null) => {
    undo();
    undo = () => {};
    if (!pair) return;
    const cleaners: (() => void)[] = [];
    const ghosts = scene.partIds().filter((id) => id !== pair.a && id !== pair.b);
    ghosts.forEach((id) => scene.setTransientVisibility(id, "ghost"));
    cleaners.push(() => ghosts.forEach((id) => scene.setTransientVisibility(id, null)));
    const danger = css(pair.kind === "contact" ? "--warn" : "--danger"), rest = css("--text-muted");
    [[pair.a, danger, 0.6], [pair.b, rest, 0.4]].forEach((row) => {
      const [id, color, opacity] = row as [string, typeof danger, number];
      const surface = scene.partObject(id)?.children[0] as Mesh | undefined;
      if (!surface) return;
      const material = new MeshStandardMaterial({ color, transparent: true, opacity, depthWrite: false, roughness: 0.6 });
      scene.setPartOverlay(id, { geometry: surface.geometry as BufferGeometry, material });
      cleaners.push(() => { scene.setPartOverlay(id, null); material.dispose(); });
    });
    if (pair.point.length === 3) {
      const at = new Vector3(...pair.point);
      const dot = (size: number, opacity: number) => {
        const m = new Mesh(new SphereGeometry(1, 24, 16), new MeshBasicMaterial({ color: danger, transparent: true, opacity, depthTest: false, depthWrite: false, toneMapped: false }));
        m.renderOrder = 19; m.frustumCulled = false; m.matrixAutoUpdate = m.matrixWorldAutoUpdate = false;
        m.onBeforeRender = (r, _s, camera) => {
          const e = camera.projectionMatrix.elements, depth = camera instanceof PerspectiveCamera ? -at.clone().applyMatrix4(camera.matrixWorldInverse).z : 1;
          m.matrixWorld.makeScale(1, 1, 1).multiplyScalar(((2 * depth) / e[5]! / r.getSize(new Vector2()).y) * size).setPosition(at);
          m.matrixWorld.elements[15] = 1;
        };
        const off = scene.addLayer("assembly.collision", m);
        cleaners.push(() => { off(); m.geometry.dispose(); (m.material as MeshBasicMaterial).dispose(); });
      };
      dot(15, 0.28); dot(5, 1);
    }
    undo = () => cleaners.forEach((f) => f());
  };
  const offs = [
    useAssembly.subscribe((s, p) => { if (s.focus !== p.focus) show(s.focus); }),
    useStore.subscribe((s, p) => {
      if (useAssembly.getState().focus && (s.session?.mode !== p.session?.mode || s.document?.parts !== p.document?.parts)) useAssembly.setState({ focus: null });
      if (s.session?.mode !== p.session?.mode) setTool("none");
      if (s.document?.id !== p.document?.id) useAssembly.setState({ report: null, checked: null });
    }),
  ];
  return () => { offs.forEach((f) => f()); undo(); };
}
