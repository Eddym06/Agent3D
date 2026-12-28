import { useEffect, useRef, useState } from "react";
import { t } from "../../core/i18n";
import { provideScene } from "../../core/scene";
import { type Store, useStore } from "../../core/store";
import { Empty } from "../../ui";
import { sameCamera } from "./cameras";
import { showView } from "./Cube";
import { type Look, Stage } from "./stage";
import { clearSelection, focused, isDefaultCamera, isOwnCamera, mounted, select, setHover, shareCamera, useViewer } from "./state";
import "./viewer.css";

const LOOK: (keyof Look)[] = ["environment", "finish", "edges", "shadows", "grid", "explode", "section"];
const lookOf = (s: Store["session"]) => Object.fromEntries(LOOK.map((k) => [k, s![k]])) as unknown as Look;

export function Viewport() {
  const host = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  /** Se llegó aquí con el tabulador: la mira del centro hace de puntero. */
  const [keyboard, setKeyboard] = useState(false);
  useEffect(() => {
    let stage: Stage;
    try {
      stage = new Stage(host.current!);
    } catch (e) {
      console.error(e);
      setFailed(true);
      return;
    }
    mounted.stage = stage;
    stage.onCamera = shareCamera;
    stage.onView = showView;
    const spot = () => stage.setFocus(focused(useStore.getState(), useViewer.getState()));
    const sync = (s: Store, p?: Store) => {
      if (!s.document || !s.session) return;
      if (s.session !== p?.session && LOOK.some((k) => s.session![k] !== p?.session?.[k])) stage.setLook(lookOf(s.session), useViewer.getState().scrub);
      const camera = s.session.camera;
      if (s.document !== p?.document || s.session.selection !== p?.session?.selection) {
        stage.update(s.document, s.session.selection, isDefaultCamera(camera) ? null : camera);
      }
      if (p?.session && s.document.id === p.document?.id && camera !== p.session.camera && !isOwnCamera(camera) && !sameCamera(camera, stage.camera())) void stage.flyTo(camera);
    };
    sync(useStore.getState());
    spot();
    const offStore = useStore.subscribe((s, p) => {
      if (s.ui.theme !== p.ui.theme) requestAnimationFrame(() => stage.refreshTheme());
      sync(s, p);
      if (s.session !== p.session || s.document !== p.document) spot();
    });
    const offViewer = useViewer.subscribe((s, p) => { if (s.hover !== p.hover) stage.setHover(s.hover); else spot(); });
    const scheme = matchMedia("(prefers-color-scheme: dark)");
    const theme = () => stage.refreshTheme();
    scheme.addEventListener("change", theme);
    provideScene(stage);
    return () => {
      offStore(); offViewer();
      scheme.removeEventListener("change", theme);
      provideScene(null);
      mounted.stage = null;
      stage.dispose();
    };
  }, []);

  const down = useRef<[number, number]>([0, 0]);
  const pending = useRef(0);
  const target = (x: number, y: number, alt: boolean) => {
    const hit = mounted.stage?.pick(x, y);
    if (!hit) return null;
    return { part: hit.part, face: alt !== (useViewer.getState().pick === "face") ? hit.face : null };
  };
  const hover = (e: React.PointerEvent) => {
    if (e.buttons || e.pointerType === "touch") return;
    const { clientX, clientY, altKey } = e;
    cancelAnimationFrame(pending.current);
    pending.current = requestAnimationFrame(() => {
      const { probe } = useViewer.getState();
      if (probe) {
        const hit = probe.move(clientX, clientY, altKey);
        if (host.current) host.current.style.cursor = hit ? "crosshair" : "";
        return;
      }
      const next = target(clientX, clientY, altKey);
      setHover(next);
      if (host.current) host.current.style.cursor = next ? "pointer" : "";
    });
  };
  const pickAt = (x: number, y: number, alt: boolean, more: boolean) => {
    const { probe, onFace } = useViewer.getState();
    if (probe) { probe.click(x, y, alt); return; }
    const hit = target(x, y, alt);
    if (onFace) { if (hit?.face) onFace({ part: hit.part, face: hit.face }); return; }
    if (!hit) { if (!more) clearSelection(); }
    else if (hit.face) select([], [{ part: hit.part, face: hit.face }], more ? "toggle" : "set");
    else select([hit.part], [], more ? "toggle" : "set");
  };
  const center = (): [number, number] => { const r = host.current!.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
  /** Resalta lo que hay bajo la mira, para saber qué elegiría Intro. */
  const aim = () => requestAnimationFrame(() => {
    if (!host.current) return;
    const [x, y] = center(), { probe } = useViewer.getState();
    if (probe) probe.move(x, y, false); else setHover(target(x, y, false));
  });
  const onKeyDown = (e: React.KeyboardEvent) => {
    const stage = mounted.stage;
    if (e.target !== host.current || !stage || e.ctrlKey || e.metaKey || e.altKey) return;
    const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
    if (way) stage.nudge(e.shiftKey ? { right: way[0]! * 0.06, up: way[1]! * 0.06 } : { turn: way[0]! * 7.5, tilt: way[1]! * 7.5 });
    else if (e.key === "+" || e.key === "=") stage.nudge({ zoom: 1.15 });
    else if (e.key === "-" || e.key === "_") stage.nudge({ zoom: 1 / 1.15 });
    else if (e.key === "Enter" && keyboard && !useViewer.getState().probe?.full?.()) pickAt(...center(), false, e.shiftKey);
    else return;
    e.preventDefault();
    e.stopPropagation();
    if (keyboard) aim();
  };
  if (failed) return <div style={{ padding: 24 }} role="alert"><Empty title={t("viewer.noWebgl")}><p>{t("viewer.noWebglHint")}</p></Empty></div>;
  return <div ref={host} role="application" aria-label={t("viewer.canvas")} className="viewer-canvas" tabIndex={0} aria-description={t("viewer.keys")} data-keyboard={keyboard || undefined} data-keys={t("viewer.keys")}
    onFocus={(e) => { if (e.target === e.currentTarget && e.currentTarget.matches(":focus-visible")) { setKeyboard(true); aim(); } }}
    onBlur={() => { if (keyboard) { setKeyboard(false); setHover(null); useViewer.getState().probe?.leave(); } }}
    onKeyDown={onKeyDown}
    onPointerDown={(e) => { setKeyboard(false); down.current = [e.clientX, e.clientY]; }}
    onPointerMove={hover}
    onPointerLeave={() => { cancelAnimationFrame(pending.current); useViewer.getState().probe?.leave(); setHover(null); }}
    onClick={(e) => {
      if (Math.hypot(e.clientX - down.current[0], e.clientY - down.current[1]) > 4) return;
      pickAt(e.clientX, e.clientY, e.altKey, e.ctrlKey || e.metaKey || e.shiftKey);
    }}
    onDoubleClick={(e) => {
      if (useViewer.getState().probe) return;
      const hit = mounted.stage?.pick(e.clientX, e.clientY);
      void mounted.stage?.fit(hit ? [hit.part] : undefined);
    }} />;
}
