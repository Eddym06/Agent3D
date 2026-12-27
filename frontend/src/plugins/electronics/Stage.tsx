/** Dibuja los componentes y sus cables en el visor, y conecta con lo que esté encendido. */
import { useEffect, useRef, useState } from "react";
import { Box3, Color, Group, Matrix4, Mesh, MeshStandardMaterial, Quaternion, Vector3 } from "three";
import { run } from "../../core/api";
import { type SceneApi, withScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { closeLive, mountHand, useLive } from "../motion/live";
import { LiveReadout } from "../motion/LivePanel";
import { useSettledTheme } from "../motion/theme";
import { boardLook, drawnNodes, dressBoard, freeLook, hasModel, libraryModel } from "./library";
import { BOARD, heatColor, hottest, NO_DATA, Paint, PlatePaint, QUIET, ROOM, tempOf, topFor } from "./heat";
import { build, type Model, rooms, wireColor, wireCurve, wireGeometry } from "./models";
import { type Sight, sight } from "./sense";
import { benchOf, circuitOf, enterBench, saveDraft, TRACK, useBench, useElectronics, useThermal } from "./state";
import { type Spot, Thermal } from "./Thermal";
import type { Catalog, Circuit, SensorState } from "./types";

const ONE = new Vector3(1, 1, 1);

/** Todo lo que se ve del circuito. `place` lo pega a sus piezas; `show` pone el estado de lo encendido. */
function mount(scene: SceneApi, circuit: Circuit, catalog: Catalog, look: Group | null) {
  const root = new Group(), models = new Map<string, Model>(), sights = new Map<string, Sight>(), space = rooms(circuit);
  const drawn = look ? dressBoard(look, circuit, catalog) : null, plate = circuit.board?.piece;
  if (look) root.add(look);
  for (const [id, c] of Object.entries(circuit.components)) {
    const spec = catalog[c.type];
    if (!spec) continue;
    const seen = spec.sensor && sight(spec.sensor);
    if (seen) { sights.set(id, seen); root.add(seen.group); }
    const ready = c.part === plate && drawn?.get(id);
    if (ready) models.set(id, ready);
    else if (c.pose) {
      const wired = new Set(Object.values(circuit.wires).flatMap((w) => [w.from, w.to]).filter((e) => e.startsWith(`${id}.`)).map((e) => e.slice(id.length + 1)));
      const flat = c.part === plate && space.get(id); // En una placa importada manda la huella de KiCad, no el cuerpo con patas largas
      const m = hasModel(c.type) && !(spec.kind === "device" && flat) ? libraryModel(c.type, spec, c, wired, () => { m.update(benchOf()?.components[id] ?? null); arrived(id); scene.invalidate(); }) : build(spec, c, space.get(id));
      models.set(id, m);
      root.add(m.group);
    }
  }
  const frames = new Map<string, Matrix4>();
  /** Marco de un componente en el mundo. Sin modelo propio, su sitio es el de la pieza. */
  const frame = (id: string): Matrix4 | null => {
    const c = circuit.components[id]!, node = c.part ? scene.partObject(c.part) : undefined;
    if (c.part && !node) return null;
    const out = new Matrix4();
    if (node) out.compose(node.position, node.quaternion, ONE);
    if (c.pose) out.multiply(new Matrix4().compose(new Vector3(...c.pose.position!), new Quaternion(...c.pose.quat!), ONE));
    return out;
  };
  const wires = Object.values(circuit.wires).filter((w) => w.kind !== TRACK).map((w, i) => {
    const mesh = new Mesh(undefined, new MeshStandardMaterial({ color: wireColor(w.color), roughness: 0.55 }));
    mesh.castShadow = true;
    mesh.frustumCulled = false;
    root.add(mesh);
    return { w, mesh, lane: i % 4 };
  });
  let plateAt: Matrix4 | null = null;
  const place = (): boolean => {
    const node = look && plate ? scene.partObject(plate) : undefined;
    if (look && node) {
      const now = new Matrix4().compose(node.position, node.quaternion, ONE);
      if (!plateAt?.equals(now)) { plateAt = now; look.matrix.multiplyMatrices(now, look.userData.base as Matrix4); look.matrixWorldNeedsUpdate = true; }
    }
    const moved = new Set<string>();
    for (const id of Object.keys(circuit.components)) {
      const now = frame(id), old = frames.get(id);
      if (!now || (old && now.elements.every((v, i) => Math.abs(v - old.elements[i]!) < 1e-4))) continue;
      frames.set(id, now);
      moved.add(id);
      const m = models.get(id);
      if (m) now.decompose(m.group.position, m.group.quaternion, new Vector3());
    }
    if (!moved.size) return false;
    for (const { w, mesh, lane } of wires) {
      const [a, b] = [w.from, w.to].map((end) => { const [id, ...pin] = end.split("."); return { id: id!, spec: catalog[circuit.components[id!]?.type ?? ""], pin: pin.join(".") }; }) as [{ id: string; spec?: Catalog[string]; pin: string }, { id: string; spec?: Catalog[string]; pin: string }];
      if (!moved.has(a.id) && !moved.has(b.id)) continue;
      const ends = [a, b].map((e) => {
        const f = frames.get(e.id), pin = e.spec?.pins[e.pin];
        return f && pin ? { at: new Vector3(...pin.at).applyMatrix4(f), out: new Vector3(...(pin.out ?? e.spec!.exit)).transformDirection(f) } : null;
      });
      mesh.geometry.dispose();
      mesh.visible = Boolean(ends[0] && ends[1]);
      if (ends[0] && ends[1]) mesh.geometry = wireGeometry(wireCurve(ends[0].at, ends[0].out, ends[1].at, ends[1].out, lane));
    }
    return true;
  };
  // Cámara térmica: cada pieza de su color, la placa del aire y lo que no tiene datos, en gris
  const paint = new Paint(), nodes = look ? drawnNodes(look, circuit) : new Map<string, never>(), tints = new Map<string, (c: Color) => void>(), last = new Map<string, string>();
  let warm = false, scaled = 50, hotPlate: PlatePaint | null = null;
  /** La placa de KiCad con su calor, donde esté la pieza. */
  const heatPlate = (top: number): boolean => {
    const p = warm ? benchOf()?.plate : undefined, node = plate ? scene.partObject(plate) : undefined;
    if (hotPlate && (!p || !node || !hotPlate.fits(p))) { hotPlate.dispose(); hotPlate = null; if (!p || !node) return true; }
    if (!p || !node) return false;
    if (!hotPlate) root.add((hotPlate = new PlatePaint(p, circuit.board?.copper?.thickness_mm ?? 1.6)).mesh);
    hotPlate.mesh.matrix.compose(node.position, node.quaternion, ONE);
    hotPlate.mesh.matrixWorldNeedsUpdate = true;
    return hotPlate.show(p, top);
  };
  /** Un modelo llega después que la cámara: se pinta al llegar. */
  function arrived(id: string) { if (warm) { tints.set(id, paint.cover(models.get(id)!.group)); last.delete(id); heat(true, scaled); } }
  const heat = (on: boolean, top: number) => {
    if (warm && !on) { paint.restore(); tints.clear(); last.clear(); }
    const was = warm;
    warm = on;
    scaled = top;
    const plated = heatPlate(top);
    if (!on) return was;
    if (!tints.size) {
      nodes.forEach((o, id) => tints.set(id, paint.cover(o)));
      models.forEach((m, id) => { if (!nodes.has(id)) tints.set(id, paint.cover(m.group)); });
      wires.forEach(({ mesh }) => paint.cover(mesh)(new Color(QUIET)));
      if (look) paint.cover(look, new Set(nodes.values()))(new Color(BOARD))
    }
    const bench = benchOf(), known = new Set(hottest(bench).map((h) => h.id));
    let changed = plated;
    tints.forEach((tint, id) => {
      const temp = known.has(id) ? tempOf(bench?.components[id]) : null, c = temp === null ? new Color(NO_DATA) : heatColor(temp, top), key = c.getHexString();
      if (last.get(id) !== key) { last.set(id, key); tint(c); changed = true; }
    });
    return changed;
  };
  const spot: Spot = (id) => {
    const o = nodes.get(id) ?? models.get(id)?.group;
    if (!o) return null;
    const b = new Box3().setFromObject(o);
    return b.isEmpty() ? null : b.getCenter(new Vector3()).setZ(b.max.z);
  };
  place();
  const off = scene.addLayer("electronics", root);
  return {
    place, heat, spot,
    /** Lo que se mueve solo mientras algo está encendido. */
    tick: (now: number) => { let busy = false; for (const s of sights.values()) busy = s.tick(now) || busy; return busy; },
    show: () => {
      const bench = benchOf();
      let changed = false;
      for (const [id, m] of models) changed = m.update(bench?.components[id] ?? null) || changed;
      for (const [id, s] of sights) changed = s.update((bench?.components[id] as SensorState | undefined) ?? null, frame(id)) || changed;
      return changed;
    },
    dispose: () => {
      off();
      hotPlate?.dispose();
      paint.restore();
      models.forEach((m) => m.dispose());
      sights.forEach((s) => s.dispose());
      wires.forEach(({ mesh }) => { mesh.geometry.dispose(); mesh.material.dispose(); });
    },
  };
}

export function Stage() {
  const thermal = useThermal(), hot = hottest(useBench())[0]?.temp ?? ROOM, scale = useRef(50), spot = useRef<Spot | null>(null), camera = useRef({ on: false, draw: () => {} });
  scale.current = topFor(hot, scale.current);
  const circuit = useStore(circuitOf), catalog = useElectronics((s) => s.catalog), parts = useStore((s) => s.document?.parts);
  const physics = useLive((s) => s.id), theme = useSettledTheme();
  useEffect(() => { void enterBench(); return () => { void saveDraft(); closeLive(); }; }, []);
  useEffect(() => (physics ? withScene((scene) => mountHand(scene)) : undefined), [physics, theme]);
  // El programa cambia con cada tecla guardada; el dibujo solo depende de componentes y cables.
  const board = circuit.board?.sha256, [look, setLook] = useState<Group | null>(null);
  useEffect(() => {
    if (!board) return;
    let gone = false, mine: Group | null = null;
    void run<{ file: string | null }>("electronics.board_look", { sha256: board }, { quiet: true }).then(async (r) => {
      if (!r?.file || gone) return;
      mine = await boardLook(r.file);
      if (gone) freeLook(mine); else setLook(mine);
    }).catch((e: unknown) => console.warn("No se pudo dibujar la placa de KiCad", e));
    return () => { gone = true; setLook(null); if (mine) freeLook(mine); };
  }, [board]);
  const shape = JSON.stringify([circuit.components, circuit.wires, circuit.board?.copper?.pads.length]);
  useEffect(() => {
    if (!catalog) return;
    return withScene((scene) => {
      const view = mount(scene, circuit, catalog, look);
      const draw = () => { const lit = view.show(); if (view.heat(camera.current.on, scale.current) || lit) scene.invalidate(); };
      spot.current = view.spot;
      camera.current.draw = draw;
      draw();
      scene.invalidate();
      const offs = [useLive.subscribe(draw)];
      if (physics) offs.push(scene.onFrame(() => { view.place(); if (view.tick(performance.now())) scene.invalidate(); }));
      return () => { offs.forEach((f) => f()); spot.current = null; camera.current.draw = () => {}; view.dispose(); scene.invalidate(); };
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shape, catalog, parts, physics, look]);
  useEffect(() => { camera.current.on = thermal; camera.current.draw(); }, [thermal]);
  return <>{physics && <LiveReadout />}{thermal && <Thermal spot={spot} top={scale.current} />}</>;
}
