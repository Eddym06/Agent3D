import { useEffect } from "react";
import { BoxGeometry, EdgesGeometry, Group, LineBasicMaterial, LineSegments, Mesh, MeshBasicMaterial, PlaneGeometry } from "three";
import { run } from "../../core/api";
import { getScene, type SceneApi, withScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Machine } from "./Machine";
import { useSim } from "./sim";
import { included, type Layout, usePrint } from "./state";
import { toolpathMesh } from "./toolpath";

const themed = (name: string) => {
  const c = document.createElement("canvas").getContext("2d")!;
  const probe = document.createElement("i");
  probe.style.color = `var(${name})`;
  document.body.append(probe);
  c.fillStyle = getComputedStyle(probe).color;
  probe.remove();
  c.fillRect(0, 0, 1, 1);
  const [r, g, b] = c.getImageData(0, 0, 1, 1).data;
  return (r! << 16) | (g! << 8) | b!;
};

/** Cama de impresión: base, cuadrícula de 10 mm y el volumen útil. */
function bedLayer(scene: SceneApi, [w, d, h]: number[]): () => void {
  const group = new Group();
  const base = new Mesh(new PlaneGeometry(w, d), new MeshBasicMaterial({ color: themed("--surface-2"), toneMapped: false, polygonOffset: true, polygonOffsetFactor: 2, polygonOffsetUnits: 2 }));
  base.position.z = -0.02;
  const box = new LineSegments(new EdgesGeometry(new BoxGeometry(w, d, h)), new LineBasicMaterial({ color: themed("--border-strong"), toneMapped: false, transparent: true, opacity: 0.6 }));
  box.position.z = h! / 2;
  group.add(base, box);
  const off = scene.addLayer("print.bed", group);
  return () => { off(); for (const o of [base, box]) { o.geometry.dispose(); o.material.dispose(); } };
}

/** Sin interfaz propia: coloca las piezas en la cama mientras el banco está abierto y lo deja todo como estaba al salir. */
export function Plate() {
  const parts = useStore((s) => s.document?.parts);
  const ext = useStore((s) => s.document?.ext?.print);
  const theme = useStore((s) => s.ui.theme);
  const { bed, path, layout, slice } = usePrint();
  const size = slice?.bed ?? bed, machine = useSim((s) => s.motion !== null);

  useEffect(() => {
    let live = true;
    const ids = included();
    if (!ids.length) { usePrint.setState({ layout: null }); return; }
    void run<Layout>("print.layout", { parts: ids, bed }).then((l) => { if (live && l) usePrint.setState({ layout: l }); });
    return () => { live = false; };
  }, [parts, ext, bed]);

  useEffect(() => withScene((scene) => {
    for (const id of scene.partIds()) {
      const pose = path ? undefined : layout?.poses[id];
      scene.setTransientVisibility(id, pose ? null : "hidden");
      if (pose) scene.setTransientPose(id, pose);
    }
  }), [layout, path, parts]);

  // El primer reparto encuadra la cama; los siguientes respetan la cámara del usuario.
  const ready = layout !== null;
  useEffect(() => {
    if (!ready) return;
    const ids = included();
    requestAnimationFrame(() => void getScene()?.fit(ids));
  }, [ready]);

  useEffect(() => machine ? undefined : withScene((scene) => bedLayer(scene, size)), [size, theme, machine]);
  useEffect(() => () => {
    const scene = getScene();
    scene?.clearTransientPoses();
    scene?.clearTransientVisibility();
    usePrint.setState({ layout: null });
    void scene?.fit();
  }, []);

  useEffect(() => {
    if (!path || machine) return;
    return withScene((scene) => {
      const drawn = toolpathMesh(path);
      drawn.mesh.position.set(-size[0] / 2, -size[1] / 2, 0);
      const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
      for (let i = 0; i < path.data.length; i += 8 * Math.max(1, Math.floor(path.segments / 20_000)))
        for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k]!, path.data[i + k]!); hi[k] = Math.max(hi[k]!, path.data[i + k]!); }
      const c = [0, 1, 2].map((k) => (lo[k]! + hi[k]!) / 2 - (k < 2 ? size[k]! / 2 : 0)) as [number, number, number];
      const r = Math.max(Math.hypot(hi[0]! - lo[0]!, hi[1]! - lo[1]!, hi[2]! - lo[2]!), 20) * 1.9;
      void scene.flyTo({ target: c, position: [c[0] + r * 0.45, c[1] - r * 0.65, c[2] + r * 0.6] });
      const apply = () => { const s = usePrint.getState(); drawn.show(s.layer, s.only); scene.invalidate(); };
      apply();
      const off = scene.addLayer("print.path", drawn.mesh);
      const unsubscribe = usePrint.subscribe(apply);
      return () => { unsubscribe(); off(); drawn.dispose(); };
    });
  }, [path, size, machine]);
  return <Machine />;
}
