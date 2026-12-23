import { Angle, Circle, Eye, EyeSlash, LineSegment, MapPin, Polygon, Ruler, Trash, WarningCircle } from "@phosphor-icons/react";
import { useState } from "react";
import { run } from "../../core/api";
import { t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { IconButton, type IconType } from "../../ui";
import { format } from "./draw";
import { type Kind, type Saved, setActive, useMeasure } from "./state";
import "./measure.css";

const ICON: Record<Kind, IconType> = { distance: Ruler, angle: Angle, radius: Circle, area: Polygon, length: LineSegment, position: MapPin };

export function MeasureTool() {
  const active = useMeasure((s) => s.active);
  return <IconButton icon={Ruler} size={18} label={t("measure.title")} keys="D" pressed={active} onClick={() => setActive(!active)} />;
}

export const PanelActions = () => {
  const list = useMeasure((s) => s.list), shown = list.some((m) => m.visible);
  return list.length > 1 ? <IconButton icon={shown ? Eye : EyeSlash} label={t(shown ? "measure.hideAll" : "measure.showAll")} onClick={() => { for (const m of list) if (m.visible === shown) void run("measure.update", { measure: m.id, visible: !shown }); }} /> : null;
};

function Row({ m }: { m: Saved }) {
  const open = useMeasure((s) => s.open === m.id), Icon = ICON[m.kind], [name, setName] = useState<string | null>(null);
  const parts = useStore((s) => s.document?.parts);
  const show = () => {
    useMeasure.setState({ open: open ? null : m.id });
    if (!open && m.status === "ok") void getScene()?.fit([...new Set(m.refs.map((r) => r.part))].filter((p) => parts?.[p]));
  };
  const commit = () => { if (name?.trim() && name.trim() !== m.name) void run("measure.update", { measure: m.id, name: name.trim() }); setName(null); };
  return (
    <li data-open={open || undefined} data-author={m.author}>
      <button type="button" className="measure-row" aria-expanded={open} onClick={show}>
        <Icon size={16} aria-hidden /><span title={m.name}>{m.name}</span>
        {m.status === "ok" ? <b className="mono">{format(m)}</b> : <em><WarningCircle size={14} weight="fill" aria-hidden />{t("measure.lost")}</em>}
      </button>
      <span className="measure-tools">
        {m.status === "ok" && <IconButton icon={m.visible ? Eye : EyeSlash} label={t(m.visible ? "measure.hide" : "measure.show")} onClick={() => void run("measure.update", { measure: m.id, visible: !m.visible })} />}
        <IconButton icon={Trash} label={t("measure.delete")} onClick={() => void run("measure.delete", { measures: [m.id] })} />
      </span>
      {open && (
        <div className="measure-more">
          <input name="measure-name" className="ui-input" aria-label={t("measure.name")} maxLength={80} value={name ?? m.name} onChange={(e) => setName(e.target.value)} onBlur={commit}
            onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); if (e.key === "Escape") { e.stopPropagation(); setName(null); } }} />
          <ul>{m.of.map((x, i) => <li key={i}>{x}</li>)}</ul>
          {m.status === "lost" && <p className="measure-warn">{m.why} {t("measure.last", { v: format({ ...m.last, kind: m.kind }) })}</p>}
          {m.status === "ok" && m.note && <p className="muted">{m.note}</p>}
        </div>
      )}
    </li>
  );
}

export function MeasurePanel() {
  const list = useMeasure((s) => s.list);
  return <ul className="measure-list">{list.map((m) => <Row key={m.id} m={m} />)}</ul>;
}
