/** Copia local del estado del servidor + preferencias de esta ventana. Solo los eventos lo modifican. */
import { create } from "zustand";
import type { Locale } from "./i18n";
import type { AppState, Document, Event, HistoryInfo, JobInfo, Session } from "./contract.gen";

export type Doc = Required<Document>;
export interface Toast { id: number; kind: "info" | "ok" | "error"; message: string; hint?: string }
export type Theme = "system" | "light" | "dark";

interface UiPrefs {
  theme: Theme; left: boolean; right: boolean; closedSections: string[]; locale: Locale;
  /** La interfaz completa, con todos los bancos y paneles. */
  advanced: boolean;
  /** Vista sencilla: la lista de piezas se abre a petición. */
  parts: boolean;
}

export interface Store {
  status: "connecting" | "online" | "offline";
  revision: number;
  document: Doc | null;
  session: Required<Session> | null;
  history: HistoryInfo;
  path: string | null;
  dirty: boolean;
  jobs: Record<string, JobInfo>;
  toasts: Toast[];
  ui: UiPrefs;
  setStatus(s: Store["status"]): void;
  apply(e: Event): void;
  setUi(p: Partial<UiPrefs>): void;
  toggleSection(id: string): void;
  toast(t: Omit<Toast, "id">): void;
  dismissToast(id: number): void;
  /** Cambio optimista de la vista; el evento del servidor lo confirma. */
  patchSession(p: Partial<Session>): void;
}

const PREFS = "agent3d.ui";
const defaults: UiPrefs = { theme: "system", left: true, right: true, closedSections: [], locale: "es", advanced: false, parts: false };

function loadPrefs(): UiPrefs {
  try {
    return { ...defaults, ...JSON.parse(localStorage.getItem(PREFS) ?? "{}") };
  } catch {
    return defaults;
  }
}

function fromState(s: AppState): Partial<Store> {
  return {
    revision: s.revision, document: s.document as Doc, session: s.session as Required<Session>, history: s.history,
    path: s.path ?? null, dirty: s.dirty ?? false, jobs: Object.fromEntries((s.jobs ?? []).map((j) => [j.id, j])),
  };
}

type SectionPatch = { set: Record<string, unknown>; remove: string[] };

export function patchDocument(doc: Doc, patch: Record<string, unknown>): Doc {
  const next: Record<string, unknown> = { ...doc };
  for (const [key, value] of Object.entries(patch)) {
    if (value && typeof value === "object" && "set" in value && "remove" in value) {
      const { set, remove } = value as SectionPatch;
      const section = { ...(next[key] as Record<string, unknown>), ...set };
      for (const id of remove) delete section[id];
      next[key] = section;
    } else next[key] = value;
  }
  return next as unknown as Doc;
}

let toastId = 0;

export const useStore = create<Store>((set, get) => ({
  status: "connecting",
  revision: 0,
  document: null,
  session: null,
  history: { can_undo: false, can_redo: false, undo_label: null, redo_label: null },
  path: null,
  dirty: false,
  jobs: {},
  toasts: [],
  ui: loadPrefs(),
  setStatus: (status) => set({ status }),
  apply(e) {
    const d = e.data as Record<string, any>;
    const info = () => ({ revision: d.revision, history: d.history, dirty: d.dirty, path: d.path });
    switch (e.type) {
      case "hello":
      case "project.opened":
        set(fromState(d.state));
        break;
      case "document.patch": {
        const doc = get().document;
        if (doc) set({ document: patchDocument(doc, d.patch), ...info() });
        break;
      }
      case "project.info":
        set(info());
        break;
      case "session.patch":
        set((s) => ({ session: { ...s.session!, ...d.patch } }));
        break;
      case "job.updated":
        set((s) => ({ jobs: { ...s.jobs, [d.job.id]: d.job } }));
        break;
    }
  },
  setUi(p) {
    set((s) => ({ ui: { ...s.ui, ...p } }));
    try {
      localStorage.setItem(PREFS, JSON.stringify(get().ui));
    } catch { /* Sin almacenamiento, la preferencia dura lo que la ventana. */ }
  },
  toggleSection(id) {
    const c = get().ui.closedSections;
    get().setUi({ closedSections: c.includes(id) ? c.filter((x) => x !== id) : [...c, id] });
  },
  toast(t) {
    const id = ++toastId;
    set((s) => ({ toasts: [...s.toasts.filter((x) => x.message !== t.message), { ...t, id }].slice(-4) }));
    setTimeout(() => get().dismissToast(id), t.kind === "error" ? 9000 : 3500);
  },
  dismissToast: (id) => set((s) => ({ toasts: s.toasts.filter((x) => x.id !== id) })),
  patchSession: (p) => set((s) => ({ session: s.session && { ...s.session, ...p } as Required<Session> })),
}));
