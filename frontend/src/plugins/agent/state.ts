import { create } from "zustand";
import type { Anchor, Event } from "../../core/contract.gen";
import type { Camera } from "../../core/contract.gen";
import { t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { type Store, useStore } from "../../core/store";

export interface Intent { id: string; command: string; title: string; kind: string; targets: string[]; wait: boolean; at: number; error?: string }

export const useAgent = create<{
  intent: Intent | null;
  log: Intent[];
  draft: Anchor | null;
  openNote: string | null;
  showResolved: boolean;
  /** Hay un cursor en pantalla que confirmará la llegada. */
  present: boolean;
}>(() => ({ intent: null, log: [], draft: null, openNote: null, showResolved: false, present: false }));

const post = (path: string, body?: Blob) =>
  fetch(`/api/x/agent/${path}`, { method: "POST", body }).catch(() => undefined);

export const arrived = (id: string) => void post(`arrived/${id}?hidden=${document.hidden}`);

interface CaptureRequest { id: string; width: number; height: number; camera: Camera | null; layers: boolean }

export function onAgentEvent(e: Event) {
  if (e.type === "agent.intent") {
    const intent = { ...(e.data as unknown as Omit<Intent, "at">), at: Date.now() };
    useAgent.setState((s) => ({ intent, log: intent.kind === "query" ? s.log : [intent, ...s.log].slice(0, 40) }));
    if (intent.wait && !useAgent.getState().present) arrived(intent.id);
    // El registro vive fuera del almacén principal: este toque hace que la barra lateral se recalcule.
    useStore.setState({});
  } else if (e.type === "agent.failed") {
    const { tool, message } = e.data as { tool: string; message: string };
    useAgent.setState((s) => {
      const i = s.log.findIndex((x) => x.command.replaceAll(".", "_") === tool || x.command === tool);
      return i < 0 ? s : { log: s.log.with(i, { ...s.log[i]!, error: message }) };
    });
  } else if (e.type === "agent.capture") {
    const { id, camera, ...size } = e.data as unknown as CaptureRequest;
    const scene = getScene();
    if (!scene) return;
    scene.capture({ ...size, camera: camera ?? undefined })
      .then((blob) => post(`captures/${id}`, blob))
      .catch((err) => console.error("No se pudo capturar la escena", err));
  }
}

/** Abre el editor de nota sobre lo seleccionado. */
export function startNote(s: Store) {
  const face = s.session?.selection.faces[0];
  const part = face?.part ?? s.session?.selection.parts[0];
  if (!part) {
    s.toast({ kind: "info", message: t("agent.pickFirst") });
    return;
  }
  useAgent.setState({ draft: { part, face: face?.face ?? null, point: null } });
}
