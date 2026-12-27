/** Lo que el banco Resistencia dibuja: fijaciones y cargas, el mapa de colores sobre la pieza deformada, el máximo y la leyenda. */
import { Pause, Play } from "@phosphor-icons/react";
import { useEffect, useMemo, useRef } from "react";
import {
  BufferAttribute, BufferGeometry, ConeGeometry, CylinderGeometry, DoubleSide, Group, LineSegments, Matrix4, Mesh, MeshBasicMaterial, Quaternion, TorusGeometry, Vector3,
} from "three";
import { num, t } from "../../core/i18n";
import { getScene, type SceneApi, withScene } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { IconButton, Slider } from "../../ui";
import { themed, useSettledTheme } from "../motion/theme";
import { decodeMesh, type PartMesh } from "../viewer/mesh";
import { keepView, useViewer } from "../viewer/state";
import { sig } from "./panels";
import { againstLimit, autoScale, buildGeometry, bucklingOf, drawable, edgeMaterial, type FieldKey, lowOf, OVER, type Result, resultMaterial, SCALE, shared as uniforms, ticks, topOf, topOfAll, withShape } from "./result";
import { activeStudy, enter, faceOf, infoOf, leave, load, look, partsOf, show, type Study, together, useFea, useShared } from "./state";
import "./fea.css";

const HOLD = "--fea-hold", LOAD = "--fea-load";
const hex = ([r, g, b]: [number, number, number]) => (r << 16) | (g << 8) | b;

// --- Símbolos ---------------------------------------------------------------------------------

const meshes = new Map<string, Promise<PartMesh | null>>();
const meshOf = (geometry: string) => {
  let p = meshes.get(geometry);
  if (!p) {
    p = fetch(`/api/geometry/${geometry}/mesh`).then(async (r) => (r.ok ? decodeMesh(await r.arrayBuffer()) : null)).catch(() => null);
    meshes.set(geometry, p);
    if (meshes.size > 6) meshes.delete(meshes.keys().next().value!);
  }
  return p;
};

/** Triángulos de unas caras y puntos bien repartidos por ellas, con su normal hacia fuera. */
function patch(mesh: PartMesh, faces: string[], count: number) {
  const index = mesh.surface.index!.array as Uint32Array, pos = mesh.surface.attributes.position!.array as Float32Array;
  const chosen: number[] = [], centers: Vector3[] = [], normals: Vector3[] = [], a = new Vector3(), b = new Vector3(), c = new Vector3(), middle = new Vector3();
  let area = 0;
  for (const [id, start, n] of mesh.faces) if (faces.includes(id)) for (let i = start; i < start + n; i += 3) {
    chosen.push(index[i]!, index[i + 1]!, index[i + 2]!);
    a.fromArray(pos, index[i]! * 3); b.fromArray(pos, index[i + 1]! * 3); c.fromArray(pos, index[i + 2]! * 3);
    const normal = b.clone().sub(a).cross(c.clone().sub(a)), size = normal.length() / 2;
    // Un triángulo grande aporta varios puntos: si no, una cara de dos triángulos tendría solo dos flechas.
    for (const [u, v] of [[1 / 3, 1 / 3], [0.15, 0.15], [0.7, 0.15], [0.15, 0.7], [0.45, 0.1], [0.1, 0.45], [0.45, 0.45]] as const) {
      centers.push(a.clone().multiplyScalar(1 - u - v).addScaledVector(b, u).addScaledVector(c, v));
      normals.push(normal.clone().normalize());
    }
    middle.addScaledVector(a.clone().add(b).add(c), size / 3);
    area += size;
  }
  if (!centers.length) return null;
  middle.divideScalar(area || 1);
  const spread = Math.max(...centers.map((p) => p.distanceTo(middle)));
  const far = centers.map((p) => p.distanceTo(middle)), picks: number[] = [];
  // El primero, el más centrado; después, siempre el más alejado de los ya elegidos.
  let next = far.indexOf(Math.min(...far));
  const gap = centers.map(() => Infinity);
  while (picks.length < count) {
    picks.push(next);
    centers.forEach((p, i) => { gap[i] = Math.min(gap[i]!, p.distanceTo(centers[next]!)); });
    next = gap.indexOf(Math.max(...gap));
    if (gap[next]! < spread * 0.35) break;
  }
  const surface = new BufferGeometry();
  surface.setAttribute("position", new BufferAttribute(pos, 3));
  surface.setIndex(chosen);
  return { surface, middle, spread, points: picks.map((i) => ({ at: centers[i]!, normal: normals[i]! })) };
}

const UP = new Vector3(0, 1, 0);

/** Fijaciones y cargas en coordenadas de la pieza. */
function symbols(study: Study, mesh: PartMesh, size: number, hold: [number, number, number], push: [number, number, number], focus: string | null, films: boolean) {
  const root = new Group(), trash: { dispose(): void }[] = [];
  const solid = (color: [number, number, number]) => { const m = new MeshBasicMaterial({ color: hex(color), toneMapped: false }); trash.push(m); return m; };
  const film = (color: [number, number, number], strong: boolean) => { const m = new MeshBasicMaterial({ color: hex(color), transparent: true, opacity: strong ? 0.5 : 0.3, depthWrite: false, toneMapped: false, side: DoubleSide, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }); trash.push(m); return m; };
  const holdSolid = solid(hold), pushSolid = solid(push);
  const cone = new ConeGeometry(size * 0.016, size * 0.036, 4), tip = new ConeGeometry(size * 0.013, size * 0.036, 20), rod = new CylinderGeometry(size * 0.0035, size * 0.0035, 1, 10);
  trash.push(cone, tip, rod);
  const paint = (g: BufferGeometry, color: [number, number, number], id: string) => { trash.push(g); if (!films) return; const m = new Mesh(g, film(color, focus === id)); m.renderOrder = 3; root.add(m); };
  const arrow = (from: Vector3, dir: Vector3, length: number, headOnly = false) => {
    const q = new Quaternion().setFromUnitVectors(UP, dir), head = new Mesh(tip, pushSolid);
    head.quaternion.copy(q);
    head.position.copy(from).addScaledVector(dir, length - size * 0.018);
    root.add(head);
    if (headOnly) return;
    const body = new Mesh(rod, pushSolid), l = length - size * 0.034;
    body.quaternion.copy(q);
    body.scale.set(1, l, 1);
    body.position.copy(from).addScaledVector(dir, l / 2);
    root.add(body);
  };
  for (const f of study.fixtures) {
    const p = patch(mesh, f.faces, 9);
    if (!p) continue;
    paint(p.surface, hold, f.id);
    for (const { at, normal } of p.points) {
      const m = new Mesh(cone, holdSolid);
      // La punta toca la cara; en un apoyo hay un hueco: por ahí resbala.
      m.quaternion.setFromUnitVectors(UP, normal.clone().negate());
      m.position.copy(at).addScaledVector(normal, size * (f.kind === "slide" ? 0.027 : 0.018));
      root.add(m);
    }
  }
  for (const l of study.loads) {
    const p = patch(mesh, l.faces, l.kind === "moment" ? 1 : 5);
    if (!p) continue;
    paint(p.surface, push, l.id);
    const long = size * 0.13;
    if (l.kind === "moment" && l.direction) {
      const axis = new Vector3(...l.direction), r = Math.min(Math.max(p.spread * 0.75, size * 0.05), size * 0.16), ring = new TorusGeometry(r, size * 0.0035, 8, 48, Math.PI * 1.5), m = new Mesh(ring, pushSolid);
      trash.push(ring);
      m.quaternion.setFromUnitVectors(new Vector3(0, 0, 1), axis);
      m.position.copy(p.middle).addScaledVector(axis, size * 0.02 * Math.sign(p.points[0]!.normal.dot(axis) || 1));
      root.add(m);
      // El arco acaba a 270°: la punta sigue la tangente.
      const end = new Vector3(0, -r, 0).applyQuaternion(m.quaternion).add(m.position), way = new Vector3(1, 0, 0).applyQuaternion(m.quaternion);
      arrow(end, way, size * 0.034, true);
      continue;
    }
    const n0 = p.points[0]!.normal, bore = l.kind === "clamp" && p.points.some((x) => x.normal.dot(n0) < 0.9);
    if (bore) continue; // El tornillo aprieta en las bocas, no en la pared del agujero: basta con teñirla
    for (const { at, normal } of p.points) {
      const dir = l.kind === "pressure" || l.kind === "clamp" ? normal.clone().multiplyScalar(-Math.sign(l.value) || -1) : new Vector3(...l.direction!);
      // Empujando, la punta llega a la cara; tirando o de lado, la flecha sale de ella.
      const inward = dir.dot(normal) < -0.3;
      arrow(inward ? at.clone().addScaledVector(dir, -long) : at.clone(), dir, long);
    }
  }
  root.traverse((x) => { x.renderOrder ||= 4; });
  return { root, dispose: () => trash.forEach((x) => x.dispose()) };
}

/** Coloca un grupo donde esté la pieza, también si la mueven, la explotan o la arrastran. */
function follow(scene: SceneApi, part: string, group: Group): boolean {
  const node = scene.partObject(part);
  group.visible = !!node?.visible;
  if (!node || group.matrix.equals(node.matrixWorld)) return false;
  group.matrixAutoUpdate = false;
  group.matrix.copy(node.matrixWorld);
  group.updateMatrixWorld(true);
  return true;
}

const every = (fn: () => void) => { let raf = 0; const loop = () => { fn(); raf = requestAnimationFrame(loop); }; loop(); return () => cancelAnimationFrame(raf); };

const diagonal = (doc: Doc, part: string) => { const g = doc.geometries[doc.parts[part]?.geometry ?? ""]; return g ? Math.hypot(...g.bbox_max.map((v, i) => v - g.bbox_min[i]!)) : 1; };

/** Con el mapa de colores puesto quedan solo las flechas y las cuñas: teñir la cara falsearía la escala. */
function useSymbols(study: Study | null, films: boolean) {
  const theme = useSettledTheme(), doc = useStore((s) => s.document), focus = useFea((s) => s.open);
  const shapes = study && doc ? partsOf(study).map((id) => `${id}|${doc.parts[id]?.geometry ?? ""}`).join() : "";
  useEffect(() => {
    if (!study || !doc) return;
    let live = true;
    const offs: (() => void)[] = [];
    for (const part of partsOf(study)) {
      const geometry = doc.parts[part]?.geometry, mine = only(study, part, doc);
      if (!geometry || !(mine.fixtures.length + mine.loads.length)) continue;
      void meshOf(geometry).then((mesh) => {
        if (!mesh || !live) return;
        offs.push(withScene((scene) => {
          const s = symbols(mine, mesh, diagonal(doc, part), themed(HOLD), themed(LOAD), focus, films);
          const remove = scene.addLayer(`fea.symbols.${part}`, s.root);
          const stop = every(() => { if (follow(scene, part, s.root)) scene.invalidate(); });
          return () => { stop(); remove(); s.dispose(); scene.invalidate(); };
        }));
      });
    }
    return () => { live = false; offs.forEach((off) => off()); };
  }, [study, shapes, films, theme, focus]);
}

/** Lo que el estudio pone en una de sus piezas, con las direcciones en los ejes de esa pieza. */
function only(study: Study, part: string, doc: Doc): Study {
  const back = new Quaternion(...(doc.parts[part]?.pose.quat ?? [0, 0, 0, 1])).invert();
  const faces = (refs: string[]) => refs.map((r) => faceOf(study, r)).filter((f) => f.part === part).map((f) => f.face);
  const keep = <T extends { faces: string[] }>(list: T[]) => list.map((x) => ({ ...x, faces: faces(x.faces) })).filter((x) => x.faces.length);
  return { ...study, fixtures: keep(study.fixtures), loads: keep(study.loads).map((l) => ({ ...l, direction: l.world_direction ? new Vector3(...l.world_direction).applyQuaternion(back).toArray() : null })) };
}

// --- Mapa de colores --------------------------------------------------------------------------

function useMap(results: Result[], field: FieldKey, top: number, shown: boolean) {
  const theme = useSettledTheme();
  // Una pieza que se borró o cambió de forma después de calcular no se pinta.
  const alive = useStore((s) => results.filter((r) => s.document?.parts[r.summary.part]?.geometry === r.geometry).map((r) => r.id).join());
  useEffect(() => {
    if (!shown) return;
    const ids = alive.split(","), off = results.filter((r) => ids.includes(r.id)).map((r) => paint(r, field, top));
    return () => off.forEach((x) => x());
  }, [results, field, top, shown, alive, theme]);
}

function paint(result: Result, field: FieldKey, top: number) {
    const part = result.summary.part;
    return withScene((scene) => {
      const built = buildGeometry(result, field), material = resultMaterial(top, lowOf(result, field));
      const dark = edgeMaterial([12, 16, 20], 0.55, false), still = edgeMaterial(themed("--text-muted"), 0.6, true);
      const group = new Group(), moved = new LineSegments(built.edges, dark), rest = new LineSegments(built.edges, still);
      moved.frustumCulled = rest.frustumCulled = false;
      group.add(rest, moved);
      const remove = scene.addLayer(`fea.edges.${part}`, group);
      let on = false;
      const stop = every(() => {
        const node = scene.partObject(part);
        if (node && !on) { scene.setPartOverlay(part, { geometry: built.surface, material }); on = true; }
        if (follow(scene, part, group)) scene.invalidate();
        dark.clippingPlanes = still.clippingPlanes = material.clippingPlanes;
        rest.visible = uniforms.uScale.value !== 0;
      });
      return () => {
        stop(); remove();
        scene.setPartOverlay(part, null);
        built.surface.dispose(); built.edges.dispose(); material.dispose(); dark.dispose(); still.dispose();
      };
    });
}

/** Las demás piezas se quitan de en medio para elegir caras; con el resultado puesto quedan como contexto. */
function useSurroundings(kept: string, how: "hidden" | "ghost" | null) {
  const parts = useStore((s) => s.document?.parts);
  useEffect(() => {
    const keep = kept.split(",");
    if (!how || !parts || !keep.some((id) => parts[id])) return;
    const others = Object.keys(parts).filter((id) => !keep.includes(id));
    return withScene((scene) => {
      others.forEach((id) => scene.setTransientVisibility(id, how));
      return () => others.forEach((id) => scene.setTransientVisibility(id, null));
    });
  }, [kept, how, parts]);
}

const format = (v: number) => (v === 0 ? "0" : sig(v));

/** Marca del máximo: sigue al punto deformado. */
function Peak({ result, field, weakest }: { result: Result; field: FieldKey; weakest?: string }) {
  const el = useRef<HTMLDivElement>(null);
  const { top, over } = topOf(result, field);
  const values = result.values[field]!, index = useMemo(() => {
    let best = -Infinity, at = 0;
    for (let i = 0; i < values.length; i++) { const v = values[i]!; if (v > best && (over === null || v <= top * 1.0005)) { best = v; at = i; } }
    return at;
  }, [values, top, over]);
  const unit = result.fields.find((f) => f.key === field)!.unit;
  useEffect(() => every(() => {
    const scene = getScene(), node = scene?.partObject(result.summary.part), box = el.current;
    if (!box) return;
    let next = "";
    if (scene && node?.visible) {
      const k = uniforms.uScale.value, at = [0, 1, 2].map((c) => result.positions[index * 3 + c]! + result.displacement[index * 3 + c]! * k);
      const s = scene.project(new Vector3(...(at as [number, number, number])).applyMatrix4(new Matrix4().copy(node.matrixWorld)).toArray());
      // A la derecha está el panel: la etiqueta se escribe hacia el otro lado.
      box.toggleAttribute("data-left", s.x > box.parentElement!.clientWidth * 0.55);
      if (s.visible) next = `translate(${s.x.toFixed(1)}px, ${s.y.toFixed(1)}px)`;
    }
    if (box.dataset.at !== next) { box.dataset.at = next; box.style.transform = next; box.style.visibility = next ? "visible" : "hidden"; }
  }), [result, index]);
  return <div className="fea-peak" ref={el} aria-hidden><i /><span>{weakest ? `${t("fea.weakest")}: ${weakest} ·` : t("fea.max")} <b className="mono">{format(top)}</b> {unit}</span></div>;
}

function Legend({ results, field, scale, auto }: { results: Result[]; field: FieldKey; scale: number; auto: number }) {
  const result = results[0]!, many = results.length > 1, one = topOf(result, field), all = topOfAll(results, field), unit = all.unit;
  const shared = useShared(), { top, over } = many ? all : one, low = many ? 0 : lowOf(result, field), marks = ticks(top, 5, low), limit = field === "von_mises" && !many ? result.summary.strength?.yield ?? null : null;
  const chosen = Math.min(shared.shape ?? 1, result.shapes?.length ?? 1);
  const place = (v: number) => `${(100 * (v - low)) / (top - low || 1)}%`;
  return (
    <section className="fea-legend" aria-label={t("fea.legend")}>
      {result.shapes ? (
        <>
          <select name="shape" className="ui-input" aria-label={t("fea.shape")} value={chosen} onChange={(e) => show({ shape: Number(e.target.value) })}>
            {result.shapes.map((x, i) => <option key={x.title} value={i + 1}>{t("fea.shapeOf", { n: i + 1, v: `${sig(x.value)} ${x.unit}` })}</option>)}
          </select>
          <p className="fea-over"><span>{t(bucklingOf(result) ? "fea.bendNote" : "fea.shapeNote")}</span></p>
        </>
      ) : <select name="field" className="ui-input" aria-label={t("fea.field")} value={field} onChange={(e) => show({ field: e.target.value as FieldKey })}>
        {result.fields.filter((f) => results.every((r) => r.values[f.key])).map((f) => <option key={f.key} value={f.key}>{t(f.unit === "%" && many ? "fea.field.limit" : `fea.field.${f.key}`)}</option>)}
      </select>}
      {over !== null && <p className="fea-over"><i style={{ background: OVER }} /><span>{t(many ? "fea.overLimit" : "fea.overScale", { v: `${format(over)} ${unit}` })}</span></p>}
      <div className="fea-bar">
        <i style={{ background: `linear-gradient(to top, ${SCALE.join()})` }} />
        <ol>{marks.map((v, i) => <li key={v} style={{ bottom: place(v) }}><span className="mono">{format(v)}</span>{i === marks.length - 1 && <small> {unit}</small>}</li>)}</ol>
        {limit !== null && limit < top && <span className="fea-limit" data-tip={t("fea.yield")} style={{ bottom: place(limit) }}>{t("fea.yield")}</span>}
      </div>
      <div className="fea-deform">
        <span>{t("fea.deform")}</span>
        <output className="mono">{result.shapes ? "" : scale === 1 ? t("fea.deformReal") : t("fea.deformTimes", { n: num(scale, scale < 10 ? 1 : 0) })}</output>
        <IconButton icon={shared.animate ? Pause : Play} pressed={shared.animate ?? false} label={t(shared.animate ? "fea.pause" : bucklingOf(result) ? "fea.playBend" : result.shapes ? "fea.playShape" : "fea.play")} onClick={() => show({ animate: !shared.animate })} />
        <Slider label={t("fea.deform")} min={0} max={Math.max(auto * 2.5, 2)} step={auto > 20 ? 1 : 0.1} value={Math.min(scale, Math.max(auto * 2.5, 2))} format={() => ""}
          onChange={(drag) => useFea.setState({ drag })} onCommit={(deform) => { show({ deform }); useFea.setState({ drag: null }); }} />
      </div>
    </section>
  );
}

/** Con el mapa puesto, el clic elige pieza: enseña su cálculo si lo tiene. Sin mapa, elige caras para sujetar y cargar. */
function usePartClicks(on: boolean, shown: string | null) {
  const results = useFea((s) => s.results), picked = useStore((s) => { const x = s.session?.selection; return x?.parts.length === 1 && !x.faces.length ? x.parts[0]! : null; });
  const last = useRef(picked);
  useEffect(() => { useViewer.setState({ pick: on ? "part" : "face" }); }, [on]);
  useEffect(() => {
    const again = picked === last.current;
    last.current = picked;
    if (on && !again && picked && picked !== shown && results.some((r) => r.part === picked)) void look({ part: picked });
  }, [on, picked, shown, results]);
}

export function Stage() {
  const { studies, results, result, group, drag, busy, alone } = useFea();
  const shared = useShared(), study = activeStudy(studies, shared), wanted = infoOf(results, shared)?.result;
  const mates = useMemo(() => (shared.all ? together(results, shared).map((r) => r.result).join() : ""), [results, shared]);
  useEffect(() => { enter(); return leave; }, []);
  useEffect(() => { void load(wanted, mates ? mates.split(",") : []); }, [wanted, mates]);
  useEffect(keepView, []);
  // La primera es la que manda: la más débil si se ven todas.
  const seen = useMemo(() => {
    if (!result || result.id !== wanted || !drawable(result)) return [];
    if (!mates || group.length < 2) return [withShape(result, shared.shape ?? 1)];
    return againstLimit(group) ?? group;
  }, [result, group, wanted, mates, shared.shape]);
  const current = seen[0], many = seen.length > 1, on = !!current && shared.visible !== false && !busy;
  const kept = seen.map((r) => r.summary.part).join();
  // Una sola pieza se mira de cerca, no perdida entre las demás.
  useEffect(() => (on ? withScene((s) => void s.fit(kept.split(","))) : undefined), [on, kept]);
  const field: FieldKey = current?.forms ? "shape" : current && shared.field && seen.every((r) => r.values[shared.field!]) ? shared.field : current?.values.temperature ? "temperature" : current?.values.lift ? "lift" : "von_mises";
  const auto = useMemo(() => Math.min(...seen.map(autoScale)), [seen]);
  const scale = current ? drag ?? shared.deform ?? auto : 0;
  const swings = !!current?.forms && !bucklingOf(current);
  const top = current ? (many ? topOfAll(seen, field) : topOf(current, field)).top : 0;
  useMap(seen, field, top, on);
  useSymbols(study, !on);
  useSurroundings(on ? kept : study ? partsOf(study).join() : "", on ? "ghost" : alone ? "hidden" : null);
  usePartClicks(on, many ? null : current?.summary.part ?? null);
  useEffect(() => {
    const scene = getScene();
    if (!on || !shared.animate) { uniforms.uScale.value = on ? scale : 0; scene?.invalidate(); return; }
    let time = 0;
    return withScene((s) => s.onFrame((dt) => { time += dt; const turn = (time * Math.PI * 2) / 2.4;
      // Una vibración va a los dos lados; una carga, de cero a su valor.
      uniforms.uScale.value = scale * (swings ? Math.sin(turn) : 0.5 - 0.5 * Math.cos(turn)); }));
  }, [on, scale, shared.animate, swings]);
  // El panel de resultado aparece y se va con él.
  useEffect(() => { useStore.setState({}); }, [current]);
  if (!on) return null;
  return <><Peak result={current} field={field} weakest={many ? current.summary.part_name : undefined} /><Legend results={seen} field={field} scale={scale} auto={auto} /></>;
}
