import { ArrowDown, ArrowUp, CheckCircle, ClockCounterClockwise, DownloadSimple, MagicWand, Plus, ShieldCheck, Trash, WarningCircle, X } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { run } from "../../core/api";
import type { Pose, Step } from "../../core/contract.gen";
import { num, t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button, Dialog, Empty, Field, IconButton, NumberInput } from "../../ui";
import { type Bom, goTo, propose, refresh, useSteps, verify } from "./state";
import { CollisionList } from "./Stage";
import { seconds } from "./path";
import "./steps.css";

const useList = () => (useStore((s) => s.document?.steps) as Step[] | undefined) ?? [];
const pickedParts = () => {
  const s = useStore.getState().session?.selection;
  return [...new Set([...(s?.parts ?? []), ...(s?.faces ?? []).map((f) => f.part)])];
};

export async function addStep() {
  const { document, toast } = useStore.getState();
  const parts = pickedParts();
  if (!parts.length) { toast({ kind: "info", message: t("steps.pickFirst") }); return; }
  const name = document!.parts[parts[0]!]!.name, at = useSteps.getState().index + 1;
  const r = await run<{ index: number; warnings: string[] }>("steps.create", {
    title: t("steps.placeTitle", { what: name }), parts, path: [{ position: [0, 0, 80] }], gesture: "grip", index: document!.steps.length ? at : 0,
  });
  if (!r) return;
  if (r.warnings[0]) toast({ kind: "info", message: r.warnings[0] });
  goTo(r.index, 0);
}

export function ListActions() {
  const busy = useSteps((s) => s.busy), any = useList().length > 0;
  const [asking, setAsking] = useState(false);
  return (
    <>
      <IconButton icon={ShieldCheck} label={t("steps.verify")} disabled={!any || busy !== null} onClick={() => void verify()} />
      {any && <IconButton icon={MagicWand} label={t("steps.propose")} disabled={busy !== null} onClick={() => setAsking(true)} />}
      <IconButton icon={Plus} label={t("steps.add")} onClick={() => void addStep()} />
      <Dialog open={asking} onClose={() => setAsking(false)} title={t("steps.replaceTitle")} actions={<>
        <Button onClick={() => setAsking(false)}>{t("ui.cancel")}</Button>
        <Button variant="primary" onClick={() => { setAsking(false); void propose(); }}>{t("steps.replace")}</Button>
      </>}><p className="muted">{t("steps.replaceBody")}</p></Dialog>
    </>
  );
}

const MARK = { ok: CheckCircle, collides: WarningCircle, stale: ClockCounterClockwise } as const;

export function ListPanel() {
  const list = useList();
  const { index, status, busy, loose } = useSteps();
  const ref = useRef<HTMLOListElement>(null);
  useEffect(() => { ref.current?.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest" }); }, [index]);
  if (!list.length) return (
    <Empty title={t("steps.none")}><p>{t("steps.noneHint")}</p>
      <Button variant="primary" icon={MagicWand} busy={busy === "propose"} onClick={() => void propose()}>{t("steps.propose")}</Button></Empty>
  );
  const counts = list.reduce<Record<string, number>>((n, s) => { const k = status[s.id]?.status ?? "unverified"; n[k] = (n[k] ?? 0) + 1; return n; }, {});
  const move = (s: Step, i: number, by: number) => { if (i + by >= 0 && i + by < list.length) void run("steps.reorder", { step: s.id, index: i + by }).then((r) => { if (r) goTo(i + by, 1); }); };
  return (
    <>
      <ol className="steps-list" ref={ref}>
        {list.map((s, i) => {
          const st = status[s.id]?.status, Icon = st && st !== "unverified" ? MARK[st] : null;
          return (
            <li key={s.id}>
              <button type="button" aria-current={i === index ? "step" : undefined} onClick={() => goTo(i, 0, "one")}
                onKeyDown={(e) => { if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown")) { e.preventDefault(); move(s, i, e.key === "ArrowUp" ? -1 : 1); } }}>
                <span className="mono">{i + 1}</span><span title={s.title}>{s.title}</span>
                {Icon && <span className="steps-mark" data-status={st} role="img" aria-label={t(`steps.status.${st}`)} data-tip={[t(`steps.status.${st}`), ...(status[s.id]?.why ?? [])].join(" ")}><Icon size={16} weight="fill" aria-hidden /></span>}
              </button>
            </li>
          );
        })}
      </ol>
      <p className="muted" role="status">{busy === "verify" ? t("steps.verifying")
        : counts.collides ? t("steps.someCollide", { n: counts.collides })
          : counts.stale ? t("steps.someStale", { n: counts.stale })
            : counts.unverified ? t("steps.unverified") : t("steps.allOk")}</p>
      {!busy && (counts.stale || counts.unverified) ? <Button icon={ShieldCheck} onClick={() => void verify()}>{t("steps.verify")}</Button> : null}
      {loose.length > 0 && <p className="steps-warn">{t("steps.loose", { n: loose.length, names: loose.slice(0, 3).map((x) => x.name).join(", ") })}</p>}
    </>
  );
}

// --- Editar -------------------------------------------------------------------------------------

export function EditorActions() {
  const list = useList(), index = useSteps((s) => s.index), step = list[index];
  if (!step) return null;
  const move = (by: number) => void run("steps.reorder", { step: step.id, index: index + by }).then((r) => { if (r) goTo(index + by, 1); });
  return (
    <>
      <IconButton icon={ArrowUp} label={t("steps.up")} disabled={index === 0} onClick={() => move(-1)} />
      <IconButton icon={ArrowDown} label={t("steps.down")} disabled={index === list.length - 1} onClick={() => move(1)} />
      <IconButton icon={Trash} label={t("steps.delete")} onClick={() => void run("steps.delete", { steps: [step.id] })} />
    </>
  );
}

function TextField({ value, label, area, onCommit, placeholder, id }: { value: string; label?: string; area?: boolean; onCommit: (v: string) => void; placeholder?: string; id?: string }) {
  const [text, setText] = useState<string | null>(null);
  const done = () => { if (text !== null && text.trim() !== value) onCommit(text.trim()); setText(null); };
  const props = {
    id, name: id ?? (area ? "step-text" : "step-title"), autoComplete: "off", className: "ui-input", "aria-label": label, value: text ?? value, placeholder, onBlur: done,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setText(e.target.value),
    onKeyDown: (e: React.KeyboardEvent<HTMLElement>) => {
      if (e.key === "Enter" && !area) e.currentTarget.blur();
      if (e.key === "Escape") { e.stopPropagation(); setText(null); }
    },
  };
  return area ? <textarea rows={2} {...props} maxLength={2000} /> : <input {...props} maxLength={160} />;
}

const ACTIONS = ["place", "insert", "screw", "press", "snap", "glue", "other"] as const;
const GESTURES = ["none", "grip", "pinch", "twist", "press", "uncap"] as const;

export function EditorPanel() {
  const list = useList(), index = useSteps((s) => s.index), step = list[index];
  const parts = useStore((s) => s.document?.parts);
  const picked = useStore((s) => s.session?.selection), cables = useStore((s) => s.document?.cables);
  const status = useSteps((s) => (step ? s.status[step.id] : undefined));
  if (!step || !parts) return null;
  const save = (p: object) => void run("steps.update", { step: step.id, ...p }).then(refresh);
  const path = (step.path ?? []) as Required<Pose>[], from = path[0]?.position ?? [0, 0, 0];
  const start = (i: number, v: number) => {
    const position = from.map((x, k) => (k === i ? v : x));
    const rest = path.length > 1 ? path.slice(1) : [{}];
    save({ path: position.some(Boolean) || path.length > 2 ? [{ ...path[0], position }, ...rest] : [] });
  };
  const extra = pickedParts().filter((p) => !step.parts.includes(p));
  void picked;
  return (
    <>
      <TextField key={`${step.id}t`} label={t("steps.title")} value={step.title} onCommit={(title) => title && save({ title })} />
      <TextField key={`${step.id}d`} area label={t("steps.description")} placeholder={t("steps.description")} value={step.description ?? ""} onCommit={(description) => save({ description })} />
      <ul className="steps-chips" aria-label={t("steps.parts")}>
        {step.parts.map((p) => (
          <li key={p}><button type="button" onClick={() => void run("view.select", { parts: [p] })}>{parts[p]?.name}</button>
            {(step.parts.length > 1 || (step.cables?.length ?? 0) > 0) && <IconButton icon={X} size={12} label={t("steps.removePart", { what: parts[p]?.name ?? "" })} onClick={() => save({ parts: step.parts.filter((x) => x !== p) })} />}</li>
        ))}
      </ul>
      {(step.cables?.length ?? 0) > 0 && <ul className="steps-chips" aria-label={t("steps.cables")}>{step.cables!.map((c) => (
        <li key={c}><button type="button" onClick={() => void run("cables.show", { cable: c })}>{cables?.[c]?.name}</button>
          {(step.parts.length > 0 || step.cables!.length > 1) && <IconButton icon={X} size={12} label={t("steps.removePart", { what: cables?.[c]?.name ?? "" })} onClick={() => save({ cables: step.cables!.filter((x) => x !== c) })} />}</li>
      ))}</ul>}
      {extra.length > 0 && <Button icon={Plus} onClick={() => save({ parts: [...step.parts, ...extra] })}>{t("steps.addPicked", { n: extra.length })}</Button>}
      <Field label={t("steps.action")}>{(id) => (
        <select id={id} className="ui-input" value={step.action} onChange={(e) => save({ action: e.target.value, ...(e.target.value === "screw" && !step.turns && { turns: 6, axis: step.axis ?? unit(from), gesture: "twist" }), ...(e.target.value !== "screw" && step.turns && { turns: 0 }) })}>
          {ACTIONS.map((a) => <option key={a} value={a}>{t(`steps.action.${a}`)}</option>)}
        </select>
      )}</Field>
      <Field label={t("steps.tool")}>{(id) => <TextField key={`${step.id}h`} id={id} value={step.tool ?? ""} placeholder={t("steps.noTool")} onCommit={(tool) => save({ tool: tool || null })} />}</Field>
      {step.parts.length > 0 && <div className="motion-triple" role="group" aria-label={t("steps.from")}>
        <span className="ui-field-label" data-tip={t("steps.fromHint")}>{t("steps.from")} <small>mm</small></span>
        {["X", "Y", "Z"].map((a, i) => <NumberInput key={step.id + a} id={`step-from-${a}`} aria-label={`${t("steps.from")} ${a}`} value={from[i]!} digits={1} step={5} unit={a} onCommit={(v) => start(i, v)} />)}
      </div>}
      {path.length > 2 && <p className="muted">{t("steps.more", { n: path.length - 2 })}</p>}
      {step.action === "screw" && <Field label={t("steps.turns")}>{(id) => <NumberInput id={id} value={step.turns ?? 0} min={0} max={200} digits={1} onCommit={(turns) => save({ turns, axis: step.axis ?? unit(from) })} />}</Field>}
      <Field label={t("steps.duration")} hint={t("steps.durationHint")}>{(id) => <NumberInput id={id} value={step.duration ?? 1.2} min={0.1} max={60} step={0.1} unit="s" onCommit={(duration) => save({ duration })} />}</Field>
      <Field label={t("steps.gesture")} hint={t("steps.gestureHint")}>{(id) => (
        <select id={id} className="ui-input" value={step.gesture} onChange={(e) => save({ gesture: e.target.value })}>{GESTURES.map((g) => <option key={g} value={g}>{t(`steps.gesture.${g}`)}</option>)}</select>
      )}</Field>
      {status?.status === "collides" && <CollisionList items={status.collisions!} index={index} />}
      {status?.why?.map((w) => <p key={w} className="steps-warn">{w}</p>)}
      {step.warnings?.map((w) => <p key={w} className="steps-warn">{w}</p>)}
    </>
  );
}

function unit(v: readonly number[]) {
  const n = Math.hypot(...v);
  return n > 0 ? v.map((x) => x / n) : [0, 0, 1];
}

// --- Lista de materiales ------------------------------------------------------------------------

const grams = (g: number) => (g >= 1000 ? `${num(g / 1000, 2)} kg` : `${num(g, g < 10 ? 2 : 1)} g`);

export function BomPanel() {
  const bom = useSteps((s) => s.bom);
  const [busy, setBusy] = useState(false);
  if (!bom) return <p className="muted">{t("shell.working")}</p>;
  const save = async () => {
    setBusy(true);
    const r = await run<Bom>("steps.bom", { csv: true });
    setBusy(false);
    if (r?.url) Object.assign(document.createElement("a"), { href: r.url, download: "" }).click();
  };
  return (
    <>
      <table className="steps-bom">
        <thead><tr><th scope="col">{t("steps.qty")}</th><th scope="col">{t("steps.part")}</th><th scope="col">{t("steps.mass")}</th></tr></thead>
        <tbody>{bom.items.map((r) => (
          <tr key={r.parts[0]}>
            <td>{r.quantity}</td>
            <th scope="row"><button type="button" title={r.name} onClick={() => void run("view.select", { parts: r.parts })}>{r.name}</button><small>{r.material ?? t("steps.noMaterial")}</small></th>
            <td>{r.assumed && "≈ "}{grams(r.total_g)}</td>
          </tr>
        ))}</tbody>
        <tfoot><tr><td>{bom.pieces}</td><th scope="row">{t("steps.total")}</th><td>{grams(bom.total_kg * 1000)}</td></tr></tfoot>
      </table>
      {bom.warning && <p className="steps-warn">{bom.warning}</p>}
      <Button icon={DownloadSimple} busy={busy} onClick={() => void save()}>{t("steps.csv")}</Button>
    </>
  );
}

export const totalSeconds = (list: Step[]) => list.reduce((s, x) => s + seconds(x), 0);
