/** Qué archivo se pide y con qué comando. */
import type { Store } from "../../core/store";

export type Kind = "3mf" | "stl" | "step" | "dxf" | "svg";
export const KINDS: Kind[] = ["3mf", "stl", "step", "dxf", "svg"];
export const flat = (k: Kind) => k === "dxf" || k === "svg";

export const any = (s: Store) => Object.keys(s.document?.parts ?? {}).length > 0;

/** Piezas elegidas y, si hay una sola cara elegida, esa cara. */
export function chosen(s: Store): { parts: string[]; face: string | null } {
  const sel = s.session?.selection, doc = s.document;
  if (!sel || !doc) return { parts: [], face: null };
  const parts = [...new Set([...sel.parts, ...sel.faces.map((f) => f.part)])].filter((p) => doc.parts[p]);
  return { parts, face: parts.length === 1 && sel.faces.length === 1 ? sel.faces[0]!.face : null };
}

/** El comando que escribe el archivo, o nada si falta elegir una pieza: un contorno es siempre de una sola. */
export function order(kind: Kind, all: string[], picked: string[], face: string | null): { command: string; params: Record<string, unknown> } | null {
  const parts = picked.length ? picked : all;
  if (flat(kind)) return parts.length === 1 ? { command: "export.outline", params: { part: parts[0], format: kind, ...(face && picked.length ? { face } : {}) } } : null;
  if (kind === "step") return { command: "shape.export", params: { parts: picked } };
  return { command: "export.model", params: { format: kind, parts: picked, ...(kind === "stl" ? { merge: true } : {}) } };
}

export interface Made { url: string; file: string; /** Aviso de un conjunto a medias. */ incomplete?: string; warnings?: string[]; skipped?: { name?: string; what?: string; reason: string }[]; face_auto?: boolean }
/** Lo que la persona tiene que saber del archivo que acaba de bajar. */
export const remarks = (r: Made) => [...(r.incomplete ? [r.incomplete] : []), ...(r.warnings ?? []), ...(r.skipped ?? []).map((x) => `${x.name ?? x.what ?? ""}: ${x.reason}`)];
