/** Franja inferior: el programa, sus errores y el monitor serie. */
import { ArrowBendDownLeft, Hammer, Warning, WarningCircle } from "@phosphor-icons/react";
import { useEffect, useMemo, useRef, useState } from "react";
import { run } from "../../core/api";
import { num, t } from "../../core/i18n";
import { Button, Dialog, IconButton, Segmented } from "../../ui";
import { lines } from "./highlight";
import { activeBoard, activeFile, boardsOf, compile, edit, installTools, saveDraft, useBench, useCircuit, useElectronics } from "./state";
import type { BoardState, Build, Issue } from "./types";
import "./electronics.css";

const issuesOf = (b: Build | undefined) => [...(b?.errors ?? []), ...(b?.warnings ?? [])];

/** Texto con colores debajo y un campo transparente encima: se escribe en el campo y se lee el texto. */
function Editor({ board, file, text, issues, goto }: { board: string; file: string; text: string; issues: Issue[]; goto: { line: number; column: number; n: number } | null }) {
  const area = useRef<HTMLTextAreaElement>(null), box = useRef<HTMLDivElement>(null);
  const rows = useMemo(() => lines(text), [text]);
  const marks = useMemo(() => {
    const out = new Map<number, Issue>();
    for (const i of issues) if (i.file === file && i.line && !(out.get(i.line)?.severity === "error")) out.set(i.line, i);
    return out;
  }, [issues, file]);
  useEffect(() => {
    const el = area.current;
    if (!goto || !el) return;
    const at = text.split("\n").slice(0, goto.line - 1).reduce((n, l) => n + l.length + 1, 0) + Math.max(goto.column - 1, 0);
    el.focus({ preventScroll: true });
    el.setSelectionRange(at, at);
    box.current?.querySelector(`[data-line="${goto.line}"]`)?.scrollIntoView({ block: "center" });
    // Solo al pedirlo: al teclear, el texto cambia y el cursor es de quien escribe.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [goto]);
  const released = useRef(false); // Tras Escape, el tabulador vuelve a servir para salir.
  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    const el = e.currentTarget;
    if (e.key === "Escape") { released.current = true; return; }
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); void compile(); return; }
    const insert = (s: string) => { e.preventDefault(); document.execCommand("insertText", false, s); };
    if (e.key === "Tab" && !e.shiftKey && !released.current) insert("  ");
    else if (e.key === "Enter" && !e.nativeEvent.isComposing) {
      const line = el.value.slice(el.value.lastIndexOf("\n", el.selectionStart - 1) + 1, el.selectionStart);
      insert("\n" + (/^[ \t]*/.exec(line)![0]) + (/\{\s*$/.test(line) ? "  " : ""));
    }
    if (e.key !== "Tab") released.current = false;
  };
  return (
    <div className="elec-editor" ref={box}>
      <div className="elec-code" style={{ "--digits": String(rows.length).length } as React.CSSProperties}>
        <pre aria-hidden>{rows.map((row, i) => {
          const mark = marks.get(i + 1);
          return (
            <div key={i} data-line={i + 1} data-level={mark?.severity}><i>{i + 1}</i><code>{row.map((k, n) => (k.kind ? <span key={n} data-kind={k.kind}>{k.text}</span> : k.text))}{"\n"}</code></div>
          );
        })}</pre>
        <textarea ref={area} value={text} spellCheck={false} autoCapitalize="off" autoCorrect="off" wrap="off" aria-label={t("elec.codeOf", { file })} aria-describedby="elec-keys"
          onChange={(e) => edit(board, file, e.target.value)} onBlur={() => { released.current = false; void saveDraft(); }} onKeyDown={onKeyDown} />
        <span id="elec-keys" className="sr-only">{t("elec.keys")}</span>
      </div>
    </div>
  );
}

function Issues({ build, stale, onGoto }: { build: Build | undefined; stale: boolean; onGoto: (i: Issue) => void }) {
  if (!build) return <p className="muted">{t("elec.notCompiled")}</p>;
  const all = issuesOf(build);
  return (
    <>
      {stale && <p className="muted">{t("elec.staleBuild")}</p>}
      {build.ok && !stale && <p className="elec-ok">{t("elec.compiled")}{build.size.flash_max ? <span className="muted"> {t("elec.size", { flash: num((build.size.flash! / build.size.flash_max) * 100, 0), ram: num((build.size.ram! / build.size.ram_max!) * 100, 0) })}</span> : null}</p>}
      <ul className="elec-issues" data-stale={stale || undefined}>
        {all.map((i, n) => (
          <li key={n} data-level={i.severity}>
            {i.severity === "error" ? <WarningCircle size={14} aria-hidden /> : <Warning size={14} aria-hidden />}
            <button type="button" disabled={!i.file} onClick={() => onGoto(i)}>
              <b>{i.hint || i.message}</b>
              <small>{i.file ? t("elec.at", { file: i.file, line: i.line ?? 0 }) : t(i.severity === "error" ? "elec.error" : "elec.warning")}{i.hint ? ` · ${i.message}` : ""}</small>
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

function Serial({ board }: { board: string }) {
  const state = useBench()?.components[board] as BoardState | undefined;
  const [text, setText] = useState(""), ref = useRef<HTMLPreElement>(null), stick = useRef(true);
  useEffect(() => { const el = ref.current; if (el && stick.current) el.scrollTop = el.scrollHeight; }, [state?.serial]);
  if (!state) return <p className="muted">{t("elec.serialOff")}</p>;
  const send = () => { if (text) void run("firmware.send", { component: board, text }); setText(""); stick.current = true; };
  return (
    <div className="elec-serial">
      <pre ref={ref} tabIndex={0} role="log" aria-label={t("elec.serial")} onScroll={(e) => { const el = e.currentTarget; stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 24; }}>
        {state.serial.replace(/\r/g, "") || <span className="muted">{t("elec.serialEmpty")}</span>}
      </pre>
      <form onSubmit={(e) => { e.preventDefault(); send(); }}>
        <input className="ui-input mono" value={text} maxLength={500} placeholder={t("elec.serialSend")} aria-label={t("elec.serialSend")} onChange={(e) => setText(e.target.value)} />
        <IconButton icon={ArrowBendDownLeft} label={t("elec.send")} type="submit" disabled={!text} />
      </form>
    </div>
  );
}

export function Code() {
  const circuit = useCircuit(), { catalog, builds, current, tab, draft, compiling, installing, asking, tools } = useElectronics();
  useElectronics((s) => `${s.board} ${s.file}`);
  const [goto, setGoto] = useState<{ line: number; column: number; n: number } | null>(null);
  const board = activeBoard(), file = activeFile(board);
  if (!board) return null;
  const files = circuit.programs[board]?.files ?? {}, names = Object.keys(files), all = boardsOf(circuit, catalog);
  const dirty = draft?.board === board ? draft : null;
  const text = file ? (dirty?.file === file ? dirty.text : files[file]!) : "";
  const build = builds[board], stale = !current[board] || (dirty !== null && dirty.text !== files[dirty.file]);
  const issues = stale ? [] : issuesOf(build), errors = stale ? 0 : build?.errors.length ?? 0;
  const jump = (i: Issue) => {
    useElectronics.setState({ file: i.file });
    setGoto((g) => ({ line: i.line ?? 1, column: i.column ?? 1, n: (g?.n ?? 0) + 1 }));
  };
  return (
    <div className="elec-bottom">
      <div className="elec-program">
        <header>
          {all.length > 1 && <select className="ui-input" aria-label={t("elec.board")} value={board} onChange={(e) => useElectronics.setState({ board: e.target.value, file: null })}>{all.map((id) => <option key={id} value={id}>{circuit.components[id]!.name || id}</option>)}</select>}
          {names.length > 1 ? <Segmented label={t("elec.files")} value={file ?? ""} options={names.map((n) => ({ value: n, label: n }))} onChange={(f) => { void saveDraft(); useElectronics.setState({ file: f }); }} /> : <strong>{file ?? t("elec.program")}</strong>}
          <Button icon={Hammer} busy={compiling || installing} disabled={!file} data-tip-keys="Ctrl ↵" onClick={() => void compile()}>{t(installing ? "elec.installing" : compiling ? "elec.compiling" : "elec.compile")}</Button>
        </header>
        {file ? <Editor key={`${board}/${file}`} board={board} file={file} text={text} issues={issues} goto={goto} />
          : <p className="muted elec-none">{t("elec.noProgram")}</p>}
      </div>
      <div className="elec-out">
        <header><Segmented label={t("elec.output")} value={tab} onChange={(v) => useElectronics.setState({ tab: v })}
          options={[{ value: "errors", label: errors ? t("elec.errorsN", { n: errors }) : t("elec.errors") }, { value: "serial", label: t("elec.serial") }]} /></header>
        <div className="elec-pane">{tab === "errors" ? <Issues build={build} stale={stale && Boolean(build)} onGoto={jump} /> : <Serial board={board} />}</div>
      </div>
      <Dialog open={!!asking} onClose={() => useElectronics.setState({ asking: false })} title={t(asking === "esp32" ? "elec.espTitle" : asking === "stm32" ? "elec.stmTitle" : "elec.installTitle")} actions={<>
        <Button onClick={() => useElectronics.setState({ asking: false })}>{t("ui.cancel")}</Button>
        <Button variant="primary" onClick={() => void installTools()}>{t("elec.install")}</Button>
      </>}><p className="muted">{asking === "esp32" ? t("elec.espBody") : asking === "stm32" ? t("elec.stmBody") : t("elec.installBody", { v: tools?.download?.version ?? "", mb: tools?.download?.mb ?? 0, disk: tools?.download?.disk_mb ?? 0 })}</p></Dialog>
    </div>
  );
}
