/** Controles de la barra flotante de vista. */
import {
  ArrowsLeftRight, ArrowsOutCardinal, CircleHalf, CornersOut, Cube, CubeTransparent, Cursor, Knife, Perspective, Polygon, Sun,
} from "@phosphor-icons/react";
import { type ReactNode, useId, useRef } from "react";
import type { SectionPlane } from "../../core/contract.gen";
import { num, t } from "../../core/i18n";
import { type Store, useStore } from "../../core/store";
import { Button, IconButton, type IconType, MenuButton, Segmented, Slider, Switch } from "../../ui";
import type { ViewName } from "./cameras";
import { ENVIRONMENTS, environments } from "./environments";
import { commitView, mounted, scrubView, setView, useViewer, visibleSelection } from "./state";

const useSession = <T,>(pick: (s: NonNullable<Store["session"]>) => T, fallback: T): T => useStore((s) => (s.session ? pick(s.session) : fallback));

/** Panel anclado sobre su botón. Se cierra al pulsar fuera o con Escape. */
function Pop({ icon, label, keys, pressed, title, onOpen, children }: {
  icon: IconType; label: string; keys?: string; pressed?: boolean; title: string; onOpen?: () => void; children: ReactNode;
}) {
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  const anchor = useRef<HTMLSpanElement>(null);
  return (
    <>
      <span ref={anchor} style={{ display: "contents" }}>
        <IconButton icon={icon} size={18} label={label} keys={keys} pressed={pressed} aria-haspopup="dialog" {...{ popoverTarget: id }} />
      </span>
      <div id={id} ref={box} popover="auto" className="ui-menu viewer-pop" role="dialog" aria-label={title}
        onBeforeToggle={(e) => {
          if (e.newState !== "open") return;
          const b = anchor.current!.firstElementChild!.getBoundingClientRect();
          const el = box.current!;
          el.style.left = `${Math.max(8, Math.min(innerWidth - 276, b.left + b.width / 2 - 134))}px`;
          el.style.bottom = `${innerHeight - b.top + 10}px`;
          el.style.transformOrigin = "50% 100%";
          onOpen?.();
        }}>
        <h3>{title}</h3>
        {children}
      </div>
    </>
  );
}

/** Fila sin campo único: el grupo de dentro ya lleva su nombre. */
const Plain = ({ label, children }: { label: string; children: ReactNode }) => <div className="viewer-pop-row"><span aria-hidden>{label}</span>{children}</div>;
const Row = ({ label, children }: { label: string; children: (id: string) => ReactNode }) => {
  const id = useId();
  return <div className="viewer-pop-row"><label htmlFor={id}>{label}</label>{children(id)}</div>;
};

export function PickTool() {
  const pick = useViewer((s) => s.pick);
  return <Segmented label={t("viewer.pick")} value={pick} iconOnly onChange={(v) => useViewer.setState({ pick: v })}
    options={[{ value: "part", label: t("viewer.pickParts"), icon: Cursor }, { value: "face", label: t("viewer.pickFaces"), icon: Polygon }]} />;
}

export const VIEW_KEYS: [ViewName, string][] = [["iso", "0"], ["front", "1"], ["back", "2"], ["right", "3"], ["left", "4"], ["top", "5"], ["bottom", "6"]];

export function CameraTools() {
  const ortho = useSession((s) => s.camera.projection === "orthographic", false);
  return (
    <>
      <IconButton icon={CornersOut} size={18} label={t("viewer.fit")} keys="F" onClick={() => void mounted.stage?.fit(visibleSelection())} />
      <MenuButton data-icon aria-label={t("viewer.views")} data-tip={t("viewer.views")}
        items={[...VIEW_KEYS.map(([v, k]) => ({ label: t(`viewer.view.${v}`), keys: k, run: () => void mounted.stage?.view(v) })), null, { label: t(ortho ? "viewer.toPerspective" : "viewer.toOrtho"), keys: "P", run: toggleProjection }]}>
        <Cube size={18} aria-hidden />
      </MenuButton>
      <IconButton icon={ortho ? CubeTransparent : Perspective} size={18} data-fold label={t(ortho ? "viewer.toPerspective" : "viewer.toOrtho")} keys="P" pressed={ortho} onClick={toggleProjection} />
    </>
  );
}

export function toggleProjection() {
  const stage = mounted.stage;
  if (!stage) return;
  const next = stage.camera().projection === "orthographic" ? "perspective" : "orthographic";
  stage.setProjection(next);
  const session = useStore.getState().session;
  if (session) useStore.getState().patchSession({ camera: stage.camera() });
}

export function LookTool() {
  const environment = useSession((s) => s.environment, "studio");
  const finish = useSession((s) => s.finish, "color");
  const edges = useSession((s) => s.edges, true);
  const shadows = useSession((s) => s.shadows, true);
  const grid = useSession((s) => s.grid, true);
  return (
    <Pop icon={Sun} label={t("viewer.look")} title={t("viewer.look")}>
      <div className="viewer-envs" role="radiogroup" aria-label={t("viewer.environment")}>
        {ENVIRONMENTS.map((id) => {
          const { light, dark } = environments[id];
          const swatch = (b: typeof light) => `linear-gradient(${b.top}, ${b.middle} 48%, ${b.table ?? b.bottom} 52%, ${b.table ?? b.bottom})`;
          return (
            <button key={id} type="button" role="radio" aria-checked={environment === id} onClick={() => setView({ environment: id })}>
              <span style={{ backgroundImage: swatch(document.documentElement.matches("[data-theme=dark]") || (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches) ? dark : light) }} />
              {t(`viewer.env.${id}`)}
            </button>
          );
        })}
      </div>
      <Plain label={t("viewer.finish")}><Segmented label={t("viewer.finish")} value={finish} onChange={(v) => setView({ finish: v })}
        options={[{ value: "color", label: t("viewer.finishColor") }, { value: "solid", label: t("viewer.finishSolid") }]} /></Plain>
      <Row label={t("viewer.edges")}>{(id) => <Switch id={id} checked={edges} onChange={(v) => setView({ edges: v })} />}</Row>
      <Row label={t("viewer.shadows")}>{(id) => <Switch id={id} checked={shadows} onChange={(v) => setView({ shadows: v })} />}</Row>
      <Row label={t("viewer.grid")}>{(id) => <Switch id={id} checked={grid} onChange={(v) => setView({ grid: v })} />}</Row>
    </Pop>
  );
}

export function toggleFinish() {
  setView({ finish: useStore.getState().session?.finish === "solid" ? "color" : "solid" });
}

export function FinishTool() {
  const solid = useSession((s) => s.finish === "solid", false);
  return <IconButton icon={CircleHalf} size={18} data-fold label={t(solid ? "viewer.toColor" : "viewer.toSolid")} keys="V" pressed={solid} onClick={toggleFinish} />;
}

/** Separar o armar del todo; al separar, la cámara se aleja lo justo para verlo entero. */
export function toggleExplode(value = (useStore.getState().session?.explode ?? 0) > 0.01 ? 0 : 1) {
  setView({ explode: value });
  void mounted.stage?.fit(undefined, 900);
}

export function ExplodeTool() {
  const explode = useSession((s) => s.explode, 0);
  const many = useStore((s) => Object.keys(s.document?.parts ?? {}).length > 1);
  if (!many) return null;
  return (
    <Pop icon={ArrowsOutCardinal} label={t("viewer.explode")} title={t("viewer.explode")} pressed={explode > 0.01}>
      <Slider label={t("viewer.explode")} value={explode} min={0} max={1} step={0.005} format={(v) => `${Math.round(v * 100)} %`}
        onChange={(v) => scrubView({ explode: v })} onCommit={(v) => commitView({ explode: v })} />
      <div className="viewer-pop-row">
        <Button disabled={explode < 0.01} onClick={() => toggleExplode(0)}>{t("viewer.assembleAll")}</Button>
        <Button disabled={explode > 0.99} onClick={() => toggleExplode(1)}>{t("viewer.separateAll")}</Button>
      </div>
    </Pop>
  );
}

const AXES = { x: [1, 0, 0], y: [0, 1, 0], z: [0, 0, 1] } as const;
type Axis = keyof typeof AXES;
const axisOf = (n: readonly number[]): Axis => (Math.abs(n[0]!) > 0.99 ? "x" : Math.abs(n[1]!) > 0.99 ? "y" : "z");

/** Corte por la mitad en un eje, mirando hacia la cámara para que se vea el interior. */
function halfCut(axis: Axis): SectionPlane {
  const stage = mounted.stage!;
  const c = stage.camera(), i = "xyz".indexOf(axis);
  const sign = c.position[i]! >= c.target[i]! ? 1 : -1;
  const normal = AXES[axis].map((v) => v * sign || 0) as SectionPlane["normal"];
  const [lo, hi] = stage.span(normal);
  return { enabled: true, normal, offset: (lo + hi) / 2, cap: useStore.getState().session?.section.cap ?? true };
}

export function toggleSection() {
  const s = useStore.getState().session?.section;
  if (!s || !mounted.stage) return;
  setView({ section: s.enabled ? { ...s, enabled: false } : halfCut("y") });
}

export function SectionTool() {
  const s = useSession<SectionPlane | null>((x) => x.section, null);
  if (!s) return null;
  const [lo, hi] = s.enabled && mounted.stage ? mounted.stage.span(s.normal) : [0, 1];
  const side = s.normal.some((v) => v < -0.5) ? -1 : 1;
  return (
    <Pop icon={Knife} label={t("viewer.section")} keys="C" title={t("viewer.section")} pressed={s.enabled} onOpen={() => { if (!s.enabled) toggleSection(); }}>
      <div className="viewer-pop-row">
        <Segmented label={t("viewer.sectionAxis")} value={axisOf(s.normal)} options={(["x", "y", "z"] as Axis[]).map((a) => ({ value: a, label: a.toUpperCase() }))}
          onChange={(a) => setView({ section: halfCut(a) })} />
        <IconButton icon={ArrowsLeftRight} label={t("viewer.flip")} disabled={!s.enabled}
          onClick={() => setView({ section: { ...s, normal: s.normal.map((v) => -v || 0) as SectionPlane["normal"], offset: -s.offset } })} />
      </div>
      <Slider label={t("viewer.sectionOffset")} value={Math.min(Math.max(s.offset, lo), hi)} min={lo} max={hi} step={(hi - lo) / 400 || 0.01} format={(v) => `${num(v * side, 1)} mm`}
        onChange={(v) => scrubView({ section: { ...s, enabled: true, offset: v } })} onCommit={(v) => commitView({ section: { ...s, enabled: true, offset: v } })} />
      <Row label={t("viewer.cap")}>{(id) => <Switch id={id} checked={s.cap} onChange={(cap) => setView({ section: { ...s, cap } })} />}</Row>
      <Button onClick={() => { setView({ section: { ...s, enabled: false } }); document.querySelector<HTMLElement>(".viewer-pop:popover-open")?.hidePopover(); }}>{t("viewer.sectionOff")}</Button>
    </Pop>
  );
}
