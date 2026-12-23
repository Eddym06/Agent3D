import { useEffect, useRef, useState } from "react";
import { run } from "../../core/api";
import { t } from "../../core/i18n";
import { getScene, provideScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Empty } from "../../ui";
import { Stage } from "./stage";

export function Viewport() {
  const host = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let stage: Stage;
    try {
      stage = new Stage(host.current!);
    } catch (e) {
      console.error(e);
      setFailed(true);
      return;
    }
    const sync = () => { const s = useStore.getState(); if (s.document) stage.update(s.document, s.session?.selection ?? { parts: [], faces: [] }); };
    sync();
    const off = useStore.subscribe((s, p) => {
      if (s.ui.theme !== p.ui.theme) requestAnimationFrame(() => stage.refreshTheme());
      if (s.document !== p.document || s.session?.selection !== p.session?.selection) sync();
    });
    const scheme = matchMedia("(prefers-color-scheme: dark)");
    const theme = () => stage.refreshTheme();
    scheme.addEventListener("change", theme);
    stage.onCamera = (camera) => void run("view.set", { camera }, { quiet: true });
    provideScene(stage);
    return () => { off(); scheme.removeEventListener("change", theme); provideScene(null); stage.dispose(); };
  }, []);
  const down = useRef<[number, number]>([0, 0]);
  if (failed) return <div style={{ padding: 24 }} role="alert"><Empty title={t("viewer.noWebgl")}><p>{t("viewer.noWebglHint")}</p></Empty></div>;
  return <div ref={host} role="application" aria-label={t("viewer.canvas")} style={{ width: "100%", height: "100%" }}
    onPointerDown={(e) => { down.current = [e.clientX, e.clientY]; }}
    onClick={(e) => {
      if (Math.hypot(e.clientX - down.current[0], e.clientY - down.current[1]) > 4) return;
      const hit = getScene()?.pick(e.clientX, e.clientY);
      void run("view.select", { parts: hit ? [hit.part] : [], op: e.ctrlKey || e.metaKey || e.shiftKey ? "toggle" : "set" });
    }} />;
}
