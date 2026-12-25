/** Abrir, guardar e importar desde la interfaz. */
import { FilePlus, FloppyDisk, FolderOpen } from "@phosphor-icons/react";
import { useState } from "react";
import { create } from "zustand";
import { call, CommandError, run, runJob, upload } from "../core/api";
import { t } from "../core/i18n";
import { registry } from "../core/plugins";
import { useStore } from "../core/store";
import { Button, Dialog, type MenuItem } from "../ui";

const usePrompt = create<{ ask: null | { proceed: (discard: boolean) => Promise<unknown> } }>(() => ({ ask: null }));

/** Si hay cambios sin guardar pregunta antes; `action` recibe si se descartan. */
export async function guarded(action: (discard: boolean) => Promise<unknown>) {
  if (useStore.getState().dirty) usePrompt.setState({ ask: { proceed: action } });
  else await action(false);
}

type Mode = "replace" | "merge" | "revise";
/** Con un proyecto abierto, un STEP puede ser otro diseño, piezas que faltaban o la versión nueva de este. */
const useMode = create<{ ask: null | { name: string; answer: (mode: Mode | null) => void } }>(() => ({ ask: null }));
export const askMode = (name: string) => new Promise<Mode | null>((answer) => {
  if (Object.keys(useStore.getState().document?.parts ?? {}).length) useMode.setState({ ask: { name, answer } });
  else answer("replace");
});

let input: HTMLInputElement | null = null;
export const pickFiles = () => input?.click();

export async function openPath(path: string) {
  const handler = registry.files.find((h) => h.openPath && h.extensions.some((x) => path.toLowerCase().endsWith(x)));
  if (handler) return void (await handler.openPath!(path));
  await guarded((discard) => /\.a3d$/i.test(path)
    ? run("project.open", { path, discard })
    : runJob("import.step", { path, discard }).catch(() => undefined));
}

export async function openDropped(files: File[]) {
  const project = files.find((f) => /\.a3d$/i.test(f.name));
  const step = files.find((f) => /\.(step|stp)$/i.test(f.name));
  const json = files.find((f) => /\.json$/i.test(f.name));
  const extension = (f: File) => /\.[^.]+$/.exec(f.name)?.[0].toLowerCase() ?? "";
  const handler = !project && !step && registry.files.find((h) => files.some((f) => h.extensions.includes(extension(f))));
  if (handler) {
    await handler.open(files.filter((f) => handler.extensions.includes(extension(f))));
    return;
  }
  if (!project && !step) {
    useStore.getState().toast({ kind: "error", message: t("files.unsupported"), hint: t("files.supported") });
    return;
  }
  try {
    if (project) return await openPath(await upload(project));
    const [path, manifest] = await Promise.all([upload(step!), json ? upload(json) : null]);
    const mode = await askMode(step!.name);
    if (!mode) return;
    if (mode !== "replace") return void (await runJob("import.step", { path, manifest, mode }).catch(() => undefined));
    await guarded((discard) => runJob("import.step", { path, manifest, discard }).catch(() => undefined));
  } catch (e) {
    if (!(e instanceof CommandError)) useStore.getState().toast({ kind: "error", message: t("core.uploadFailed") });
  }
}

export async function save(): Promise<boolean> {
  try {
    await call("project.save", {}, { quiet: true });
  } catch (e) {
    const err = (e as CommandError).error;
    // El nombre ya existe en la carpeta del usuario: se guarda con un sufijo en vez de pisar el otro archivo.
    if (err?.code === "file_exists") {
      const name = useStore.getState().document!.name.replace(/[^\p{L}\p{N}_\- ]+/gu, "").trim() || "proyecto";
      const ok = await run("project.save", { path: `${name} ${new Date().toISOString().slice(0, 16).replace(/[:T]/g, "-")}.a3d` });
      if (!ok) return false;
    } else {
      useStore.getState().toast({ kind: "error", message: err?.message ?? t("core.offline"), hint: err?.hint ?? undefined });
      return false;
    }
  }
  useStore.getState().toast({ kind: "ok", message: t("files.saved") });
  return true;
}

export const newProject = () => guarded((discard) => run("project.new", { discard }));

export const fileMenu = (): (MenuItem | null)[] => [
  { label: t("files.new"), icon: FilePlus, run: () => void newProject() },
  { label: t("files.open"), icon: FolderOpen, keys: "Ctrl O", run: pickFiles },
  ...registry.actions.filter((a) => a.id === "cad.open").map((a) => ({ label: a.label, icon: a.icon, run: a.run })),
  null,
  { label: t("files.save"), icon: FloppyDisk, keys: "Ctrl S", run: () => void save() },
  ...registry.actions.filter((a) => a.id === "exports.open").map((a) => ({ label: a.label, icon: a.icon, disabled: !a.when!(useStore.getState()), run: a.run })),
];

export function FilePickers() {
  const ask = usePrompt((s) => s.ask);
  const [busy, setBusy] = useState(false);
  const mode = useMode((s) => s.ask);
  const choose = (m: Mode | null) => { const a = useMode.getState().ask; useMode.setState({ ask: null }); a?.answer(m); };
  const close = () => usePrompt.setState({ ask: null });
  return (
    <>
      <input type="file" name="files" hidden multiple accept={[".a3d", ".step", ".stp", ".json", ...registry.files.flatMap((h) => h.extensions)].join(",")} ref={(el) => { input = el; }}
        onChange={(e) => { const f = [...(e.target.files ?? [])]; e.target.value = ""; if (f.length) void openDropped(f); }} />
      <Dialog open={mode !== null} onClose={() => choose(null)} title={t("files.modeTitle", { name: mode?.name ?? "" })} actions={<>
        <Button onClick={() => choose("replace")}>{t("files.modeNew")}</Button>
        <span style={{ flex: 1 }} />
        <Button onClick={() => choose("merge")}>{t("files.modeAdd")}</Button>
        <Button variant="primary" onClick={() => choose("revise")}>{t("files.modeUpdate")}</Button>
      </>}><p className="muted">{t("files.modeBody")}</p></Dialog>
      <Dialog open={ask !== null} onClose={close} title={t("files.unsavedTitle")} actions={<>
        <Button variant="danger" disabled={busy} onClick={() => { const a = ask!; close(); void a.proceed(true); }}>{t("files.discard")}</Button>
        <span style={{ flex: 1 }} />
        <Button onClick={close}>{t("ui.cancel")}</Button>
        <Button variant="primary" busy={busy} onClick={async () => {
          const a = ask!;
          setBusy(true);
          const ok = await save();
          setBusy(false);
          if (ok) { close(); void a.proceed(false); }
        }}>{t("files.saveAndGo")}</Button>
      </>}><p className="muted">{t("files.unsavedBody")}</p></Dialog>
    </>
  );
}
