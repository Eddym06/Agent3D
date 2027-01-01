import { ArrowCounterClockwise, CaretDown, FileArrowUp, Plus, Trash, X } from "@phosphor-icons/react";
import { type ReactNode, useEffect, useId, useMemo, useRef, useState } from "react";
import { call, CommandError, run } from "../../core/api";
import type { FaceRef, Joint, Limits, Motor } from "../../core/contract.gen";
import { num, t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { Button, Empty, Field, IconButton, NumberInput, Segmented, Slider, Switch } from "../../ui";
import { TYPE_ICON, TYPES } from "./icons";
import { DOFS, limitsOf, Mechanism } from "./kinematics";
import { releaseJoint, useLive } from "./live";
import { locate, seriesOf, valueAt } from "./result";
import { commitJoint, dragJoint, typeJoint, importJoints, stopLive, useMotion, type Vec3 } from "./state";
import "./motion.css";

const unitOf = (kind: string) => (kind === "r" ? "°" : "mm");
const show = (v: number, kind: string) => `${num(v, kind === "r" ? 1 : 2)}${kind === "r" ? "°" : " mm"}`;

/** Recorrido del deslizador: los límites o, si no hay, una vuelta o el tamaño de la pieza. */
function range(doc: Doc, j: Joint, i: number, value: number): [number, number] {
  const lim = limitsOf(j)[i];
  if (lim) return [lim.lower, lim.upper];
  if (DOFS[j.type][i] === "r") { const turn = Math.round(value / 360) * 360; return [turn - 180, turn + 180]; }
  const g = doc.geometries[doc.parts[j.child]?.geometry ?? ""];
  const size = g ? Math.ceil(Math.max(...g.bbox_max.map((v, k) => v - g.bbox_min[k]!))) : 100;
  return [Math.min(-size, value), Math.max(size, value)];
}

const name = (doc: Doc, id: string | null | undefined) => (id ? doc.parts[id]?.name ?? "" : t("motion.ground"));

function Movable({ doc, joint, mechanism }: { doc: Doc; joint: Joint; mechanism: Mechanism }) {
  const { joint: open, drag, live, run: sim, time } = useMotion();
  const on = open === joint.id, Icon = TYPE_ICON[joint.type], kinds = DOFS[joint.type];
  const still = useMemo(() => mechanism.values(joint), [mechanism, joint]);
  // Mientras se ve una simulación, los deslizadores enseñan sus valores; al arrastrar uno se parte del documento.
  const seen = live && sim ? [...kinds].map((_, i) => seriesOf(sim, joint.id, i ? `value${i + 1}` : "value")) : [];
  const now = useLive((s) => (s.id ? s.state?.joints.find((j) => j.id === joint.id) : undefined));
  const values = now ? still.map((v, i) => (i ? v : now.value)) : seen.length && seen.every(Boolean) ? seen.map((v) => valueAt(v!, locate(sim!.times, time))) : drag?.q[joint.id] ?? still;
  const mine = drag?.joint === joint.id;
  const change = (i: number, v: number) => dragJoint(joint, (mine ? drag.q[joint.id]! : still).map((x, k) => (k === i ? v : x)));
  return (
    <li data-selected={on || undefined}>
      <button type="button" className="motion-joint" aria-expanded={on} onClick={() => useMotion.setState({ joint: on ? null : joint.id, creating: false, preview: null })}>
        <Icon size={16} aria-hidden /><span title={joint.name}>{joint.name}</span>
      </button>
      {[...kinds].map((k, i) => {
        if (now && i) return null; // En vivo solo se acciona el primer movimiento; el resto lo decide la física.
        const [lo, hi] = range(doc, joint, i, values[i]!), lim = limitsOf(joint)[i], label = `${joint.name}${kinds.length > 1 ? `, ${t(k === "r" ? "motion.turn" : "motion.travel")}` : ""}`;
        return <Slider key={i} label={label} min={lo} max={hi} step={k === "r" ? 0.5 : (hi - lo) / 400}
          value={values[i]!} format={() => show(values[i]!, k)} onChange={(v) => change(i, v)} onCommit={() => void commitJoint(joint)}
          field={<span className="motion-value" data-tip={lim ? t("motion.between", { a: num(lim.lower), b: show(lim.upper, k) }) : undefined}>
            <NumberInput aria-label={t("motion.valueOf", { what: label })} value={values[i]!} digits={k === "r" ? 1 : 2} min={lim?.lower} max={lim?.upper} unit={unitOf(k)} onCommit={(v) => typeJoint(joint, values.map((x, n) => (n === i ? v : x)))} />
          </span>} />;
      })}
      {now?.goal !== undefined && (
        <p className="motion-effort" data-full={now.saturated || undefined}>
          <span>{t(now.saturated ? "motion.live.full" : "motion.live.holding", { f: `${num(Math.abs(now.motor ?? 0), 1)} ${kinds[0] === "r" ? "N·m" : "N"}` })}</span>
          <button type="button" onClick={() => releaseJoint(joint.id)}>{t("motion.live.free")}</button>
        </p>
      )}
      {mine && drag.blocked && <p className="motion-warn" role="status">{t("motion.blocked")}</p>}
    </li>
  );
}

export function JointActions() {
  const file = useRef<HTMLInputElement>(null);
  const moved = useStore((s) => Object.values(s.document?.joints ?? {}).some((j) => Math.abs(j.value ?? 0) > 1e-6));
  return (
    <>
      {moved && <IconButton icon={ArrowCounterClockwise} label={t("motion.reset")} onClick={() => { stopLive(); void run("joints.reset"); }} />}
      <IconButton icon={FileArrowUp} label={t("motion.import")} onClick={() => file.current?.click()} />
      <IconButton icon={Plus} label={t("motion.new")} onClick={() => useMotion.setState((s) => ({ creating: !s.creating, joint: null, preview: null }))} />
      <input ref={file} name="joints-file" type="file" hidden accept=".urdf,.xml,.json" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void importJoints(f); }} />
    </>
  );
}

export function JointsPanel() {
  const doc = useStore((s) => s.document);
  const creating = useMotion((s) => s.creating);
  const open = useMotion((s) => s.joint);
  const [fixedOpen, setFixedOpen] = useState(false);
  const mechanism = useMemo(() => doc && new Mechanism(doc), [doc?.parts, doc?.joints]);
  if (!doc || !mechanism) return null;
  const joints = Object.values(doc.joints), moving = joints.filter((j) => mechanism.free(j)), rigid = joints.filter((j) => !mechanism.free(j));
  return (
    <>
      {creating && <NewJoint doc={doc} />}
      {!joints.length && !creating && (
        <Empty title={t("motion.none")}><p>{t("motion.noneHint")}</p>
          <Button icon={Plus} onClick={() => useMotion.setState({ creating: true })}>{t("motion.new")}</Button></Empty>
      )}
      {moving.length > 0 && <ul className="motion-joints">{moving.map((j) => <Movable key={j.id} doc={doc} joint={j} mechanism={mechanism} />)}</ul>}
      {rigid.length > 0 && (
        <div className="motion-fixed">
          <button type="button" className="motion-more" aria-expanded={fixedOpen} onClick={() => setFixedOpen(!fixedOpen)}>
            <CaretDown size={12} aria-hidden />{t("motion.fixedCount", { n: rigid.length })}
          </button>
          {fixedOpen && <ul className="motion-joints">{rigid.map((j) => {
            const Icon = TYPE_ICON[j.type];
            return <li key={j.id} data-selected={open === j.id || undefined}><button type="button" className="motion-joint" aria-expanded={open === j.id}
              onClick={() => useMotion.setState({ joint: open === j.id ? null : j.id })}><Icon size={16} aria-hidden /><span title={j.name}>{j.name}</span></button></li>;
          })}</ul>}
        </div>
      )}
    </>
  );
}

// --- Crear --------------------------------------------------------------------------------------

interface Suggestion { type: Joint["type"]; why: string; diameter?: number; origin: Vec3; axis: Vec3 }

const PartSelect = ({ doc, value, onChange, ground, not, id }: { doc: Doc; value: string; onChange: (v: string) => void; ground?: boolean; not?: string; id: string }) => (
  <select id={id} className="ui-input" value={value} onChange={(e) => onChange(e.target.value)}>
    {ground ? <option value="">{t("motion.ground")}</option> : !value && <option value="" disabled>{t("motion.choose")}</option>}
    {Object.values(doc.parts).filter((p) => p.id !== not).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
  </select>
);

const TypeSelect = ({ id, value, onChange }: { id: string; value: Joint["type"]; onChange: (v: Joint["type"]) => void }) => (
  <select id={id} className="ui-input" value={value} onChange={(e) => onChange(e.target.value as Joint["type"])}>
    {TYPES.map((x) => <option key={x} value={x}>{t(`motion.type.${x}`)}</option>)}
  </select>
);

const axisName = (a: readonly number[]) => ["X", "Y", "Z"].find((_, i) => Math.abs(a[i]!) > 0.9999) ?? a.map((v) => num(v, 2)).join(", ");

function NewJoint({ doc }: { doc: Doc }) {
  const picked = useStore((s) => s.session?.selection);
  const face = picked?.faces[0] as FaceRef | undefined;
  const [type, setType] = useState<Joint["type"]>("revolute");
  const [child, setChild] = useState(picked?.parts[0] ?? picked?.faces[0]?.part ?? "");
  const [parent, setParent] = useState(picked?.parts[1] ?? "");
  const [found, setFound] = useState<Suggestion[] | null>(null);
  const [at, setAt] = useState("0");
  const [busy, setBusy] = useState(false);
  const close = () => useMotion.setState({ creating: false, preview: null });

  useEffect(() => {
    if (!child) return;
    let live = true;
    void run<{ options: Suggestion[] }>("joints.suggest", { child, parent: parent || null }, { quiet: true }).then((r) => { if (live) { setFound(r?.options ?? []); setAt("0"); } });
    return () => { live = false; };
  }, [child, parent, doc.parts]);

  const options = useMemo(() => {
    const out: { label: string; origin: Vec3; axis: Vec3 }[] = [];
    const f = face && doc.geometries[doc.parts[face.part]?.geometry ?? ""]?.faces?.find((x) => x.id === face.face);
    const place = face && f ? getScene()?.partObject(face.part) : undefined;
    if (f && place) {
      const dir = f.axis ?? f.normal, base = f.axis && f.axis_origin ? f.axis_origin : f.center;
      if (dir) {
        const along = f.axis && f.axis_origin ? f.center.reduce((s, v, i) => s + (v - base[i]!) * dir[i]!, 0) : 0;
        place.updateMatrixWorld();
        const o = place.localToWorld(place.position.clone().set(base[0] + dir[0] * along, base[1] + dir[1] * along, base[2] + dir[2] * along));
        const a = place.position.clone().set(dir[0], dir[1], dir[2]).applyQuaternion(place.quaternion);
        out.push({ label: t("motion.fromFace"), origin: o.toArray(), axis: a.toArray() });
      }
    }
    for (const s of found ?? []) out.push({ label: t(`motion.why.${s.why}`, { d: num(s.diameter ?? 0, 1), a: axisName(s.axis) }), origin: s.origin, axis: s.axis });
    const center = child ? getScene()?.anchor(child) : null;
    if (center) (["X", "Y", "Z"] as const).forEach((a, i) => out.push({ label: t("motion.centerAxis", { a }), origin: center, axis: [0, 1, 2].map((k) => (k === i ? 1 : 0)) as Vec3 }));
    return out;
  }, [found, face?.face, face?.part, child, doc]);

  const chosen = options[Number(at)] ?? options[0];
  useEffect(() => { useMotion.setState({ preview: chosen && child ? { type, origin: chosen.origin, axis: chosen.axis } : null }); }, [chosen, type, child]);
  useEffect(() => () => useMotion.setState({ preview: null }), []);

  const create = async () => {
    setBusy(true);
    try {
      const u = Math.abs(chosen!.axis[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0], a = chosen!.axis;
      const k = u.reduce((s, v, i) => s + v * a[i]!, 0);
      const r = (await call<{ joint: Joint; warnings: string[] }>("joints.create", {
        type, child, parent: parent || null, origin: chosen!.origin, axis: a, ...(type === "pin_slot" && { axis2: u.map((v, i) => v - k * a[i]!) }),
      })).result;
      useMotion.setState({ creating: false, preview: null, joint: r.joint.id });
      if (r.warnings[0]) useStore.getState().toast({ kind: "info", message: r.warnings[0] });
    } catch (e) {
      if (!(e instanceof CommandError)) throw e;
    }
    setBusy(false);
  };
  return (
    <div className="motion-new" role="group" aria-label={t("motion.new")} onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } }}>
      <div className="motion-title"><strong>{t("motion.new")}</strong><IconButton icon={X} label={t("ui.cancel")} onClick={close} /></div>
      <Field label={t("motion.moves")}>{(id) => <PartSelect id={id} doc={doc} value={child} onChange={setChild} not={parent} />}</Field>
      <Field label={t("motion.on")}>{(id) => <PartSelect id={id} doc={doc} value={parent} onChange={setParent} ground not={child} />}</Field>
      <Field label={t("motion.type")}>{(id) => <TypeSelect id={id} value={type} onChange={setType} />}</Field>
      {type !== "fixed" && child && <Field label={t("motion.axis")}>{(id) => (
        <select id={id} className="ui-input" value={at} onChange={(e) => setAt(e.target.value)}>
          {options.map((o, i) => <option key={i} value={i}>{o.label}</option>)}
        </select>
      )}</Field>}
      <p className="muted">{t(`motion.does.${type}`)}{type !== "fixed" && !face && ` ${t("motion.faceHint")}`}</p>
      <Button variant="primary" busy={busy} disabled={!child || !chosen} onClick={() => void create()}>{t("motion.create")}</Button>
    </div>
  );
}

// --- Editar -------------------------------------------------------------------------------------

function Triple({ label, value, onCommit, digits = 2, unit }: { label: string; value: readonly number[]; onCommit: (v: Vec3) => void; digits?: number; unit?: string }) {
  const id = useId();
  return (
    <div className="motion-triple" role="group" aria-label={label}>
      <span className="ui-field-label">{label}{unit && <small> {unit}</small>}</span>
      {["X", "Y", "Z"].map((a, i) => <NumberInput key={a} id={`${id}${a}`} aria-label={`${label} ${a}`} value={value[i]!} digits={digits} unit={a} onCommit={(v) => onCommit(value.map((x, k) => (k === i ? v : x)) as Vec3)} />)}
    </div>
  );
}

function LimitRow({ label, kind, limits, value, onCommit }: { label: string; kind: string; limits: Limits | null; value: number; onCommit: (l: Limits | null) => void }) {
  const wide = kind === "r" ? 90 : 20, id = useId();
  return (
    <>
      <Field label={label}>{(id) => <Switch id={id} checked={limits !== null} onChange={(on) => onCommit(on ? { lower: Math.min(-wide, Math.floor(value)), upper: Math.max(wide, Math.ceil(value)) } : null)} />}</Field>
      {limits && <div className="motion-pair">
        <NumberInput id={`${id}min`} aria-label={`${label}: ${t("motion.min")}`} value={limits.lower} max={limits.upper} unit={unitOf(kind)} onCommit={(lower) => onCommit({ ...limits, lower })} />
        <span aria-hidden>{t("motion.to")}</span>
        <NumberInput id={`${id}max`} aria-label={`${label}: ${t("motion.max")}`} value={limits.upper} min={limits.lower} unit={unitOf(kind)} onCommit={(upper) => onCommit({ ...limits, upper })} />
      </div>}
    </>
  );
}

function MotorFields({ joint, kind, save }: { joint: Joint; kind: string; save: (p: object) => void }) {
  const m = joint.motor ?? null, torque = kind === "r" ? "N·m" : "N";
  const units = { position: unitOf(kind), velocity: kind === "r" ? "°/s" : "mm/s", torque };
  const set = (p: Partial<Motor>) => save({ motor: { ...m, ...p } });
  return (
    <>
      <Field label={t("motion.motor")} hint={t("motion.motorHint")}>{(id) => <Switch id={id} checked={m?.enabled ?? false}
        onChange={(enabled) => save({ motor: m ? { ...m, enabled } : { kind: "velocity", target: kind === "r" ? 180 : 20, enabled } })} />}</Field>
      {m?.enabled && <>
        <Segmented label={t("motion.motorKind")} value={m.kind ?? "position"} onChange={(k) => set({ kind: k, target: k === "position" ? 0 : k === "torque" ? 1 : kind === "r" ? 180 : 20, stiffness: null, damping: null })}
          options={(["position", "velocity", "torque"] as const).map((v) => ({ value: v, label: t(`motion.motor.${v === "torque" && kind === "t" ? "force" : v}`) }))} />
        <Field label={t("motion.target")}>{(id) => <NumberInput id={id} value={m.target ?? 0} unit={units[m.kind ?? "position"]} onCommit={(target) => set({ target })} />}</Field>
        {m.kind !== "torque" && <Field label={t("motion.maxForce")} hint={t("motion.maxForceHint")}>{(id) => (
          <NumberInput id={id} value={m.max_force ?? 0} min={0} unit={torque} onCommit={(v) => set({ max_force: v || null })} />
        )}</Field>}
      </>}
    </>
  );
}

function SpringFields({ joint, kind, save }: { joint: Joint; kind: string; save: (p: object) => void }) {
  const s = joint.spring ?? null;
  return (
    <>
      <Field label={t("motion.spring")} hint={t("motion.springHint")}>{(id) => <Switch id={id} checked={!!s} onChange={(on) => save({ spring: on ? { stiffness: kind === "r" ? 0.01 : 0.5, rest: 0 } : null })} />}</Field>
      {s && <>
        <Field label={t("motion.stiffness")}>{(id) => <NumberInput id={id} value={s.stiffness} min={0.0001} digits={4} unit={kind === "r" ? "N·m/°" : "N/mm"} onCommit={(stiffness) => save({ spring: { ...s, stiffness } })} />}</Field>
        <Field label={t("motion.rest")} hint={t("motion.restHint")}>{(id) => <NumberInput id={id} value={s.rest ?? 0} unit={unitOf(kind)} onCommit={(rest) => save({ spring: { ...s, rest } })} />}</Field>
      </>}
    </>
  );
}

export function JointEditor() {
  const doc = useStore((s) => s.document);
  const id = useMotion((s) => s.joint);
  const joint = id ? doc?.joints[id] : undefined;
  const face = useStore((s) => s.session?.selection.faces[0]);
  const [title, setTitle] = useState<string | null>(null);
  useEffect(() => setTitle(null), [id]);
  if (!doc || !joint) return null;
  const save = (p: object) => void run("joints.update", { joint: joint.id, ...p });
  const kinds = DOFS[joint.type], lim = limitsOf(joint), rename = () => { if (title?.trim() && title.trim() !== joint.name) save({ name: title.trim() }); setTitle(null); };
  const damping = kinds[0] === "r" ? "N·m·s/rad" : "N·s/m", friction = kinds[0] === "r" ? "N·m" : "N";
  const more: ReactNode = (
    <>
      <Triple label={t("motion.origin")} unit="mm" value={joint.origin} onCommit={(origin) => save({ origin })} />
      {kinds && <Triple label={t("motion.axis")} digits={4} value={joint.axis ?? [0, 0, 1]} onCommit={(axis) => save({ axis })} />}
      {joint.axis2 && <Triple label={t("motion.slot")} digits={4} value={joint.axis2} onCommit={(axis2) => save({ axis2 })} />}
      {face && kinds && <Button onClick={() => save({ face })}>{t("motion.useFace")}</Button>}
    </>
  );
  return (
    <>
      <input name="joint-title" autoComplete="off" className="ui-input motion-name" aria-label={t("motion.name")} value={title ?? joint.name} maxLength={120} onChange={(e) => setTitle(e.target.value)} onBlur={rename}
        onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); if (e.key === "Escape") { e.stopPropagation(); setTitle(null); } }} />
      <Field label={t("motion.type")}>{(fid) => <TypeSelect id={fid} value={joint.type} onChange={(type) => save({ type, ...(type === "pin_slot" && !joint.axis2 && { axis2: Math.abs(joint.axis![0]) < 0.9 ? orthogonal([1, 0, 0], joint.axis!) : [0, 0, 1] }) })} />}</Field>
      <dl className="motion-ends">
        <div><dt>{t("motion.moves")}</dt><dd>{name(doc, joint.child)}</dd></div>
        <div><dt>{t("motion.on")}</dt><dd>{name(doc, joint.parent)}</dd></div>
        {Object.values(doc.couplings ?? {}).filter((c) => c.first === joint.id || c.second === joint.id).map((c) => {
          const other = doc.joints[c.first === joint.id ? c.second : c.first];
          return other && <div key={c.id}><dt>{t("motion.follows")}</dt><dd><button type="button" className="motion-link" onClick={() => useMotion.setState({ joint: other.id })}>{other.name}</button></dd></div>;
        })}
      </dl>
      {joint.type !== "ball" && [...kinds].slice(0, 2).map((k, i) => (
        <LimitRow key={`${joint.id}${i}`} label={kinds.length > 1 ? t(k === "r" ? "motion.limitTurn" : "motion.limitTravel") : t("motion.limits")} kind={k} limits={lim[i] ?? null}
          value={i === 0 ? joint.value ?? 0 : 0} onCommit={(l) => save({ [i ? "limits2" : "limits"]: l })} />
      ))}
      {kinds && <>
        {joint.type !== "ball" && <MotorFields joint={joint} kind={kinds[0]!} save={save} />}
        {joint.type !== "ball" && <SpringFields joint={joint} kind={kinds[0]!} save={save} />}
        <Field label={t("motion.friction")} hint={t("motion.frictionHint")}>{(fid) => <NumberInput id={fid} value={joint.friction ?? 0} min={0} digits={4} unit={friction} onCommit={(v) => save({ friction: v })} />}</Field>
        <Field label={t("motion.damping")}>{(fid) => <NumberInput id={fid} value={joint.damping ?? 0} min={0} digits={4} unit={damping} onCommit={(v) => save({ damping: v })} />}</Field>
      </>}
      <details className="motion-details"><summary>{t("motion.place")}</summary>{more}</details>
    </>
  );
}

function orthogonal(v: number[], a: readonly number[]) {
  const k = v.reduce((s, x, i) => s + x * a[i]!, 0);
  return v.map((x, i) => x - k * a[i]!);
}

export function EditorActions() {
  const id = useMotion((s) => s.joint);
  return <IconButton icon={Trash} label={t("motion.delete")} onClick={() => { useMotion.setState({ joint: null }); void run("joints.delete", { joints: [id] }); }} />;
}
