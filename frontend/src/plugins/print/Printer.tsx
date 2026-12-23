/** Lo que comparten la búsqueda y el laminado a mano: tener OrcaSlicer y saber en qué impresora se imprime. */
import { DownloadSimple } from "@phosphor-icons/react";
import { type ReactNode, useEffect, useState } from "react";
import { run, runJob } from "../../core/api";
import { t } from "../../core/i18n";
import { Button, Dialog, Empty, Field } from "../../ui";
import { quiet, setRecipe, usePrint } from "./state";

interface Slicer { available: boolean; download: { version: string; bytes: number } | null }

export function NeedSlicer({ children }: { children: ReactNode }) {
  const [slicer, setSlicer] = useState<Slicer | null>(null);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const refresh = () => run<Slicer>("print.slicer", {}, { quiet: true }).then((s) => s && setSlicer(s));
  useEffect(() => { void refresh(); }, []);
  if (!slicer) return <p className="muted">{t("shell.working")}</p>;
  if (slicer.available) return children;
  const install = async () => {
    setAsking(false);
    setBusy(true);
    await quiet(runJob("print.install_slicer", {}, { confirmed: true }));
    setBusy(false);
    void refresh();
  };
  return (
    <>
      <Empty title={t("print.noSlicer")}><p>{t("print.noSlicerHint")}</p>
        <Button icon={DownloadSimple} busy={busy} onClick={() => setAsking(true)}>{t("print.install")}</Button></Empty>
      <Dialog open={asking} onClose={() => setAsking(false)} title={t("print.installTitle", { v: slicer.download!.version })} actions={<>
        <Button onClick={() => setAsking(false)}>{t("ui.cancel")}</Button>
        <Button variant="primary" onClick={() => void install()}>{t("print.download")}</Button>
      </>}><p className="muted">{t("print.installBody", { mb: Math.round(slicer.download!.bytes / 1048576) })}</p></Dialog>
    </>
  );
}

export function PrinterField() {
  const printer = usePrint((s) => s.setup.printer), [search, setSearch] = useState(""), [found, setFound] = useState<{ name: string }[]>([]);
  useEffect(() => {
    const id = setTimeout(() => void run<{ printers: typeof found }>("print.profiles", { search }, { quiet: true }).then((r) => setFound(r?.printers ?? [])), 200);
    return () => clearTimeout(id);
  }, [search]);
  return (
    <Field label={t("print.printer")} wide>{(id) => (
      <><input id={id} key={printer} className="ui-input" list={`${id}-list`} placeholder={t("print.search")} defaultValue={printer}
        onChange={(e) => { setSearch(e.target.value); if (found.some((p) => p.name === e.target.value)) void setRecipe({ printer: e.target.value }); }} />
        <datalist id={`${id}-list`}>{found.map((p) => <option key={p.name} value={p.name} />)}</datalist></>
    )}</Field>
  );
}
