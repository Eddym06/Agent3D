/** Lo que comparten la búsqueda y el laminado a mano: tener OrcaSlicer y saber en qué impresora se imprime. */
import { DownloadSimple } from "@phosphor-icons/react";
import { type ReactNode, useEffect, useState } from "react";
import { run } from "../../core/api";
import { ask, useDownloading } from "../../core/downloads";
import { t } from "../../core/i18n";
import { Button, Empty, Field } from "../../ui";
import { setRecipe, usePrint } from "./state";

interface Slicer { available: boolean; download: { version: string; bytes: number } | null }

export function NeedSlicer({ children }: { children: ReactNode }) {
  const [slicer, setSlicer] = useState<Slicer | null>(null);
  const busy = useDownloading("print.install_slicer");
  const refresh = () => run<Slicer>("print.slicer", {}, { quiet: true }).then((s) => s && setSlicer(s));
  useEffect(() => { if (!busy) void refresh(); }, [busy]);
  if (!slicer) return <p className="muted">{t("shell.working")}</p>;
  if (slicer.available) return children;
  const d = slicer.download!, mb = Math.round(d.bytes / 1e6);
  const offer = () => ask({ command: "print.install_slicer", title: t("print.installTitle", { v: d.version }), note: t("print.installBody"), items: [{ name: "OrcaSlicer", mb }], done: refresh });
  return (
    <Empty title={t("print.noSlicer")}><p>{t("print.noSlicerHint")}</p>
      <Button icon={DownloadSimple} busy={busy} onClick={offer}>{t("print.install")}</Button></Empty>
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
