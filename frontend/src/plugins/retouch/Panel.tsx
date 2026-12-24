/** Panel Retocar, en Ensamblar: cambia según lo que esté elegido (pieza, agujero, cara plana o varias caras) y siempre enseña antes de aplicar. */
import { ArrowsClockwise, Copy, DownloadSimple, Plus, Trash } from "@phosphor-icons/react";
import { type ReactNode, useEffect, useState } from "react";
import { run } from "../../core/api";
import type { FaceRef } from "../../core/contract.gen";
import { num, t } from "../../core/i18n";
import { getScene, type Vec3 } from "../../core/scene";
import { useStore } from "../../core/store";
import { Button, Field, IconButton, NumberInput, Segmented, Slider, Switch } from "../../ui";
import { select } from "../viewer/state";
import { mesh, worldBox } from "./Stage";
import { apply, applySplit, drop, type Hole, noteOf, prepare, retouched, spot, type Step, subject, useRetouch } from "./state";

const AXES = ["X", "Y", "Z"] as const, SCREWS = ["M2", "M2.5", "M3", "M4", "M5", "M6", "M8", "M10", "M12"], FREE = "free";
const mm = (v: number) => `${num(v, 2)} mm`;
const Head = ({ children }: { children: ReactNode }) => <h4 className="retouch-head">{children}</h4>;

function useHoles(part: string, geometry: string) {
  const [got, setGot] = useState<{ key: string; holes: Hole[] } | null>(null), key = `${part}/${geometry}`;
  useEffect(() => {
    let live = true;
    void run<{ holes: Hole[] }>("shape.holes", { part }, { quiet: true }).then((r) => { if (live && r) setGot({ key, holes: r.holes }); });
    return () => { live = false; };
  }, [key]);
  return got?.key === key ? got.holes : null;
}

function HoleEdit({ part, step }: { part: string; step: Step & { diameter: number } }) {
  const draft = useRetouch((s) => s.draft), d = draft?.command === "shape.edit_hole" ? draft.params as { diameter?: number; move?: Vec3; fill?: boolean } : {};
  const go = (what: object) => prepare({ command: "shape.edit_hole", params: { part, face: step.face, ...what } });
  const move = d.move ?? [0, 0, 0];
  return <>
    <Field label={t("retouch.diameter")}>{(id) => <NumberInput id={id} unit="mm" min={0.1} max={2000} step={0.5} value={d.diameter ?? step.diameter} onCommit={(v) => (v === step.diameter ? drop() : go({ diameter: v }))} />}</Field>
    <div className="ui-field" data-wide><span>{t("retouch.move")}</span><span className="retouch-xyz">{AXES.map((a, i) => (
      <NumberInput key={a} aria-label={`${t("retouch.move")} ${a}`} unit="mm" step={1} value={move[i] || null} empty={a} onCommit={(v) => { const m = [...move]; m[i] = v; if (m.some((x) => x)) go({ move: m }); else drop(); }} />
    ))}</span></div>
    <div className="retouch-row"><Button icon={Trash} pressed={!!d.fill} onClick={() => (d.fill ? drop() : go({ fill: true }))}>{t("retouch.fill")}</Button></div>
  </>;
}

function NewHole({ part, face }: { part: string; face: string }) {
  const draft = useRetouch((s) => s.draft), d = draft?.command === "shape.add_hole" ? draft.params as { part: string; screw?: string; diameter?: number; head?: string; depth?: number } : null;
  const go = (what: object) => {
    const next: Record<string, unknown> = { part, face, at: spot(part, face), screw: "M3", ...d, ...what };
    for (const k in next) if (next[k] === undefined) delete next[k];
    prepare({ command: "shape.add_hole", params: next as { part: string } });
  };
  if (!d) return <div className="retouch-row"><Button icon={Plus} onClick={() => go({})}>{t("retouch.addHole")}</Button></div>;
  return <>
    <Head>{t("retouch.addHole")}</Head>
    <Field label={t("retouch.for")}>{(id) => (
      <select id={id} className="ui-input" value={d.screw ?? FREE} onChange={(e) => go(e.target.value === FREE ? { screw: undefined, diameter: 5, head: undefined } : { screw: e.target.value, diameter: undefined })}>
        {SCREWS.map((s) => <option key={s}>{s}</option>)}<option value={FREE}>{t("retouch.free")}</option>
      </select>
    )}</Field>
    {d.screw ? <Field label={t("retouch.head")}>{(id) => (
      <select id={id} className="ui-input" value={d.head ?? "none"} onChange={(e) => go({ head: e.target.value })}>{["none", "counterbore", "countersink"].map((h) => <option key={h} value={h}>{t(`retouch.${h}`)}</option>)}</select>
    )}</Field> : <Field label={t("retouch.diameter")}>{(id) => <NumberInput id={id} unit="mm" min={0.1} max={2000} step={0.5} value={d.diameter ?? 5} onCommit={(v) => go({ diameter: v })} />}</Field>}
    <Field label={t("retouch.depth")}>{(id) => <NumberInput id={id} unit="mm" min={0} max={5000} step={1} value={d.depth ?? null} empty={t("retouch.all")} onCommit={(v) => go({ depth: v || undefined })} />}</Field>
    <small className="muted">{t("retouch.click")}</small>
  </>;
}

function Edges({ part, faces }: { part: string; faces: string[] }) {
  const draft = useRetouch((s) => s.draft), mine = draft?.command === "shape.round_edges" ? draft.params as { size?: number; chamfer?: boolean } : null;
  const [kind, setKind] = useState<"round" | "chamfer">("round");
  const go = (size: number, k = kind) => (size ? prepare({ command: "shape.round_edges", params: { part, faces, size, chamfer: k === "chamfer" } }) : drop());
  return <>
    <Head>{t(faces.length > 1 ? "retouch.shared" : "retouch.edge")}</Head>
    <Segmented label={t(faces.length > 1 ? "retouch.shared" : "retouch.edge")} value={kind} options={(["round", "chamfer"] as const).map((v) => ({ value: v, label: t(`retouch.${v}`) }))} onChange={(k) => { setKind(k); if (mine?.size) go(mine.size, k); }} />
    <Field label={t("retouch.size")}>{(id) => <NumberInput id={id} unit="mm" min={0} max={1000} step={0.5} value={mine?.size ?? null} empty="0" onCommit={(v) => go(v)} />}</Field>
  </>;
}

function FlatFace({ part, face }: { part: string; face: string }) {
  const draft = useRetouch((s) => s.draft), by = draft?.command === "shape.move_face" ? draft.params.distance as number : null, placing = draft?.command === "shape.add_hole";
  return <>
    {!placing && <Field label={t("retouch.face")} hint={t("retouch.faceHint")}>{(id) => <NumberInput id={id} unit="mm" min={-1000} max={1000} step={1} value={by} empty="0" onCommit={(v) => (v ? prepare({ command: "shape.move_face", params: { part, face, distance: v } }) : drop())} />}</Field>}
    <NewHole part={part} face={face} />
    {!placing && <Edges part={part} faces={[face]} />}
  </>;
}

function Split({ part }: { part: string }) {
  const { cut, working } = useRetouch(), [pins, setPins] = useState(2), store = useStore((s) => s.document), box = cut && store ? worldBox(useStore.getState(), part) : null;
  const open = () => {
    const b = worldBox(useStore.getState(), part);
    if (!b) return;
    const size = b[1].clone().sub(b[0]).toArray();
    drop();
    useRetouch.setState({ cut: { axis: size.indexOf(Math.max(...size)) as 0 | 1 | 2, at: 0.5 } });
  };
  if (!cut || !box) return <div className="retouch-row"><Button onClick={open}>{t("retouch.split")}</Button></div>;
  const lo = box[0].getComponent(cut.axis), size = box[1].getComponent(cut.axis) - lo, set = (x: Partial<typeof cut>) => useRetouch.setState({ cut: { ...cut, ...x } });
  const go = () => {
    const normal = [0, 0, 0], at = box[0].clone().add(box[1]).multiplyScalar(0.5).setComponent(cut.axis, lo + size * cut.at).toArray();
    normal[cut.axis] = 1;
    void applySplit({ part, normal, at, pins });
  };
  return <>
    <Head>{t("retouch.split")}</Head>
    <Field label={t("retouch.axis")}>{() => <Segmented label={t("retouch.axis")} value={AXES[cut.axis]} options={AXES.map((a) => ({ value: a, label: a }))} onChange={(a) => set({ axis: AXES.indexOf(a) as 0 | 1 | 2, at: 0.5 })} />}</Field>
    <Slider label={t("retouch.place")} value={cut.at} min={0.02} max={0.98} onChange={(at) => set({ at })} format={(v) => `${mm(size * v)} + ${mm(size * (1 - v))}`} />
    <Field label={t("retouch.pins")}>{(id) => <NumberInput id={id} min={0} max={6} digits={0} value={pins} onCommit={(v) => setPins(Math.round(v))} />}</Field>
    <div className="retouch-row"><Button variant="primary" busy={working} onClick={go}>{t("retouch.doSplit")}</Button><Button variant="ghost" onClick={drop}>{t("retouch.cancel")}</Button></div>
  </>;
}

/** Cómo quedaría, y la decisión. */
function Outcome() {
  const { draft, result: r, error, working, equal, before } = useRetouch();
  if (!draft) return null;
  const size = (v: Vec3) => v.map((x) => num(x, 2)).join(" × "), same = r && size(r.size_before) === size(r.size_after), others = r?.equal_parts?.length ?? 0;
  return (
    <div className="retouch-result" aria-live="polite" data-busy={working || undefined}>
      {error ? <p className="retouch-warn"><strong>{error.message}</strong>{error.hint && <small>{error.hint}</small>}</p> : !r ? <p className="muted">{t("retouch.working")}</p> : <>
        <p>{r.change}</p>
        {!same && <p className="muted retouch-size">{t("retouch.measures")} <s className="mono">{size(r.size_before)}</s> <span className="mono">{size(r.size_after)}</span> mm</p>}
        {r.warnings.filter((_, i) => !others || i < r.warnings.length - 1).map((w) => <p key={w} className="retouch-warn">{w}</p>)}
        {others > 0 && <Field label={t("retouch.equal", { n: others })}>{(id) => <Switch id={id} checked={equal} onChange={(v) => useRetouch.setState({ equal: v })} />}</Field>}
        <Segmented label={t("retouch.compare")} value={before ? "before" : "after"} options={(["before", "after"] as const).map((v) => ({ value: v, label: t(`retouch.${v}`) }))} onChange={(v) => useRetouch.setState({ before: v === "before" })} />
      </>}
      <div className="retouch-row">{!error && <Button variant="primary" busy={working} disabled={!r} onClick={apply}>{t("retouch.apply")}</Button>}<Button variant="ghost" onClick={drop}>{t("retouch.cancel")}</Button></div>
    </div>
  );
}

function List({ part, name }: { part: string; name: string }) {
  const note = useStore((s) => noteOf(s.document, part)), before = useRetouch((s) => s.before), toast = useStore((s) => s.toast), [busy, setBusy] = useState(false);
  const stl = useStore((s) => s.document!.geometries[s.document!.parts[part]!.geometry]?.source === "mesh");
  if (!note) return null;
  const again = async () => {
    const r = await run<{ skipped: { change: string; reason: string }[] }>("shape.reapply", { part });
    if (r) toast(r.skipped.length ? { kind: "error", message: t("retouch.skipped", { list: r.skipped.map((x) => x.change).join("; ") }), hint: r.skipped[0]!.reason } : { kind: "ok", message: t("retouch.repeated") });
  };
  const copy = () => void navigator.clipboard.writeText([name, ...note.log.map((e) => `${e.n}. ${e.text}`)].join("\n")).then(() => toast({ kind: "ok", message: t("retouch.copied") }));
  const save = async () => {
    setBusy(true);
    const r = await run<{ url: string }>("shape.export", { parts: [part], in_place: false });
    setBusy(false);
    if (r) Object.assign(document.createElement("a"), { href: r.url, download: "" }).click();
  };
  const look = async (old: boolean) => {
    if (old && !(await mesh(note.log.at(-1)!.before))) toast({ kind: "error", message: t("retouch.old") }); else useRetouch.setState({ before: old, flash: null });
  };
  return <>
    <div className="retouch-title"><Head>{t("retouch.list")}</Head><IconButton icon={Copy} label={t("retouch.copy")} onClick={copy} /></div>
    {note.pending && <p className="retouch-warn">{t("retouch.pending")}</p>}
    <ol className="retouch-list">{note.log.map((e) => <li key={e.n}>{e.text}</li>)}</ol>
    {note.pending ? <div className="retouch-row"><Button variant="primary" icon={ArrowsClockwise} onClick={() => void again()}>{t("retouch.repeat")}</Button></div> : <>
      <Segmented label={t("retouch.compare")} value={before ? "before" : "now"} options={(["before", "now"] as const).map((v) => ({ value: v, label: t(`retouch.${v}`) }))} onChange={(v) => void look(v === "before")} />
      {!stl && <div className="retouch-row"><Button icon={DownloadSimple} busy={busy} onClick={() => void save()}>{t("retouch.export")}</Button></div>}
      {!stl && <small className="muted">{t("retouch.note")}</small>}
    </>}
  </>;
}

function Body({ part, faces }: { part: string; faces: FaceRef[] }) {
  const p = useStore((s) => s.document!.parts[part]!), g = useStore((s) => s.document!.geometries[p.geometry]!), { draft, cut } = useRetouch(), holes = useHoles(part, p.geometry);
  const ids = faces.map((f) => f.face), face = ids.length === 1 ? g.faces.find((f) => f.id === ids[0]) : undefined, key = ids.join();
  useEffect(() => drop, [part, key, p.geometry]);
  const steps = holes?.flatMap((h) => h.steps), step = face && steps?.find((s) => s.face === face.id && s.diameter !== undefined) as (Step & { diameter: number }) | undefined;
  if (!ids.length) return <>
    {!cut && <small className="muted">{t("retouch.what")}</small>}
    {!cut && !!holes?.length && <><Head>{t("retouch.holes")}</Head><ul className="retouch-holes">{holes.slice(0, 40).map((h) => (
      <li key={h.face}><button type="button" onClick={() => { select([], [{ part, face: h.face }]); void getScene()?.fit([part]); }}><b className="mono">Ø{num(h.diameter, 2)}</b><small>{h.through ? t("retouch.through") : t("retouch.deep", { d: mm(h.depth) })}</small></button></li>
    ))}</ul></>}
    <Split part={part} />
  </>;
  return <>
    {ids.length > 1 ? <Edges key={key} part={part} faces={ids} /> : step ? <HoleEdit key={key} part={part} step={step} /> : face?.kind === "plane" ? <FlatFace key={key} part={part} face={face.id} /> : holes && <small className="muted">{t("retouch.other")}</small>}
    {draft && <Outcome />}
  </>;
}

/** Vista sencilla: qué ha cambiado en cada pieza. Cambiarlo se le pide a la IA. */
function Changes() {
  const doc = useStore((s) => s.document), on = useStore((s) => subject(s)?.part), name = (p: string) => doc!.parts[p]!.name;
  if (!doc) return null;
  if (on) return doc.parts[on] ? <div className="retouch"><List part={on} name={name(on)} /></div> : null;
  return <div className="retouch"><ul className="retouch-holes">{retouched(doc).map((p) => (
    <li key={p}><button type="button" onClick={() => { select([p]); void getScene()?.fit([p]); }}><b>{name(p)}</b><small>{t("retouch.count", { n: noteOf(doc, p)!.log.length })}</small></button></li>
  ))}</ul></div>;
}

export function RetouchPanel() {
  const advanced = useStore((s) => s.ui.advanced);
  return advanced ? <Tools /> : <Changes />;
}

function Tools() {
  const on = useStore((s) => JSON.stringify(subject(s))), it = JSON.parse(on) as ReturnType<typeof subject>, doc = useStore((s) => s.document), part = it && doc?.parts[it.part];
  const busy = useRetouch((s) => !!(s.draft || s.cut));
  if (!it || !part) return <p className="muted retouch">{t("retouch.pick")}</p>;
  if (doc.geometries[part.geometry]?.source === "mesh") return <div className="retouch"><p className="muted">{t("retouch.mesh")}</p><List part={it.part} name={part.name} /></div>;
  return <div className="retouch"><Body part={it.part} faces={it.faces} />{!busy && <List part={it.part} name={part.name} />}</div>;
}
