import { Cube, File as FileIcon, FolderOpen } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { run } from "../core/api";
import { num, t } from "../core/i18n";
import { Button } from "../ui";
import { Loading, Mark } from "../ui/brand";
import { openPath, pickFiles } from "./files";

interface Entry { path: string; name: string; kind: "project" | "step"; bytes: number; modified: number; sample: boolean }

export function Welcome() {
  const [files, setFiles] = useState<Entry[] | null>(null);
  const [opening, setOpening] = useState<string | null>(null);
  useEffect(() => { void run<Entry[]>("project.list_files", {}, { quiet: true }).then((f) => setFiles(f ?? [])); }, []);
  const open = async (f: Entry) => {
    if (opening) return;
    setOpening(f.path);
    await openPath(f.path);
    setOpening(null);
  };
  // El botón dice «prensa»: se busca por nombre, no el primer ejemplo de la lista (van por fecha).
  const sample = files?.find((f) => f.sample && f.kind === "project" && f.name === "prensa.a3d");
  const recent = files?.filter((f) => !f.sample).slice(0, 6) ?? [];
  const samples = files?.filter((f) => f.sample).slice(0, 6) ?? [];
  const list = (title: string, items: Entry[]) => items.length > 0 && (
    <section>
      <h2>{title}</h2>
      <ul className="files">
        {items.map((f) => (
          <li key={f.path}><button type="button" disabled={opening !== null} onClick={() => void open(f)}>
            {f.kind === "project" ? <Cube size={16} aria-hidden /> : <FileIcon size={16} aria-hidden />}
            <span>{f.name}</span><small>{f.bytes < 1e5 ? `${num(Math.ceil(f.bytes / 1024), 0)} KB` : `${num(f.bytes / 1048576, 1)} MB`}</small>
          </button></li>
        ))}
      </ul>
    </section>
  );
  return (
    <div className="welcome">
      {opening && <div className="welcome-opening" role="status"><Loading>{t("welcome.opening", { name: opening.split(/[\\/]/).pop()! })}</Loading></div>}
      <div>
        <div>
          <Mark size={56} />
          <h1>{t("welcome.title")}</h1>
          <p className="welcome-lead">{t("welcome.lead")}</p>
          <div className="welcome-actions">
            <Button variant="primary" icon={FolderOpen} onClick={pickFiles}>{t("welcome.pick")}</Button>
            {sample && <Button busy={opening === sample.path} onClick={() => void open(sample)}>{t("welcome.sample")}</Button>}
          </div>
        </div>
        <div style={{ display: "grid", gap: 24, alignContent: "start", minHeight: 200 }}>
          {list(t("welcome.recent"), recent)}
          {list(t("welcome.samples"), samples)}
        </div>
      </div>
    </div>
  );
}
