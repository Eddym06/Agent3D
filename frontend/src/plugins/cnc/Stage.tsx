/** Sin interfaz: dibuja la fresadora, el bloque y lo que queda de él, y los mueve con el tiempo de la simulación. */
import { useEffect } from "react";
import { Box3, BufferAttribute, BufferGeometry, Color, Group, Mesh, MeshBasicMaterial, Vector3 } from "three";
import { withScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Chips, Kit } from "../making/machines";
import { Remains } from "../making/show";
import { keepView } from "../viewer/state";
import { laserFor, millFor } from "./rig";
import { type Cut, type Report, seek, useCnc } from "./state";

/** Del bloque al mundo, para llevar la cámara a un punto del programa. */
let place = new Vector3();
export const toWorld = (report: Report, at: [number, number, number]) => new Vector3(...at).add(new Vector3(...report.zero_at)).add(place);

/** Rojo donde se quitó de más y ámbar donde sobra, un pelo por encima del corte. */
function difference(k: Kit, cut: Cut): Mesh {
  const pos: number[] = [], paint: number[] = [], index: number[] = [], red = new Color("#d64545"), amber = new Color("#e0a030");
  cut.seek(Infinity);
  for (let i = 0; i < cut.verdict.length; i++) {
    if (!cut.verdict[i]) continue;
    const x = cut.u0 + (i % cut.nu) * cut.c, y = cut.v0 + Math.floor(i / cut.nu) * cut.c, z = cut.now[i]! + 0.04, n = pos.length / 3, c = cut.verdict[i] === 2 ? red : amber;
    pos.push(x, y, z, x + cut.c, y, z, x + cut.c, y + cut.c, z, x, y + cut.c, z);
    for (let j = 0; j < 4; j++) paint.push(c.r, c.g, c.b);
    index.push(n, n + 1, n + 2, n, n + 2, n + 3);
  }
  const g = k.keep(new BufferGeometry());
  g.setAttribute("position", new BufferAttribute(new Float32Array(pos), 3));
  g.setAttribute("color", new BufferAttribute(new Float32Array(paint), 3));
  g.setIndex(index);
  const mesh = new Mesh(g, k.keep(new MeshBasicMaterial({ vertexColors: true, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 })));
  mesh.frustumCulled = false;
  return mesh;
}

export function Stage() {
  const { report, cut } = useCnc();
  useEffect(keepView, []);
  useEffect(() => {
    if (!report || !cut) return;
    const kit = new Kit(), doc = useStore.getState().document, part = doc?.parts[report.part], m = part?.material ? doc!.materials[part.material] : undefined;
    const colour = new Color(part?.color ?? m?.color ?? "#9aa3ab"), metal = m?.metalness ?? 0, isMetal = metal > 0.3;
    const raw = colour.clone().lerp(new Color(isMetal ? "#4a4643" : "#6f6250"), 0.42).multiplyScalar(0.86), fresh = colour.clone().lerp(new Color("#e4e8ea"), isMetal ? 0.3 : 0.12);
    const laser = report.kind === "laser", ready: Promise<Awaited<ReturnType<typeof laserFor>> | Awaited<ReturnType<typeof millFor>>> = laser ? laserFor(kit, report.stock) : millFor(kit, report.stock, report.grip, report.shapes);
    const stop = withScene((scene) => {
      let gone = false, clean = () => {};
      for (const id of scene.partIds()) scene.setTransientVisibility(id, "hidden");
      void ready.then((rig) => {
        if (gone) return;
        const [sx, sy, sz] = report.stock, block = new Group(), left = new Remains<Cut>(kit, cut, raw, fresh, 0.72, metal * 0.45), chips = new Chips(kit, Math.max(sx, sy, sz) * 0.4, `#${fresh.getHexString()}`, isMetal, laser), marks = difference(kit, cut);
        const radius = new Map(report.shapes.map((t) => [t.number, t.diameter / 2]));
        place = new Vector3(-sx / 2, -sy / 2, rig.bed);
        block.position.copy(place);
        block.add(left.mesh, marks);
        rig.root.add(block, chips.mesh);
        const reach = new Box3(new Vector3(-rig.span.x * 0.6, -rig.span.y * 0.6, 0), new Vector3(rig.span.x * 0.6, rig.span.y * 0.6, rig.span.z)), stand = { ground: new Box3(new Vector3(), new Vector3()), reach, moved: true };
        rig.root.userData.stand = stand;
        let spin = 0, dirty = true;
        const off = scene.addLayer("cnc.machine", rig.root);
        const unsubscribe = useCnc.subscribe(() => { dirty = true; });
        const frames = scene.onFrame((dt) => {
          let s = useCnc.getState();
          if (s.playing) {
            const next = Math.min(s.time + Math.min(dt, 0.1) * s.speed, cut.total);
            seek(next, next < cut.total);
            s = useCnc.getState();
          }
          const now = cut.sample(s.time), at = new Vector3(...now.at).add(place), working = s.playing && now.kind === "cut" && (laser || now.at[2] < sz) && now.spin !== 0;
          const flying = chips.update(dt, working ? at : null, radius.get(now.tool) ?? (laser ? 0.5 : 3));
          if (!dirty && !flying) return;
          dirty = false;
          if (s.playing && now.spin) spin += dt * 22 * Math.sign(now.spin);
          left.seek(s.compare ? Infinity : s.time);
          marks.visible = s.compare;
          // Al comparar, la herramienta se aparta para no tapar la pieza.
          rig.move(s.compare ? new Vector3(-sx * 0.2, sy / 2 + 60 * rig.scale, rig.bed + sz + 60 * rig.scale) : at, now.tool, spin, now.kind === "cut" && now.spin !== 0);
          stand.moved = true;
          scene.invalidate();
        });
        const r = Math.max(Math.max(sx, sy, sz) * (laser ? 1.5 : 2.6), (laser ? 330 : 200) * rig.scale), z = rig.bed + sz + 20 * rig.scale;
        void scene.flyTo({ target: [0, 0, z], position: [r * 0.55, -r * 1.05, z + r * 0.55] });
        clean = () => { frames(); unsubscribe(); off(); };
        scene.invalidate();
      });
      return () => { gone = true; clean(); scene.clearTransientVisibility(); };
    });
    return () => { stop(); void ready.finally(() => kit.dispose()); };
  }, [report, cut]);
  return null;
}
