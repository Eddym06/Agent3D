import type { Pose } from "../../core/contract.gen";
import type { Vec3 } from "../../core/scene";

export interface PinSpec { role: "source" | "ground" | "gpio" | "power" | "signal" | "bus" | "motor" | "output" | "data" | "none"; bus?: "sda" | "scl"; volts?: number; at: Vec3; out?: Vec3 }
export interface PropSpec { default: number | string; min?: number; max?: number; unit?: string; text: string; options?: string[] }
export interface TypeSpec {
  solenoid?: { stroke_mm: number };
  keypad?: { keys: string[] };
  name: string; kind: "board" | "servo" | "lcd" | "battery" | "motor" | "driver" | "stepper" | "stepdriver" | "brushless" | "solenoid" | "esc" | "relay" | "buzzer" | "regulator" | "charger" | "keypad" | "sensor" | "device" | "connector" | "unfitted" | "unmodeled"; /** Pieza suelta: qué es. */ device?: string; about: string; size: Vec3; exit: Vec3; props: Record<string, PropSpec>; pins: Record<string, PinSpec>;
  figures: { what: string; value: string; source?: string; assumed?: boolean }[]; lcd?: LcdSpec; battery?: { count: number; cells: Record<string, unknown> }; sensor?: SensorSpec;
}
export interface SensorSpec {
  device: "ultrasonic" | "distance_analog" | "distance_switch" | "reflect" | "motion_ir" | "climate" | "light" | "imu" | "contact" | "lidar" | "knob" | "module" | "ds18b20" | "bmp280" | "sht31" | "tcs34725" | "ds3231" | "vl53l0x" | "ina219" | "hx711" | "ssd1306" | "tm1637" | "ws2812" | "loadcell" | "gps" | "bluetooth" | "rc522"; outs?: { pin: string; volts?: [number, number] }[];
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
export interface MotorState { powered: boolean; volts: number; rpm: number; turns: number; current_mA: number; torque_mNm: number; stalled: boolean; counts?: number }
export interface DriverState { powered: boolean; volts: number; logic_volts: number; outputs_mA: Record<string, number> }
/** Cada sensor manda solo lo suyo. `hit` es el punto que ve, en el mundo; `scan`, una vuelta del LiDAR en mm. */
export interface SensorState {
  powered: boolean; distance_mm?: number | null; hit?: Vec3 | null; out_V?: number; detected?: boolean; dark?: boolean; times?: number; temp_C?: number; humidity_pct?: number;
  lux?: number; temp?: number; humidity?: number; hpa?: number; amps?: number; volts?: number; mass_g?: number; counts?: number; segs?: number[]; on?: boolean; inverse?: boolean; pixels?: string; colors?: string[]; received?: string; accel_g?: Vec3; gyro_dps?: Vec3; pressed?: boolean; position?: number; outputs?: Record<string, number>; nearest_mm?: number | null; nearest_deg?: number; turns?: number; reaches_program?: boolean; scan?: number[];
}
/** Pieza suelta. `light`: brillo del LED, 1 el de su corriente nominal. */
export interface DeviceState { volts?: number; current_mA?: number; power_mW?: number; /** Al aire y sin disipador, estimada. */ temp_C?: number; light?: number; blown?: boolean; pins_V?: Record<string, number> }
export interface StepperState { powered: boolean; angle_deg: number; steps: number; missed: number; stalled: boolean }
export interface SolenoidState { powered: boolean; volts: number; current_mA: number; engaged: boolean }
export interface EscState { powered: boolean; volts: number; armed: boolean; throttle: number; current_mA: number }
export interface RelayState { powered: boolean; engaged: boolean; current_mA: number }
export interface BuzzerState { sounding: boolean; hz: number }
export interface RegulatorState { powered: boolean; volts: number; out_volts: number; current_mA: number }
export interface ChargerState { powered: boolean; charging: boolean; full: boolean; battery_volts: number; current_mA: number }
export interface KeypadState { key: number; pressed: string }
export type PartState = RelayState | BuzzerState | RegulatorState | ChargerState | KeypadState | SolenoidState | EscState | StepperState | DeviceState | SensorState | BoardState | ServoState | LcdState | BatteryState | MotorState | DriverState;
export interface LcdState { powered: boolean; lines: string[]; backlight: boolean; on: boolean; cells: number[][] | null; glyphs: number[] | null }
export interface BenchState { components: Record<string, PartState>; warnings: Warn[]; fault?: string; lost?: boolean; /** El calor de la placa importada. */ plate?: PlateHeat }
/** Una rejilla en mm de la placa: un byte por celda, de 25 °C a `top_C`; 0 es fuera. */
export interface PlateHeat { nx: number; ny: number; cell_mm: number; x: number; y: number; top_C: number; cells: string }
