/** Registro de plugins. Crear src/plugins/<id>/index.ts con `export default definePlugin({...})` basta para añadir uno. */
import type { ComponentType } from "react";
import type { IconType, MenuItem } from "../ui";
import type { Event } from "./contract.gen";
import { addMessages, type Locale, type Messages, t } from "./i18n";
import { withScene, type SceneApi } from "./scene";
import type { Store } from "./store";
import { onEvent } from "./api";

export interface Mode {
  id: string; label: string; icon: IconType; order: number;
  /** Vista sencilla: la pestaña solo sale cuando hay algo que enseñar. Si no, queda en «+». */
  when?: (s: Store) => boolean;
  /** Sitio en la vista sencilla, si no es `order`. */
  simpleOrder?: number;
}
export interface Panel {
  id: string;
  /** left y right apilan secciones; bottom muestra solo la primera; overlay va sobre el visor. */
  slot: "left" | "right" | "bottom" | "overlay" | "corner";
  title: string;
  order: number;
  component: ComponentType;
  /** Bancos donde aparece. Sin definir: en todos. */
  modes?: string[];
  when?: (s: Store) => boolean;
  /** Empieza plegado. La persona puede abrirlo y se recuerda. */
  folded?: boolean;
  /** Vista sencilla: `"fold"` sale plegado; una función decide si sale. Sin definir: como en la avanzada. */
  simple?: "fold" | ((s: Store) => boolean);
  /** Con `simple: "fold"`, cuándo se abre sola: por ejemplo, si explica por dónde empezar. */
  unfold?: (s: Store) => boolean;
  /** Sitio en la tarjeta de la vista sencilla, si no es `order`. */
  simpleOrder?: number;
  /** Controles a la derecha del título. */
  actions?: ComponentType;
}
/** Botón junto a los bancos para algo que no es un banco, como la guía. Solo sale cuando existe. */
export interface Extra { id: string; label: string; icon: IconType; order: number; when: (s: Store) => boolean; run: () => void }
/** Control de la barra flotante de vista. */
export interface Tool { id: string; order: number; group: string; component: ComponentType; modes?: string[] }
export interface Action {
  id: string;
  label: string;
  icon?: IconType;
  /** "mod+k", "shift+e", "f"... mod es Ctrl, o Cmd en Mac. */
  keys?: string;
  keywords?: string;
  run: () => void;
  when?: (s: Store) => boolean;
}
/** Archivos que un plugin sabe abrir al soltarlos o elegirlos, además de .a3d, STEP y JSON. */
export interface FileHandler {
  /** En minúsculas y con punto: [".stl", ".3mf"]. */
  extensions: string[];
  open: (files: File[]) => Promise<unknown> | void;
  /** Lo mismo con un archivo que ya está en las carpetas del servidor. */
  openPath?: (path: string) => Promise<unknown> | void;
}
export interface Plugin {
  id: string;
  files?: () => FileHandler[];
  messages?: Partial<Record<Locale, Messages>>;
  /** Funciones y no listas, para que los textos se lean con el idioma ya elegido. */
  modes?: () => Mode[];
  panels?: () => Panel[];
  tools?: () => Tool[];
  /** Botones junto a los bancos de trabajo. */
  extras?: () => Extra[];
  actions?: () => Action[];
  /** Entradas de este plugin en el menú «+» de la vista sencilla. Se piden cada vez que cambia el proyecto. */
  more?: () => MenuItem[];
  /** Capa que cubre toda la aplicación y existe aunque no haya proyecto; ella decide cuándo se ve. */
  over?: ComponentType;
  /** Botón en la barra superior. */
  top?: ComponentType;
  /** Solo lo define el plugin viewer. */
  viewport?: ComponentType;
  onEvent?: (e: Event) => void;
  onScene?: (scene: SceneApi) => void | (() => void);
}

export const definePlugin = (p: Plugin) => p;

export interface Registry { modes: Mode[]; panels: Panel[]; tools: Tool[]; extras: Extra[]; actions: Action[]; files: FileHandler[]; more: (() => MenuItem[])[]; over: ComponentType[]; top: ComponentType[]; viewport?: ComponentType }
export const registry: Registry = { modes: [], panels: [], tools: [], extras: [], actions: [], files: [], more: [], over: [], top: [] };

const byOrder = (a: { order: number }, b: { order: number }) => a.order - b.order;

export function loadPlugins(plugins: Plugin[]) {
  for (const p of plugins) if (p.messages) addMessages(p.messages);
  for (const p of plugins) {
    try {
      registry.modes.push(...(p.modes?.() ?? []));
      registry.panels.push(...(p.panels?.() ?? []));
      registry.tools.push(...(p.tools?.() ?? []));
      registry.extras.push(...(p.extras?.() ?? []));
      registry.actions.push(...(p.actions?.() ?? []));
      registry.files.push(...(p.files?.() ?? []));
      if (p.more) registry.more.push(p.more);
      if (p.over) registry.over.push(p.over);
      if (p.top) registry.top.push(p.top);
      if (p.viewport) registry.viewport = p.viewport;
      if (p.onEvent) onEvent(p.onEvent);
      if (p.onScene) withScene(p.onScene);
    } catch (e) {
      console.error(`El plugin «${p.id}» no se pudo cargar`, e);
    }
  }
  registry.modes.sort(byOrder);
  registry.panels.sort(byOrder);
  registry.tools.sort(byOrder);
  registry.extras.sort(byOrder);
}

export function matchKeys(keys: string, e: KeyboardEvent): boolean {
  const parts = keys.toLowerCase().split("+");
  const key = parts.pop()!;
  const mod = e.ctrlKey || e.metaKey;
  return e.key.toLowerCase() === (key === "space" ? " " : key) && mod === parts.includes("mod")
    && e.altKey === parts.includes("alt") && (key.length > 1 || /[a-z0-9]/.test(key) ? e.shiftKey === parts.includes("shift") : true);
}

export const showKeys = (keys: string) =>
  keys.split("+").map((k) => ({ mod: "Ctrl", shift: "⇧", alt: "Alt", space: t("shell.keySpace"), escape: "Esc", delete: t("shell.keyDelete") } as Record<string, string>)[k] ?? k.toUpperCase()).join(" ");
