import { CaretRight, Eye, EyeSlash, FolderSimplePlus, MagnifyingGlass, Selection as SelectionIcon, X } from "@phosphor-icons/react";
import { memo, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { run } from "../../core/api";
import { t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { Empty, IconButton } from "../../ui";
import { clearSelection, select, setHover, useViewer, visibleSelection } from "../viewer/state";
import { ancestors, flatten, type Row, rowParts } from "./rows";
import { groupParts, isolateParts, setOpen, showAll, useTree } from "./state";
import "./tree.css";

const NONE: string[] = [];
const doc = () => useStore.getState().document as Doc;

export function TreeActions() {
  const hidden = useStore((s) => Object.values(s.document?.parts ?? {}).some((p) => !p.visible));
  const some = useStore((s) => (s.session?.selection.parts.length ?? 0) > 0);
  return (
    <>
      {hidden && <IconButton icon={Eye} label={t("tree.showAll")} keys="⇧ H" onClick={showAll} />}
      <IconButton icon={FolderSimplePlus} label={t("tree.group")} disabled={!some} onClick={() => void groupParts()} />
    </>
  );
}

export function Notices() {
  const notices = useTree((s) => s.notices);
  return <ul className="tree-notices">{notices.map((n, i) => <li key={i}>{n.message}</li>)}</ul>;
}

export const NoticeActions = () => <IconButton icon={X} label={t("tree.dismissNotices")} onClick={() => { useTree.setState({ notices: [] }); useStore.setState({}); }} />;

const ItemName = ({ row, renaming }: { row: Row; renaming: boolean }) => {
  if (!renaming) return <span className="tree-name">{row.name}</span>;
  const finish = (value: string | null, el: HTMLElement) => {
    if (useTree.getState().renaming !== row.id) return;
    const name = value?.trim();
    const tree = el.closest<HTMLElement>("[role=tree]");
    useTree.setState({ renaming: null });
    if (name && name !== row.name) void run(row.kind === "part" ? "parts.rename" : "groups.rename", { [row.kind]: row.id, name });
    tree?.focus({ preventScroll: true });
  };
  return <input name="rename" className="ui-input tree-rename" defaultValue={row.name} aria-label={t("tree.rename")} maxLength={120} autoFocus spellCheck={false}
    onFocus={(e) => e.target.select()} onBlur={(e) => finish(e.target.value, e.target)} onClick={(e) => e.stopPropagation()} onDoubleClick={(e) => e.stopPropagation()}
    onKeyDown={(e) => {
      e.stopPropagation();
      if (e.key === "Enter") finish(e.currentTarget.value, e.currentTarget);
      if (e.key === "Escape") finish(null, e.currentTarget);
    }} />;
};

const Item = memo(function Item({ row, selected, active, renaming, tab }: { row: Row; selected: boolean; active: boolean; renaming: boolean; tab: string }) {
  const hovered = useViewer((s) => row.kind === "part" && s.hover?.part === row.id);
  return (
    <li id={tab} role="treeitem" className="tree-row" aria-level={row.depth + 1} aria-selected={selected} aria-expanded={row.kind === "group" ? row.open : undefined}
      data-id={row.id} data-hidden={!row.visible || undefined} data-hover={hovered || undefined} data-active={active || undefined}
      style={{ paddingLeft: 6 + row.depth * 14 }}>
      {row.kind === "group"
        ? <button type="button" className="tree-caret" tabIndex={-1} aria-hidden data-caret><CaretRight size={11} /></button>
        : <span className="tree-caret" />}
      <ItemName row={row} renaming={renaming} />
      {row.kind === "group" && <small className="mono">{row.count}</small>}
      <button type="button" className="tree-act" tabIndex={-1} data-act="isolate" data-tip={t("tree.isolate")} aria-label={t("tree.isolate")}><SelectionIcon size={14} aria-hidden /></button>
      <button type="button" className="tree-act" tabIndex={-1} data-act="eye" data-tip={t(row.visible ? "tree.hide" : "tree.show")} aria-label={t(row.visible ? "tree.hide" : "tree.show")}>
        {row.visible ? <Eye size={14} aria-hidden /> : <EyeSlash size={14} aria-hidden />}
      </button>
    </li>
  );
}, (a, b) => a.selected === b.selected && a.active === b.active && a.renaming === b.renaming && a.tab === b.tab
  && a.row.id === b.row.id && a.row.name === b.row.name && a.row.depth === b.row.depth && a.row.visible === b.row.visible && a.row.open === b.row.open && a.row.count === b.row.count);

const toggleEye = (row: Row) => void run("parts.set_visible", { parts: rowParts(doc(), row), visible: !row.visible });

export function Tree() {
  const document = useStore((s) => s.document);
  const selection = useStore((s) => s.session?.selection.parts ?? NONE);
  const { closed, query, renaming } = useTree();
  const search = useDeferredValue(query);
  const parts = document?.parts, groups = document?.groups;
  const rows = useMemo(() => (document ? flatten(document, closed, search) : []), [parts, groups, closed, search]);
  const chosen = useMemo(() => new Set(selection), [selection]);
  const [active, setActive] = useState<string | null>(null);
  const anchor = useRef<string | null>(null);
  const own = useRef(false);
  const list = useRef<HTMLUListElement>(null);
  const many = Object.keys(parts ?? {}).length > 8;

  const byId = useMemo(() => new Map(rows.map((r) => [r.id, r])), [rows]);
  const isSelected = (row: Row) => {
    if (row.kind === "part") return chosen.has(row.id);
    if (!chosen.size || !document) return false;
    const inside = rowParts(document, row);
    return inside.length > 0 && inside.every((id) => chosen.has(id));
  };
  const reveal = (id: string) => list.current?.querySelector(`[data-id="${CSS.escape(id)}"]`)?.scrollIntoView({ block: "nearest" });

  // Lo elegido en el 3D o por la IA se despliega y se trae a la vista.
  useEffect(() => {
    if (own.current) { own.current = false; return; }
    const last = selection.at(-1);
    if (!last || !document) return;
    const shut = ancestors(document, last).filter((g) => closed.has(g));
    if (shut.length) useTree.setState({ closed: new Set([...closed].filter((g) => !shut.includes(g))) });
    setActive(last);
    anchor.current = last;
    requestAnimationFrame(() => reveal(last));
  }, [selection]);

  const pick = (row: Row, e: { shiftKey: boolean; ctrlKey: boolean; metaKey: boolean }, extend = false, again = false) => {
    own.current = true;
    setActive(row.id);
    const from = anchor.current ? rows.findIndex((r) => r.id === anchor.current) : -1;
    if ((e.shiftKey || extend) && from >= 0) {
      const to = rows.indexOf(row);
      select(rows.slice(Math.min(from, to), Math.max(from, to) + 1).flatMap((r) => rowParts(doc(), r)));
      return;
    }
    anchor.current = row.id;
    const ids = rowParts(doc(), row);
    if (e.ctrlKey || e.metaKey) select(ids, [], isSelected(row) ? "remove" : "add");
    // Pulsar otra vez la única elegida la suelta y vuelve a enseñar todas.
    else if (again && ids.length === selection.length && isSelected(row)) clearSelection();
    else select(ids);
    // Si la selección no cambia, el efecto no se ejecuta y no hay nada que saltarse.
    requestAnimationFrame(() => { own.current = false; });
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.target !== list.current || e.ctrlKey || e.metaKey || e.altKey) return;
    const i = active ? rows.findIndex((r) => r.id === active) : -1;
    const row = rows[i];
    const go = (n: number) => {
      const next = rows[Math.min(Math.max(n, 0), rows.length - 1)];
      if (next) { pick(next, { shiftKey: e.shiftKey, ctrlKey: false, metaKey: false }); requestAnimationFrame(() => reveal(next.id)); }
    };
    switch (e.key) {
      case "ArrowDown": go(i + 1); break;
      case "ArrowUp": go(i < 0 ? 0 : i - 1); break;
      case "Home": go(0); break;
      case "End": go(rows.length - 1); break;
      case "ArrowRight":
        if (row?.kind === "group") { if (row.open) go(i + 1); else setOpen(row.id, true); }
        break;
      case "ArrowLeft":
        if (row?.kind === "group" && row.open) setOpen(row.id, false);
        else if (row) for (let k = i - 1; k >= 0; k--) if (rows[k]!.depth < row.depth) { go(k); break; }
        break;
      case "F2": case "Enter": if (row) useTree.setState({ renaming: row.id }); break;
      case " ": if (row) toggleEye(row); break;
      default: return;
    }
    e.preventDefault();
    e.stopPropagation();
  };

  const rowAt = (e: { target: EventTarget }) => byId.get((e.target as Element).closest<HTMLElement>("[data-id]")?.dataset.id ?? "");
  if (!document || !Object.keys(document.parts).length) return <Empty title={t("tree.empty")}><p>{t("tree.emptyHint")}</p></Empty>;
  return (
    <>
      {many && (
        <div className="tree-search">
          <MagnifyingGlass size={14} aria-hidden />
          <input name="tree-search" className="ui-input" type="search" value={query} placeholder={t("tree.search")} aria-label={t("tree.search")} spellCheck={false}
            onChange={(e) => useTree.setState({ query: e.target.value })}
            onKeyDown={(e) => {
              if (e.key === "Escape") { e.stopPropagation(); if (query) useTree.setState({ query: "" }); else e.currentTarget.blur(); }
              if (e.key === "ArrowDown" && rows[0]) { e.preventDefault(); list.current?.focus(); pick(rows[0], { shiftKey: false, ctrlKey: false, metaKey: false }); }
              if (e.key === "Enter") select(rows.filter((r) => r.kind === "part").map((r) => r.id));
            }} />
        </div>
      )}
      {rows.length === 0 && <p className="muted">{t("tree.noMatch", { q: query })}</p>}
      <ul ref={list} role="tree" className="tree" tabIndex={0} aria-label={t("tree.title")} aria-multiselectable aria-activedescendant={active && byId.has(active) ? `tree-${active}` : undefined}
        onKeyDown={onKeyDown}
        onPointerOver={(e) => { const r = rowAt(e); setHover(r?.kind === "part" ? { part: r.id, face: null } : null); }}
        onPointerLeave={() => setHover(null)}
        onClick={(e) => {
          const row = rowAt(e);
          if (!row) return;
          const at = e.target as Element;
          const act = at.closest<HTMLElement>("[data-act]")?.dataset.act;
          if (act === "eye") toggleEye(row);
          else if (act === "isolate") isolateParts(rowParts(document, row));
          else if (at.closest("[data-caret]")) setOpen(row.id, !row.open);
          else pick(row, e, false, e.detail < 2);
        }}
        onDoubleClick={(e) => {
          const row = rowAt(e);
          if (row && !(e.target as Element).closest("button")) void getScene()?.fit(rowParts(document, row));
        }}>
        {rows.map((r) => <Item key={r.id} tab={`tree-${r.id}`} row={r} selected={isSelected(r)} active={active === r.id} renaming={renaming === r.id} />)}
      </ul>
    </>
  );
}

export const renameSelected = () => {
  const [id] = visibleSelection();
  if (id) { useStore.getState().setUi({ left: true }); useTree.setState({ renaming: id, query: "" }); }
};
