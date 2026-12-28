/** Las IA que trabajan ahora. Quién está llega por eventos; el reparto (módulos y entregas) vive en el documento, en `ext.team`. */
import type { CSSProperties } from "react";
import { create } from "zustand";
import type { Event } from "../../core/contract.gen";
import { getScene } from "../../core/scene";
import { type Store, useStore } from "../../core/store";
import { flash } from "./flash";

export interface Last { label: string; at: number; parts: string[]; names: string[] }
export interface Member { name: string; director: boolean; role?: "design" | "workshop" | "parts"; color: number; paused: boolean; waiting: boolean; doing: string; modules: string[]; last: Last | null; called: number; bench?: string | null }
export interface Team { active: boolean; stopped: boolean; members: Member[] }
export type Status = "todo" | "working" | "delivered" | "returned" | "accepted";
export interface Module { name: string; brief: string; who: string | null; parts: string[]; status: Status; note: string; problems: { text: string }[] }
export interface Message { id: string; kind: "ask" | "tell" | "news"; from: string; to: string; text: string; part: string | null; at: number; done: boolean; reply: string }
export interface Plan { goal: string; modules: Record<string, Module>; fits: Record<string, unknown>; messages: Message[] }

const NOBODY: Team = { active: false, stopped: false, members: [] };
const EMPTY: Plan = { goal: "", modules: {}, fits: {}, messages: [] };
export const PERSON = "persona";

export const useTeam = create<{ team: Team; open: boolean }>(() => ({ team: NOBODY, open: false }));

export const planOf = (s: Store): Plan => (s.document?.ext?.team as unknown as Plan | undefined) ?? EMPTY;

/** 0 es el naranja de siempre: la IA sola o la directora. */
export const cssColor = (color: number) => (color ? `var(--ai-${color})` : "var(--agent)");
export const colorOf = (name: string | undefined) => useTeam.getState().team.members.find((m) => m.name === name)?.color ?? 0;
export const tint = (name: string | undefined) => ({ "--ai": cssColor(colorOf(name)) }) as CSSProperties;

export const partsOf = (plan: Plan, name: string) => Object.values(plan.modules).filter((m) => m.who === name).flatMap((m) => m.parts);

/** Lleva la vista a lo que hace una IA y lo enciende un momento, sin tocar la selección de la persona. */
export function goTo(parts: string[], color: number) {
  const here = parts.filter((p) => useStore.getState().document?.parts?.[p]);
  if (!here.length) return;
  void getScene()?.fit(here);
  flash(here, cssColor(color));
}

type Patch = { parts?: { set: Record<string, unknown> }; joints?: unknown };

export function onTeamEvent(e: Event) {
  if (e.type === "team.changed") useTeam.setState({ team: (e.data as unknown as { team: Team }).team });
  else if (e.type === "hello") {
    void fetch("/api/x/team").then((r) => r.json()).then((team: Team) => useTeam.setState({ team })).catch(() => undefined);
  } else if (e.type === "document.patch" && e.by) {
    // Al mover una junta cambia la postura de todo lo que cuelga: eso ya se ve, no hace falta encenderlo.
    const patch = (e.data as { patch: Patch }).patch;
    const ids = Object.keys(patch.parts?.set ?? {});
    if (ids.length && !patch.joints) flash(ids.slice(0, 60), cssColor(colorOf(e.by)));
  }
}

/** Quién sale en la isla cerrada: la que llamó la última y no espera ni está parada. */
export const speaker = (team: Team) =>
  [...team.members].sort((a, b) => Number(b.paused || b.waiting ? 0 : 1) - Number(a.paused || a.waiting ? 0 : 1) || b.called - a.called)[0];

/** «hace 4 s», «hace 3 min». Los segundos exactos no importan pasado un minuto. */
export function ago(at: number, now: number): { key: string; n: number } {
  const s = Math.max(0, Math.round(now - at));
  return s < 60 ? { key: "team.agoS", n: s } : { key: "team.agoMin", n: Math.round(s / 60) };
}
