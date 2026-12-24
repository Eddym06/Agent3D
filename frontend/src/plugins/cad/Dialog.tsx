import { useEffect, useState } from "react";
import { create } from "zustand";
import { call, runJob } from "../../core/api";
import { num, t } from "../../core/i18n";
import { askMode, guarded } from "../../shell/files";
import { Button, Dialog, Empty, Progress, Segmented } from "../../ui";
import "./cad.css";

interface Found { solidworks: boolean; open_now: boolean; total: number; files: { path: string; name: string }[] }
interface Brought { joints: Record<string, number>; notes: string[]; check?: { cad_mass_kg: number | null; mass_kg: number; parts_in_place: string } }

const useCad = create<{ open: boolean }>(() => ({ open: false }));
export const openCad = () => useCad.setState({ open: true });

export function CadDialog() {
  return useCad((s) => s.open) ? <Body /> : null;
}

function Body() {
  const [query, setQuery] = useState(""), [found, setFound] = useState<Found>(), [path, setPath] = useState(""), [up, setUp] = useState<"y" | "z" | "x">("y");
  const [busy, setBusy] = useState(false), [done, setDone] = useState<Brought>();
  useEffect(() => {
    let live = true;
    const wait = setTimeout(() => void call<Found>("cad.find", { query }, { quiet: true }).then((r) => { if (live) setFound(r.result); }, () => undefined), 180);
    return () => { live = false; clearTimeout(wait); };
  }, [query]);
  const close = () => useCad.setState({ open: false });
  const bring = async () => {
    const mode = await askMode(path.split(/[\\/]/).at(-1)!);
    if (!mode) return;
    const go = async (discard: boolean) => {
      setBusy(true);
      try { setDone(await runJob<Brought>("cad.convert", { path, up, mode, discard })); } catch { /* El aviso ya lo pone runJob */ } finally { setBusy(false); }
    };
    if (mode === "replace") await guarded(go); else await go(false);
  };
  const moving = Object.entries(done?.joints ?? {}).reduce((n, [kind, k]) => n + (kind === "fixed" ? 0 : k), 0);
  const kg = (v: number | null | undefined) => (v == null ? "—" : `${num(v, 3)} kg`);
  if (done) return (
    <Dialog open onClose={close} title={t("cad.done")} actions={<Button variant="primary" onClick={close}>{t("cad.close")}</Button>}>
      <dl className="cad-facts">
        <dt>{t("cad.parts")}</dt><dd>{done.check?.parts_in_place}</dd>
        <dt>{t("cad.joints")}</dt><dd>{moving}</dd>
        <dt>{t("cad.mass")}</dt><dd>{kg(done.check?.mass_kg)} / {kg(done.check?.cad_mass_kg)}</dd>
      </dl>
      {done.notes.length > 0 && <><strong>{t("cad.notes")}</strong><ul className="cad-notes">{done.notes.map((n) => <li key={n}>{n}</li>)}</ul></>}
    </Dialog>
  );
  return (
    <Dialog open onClose={() => { if (!busy) close(); }} title={t("cad.title")} actions={<>
      <Button disabled={busy} onClick={close}>{t("ui.cancel")}</Button>
      <Button variant="primary" busy={busy} disabled={!path || !found?.solidworks || found.open_now} onClick={() => void bring()}>{t("cad.bring")}</Button>
    </>}>
      {found && !found.solidworks ? <Empty title={t("cad.missing")}>{t("cad.missingHint")}</Empty> : busy ? <Progress value={null} label={t("cad.busy")} /> : <>
        <p className="muted">{found?.open_now ? t("cad.openNow") : t("cad.body")}</p>
        <input className="ui-input" name="cad-search" value={query} placeholder={t("cad.search")} aria-label={t("cad.search")} onChange={(e) => setQuery(e.target.value)} />
        <div className="cad-list">
          {found?.files.map((f) => <button type="button" key={f.path} aria-pressed={f.path === path} onClick={() => setPath(f.path)}>{f.name}<small title={f.path}><bdi>{f.path}</bdi></small></button>)}
          {found && !found.files.length && <Empty title={t("cad.none")}>{t("cad.noneHint")}</Empty>}
          {found && found.total > found.files.length && <p className="muted">{t("cad.more", { n: found.total - found.files.length })}</p>}
        </div>
        <div className="cad-up"><span>{t("cad.up")}</span><Segmented label={t("cad.up")} value={up} onChange={setUp} options={(["y", "z", "x"] as const).map((v) => ({ value: v, label: v.toUpperCase() }))} /></div>
      </>}
    </Dialog>
  );
}
