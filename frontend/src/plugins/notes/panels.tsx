import { ArrowCounterClockwise, ArrowUUpLeft, ChatTeardropText, Check, PencilSimple, Trash, WarningCircle } from "@phosphor-icons/react";
import { run } from "../../core/api";
import type { Annotation } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button, Empty, IconButton } from "../../ui";
import { imageOf } from "./Overlay";
import { cancelNote, closeNote, drawOn, openNote, sinceText, startNote, useNotes } from "./state";
import "./notes.css";

/** «Cambiar»: la forma que tiene la persona de pedirle algo a la IA señalándolo. */
export function ChangeButton() {
  const on = useNotes((s) => !!s.draft?.request), empty = useStore((s) => Object.keys(s.document?.parts ?? {}).length === 0);
  if (empty) return null;
  return <Button variant="ghost" icon={ChatTeardropText} pressed={on} onClick={() => (on ? cancelNote() : startNote("auto", true))}>{t("notes.change")}</Button>;
}

export const NoteActions = () => <>
  <IconButton icon={PencilSimple} label={t("notes.drawNew")} keys="⇧ N" onClick={() => startNote("draw")} />
  <IconButton icon={ChatTeardropText} label={t("notes.new")} keys="N" onClick={() => startNote()} />
</>;

function Row({ n, i }: { n: Annotation; i: number }) {
  const open = useNotes((s) => s.open === n.id), since = sinceText(useNotes((s) => s.since[n.id]));
  const name = useStore((s) => (n.anchor?.part ? s.document?.parts[n.anchor.part]?.name : undefined));
  return (
    <li data-open={open || undefined} data-resolved={n.resolved || undefined}>
      <button type="button" className="notes-row" aria-expanded={open} onClick={() => (open ? closeNote() : void openNote(n.id))}>
        <span className="notes-badge" data-author={n.author}>{i + 1}</span>
        <span><small>{t(n.author === "agent" ? "notes.agent" : "notes.you")}{name && ` · ${name}`}{n.request && ` · ${t(n.resolved ? "notes.done" : "notes.waiting")}`}</small><span className="notes-text">{n.text || t("notes.drawing")}</span></span>
        {since && <span className="notes-moved" role="img" aria-label={since} data-tip={since}><WarningCircle size={16} weight="fill" aria-hidden /></span>}
      </button>
      {open && (
        <div className="notes-more">
          {n.reply && <p>{t("notes.answer", { what: n.reply })}</p>}
          {since && <p className="notes-warn">{since}</p>}
          {n.view?.capture && <button type="button" className="notes-thumb" onClick={() => useNotes.setState({ picture: n.id })}><img src={imageOf(n)} alt={t("notes.enlarge")} loading="lazy" /></button>}
          <div className="notes-buttons">
            {n.view && <Button icon={ArrowUUpLeft} onClick={() => void openNote(n.id)}>{t("notes.return")}</Button>}
            {n.view && <IconButton icon={PencilSimple} label={t("notes.reply")} onClick={() => void drawOn(n.id)} />}
            <IconButton icon={n.resolved ? ArrowCounterClockwise : Check} label={t(n.resolved ? "notes.reopen" : "notes.resolve")} onClick={() => void run("annotations.edit", { note: n.id, resolved: !n.resolved })} />
            <IconButton icon={Trash} label={t("notes.delete")} onClick={() => { closeNote(); void run("annotations.delete", { note: n.id }); }} />
          </div>
        </div>
      )}
    </li>
  );
}

export function Notes() {
  const notes = Object.values(useStore((s) => s.document?.annotations) ?? {}) as Annotation[], showResolved = useNotes((s) => s.showResolved);
  const resolved = notes.filter((n) => n.resolved).length, shown = notes.filter((n) => showResolved || !n.resolved);
  return (
    <>
      {shown.length === 0 && <Empty title={t("notes.none")}><p>{t("notes.noneHint")}</p></Empty>}
      {shown.length > 0 && <ul className="notes-list">{shown.map((n, i) => <Row key={n.id} n={n} i={i} />)}</ul>}
      {resolved > 0 && <Button variant="ghost" onClick={() => useNotes.setState({ showResolved: !showResolved })}>{showResolved ? t("notes.hideResolved") : t("notes.showResolved", { n: resolved })}</Button>}
    </>
  );
}
