import { useState } from "react";
import { create } from "zustand";
import { call, CommandError } from "../../core/api";
import { t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button, Dialog, Segmented } from "../../ui";
import { chosen, flat, type Kind, KINDS, type Made, order, remarks } from "./state";

const useOpen = create<{ open: boolean; kind: Kind; only: boolean }>(() => ({ open: false, kind: "3mf", only: true }));
export const openDownload = () => useOpen.setState({ open: true, only: true });

export function Download() {
  const open = useOpen((s) => s.open);
  return open ? <Body /> : null;
}

function Body() {
  const { kind, only } = useOpen(), doc = useStore((s) => s.document), pick = useStore((s) => JSON.stringify(chosen(s))), toast = useStore((s) => s.toast);
  const { parts, face } = JSON.parse(pick) as ReturnType<typeof chosen>, all = Object.keys(doc?.parts ?? {}), picked = only ? parts : [];
  const [busy, setBusy] = useState(false), [said, setSaid] = useState<{ name: string; notes: string[] } | null>(null), [error, setError] = useState<{ message: string; hint?: string | null } | null>(null);
  const todo = order(kind, all, picked, face), name = parts.length === 1 ? doc!.parts[parts[0]!]!.name : t("exports.many", { n: parts.length });
  const close = () => useOpen.setState({ open: false });
  const again = () => { setSaid(null); setError(null); };
  const go = async () => {
    again();
    setBusy(true);
    try {
      const { result } = await call<Made>(todo!.command, todo!.params, { quiet: true });
      Object.assign(document.createElement("a"), { href: result.url, download: "" }).click();
      const file = result.file.split(/[\\/]/).pop()!, notes = remarks(result);
      if (notes.length) setSaid({ name: file, notes });
      else { close(); toast({ kind: "ok", message: t("exports.done", { name: file }) }); }
    } catch (e) {
      setError(e instanceof CommandError ? e.error : { message: t("core.offline") });
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open onClose={close} title={t("exports.title")} actions={<>
      <Button onClick={close}>{t(said ? "ui.close" : "ui.cancel")}</Button>
      <Button variant="primary" busy={busy} disabled={!todo} onClick={() => void go()}>{t("exports.go")}</Button>
    </>}>
      <fieldset className="exports-kinds" disabled={busy}>
        <legend className="muted">{t("exports.what")}</legend>
        {KINDS.map((k) => (
          <label key={k} data-on={k === kind || undefined}>
            <input type="radio" name="exports-kind" checked={k === kind} onChange={() => { again(); useOpen.setState({ kind: k }); }} />
            <b>{t(`exports.${k}`)}</b><span className="mono">{k.toUpperCase()}</span><small>{t(`exports.${k}Hint`)}</small>
          </label>
        ))}
      </fieldset>
      {parts.length > 0 && parts.length < all.length && <Segmented label={t("exports.which")} value={only ? "some" : "all"} onChange={(v) => { again(); useOpen.setState({ only: v === "some" }); }}
        options={[{ value: "some", label: name }, { value: "all", label: t("exports.all", { n: all.length }) }]} />}
      {flat(kind) && <p className="muted exports-note">{!todo ? t("exports.pickOne") : t(face && picked.length ? "exports.thisFace" : "exports.bigFace")}</p>}
      <div aria-live="polite">
        {error && <p className="exports-warn"><strong>{error.message}</strong>{error.hint && <small>{error.hint}</small>}</p>}
        {said && <div className="exports-warn"><strong>{t("exports.doneBut", { name: said.name })}</strong><ul>{said.notes.map((n) => <li key={n}>{n}</li>)}</ul></div>}
      </div>
    </Dialog>
  );
}
