/** Hoja de lugar, tal como la da el servidor (backend/agent3d/plugins/scenes/places.py). Allí se explica cada campo. */
import type { Vec3 } from "../../../core/scene";
import type { Cards } from "../library/types";

type Pair = [number, number];
export interface Glow { sky: string; intensity: number; exposure: number; key: { toward: Vec3; color: string; power: number; blur: number } }
export interface Decor { id: string; model: string; at: Vec3; on: string; edge: "center" | "back"; turn: Vec3; scale: number }
export interface View {
  toward: Vec3; fov: number; framing: "close" | "low"; tilt: Pair; turn: Pair; distance: Pair; blur: Pair; far: number | null; drag: number;
  wide: { position: Vec3; target: Vec3; fov: number } | null;
}
export interface Sheet {
  id: string; name: Record<string, string>;
  table: { size: Pair; material: string | null; height: number | null; thick: number; top: "planks" | "slab"; /** x, y desde el fondo, largo y ancho. */ hole: [number, number, number, number] | null; legs: string | null; dapple: boolean } | null;
  ground: { size: Pair; material: string | null; half: number; side: number; back: number; behind: number } | null;
  walls: { material: string; size: Pair; gap: number; center: number }[];
  light: { day: Glow; night: Glow; backdrop: boolean; fill: [string, number] | null; lamps: { at: Vec3; color: string; day: number; night: number; reach: number }[] };
  build: { id: string; kind: string; params: Record<string, unknown> }[];
  decor: Decor[]; view: View; shade: { half: number | null; height: number; points: Vec3[] }; wood: string;
}
export interface PlaceKit extends Cards { sheet: Sheet; /** Dónde se apoya el diseño. */ on: "table" | "ground" }
