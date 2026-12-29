/** Conexión con el servidor. `run` es la única forma de cambiar algo. */
import type { CommandResponse, Event, JobInfo } from "./contract.gen";
import { t } from "./i18n";
import { useStore } from "./store";

export const clientId = Math.random().toString(36).slice(2, 10);

export interface ApiError { code: string; message: string; hint?: string | null; details?: unknown }

export class CommandError extends Error {
  constructor(readonly error: ApiError) { super(error.message); }
}

type Listener = (e: Event) => void;
const listeners = new Set<Listener>();
export function onEvent(fn: Listener): () => void {
  listeners.add(fn);
  return () => void listeners.delete(fn);
}

export interface RunOptions { quiet?: boolean; confirmed?: boolean }

/** Ejecuta un comando. Si falla muestra el aviso (salvo quiet) y lanza CommandError. */
export async function call<T = unknown>(name: string, params: object = {}, opts: RunOptions = {}): Promise<CommandResponse & { result: T }> {
  let res: CommandResponse;
  try {
    const r = await fetch(`/api/commands/${name}`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ params, actor: "human", client: clientId, confirmed: opts.confirmed ?? false }),
    });
    res = r.headers.get("content-type")?.includes("json") ? await r.json() : Promise.reject(new Error(String(r.status)));
    res = await res;
    if (!("ok" in res)) throw new Error(String(r.status));
  } catch {
    res = { ok: false, command: name, revision: 0, result: null, job: null, error: { code: "offline", message: t("core.offline"), hint: t("core.offlineHint") } } as unknown as CommandResponse;
  }
  if (!res.ok) {
    const error = res.error as unknown as ApiError;
    if (!opts.quiet) useStore.getState().toast({ kind: "error", message: error.message, hint: error.hint ?? undefined });
    throw new CommandError(error);
  }
  return res as CommandResponse & { result: T };
}

/** Como `call`, pero devuelve el resultado, o undefined si falló (el aviso ya se mostró). Para botones. */
export async function run<T = unknown>(name: string, params: object = {}, opts: RunOptions = {}): Promise<T | undefined> {
  try {
    return (await call<T>(name, params, opts)).result;
  } catch (e) {
    if (e instanceof CommandError) return undefined;
    throw e;
  }
}

/** Lanza un trabajo y espera a que termine. El progreso se ve en store.jobs. */
export async function runJob<T = unknown>(name: string, params: object = {}, opts: RunOptions = {}): Promise<T> {
  const buffered = new Map<string, JobInfo>();
  let settle: ((j: JobInfo) => void) | null = null;
  let id: string | null = null;
  const off = onEvent((e) => {
    if (e.type !== "job.updated") return;
    const job = (e.data as { job: JobInfo }).job;
    if (!job.finished) return;
    if (id === null) buffered.set(job.id, job);
    else if (job.id === id) settle?.(job);
  });
  try {
    const { job } = await call(name, params, opts);
    if (!job) throw new Error(`${name} no es un trabajo`);
    id = job.id;
    const done = buffered.get(id) ?? (await new Promise<JobInfo>((r) => { settle = r; }));
    if (done.status !== "done") {
      const error = (done.error as ApiError | null) ?? { code: "cancelled", message: t("core.cancelled") };
      // «live_replaced» no es un fallo: otra ventana o la IA encendió después la que se está viendo.
      if (!opts.quiet && done.status === "failed" && error.code !== "live_replaced") useStore.getState().toast({ kind: "error", message: error.message, hint: error.hint ?? undefined });
      throw new CommandError(error);
    }
    return done.result as T;
  } finally {
    off();
  }
}

export async function upload(file: File): Promise<string> {
  const body = new FormData();
  body.append("file", file);
  const r = await fetch("/api/files", { method: "POST", body });
  const data = await r.json().catch(() => null);
  if (!r.ok || !data?.path) {
    const error: ApiError = data?.error ?? { code: "upload", message: t("core.uploadFailed") };
    useStore.getState().toast({ kind: "error", message: error.message, hint: error.hint ?? undefined });
    throw new CommandError(error);
  }
  return data.path;
}

let delay = 500;
let stopped = false;

export function connect(): () => void {
  stopped = false;
  let ws: WebSocket | undefined;
  let timer = 0;
  const open = () => {
    ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/events`);
    ws.onmessage = (m) => {
      const event = JSON.parse(m.data) as Event;
      useStore.getState().apply(event);
      if (event.type === "hello") { delay = 500; useStore.getState().setStatus("online"); }
      for (const fn of listeners) fn(event);
    };
    ws.onclose = () => {
      if (stopped) return;
      useStore.getState().setStatus("offline");
      timer = window.setTimeout(open, delay);
      delay = Math.min(delay * 1.7, 8000);
    };
  };
  open();
  return () => { stopped = true; clearTimeout(timer); ws?.close(); };
}
