import { ArrowRight, ArrowsDownUp, ArrowsIn, ArrowClockwise, Copy, Crosshair, Lock, Plus, Selection as SelectionIcon, Trash, Warning, WarningOctagon, DownloadSimple, HandPointing, Nut, Path, Eye, EyeSlash, Play } from "@phosphor-icons/react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import type { FaceRef } from "../../core/contract.gen";
import { num, t } from "../../core/i18n";
import { reducedMotion } from "../../core/motion";
import { getScene, type Vec3 } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { call } from "../../core/api";
import { Button, Dialog, Draft, Empty, Field, IconButton, type IconType, NumberInput, Segmented, Switch } from "../../ui";
import { select } from "../viewer/state";
import {
  activeStudy, change, faceOf, type Fixture, type FixtureKind, infoOf, install, type Kind, kindOf, KINDS, type Load, type LoadKind, look, margin, type ModelKind, partsOf, type Quality, refOf, type ResultInfo, show, solve, type Study,
  together, useFea, useShared,
} from "./state";
import { bucklingOf, type BucklingSummary, type ShapeInfo, type ShapesSummary, shapesOf, type Spot, type Summary, thermalOf, type ThermalSummary, warpOf, type WarpSummary } from "./result";
import "./fea.css";

const LOAD_ICON: Record<LoadKind, IconType> = { force: ArrowsDownUp, pressure: ArrowsIn, moment: ArrowClockwise, clamp: Nut, move: ArrowRight };
const FIX_ICON: Record<FixtureKind, IconType> = { fixed: Lock, slide: Path };

/** 3 cifras significativas, sin notación científica: 0,00454 · 18,8 · 1.240 */
export const sig = (v: number, n = 3) => num(v, v === 0 ? 0 : Math.max(0, Math.min(6, n - 1 - Math.floor(Math.log10(Math.abs(v))))));

function useStudy(): Study | null {
  const studies = useFea((s) => s.studies);
  return activeStudy(studies, useShared());
}

const usePickedFaces = () => useStore((s) => s.session?.selection.faces) as FaceRef[] | undefined ?? [];
/** Pieza elegida, o la de la primera cara elegida. */
const usePickedPart = () => useStore((s) => { const x = s.session?.selection, id = x?.faces[0]?.part ?? (x?.parts.length === 1 ? x.parts[0] : undefined); return id && s.document?.parts[id] ? id : null; });

// --- Estudio ----------------------------------------------------------------------------------

const create = (part: string) => change("fea.create_study", { part });

export function StudyActions() {
  const alone = useFea((s) => s.alone), several = useStore((s) => Object.keys(s.document?.parts ?? {}).length > 1);
  const study = useStudy(), part = usePickedPart(), name = useStore((s) => (part ? s.document?.parts[part]?.name : undefined));
  if (!study) return null;
  return (
    <>
      {several && <IconButton icon={SelectionIcon} pressed={alone} label={t("fea.alone")} onClick={() => useFea.setState({ alone: !alone })} />}
      <IconButton icon={Copy} label={t("fea.duplicate")} onClick={() => void change("fea.duplicate_study", { study: study.id })} />
      <IconButton icon={Trash} label={t("fea.delete")} onClick={() => void change("fea.delete_study", { study: study.id })} />
      <IconButton icon={Plus} label={name ? t("fea.newOf", { what: name }) : t("fea.new")} disabled={!part} onClick={() => void create(part!)} />
    </>
  );
}

export function StudyPanel() {
  const studies = useFea((s) => s.studies), loaded = useFea((s) => s.loaded);
  const study = useStudy(), part = usePickedPart(), doc = useStore((s) => s.document);
  if (!doc || !loaded) return null;
  if (!study) return (
    <Empty title={t("fea.none")}><p>{t("fea.noneHint")}</p>
      {part && <Button variant="primary" icon={Plus} onClick={() => void create(part)}>{t("fea.newOf", { what: doc.parts[part]!.name })}</Button>}</Empty>
  );
  const own = doc.materials[doc.parts[study.part]?.material ?? ""];
  const materials = Object.values(doc.materials).filter((m) => m.young).toSorted((a, b) => a.name.localeCompare(b.name));
  const update = (patch: object) => void change("fea.update_study", { study: study.id, ...patch });
  return (
    <>
      {studies.length > 1 && (
        <select name="study" className="ui-input" aria-label={t("fea.which")} value={study.id} onChange={(e) => { useFea.setState({ open: null }); const s = studies.find((x) => x.id === e.target.value)!; show({ study: s.id, result: s.results[0]?.result ?? null }); }}>
          {studies.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
      )}
      <Field label={t("fea.part")}>{(id) => <button id={id} type="button" className="fea-link" onClick={() => { select([study.part]); void getScene()?.fit([study.part]); }}>{study.part_name ?? "—"}</button>}</Field>
      <Field label={t("fea.material")} wide>{(id) => (
        <select id={id} className="ui-input" value={study.material ?? "part"} onChange={(e) => update({ material: e.target.value })}>
          <option value="part">{t("fea.ownMaterial", { what: own?.name ?? t("fea.noMaterial") })}</option>
          {materials.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
        </select>
      )}</Field>
      <Field label={t("fea.model")} hint={t("fea.modelHint")}>{(id) => (
        <select id={id} className="ui-input" value={study.model} onChange={(e) => update({ model: e.target.value as ModelKind })}>
          {(study.joined.length ? ["linear"] as const : ["linear", "plastic", "hyperelastic", "large"] as const).map((m) => <option key={m} value={m}>{t(`fea.model.${m}`)}</option>)}
        </select>
      )}</Field>
      <Field label={t("fea.gravity")} hint={t("fea.gravityHint")}>{(id) => <Switch id={id} checked={study.gravity !== null} onChange={(gravity) => update({ gravity })} />}</Field>
      <Joined study={study} doc={doc} picked={part} update={update} />
    </>
  );
}

/** Las piezas que la tocan y se calculan con ella. Se añade la que esté elegida en la vista. */
function Joined({ study, doc, picked, update }: { study: Study; doc: Doc; picked: string | null; update: (patch: object) => void }) {
  const more = picked && !partsOf(study).includes(picked) ? picked : null;
  if (Object.keys(doc.parts).length < 2) return null;
  return (
    <>
      {study.joined.length > 0 && <>
        <ul className="fea-items" aria-label={t("fea.joined")}>
          {study.joined.map((id) => <li key={id}><div className="fea-item fea-joined"><span className="fea-item-name">{doc.parts[id]?.name ?? id}</span>
            <IconButton icon={Trash} label={t("fea.remove", { what: doc.parts[id]?.name ?? id })} onClick={() => update({ joined: study.joined.filter((x) => x !== id) })} /></div></li>)}
        </ul>
        <Field label={t("fea.friction")} hint={t("fea.frictionHint")}>{(id) => <NumberInput id={id} value={study.friction} min={0} max={1.5} digits={2} step={0.05} onCommit={(friction) => update({ friction })} />}</Field>
      </>}
      {study.joined.length < 4 && (more ? <Button icon={Plus} onClick={() => update({ joined: [...study.joined, more], model: "linear" })}>{t("fea.join", { what: doc.parts[more]!.name })}</Button>
        : <p className="muted">{t("fea.joinHint")}</p>)}
    </>
  );
}

// --- Fijaciones y cargas ----------------------------------------------------------------------

const UNIT = { force: "N", pressure: "MPa", moment: "N·m", clamp: "N", move: "mm" } as const;
const WAYS = ["push", "pull", "-z", "z", "x", "-x", "y", "-y"] as const, AXES = ["z", "-z", "x", "-x", "y", "-y"] as const;

/** ¿Tienen todas las caras elegidas un «contra la cara» claro? Solo las planas. */
const flat = (doc: Doc, study: Study, refs: string[]) => refs.length > 0 && refs.every((ref) => {
  const { part, face } = faceOf(study, ref);
  return doc.geometries[doc.parts[part]?.geometry ?? ""]?.faces?.find((f) => f.id === face)?.kind === "plane";
});

const loadText = (l: Load) => `${sig(l.value)} ${UNIT[l.kind]}`;
const vector = (v: Vec3) => v.map((x) => num(x, 2)).join("; ");

function Extra({ load }: { load: Load }) {
  if (load.kind === "force" && load.value >= 1) return <small className="fea-extra">{t("fea.kilos", { n: num(load.value / 9.81, load.value < 100 ? 1 : 0) })}</small>;
  if (load.kind === "pressure") return <small className="fea-extra">{t("fea.bars", { n: num(load.value * 10, 2) })}</small>;
  return null;
}

/** Con el mapa de colores puesto no se pueden señalar caras. */
const useMapped = () => { const shared = useShared(); return useFea((s) => s.result !== null) && shared.visible !== false; };

function Item({ study, icon: Icon, item, tone, value, children }: { study: Study; icon: IconType; item: Fixture | Load; tone: string; value: string; children: ReactNode }) {
  const open = useFea((s) => s.open === item.id);
  const mapped = useMapped();
  const lost = item.faces.some((f) => study.lost_faces.includes(f));
  const picked = usePickedFaces().filter((f) => partsOf(study).includes(f.part)).map((f) => refOf(study, f));
  const isLoad = "value" in item;
  const other = picked.length > 0 && [...picked].sort().join() !== [...item.faces].sort().join();
  return (
    <li data-open={open || undefined}>
      <button type="button" className="fea-item" aria-expanded={open} onClick={() => {
        useFea.setState({ open: open ? null : item.id });
        if (!open && mapped) show({ visible: false });
        if (!open) select([], item.faces.filter((f) => !study.lost_faces.includes(f)).map((f) => faceOf(study, f)));
      }}>
        <span data-tone={tone}><Icon size={16} aria-hidden /></span><span className="fea-item-name" title={item.name}>{item.name}</span><span className="mono">{value}</span>
      </button>
      {lost && <p className="fea-warn">{t("fea.lost")}</p>}
      {open && (
        <div className="fea-edit">
          {children}
          <div className="fea-row">
            {other ? <Button icon={HandPointing} onClick={() => void change(isLoad ? "fea.set_load" : "fea.set_fixture", { study: study.id, [isLoad ? "load" : "fixture"]: item.id, faces: picked })}>{t("fea.useFaces")}</Button>
              : <small className="muted">{t("fea.faces", { n: item.faces.length })}</small>}
            <IconButton icon={Trash} label={t("fea.remove", { what: item.name })} onClick={() => { useFea.setState({ open: null }); void change("fea.remove_condition", { study: study.id, ids: [item.id] }); }} />
          </div>
        </div>
      )}
    </li>
  );
}

function FixtureItem({ study, f }: { study: Study; f: Fixture }) {
  return (
    <Item study={study} item={f} icon={FIX_ICON[f.kind]} tone="hold" value={t(`fea.${f.kind}`)}>
      <Segmented label={t("fea.fixtureKind")} value={f.kind} onChange={(kind) => void change("fea.set_fixture", { study: study.id, fixture: f.id, kind })}
        options={[{ value: "fixed", label: t("fea.fixed") }, { value: "slide", label: t("fea.slide") }]} />
      <small className="muted">{t(`fea.does.${f.kind}`)}</small>
    </Item>
  );
}

function LoadItem({ study, doc, l }: { study: Study; doc: Doc; l: Load }) {
  const edit = (patch: object) => void change("fea.set_load", { study: study.id, load: l.id, ...patch });
  const plane = flat(doc, study, l.faces), ways = l.kind === "moment" ? AXES : WAYS.filter((w) => plane || (w !== "push" && w !== "pull"));
  const kind = (next: LoadKind) => edit({ kind: next, value: next === "pressure" ? 0.1 : next === "moment" || next === "move" ? 1 : next === "clamp" ? 1000 : 10, ...(next === "force" || next === "move" ? { direction: plane ? "push" : "-z" } : next === "moment" ? { direction: "z" } : {}) });
  return (
    <Item study={study} item={l} icon={LOAD_ICON[l.kind]} tone="load" value={loadText(l)}>
      <Field label={t("fea.loadKind")}>{(id) => (
        <select id={id} className="ui-input" value={l.kind} onChange={(e) => kind(e.target.value as LoadKind)}>
          {(["force", "pressure", "moment", "clamp", "move"] as const).filter((k) => k !== "move" || !study.joined.length).map((k) => <option key={k} value={k}>{t(`fea.${k}`)}</option>)}
        </select>
      )}</Field>
      {(l.kind === "clamp" || l.kind === "move") && <small className="muted">{t(`fea.does.${l.kind}`)}</small>}
      <Field label={t("fea.value")}>{(id) => <NumberInput id={id} value={l.value} unit={UNIT[l.kind]} digits={4} step={l.kind === "force" ? 5 : l.kind === "clamp" ? 100 : 0.1} min={l.kind === "pressure" ? undefined : 1e-6} onCommit={(value) => value && edit({ value })} />}</Field>
      <Extra load={l} />
      {l.kind !== "pressure" && l.kind !== "clamp" && (
        <Field label={t(l.kind === "moment" ? "fea.axis" : "fea.direction")}>{(id) => (
          <select id={id} className="ui-input" value={l.way ?? ""} onChange={(e) => edit({ direction: e.target.value })}>
            {l.way === null && <option value="" disabled>{t("fea.way.custom", { what: vector(l.world_direction ?? [0, 0, 0]) })}</option>}
            {ways.map((w) => <option key={w} value={w}>{t(`fea.${l.kind === "moment" ? "around" : "way"}.${w}`)}</option>)}
          </select>
        )}</Field>
      )}
    </Item>
  );
}

export function ConditionsPanel() {
  const study = useStudy(), doc = useStore((s) => s.document), faces = usePickedFaces(), mapped = useMapped();
  if (!study || !doc) return null;
  const mine = faces.filter((f) => partsOf(study).includes(f.part)).map((f) => refOf(study, f)), foreign = faces.length > 0 && !mine.length;
  const add = async (name: string, params: object, key: "fixture" | "load") => {
    const r = await change<Record<string, { id: string }>>(name, { study: study.id, faces: mine, ...params });
    if (r) useFea.setState({ open: r[key]!.id });
  };
  return (
    <>
      {(study.fixtures.length > 0 || study.loads.length > 0) && (
        <ul className="fea-items">
          {study.fixtures.map((f) => <FixtureItem key={f.id} study={study} f={f} />)}
          {study.loads.map((l) => <LoadItem key={l.id} study={study} doc={doc} l={l} />)}
        </ul>
      )}
      {mapped ? <Button icon={HandPointing} onClick={() => show({ visible: false })}>{t("fea.unmap")}</Button> : (
        <>
          <div className="fea-add">
            <Button icon={Lock} disabled={!mine.length} onClick={() => void add("fea.set_fixture", { kind: "fixed" }, "fixture")}>{t("fea.hold")}</Button>
            <Button icon={ArrowsDownUp} disabled={!mine.length} onClick={() => void add("fea.set_load", { kind: "force", value: 10, direction: flat(doc, study, mine) ? "push" : "-z" }, "load")}>{t("fea.load")}</Button>
          </div>
          {study.joined.length > 0 && mine.length > 0 && <Button icon={Nut} onClick={() => void add("fea.set_load", { kind: "clamp", value: 1000 }, "load")}>{t("fea.tighten")}</Button>}
          <p className="muted" role="status">{foreign ? t("fea.otherPart", { what: study.part_name ?? "" }) : mine.length ? t("fea.picked", { n: mine.length }) : t("fea.pickHint")}</p>
        </>
      )}
    </>
  );
}

// --- Calcular ---------------------------------------------------------------------------------

function ToolsMissing() {
  const { tools, busy } = useFea();
  const [asking, setAsking] = useState(false);
  const d = tools!.download;
  return (
    <>
      <Empty title={t("fea.toolsNone")}><p>{t("fea.toolsHint")}</p>
        {d ? <Button icon={DownloadSimple} busy={busy} onClick={() => setAsking(true)}>{t(busy ? "fea.installing" : "fea.install")}</Button> : <p>{t("fea.toolsManual")}</p>}</Empty>
      {d && <Dialog open={asking} onClose={() => setAsking(false)} title={t("fea.installTitle", { g: d.gmsh, c: d.calculix })} actions={<>
        <Button onClick={() => setAsking(false)}>{t("ui.cancel")}</Button>
        <Button variant="primary" onClick={() => { setAsking(false); void install(); }}>{t("fea.install")}</Button>
      </>}><p className="muted">{t("fea.installBody", { mb: num(d.bytes / 1048576, 0), big: num(d.unpacked / 1048576, 0) })}</p></Dialog>}
    </>
  );
}

/** Qué simulación y qué pieza se ven. Lo mismo que hace la IA con fea.show. */
export function ViewPanel() {
  const results = useFea((s) => s.results), shared = useShared(), names = useStore((s) => s.document?.parts), study = useStudy();
  const kind = kindOf(results, shared), info = infoOf(results, shared), of = results.filter((r) => r.kind === kind);
  const parts = [...new Set(of.map((r) => r.part))], many = of.some((r) => r.batch), all = !!shared.all && !!info?.batch;
  return (
    <>
      <Field label={t("fea.kind")} wide>{(id) => (
        <select id={id} name="kind" className="ui-input" value={kind} onChange={(e) => void look({ kind: e.target.value as Kind })}>
          {KINDS.map((k) => <option key={k} value={k}>{t(`fea.kind.${k}`)}{results.some((r) => r.kind === k) ? "" : ` · ${t("fea.kindNone")}`}</option>)}
        </select>
      )}</Field>
      {info && parts.length > 0 && <Field label={t("fea.part")} wide>{(id) => (
        <select id={id} name="part" className="ui-input" value={all ? "" : info.part} onChange={(e) => { select([]); void look(e.target.value ? { part: e.target.value } : { all: true }); }}>
          {many && <option value="">{t("fea.allParts")}</option>}
          {parts.map((p) => <option key={p} value={p}>{names?.[p]?.name ?? p}</option>)}
        </select>
      )}</Field>}
      {info ? parts.length > 1 && <p className="muted">{t("fea.clickPart")}</p> : <p className="muted">{t(kind === "thermal" ? "fea.askHeat" : kind === "warp" ? "fea.askWarp" : study ? "fea.notYet" : "fea.askStudy")}</p>}
    </>
  );
}

export function SolvePanel() {
  const { tools, busy, quality, converge, results } = useFea();
  const study = useStudy(), kind = kindOf(results, useShared()), done = results.some((r) => r.kind === kind && r.study === study?.id);
  if (!tools || !study) return null;
  if (!tools.available) return <ToolsMissing />;
  if (kind === "thermal" || kind === "warp") return <p className="muted">{t(kind === "warp" ? "fea.askWarp" : "fea.askHeat")}</p>;
  // Una pieza vibra sin que nadie la empuje: ahí sobran las cargas.
  const missing = kind === "modes" ? study.missing.filter((m) => m !== "Falta una carga.") : study.missing;
  return (
    <>
      <div className="fea-quality"><span className="ui-field-label">{t("fea.quality")}</span><Segmented<Quality> label={t("fea.quality")} value={quality} onChange={(q) => useFea.setState({ quality: q })}
        options={(["draft", "normal", "fine"] as const).map((q) => ({ value: q, label: t(`fea.${q}`) }))} /></div>
      {kind === "stress" && <Field label={t("fea.converge")} hint={t("fea.convergeHint")}>{(id) => <Switch id={id} checked={converge} onChange={(c) => useFea.setState({ converge: c })} />}</Field>}
      {missing.length > 0 && <div className="fea-missing"><p>{t("fea.missing")}</p><ul>{missing.map((m) => <li key={m}>{m}</li>)}</ul></div>}
      <Button variant="primary" icon={Play} busy={busy} disabled={missing.length > 0} onClick={() => void solve(study.id, kind)}>{t(busy ? "fea.solving" : done ? "fea.solveAgain" : "fea.solve")}</Button>
    </>
  );
}

// --- Resultado --------------------------------------------------------------------------------

export function ResultActions() {
  const r = useFea((s) => s.result), shared = useShared();
  if (!r) return null;
  const on = shared.visible !== false;
  return <>{r.summary.draft && <Draft />}<IconButton icon={on ? Eye : EyeSlash} pressed={on} label={t(on ? "fea.hide" : "fea.showMap")} onClick={() => show({ visible: !on })} /></>;
}

/** Encuadra el punto y enseña el campo del que se habla. */
function goTo(part: string, spot: Spot, field: "von_mises" | "displacement" | "layers" | "temperature" | "lift") {
  show({ field, visible: true });
  const scene = getScene(), object = scene?.partObject(part);
  if (!scene || !object) return;
  const at = object.localToWorld(object.position.clone().fromArray(spot.point)), cam = scene.camera(), eye = at.clone().fromArray(cam.position!), look = at.clone().fromArray(cam.target!);
  const away = eye.sub(look).multiplyScalar(0.55);
  void scene.flyTo({ target: at.toArray(), position: at.clone().add(away).toArray() });
}

const Figure = ({ label, value, unit, onClick, tip, note }: { label: string; value: string; unit: string; onClick?: () => void; tip?: string; note?: string }) => (
  <div><dt>{label}</dt><dd>{note && <small>{note} </small>}<b className="mono">{value}</b> <small>{unit}</small>{onClick && <IconButton icon={Crosshair} size={14} label={tip!} onClick={onClick} />}</dd></div>
);

/** La respuesta primero: qué pasa con la carga, y el número que lo dice. Nunca dice que algo es seguro. */
function Verdict() {
  const s = useFea((x) => x.result)!.summary, p = s.plastic, factor = s.factor_away ?? s.factor;
  const say = (bad: boolean, figure: string | null, title: string, note: string) => (
    <div className="fea-verdict" data-level={bad ? "bad" : undefined}>
      {figure ? <b className="mono">{figure}</b> : <WarningOctagon size={18} weight="fill" aria-hidden />}
      <div><strong>{title}</strong><small>{note}</small></div>
    </div>
  );
  if (p?.collapse_percent) return say(true, null, t("fea.fails"), t("fea.collapse", { n: num(p.collapse_percent, 0) }));
  if (p && p.max_strain_percent > 0.01) return say(true, null, t("fea.partial"), t("fea.partialNote", { mm: sig(p.permanent_mm ?? 0) }));
  if (factor === null) return <p className="muted">{t("fea.factorNone")}</p>;
  // Un factor de miles no dice que la pieza aguante, sino que la carga puesta no es la de verdad.
  const huge = factor > 100, figure = huge ? "> 100" : sig(factor), edge = s.factor !== null && s.factor < factor * 0.95 ? `. ${t("fea.factorEdge", { n: sig(s.factor) })}` : "";
  const about = (key: string) => `${t(key)}${edge}${huge ? `. ${t("fea.factorHuge")}` : ""}`;
  if (s.strength.basis === "ultimate") return say(factor < 1, figure, t(factor < 1 ? "fea.breaks" : "fea.belowBreak"), about("fea.factorUltimate"));
  return say(factor < 1, figure, t(factor < 1 ? "fea.over" : "fea.below"), about("fea.factorYield"));
}

const Fold = ({ title, children, open }: { title: string; children: ReactNode; open?: boolean }) => <details className="fea-fold" open={open}><summary>{title}</summary>{children}</details>;

/** En la vista sencilla manda el veredicto: las cifras esperan en «Detalles». */
function Figures({ children }: { children: ReactNode }) {
  return useStore((s) => s.ui.advanced) ? <>{children}</> : <Fold title={t("shell.details")}>{children}</Fold>;
}

/** Las formas de un resultado, para verlas una a una en la escena. */
function ShapeList({ infos, words, marked }: { infos: ShapeInfo[]; words: { direction_text: string }[]; marked?: Set<number> }) {
  const shared = useShared(), chosen = shared.visible === false ? 0 : Math.min(shared.shape ?? 1, infos.length);
  return (
    <ol className="fea-items" aria-label={t("fea.shape")}>
      {infos.map((x, i) => (
        <li key={x.title} data-open={chosen === i + 1 || undefined}>
          <button type="button" className="fea-item" aria-pressed={chosen === i + 1} onClick={() => show({ shape: i + 1, visible: true })}>
            {marked?.has(i + 1) && <span><Warning size={14} weight="fill" aria-label={t("fea.shaken")} /></span>}
            <span className="fea-item-name">{i + 1} · {words[i]?.direction_text ?? x.title}</span><span className="mono">{x.unit === "×" ? `× ${sig(x.value)}` : `${sig(x.value)} ${x.unit}`}</span>
          </button>
        </li>
      ))}
    </ol>
  );
}

/** Pandeo: con cuántas veces la carga se dobla, y si antes cede el material. */
function Buckling({ s, infos }: { s: BucklingSummary; infos: ShapeInfo[] }) {
  if (s.load_factor === null) return <div className="fea-verdict"><div><strong>{t("fea.noBend")}</strong><small>{t("fea.noBendNote")}</small></div></div>;
  const first = Math.min(s.load_factor, s.material_factor ?? Infinity), bends = s.governs === "buckling";
  return (
    <>
      <div className="fea-verdict" data-level={first < 1 ? "bad" : undefined}>
        <b className="mono">× {sig(s.load_factor)}</b>
        <div><strong>{t(first < 1 ? (bends ? "fea.bends" : "fea.yieldsFirst") : bends ? "fea.bendsFirst" : "fea.yieldsFirst")}</strong><small>{t("fea.bendsAt", { n: sig(s.load_n ?? 0) })}</small></div>
      </div>
      {s.material_factor !== null && <dl className="fea-figures"><Figure label={t("fea.materialFactor")} value={`× ${sig(s.material_factor)}`} unit="" /></dl>}
      <ShapeList infos={infos} words={s.modes} />
    </>
  );
}

/** Calor: hasta dónde llega, si algo se ablanda y, con la pieza sujeta, qué tensión pone. */
function Heat({ s }: { s: ThermalSummary }) {
  const factor = s.factor_away ?? s.factor, soft = s.softening.exceeded, past = factor !== null && factor < 1;
  return (
    <>
      <div className="fea-verdict" data-level={soft || past ? "bad" : undefined}>
        <b className="mono">{num(s.max_temperature.value, 0)}<small> °C</small></b>
        <div><strong>{t(soft ? "fea.softens" : past ? "fea.over" : "fea.belowSoft")}</strong>
          <small>{t(soft ? "fea.softensNote" : "fea.softAt", { p: num(s.softening.volume_percent, 0), n: num(s.softening.temperature, 0) })}</small></div>
      </div>
      <Figures>
        <dl className="fea-figures">
          <Figure label={t("fea.hottest")} value={num(s.max_temperature.value, 1)} unit="°C" tip={t("fea.goHot")} onClick={() => goTo(s.part, s.max_temperature, "temperature")} />
          <Figure label={t("fea.coldest")} value={num(s.min_temperature.value, 1)} unit="°C" tip={t("fea.goCold")} onClick={() => goTo(s.part, s.min_temperature, "temperature")} />
          {s.expansion && <Figure label={t("fea.grows")} value={sig(s.expansion.value)} unit="mm" />}
          {s.max_von_mises && <Figure label={t(s.max_away ? "fea.stressAway" : "fea.stress")} value={sig((s.max_away ?? s.max_von_mises).value)} unit="MPa" tip={t("fea.goMax")} onClick={() => goTo(s.part, (s.max_away ?? s.max_von_mises)!, "von_mises")} />}
          {factor !== null && <Figure label={t("fea.factorYield")} value={sig(factor)} unit="" />}
          {s.heat.map((h) => <Figure key={h.index} label={`${t(`fea.heat.${h.kind}`)}: ${t(h.heat_w < 0 ? "fea.heatOut" : "fea.heatIn")}`} value={sig(Math.abs(h.heat_w))} unit="W" />)}
        </dl>
      </Figures>
    </>
  );
}

/** Deformación al imprimir: cuánto se curva, y de dónde sale ese número. */
function Warp({ s }: { s: WarpSummary }) {
  const blind = s.calibration.blind_error_percent, bent = s.compensation;
  return (
    <>
      <div className="fea-verdict">
        <b className="mono">{sig(bent ? bent.likely_mm : s.warp_mm)}<small> mm</small></b>
        <div><strong>{t(!bent ? "fea.warps" : bent.base === "flat" ? "fea.warpLeftTop" : "fea.warpLeft")}</strong>
          <small>{bent && `${t(bent.base === "flat" ? "fea.warpFlat" : "fea.warpSupports")} `}{t(`fea.warp.${s.basis}`, { n: s.calibration.pieces })}</small></div>
      </div>
      <dl className="fea-figures">
        {bent && <Figure label={t("fea.warpBefore")} value={sig(bent.before_mm)} unit="mm" />}
        {bent && <Figure label={t("fea.warpLikely")} value={sig(bent.left_mm)} unit="mm" />}
        <Figure label={t("fea.warpTop")} value={sig(s.worst.value)} unit="mm" tip={t("fea.goMove")} onClick={() => goTo(s.part, s.worst, "lift")} />
        <Figure label={t("fea.warpPull")} value="" unit="" tip={t("fea.goPull")} onClick={() => goTo(s.part, s.bed_pull, "lift")} />
        <Figure label={`${s.material_name}, ${t("fea.warpAir")}`} value={num(s.air, 0)} unit="°C" />
        {blind !== undefined && <Figure label={t("fea.warpBlind")} value={num(blind, 0)} unit="%" />}
      </dl>
      {s.air_from && s.air_from.from !== "given" && <p className="muted">{s.air_from.why}</p>}
    </>
  );
}

/** Vibraciones: la primera arriba, y la lista para verlas una a una en la escena. */
function Shapes({ s, infos }: { s: ShapesSummary; infos: ShapeInfo[] }) {
  const hit = new Set([...s.crossings, ...s.resonances].map((x) => x.mode));
  return (
    <>
      <div className="fea-verdict" data-level={hit.size ? "bad" : undefined}>
        <b className="mono">{sig(s.first_mode_hz)}<small> Hz</small></b>
        <div><strong>{t(hit.size ? "fea.shaken" : "fea.firstMode")}</strong><small>{t(hit.size ? "fea.shakenNote" : s.free ? "fea.freeNote" : "fea.firstModeNote")}</small></div>
      </div>
      <ShapeList infos={infos} words={s.modes} marked={hit} />
    </>
  );
}

/** Lo que pasa donde se tocan: si aguanta, desliza o se abre, y cuánto se aprieta. */
function Pairs({ joined }: { joined: NonNullable<Summary["joined"]> }) {
  const bad = joined.escapes.length > 0 || joined.pairs.some((p) => p.state === "slips");
  return (
    <>
      <div className="fea-verdict" data-level={bad ? "bad" : undefined}><div>
        <strong>{t(joined.escapes.length ? "fea.escapes" : bad ? "fea.slips" : joined.pairs.some((p) => p.state === "near") ? "fea.near" : "fea.holds", { what: joined.escapes.join(", ") })}</strong>
        <small>{t("fea.pairsNote", { n: num(joined.friction, 2) })}</small></div></div>
      {joined.pairs.map((p) => (
        <Fold key={p.a + p.b} title={`${p.names[0]} · ${p.names[1]}: ${t(`fea.pair.${p.state}`)}`}>
          <dl className="fea-figures">
            <Figure label={t("fea.squeeze")} value={sig(p.normal_n)} unit="N" />
            <Figure label={t("fea.sideways")} value={sig(p.shear_n)} unit="N" />
            {p.friction_used_percent !== null && <Figure label={t("fea.used")} value={num(p.friction_used_percent, 0)} unit="%" />}
            <Figure label={t("fea.contact")} value={sig(p.pressure_mpa)} unit="MPa" />
          </dl>
        </Fold>
      ))}
    </>
  );
}

/** Cuánto se dobla y con qué fuerza. La línea es la curva calculada; el tramo rojo, pasado su límite. */
function Flex({ flex }: { flex: NonNullable<Summary["flex"]> }) {
  const w = 220, h = 84, top = Math.max(...flex.curve.map((p) => p[1]), 1e-9), far = Math.max(flex.reach_mm, 1e-9);
  const line = flex.curve.map(([x, y]) => `${(x / far) * w},${h - (y / top) * (h - 6)}`).join(" "), limit = flex.limit_percent;
  return (
    <>
      <figure className="fea-curve">
        <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={t("fea.curve", { mm: sig(flex.reach_mm), n: sig(flex.force_n) })}>
          {limit !== null && <rect x={(limit / 100) * w} y={0} width={w - (limit / 100) * w} height={h} />}
          <polyline points={line} />
        </svg>
        <figcaption><span>0</span><span>{sig(flex.reach_mm)} mm · {sig(flex.force_n)} N</span></figcaption>
      </figure>
      {limit !== null && <p className="fea-warn"><Warning size={14} weight="fill" aria-hidden />{t("fea.pastAt", { mm: sig((flex.reach_mm * limit) / 100) })}</p>}
      <dl className="fea-figures">
        {flex.stiffness_n_mm !== null && <Figure label={t("fea.stiffness")} value={sig(flex.stiffness_n_mm)} unit="N/mm" />}
        {flex.max_strain_percent !== null && <Figure label={t("fea.stretch")} value={sig(flex.max_strain_percent)} unit="%" />}
      </dl>
    </>
  );
}

interface FatigueOut { text: string; governs: "plane" | "layers"; stress_mpa: number; notes: string[]; warning: string; sources: string[] }
/** Cuántas veces aguanta, a ojo. Sin curvas de ese plástico, lo dice. */
function Fatigue({ result }: { result: string }) {
  const [cycle, setCycle] = useState<"release" | "reverse">("release"), [open, setOpen] = useState(false), [out, setOut] = useState<FatigueOut | string | null>(null);
  useEffect(() => {
    if (!open) return;
    let live = true;
    setOut(null);
    call<{ fatigue: FatigueOut }>("fea.get_result", { result, cycle }, { quiet: true }).then((r) => { if (live) setOut(r.result.fatigue); }, (e: Error) => { if (live) setOut(e.message); });
    return () => { live = false; };
  }, [open, cycle, result]);
  return (
    <details className="fea-fold" onToggle={(e) => setOpen(e.currentTarget.open)}><summary>{t("fea.fatigue")}</summary>
      <div className="fea-fatigue">
        <Segmented label={t("fea.cycle")} value={cycle} onChange={setCycle} options={(["release", "reverse"] as const).map((k) => ({ value: k, label: t(`fea.cycle.${k}`) }))} />
        {typeof out === "string" ? <p>{out}</p> : out && <>
          <div className="fea-verdict"><div><strong>{t("fea.times", { n: out.text })}</strong><small>{t(out.governs === "layers" ? "fea.byLayers" : "fea.byPlane", { n: sig(out.stress_mpa) })}</small></div><Draft /></div>
          <p>{out.warning}</p><ul>{out.notes.map((n) => <li key={n}>{n}</li>)}</ul>
        </>}
      </div>
    </details>
  );
}

/** Todas las piezas de un movimiento, de la más débil a la que va más sobrada. */
function Every({ rows }: { rows: ResultInfo[] }) {
  const names = useStore((s) => s.document?.parts), past = rows.filter((r) => (margin(r) ?? 1) < 1).length;
  const joined = useFea((s) => s.result)?.summary.joined;
  return (
    <>
      {joined && <Pairs joined={joined} />}
      <div className="fea-verdict" data-level={past ? "bad" : undefined}>
        <b className="mono">{past || sig(margin(rows[0]!) ?? 0)}</b>
        <div><strong>{t(past ? "fea.pastLimit" : "fea.below", { n: past })}</strong><small>{t(past ? (joined ? "fea.pastJoined" : "fea.pastOf") : "fea.lowest", { n: rows.length })}</small></div>
      </div>
      <ol className="fea-items" aria-label={t("fea.allParts")}>
        {rows.map((r) => (
          <li key={r.result}>
            <button type="button" className="fea-item" onClick={() => { select([]); void look({ part: r.part }); }}>
              {(margin(r) ?? 1) < 1 && <span><Warning size={14} weight="fill" aria-label={t("fea.over")} /></span>}
              <span className="fea-item-name">{names?.[r.part]?.name ?? r.part}</span><span className="mono">{margin(r) === null ? "—" : sig(margin(r)!)}</span>
            </button>
          </li>
        ))}
      </ol>
      <p className="muted">{t("fea.factorMeans")}</p>
      <p className="muted">{t("fea.estimate")}</p>
    </>
  );
}

export function ResultPanel() {
  const shared = useShared(), results = useFea((s) => s.results), rows = together(results, shared);
  return shared.all && rows.length > 1 ? <Every rows={rows} /> : <Single />;
}

function Single() {
  const r = useFea((s) => s.result), awaited = useFea((s) => s.awaited), results = useFea((s) => s.results), foot = useRef<HTMLParagraphElement>(null);
  // El botón de calcular queda encima: al terminar, lo que se quería ver estaría fuera de la vista.
  useEffect(() => {
    if (!r || awaited !== r.id) return;
    useFea.setState({ awaited: null });
    const box = foot.current?.closest(".ui-section"), side = box?.parentElement;
    // Solo se desplaza el panel: scrollIntoView movería también la ventana si falta sitio debajo.
    if (box && side) side.scrollBy({ top: box.getBoundingClientRect().top - side.getBoundingClientRect().top, behavior: reducedMotion() ? "auto" : "smooth" });
  }, [r, awaited]);
  if (!r) return null;
  const s = r.summary, shapes = shapesOf(r), bends = bucklingOf(r), hot = thermalOf(r), bent = warpOf(r), info = results.find((x) => x.result === r.id), list = results.filter((x) => x.part === info?.part && x.kind === info.kind);
  const label = (id: string) => { const x = list.find((y) => y.result === id)!; return `${new Date(x.created * 1000).toLocaleTimeString(document.documentElement.lang || "es", { hour: "2-digit", minute: "2-digit" })} · ${x.material_name} · ${x.kind === "warp" ? `${sig(x.warp_mm ?? 0)} mm` : x.kind === "thermal" ? `${num(x.max_temperature ?? 0, 0)} °C` : x.kind === "buckling" ? (x.load_factor ? `× ${sig(x.load_factor)}` : t("fea.noBend")) : x.first_mode_hz ? `${sig(x.first_mode_hz)} Hz` : `${sig(x.max_von_mises ?? 0)} MPa`}${x.stale ? ` · ${t("fea.staleShort")}` : ""}`; };
  const strength = shapes || bends || hot || bent ? null : s.strength.basis === "yield" ? s.strength.yield : s.strength.basis === "ultimate" ? s.strength.ultimate : null;
  return (
    <>
      {info && (
        <div className="fea-row">
          {list.length > 1 ? <select name="result" className="ui-input" aria-label={t("fea.runs")} value={r.id} onChange={(e) => show({ result: e.target.value })}>{list.map((x) => <option key={x.result} value={x.result}>{label(x.result)}</option>)}</select>
            : <small className="muted">{label(r.id)}</small>}
          <IconButton icon={Trash} label={t("fea.deleteResult")} onClick={() => void change("fea.delete_result", { result: r.id })} />
        </div>
      )}
      {info?.stale && <p className="fea-warn"><Warning size={14} weight="fill" aria-hidden />{t("fea.stale", { why: info.stale_reason ?? "" })}</p>}
      {shapes ? <Shapes s={shapes} infos={r.shapes ?? []} /> : bends ? <Buckling s={bends} infos={r.shapes ?? []} /> : hot ? <Heat s={hot} /> : bent ? <Warp s={bent} /> : <><Verdict />
      {s.flex && <Flex flex={s.flex} />}
      {s.joined && <Pairs joined={s.joined} />}
      <Figures>
      <dl className="fea-figures">
        {s.max_away ? (
          <>
            <Figure label={t("fea.stressAway")} value={sig(s.max_away.value)} unit="MPa" tip={t("fea.goMax")} onClick={() => goTo(s.part, s.max_away!, "von_mises")} />
            <Figure label={t("fea.stress")} value={sig(s.max_von_mises.value)} unit="MPa" tip={t("fea.goMax")} onClick={() => goTo(s.part, s.max_von_mises, "von_mises")} />
          </>
        ) : <Figure label={t("fea.stress")} value={sig(s.max_von_mises.value)} unit="MPa" tip={t("fea.goMax")} onClick={() => goTo(s.part, s.max_von_mises, "von_mises")} />}
        {strength && <Figure label={t(s.strength.basis === "yield" ? "fea.yield" : "fea.ultimate")} value={sig(strength)} unit="MPa" />}
        <Figure label={t("fea.moves")} value={sig(s.max_displacement.value)} unit="mm" tip={t("fea.goMove")} onClick={() => goTo(s.part, s.max_displacement, "displacement")} />
        {s.max_stretch_percent !== null && <Figure label={t("fea.stretch")} value={sig(s.max_stretch_percent)} unit="%" />}
        {s.plastic && <Figure label={t("fea.plasticStrain")} value={sig(s.plastic.max_strain_percent)} unit="%" />}
        {s.plastic?.permanent_mm != null && <Figure label={t("fea.permanent")} value={sig(s.plastic.permanent_mm)} unit="mm" />}
        {s.layers && <Figure label={t("fea.layersMax")} value={sig(s.layers.max_tension.value)} unit="MPa" tip={t("fea.goMax")} onClick={() => goTo(s.part, s.layers!.max_tension, "layers")} />}
      </dl>
      </Figures></>}
      {s.warnings.length > 0 && <ul className="fea-warnings" aria-label={t("fea.warnings")}>{s.warnings.map((w) => <li key={w}><Warning size={14} weight="fill" aria-hidden /><span>{w}</span></li>)}</ul>}
      {s.convergence?.settled && <p className="muted">{s.convergence.message}</p>}
      {!shapes && !bends && !hot && !bent && <Fatigue key={r.id} result={r.id} />}
      <Fold title={t("fea.test")}><p>{s.physical_test}</p></Fold>
      {!shapes && !bends && !hot && !bent && <Fold title={t("fea.reactions")}>
        <dl className="fea-figures">{s.reactions.map((x, i) => <Figure key={x.fixture ?? i} label={x.name} value={sig(x.magnitude)} unit="N" />)}</dl>
        {s.equilibrium_error_percent !== null && <p>{t("fea.balance", { n: num(s.equilibrium_error_percent, 2) })}</p>}
      </Fold>}
      <Fold title={t("fea.assumptions")}><ul>{s.assumptions.map((a) => <li key={a}>{a}</li>)}</ul><p>{t("fea.meshInfo", { e: num(s.mesh.elements, 0), n: num(s.mesh.nodes, 0), s: num(s.seconds, 0) })}</p></Fold>
      <p ref={foot} className="muted">{t("fea.estimate")}</p>
    </>
  );
}
