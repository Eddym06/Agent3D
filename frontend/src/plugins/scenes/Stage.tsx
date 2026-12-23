/** Reproduce la escena abierta sobre el visor: decorado, piezas, manos, cámara y rótulos. Siempre dice qué es simulado y qué ilustrado. */
import { Warning } from "@phosphor-icons/react";
import { useEffect, useRef } from "react";
import { Box3, Group, Matrix4, Quaternion, Vector3 } from "three";
import { reducedMotion } from "../../core/motion";
import { getScene, type SceneApi, type Vec3, withScene } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { Hand } from "../hands/hand";
import { handAt, LEAVE, REACH } from "../hands/motion";
import { solve } from "../hands/solve";
import { useMeasure } from "../measure/state";
import { themed, useSettledTheme } from "../motion/theme";
import type { Stand } from "../viewer/stage";
import { shareCamera } from "../viewer/state";
import { Badge } from "./Badge";
import { cameraAt, handPhase, moving, poseAt, type Scene } from "./frames";
import { type Built, buildPlace, buildProp } from "./objects";
import { closeScene, dataOf, openScene, refresh, tick, useScenes } from "./state";
import { t } from "../../core/i18n";
import "./scenes.css";

const ONE = new Vector3(1, 1, 1);
const matrixOf = (p: { position: readonly number[]; quat: readonly number[] }) =>
  new Matrix4().compose(new Vector3(...(p.position as Vec3)), new Quaternion(...(p.quat as [number, number, number, number])), ONE);

/** Cuánto se ve un objeto que aparece o desaparece. Con «reducir movimiento» no hay fundido. */
const FADE = 0.28;
function seen(start: number, end: number, duration: number, time: number): number {
  if (time < start - 1e-6 || time > end + 1e-6) return 0;
  if (reducedMotion()) return 1;
  return Math.min(start > 0 ? (time - start) / FADE : 1, end < duration ? (end - time) / FADE : 1, 1);
}

/** Zona que ocupa todo lo que se mueve, para que la luz lo alumbre. */
function reachOf(s: Scene, doc: Doc): Box3 {
  const box = new Box3(), one = new Box3(), at = new Vector3();
  s.bodies.forEach((id, i) => {
    const g = doc.geometries[doc.parts[id]?.geometry ?? ""], prop = s.props.find((p) => p.id === id);
    if (prop?.shape === "person" || (!g && !prop)) return;
    for (let f = 0; f < s.times; f += 6) {
      const m = matrixOf(poseAt(s, i, f / s.fps) as { position: number[]; quat: number[] });
      if (g) one.set(new Vector3(...g.bbox_min), new Vector3(...g.bbox_max));
      else { const [x, y, z] = prop!.size; one.set(new Vector3(-x / 2, -y / 2, 0), at.set(x / 2, y / 2, z).clone()); }
      box.union(one.applyMatrix4(m));
    }
  });
  return box;
}

function mount(scene: SceneApi, s: Scene, doc: Doc): () => void {
  const dark = themed("--bg").reduce((a, b) => a + b, 0) < 380, root = new Group(), reach = reachOf(s, doc), size = reach.getSize(new Vector3()).length() || 100;
  const place = buildPlace(s.place, dark, size * 0.003), built: Built[] = s.props.map((p) => buildProp(p, dark)), index = new Map(s.bodies.map((id, i) => [id, i]));
  if (place) root.add(place.object);
  for (const b of built) { b.object.matrixAutoUpdate = false; root.add(b.object); }
  const hands = s.hands.map((h) => { const hand = new Hand(); hand.setTheme(dark); root.add(hand.group); return { track: h, hand, solved: solve(h.grasp), body: index.get(`hand:${h.id}`)! }; });
  // Colgado de una pared o en la mano no hay suelo: ni cuadrícula ni sombra de contacto.
  let ground: Box3 | null = s.place.kind === "wall" || s.place.kind === "hand" ? new Box3(new Vector3(), new Vector3()) : null;
  if (s.place.kind !== "wall" && s.place.center && s.place.size) {
    const [x, y, z] = s.place.center, [w, d] = s.place.size;
    ground = s.place.kind === "table" ? new Box3(new Vector3(x - w / 2, y - d / 2, z), new Vector3(x + w / 2, y + d / 2, z)) : new Box3(new Vector3(-1e9, -1e9, z), new Vector3(1e9, 1e9, z));
  }
  const stand: Stand = { ground, reach, moved: true };
  root.userData.stand = stand;
  const live = moving(s), first = { done: false };

  const draw = () => {
    const { time, follow } = useScenes.getState();
    s.bodies.forEach((id, i) => { if (doc.parts[id] && (live.has(i) || !first.done)) scene.setTransientPose(id, poseAt(s, i, time)); });
    first.done = true;
    s.props.forEach((p, i) => {
      const o = built[i]!, k = seen(p.start, p.end, s.duration, time);
      o.fade(k);
      if (k <= 0) return;
      o.object.matrix.copy(matrixOf(poseAt(s, index.get(p.id)!, time) as { position: number[]; quat: number[] }));
      o.object.matrixWorldNeedsUpdate = true;
    });
    for (const h of hands) {
      const phase = handPhase(h.track, time, REACH, LEAVE);
      if (phase === null) { h.hand.hide(); continue; }
      const at = handAt(h.track.grasp, h.solved, { phase, thread: null, strokes: 0, carry: matrixOf(poseAt(s, h.body, time) as { position: number[]; quat: number[] }), heading: h.track.grasp.approach, still: reducedMotion() });
      h.hand.set(at.posture, at.world, at.opacity);
    }
    stand.moved = true;
    if (follow) {
      const { clientWidth: w, clientHeight: tall } = scene.three.canvas, c = cameraAt(s.shots, time, w / Math.max(tall, 1), reducedMotion());
      if (c) void scene.flyTo({ ...c, projection: scene.camera().projection }, 0);
    }
    scene.invalidate();
  };
  // En pausa se cuenta a los demás desde dónde se mira: la IA lo recibe al capturar y las notas guardan la vista buena.
  let timer = 0;
  const tell = () => { clearTimeout(timer); timer = window.setTimeout(() => { const s = useScenes.getState(); if (!s.playing && s.follow) shareCamera(scene.camera()); }, 180); };
  draw();
  tell();
  const off = scene.addLayer("scenes", root);
  const unsubscribe = useScenes.subscribe((a, b) => { if (a.time !== b.time || (a.follow && !b.follow)) draw(); tell(); });
  return () => {
    clearTimeout(timer);
    unsubscribe();
    off();
    place?.dispose();
    built.forEach((b) => b.dispose());
    hands.forEach((h) => h.hand.dispose());
  };
}

/** Girar o acercar la vista a mano suelta la cámara de la escena. */
function release(scene: SceneApi): () => void {
  const canvas = scene.three.canvas, free = () => { if (useScenes.getState().follow) useScenes.setState({ follow: false }); };
  let from: [number, number] | null = null;
  const down = (e: PointerEvent) => { from = [e.clientX, e.clientY]; }, up = () => { from = null; };
  const move = (e: PointerEvent) => { if (from && Math.hypot(e.clientX - from[0], e.clientY - from[1]) > 4) free(); };
  const host = canvas.parentElement!, key = (e: KeyboardEvent) => { if (e.target === host && /^(Arrow|[+\-=_]$)/.test(e.key)) free(); };
  host.addEventListener("keydown", key, true);
  canvas.addEventListener("pointerdown", down);
  canvas.addEventListener("pointermove", move);
  canvas.addEventListener("pointerup", up);
  canvas.addEventListener("wheel", free, { passive: true });
  return () => { host.removeEventListener("keydown", key, true); canvas.removeEventListener("pointerdown", down); canvas.removeEventListener("pointermove", move); canvas.removeEventListener("pointerup", up); canvas.removeEventListener("wheel", free); };
}

function Labels({ scene: s }: { scene: Scene }) {
  const area = useRef<HTMLDivElement>(null);
  const shown = useScenes((x) => s.labels.filter((l) => x.time >= l.start - 1e-6 && x.time <= l.end + 1e-6).map((l) => l.id).join("|"));
  const list = s.labels.filter((l) => shown.split("|").includes(l.id));
  useEffect(() => {
    if (!shown) return;
    let raf = 0;
    const place = () => {
      const view = getScene(), box = area.current, { time } = useScenes.getState();
      raf = requestAnimationFrame(place);
      if (!view || !box) return;
      // La tarjeta de la escena y el cubo de vistas ya ocupan su sitio.
      const from = box.getBoundingClientRect(), taken: [number, number, number, number][] = [...box.parentElement!.querySelectorAll(".scenes-card, .viewer-cube")].map((e) => {
        const r = e.getBoundingClientRect();
        return [r.left - from.left, r.top - from.top, r.right - from.left, r.bottom - from.top];
      });
      for (const el of box.querySelectorAll<HTMLElement>("[data-label]")) {
        const l = s.labels.find((x) => x.id === el.dataset.label), line = el.nextElementSibling as HTMLElement;
        if (!l?.point) continue;
        const body = l.body ? s.bodies.indexOf(l.body) : -1;
        const at = body < 0 ? l.point : new Vector3(...l.point).applyMatrix4(matrixOf(poseAt(s, body, time) as { position: number[]; quat: number[] })).toArray();
        const p = view.project(at as Vec3), w = el.offsetWidth, h = el.offsetHeight, W = box.clientWidth;
        const x = Math.min(Math.max(p.x + 18, 8), W - w - 8);
        let y = Math.max(p.y - 46 - h, 8);
        for (let tries = 0; tries < 6; tries++) {
          const hit = taken.find(([a, b, c, d]) => x < c + 6 && x + w > a - 6 && y < d + 6 && y + h > b - 6);
          if (!hit) break;
          y = hit[1] - h - 7;
          if (y < 8) { y = Math.max(...taken.filter(([a, , c]) => x < c + 6 && x + w > a - 6).map((r) => r[3])) + 7; break; }
        }
        taken.push([x, y, x + w, y + h]);
        const ok = p.visible;
        el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
        el.style.visibility = line.style.visibility = ok ? "visible" : "hidden";
        // La línea va del punto señalado al borde más próximo del rótulo.
        const ex = Math.min(Math.max(p.x, x + 10), x + w - 10), ey = y + h < p.y ? y + h : y;
        const length = Math.hypot(ex - p.x, ey - p.y);
        line.style.width = `${length.toFixed(1)}px`;
        line.style.transform = `translate(${p.x.toFixed(1)}px, ${p.y.toFixed(1)}px) rotate(${Math.atan2(ey - p.y, ex - p.x)}rad)`;
      }
    };
    place();
    return () => cancelAnimationFrame(raf);
  }, [s, shown]);
  return (
    <div className="scenes-labels" ref={area} aria-live="polite">
      {list.map((l) => (l.point ? <span key={l.id} className="scenes-anchor"><p data-label={l.id}>{l.text}</p><i aria-hidden /></span> : null))}
      {list.some((l) => !l.point) && <div className="scenes-caption">{list.filter((l) => !l.point).map((l) => <p key={l.id}>{l.text}</p>)}</div>}
    </div>
  );
}

/** Lo que pone en duda un movimiento simulado se dice también mientras se ve, no solo en el editor. */
function doubt(actions: Scene["actions"]) {
  const why = actions.some((a) => a.source?.status === "missing") ? "gone" : actions.some((a) => a.source?.stale) ? "stale" : actions.some((a) => a.source?.draft) ? "draft" : null;
  return why && <em><Warning size={12} weight="fill" aria-hidden />{t(`scenes.doubt.${why}`)}</em>;
}

/** Rótulo fijo sobre el visor: qué escena es y de dónde sale lo que se mueve en este momento. */
function Card({ scene: s }: { scene: Scene }) {
  const measuring = useMeasure((x) => x.active);
  const now = useScenes((x) => s.actions.filter((a) => x.time >= a.start - 1e-6 && x.time <= a.end + 1e-6).map((a) => a.id).join("|")).split("|");
  if (measuring) return null;
  const active = s.actions.filter((a) => now.includes(a.id)), kinds = [...new Set((active.length ? active : s.actions).map((a) => a.basis))].sort();
  return (
    <section className="scenes-card" aria-label={t("scenes.title")}>
      <h2>{s.title}</h2>
      {kinds.length === 0 && <p className="muted">{t("scenes.static")}</p>}
      {kinds.map((k) => {
        const mine = active.filter((a) => a.basis === k), speed = mine.find((a) => a.source?.speed && Math.abs(a.source.speed - 1) > 0.01)?.source?.speed;
        return <div key={k} className="scenes-now"><Badge basis={k} /><span>{mine.length ? mine.map((a) => a.title).join(" · ") : t(`scenes.${k}Hint`)}{speed ? ` · ${t("scenes.atSpeed", { n: speed })}` : ""}</span>
          {doubt(k === "simulated" ? s.actions.filter((a) => a.basis === k) : [])}</div>;
      })}
    </section>
  );
}

export function Stage() {
  const doc = useStore((s) => s.document), open = useScenes((s) => s.open), playing = useScenes((s) => s.playing), theme = useSettledTheme();
  const saved = doc?.ext?.scenes, parts = doc?.parts, joints = doc?.joints;

  useEffect(() => () => { closeScene(); }, []);
  useEffect(() => { void refresh(); }, [saved, parts, joints]);
  // El servidor es quien calcula: si cambia la escena o el diseño, se vuelve a pedir sin mover el instante.
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    const { open: now, time } = useScenes.getState();
    if (!now) return;
    if (dataOf(now.id)) void openScene(now.id, "keep", time); else closeScene();
  }, [saved, parts, joints]);
  useEffect(() => withScene((scene) => (playing ? scene.onFrame(tick) : undefined)), [playing]);
  useEffect(() => {
    if (!open || !doc) return;
    return withScene((scene) => mount(scene, open, doc));
  }, [open, theme]);
  const on = open !== null;
  useEffect(() => {
    if (!on) return;
    const off = withScene(release), stop = withScene((scene) => () => scene.clearTransientPoses());
    return () => { off(); stop(); };
  }, [on]);
  return open && <><Card scene={open} /><Labels scene={open} /></>;
}
