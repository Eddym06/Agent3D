import { ArrowClockwise, ArrowCounterClockwise, CloudSlash, MagnifyingGlass, SidebarSimple, X } from "@phosphor-icons/react";
import { AnimatePresence, motion } from "motion/react";
import { Component, type ReactNode, useEffect, useRef, useState } from "react";
import { run } from "../core/api";
import { t } from "../core/i18n";
import { matchKeys, type Panel, registry } from "../core/plugins";
import { useStore } from "../core/store";
import { Button, IconButton, MenuButton, Progress, Section, Segmented, Toasts, Tooltips } from "../ui";
import { FilePickers, fileMenu, openDropped } from "./files";
import { Palette, togglePalette } from "./Palette";
import { Welcome } from "./Welcome";
import "./shell.css";

/** Un panel que falla no se lleva por delante la aplicación. */
class Guard extends Component<{ name: string; children: ReactNode }, { failed: boolean }> {
  override state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  override componentDidCatch(e: unknown) { console.error(`Falló «${this.props.name}»`, e); }
  override render() {
    if (!this.state.failed) return this.props.children;
    return <div className="ui-section-body" role="alert"><p>{t("shell.panelFailed")}</p>
      <Button onClick={() => this.setState({ failed: false })}>{t("shell.retry")}</Button></div>;
  }
}

function usePanels(slot: Panel["slot"]): Panel[] {
  const key = useStore((s) => registry.panels
    .filter((p) => p.slot === slot && (!p.modes || p.modes.includes(s.session?.mode ?? "")) && (!p.when || p.when(s)))
    .map((p) => p.id).join("|"));
  return key ? key.split("|").map((id) => registry.panels.find((p) => p.id === id)!) : [];
}

function ProjectName() {
  const name = useStore((s) => s.document?.name ?? "");
  const [draft, setDraft] = useState<string | null>(null);
  const commit = () => {
    if (draft?.trim() && draft.trim() !== name) void run("project.rename", { name: draft.trim() });
    setDraft(null);
  };
  return <input className="project-name" name="project-name" aria-label={t("shell.projectName")} value={draft ?? name} maxLength={120} spellCheck={false}
    onChange={(e) => setDraft(e.target.value)} onBlur={commit}
    onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); if (e.key === "Escape") { setDraft(null); requestAnimationFrame(() => (document.activeElement as HTMLElement)?.blur()); } }} />;
}

function TopBar() {
  const mode = useStore((s) => s.session?.mode ?? "assemble");
  const history = useStore((s) => s.history);
  const dirty = useStore((s) => s.dirty);
  const path = useStore((s) => s.path);
  const ui = useStore((s) => s.ui);
  const setUi = useStore((s) => s.setUi);
  return (
    <header className="top">
      <div className="top-left">
        <span className="brand">Agent3D</span><span className="top-sep" />
        <MenuButton items={fileMenu()}>{t("shell.file")}</MenuButton>
        <ProjectName />
        <span className="save-state" role="status">{dirty ? t("shell.unsaved") : path ? t("shell.saved") : ""}</span>
      </div>
      {registry.modes.length > 1 ? (
        <Segmented label={t("shell.modes")} value={mode} options={registry.modes.map((m) => ({ value: m.id, label: m.label, icon: m.icon }))}
          onChange={(m) => { useStore.getState().patchSession({ mode: m }); void run("view.set", { mode: m }); }} />
      ) : <span />}
      <div className="top-right">
        <IconButton icon={ArrowCounterClockwise} keys="Ctrl Z" disabled={!history.can_undo} onClick={() => void run("project.undo")}
          label={history.undo_label ? t("shell.undoWhat", { what: history.undo_label }) : t("shell.undo")} />
        <IconButton icon={ArrowClockwise} keys="Ctrl ⇧ Z" disabled={!history.can_redo} onClick={() => void run("project.redo")}
          label={history.redo_label ? t("shell.redoWhat", { what: history.redo_label }) : t("shell.redo")} />
        {registry.top.map((Item, i) => <Guard key={i} name="top"><Item /></Guard>)}
        <IconButton icon={MagnifyingGlass} label={t("shell.palette")} keys="Ctrl K" onClick={togglePalette} />
        <span className="top-sep" />
        <IconButton icon={SidebarSimple} label={t("shell.left")} pressed={ui.left} onClick={() => setUi({ left: !ui.left })} />
        <span style={{ scale: "-1 1", display: "flex" }}>
          <IconButton icon={SidebarSimple} label={t("shell.right")} pressed={ui.right} onClick={() => setUi({ right: !ui.right })} />
        </span>
      </div>
    </header>
  );
}

function Side({ side }: { side: "left" | "right" }) {
  const panels = usePanels(side);
  // Sin piezas no hay detalles que enseñar: la bienvenida se queda sola.
  const empty = useStore((s) => side === "right" && s.document !== null && Object.keys(s.document.parts).length === 0);
  const open = useStore((s) => s.ui[side]) && panels.length > 0 && !empty;
  return (
    <aside className="side" data-side={side} aria-label={t(side === "left" ? "shell.left" : "shell.right")} hidden={!open}>
      <div className="side-inner">
        {panels.map((p) => (
          <Section key={p.id} id={p.id} title={p.title} folded={p.folded} actions={p.actions && <p.actions />}>
            <Guard name={p.id}><p.component /></Guard>
          </Section>
        ))}
      </div>
    </aside>
  );
}

function ViewTools() {
  const mode = useStore((s) => s.session?.mode ?? "");
  const tools = registry.tools.filter((x) => !x.modes || x.modes.includes(mode));
  if (!tools.length) return null;
  return (
    <div className="view-tools" role="toolbar" aria-label={t("shell.viewTools")}>
      {tools.map((x, i) => (
        <span key={x.id} style={{ display: "contents" }}>
          {i > 0 && tools[i - 1]!.group !== x.group && <span className="view-tools-sep" />}
          <Guard name={x.id}><x.component /></Guard>
        </span>
      ))}
    </div>
  );
}

function Jobs() {
  const jobs = useStore((s) => s.jobs);
  const active = Object.values(jobs).filter((j) => !j.finished);
  useEffect(() => {
    const base = "Agent3D";
    const j = active[0];
    document.title = j ? `${j.progress == null ? "" : `${Math.round(j.progress * 100)} % · `}${j.title} · ${base}` : base;
  });
  return (
    <div className="jobs" aria-live="polite">
      <AnimatePresence>
        {active.map((j) => (
          <motion.div key={j.id} className="job" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.2, delay: 0.25 }}>
            <p>{j.title}</p>
            <p>{j.message || t(j.status === "queued" ? "shell.queued" : "shell.working")}</p>
            <IconButton icon={X} label={t("shell.cancelJob", { what: j.title })} onClick={() => void run("jobs.cancel", { job: j.id })} />
            <Progress value={j.progress ?? null} label={j.title} actor={j.actor} />
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}

function View() {
  const status = useStore((s) => s.status);
  const empty = useStore((s) => s.document !== null && Object.keys(s.document.parts).length === 0);
  const overlays = usePanels("overlay");
  const [dropping, setDropping] = useState(false);
  const depth = useRef(0);
  const Viewport = registry.viewport;
  return (
    <main className="view"
      onDragEnter={(e) => { if (e.dataTransfer.types.includes("Files")) { depth.current++; setDropping(true); } }}
      onDragLeave={() => { depth.current = Math.max(0, depth.current - 1); if (!depth.current) setDropping(false); }}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => { e.preventDefault(); depth.current = 0; setDropping(false); void openDropped([...e.dataTransfer.files]); }}>
      <div className="view-canvas" inert={empty}>{Viewport && <Guard name="viewer"><Viewport /></Guard>}</div>
      {!empty && overlays.map((p) => <Guard key={p.id} name={p.id}><p.component /></Guard>)}
      {empty ? <Welcome /> : <ViewTools />}
      {dropping && <div className="drop">{t("shell.drop")}</div>}
      {status === "offline" && <div className="offline" role="alert"><CloudSlash size={16} aria-hidden />{t("shell.offline")}</div>}
      <Jobs />
    </main>
  );
}

function Bottom() {
  const [panel] = usePanels("bottom");
  const empty = useStore((s) => !s.document || Object.keys(s.document.parts).length === 0);
  // Con la franja abierta, en pantallas estrechas los paneles laterales terminan donde ella empieza.
  const ref = useRef<HTMLElement>(null);
  const shown = Boolean(panel) && !empty;
  useEffect(() => {
    const el = ref.current, root = document.documentElement;
    if (!shown || !el) { root.style.setProperty("--bottom", "0px"); return; }
    const size = new ResizeObserver(() => root.style.setProperty("--bottom", `${el.offsetHeight}px`));
    size.observe(el);
    return () => size.disconnect();
  }, [shown]);
  return panel && !empty ? <section ref={ref} className="bottom" aria-label={panel.title}><Guard name={panel.id}><panel.component /></Guard></section> : null;
}

function useShortcuts() {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      const typing = el.matches?.("input:not([type=range]):not([type=checkbox]), textarea, select, [contenteditable]");
      for (const a of registry.actions) {
        if (!a.keys || !matchKeys(a.keys, e)) continue;
        if (typing && !(a.keys.includes("mod") && !["mod+z", "mod+shift+z"].includes(a.keys))) continue;
        if (a.when && !a.when(useStore.getState())) continue;
        if ((e.key === " " || e.key === "Enter") && el.matches?.("button, a, [role=button], input")) continue;
        e.preventDefault();
        a.run();
        return;
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
}

export function App() {
  useShortcuts();
  const theme = useStore((s) => s.ui.theme);
  useEffect(() => {
    if (theme === "system") delete document.documentElement.dataset.theme;
    else document.documentElement.dataset.theme = theme;
  }, [theme]);
  return (
    <>
      <div className="app"><TopBar /><Side side="left" /><View /><Side side="right" /><Bottom /></div>
      {registry.over.map((Layer, i) => <Guard key={i} name="over"><Layer /></Guard>)}<FilePickers /><Palette /><Toasts /><Tooltips />
    </>
  );
}
