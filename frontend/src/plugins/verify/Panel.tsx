import { ArrowDown, ArrowUp, Check, CircleHalf, Intersect, ArrowsInLineHorizontal, ShieldCheck, Warning } from "@phosphor-icons/react";
import { useEffect, useRef } from "react";
import { Group, Mesh, MeshBasicMaterial, RingGeometry } from "three";
import { num, t } from "../../core/i18n";
import { withScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Button, Empty, Field, IconButton, type IconType, NumberInput, Switch } from "../../ui";
import { themedHex, useSettledTheme } from "../motion/theme";
import { accept, type Finding, type Kind, look, refresh, type Row, rows, setLimits, step, useVerify, verify } from "./state";
import "./verify.css";

const ICON: Record<Kind, IconType> = { interference: Intersect, clearance: ArrowsInLineHorizontal, thin_wall: CircleHalf };
const mm = (v: number) => num(v, v < 0.01 ? 3 : 2);

/** El servidor escribe en español. Si hay texto propio en el idioma elegido, se usa; si no, el suyo. */
const own = (key: string, text: string, vars?: Record<string, string | number>) => { const s = t(key, vars); return s === key ? text : s; };

export function VerifyActions() {
  const open = useVerify((s) => s.report?.open ?? 0);
  if (!open) return null;
  return <><IconButton icon={ArrowUp} label={t("verify.prev")} onClick={() => step(-1)} /><IconButton icon={ArrowDown} label={t("verify.next")} onClick={() => step(1)} /></>;
}

function Item({ row }: { row: Row }) {
  const focus = useVerify((s) => s.focus), { finding: f, same } = row, on = same.some((x) => x.id === focus), Icon = ICON[f.kind], shown = same.find((x) => x.id === focus) ?? f;
  const names = useStore((s) => shown.parts.map((p) => s.document?.parts[p]?.name ?? "?").join(" · "));
  const show = () => { const at = same.findIndex((x) => x.id === focus); look(same[(at + 1) % same.length]!); };
  // Al recorrerlos con las flechas, el abierto puede quedar fuera del panel.
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => { if (on) ref.current?.scrollIntoView({ block: "nearest" }); }, [on]);
  return (
    <li ref={ref} data-on={on || undefined}>
      <button type="button" className="verify-item" aria-pressed={on} onClick={show}>
        <span className="verify-icon" data-level={f.level}><Icon size={16} aria-hidden /></span>
        <span className="verify-text"><strong>{t(`verify.kind.${f.kind}`)}{same.length > 1 && <small> {t("verify.more", { n: same.length - 1 })}</small>}</strong><span>{names}</span></span>
        {f.value !== null && <span className="verify-value mono">{mm(f.value)}<small>{f.kind === "interference" ? "mm" : t("verify.of", { n: mm(f.limit) })}</small></span>}
      </button>
      {on && (
        <div className="verify-more">
          <p>{own(`verify.say.${f.kind}${f.value === null ? ".unknown" : ""}`, shown.message, { mm: mm(f.value ?? 0) })}</p><p className="muted">{own(`verify.fix.${f.kind}`, f.fix, { mm: mm(f.limit) })}</p>
          <div><small className="muted">{f.accuracy ? t("verify.about", { n: num(f.accuracy, 3) }) : t("verify.exact")}</small>
            <Button icon={f.accepted ? Warning : Check} onClick={() => void accept(row, !f.accepted)}>{t(f.accepted ? "verify.reopen" : "verify.accept")}</Button></div>
        </div>
      )}
    </li>
  );
}

export function VerifyPanel() {
  const { report, loaded, busy, limits } = useVerify();
  const parts = useStore((s) => Object.keys(s.document?.parts ?? {}).length);
  useEffect(() => { void refresh(); }, []);
  if (!loaded || !parts) return null;
  const list = rows(report?.findings ?? []), pending = list.filter((r) => !r.finding.accepted), done = list.filter((r) => r.finding.accepted);
  return (
    <>
      <Field label={t("verify.clearance")} hint={t("verify.clearanceHint")}>{(id) => <NumberInput id={id} value={limits.clearance} unit="mm" min={0} max={20} step={0.05} onCommit={(clearance) => setLimits({ clearance })} />}</Field>
      <Field label={t("verify.wall")} hint={t("verify.wallHint")}>{(id) => (
        <span className="verify-wall">
          {limits.wall === null ? <small className="muted">{t("verify.auto")}</small> : <NumberInput id={`${id}-mm`} aria-label={t("verify.wall")} value={limits.wall} unit="mm" min={0.05} max={50} step={0.1} onCommit={(wall) => setLimits({ wall })} />}
          <Switch id={id} checked={limits.wall !== null} onChange={(on) => setLimits({ wall: on ? 0.8 : null })} />
        </span>
      )}</Field>
      <Button busy={busy} onClick={() => void verify()}>{t(busy ? "verify.running" : report ? "verify.again" : "verify.run")}</Button>
      {!report && <p className="muted">{t("verify.hint")}</p>}
      {report?.stale && <p className="verify-stale"><Warning size={14} weight="fill" aria-hidden />{t("verify.stale")}</p>}
      {report && !pending.length && <Empty title={t(done.length ? "verify.allAccepted" : "verify.none")}><p>{t("verify.noneHint", { n: report.checked.length })}</p></Empty>}
      {pending.length > 0 && <ul className="verify-list" aria-label={t("verify.found", { n: report!.open })}>{pending.map((r) => <Item key={r.finding.id} row={r} />)}</ul>}
      {done.length > 0 && <details className="verify-done"><summary><ShieldCheck size={14} aria-hidden />{t("verify.accepted")} ({done.length})</summary><ul className="verify-list">{done.map((r) => <Item key={r.finding.id} row={r} />)}</ul></details>}
      {report && report.skipped.length > 0 && <details className="verify-done"><summary>{t("verify.skipped")} ({report.skipped.length})</summary><ul>{report.skipped.map((s) => <li key={s.part}>{s.name}: {s.reason}</li>)}</ul></details>}
      {report && pending.length > 0 && <p className="muted">{t("verify.noneHint", { n: report.checked.length })}</p>}
    </>
  );
}

/** Anillo sobre el sitio, siempre visible, y las piezas ajenas atenuadas. */
export function Marker() {
  const focus = useVerify((s) => s.focus), report = useVerify((s) => s.report), theme = useSettledTheme(), parts = useStore((s) => s.document?.parts);
  const f: Finding | undefined = report?.findings.find((x) => x.id === focus);
  useEffect(() => () => useVerify.setState({ focus: null }), []);
  useEffect(() => {
    if (!f || !parts) return;
    return withScene((scene) => {
      const color = themedHex(f.level === "high" ? "--danger" : "--warn"), ink = new MeshBasicMaterial({ color, depthTest: false, transparent: true, toneMapped: false });
      const halo = new MeshBasicMaterial({ color: themedHex("--surface"), depthTest: false, transparent: true, opacity: 0.85, toneMapped: false });
      const wide = new RingGeometry(0.66, 1.06, 48), thin = new RingGeometry(0.74, 0.98, 48), group = new Group();
      group.add(new Mesh(wide, halo), new Mesh(thin, ink));
      group.children.forEach((m, i) => { m.renderOrder = 8 + i; (m as Mesh).frustumCulled = false; m.onBeforeRender = (_r, _s, camera) => {
        m.quaternion.copy(camera.quaternion);
        const d = (camera as { isOrthographicCamera?: boolean }).isOrthographicCamera ? 1 : camera.position.distanceTo(m.position);
        m.scale.setScalar((camera as { isOrthographicCamera?: boolean }).isOrthographicCamera ? 26 / (camera.projectionMatrix.elements[5]! * 900) : d * 0.018);
        m.updateMatrixWorld();
      }; m.position.set(...f.point); });
      const off = scene.addLayer("verify.marker", group), others = Object.keys(parts).filter((id) => !f.parts.includes(id));
      others.forEach((id) => scene.setTransientVisibility(id, "ghost"));
      return () => { off(); others.forEach((id) => scene.setTransientVisibility(id, null)); wide.dispose(); thin.dispose(); ink.dispose(); halo.dispose(); };
    });
  }, [f?.id, parts, theme]);
  return null;
}
