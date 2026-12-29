/** Interfaz de la demo en vivo: botones unidos a lo que accionan, cifras y salida. Lo demás de la aplicación se aparta mientras dura. */
import { ArrowClockwise, HandGrabbing, Info, Pause, Play, X } from "@phosphor-icons/react";
import { type RefObject, useEffect, useId, useRef, useState } from "react";
import { Box3, Vector3 } from "three";
import { run } from "../../../core/api";
import type { Camera } from "../../../core/contract.gen";
import { num, t } from "../../../core/i18n";
import { getScene, type SceneApi, withScene } from "../../../core/scene";
import { useStore } from "../../../core/store";
import { Button, IconButton } from "../../../ui";
import { Loading } from "../../../ui/brand";
import { useLive } from "../../motion/live";
import { useSettledTheme } from "../../motion/theme";
import { Badge } from "../Badge";
import type { Show } from "./show";
import { ChangeButton } from "../../notes/panels";
import { demoItem, enterDemo, exitDemo, leaveDemo, openDemo, press, resetDemo, togglePlay, useDemo } from "./state";
import type { DemoData } from "./types";
import type { PlaceKit } from "../places/types";
import { getLocale } from "../locale";
import { Catalog } from "./Catalog";
import "./demo.css";

/** Coloca cada botón encima de su pieza sin que se pisen, y su línea. Se escribe en el DOM, sin pasar por React. */
function follow(scene: SceneApi, area: HTMLElement, show: Show): () => void {
  const kept = new Map<string, [number, number]>();
  return scene.onFrame((dt) => {
    const W = area.clientWidth, H = area.clientHeight, items = [...area.querySelectorAll<HTMLElement>("[data-anchor]")].map((el) => {
      const at = show.anchor(el.dataset.anchor!), p = at && scene.project(at);
      return { el, p, w: el.offsetWidth, h: el.offsetHeight, x: 0, y: 0 };
    }).filter((i) => { const ok = i.p?.visible ?? false; i.el.parentElement!.toggleAttribute("data-lost", !ok); return ok; }).sort((a, b) => a.p!.x - b.p!.x);
    if (!items.length) return;
    // En fila por encima de todo lo señalado: así las líneas no se cruzan.
    const top = Math.max(Math.min(...items.map((i) => i.p!.y)) - 96, 20), gap = 14;
    items.forEach((i, n) => { i.x = i.p!.x + (n - (items.length - 1) / 2) * 26 - i.w / 2; i.y = Math.min(top + (n % 2) * 6, H - 130); });
    for (let n = 1; n < items.length; n++) items[n]!.x = Math.max(items[n]!.x, items[n - 1]!.x + items[n - 1]!.w + gap);
    const over = Math.max(items.at(-1)!.x + items.at(-1)!.w - (W - 16), 0);
    items.at(-1)!.x -= over;
    for (let n = items.length - 2; n >= 0; n--) items[n]!.x = Math.min(items[n]!.x, items[n + 1]!.x - items[n]!.w - gap);
    for (const i of items) {
      const id = i.el.dataset.anchor! + i.el.dataset.id, old = kept.get(id), k = old ? 1 - Math.exp(-dt * 9) : 1, x = old ? old[0] + (i.x - old[0]) * k : i.x, y = old ? old[1] + (i.y - old[1]) * k : i.y;
      kept.set(id, [x, y]);
      i.el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
      const line = i.el.nextElementSibling as HTMLElement, fx = Math.min(Math.max(i.p!.x, x + 14), x + i.w - 14), fy = y + i.h, dx = i.p!.x - fx, dy = i.p!.y - fy;
      line.style.width = `${Math.hypot(dx, dy).toFixed(1)}px`;
      line.style.transform = `translate(${fx.toFixed(1)}px, ${fy.toFixed(1)}px) rotate(${Math.atan2(dy, dx).toFixed(4)}rad)`;
    }
  });
}

function Buttons({ data, area }: { data: DemoData; area: RefObject<HTMLDivElement | null> }) {
  const on = useLive((s) => s.state?.on), pressing = useDemo((s) => s.pressing);
  return (
    <div className="demo-buttons" ref={area}>
      {data.buttons.map((b, i) => {
        const active = on?.includes(b.id) ?? false;
        return <span key={b.id} className="demo-anchor">
          <button type="button" data-anchor={b.on} data-id={b.id} data-on={active || undefined} aria-pressed={b.back.length ? active : undefined} aria-busy={pressing === b.id} aria-keyshortcuts={String(i + 1)}
            disabled={pressing !== null && pressing !== b.id} onClick={() => void press(b.id)}>{active && b.text_back ? b.text_back : b.text}</button><i aria-hidden />
        </span>;
      })}
    </div>
  );
}

/** Lo que tira de algo es una prueba, no el trabajo del diseño: si solo hay de eso, no hay nada que reproducir. */
export const playable = (d: DemoData) => d.buttons.some((b) => ![...b.steps, ...b.back].some((s) => s.do === "pull"));

function PlayButton() {
  const playing = useLive((s) => s.state?.playing ?? false), pressing = useDemo((s) => s.pressing !== null);
  return <Button variant="primary" icon={playing ? Pause : Play} disabled={pressing} onClick={() => void togglePlay()} aria-keyshortcuts="Space">{t(playing ? "demo.pause" : "demo.play")}</Button>;
}

function Readouts({ data }: { data: DemoData }) {
  const meters = useLive((s) => s.state?.meters);
  return <dl className="demo-readouts">{data.readouts.map((r) => {
    const v = meters?.[r.id], n = v === undefined ? "–" : num(Object.is(+v.toFixed(r.digits), -0) ? 0 : v, r.digits);
    return <div key={r.id}><dt>{r.text}</dt><dd>{n}{r.unit && <small>{r.unit}</small>}</dd></div>;
  })}</dl>;
}

function About({ data }: { data: DemoData }) {
  const id = useId(), box = useRef<HTMLDivElement>(null), anchor = useRef<HTMLSpanElement>(null);
  return <>
    <span ref={anchor} style={{ display: "contents" }}><IconButton icon={Info} label={t("demo.about")} aria-haspopup="dialog" {...{ popoverTarget: id }} /></span>
    <div id={id} ref={box} popover="auto" className="ui-menu demo-about" role="dialog" aria-label={t("demo.about")} onBeforeToggle={(e) => {
      if (e.newState !== "open") return;
      const b = anchor.current!.firstElementChild!.getBoundingClientRect(), el = box.current!;
      el.style.left = `${Math.max(8, Math.min(innerWidth - 336, b.left + b.width / 2 - 160))}px`;
      el.style.bottom = `${innerHeight - b.top + 14}px`;
    }}>
      <h3>{t("demo.about")}</h3>
      <p><Badge basis="simulated" /> {t("demo.simulated")}</p>
      <p><Badge basis="illustrated" /> {t("demo.illustrated")}</p>
      {data.assumptions.length > 0 && <><h3>{t("scenes.assumptions")}</h3><ul>{data.assumptions.map((a) => <li key={a}>{a}</li>)}</ul></>}
    </div>
  </>;
}

/** Dónde está la demo. La lista la da el servidor: un lugar propio aparece solo. */
function PlacePicker({ place, busy }: { place: string; busy: boolean }) {
  const [all, setAll] = useState<{ id: string; name: Record<string, string> }[]>([]), language = getLocale();
  useEffect(() => { void run<{ places: typeof all }>("scenes.places", {}, { quiet: true }).then((r) => { if (r) setAll(r.places); }); }, [place]);
  return <select className="demo-place" aria-label={t("demo.place")} disabled={busy} value={place} onChange={(e) => void openDemo(false, e.target.value)}>
    {(all.length ? all : [{ id: place, name: {} as Record<string, string> }]).map((p) => <option key={p.id} value={p.id}>{p.name[language] ?? Object.values(p.name)[0] ?? p.id}</option>)}
  </select>;
}

/** La barra se parte en filas cuando falta ancho: lo que flota encima necesita saber cuánto ocupa. */
function tellHeight(bar: HTMLElement | null) {
  if (!bar) return;
  const root = document.documentElement, watch = new ResizeObserver(() => root.style.setProperty("--demo-bar", `${bar.offsetHeight}px`));
  watch.observe(bar);
  return () => { watch.disconnect(); root.style.removeProperty("--demo-bar"); };
}

export function Demo() {
  const doc = useStore((s) => s.document), { id, busy, failed, dragged, holding } = useDemo(), live = useLive((s) => s.id), scene = useLive((s) => s.scene), broken = useLive((s) => s.state?.broken), theme = useSettledTheme();
  // `doc` cambia con cada edición: la demo solo se vuelve a montar si cambian sus datos o la física empieza de nuevo.
  const focus = useRef<Camera | null>(null), [wide, setWide] = useState(false), [kit, setKit] = useState<PlaceKit | null>(null), wideView = kit?.sheet.view.wide;
  const data = doc && id ? demoItem(id)?.data ?? null : null, [ready, setReady] = useState(false), area = useRef<HTMLDivElement>(null), before = useRef<Camera | null>(null), empty = Object.keys(doc?.parts ?? {}).length === 0;

  useEffect(() => {
    document.documentElement.dataset.demo = "";
    const off = withScene((s) => { before.current = s.camera(); });
    void enterDemo();
    return () => { delete document.documentElement.dataset.demo; off(); leaveDemo(); };
  }, []);
  // Al salir, la cámara vuelve a donde estaba.
  useEffect(() => withScene((s) => () => { if (before.current) void s.flyTo(before.current, 0); }), []);

  useEffect(() => {
    if (!data || !id || !live || scene !== id) return;
    let stop = false, show: Show | null = null, unfollow = () => {};
    const off = withScene((view) => {
      void Promise.all([import("./show"), import("../places").then((m) => m.prepare(id))]).then(([{ mountDemo, enterCamera, frameOf }, place]) => {
        if (stop) return;
        setKit(place.kit);
        const look = place.kit.sheet.view;
        show = mountDemo(view, data, place);
        const box = new Box3(), one = new Box3(), all = useStore.getState().document!;
        for (const p of Object.values(all.parts)) { const g = all.geometries[p.geometry]; if (g) box.union(one.set(new Vector3(...g.bbox_min), new Vector3(...g.bbox_max)).translate(new Vector3(...p.pose.position))); }
        focus.current = frameOf(data, box, look);
        setWide(false);
        enterCamera(view, data, box, look);
        if (area.current) unfollow = follow(view, area.current, show);
        // Los sombreadores se compilan en el primer dibujo: se descubre cuando ya se ha visto.
        requestAnimationFrame(() => requestAnimationFrame(() => { if (!stop) setReady(true); }));
      }).catch((e) => { console.error(e); if (!stop) useDemo.setState({ failed: true }); });
    });
    return () => { stop = true; setReady(false); unfollow(); show?.dispose(); off(); };
  }, [data, live, scene, id, theme]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || (e.target as HTMLElement).matches?.("input, textarea, select") || document.querySelector(":popover-open, dialog[open]")) return;
      const b = data?.buttons[Number(e.key) - 1];
      if (b) void press(b.id);
      else if (e.key === " " && data && playable(data) && !(e.target as HTMLElement).closest?.("button")) void togglePlay();
      else if (e.key.toLowerCase() === "r") void resetDemo();
      else if (e.key === "Escape") exitDemo();
      else return;
      e.preventDefault(); e.stopPropagation();
    };
    window.addEventListener("keydown", key, true);
    return () => window.removeEventListener("keydown", key, true);
  }, [data]);

  if (empty) return null;
  return (
    <section className="demo" aria-label={t("demo.title")} data-ready={ready || undefined} data-holding={holding || undefined}>
      <div className="demo-cover" aria-hidden={ready} role="status">
        {failed && !busy ? <><p>{t("demo.failed")}</p><Button variant="primary" onClick={() => void openDemo()}>{t("shell.retry")}</Button></> : <Loading>{t("demo.preparing")}</Loading>}
      </div>
      {data && <Buttons data={data} area={area} />}
      {data && <footer className="demo-bar" ref={tellHeight}>
        <div className="demo-what">{playable(data) && !broken && <PlayButton />}<h2>{data.title}</h2><Badge basis="simulated" /></div>
        {broken ? <p className="demo-hint" role="alert">{t("demo.broken")}</p> : <Readouts data={data} />}
        <div className="demo-tools">
          <PlacePicker place={data.place} busy={busy} />
          {wideView && <Button onClick={() => {
            const [x, y] = data.center, k = Math.max(1, data.bench[0] / 3600), ground = data.table_z - (kit?.on === "table" ? kit.sheet.table?.height ?? 0 : 0);
            const at = (v: [number, number, number]): [number, number, number] => [x + v[0] * k, y + v[1] * k, ground + v[2] * k];
            if (wide && focus.current) void getScene()?.flyTo(focus.current, 580);
            else void getScene()?.flyTo({ position: at(wideView.position), target: at(wideView.target), fov: wideView.fov, projection: "perspective", up: [0, 0, 1] }, 580);
            setWide(!wide);
          }}>{wide ? t("demo.focus") : t("demo.wide")}</Button>}
          {id && <Catalog data={data} did={id} />}
          <About data={data} />
          <ChangeButton />
          <Button icon={ArrowClockwise} onClick={() => void resetDemo()} aria-keyshortcuts="R">{t("demo.reset")}</Button>
          <span className="demo-exit"><Button icon={X} onClick={exitDemo} aria-keyshortcuts="Escape">{t("demo.exit")}</Button></span>
        </div>
      </footer>}
      {ready && !dragged && <p className="demo-tip"><HandGrabbing size={16} aria-hidden />{t("demo.tip")}</p>}
    </section>
  );
}
