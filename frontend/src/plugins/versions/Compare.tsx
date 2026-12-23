/** Comparación en 3D: lo igual se atenúa, lo de antes se dibuja encima y un deslizador pasa de antes a ahora. */
import { ArrowUUpLeft, X } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { type BufferGeometry, DoubleSide, Group, Mesh, MeshStandardMaterial } from "three";
import { t } from "../../core/i18n";
import { type SceneApi, withScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Button, IconButton } from "../../ui";
import { themedHex, useSettledTheme } from "../motion/theme";
import { decodeMesh } from "../viewer/mesh";
import { type Before, blendTo, compare, load, mix, restore, showing, useVersions } from "./state";

const cache = new Map<string, Promise<BufferGeometry | null>>();
function shape(geometry: string): Promise<BufferGeometry | null> {
  let p = cache.get(geometry);
  if (!p) {
    p = fetch(`/api/geometry/${geometry}/mesh`).then(async (r) => (r.ok ? decodeMesh(await r.arrayBuffer()).surface : null)).catch(() => null);
    cache.set(geometry, p);
  }
  return p;
}

/** Enciende la comparación en la escena. Devuelve cómo cambiar la mezcla y cómo apagarla. */
function mount(scene: SceneApi, before: Before) {
  const group = new Group(), off = scene.addLayer("versions", group), parts = useStore.getState().document!.parts;
  const film = (color: string) => new MeshStandardMaterial({ color: themedHex(color), roughness: 0.65, transparent: true, side: DoubleSide, polygonOffset: true, polygonOffsetFactor: 2, polygonOffsetUnits: 2 });
  const gone = film("--danger"), old = film("--warn"), fresh = film("--ok");
  const now = new Set([...before.changed, ...before.added]), veiled = Object.keys(parts).filter((id) => !now.has(id));
  let alive = true, blend = 0.5;
  veiled.forEach((id) => scene.setTransientVisibility(id, "ghost"));
  const mine = (id: string) => { const o = scene.partObject(id)?.children[0] as Mesh | undefined; return o?.geometry; };
  const paint = () => {
    const { before: a, now: b } = mix(blend);
    // Lo de antes se transparenta un poco también a plena opacidad, para que se lea como recuerdo y no como pieza.
    for (const m of [gone, old]) { m.opacity = a * 0.72; m.depthWrite = a > 0.6; m.visible = a > 0.01; }
    fresh.opacity = b; fresh.depthWrite = b > 0.6;
    for (const id of before.added) { scene.setTransientVisibility(id, b < 0.02 ? "hidden" : null); }
    for (const id of before.changed) { scene.setTransientVisibility(id, b < 0.02 ? "hidden" : b < 0.98 ? "ghost" : null); }
    scene.invalidate();
  };
  for (const id of before.added) { const g = mine(id); if (g) scene.setPartOverlay(id, { geometry: g, material: fresh }); }
  for (const id of [...before.removed, ...before.changed]) {
    const p = before.parts[id];
    if (!p?.visible) continue;
    void shape(p.geometry).then((g) => {
      if (!alive || !g) return;
      const m = new Mesh(g, before.removed.includes(id) ? gone : old);
      m.position.set(...(p.pose.position as [number, number, number]));
      m.quaternion.set(...(p.pose.quat as [number, number, number, number]));
      m.renderOrder = 1;
      group.add(m);
      scene.invalidate();
    });
  }
  paint();
  return {
    blend(v: number) { blend = v; paint(); },
    close() {
      alive = false;
      off();
      [...veiled, ...now].forEach((id) => scene.setTransientVisibility(id, null));
      before.added.forEach((id) => scene.setPartOverlay(id, null));
      [gone, old, fresh].forEach((m) => m.dispose());
    },
  };
}

export function CompareStage() {
  const base = useStore((s) => showing(s)?.base), shared = useStore((s) => showing(s)?.blend ?? 0.5), revision = useStore((s) => s.revision);
  const before = useVersions((s) => s.before), live = useVersions((s) => s.live), theme = useSettledTheme();
  const stage = useRef<ReturnType<typeof mount> | null>(null), blend = live ?? shared;
  const latest = useRef(blend);
  latest.current = blend;
  useEffect(() => { void load(base); }, [base, revision]);
  useEffect(() => () => void load(undefined), []);
  useEffect(() => {
    if (!before) return;
    return withScene((scene) => {
      stage.current = mount(scene, before);
      stage.current.blend(latest.current);
      return () => { stage.current?.close(); stage.current = null; };
    });
  }, [before, theme]);
  useEffect(() => { stage.current?.blend(blend); }, [blend]);
  return null;
}

export function CompareBar() {
  const base = useStore((s) => showing(s)?.base), shared = useStore((s) => showing(s)?.blend ?? 0.5);
  const { list, diff, live } = useVersions(), v = list?.find((x) => x.id === base), blend = live ?? shared, s = diff?.summary;
  const [asking, setAsking] = useState(false);
  if (!v) return null;
  const end = (e: { currentTarget: HTMLInputElement }) => blendTo(Number(e.currentTarget.value), true);
  return (
    <div className="versions-bar">
      <p><strong>{v.auto ? t("versions.auto") : v.name}</strong><span className="muted">{s && (s.same ? t("versions.same") : (["added", "removed", "changed"] as const).filter((k) => s[k]).map((k) => t(`versions.n.${k}`, { n: s[k] })).join(" · ") || t("versions.onlyData"))}</span></p>
      <div className="versions-blend">
        <button type="button" onClick={() => blendTo(0, true)}>{t("versions.before")}</button>
        <input type="range" name="version-blend" min={0} max={1} step={0.01} value={blend} aria-label={t("versions.blend")} aria-valuetext={blend < 0.02 ? t("versions.before") : blend > 0.98 ? t("versions.today") : t("versions.both")}
          style={{ "--at": `${blend * 100}%` } as React.CSSProperties} onChange={(e) => blendTo(Number(e.target.value), false)} onPointerUp={end} onKeyUp={end} />
        <button type="button" onClick={() => blendTo(1, true)}>{t("versions.today")}</button>
      </div>
      <div className="versions-bar-end">
        {asking ? <><span className="muted">{t("versions.restoreAsk")}</span><Button variant="primary" onClick={() => { setAsking(false); void restore(v); }}>{t("versions.restore")}</Button><Button variant="ghost" onClick={() => setAsking(false)}>{t("ui.cancel")}</Button></>
          : <><Button icon={ArrowUUpLeft} disabled={!s || s.same} onClick={() => setAsking(true)}>{t("versions.restoreThis")}</Button><IconButton icon={X} label={t("versions.close")} keys="Esc" onClick={() => void compare(null)} /></>}
      </div>
    </div>
  );
}
