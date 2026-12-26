import type { Pose } from "../../core/contract.gen";
import type { Vec3 } from "../../core/scene";

export interface PinSpec { role: "source" | "ground" | "gpio" | "power" | "signal" | "bus" | "motor" | "output" | "none"; bus?: "sda" | "scl"; volts?: number; at: Vec3; out?: Vec3 }
export interface PropSpec { default: number | string; min?: number; max?: number; unit?: string; text: string; options?: string[] }
export interface TypeSpec {
  name: string; kind: "board" | "servo" | "lcd" | "battery" | "motor" | "driver"; about: string; size: Vec3; exit: Vec3; props: Record<string, PropSpec>; pins: Record<string, PinSpec>;
  figures: { what: string; value: string; source?: string; assumed?: boolean }[]; lcd?: LcdSpec; battery?: { count: number };
}
export interface LcdSpec { columns: number; rows: number; view: [number, number]; dot: [number, number]; dot_pitch: [number, number]; pitch: [number, number] }
export type Catalog = Record<string, TypeSpec>;

export interface Component { type: string; name: string; part: string | null; pose: Pose | null; props: Record<string, number | string>; drives: { joint: string; scale: number; offset: number } | null }
export interface Wire { from: string; to: string; color: string; kind: string; cable: string | null }
export interface Circuit { components: Record<string, Component>; wires: Record<string, Wire>; programs: Record<string, { files: Record<string, string> }>; types?: Catalog }

export interface Issue { file: string | null; where?: string; line: number | null; column: number | null; severity: string; message: string; hint: string }
export interface Build { source: string; ok: boolean; errors: Issue[]; warnings: Issue[]; size: { flash?: number; flash_max?: number; ram?: number; ram_max?: number } }
export interface Warn { code: string; level: "error" | "warning"; text: string; fix: string; at: string[] }

export interface BoardState { powered: boolean; time_s: number; pins: Record<string, string>; serial: string; serial_total: number; stale: boolean }
export interface ServoState { powered: boolean; signal: boolean; pulse_us: number | null; goal_deg: number | null; angle_deg: number; current_mA: number; stalled: boolean; volts?: number }
export interface BatteryState { volts: number; current_mA: number; charge_pct: number; hours_left?: number }
export interface MotorState { powered: boolean; volts: number; rpm: number; turns: number; current_mA: number; torque_mNm: number; stalled: boolean }
export interface DriverState { powered: boolean; volts: number; logic_volts: number; outputs_mA: Record<string, number> }
export type PartState = BoardState | ServoState | LcdState | BatteryState | MotorState | DriverState;
export interface LcdState { powered: boolean; lines: string[]; backlight: boolean; on: boolean; cells: number[][] | null; glyphs: number[] | null }
export interface BenchState { components: Record<string, PartState>; warnings: Warn[]; fault?: string; lost?: boolean }
