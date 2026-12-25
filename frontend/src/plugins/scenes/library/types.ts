/** Fichas de la biblioteca, tal como las da el servidor (backend/agent3d/plugins/scenes/library.py). */
import type { Vec3 } from "../../../core/scene";

export interface ModelCard { id: string; name: Record<string, string>; size: Vec3; top: number | null; source: "glb" | "code" | "actor" }
export interface MaterialCard { color?: string; normal?: string; rough?: string; /** Sombra, rugosidad y metal en una imagen. */ arm?: string; metal?: boolean; roughness?: number; /** Fuerza del relieve; 1 si falta. */ relief?: number; tint?: string; /** mm que mide una baldosa. */ tile?: number; /** Se pinta sobre tablones o cajas con veta. */ wood?: boolean }
export interface SkyCard { file?: string; indoor?: boolean; colors?: string[]; cloud?: string }
export interface Cards { models: Record<string, ModelCard>; materials: Record<string, MaterialCard>; skies: Record<string, SkyCard> }
