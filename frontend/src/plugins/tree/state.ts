import { create } from "zustand";
import { call, run } from "../../core/api";
import type { Event, JobInfo } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { visibleSelection } from "../viewer/state";

export interface Notice { code: string; message: string }
export const useTree = create<{
  closed: ReadonlySet<string>;
  query: string;
  renaming: string | null;
  notices: Notice[];
}>(() => ({ closed: new Set(), query: "", renaming: null, notices: [] }));

export function setOpen(group: string, open: boolean) {
  const closed = new Set(useTree.getState().closed);
  if (open) closed.delete(group); else closed.add(group);
  useTree.setState({ closed });
}

interface ImportResult { parts?: number; warnings?: Notice[] }

/** Los avisos de una importación se quedan a la vista hasta que alguien los cierra: un aviso flotante se pierde. */
export function onImport(e: Event) {
  if (e.type === "project.opened") {
    useTree.setState({ closed: new Set(), query: "", renaming: null, notices: [] });
    return;
  }
  if (e.type !== "job.updated") return;
  const job = (e.data as { job: JobInfo }).job;
  if (!["import.step", "import.mesh"].includes(job.command) || job.status !== "done") return;
  const { parts = 0, warnings = [] } = job.result as ImportResult;
  useTree.setState({ notices: warnings });
  useStore.getState().toast({ kind: "ok", message: t("tree.imported", { n: parts }), hint: warnings.length ? t("tree.withNotices", { n: warnings.length }) : undefined });
  if (warnings.length) useStore.getState().setUi({ left: true });
}

export const hideParts = (parts: string[]) => parts.length > 0 && void run("parts.set_visible", { parts, visible: false });
export const isolateParts = (parts: string[]) => parts.length > 0 && void run("parts.isolate", { parts });
export const showAll = () => void run("parts.show_all");
export const drop = (parts: string[]) => void run("parts.drop_to_plane", { parts });

export async function deleteParts(parts = visibleSelection()) {
  if (!parts.length) return;
  if (await run("parts.delete", { parts })) useStore.getState().toast({ kind: "info", message: t("tree.deleted", { n: parts.length }), hint: t("tree.undoHint") });
}

export async function groupParts(parts = visibleSelection()) {
  const doc = useStore.getState().document;
  if (!doc || !parts.length) return;
  const parents = new Set(parts.map((id) => doc.parts[id]!.parent));
  try {
    const { result } = await call<{ id: string }>("groups.create", { name: t("tree.newGroup"), parts, parent: parents.size === 1 ? [...parents][0] : null });
    setOpen(result.id, true);
    useTree.setState({ renaming: result.id });
  } catch { /* El aviso ya se mostró. */ }
}
