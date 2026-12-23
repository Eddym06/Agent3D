/** Tipos del taller de gestos. El formato en disco lo manda backend/agent3d/plugins/gestures/store.py. */
import type { Vec3 } from "../../core/scene";

export type Side = "right" | "left";
export const LABELS = ["screw", "tighten", "loosen", "fit", "press", "hold", "uncap", "strike", "cut", "solder", "drill", "measure", "pick", "place", "plug", "other"] as const;
export type Label = (typeof LABELS)[number];
export type GripKind = "none" | "driver" | "fist" | "pistol" | "precision";
export type ToolMotion = "none" | "spin" | "swing" | "ratchet" | "power" | "squeeze" | "strike" | "draw" | "hold";

export interface Handle { from: Vec3; to: Vec3; radius: number }
export interface Tool {
  id: string; name: { es: string; en: string }; group: string; grip: GripKind; motion: ToolMotion; length_mm: number; sizes: string[]; size: string | null;
  tip: Vec3; axis: Vec3; handle: Handle | null; labels: Label[]; fasteners: string[]; use: { es: string; en: string };
}

export interface Channel { type: "i16" | "i32"; size: number; scale: number; data: string }
export interface Track { conf: Channel; seen: Channel; posture: Channel; wrist_p: Channel; wrist_q: Channel; image?: Channel | null; world?: Channel | null }
/** Segundos: cuándo empieza cada fase después de acercar. */
export interface Phases { grasp: number; act: number; release: number; back: number; source: "auto" | "human" | "agent"; confidence: number }
export interface Stats { twist_deg: number; drive_deg: number; cycles: number; cycle_s: number; lost: number; guessed: number; delay_ms?: number | null }
export interface VideoInfo { type: "video/webm" | "video/mp4"; bytes: number; offset_ms: number; width: number; height: number }
export interface Take {
  id: string; created: string; fps: number; frames: number; duration: number; trim: [number, number]; frame_tool: string; up?: Vec3; phases: Phases; stats: Stats; t: Channel;
  hands: Partial<Record<Side, Track>>; video?: VideoInfo | null;
}
export interface Fit { position: Vec3; rotation: Vec3 }
export interface Setup { hand_mm: number; hand_measured: boolean; table: boolean; opened: boolean; fov_deg: number; mirrored: boolean; width: number; height: number }
export interface GestureFile {
  format: "agent3d.gesture"; version: 1; id: string; name: string; label: Label; description: string; tool: string; tool_size: string | null; fastener: string; hand: Side;
  direction: "cw" | "ccw"; fit: Fit; setup: Setup; created: string; updated: string; best: string; takes: Take[];
}
export interface GestureRow { id: string; name: string; label: Label; tool: string; tool_name: string; hand: Side; seconds: number; takes: number; updated: string; video: boolean; match?: number }

/** Una mano en un instante. La izquierda usa la malla derecha reflejada en X: `quat` es siempre un giro de verdad. */
export interface HandFrame {
  /** 0 = no se vio y está rellenado. */
  conf: number;
  /** Del pulgar al meñique, 0–1. Por debajo de 0,5 está estimado. */
  seen: number[];
  /** Los 17 ángulos de hands/anatomy, seguidos. */
  posture: number[];
  /** Muñeca, mm reales. */
  pos: Vec3;
  quat: [number, number, number, number];
  image?: number[];
  world?: number[];
}
export interface Frames { t: number[]; hands: Partial<Record<Side, HandFrame[]>> }

export const newId = (prefix: "g" | "t") => `${prefix}_${Array.from(crypto.getRandomValues(new Uint8Array(4)), (b) => b.toString(16).padStart(2, "0")).join("")}`;
