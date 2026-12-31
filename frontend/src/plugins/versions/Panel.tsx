import { ArrowsLeftRight, ArrowUUpLeft, BookmarkSimple, ClockCounterClockwise, DotsThree, Plus } from "@phosphor-icons/react";
import { useState } from "react";
import { num, t } from "../../core/i18n";
import { run } from "../../core/api";
import { getScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Button, Dialog, Empty, IconButton, MenuButton } from "../../ui";
import { ago, type Change, compare, comparing, type Diff, refresh, remove, restore, save, showing, useVersions, type Version } from "./state";
import "./versions.css";

const set = useVersions.setState;

/** Deja la lista de versiones a la vista, esté en la vista que esté. */
export function openVersions() {
  const s = useStore.getState();
  if (s.ui.advanced) { if (!s.ui.left) s.setUi({ left: true }); }
  else {
    s.setUi({ parts: true });
    if (s.session?.mode !== "assemble") { s.patchSession({ mode: "assemble" }); void run("view.set", { mode: "assemble" }); }
  }
  if (!useStore.getState().ui.closedSections.includes("versions.list")) useStore.getState().toggleSection("versions.list");
}

/** Vista sencilla: las versiones, a un toque en la barra de arriba. */
export function VersionButton() {
  const show = useStore((s) => !s.ui.advanced && Object.keys(s.document?.parts ?? {}).length > 0);
  return show ? <IconButton icon={ClockCounterClockwise} label={t("versions.title")} onClick={openVersions} /> : null;
}

export const VersionActions = () => (
  <IconButton icon={Plus} label={t("versions.save")} onClick={() => { set({ naming: true }); const ui = useStore.getState().ui; if (!ui.closedSections.includes("versions.list")) useStore.getState().toggleSection("versions.list"); }} />
);

function NameForm({ value = "", action, why, onDone, onCancel }: { value?: string; action: string; why?: boolean; onDone: (name: string, note: string) => void; onCancel: () => void }) {
  const [name, setName] = useState(value), [note, setNote] = useState("");
  return (
    <form className="versions-form" onSubmit={(e) => { e.preventDefault(); if (name.trim()) onDone(name.trim(), note.trim()); }} onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); onCancel(); } }}>
      <input className="ui-input" name="version-name" autoFocus aria-label={t("versions.name")} placeholder={t("versions.namePlaceholder")} maxLength={80} value={name} onChange={(e) => setName(e.target.value)} onFocus={(e) => e.target.select()} />
      {why && <input className="ui-input" name="version-note" aria-label={t("versions.why")} placeholder={t("versions.why")} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} />}
      <div><Button type="submit" disabled={!name.trim()}>{action}</Button><Button variant="ghost" onClick={onCancel}>{t("ui.cancel")}</Button></div>
    </form>
  );
}

function Row({ v, open }: { v: Version; open: boolean }) {
  const editing = useVersions((s) => s.editing === v.id), locale = document.documentElement.lang || "es";
  if (editing) return <li><NameForm value={v.auto ? "" : v.name} action={t("versions.rename")} onCancel={() => set({ editing: null })} onDone={(name) => { set({ editing: null }); void run("versions.edit", { version: v.id, name }); }} /></li>;
  return (
    <li data-on={open || undefined} data-auto={v.auto || undefined}>
      <button type="button" className="versions-row" aria-pressed={open} data-tip={t(open ? "versions.close" : "versions.compare")} onClick={() => void compare(open ? null : v.id)}>
        <span className="versions-dot" data-author={v.author} aria-hidden />
        <span className="versions-name">{v.auto ? t("versions.auto") : v.name}</span>
        <time dateTime={v.created}>{ago(v.created, locale)}</time>
        <span className="sr-only">{t(v.author === "agent" ? "versions.byAgent" : "versions.byYou")}</span>
        {v.note && <small>{v.note}</small>}
      </button>
      <MenuButton data-icon aria-label={t("versions.more", { name: v.name })} items={[
        { label: t(open ? "versions.close" : "versions.compare"), icon: ArrowsLeftRight, run: () => void compare(open ? null : v.id) },
        { label: t("versions.restore"), icon: ArrowUUpLeft, run: () => void restore(v) },
        { label: t(v.auto ? "versions.keep" : "versions.rename"), run: () => set({ editing: v.id }) },
        null,
        { label: t("versions.delete"), run: () => set({ removing: v }) },
      ]}><DotsThree size={16} weight="bold" aria-hidden /></MenuButton>
    </li>
  );
}

export function VersionsPanel() {
  const { list, naming, removing } = useVersions(), base = useStore((s) => (comparing(s) ? showing(s)?.base : undefined));
  const [all, setAll] = useState(false);
  if (!list) { void refresh(); return null; }
  const named = list.filter((v) => !v.auto), autos = list.filter((v) => v.auto), shown = all ? list : [...named, ...autos.slice(0, named.length ? 2 : 4)].sort((a, b) => b.created.localeCompare(a.created));
  return (
    <>
      {naming && <NameForm why action={t("versions.save")} onCancel={() => set({ naming: false })} onDone={(n, note) => void save(n, note)} />}
      {!list.length && !naming && <Empty title={t("versions.none")}><p>{t("versions.noneHint")}</p><Button icon={BookmarkSimple} onClick={() => set({ naming: true })}>{t("versions.save")}</Button></Empty>}
      {list.length > 0 && <ul className="versions-list">{shown.map((v) => <Row key={v.id} v={v} open={v.id === base} />)}</ul>}
      {list.length > shown.length && <Button variant="ghost" onClick={() => setAll(true)}>{t("versions.all", { n: list.length })}</Button>}
      <Dialog open={removing !== null} onClose={() => set({ removing: null })} title={t("versions.deleteTitle", { name: removing?.name ?? "" })} actions={<>
        <Button onClick={() => set({ removing: null })}>{t("ui.cancel")}</Button>
        <Button variant="danger" onClick={() => void remove(removing!)}>{t("versions.deleteIt")}</Button>
      </>}><p className="muted">{t("versions.deleteBody")}</p></Dialog>
    </>
  );
}

function say(c: Change): string {
  const materials = useStore.getState().document?.materials ?? {};
  if (c.what === "moved") return [c.mm! > 1e-3 && `${num(c.mm!, 2)} mm`, c.deg! > 1e-2 && `${num(c.deg!, 1)}°`].filter(Boolean).join(" · ");
  if (c.what === "shape") {
    const [a, b] = c.volume!, d = a ? (b / a - 1) * 100 : 0;
    return Math.abs(d) < 0.05 ? t("versions.sameVolume") : t("versions.volume", { d: `${d > 0 ? "+" : ""}${num(d, 1)}` });
  }
  const name = (v: unknown) => (v == null ? t("versions.nothing") : c.what === "material" ? materials[String(v)]?.name ?? String(v) : c.what === "finish" ? t(`versions.finish.${String(v)}`) : typeof v === "boolean" ? t(v ? "versions.yes" : "versions.no") : typeof v === "number" ? num(v) : String(v));
  return c.what === "purchase" || c.what === "supply" ? "" : `${name(c.from)} → ${name(c.to)}`;
}

const focus = (part: string) => { if (useStore.getState().document?.parts[part]) { void run("view.select", { parts: [part] }); void getScene()?.fit([part]); } };

/** Qué cambió desde la versión abierta, en el panel derecho. */
export function DiffPanel() {
  const { diff } = useVersions();
  if (!diff) return <p className="muted" role="status">{t("versions.comparing")}</p>;
  const [a, b] = diff.mass_kg, rows: [keyof Diff, string][] = [["joints", "versions.joints"], ["steps", "versions.steps"], ["materials", "versions.materials"], ["annotations", "versions.notes"], ["cables", "versions.cables"]];
  return (
    <>
      {diff.summary.same && <Empty title={t("versions.same")}><p>{t("versions.sameHint")}</p></Empty>}
      <ul className="versions-diff">
        {diff.removed.map((p) => <li key={p.part} data-kind="removed"><span><strong>{p.name}</strong><small>{t("versions.removed")}</small></span></li>)}
        {diff.added.map((p) => <li key={p.part} data-kind="added"><button type="button" onClick={() => focus(p.part)}><strong>{p.name}</strong><small>{t("versions.added")}</small></button></li>)}
        {diff.changed.map((p) => (
          <li key={p.part} data-kind="changed"><button type="button" onClick={() => focus(p.part)}><strong>{p.name}</strong>
            {p.changes.map((c) => <small key={c.what}>{t(`versions.what.${c.what}`)}<span className="mono">{say(c)}</span></small>)}
          </button></li>
        ))}
      </ul>
      {rows.map(([key, label]) => {
        const n = diff[key] as { added: string[]; removed: string[]; changed: string[] } | undefined;
        return n && <p key={key} className="versions-other"><span className="muted">{t(label)}</span><span>{(["added", "removed", "changed"] as const).filter((k) => n[k].length).map((k) => t(`versions.n.${k}`, { n: n[k].length })).join(", ")}</span></p>;
      })}
      {Math.abs(a - b) > 1e-6 && <p className="versions-other"><span className="muted">{t("versions.mass")}</span><span className="mono">{num(a, 3)} → {num(b, 3)} kg</span></p>}
    </>
  );
}
