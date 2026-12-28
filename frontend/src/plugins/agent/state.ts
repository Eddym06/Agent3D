import { create } from "zustand";
import type { Event } from "../../core/contract.gen";
import type { Camera } from "../../core/contract.gen";
import { getScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { hideFlashes } from "../team/flash";
import { benchFor, followIntent, loadFollow, saveFollow } from "./follow";
import { useTeam } from "../team/state";

export interface Page { title: string; name: string; text: string; before: string }
export interface Intent { writes?: { name: string; text: string }[]; id: string; command: string; title: string; kind: string; targets: string[]; wait: boolean; at: number; error?: string; /** Nombre de la IA, si trabaja en equipo. */ by?: string }

export const useAgent = create<{
  /** Lo último de cada una; "" es la IA que no ha dicho su nombre. */
  intents: Record<string, Intent>;
  log: Intent[];
  /** Hay un cursor en pantalla que confirmará la llegada. */
  present: boolean;
  /** La pantalla va donde trabaja la IA. */
  follow: boolean;
  last: Intent | null;
  /** Lo que queda por ver escribirse, en orden. */
  pages: Page[];
}>(() => ({ intents: {}, log: [], present: false, follow: loadFollow(), last: null, pages: [] }));

export function setFollow(follow: boolean) {
  saveFollow(follow);
  useAgent.setState((s) => ({ follow, pages: follow ? s.pages : [] }));
  const { last } = useAgent.getState();
  if (follow && last) followIntent(last);
}
/** La IA acaba de tocar la guía: sus textos se escriben a la vista. */
export const writingGuide = () => { const { last, follow } = useAgent.getState(); return follow && !!last && last.command.startsWith("guide.") && last.command !== "guide.show" && Date.now() - last.at < 20_000; };

/** Lo que había antes de lo que va a escribir: así solo se teclea lo que cambia. */
function before(x: Intent, name: string): string {
  const ext = useStore.getState().document?.ext as { forge?: { parts?: Record<string, { source?: string }> }; electronics?: { programs?: Record<string, { files?: Record<string, string> }> } } | undefined;
  if (name === "source") return x.targets.map((id) => ext?.forge?.parts?.[id]?.source).find(Boolean) ?? "";
  return Object.values(ext?.electronics?.programs ?? {}).map((p) => p.files?.[name]).find(Boolean) ?? "";
}

function attend(x: Intent) {
  if (x.by) return; // Las ayudantes tienen su propia vista en la isla del equipo.
  if (x.kind !== "query" || benchFor(x.command, x.kind)) useAgent.setState({ last: x });
  if (!useAgent.getState().follow) return;
  followIntent(x);
  // La guía se escribe en su propia hoja.
  if (x.command.startsWith("guide.") || !x.writes?.length) return;
  const long = x.writes.filter((w) => w.name === "source" || /\.\w+$/.test(w.name)), short = x.writes.filter((w) => !long.includes(w));
  const pages: Page[] = long.map((w) => ({ title: x.title, name: w.name, text: w.text, before: before(x, w.name) }));
  if (short.length) pages.push({ title: x.title, name: "", text: short.map((w) => w.text).join("\n"), before: "" });
  useAgent.setState((s) => ({ pages: [...s.pages, ...pages].slice(-60) }));
}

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
    attend(intent);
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
