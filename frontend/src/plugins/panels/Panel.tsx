import { DotsThree, PencilSimple, Trash } from "@phosphor-icons/react";
import { num, t } from "../../core/i18n";
import { run } from "../../core/api";
import { useStore } from "../../core/store";
import { Button, Field, MenuButton, NumberInput, Segmented, Slider, Switch } from "../../ui";
import { type Item, type Panel, shown, use, usePanels, valueOf } from "./state";
import "./panels.css";

const text = (v: unknown, item: Item) => (v == null ? "—" : typeof v === "number" ? num(v, item.digits) : typeof v === "boolean" ? t(v ? "panels.yes" : "panels.no") : String(v));

function Control({ panel, item, index }: { panel: Panel; item: Item; index: number }) {
  const value = usePanels((s) => valueOf(s, panel.id, index, item)), error = usePanels((s) => s.readings[panel.id]?.[index]?.error);
  const send = (v: number | boolean | string) => use(panel.id, index, v);
  const step = item.step ?? (item.min !== null && item.max !== null ? (item.max - item.min) / 200 : 0.1);
  switch (item.kind) {
    case "text": return <p className="muted">{item.text}</p>;
    case "button": return <Button onClick={() => use(panel.id, index)}>{item.label}</Button>;
    case "reading": return <p className="panels-reading"><span>{item.label}</span><span className="mono" data-tip={error} data-bad={error ? true : undefined}>{error ? t("panels.lost") : text(value, item)}{!error && item.unit && <small> {item.unit}</small>}</span></p>;
    case "switch": return <Field label={item.label}>{(id) => <Switch id={id} checked={value === true} onChange={send} />}</Field>;
    case "number": return <Field label={item.label}>{(id) => <NumberInput id={id} value={typeof value === "number" ? value : 0} unit={item.unit || undefined} min={item.min ?? undefined} max={item.max ?? undefined} step={step} digits={item.digits} onCommit={send} />}</Field>;
    case "choice": return item.options.length <= 3 && item.options.every((o) => o.label.length < 14)
      ? <div className="panels-choice"><span className="ui-field-label">{item.label}</span><Segmented label={item.label} value={String(item.options.findIndex((o) => o.value === value))} options={item.options.map((o, i) => ({ value: String(i), label: o.label }))} onChange={(i) => send(item.options[Number(i)]!.value)} /></div>
      : <Field label={item.label}>{(id) => (
        <select className="ui-input" id={id} value={item.options.findIndex((o) => o.value === value)} onChange={(e) => send(item.options[Number(e.target.value)]!.value)}>
          {!item.options.some((o) => o.value === value) && <option value={-1} disabled>{t("panels.choose")}</option>}
          {item.options.map((o, i) => <option key={i} value={i}>{o.label}</option>)}
        </select>)}</Field>;
    case "slider": return (
      <div className="panels-slider"><span className="ui-field-label">{item.label}</span>
        <Slider label={item.label} value={typeof value === "number" ? value : item.min!} min={item.min!} max={item.max!} step={step} onChange={item.live ? send : undefined} onCommit={send} format={(v) => `${num(v, item.digits)}${item.unit ? ` ${item.unit}` : ""}`} />
      </div>);
  }
}

function One({ panel }: { panel: Panel }) {
  const renaming = usePanels((s) => s.renaming === panel.id);
  const rename = (title: string) => { usePanels.setState({ renaming: null }); if (title.trim() && title.trim() !== panel.title) void run("panels.update", { panel: panel.id, title: title.trim() }); };
  return (
    <section className="panels-one" aria-label={panel.title}>
      <header>
        <span className="panels-dot" data-author={panel.author} data-tip={t(panel.author === "agent" ? "panels.byAgent" : "panels.byYou")} />
        {renaming ? <input className="ui-input" name="panel-title" aria-label={t("panels.name")} defaultValue={panel.title} maxLength={60} autoFocus onFocus={(e) => e.target.select()} onBlur={(e) => rename(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); if (e.key === "Escape") { e.stopPropagation(); e.currentTarget.value = panel.title; e.currentTarget.blur(); } }} />
          : <h3>{panel.title}</h3>}
        <MenuButton data-icon aria-label={t("panels.more", { name: panel.title })} items={[
          { label: t("panels.rename"), icon: PencilSimple, run: () => usePanels.setState({ renaming: panel.id }) },
          { label: t("panels.delete"), icon: Trash, run: () => void run("panels.delete", { panel: panel.id }) },
        ]}><DotsThree size={16} weight="bold" aria-hidden /></MenuButton>
      </header>
      {panel.note && <p className="muted">{panel.note}</p>}
      {panel.items.map((item, i) => <Control key={i} panel={panel} item={item} index={i} />)}
    </section>
  );
}

export function PanelsPanel() {
  const panels = usePanels((s) => s.panels);
  const bench = useStore((s) => s.session?.mode);
  return <>{panels.filter((p) => shown([p], bench)).map((p) => <One key={p.id} panel={p} />)}</>;
}
