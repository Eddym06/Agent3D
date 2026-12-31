/** Sobre el visor: la línea por la que va la pieza larga elegida, sus puntos para arrastrar y los «+» para añadir otro. */
import { Plus } from "@phosphor-icons/react";
import { type PointerEvent as ReactPointerEvent, useEffect, useRef, useState } from "react";
import { type Object3D, Plane, Ray, Raycaster, Vector2, Vector3 } from "three";
import { designsOf } from "../../core/designs";
import { t } from "../../core/i18n";
import { getScene, type SceneApi, type Vec3 } from "../../core/scene";
import { useStore } from "../../core/store";
import { setHover } from "../viewer/state";
import { fewest, follow, kept, middles, movable, planeOf, type Route, type Spot } from "./route";
import { reroute, settle, subject, useForge } from "./state";

/** Lo que se está arrastrando: los sitios como quedarían y, en un extremo, la cara a la que se engancharía. */
interface Drag { index: number; spots: Spot[]; /** Dónde estaban al empezar. */ from: Vec3[]; places: Vec3[]; plane: Plane; off: Vector3; onto: { part: string; face: string; at?: Vec3 } | null; moved: boolean }

const round = (v: Vector3): Vec3 => [v.x, v.y, v.z].map((x) => Math.round(x * 10) / 10) as Vec3;

function ray(scene: SceneApi, x: number, y: number): Ray {
  const { canvas, camera } = scene.three, r = canvas.getBoundingClientRect(), caster = new Raycaster();
  camera.updateMatrixWorld();
  caster.setFromCamera(new Vector2(((x - r.left) / r.width) * 2 - 1, 1 - ((y - r.top) / r.height) * 2), camera);
  return caster.ray;
}

/** El plano del arrastre: el del recorrido si es plano y se ve de frente; si no, el que mira a la cámara. */
function dragPlane(scene: SceneApi, node: Object3D, route: Route, at: Vector3): Plane {
  const c = scene.camera(), look = new Vector3(...(c.target as Vec3)).sub(new Vector3(...(c.position as Vec3))).normalize(), flat = planeOf(route.points.map((p) => p.at));
  const normal = flat ? new Vector3(...flat).transformDirection(node.matrixWorld) : null;
  return new Plane().setFromNormalAndCoplanarPoint(normal && Math.abs(normal.dot(look)) > 0.35 ? normal : look, at);
}

/** La cara bajo el puntero, si es de otra pieza del mismo conjunto: solo a esas se puede enganchar. */
function faceUnder(scene: SceneApi, part: string, x: number, y: number): Drag["onto"] {
  const hit = scene.pick(x, y, part), all = designsOf(useStore.getState().document?.ext), set = all[part]?.set;
  if (!hit?.face || !set || all[hit.part]?.set !== set) return null;
  // El punto solo cuenta si la cara está partida en trozos; si no, se va a su centro.
  const node = scene.partObject(hit.part);
  node?.updateWorldMatrix(true, false);
  return { part: hit.part, face: hit.face, ...(node ? { at: round(node.worldToLocal(new Vector3(...hit.point))) } : {}) };
}

export function Handles() {
  const part = useStore(subject), chosen = useStore((s) => (part ? !!s.session?.selection.parts.includes(part) || !!s.session?.selection.faces.some((f) => f.part === part) : false));
  const { design, bending, live, step } = useForge();
  const mine = design && design.part === part && chosen ? design : null, saved = mine?.routes.find((r) => r.step === step) ?? mine?.routes[0];
  if (!part || !mine || !saved) return null;
  return <Track key={`${part} ${saved.step}`} part={part} saved={saved} tried={(bending && live?.routes?.find((r) => r.step === saved.step)) || null} />;
}

function Track({ part, saved, tried }: { part: string; saved: Route; /** Lo último que contestó el servidor de lo que se está probando. */ tried: Route | null }) {
  const now = tried ?? saved, { point, saving, bending, error } = useForge(), parts = useStore((s) => s.document?.parts);
  const [drag, setDrag] = useState<Drag | null>(null), [refused, setRefused] = useState<number | null>(null), dragging = useRef<Drag | null>(null), free = movable(saved);
  const area = useRef<HTMLDivElement>(null), paths = useRef<SVGGElement>(null), dots = useRef(new Map<string, HTMLElement>());
  const put = (d: Drag | null) => { dragging.current = d; setDrag(d); };

  // Al soltar se deja lo arrastrado a la vista hasta que el servidor contesta.
  useEffect(() => { if (!bending && !dragging.current?.moved) setDrag(null); }, [bending]);
  useEffect(() => { if (!error && !dragging.current) setRefused(null); }, [error]);
  const answer = drag && tried?.points.length === drag.places.length ? tried : null, caught = drag?.onto && !error ? answer?.points[drag.index] : undefined;
  // Enganchado, el punto va a donde queda de verdad en esa cara, no a donde está el puntero.
  const places = !drag ? now.points.map((p) => p.at) : caught && caught.kind !== "point" && caught.part === drag.onto!.part ? drag.places.map((p, i) => (i === drag.index ? caught.at : p)) : drag.places;
  const line = drag ? follow(answer ?? saved, answer ? answer.points.map((p) => p.at) : drag.from, places) : now.line, plus = free && !saving ? middles(drag ? saved : now) : [];  // Al arrastrar se esconden, pero siguen: quizá se arrastra desde uno

  const latest = useRef({ places, line, plus });
  latest.current = { places, line, plus };
  useEffect(() => {
    let raf = 0;
    const v = new Vector3(), to = (scene: SceneApi, node: Object3D, p: Vec3) => scene.project(node.localToWorld(v.set(...p)).toArray() as Vec3);
    const loop = () => {
      raf = requestAnimationFrame(loop);
      const scene = getScene(), node = scene?.partObject(part), { places, line, plus } = latest.current;
      if (area.current) area.current.style.visibility = node?.visible ? "visible" : "hidden";
      if (!scene || !node?.visible) return;
      node.updateWorldMatrix(true, false);
      const d = line.map((p, i) => { const q = to(scene, node, p); return `${i ? "L" : "M"}${q.x.toFixed(1)} ${q.y.toFixed(1)}`; }).join("");
      for (const path of paths.current?.children ?? []) if (path.getAttribute("d") !== d) path.setAttribute("d", d);
      for (const [name, list] of [["p", places], ["m", plus]] as const) list.forEach((p, i) => {
        const el = dots.current.get(`${name}${i}`), q = el && to(scene, node, p);
        if (el && q) { const next = `translate(${q.x.toFixed(1)}px, ${q.y.toFixed(1)}px)`; if (el.style.transform !== next) el.style.transform = next; }
      });
    };
    loop();
    return () => cancelAnimationFrame(raf);
  }, [part]);
  const ref = (key: string) => (el: HTMLElement | null) => { if (el) dots.current.set(key, el); else dots.current.delete(key); };

  const start = (e: ReactPointerEvent<HTMLElement>, index: number, fresh?: Vec3) => {
    const scene = getScene(), node = scene?.partObject(part);
    if (e.button || !scene || !node || !free || saving) return;
    e.preventDefault();
    e.currentTarget.focus();
    e.currentTarget.setPointerCapture(e.pointerId);
    const spots = kept(saved), at = saved.points.map((p) => p.at);
    if (fresh) { spots.splice(index, 0, { at: round(new Vector3(...fresh)) }); at.splice(index, 0, fresh); }
    node.updateWorldMatrix(true, false);
    const world = node.localToWorld(new Vector3(...at[index]!)), plane = dragPlane(scene, node, saved, world), hit = ray(scene, e.clientX, e.clientY).intersectPlane(plane, new Vector3());
    useForge.setState({ point: index });
    setRefused(null);
    put({ index, spots, from: at, places: at, plane, off: hit ? world.sub(hit) : new Vector3(), onto: null, moved: false });
    if (fresh) ask(dragging.current!);
  };
  const ask = (d: Drag) => reroute({ step: saved.step, points: d.spots });
  const move = (e: ReactPointerEvent) => {
    const d = dragging.current, scene = getScene(), node = scene?.partObject(part);
    if (!d || !scene || !node || !e.currentTarget.hasPointerCapture(e.pointerId)) return;
    const hit = ray(scene, e.clientX, e.clientY).intersectPlane(d.plane, new Vector3());
    if (!hit) return;
    const at = round(node.worldToLocal(hit.add(d.off)));
    if (!d.moved && at.every((v, i) => Math.abs(v - d.places[d.index]![i]!) < 0.15)) return;
    const end = !saved.closed && (d.index === 0 || d.index === d.spots.length - 1), onto = end ? faceUnder(scene, part, e.clientX, e.clientY) : null, before = d.spots[d.index]!;
    setHover(onto);
    const next = { ...d, moved: true, onto, places: d.places.map((p, i) => (i === d.index ? at : p)), spots: d.spots.map((s, i) => (i !== d.index ? s : onto ?? { ...(before.keep !== undefined && saved.points[before.keep]!.kind === "point" ? { keep: before.keep } : {}), at })) };
    put(next);
    ask(next);
  };
  const stop = (e: ReactPointerEvent) => {
    const d = dragging.current;
    if (!d) return;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId);
    setHover(null);
    dragging.current = null;
    if (!useForge.getState().bending) setDrag(null);
    else setRefused(d.index);
    void settle(d.onto !== null);
  };
  const remove = (i: number) => {
    if (!free || saving || saved.points.length <= fewest(saved)) return;
    useForge.setState({ point: null });
    reroute({ step: saved.step, points: kept(saved).filter((_, k) => k !== i) });
    void settle();
  };

  const name = (id: string | undefined) => (id && parts?.[id]?.name) || "";
  return (
    <div ref={area} className="forge-area" data-busy={saving || undefined} data-drag={!!drag || undefined}>
      <svg aria-hidden><g ref={paths} fill="none" strokeLinecap="round" strokeLinejoin="round"><path className="forge-line-edge" /><path className="forge-line" /></g></svg>
      {plus.map((p, i) => <button key={`m${i}`} ref={ref(`m${i}`)} type="button" className="forge-plus" aria-label={t("forge.addPoint", { i: i + 1 })} data-tip={t("forge.addPoint", { i: i + 1 })}
        onPointerDown={(e) => start(e, i + 1, p)} onPointerMove={move} onPointerUp={stop} onPointerCancel={stop}
        onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); reroute({ step: saved.step, points: [...kept(saved).slice(0, i + 1), { at: round(new Vector3(...p)) }, ...kept(saved).slice(i + 1)] }); useForge.setState({ point: i + 1 }); void settle(); } }}><Plus size={10} weight="bold" aria-hidden /></button>)}
      {places.map((_, i) => {
        const site = drag ? (drag.spots[i]?.keep !== undefined ? saved.points[drag.spots[i]!.keep!] : undefined) : now.points[i], tied = drag?.index === i ? drag.onto : null, on = tied ? name(tied.part) : site && site.kind !== "point" && drag?.spots[i]?.at === undefined ? [name(site.part) || site.piece, site.where].filter(Boolean).join(" · ") : null, bad = error && i === (drag?.index ?? refused) ? error.message.replace(/^Línea \d+: /, "") : null;
        return <button key={`p${i}`} ref={ref(`p${i}`)} type="button" className="forge-point" data-tied={(on !== null && !(tied && bad)) || undefined} data-bad={bad !== null || undefined} aria-pressed={point === i} disabled={!free}
          aria-label={on ? t(tied ? "forge.tieTo" : "forge.tiedTo", { name: on }) : t("forge.point", { i: i + 1, n: places.length })} onPointerDown={(e) => start(e, i)} onPointerMove={move} onPointerUp={stop} onPointerCancel={stop}
          onClick={() => useForge.setState({ point: i })} onKeyDown={(e) => { if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); e.stopPropagation(); remove(i); } else if (e.key === "Escape" && point === i) { e.stopPropagation(); useForge.setState({ point: null }); } }}>
          <span aria-hidden />{(bad || on) && <em aria-hidden>{bad ?? t(tied ? "forge.tieTo" : "forge.tiedTo", { name: on! })}</em>}
        </button>;
      })}
    </div>
  );
}
