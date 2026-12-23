/** Lista de escenas y editor de la abierta. Todo pasa por los mismos comandos scenes.* que usa la IA. */
import { CaretRight, FilmSlate, Plus, Sparkle, Trash, Warning } from "@phosphor-icons/react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { Box3, Matrix4, Quaternion, Vector3 } from "three";
import { run as command } from "../../core/api";
import type { Joint, Pose } from "../../core/contract.gen";
import { num, t } from "../../core/i18n";
import { getScene, type Vec3 } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { Button, Empty, Field, IconButton, MenuButton, type MenuItem, NumberInput } from "../../ui";
import { DOFS } from "../motion/kinematics";
import { useMotion } from "../motion/state";
import { Badge } from "./Badge";
import { type Label, type Prop, type RawAction, retime, type Scene, type SceneData, type Shape } from "./frames";
import { closeScene, createEmpty, createExample, dataOf, pause, put, removeItem, seek, show, type Template, update, useScenes } from "./state";
import "./scenes.css";

const TEMPLATES: Template[] = ["clamp", "running", "show"];
const templates = (): (MenuItem | null)[] => [
  ...TEMPLATES.map((k) => ({ label: t(`scenes.template.${k}`), run: () => void createExample(k) })), null,
  { label: t("scenes.template.empty"), run: () => void createEmpty() },
];

export function PanelActions() {
  const any = useScenes((s) => s.list.length > 0);
  return any ? <MenuButton data-icon aria-label={t("scenes.new")} data-tip={t("scenes.new")} items={templates()}><Plus size={16} aria-hidden /></MenuButton> : null;
}

export function Panel() {
  const { list, open, busy } = useScenes();
  if (!list.length) return (
    <Empty title={t("scenes.none")}>
      <p>{t("scenes.noneHint")}</p>
      <div className="scenes-start">
        <Button variant="primary" icon={Sparkle} busy={busy} onClick={() => void createExample("auto")}>{t(busy ? "scenes.creating" : "scenes.example")}</Button>
        <Upward><MenuButton disabled={busy} items={templates()}>{t("scenes.other")}</MenuButton></Upward>
      </div>
    </Empty>
  );
  return (
    <>
      <ul className="scenes-list">
        {list.map((s) => {
          const on = open?.id === s.id;
          return (
            <li key={s.id} data-open={on || undefined} data-author={s.author}>
              <button type="button" className="scenes-row" aria-pressed={on} onClick={() => (on ? closeScene() : show(s.id))}>
                <FilmSlate size={16} weight={on ? "fill" : "regular"} aria-hidden /><span title={s.title}>{s.title}</span>
                {s.warnings.length > 0 && <em role="img" aria-label={t("scenes.hasWarnings")} data-tip={s.warnings.join(" ")}><Warning size={14} weight="fill" aria-hidden /></em>}
                <Badge basis={s.basis} short /><small className="mono">{num(s.duration, 1)} s</small>
              </button>
              <IconButton icon={Trash} label={t("scenes.delete", { what: s.title })} onClick={() => void command("scenes.delete", { scene: s.id })} />
            </li>
          );
        })}
      </ul>
      {open && <Editor key={open.id} scene={open} />}
    </>
  );
}

/** Lleva algo a la vista dentro de su panel, sin desplazar nada más de la aplicación. */
function reveal(el: Element | null | undefined, top = false) {
  const box = el?.closest(".side-inner");
  if (!el || !box) return;
  const a = el.getBoundingClientRect(), b = box.getBoundingClientRect();
  if (top || a.top < b.top) box.scrollTop += a.top - b.top;
  else if (a.bottom > b.bottom) box.scrollTop += Math.min(a.bottom - b.bottom, a.top - b.top);
}

// --- Editor ---------------------------------------------------------------------------------------

/** Texto que se guarda al salir o con Intro; Escape lo deja como estaba. */
function Text({ id, value, onCommit, label, placeholder, rows, max = 120 }: { id?: string; value: string; onCommit: (v: string) => void; label: string; placeholder?: string; rows?: number; max?: number }) {
  const [draft, setDraft] = useState<string | null>(null);
  const commit = () => { if (draft !== null && draft.trim() !== value) onCommit(draft.trim()); setDraft(null); };
  const props = {
    id, name: id ?? label, className: "ui-input", "aria-label": label, placeholder, maxLength: max, value: draft ?? value,
    onChange: (e: { target: { value: string } }) => setDraft(e.target.value), onBlur: commit,
    onKeyDown: (e: React.KeyboardEvent<HTMLInputElement | HTMLTextAreaElement>) => {
      if (e.key === "Enter" && !(rows && e.shiftKey)) { e.preventDefault(); e.currentTarget.blur(); }
      if (e.key === "Escape") { e.stopPropagation(); setDraft(null); }
    },
  };
  return rows ? <textarea rows={rows} {...props} /> : <input {...props} />;
}

const second = (v: number) => Math.round(v * 100) / 100;

function Span({ start, end, max, onChange }: { start: number; end: number; max: number; onChange: (start: number, end: number) => void }) {
  return (
    <Field label={t("scenes.when")}>{(id) => (
      <span className="scenes-pair">
        <NumberInput id={id} aria-label={t("scenes.from")} value={start} min={0} max={end - 0.05} step={0.1} unit="s" onCommit={(v) => onChange(second(v), end)} />
        <NumberInput id={`${id}-to`} aria-label={t("scenes.to")} value={end} min={start + 0.05} max={max} step={0.1} unit="s" onCommit={(v) => onChange(start, second(v))} />
      </span>
    )}</Field>
  );
}

function PartSelect({ id, value, none, onChange }: { id: string; value: string | null; none?: string; onChange: (v: string | null) => void }) {
  const parts = useStore((s) => s.document?.parts) ?? {};
  return (
    <select id={id} name={id} className="ui-input" value={value && parts[value] ? value : ""} onChange={(e) => onChange(e.target.value || null)}>
      {(none !== undefined || !value || !parts[value]) && <option value="" disabled={none === undefined}>{none ?? "—"}</option>}
      {Object.values(parts).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
    </select>
  );
}

function ActionFields({ a, max }: { a: RawAction; max: number }) {
  const joints = useStore((s) => s.document?.joints) as Record<string, Joint> | undefined, runs = useMotion((s) => s.runs);
  const save = (p: Partial<RawAction>) => void put({ actions: [{ ...a, ...p }] });
  const joint = a.joint ? joints?.[a.joint] : undefined, unit = joint && DOFS[joint.type]?.startsWith("t") ? "mm" : "°", ends = a.keys.length >= 2;
  const key = (i: number, value: number) => save({ keys: a.keys.map((k, n) => (n === i ? { ...k, value } : k)) });
  return (
    <>
      <Field label={t("scenes.name")}>{(id) => <Text id={id} label={t("scenes.name")} value={a.name} onCommit={(name) => save({ name })} />}</Field>
      {a.kind === "joint" && <>
        <Field label={t("scenes.joint")}>{(id) => (
          <select id={id} name={id} className="ui-input" value={joint ? a.joint! : ""} onChange={(e) => save({ joint: e.target.value, keys: a.keys.map((k) => ({ ...k, value: 0 })) })}>
            {!joint && <option value="" disabled>—</option>}
            {Object.values(joints ?? {}).filter((j) => DOFS[j.type]).map((j) => <option key={j.id} value={j.id}>{j.name}</option>)}
          </select>
        )}</Field>
        {ends && <Field label={t("scenes.travel")} hint={t("scenes.travelHint")}>{(id) => (
          <span className="scenes-pair">
            <NumberInput id={id} aria-label={t("scenes.valueFrom")} value={a.keys[0]!.value} min={joint?.limits?.lower} max={joint?.limits?.upper} unit={unit} onCommit={(v) => key(0, v)} />
            <NumberInput id={`${id}-to`} aria-label={t("scenes.valueTo")} value={a.keys.at(-1)!.value} min={joint?.limits?.lower} max={joint?.limits?.upper} unit={unit} onCommit={(v) => key(a.keys.length - 1, v)} />
          </span>
        )}</Field>}
      </>}
      {a.kind === "simulation" && <Field label={t("scenes.run")}>{(id) => (
        <select id={id} name={id} className="ui-input" value={runs.some((r) => r.run === a.run) ? a.run! : ""} onChange={(e) => save({ run: e.target.value, run_start: 0, run_end: null })}>
          {!runs.some((r) => r.run === a.run) && <option value="" disabled>{t("scenes.runGone")}</option>}
          {runs.map((r) => <option key={r.run} value={r.run}>{r.title}</option>)}
        </select>
      )}</Field>}
      {a.kind === "hand" && <>
        {!a.prop && <Field label={t("scenes.holds")}>{(id) => <PartSelect id={id} value={a.part} onChange={(part) => save({ part })} />}</Field>}
        <Field label={t("scenes.gesture")}>{(id) => (
          <select id={id} name={id} className="ui-input" value={a.gesture} onChange={(e) => save({ gesture: e.target.value })}>
            {["grip", "pinch", "press"].map((g) => <option key={g} value={g}>{t(`scenes.gesture.${g}`)}</option>)}
          </select>
        )}</Field>
      </>}
      <Span start={a.start} end={a.end} max={max} onChange={(start, end) => void put({ actions: [retime(a, start, end)] })} />
    </>
  );
}

function PropFields({ p, max }: { p: Prop; max: number }) {
  const save = (x: Partial<Prop>) => void put({ props: [{ ...p, ...x }] });
  const size = p.size ?? useScenes.getState().open?.props.find((x) => x.id === p.id)?.size ?? [40, 40, 40];
  const triple = (value: Vec3, onChange: (v: Vec3) => void, min?: number) => (id: string) => (
    <span className="scenes-triple">{(["X", "Y", "Z"] as const).map((axis, i) => (
      <NumberInput key={axis} id={i ? `${id}-${axis}` : id} aria-label={axis} value={value[i]!} min={min} digits={1} onCommit={(v) => onChange(value.map((x, n) => (n === i ? v : x)) as Vec3)} />
    ))}</span>
  );
  return (
    <>
      <Field label={t("scenes.name")}>{(id) => <Text id={id} label={t("scenes.name")} value={p.name} onCommit={(name) => save({ name })} />}</Field>
      {p.shape === "person"
        ? <Field label={t("scenes.height")}>{(id) => <NumberInput id={id} value={size[2]} min={300} max={2500} unit="mm" onCommit={(v) => save({ size: [size[0], size[1], v] })} />}</Field>
        : <Field label={t("scenes.size")}>{triple(size, (v) => save({ size: v }), 0.1)}</Field>}
      <Field label={t("scenes.position")} hint={t("scenes.positionHint")}>{triple(p.position, (v) => save({ position: v }))}</Field>
      <Field label={t("scenes.rotation")}>{triple(p.rotation, (v) => save({ rotation: v }))}</Field>
      <Span start={p.start} end={p.end ?? max} max={max} onChange={(start, end) => save({ start, end: end >= max ? null : end })} />
    </>
  );
}

function LabelFields({ l, max }: { l: Label; max: number }) {
  const save = (x: Partial<Label>) => void put({ labels: [{ ...l, ...x }] });
  return (
    <>
      <Text rows={2} max={160} label={t("scenes.text")} value={l.text} onCommit={(text) => { if (text) save({ text }); }} />
      {!l.prop && <Field label={t("scenes.pointsAt")}>{(id) => <PartSelect id={id} value={l.part} none={t("scenes.footer")} onChange={(part) => save({ part, at: null })} />}</Field>}
      <Span start={l.start} end={l.end ?? max} max={max} onChange={(start, end) => save({ start, end: end >= max ? null : end })} />
    </>
  );
}

function Item({ id, title, at, badge, problems, children }: { id: string; title: string; at: number; badge?: ReactNode; problems?: string[]; children: ReactNode }) {
  const open = useScenes((s) => s.picked === id), ref = useRef<HTMLLIElement>(null);
  useEffect(() => { if (open) reveal(ref.current); }, [open]);
  return (
    <li ref={ref} data-open={open || undefined}>
      <button type="button" className="scenes-item" aria-expanded={open} onClick={() => { useScenes.setState({ picked: open ? null : id }); if (!open) { pause(); seek(at, true); } }}>
        <CaretRight size={12} aria-hidden /><span title={title}>{title}</span>{badge}<small className="mono">{num(at, 1)} s</small>
      </button>
      {open && <div className="scenes-fields">
        {children}
        {problems?.map((p) => <p key={p} className="scenes-warn">{p}</p>)}
        <Button icon={Trash} variant="ghost" onClick={() => void removeItem(id)}>{t("scenes.remove")}</Button>
      </div>}
    </li>
  );
}

/** Los menús de este panel salen de botones que pueden estar al fondo de la pantalla: si no caben debajo, se abren hacia arriba. */
function Upward({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current!, fit = (e: Event) => {
      const menu = e.target as HTMLElement;
      if ((e as ToggleEvent).newState !== "open" || !menu.matches(".ui-menu")) return;
      const box = menu.getBoundingClientRect(), button = el.getBoundingClientRect();
      if (box.bottom > innerHeight - 8) menu.style.top = `${Math.max(8, Math.min(button.top - 4, innerHeight - 8) - menu.offsetHeight)}px`;
    };
    // `toggle` no sube por el árbol: se escucha en la bajada.
    el.addEventListener("toggle", fit, true);
    return () => el.removeEventListener("toggle", fit, true);
  }, []);
  return <div ref={ref} className="scenes-up">{children}</div>;
}

const Part = ({ title, children }: { title: string; children: ReactNode }) => <div className="scenes-part"><h3>{title}</h3><ul>{children}</ul></div>;

/** Caja del ensamble montado, para dejar los objetos nuevos al lado y apoyados. */
function around(doc: Doc): Box3 {
  const box = new Box3(), one = new Vector3(1, 1, 1);
  for (const p of Object.values(doc.parts)) {
    const g = doc.geometries[p.geometry], home = p.home as Pose;
    if (g && p.visible) box.union(new Box3(new Vector3(...g.bbox_min), new Vector3(...g.bbox_max)).applyMatrix4(new Matrix4().compose(new Vector3(...(home.position as Vec3)), new Quaternion(...(home.quat as [number, number, number, number])), one)));
  }
  return box;
}

function addItems(scene: Scene, data: SceneData): (MenuItem | null)[] {
  const { document, session } = useStore.getState(), doc = document as Doc, { time } = useScenes.getState();
  const part = session?.selection.parts[0] ?? session?.selection.faces[0]?.part ?? null, start = second(Math.min(time, scene.duration - 0.5)), end = second(Math.min(start + 2, scene.duration));
  const free = (prefix: string) => { const used = new Set([...data.props, ...data.actions, ...data.labels].map((x) => x.id)); let n = 1; while (used.has(`${prefix}_${n}`)) n++; return `${prefix}_${n}`; };
  const add = (id: string, patch: Parameters<typeof put>[0]) => void put(patch).then((r) => { if (r) useScenes.setState({ picked: id }); });
  const joints = Object.values(doc.joints).filter((j) => DOFS[j.type]), joint = joints.find((j) => j.id === useMotion.getState().joint) ?? joints[0], runs = useMotion.getState().runs;
  const object = (shape: Shape, size: Vec3) => () => {
    const box = around(doc), id = free("prop");
    // A la derecha del conjunto, o a la izquierda si ahí se acaba la mesa.
    const away = size[0] / 2 + 30, { center, size: top } = scene.place, edge = scene.place.kind === "table" && center && top ? center[0] + top[0] / 2 : Infinity;
    const x = box.max.x + away + size[0] / 2 > edge ? box.min.x - away : box.max.x + away;
    add(id, { props: [{ id, shape, size, name: t(`scenes.shape.${shape}`), position: [Math.round(x), Math.round((box.min.y + box.max.y) / 2), second(box.min.z)] }] });
  };
  const k = Math.max(around(doc).getSize(new Vector3()).length() / 8, 5), r = (n: number) => Math.round(k * n);
  return [
    { label: t(part ? "scenes.add.labelOn" : "scenes.add.label", { what: part ? doc.parts[part]!.name : "" }), run: () => { const id = free("label"); add(id, { labels: [{ id, text: t("scenes.newLabel"), part, start, end }] }); } },
    { label: t("scenes.add.shot"), run: () => { const c = getScene()?.camera(); if (c) void put({ shots: [{ t: second(time), camera: c }] }); } },
    { label: t("scenes.add.joint"), disabled: !joint, run: () => {
      const id = free("act"), far = joint!.limits ? (Math.abs(joint!.limits.upper) >= Math.abs(joint!.limits.lower) ? joint!.limits.upper : joint!.limits.lower) : DOFS[joint!.type]?.startsWith("t") ? 10 : 90;
      add(id, { actions: [{ id, kind: "joint", joint: joint!.id, start, end, keys: [{ t: start, value: 0 }, { t: end, value: far }] as RawAction["keys"] }] });
    } },
    { label: t("scenes.add.simulation"), disabled: !runs.length, run: () => {
      const id = free("act"), length = Math.min(runs[0]!.duration_s, 60 - start), stop = second(start + length), actions = [{ id, kind: "simulation" as const, run: runs[0]!.run, start, end: stop }];
      void (stop > scene.duration ? update({ duration: stop }) : Promise.resolve(true)).then((ok) => { if (ok) add(id, { actions }); });
    } },
    { label: t("scenes.add.hand", { what: part ? doc.parts[part]!.name : t("scenes.selected") }), disabled: !part, run: () => { const id = free("act"); add(id, { actions: [{ id, kind: "hand", part, gesture: "grip", start: Math.max(start, 0.6), end: Math.max(end, 1.2) }] }); } },
    null,
    { label: t("scenes.shape.box"), run: object("box", [r(1), r(1), r(1)]) },
    { label: t("scenes.shape.cylinder"), run: object("cylinder", [r(1), r(1), r(1.5)]) },
    { label: t("scenes.shape.sphere"), run: object("sphere", [r(1), r(1), r(1)]) },
    { label: t("scenes.shape.bar"), run: object("bar", [r(4), r(0.4), r(0.4)]) },
    { label: t("scenes.shape.person"), run: object("person", [460, 280, 1700]) },
  ];
}

function Editor({ scene }: { scene: Scene }) {
  const data = useStore(() => dataOf(scene.id));
  const ref = useRef<HTMLDivElement>(null);
  useStore((s) => s.session?.selection);
  // El banco Mover tiene mucho encima: al abrir una escena, su panel sube a la vista.
  useEffect(() => reveal(ref.current?.closest(".ui-section"), true), []);
  if (!data) return null;
  const known = new Map(scene.actions.map((a) => [a.id, a]));
  return (
    <div className="scenes-editor" ref={ref}>
      <Text label={t("scenes.titleField")} value={data.title} onCommit={(title) => { if (title) void update({ title }); }} />
      <Text rows={2} max={1000} label={t("scenes.description")} placeholder={t("scenes.descriptionHint")} value={data.description} onCommit={(description) => void update({ description })} />
      <Field label={t("scenes.place")}>{(id) => (
        <select id={id} name={id} className="ui-input" value={data.place.kind} onChange={(e) => {
          const kind = e.target.value as SceneData["place"]["kind"], part = useStore.getState().session?.selection.parts[0] ?? null;
          if (kind === "hand" && !part) { useStore.getState().toast({ kind: "info", message: t("scenes.pickFirst") }); return; }
          void update({ place: { ...data.place, kind, part: kind === "hand" ? part : null, size: null, offset: [0, 0, 0] } });
        }}>{(["table", "wall", "floor", "hand", "none"] as const).map((k) => <option key={k} value={k}>{t(`scenes.place.${k}`)}</option>)}</select>
      )}</Field>
      <Field label={t("scenes.duration")}>{(id) => <NumberInput id={id} value={data.duration} min={Math.max(0.5, ...data.actions.map((a) => a.end))} max={60} step={0.5} unit="s" onCommit={(duration) => void update({ duration })} />}</Field>
      {scene.warnings.length > 0 && <ul className="scenes-warnings">{scene.warnings.map((w) => <li key={w}><Warning size={14} aria-hidden /><span>{w}</span></li>)}</ul>}
      {scene.changed && <Button onClick={() => void update({})}>{t("scenes.accept")}</Button>}
      <Part title={t("scenes.actions")}>
        {data.actions.map((a) => { const live = known.get(a.id); return <Item key={a.id} id={a.id} at={a.start} title={live?.title ?? a.name} badge={live && <Badge basis={live.basis} short />} problems={live?.problems}><ActionFields a={a} max={data.duration} /></Item>; })}
        {!data.actions.length && <li className="muted">{t("scenes.noActions")}</li>}
      </Part>
      {data.props.length > 0 && <Part title={t("scenes.props")}>{data.props.map((p) => <Item key={p.id} id={p.id} at={p.start} title={p.name || t(`scenes.shape.${p.shape}`)}><PropFields p={p} max={data.duration} /></Item>)}</Part>}
      {data.labels.length > 0 && <Part title={t("scenes.labels")}>{data.labels.map((l) => <Item key={l.id} id={l.id} at={l.start} title={l.text}><LabelFields l={l} max={data.duration} /></Item>)}</Part>}
      {data.shots.length > 0 && <Part title={t("scenes.shots")}>{data.shots.map((s, i) => (
        <li key={s.t} className="scenes-shot">
          <button type="button" className="scenes-item" onClick={() => { pause(); seek(s.t, true); }}><span>{t("scenes.shot", { n: i + 1 })}</span><small className="mono">{num(s.t, 1)} s</small></button>
          <IconButton icon={Trash} label={t("scenes.removeShot", { n: i + 1 })} onClick={() => void command("scenes.remove", { scene: scene.id, shots: [s.t] })} />
        </li>
      ))}</Part>}
      <Upward><MenuButton icon={Plus} variant="default" items={addItems(scene, data)}>{t("scenes.add")}</MenuButton></Upward>
      {data.assumptions.length > 0 && <div className="scenes-part"><h3>{t("scenes.assumptions")}</h3>{data.assumptions.map((x) => <p key={x} className="muted">{x}</p>)}</div>}
      <p className="muted">{t("scenes.disclaimer")}</p>
    </div>
  );
}
