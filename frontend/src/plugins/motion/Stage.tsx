/** Sin interfaz propia: reproduce la simulación y dibuja los ejes de las juntas mientras el banco está abierto. */
import { useEffect } from "react";
import { BufferGeometry, ConeGeometry, Group, Line, LineBasicMaterial, LineDashedMaterial, Matrix4, Mesh, MeshBasicMaterial, Quaternion, SphereGeometry, Vector3 } from "three";
import type { Joint } from "../../core/contract.gen";
import { type SceneApi, withScene } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { axes, DOFS, Mechanism, poseMatrix } from "./kinematics";
import { endDrag, enter, leave, type Preview, shownPose, stopLive, tick, useMotion } from "./state";

const themed = (name: string) => {
  const probe = document.createElement("i");
  probe.style.color = `var(${name})`;
  document.body.append(probe);
  const c = document.createElement("canvas").getContext("2d")!;
  c.fillStyle = getComputedStyle(probe).color;
  probe.remove();
  c.fillRect(0, 0, 1, 1);
  const [r, g, b] = c.getImageData(0, 0, 1, 1).data;
  return (r! << 16) | (g! << 8) | b!;
};

/** Longitud de medio eje: acorde con la pieza que se mueve, sin salirse del ensamble. */
function reach(doc: Doc, part: string | undefined): number {
  const g = doc.geometries[doc.parts[part ?? ""]?.geometry ?? ""];
  if (!g) return 30;
  const size = Math.hypot(...g.bbox_max.map((v, i) => v - g.bbox_min[i]!));
  return Math.min(Math.max(size * 0.45, 8), 90);
}

/** Símbolo de una junta en su propio marco: línea del eje, arco si gira, flechas si avanza. */
function symbol(j: Pick<Joint, "type" | "origin" | "axis" | "axis2">, size: number, color: number, strong: boolean): { group: Group; dispose: () => void } {
  const group = new Group(), trash: { dispose(): void }[] = [];
  const line = new LineBasicMaterial({ color, transparent: true, opacity: strong ? 1 : 0.55, depthTest: !strong, toneMapped: false });
  const dash = new LineDashedMaterial({ color, transparent: true, opacity: strong ? 0.9 : 0.5, depthTest: !strong, toneMapped: false, dashSize: size / 9, gapSize: size / 16 });
  const fill = new MeshBasicMaterial({ color, transparent: true, opacity: strong ? 1 : 0.6, depthTest: !strong, toneMapped: false });
  trash.push(line, dash, fill);
  const o = new Vector3(...j.origin);
  const draw = (pts: Vector3[], mat = line) => {
    const g = new BufferGeometry().setFromPoints(pts), l = new Line(g, mat);
    if (mat === dash) l.computeLineDistances();
    trash.push(g);
    group.add(l);
  };
  const tip = (at: Vector3, dir: Vector3) => {
    const g = new ConeGeometry(size * 0.045, size * 0.13, 16), m = new Mesh(g, fill);
    m.position.copy(at);
    m.quaternion.setFromUnitVectors(new Vector3(0, 1, 0), dir);
    trash.push(g);
    group.add(m);
  };
  const dot = new SphereGeometry(size * 0.035, 16, 12);
  trash.push(dot);
  const center = new Mesh(dot, fill);
  center.position.copy(o);
  group.add(center);
  const kinds = j.type === "fixed" ? "" : DOFS[j.type], ax = axes(j as Joint);
  [...kinds].forEach((k, i) => {
    const a = ax[i]!;
    if (k === "t") {
      draw([o.clone().addScaledVector(a, -size), o.clone().addScaledVector(a, size)]);
      tip(o.clone().addScaledVector(a, size), a);
      tip(o.clone().addScaledVector(a, -size), a.clone().negate());
      return;
    }
    draw([o.clone().addScaledVector(a, -size), o.clone().addScaledVector(a, size)], dash);
    const u = new Vector3(...(Math.abs(a.z) < 0.9 ? [0, 0, 1] : [1, 0, 0])).cross(a).normalize(), v = a.clone().cross(u), r = size * 0.36;
    const at = (deg: number) => o.clone().addScaledVector(u, r * Math.cos((deg * Math.PI) / 180)).addScaledVector(v, r * Math.sin((deg * Math.PI) / 180));
    draw(Array.from({ length: 49 }, (_, n) => at(-60 + n * 5.4)));
    tip(at(202), at(207).sub(at(197)).normalize());
  });
  group.traverse((x) => { x.renderOrder = strong ? 6 : 4; });
  return { group, dispose: () => trash.forEach((x) => x.dispose()) };
}

/** Desplazamiento de la base de una junta tal como se ve ahora: el eje acompaña al mecanismo. */
function carry(doc: Doc, scene: SceneApi, parent: string | null | undefined): Matrix4 {
  const part = parent ? doc.parts[parent] : undefined, node = parent ? scene.partObject(parent) : undefined;
  if (!part) return new Matrix4();
  const shown = shownPose(part.id);
  const now = shown ? poseMatrix(shown) : node && useMotion.getState().drag ? new Matrix4().compose(node.position, node.quaternion, new Vector3(1, 1, 1)) : poseMatrix(part.pose!);
  return now.multiply(poseMatrix(part.home!).invert());
}

export function Stage() {
  const doc = useStore((s) => s.document);
  const theme = useStore((s) => s.ui.theme);
  const explode = useStore((s) => (s.session?.explode ?? 0) > 0);
  const { joint, preview, playing, live, creating } = useMotion();

  useEffect(() => { void enter(); return leave; }, []);
  useEffect(() => withScene((scene) => (playing ? scene.onFrame(tick) : undefined)), [playing]);

  // Un cambio en el documento manda sobre lo temporal: se suelta el arrastre y la simulación deja de taparlo.
  const parts = doc?.parts, joints = doc?.joints;
  useEffect(() => { endDrag(); stopLive(); }, [parts, joints]);

  useEffect(() => {
    if (!doc || (explode && !live)) return;
    return withScene((scene) => {
      const muted = themed("--text-muted"), accent = themed("--accent"), free = new Mechanism(doc);
      const drawn: { group: Group; dispose: () => void; parent?: string | null }[] = [];
      if (preview) drawn.push(symbol({ ...preview, axis2: null }, reach(doc, undefined) * 1.4, accent, true));
      if (!creating) for (const j of Object.values(doc.joints)) {
        if (!free.free(j) && j.id !== joint) continue;
        drawn.push({ ...symbol(j, reach(doc, j.child), j.id === joint ? accent : muted, j.id === joint), parent: j.parent });
      }
      const root = new Group();
      root.add(...drawn.map((d) => d.group));
      const place = () => {
        for (const d of drawn) if (d.parent) carry(doc, scene, d.parent).decompose(d.group.position, d.group.quaternion as Quaternion, new Vector3());
        scene.invalidate();
      };
      place();
      const off = scene.addLayer("motion.axes", root);
      const unsubscribe = useMotion.subscribe((s, p) => { if (s.time !== p.time || s.drag !== p.drag || s.live !== p.live) place(); });
      return () => { unsubscribe(); off(); drawn.forEach((d) => d.dispose()); };
    });
  }, [doc, joint, preview as Preview | null, theme, explode, live, creating]);
  return null;
}
