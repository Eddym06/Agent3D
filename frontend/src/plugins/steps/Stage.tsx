/** Reproduce los pasos sobre la escena, dibuja el recorrido y muestra la tarjeta del paso. */
import { Toolbox, Warning } from "@phosphor-icons/react";
import { useEffect } from "react";
import { BufferGeometry, Group, Line, LineDashedMaterial, Mesh, MeshBasicMaterial, RingGeometry, SphereGeometry, Vector3 } from "three";
import type { Step } from "../../core/contract.gen";
import { num, t } from "../../core/i18n";
import { withScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { keepView } from "../viewer/state";
import { themedHex, useSettledTheme } from "../motion/theme";
import { poseAt } from "./path";
import { type Collision, draw, goTo, leave, refresh, refreshBom, steps, tick, useSteps } from "./state";
import "./steps.css";

/** «(2)» o «(tornillo[1])»: el número de copia no dice nada a quien arma. */
const COPY = /\s*\((?:\d+|\w+\[\d+\])\)$/;

/** Piezas del paso con las iguales agrupadas: «Tornillo M6×44 × 2». */
export function grouped(step: Step, parts: Record<string, { name: string; geometry: string }>): { name: string; n: number; ids: string[] }[] {
  const out = new Map<string, { name: string; n: number; ids: string[] }>();
  for (const id of step.parts) {
    const p = parts[id];
    if (!p) continue;
    const name = p.name.replace(COPY, ""), key = `${p.geometry}|${name}`, old = out.get(key);
    if (old) { old.n++; old.ids.push(id); } else out.set(key, { name: p.name, n: 1, ids: [id] });
  }
  return [...out.values()].map((g) => (g.n > 1 ? { ...g, name: g.name.replace(COPY, "") } : g));
}

export function CollisionList({ items, index }: { items: Collision[]; index: number }) {
  return (
    <ul className="steps-hits">
      {items.map((c) => (
        <li key={c.part + c.other}><button type="button" onClick={() => {
          const step = steps()[index]!, i = step.parts.indexOf(c.part);
          goTo(index, ["screw", "press", "snap"].includes(step.action ?? "") ? (i + unease(c.phase, step)) / step.parts.length : unease(c.phase, step));
        }}>
          <Warning size={16} weight="fill" aria-hidden />
          <span>{t("steps.hits", { a: c.part_name, b: c.other_name })}<small>{t("steps.hitDetail", { mm: num(c.depth_mm, 1), left: num(c.distance_to_go_mm, 0) })}</small></span>
        </button></li>
      ))}
    </ul>
  );
}

/** Fase del reproductor en la que la pieza está donde se midió el choque (deshace el arranque y frenado suaves). */
const unease = (u: number, step: Step) => (step.turns ? u : u < 0.5 ? Math.cbrt(u / 4) : 1 - Math.cbrt((1 - u) * 2) / 2);

function Card() {
  const parts = useStore((s) => s.document?.parts);
  const list = useStore((s) => s.document?.steps) as Step[] | undefined;
  const index = useSteps((s) => s.index);
  const step = list?.[index];
  const status = useSteps((s) => (step ? s.status[step.id] : undefined));
  const cables = useStore((s) => s.document?.cables);
  if (!step || !parts) return null;
  return (
    <section className="steps-card" aria-label={t("steps.card")}>
      <p className="steps-count">{t("steps.of", { i: index + 1, n: list!.length })}</p>
      <h2 aria-live="polite">{step.title}</h2>
      {step.description && <p className="steps-text">{step.description}</p>}
      <ul className="steps-parts">{grouped(step, parts).map((g) => <li key={g.ids[0]}><span>{g.name}</span>{g.n > 1 && <b>× {g.n}</b>}</li>)}
        {(step.parts.length > 0 || step.cables!.length > 1) && step.cables?.map((c) => cables?.[c] && <li key={c}><span>{t("steps.lay", { what: cables[c].name })}</span></li>)}</ul>
      {step.tool && <p className="steps-tool"><Toolbox size={16} aria-hidden />{step.tool}</p>}
      {status?.status === "collides" && <CollisionList items={status.collisions!.slice(0, 3)} index={index} />}
    </section>
  );
}

export function Stage() {
  const doc = useStore((s) => s.document);
  const theme = useSettledTheme();
  const { index, playing, pending, status } = useSteps();
  const list = doc?.steps as Step[] | undefined, step = list?.[index];

  useEffect(() => leave, []);
  // El recorrido mueve la vista de paso en paso. Al salir se vuelve a donde estaba, o el modelo queda medio fuera.
  useEffect(keepView, []);
  // Las mallas llegan después del documento: withScene y el cambio de piezas vuelven a colocarlo todo.
  useEffect(() => withScene(() => { goTo(useSteps.getState().index, useSteps.getState().phase); }), []);
  useEffect(() => { if (list && index >= list.length) useSteps.setState({ index: Math.max(0, list.length - 1), phase: 1, playing: null }); draw(); }, [doc?.parts, doc?.geometries, list, pending, index]);
  useEffect(() => withScene((scene) => (playing ? scene.onFrame(tick) : undefined)), [playing]);
  useEffect(() => { void refresh(); }, [doc?.parts, doc?.steps]);
  useEffect(() => { void refreshBom(); }, [doc?.parts, doc?.geometries, doc?.materials, doc?.steps]);

  const hits = step ? status[step.id]?.collisions : undefined;
  useEffect(() => {
    if (!doc || !step) return;
    return withScene((scene) => {
      const root = new Group(), trash: { dispose(): void }[] = [], accent = themedHex("--accent"), danger = themedHex("--danger");
      const dash = new LineDashedMaterial({ color: accent, transparent: true, opacity: 0.85, depthTest: false, toneMapped: false, dashSize: 4, gapSize: 3 });
      const dot = new MeshBasicMaterial({ color: accent, transparent: true, opacity: 0.9, depthTest: false, toneMapped: false });
      const red = new MeshBasicMaterial({ color: danger, transparent: true, opacity: 0.95, depthTest: false, toneMapped: false });
      trash.push(dash, dot, red);
      for (const id of (step.path?.length ?? 0) > 0 ? step.parts : []) {
        const g = doc.geometries[doc.parts[id]?.geometry ?? ""];
        if (!g) continue;
        const c = new Vector3(...g.center_of_mass), pts = Array.from({ length: 25 }, (_, i) => {
          const { pose } = poseAt(doc, { ...step, turns: 0 }, id, i / 24);
          return c.clone().applyQuaternion(new Mesh().quaternion.fromArray(pose.quat!)).add(new Vector3(...pose.position!));
        });
        const size = Math.max(pts[0]!.distanceTo(pts[24]!), 1);
        dash.dashSize = Math.min(5, size / 16); dash.gapSize = dash.dashSize * 0.7;
        const line = new Line(new BufferGeometry().setFromPoints(pts), dash), end = new Mesh(new SphereGeometry(Math.min(1.6, size / 40), 16, 12), dot);
        line.computeLineDistances();
        end.position.copy(pts[24]!);
        trash.push(line.geometry, end.geometry);
        root.add(line, end);
      }
      const rings: Mesh[] = (hits ?? []).map((h) => {
        const m = new Mesh(new RingGeometry(0.72, 1, 40), red);
        m.position.set(...h.at);
        trash.push(m.geometry);
        root.add(m);
        return m;
      });
      root.traverse((x) => { x.renderOrder = 6; });
      // Los avisos miran a la cámara y conservan su tamaño en pantalla.
      for (const m of rings) m.onBeforeRender = (_r, _s, camera) => {
        m.quaternion.copy(camera.quaternion);
        m.scale.setScalar(camera.position.distanceTo(m.position) * 0.014);
        m.updateMatrixWorld();
      };
      const off = scene.addLayer("steps.path", root);
      return () => { off(); trash.forEach((x) => x.dispose()); };
    });
  }, [doc?.parts, step, hits, theme]);
  return <Card />;
}
