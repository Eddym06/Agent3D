/** Ctrl+K: todas las acciones registradas, buscables sin acentos. */
import { useEffect, useMemo, useRef, useState } from "react";
import { create } from "zustand";
import { t } from "../core/i18n";
import { type Action, registry, showKeys } from "../core/plugins";
import { useStore } from "../core/store";
import { Kbd } from "../ui";

const useOpen = create<{ open: boolean }>(() => ({ open: false }));
export const togglePalette = () => useOpen.setState((s) => ({ open: !s.open }));

const plain = (s: string) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

export function filterActions(actions: Action[], query: string): Action[] {
  const words = plain(query).split(/\s+/).filter(Boolean);
  const score = (a: Action) => (plain(a.label).startsWith(words[0] ?? "") ? 0 : 1);
  return actions
    .filter((a) => { const hay = plain(`${a.label} ${a.keywords ?? ""}`); return words.every((w) => hay.includes(w)); })
    .sort((a, b) => score(a) - score(b));
}

export function Palette() {
  const open = useOpen((s) => s.open);
  const ref = useRef<HTMLDialogElement>(null);
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const items = useMemo(
    () => (open ? filterActions(registry.actions.filter((a) => a.id !== "shell.palette" && (!a.when || a.when(useStore.getState()))), query) : []), [open, query]);
  useEffect(() => {
    if (open) { setQuery(""); setIndex(0); ref.current?.showModal(); } else ref.current?.close();
  }, [open]);
  useEffect(() => { ref.current?.querySelector("[aria-selected=true]")?.scrollIntoView({ block: "nearest" }); }, [index]);
  const pick = (a?: Action) => { if (a) { useOpen.setState({ open: false }); a.run(); } };
  return (
    <dialog ref={ref} className="ui-dialog palette" aria-label={t("shell.palette")} onClose={() => useOpen.setState({ open: false })}
      onPointerDown={(e) => { if (e.target === ref.current) ref.current.close(); }}>
      <input name="palette" role="combobox" aria-expanded aria-controls="palette-list" aria-activedescendant={items[index] ? `pal-${items[index].id}` : undefined}
        aria-label={t("shell.paletteHint")} placeholder={t("shell.paletteHint")} value={query}
        onChange={(e) => { setQuery(e.target.value); setIndex(0); }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            setIndex((i) => (i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % (items.length || 1));
          } else if (e.key === "Enter") { e.preventDefault(); pick(items[index]); }
          e.stopPropagation();
        }} />
      {items.length ? (
        <ul id="palette-list" role="listbox" aria-label={t("shell.palette")}>
          {items.map((a, i) => (
            <li key={a.id} id={`pal-${a.id}`} role="option" aria-selected={i === index} onPointerMove={() => i !== index && setIndex(i)} onClick={() => pick(a)}>
              {a.icon ? <a.icon size={16} aria-hidden /> : <span style={{ width: 16 }} />}{a.label}{a.keys && <Kbd>{showKeys(a.keys)}</Kbd>}
            </li>
          ))}
        </ul>
      ) : <p className="palette-none">{t("shell.paletteNone", { q: query })}</p>}
    </dialog>
  );
}
