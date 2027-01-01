/** Panel «Diseño», para una pieza larga: su perfil, sus medidas y cómo va. Los puntos se mueven en el visor (`Handles`). */
import { LinkBreak, Trash } from "@phosphor-icons/react";
import { type ReactNode, useId, useState } from "react";
import { designsOf } from "../../core/designs";
import { num, t } from "../../core/i18n";
import type { Vec3 } from "../../core/scene";
import { useStore } from "../../core/store";
import { Draft, IconButton, MenuButton, NumberInput, Segmented, Switch } from "../../ui";
import { fewest, kept, type Kind, movable, type Route, type RouteChange, type SizeName, spread, varies } from "./route";
import { type Design, reroute, settle, useForge } from "./state";

const COMMON: Kind[] = ["round", "tube", "flat", "oval", "square", "rope"], REST: Kind[] = ["rect", "hex", "dshape", "channel", "angle"];
const SHAPES: Record<Kind, ReactNode> = {
  round: <circle cx="14" cy="10" r="6" />, tube: <path fillRule="evenodd" d="M14 3a7 7 0 1 1 0 14 7 7 0 0 1 0-14Zm0 3.2a3.8 3.8 0 1 0 0 7.6 3.8 3.8 0 0 0 0-7.6Z" />, flat: <rect x="2" y="7.5" width="24" height="5" rx="2" />,
  oval: <ellipse cx="14" cy="10" rx="11" ry="5.5" />, square: <rect x="8" y="4" width="12" height="12" />, rope: <path d="M14 2.2a4 4 0 1 1 0 8 4 4 0 0 1 0-8ZM9.8 8.8a4 4 0 1 1 0 8 4 4 0 0 1 0-8Zm8.4 0a4 4 0 1 1 0 8 4 4 0 0 1 0-8Z" />,
  rect: <rect x="4" y="6" width="20" height="8" />, hex: <path d="m14 3 6.1 3.5v7L14 17l-6.1-3.5v-7Z" />, dshape: <path d="M6 15V11a8 8 0 0 1 16 0v4Z" />, channel: <path d="M6 4h3v9h10V4h3v12H6Z" />, angle: <path d="M8 4h3v9h9v3H8Z" />,
};

function Sizes({ r, send }: { r: Route; send: (c: Omit<RouteChange, "step">) => void }) {
  const names: SizeName[] = r.kind === "profile" ? [] : [...r.kinds[r.kind], ...(["r", "strands", "pitch"] as const).filter((k) => r.sizes[k])];
  const stuck = names.some((k) => r.sizes[k]?.fixed), can = r.kind !== "profile" && !r.closed && r.locked === null && names.some((k) => r.sizes[k] && !r.sizes[k].fixed && k !== "r" && k !== "strands" && k !== "pitch");
  return <>
    {names.map((k) => {
      const s = r.sizes[k];
      if (!s) return null;
      const row = Array.isArray(s.value) ? s.value : [s.value], unit = k === "strands" ? undefined : "mm";
      const set = (i: number, v: number) => { const next = row.map((x, j) => (j === i ? v : x)); send({ sizes: { [k]: k === "strands" ? Math.round(v) : next.length > 1 ? next : next[0]! } }); };
      return row.map((v, i) => {
        const label = row.length === 1 ? t(`forge.size.${k}`) : `${t(`forge.size.${k}`)} ${row.length === 2 && r.points.length !== 2 || i === 0 || i === row.length - 1 ? t(i === 0 ? "forge.first" : "forge.last") : t("forge.nth", { i: i + 1 })}`;
        return <div key={`${k}${i}`} className="forge-measure" data-pick><span className="ui-field-label">{label}</span>
          {s.fixed ? <span className="mono">{num(v, 2)} {unit}</span> : <span className="forge-value"><NumberInput aria-label={label} value={v} unit={unit} min={k === "strands" ? 2 : 0.1} max={k === "strands" ? 12 : 5000} step={k === "strands" ? 1 : 0.5} onCommit={(x) => set(i, x)} /></span>}</div>;
      });
    })}
    {stuck && <p className="muted forge-note">{t("forge.formula")}</p>}
    {can && <button type="button" className="forge-link" onClick={() => send({ sizes: spread(r, !varies(r)) })}>{t(varies(r) ? "forge.even" : "forge.spread")}</button>}
  </>;
}

const Row = ({ label, children }: { label: string; children: (id: string) => ReactNode }) => { const id = useId(); return <div className="forge-measure" data-pick><label className="ui-field-label" htmlFor={id}>{label}</label>{children(id)}</div>; };

/** El punto elegido, con sus cifras: el mismo cambio que arrastrarlo, también con el teclado. */
function Chosen({ r, i, send }: { r: Route; i: number; send: (c: Omit<RouteChange, "step">) => void }) {
  const p = r.points[i]!, parts = useStore((s) => s.document?.parts), n = r.points.length;
  const label = p.kind === "point" ? t("forge.point", { i: i + 1, n }) : t("forge.tiedTo", { name: [(p.part && parts?.[p.part]?.name) || p.piece, p.where].filter(Boolean).join(" · ") });
  return <div className="forge-chosen">
    <div className="forge-title" data-plain><h4>{label}</h4>{n > fewest(r) && <IconButton icon={Trash} label={t("forge.removePoint")} keys="Supr" onClick={() => { useForge.setState({ point: null }); send({ points: kept(r).filter((_, k) => k !== i) }); }} />}</div>
    {p.kind === "point" && !p.fixed && <div className="forge-xyz">{(["X", "Y", "Z"] as const).map((axis, c) => <NumberInput key={axis} aria-label={`${axis}, ${label}`} value={p.at[c]!} step={1} digits={1} onCommit={(v) => send({ points: kept(r).map((s, k) => (k === i ? { ...s, at: p.at.map((x, j) => (j === c ? v : x)) as Vec3 } : s)) })} />)}</div>}
  </div>;
}

export function RouteCard({ d }: { d: Design }) {
  const { step, point, live, bending, saving, error } = useForge(), [more, setMore] = useState(false), parts = useStore((s) => s.document?.parts), id = useId();
  const chosen = useStore((s) => !!s.session?.selection.parts.includes(d.part) || !!s.session?.selection.faces.some((f) => f.part === d.part));
  const inSet = useStore((s) => { const each = designsOf(s.document?.ext), mine = each[d.part]?.set; return !!mine && Object.entries(each).some(([id, x]) => id !== d.part && x.set === mine); });
  const r = d.routes.find((x) => x.step === step) ?? d.routes[0]!, now = (bending && live?.routes?.find((x) => x.step === r.step)) || r, all = more || (r.kind !== "profile" && REST.includes(r.kind)), free = movable(r);
  const send = (c: Omit<RouteChange, "step">) => { if (saving) return; reroute({ step: r.step, ...c }); void settle(); };
  const tied = free && !r.closed ? r.points.map((p, i) => ({ p, i })).filter(({ p }) => p.loose) : [];
  const flat = !["round", "tube", "rope"].includes(r.kind);
  return <section className="forge-route" aria-labelledby={id} data-busy={saving || undefined}>
    {d.routes.length > 1 && <Segmented label={t("forge.pickRoute")} value={r.step} options={d.routes.map((x) => ({ value: x.step, label: x.step.replaceAll("_", " ") }))} onChange={(v) => useForge.setState({ step: v, point: null })} />}
    <p className="muted forge-note" id={id}>{t("forge.fixedShape")}</p>
    <span className="ui-field-label">{t("forge.profile")}</span>
    <div className="forge-kinds" role="radiogroup" aria-label={t("forge.profile")}>{(all ? [...COMMON, ...REST] : COMMON).map((k) => (
      <button key={k} type="button" role="radio" aria-checked={r.kind === k} onClick={() => { if (k !== r.kind) send({ kind: k }); }}><svg viewBox="0 0 28 20" width="28" height="20" fill="currentColor" aria-hidden>{SHAPES[k]}</svg>{t(`forge.kind.${k}`)}</button>))}</div>
    {!REST.includes(r.kind as Kind) && <button type="button" className="forge-link" onClick={() => setMore(!more)}>{t(more ? "forge.lessProfiles" : "forge.moreProfiles")}</button>}
    {r.kind === "profile" && <p className="muted forge-note">{t("forge.ownProfile", { name: (r.drawing ?? "").replaceAll("_", " ") })}</p>}
    <Sizes r={r} send={send} />
    <div className="forge-title"><h4>{t("forge.route")}</h4>{r.hang && <Draft />}</div>
    {free && <>
      <Row label={t("forge.smooth")}>{(x) => <Switch id={x} checked={r.bend === null} disabled={r.bend_fixed} onChange={(on) => send({ smooth: on })} />}</Row>
      {r.bend !== null && <Row label={t("forge.corner")}>{(x) => (r.bend_fixed ? <span className="mono">{num(r.bend!, 2)} mm</span> : <span className="forge-value"><NumberInput id={x} value={r.bend} unit="mm" min={0.1} max={5000} step={0.5} onCommit={(v) => send({ bend: v })} /></span>)}</Row>}
      {(r.closed || r.points.length > 2) && <Row label={t("forge.closed")}>{(x) => <Switch id={x} checked={r.closed} onChange={(on) => send({ closed: on })} />}</Row>}
      {flat && <Row label={t("forge.edge")}>{(x) => <Switch id={x} checked={r.edge} onChange={(on) => send({ edge: on })} />}</Row>}
    </>}
    {(free || r.hang) && !r.length_fixed && <>
      {!r.hang && <Row label={t("forge.setLength")}>{(x) => <Switch id={x} checked={r.length !== null} onChange={(on) => send({ length: on ? Math.round((r.length_mm ?? 0) * 10) / 10 : null })} />}</Row>}
      {r.length !== null && <Row label={t("forge.length")}>{(x) => <span className="forge-value"><NumberInput id={x} value={r.length} unit="mm" min={0.1} max={50000} onCommit={(v) => send({ length: v })} /></span>}</Row>}
    </>}
    <dl className="forge-facts" aria-live="polite"><div><dt>{t("forge.realLength")}</dt><dd className="mono">{num(now.length_mm ?? 0, 1)} mm</dd></div>
      <div><dt>{t("forge.tightest")}</dt><dd className="mono">{now.min_radius_mm ? `${num(now.min_radius_mm, 1)} mm` : t("forge.straight")}</dd></div></dl>
    {free && point !== null && now.points[point] && (!bending || (now !== r && !error)) && <Chosen r={now} i={point} send={send} />}
    {tied.length > 0 && <MenuButton icon={LinkBreak} items={tied.map(({ p, i }) => ({ label: t("forge.loosenFrom", { name: [(p.part && parts?.[p.part]?.name) || p.piece, p.where].filter(Boolean).join(" · ") }), run: () => send({ points: kept(r).map((s, k) => (k === i ? { at: p.loose! } : s)) }) }))}>{t("forge.loosen")}</MenuButton>}
    <p className="muted forge-note">{r.locked === "along" ? t("forge.lockedAlong") : r.locked === "around" ? t("forge.lockedAround") : r.locked === "formula" ? t("forge.lockedFormula") : r.hang ? t("forge.hangs") : !chosen ? t("forge.selectIt") : `${t("forge.howTo")}${inSet && !r.closed ? ` ${t("forge.howToTie")}` : ""}`}</p>
  </section>;
}
