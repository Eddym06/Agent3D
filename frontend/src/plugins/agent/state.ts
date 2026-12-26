import { create } from "zustand";
import type { Event } from "../../core/contract.gen";
import type { Camera } from "../../core/contract.gen";
import { getScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { hideFlashes } from "../team/flash";
import { useTeam } from "../team/state";

export interface Intent { id: string; command: string; title: string; kind: string; targets: string[]; wait: boolean; at: number; error?: string; /** Nombre de la IA, si trabaja en equipo. */ by?: string }

export const useAgent = create<{
  /** Lo último de cada una; "" es la IA que no ha dicho su nombre. */
  intents: Record<string, Intent>;
  log: Intent[];
  /** Hay un cursor en pantalla que confirmará la llegada. */
  present: boolean;
}>(() => ({ intents: {}, log: [], present: false }));

const post = (path: string, body?: Blob) =>
  fetch(`/api/x/agent/${path}`, { method: "POST", body }).catch(() => undefined);

export const arrived = (id: string) => void post(`arrived/${id}?hidden=${document.hidden}`);

interface CaptureRequest { id: string; width: number; height: number; camera: Camera | null; layers: boolean }

export function onAgentEvent(e: Event) {
  if (e.type === "agent.intent") {
    const intent = { ...(e.data as unknown as Omit<Intent, "at">), at: Date.now(), by: e.by ?? undefined };
    // Hablar con el equipo no ocurre en ninguna pieza: el cursor se queda donde estaba.
    if (intent.command.startsWith("team.")) { if (intent.wait) arrived(intent.id); return; }
    useAgent.setState((s) => ({ intents: { ...s.intents, [intent.by ?? ""]: intent }, log: intent.kind === "query" ? s.log : [intent, ...s.log].slice(0, 40) }));
    // Sin cursor en pantalla que vaya a llegar, no se la hace esperar.
    const shown = useAgent.getState().present && (!intent.by || useTeam.getState().team.members.some((m) => m.name === intent.by));
    if (intent.wait && !shown) arrived(intent.id);
    // El registro vive fuera del almacén principal: este toque hace que la barra lateral se recalcule.
    useStore.setState({});
  } else if (e.type === "agent.failed") {
    const { tool, message } = e.data as { tool: string; message: string };
    useAgent.setState((s) => {
      const i = s.log.findIndex((x) => x.by === (e.by ?? undefined) && (x.command.replaceAll(".", "_") === tool || x.command === tool));
      return i < 0 ? s : { log: s.log.with(i, { ...s.log[i]!, error: message }) };
    });
  } else if (e.type === "agent.capture") {
    const { id, camera, ...size } = e.data as unknown as CaptureRequest;
    const scene = getScene();
    if (!scene) return;
    // El destello de lo que se acaba de cambiar es para la persona: en la imagen de la IA falsearía los colores.
    const show = hideFlashes();
    scene.capture({ ...size, camera: camera ?? undefined })
      .finally(show)
      .then((blob) => post(`captures/${id}`, blob))
      .catch((err) => console.error("No se pudo capturar la escena", err));
  }
}
