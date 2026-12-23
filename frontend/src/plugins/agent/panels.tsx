import { ArrowCounterClockwise, ChatTeardropText, Check, Trash } from "@phosphor-icons/react";
import { run } from "../../core/api";
import type { Annotation } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Button, Empty, IconButton } from "../../ui";
import { startNote, useAgent } from "./state";

const focusPart = (id: string) => { void run("view.select", { parts: [id] }); void getScene()?.fit([id]); };

export function Activity() {
  const log = useAgent((s) => s.log);
  const parts = useStore((s) => s.document?.parts);
  return (
    <ol className="agent-log">
      {log.slice(0, 12).map((x) => {
        const first = x.targets[0];
        const name = first && parts?.[first]?.name;
        return (
          <li key={x.id}>
            <span>{x.title}</span>
            {name && <button type="button" onClick={() => focusPart(first)}>{name}{x.targets.length > 1 && ` +${x.targets.length - 1}`}</button>}
            {x.error && <span className="agent-error">{t("agent.failed")}: {x.error}</span>}
            <time dateTime={new Date(x.at).toISOString()}>{new Date(x.at).toLocaleTimeString("es", { hour: "2-digit", minute: "2-digit" })}</time>
          </li>
        );
      })}
    </ol>
  );
}

export const NoteActions = () => <IconButton icon={ChatTeardropText} label={t("agent.addNote")} keys="N" onClick={() => startNote(useStore.getState())} />;

export function Notes() {
  const notes = Object.values(useStore((s) => s.document?.annotations) ?? {});
  const parts = useStore((s) => s.document?.parts);
  const { showResolved, openNote } = useAgent();
  const resolved = notes.filter((n) => n.resolved).length;
  const shown = notes.filter((n) => showResolved || !n.resolved);
  const open = (n: Annotation) => {
    useAgent.setState({ openNote: openNote === n.id ? null : n.id });
    if (n.anchor.part && openNote !== n.id) void getScene()?.fit([n.anchor.part]);
  };
  return (
    <>
      {shown.length === 0 && <Empty title={t("agent.noNotes")}><p>{t("agent.noNotesHint")}</p></Empty>}
      <ul className="agent-notes">
        {shown.map((n, i) => (
          <li key={n.id} data-resolved={n.resolved || undefined}>
            <button type="button" className="agent-note" aria-pressed={openNote === n.id} onClick={() => open(n)}>
              <span className="agent-badge" data-author={n.author}>{i + 1}</span>
              <span><small>{n.author === "agent" ? t("agent.name") : t("agent.you")}{n.anchor.part && ` · ${parts?.[n.anchor.part]?.name ?? ""}`}</small>{n.text}</span>
            </button>
            <IconButton icon={n.resolved ? ArrowCounterClockwise : Check} label={t(n.resolved ? "agent.reopen" : "agent.resolve")}
              onClick={() => void run("annotations.edit", { note: n.id, resolved: !n.resolved })} />
            <IconButton icon={Trash} label={t("agent.delete")} onClick={() => void run("annotations.delete", { note: n.id })} />
          </li>
        ))}
      </ul>
      {resolved > 0 && <Button variant="ghost" onClick={() => useAgent.setState({ showResolved: !showResolved })}>
        {showResolved ? t("agent.hideResolved") : t("agent.showResolved", { n: resolved })}</Button>}
    </>
  );
}
