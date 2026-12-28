/** Sin interfaz: dibuja la fresadora, el bloque y lo que queda de él, y los mueve con el tiempo de la simulación. */
import { useEffect } from "react";
import { Box3, BufferAttribute, BufferGeometry, Color, Group, Mesh, MeshBasicMaterial, Vector3 } from "three";
import { withScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Kit } from "../making/machines";
import { Remains } from "../making/show";
import { keepView } from "../viewer/state";
import { type CncRig, laserFor, millFor, toolModel } from "./rig";
import { type Cut, type Report, seek, useCnc } from "./state";
import { Coolant, Swarf } from "./swarf";
import { verticalFor } from "./vertical";

/** Del bloque al mundo, para llevar la cámara a un punto del programa. */
let place = new Vector3();
export const toWorld = (report: Report, at: [number, number, number]) => {
  const p = new Vector3(...at).add(new Vector3(...report.zero_at)).add(place);
  return report.machine.model === "vertical" ? p.setX(0).setY(0) : p; // Ahí la mesa ya ha llevado ese punto bajo el husillo
};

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
  const report = useCnc((s) => s.report), cut = useCnc((s) => s.cut);
  useEffect(keepView, []);
  useEffect(() => {
    if (!report || !cut) return;
    const kit = new Kit(), doc = useStore.getState().document, part = doc?.parts[report.part], m = part?.material ? doc!.materials[part.material] : undefined;
    const colour = new Color(part?.color ?? m?.color ?? "#9aa3ab"), metal = m?.metalness ?? 0, isMetal = metal > 0.3;
    const engrave = !!report.engrave;
    const raw = engrave ? colour.clone() : colour.clone().lerp(new Color(isMetal ? "#4a4643" : "#6f6250"), 0.42).multiplyScalar(0.86), fresh = engrave ? new Color("#1f2226") : colour.clone().lerp(new Color("#e4e8ea"), isMetal ? 0.3 : 0.12);
    const laser = report.kind === "laser", vertical = report.machine.model === "vertical";
    const ready: Promise<CncRig> = laser ? laserFor(kit, report.stock) : vertical ? verticalFor(kit, report.stock, report.grip, report.shapes, cut.changes, toolModel) : millFor(kit, report.stock, report.grip, report.shapes);
    const stop = withScene((scene) => {
      let gone = false, clean = () => {};
      for (const id of scene.partIds()) scene.setTransientVisibility(id, "hidden");
      void ready.then((rig) => {
        if (gone) return;
        const [sx, sy, sz] = report.stock, block = new Group(), left = new Remains<Cut>(kit, cut, raw, fresh, isMetal ? 0.64 : 0.74, isMetal ? Math.max(metal * 0.85, 0.72) : metal * 0.35), marks = difference(kit, cut);
        const radius = new Map(report.shapes.map((t) => [t.number, t.diameter / 2]));
        place = new Vector3(-sx / 2, -sy / 2, rig.bed);
        block.position.copy(place);
        // Dónde se queda una viruta: sobre lo que queda del bloque, en la mordaza, en la mesa o abajo.
        const f = rig.scale, bench = report.grip > 0 ? -75 * f : 0, floor = (x: number, y: number) => {
          const i = Math.floor((x - cut.u0) / cut.c), j = Math.floor((y - cut.v0) / cut.c), dx = Math.abs(x - sx / 2), dy = Math.abs(y - sy / 2);
          if (i >= 0 && j >= 0 && i < cut.nu && j < cut.nv) return cut.now[j * cut.nu + i]!;
          return report.grip > 0 && dx < 95 * f && dy < 165 * f ? 0 : dx < (vertical ? 450 : 200) * f && dy < 170 * f ? bench : bench - 320 * f;
        };
        const swarf = laser ? null : new Swarf(kit, `#${fresh.clone().lerp(new Color("#ffffff"), 0.15).getHexString()}`, isMetal, floor), coolant = rig.nozzles ? new Coolant(kit, rig.nozzles.length, f) : null;
        block.add(left.mesh, marks);
        if (swarf) block.add(swarf.mesh);
        if (coolant) rig.root.add(coolant.root);
        rig.root.add(block);
        const reach = new Box3(new Vector3(-rig.span.x * 0.6, -rig.span.y * 0.6, 0), new Vector3(rig.span.x * 0.6, rig.span.y * 0.6, rig.span.z)), stand = { ground: new Box3(new Vector3(), new Vector3()), reach, moved: true };
        rig.root.userData.stand = stand;
        let spin = 0, dirty = true, last = 0, gone3 = cut.removed, shadowClock = 0, back: ReturnType<typeof scene.camera> | null = null;
        const feed = new Vector3(), before = new Vector3();
        const off = scene.addLayer("cnc.machine", rig.root);
        // Solo hay bucle mientras algo se mueve: en pausa no se dibuja, y la gráfica descansa.
        let loop: (() => void) | null = null;
        const rest = () => { loop?.(); loop = null; }, wake = () => { dirty = true; loop ??= scene.onFrame(step); };
        const step = (dt: number) => {
          let s = useCnc.getState();
          const swapping = cut.changing(s.time);
          if (s.playing) {
            // El cambio de herramienta se enseña casi a su velocidad: a 10× no se vería.
            const next = Math.min(s.time + Math.min(dt, 0.1) * (swapping.swap ? Math.min(s.speed, 1.5) : s.speed), cut.total);
            seek(next, next < cut.total);
            s = useCnc.getState();
          }
          const now = cut.sample(s.time), at = new Vector3(...now.at).add(place), { swap } = cut.changing(s.time), tip = new Vector3(...now.at), r = radius.get(now.tool) ?? 3;
          if (dirty) left.seek(s.compare ? Infinity : s.time);
          // Lo que se ha quitado desde el fotograma anterior, y hacia dónde iba.
          if (s.time < last || s.compare) swarf?.clear();
          const cutNow = s.playing && s.time > last ? Math.max(cut.removed - gone3, 0) / Math.max(s.speed, 1) : 0;
          if (tip.distanceToSquared(before) > 1e-8) feed.copy(tip).sub(before);
          before.copy(tip); last = s.time; gone3 = cut.removed;
          const flying = swarf?.update(dt, s.playing && now.kind === "cut" && now.spin !== 0 ? tip : null, r, cutNow, feed, Math.sign(now.spin)) ?? false;
          // Al comparar, la herramienta se aparta para no tapar la pieza.
          const away = vertical ? new Vector3(0, 0, rig.bed + sz + 260 * rig.scale) : new Vector3(-sx * 0.2, sy / 2 + 60 * rig.scale, rig.bed + sz + 60 * rig.scale);
          if (s.playing && now.spin) spin += dt * 22 * Math.sign(now.spin);
          const pouring = coolant && (s.playing || !now.coolant || s.compare) ? coolant.update(dt, s.compare ? 0 : now.coolant, rig.nozzles!, new Vector3(0, 0, at.z), r) : false;
          const wetU = left.material.userData.wet as { value: number } | undefined;
          if (wetU) wetU.value = s.playing ? Math.min(Math.max(wetU.value + (now.coolant && !s.compare ? dt : -dt * 0.5) * 2.5, 0), 1) : now.coolant && !s.compare ? 1 : 0; // En pausa no hay bucle que lo termine
          if (s.playing && s.follow && swap && !back && rig.changing) { back = scene.camera(); void scene.flyTo(rig.changing, 700); }
          else if (back && !swap) { void scene.flyTo({ target: back.target, position: back.position }, 700); back = null; }
          if (!dirty && !flying && !pouring) { if (!s.playing) rest(); return; }
          dirty = false;
          marks.visible = s.compare;
          rig.open?.(s.inside);
          rig.move(s.compare ? away : at, now.tool, spin, now.kind === "cut" && now.spin !== 0, swap);
          block.position.copy(place);
          if (rig.offset) block.position.add(rig.offset);
          // Las sombras siguen a lo que se mueve: a menos de unas 50 por segundo se ven ir a saltos.
          shadowClock += dt;
          if (!s.playing || shadowClock >= 0.016) { stand.moved = true; shadowClock = 0; }
          scene.invalidate();
        };
        const unsubscribe = useCnc.subscribe(wake);
        wake();
        const r = Math.max(Math.max(sx, sy, sz) * (laser ? 1.5 : 2.6), (laser ? 330 : vertical ? 420 : 200) * rig.scale), z = rig.bed + sz + 20 * rig.scale;
        void scene.flyTo({ target: [0, 0, z], position: [r * 0.55, -r * 1.05, z + r * 0.55] });
        clean = () => { unsubscribe(); rest(); off(); };
        scene.invalidate();
      });
      return () => { gone = true; clean(); scene.clearTransientVisibility(); };
    });
    return () => { stop(); void ready.finally(() => kit.dispose()); };
  }, [report, cut]);
  return null;
}
