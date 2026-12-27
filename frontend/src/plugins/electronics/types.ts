import type { Pose } from "../../core/contract.gen";
import type { Vec3 } from "../../core/scene";

export interface PinSpec { role: "source" | "ground" | "gpio" | "power" | "signal" | "bus" | "motor" | "output" | "data" | "none"; bus?: "sda" | "scl"; volts?: number; at: Vec3; out?: Vec3 }
export interface PropSpec { default: number | string; min?: number; max?: number; unit?: string; text: string; options?: string[] }
export interface TypeSpec {
  name: string; kind: "board" | "servo" | "lcd" | "battery" | "motor" | "driver" | "sensor" | "device" | "connector" | "unfitted" | "unmodeled"; /** Pieza suelta: qué es. */ device?: string; about: string; size: Vec3; exit: Vec3; props: Record<string, PropSpec>; pins: Record<string, PinSpec>;
  figures: { what: string; value: string; source?: string; assumed?: boolean }[]; lcd?: LcdSpec; battery?: { count: number }; sensor?: SensorSpec;
}
export interface SensorSpec {
  device: "ultrasonic" | "distance_analog" | "distance_switch" | "reflect" | "motion_ir" | "climate" | "light" | "imu" | "contact" | "lidar";
  eye: { at: Vec3; way: Vec3 }; half_deg?: number;
}
export interface LcdSpec { columns: number; rows: number; view: [number, number]; dot: [number, number]; dot_pitch: [number, number]; pitch: [number, number] }
export type Catalog = Record<string, TypeSpec>;

export interface Component { type: string; name: string; part: string | null; pose: Pose | null; props: Record<string, number | string>; drives: { joint: string; scale: number; offset: number } | null }
export interface Wire { from: string; to: string; color: string; kind: string; cable: string | null }
export interface Circuit { components: Record<string, Component>; wires: Record<string, Wire>; programs: Record<string, { files: Record<string, string> }>; types?: Catalog; board?: Board | null }
/** La placa importada de KiCad, solo lo que se dibuja: el sitio de cada pad, en mm de la placa. */
export interface Board { piece?: string; sha256?: string; components?: Record<string, { id: string; reference: string }>; copper?: { thickness_mm?: number; pads: { cid: string | null; x: number; y: number; size: [number, number] }[] } }

export interface Issue { file: string | null; where?: string; line: number | null; column: number | null; severity: string; message: string; hint: string }
export interface Build { source: string; ok: boolean; errors: Issue[]; warnings: Issue[]; size: { flash?: number; flash_max?: number; ram?: number; ram_max?: number } }
export interface Warn { code: string; level: "error" | "warning"; text: string; fix: string; at: string[] }

export interface BoardState { powered: boolean; time_s: number; pins: Record<string, string>; serial: string; serial_total: number; stale: boolean; wifi?: { network: string | null; url: string | null; refused?: string[] }; /** Con qué nombre se anuncia. */ bluetooth?: string }
export interface ServoState { powered: boolean; signal: boolean; pulse_us: number | null; goal_deg: number | null; angle_deg: number; current_mA: number; stalled: boolean; volts?: number }
export interface BatteryState { volts: number; current_mA: number; charge_pct: number; hours_left?: number }
export interface MotorState { powered: boolean; volts: number; rpm: number; turns: number; current_mA: number; torque_mNm: number; stalled: boolean }
export interface DriverState { powered: boolean; volts: number; logic_volts: number; outputs_mA: Record<string, number> }
/** Cada sensor manda solo lo suyo. `hit` es el punto que ve, en el mundo; `scan`, una vuelta del LiDAR en mm. */
export interface SensorState {
  powered: boolean; distance_mm?: number | null; hit?: Vec3 | null; out_V?: number; detected?: boolean; dark?: boolean; times?: number; temp_C?: number; humidity_pct?: number;
  lux?: number; accel_g?: Vec3; gyro_dps?: Vec3; pressed?: boolean; nearest_mm?: number | null; nearest_deg?: number; turns?: number; reaches_program?: boolean; scan?: number[];
}
/** Pieza suelta. `light`: brillo del LED, 1 el de su corriente nominal. */
export interface DeviceState { volts?: number; current_mA?: number; power_mW?: number; /** Al aire y sin disipador, estimada. */ temp_C?: number; light?: number; blown?: boolean; pins_V?: Record<string, number> }
export type PartState = DeviceState | SensorState | BoardState | ServoState | LcdState | BatteryState | MotorState | DriverState;
export interface LcdState { powered: boolean; lines: string[]; backlight: boolean; on: boolean; cells: number[][] | null; glyphs: number[] | null }
export interface BenchState { components: Record<string, PartState>; warnings: Warn[]; fault?: string; lost?: boolean; /** El calor de la placa importada. */ plate?: PlateHeat }
/** Una rejilla en mm de la placa: un byte por celda, de 25 °C a `top_C`; 0 es fuera. */
export interface PlateHeat { nx: number; ny: number; cell_mm: number; x: number; y: number; top_C: number; cells: string }
