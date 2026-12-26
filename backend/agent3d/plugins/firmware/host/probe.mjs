// Prueba E-0: corre un programa por tramos, fecha los cambios de pin y mide la velocidad. Escribe un JSON.
//   node probe.mjs --board uno|nano|mega|esp32|esp32s3|esp32c3 --program archivo [--emulator carpeta] [--seconds 2] [--slice-ms 5] [--pause-ms 0]
import { createHash } from "node:crypto";
import fs from "node:fs";
import { parseArgs } from "node:util";

// El programa emulado no tiene por dónde salir, pero el proceso tampoco debe poder abrir conexiones.
for (const name of ["fetch", "WebSocket", "EventSource"]) delete globalThis[name];
console.log = console.error; // El emulador escribe avisos ahí: la salida es solo para el resultado.

const { values: args } = parseArgs({
  options: {
    board: { type: "string" }, program: { type: "string" }, emulator: { type: "string" },
    seconds: { type: "string", default: "2" }, "slice-ms": { type: "string", default: "5" }, "pause-ms": { type: "string", default: "0" },
  },
});

const rawBoard = args.board ?? "uno";
const boardKey = rawBoard.includes("mega") ? "mega" : rawBoard.includes("nano") ? "nano" : rawBoard;
const PINS = {
  uno: { servo: "D9", button: "D2", knob: "A0" },
  nano: { servo: "D9", button: "D2", knob: "A0" },
  mega: { servo: "D9", button: "D2", knob: "A0" },
  esp32: { servo: "GPIO18", button: "GPIO4", knob: "GPIO34", sda: "GPIO21", scl: "GPIO22" },
  esp32s3: { servo: "GPIO18", button: "GPIO4", knob: "GPIO5", sda: "GPIO8", scl: "GPIO9" },
  esp32c3: { servo: "GPIO7", button: "GPIO6", knob: "GPIO1", sda: "GPIO8", scl: "GPIO9" },
}[boardKey];

const screen = [];
const temperature = [0x19, 0x80]; // 25,5 °C en un LM75
let pointer = 0;
const i2c = new Map([
  [0x27, { write: (b) => (screen.push(b), true), read: () => 0xff }],
  [0x48, { write: (b) => ((pointer = b), true), read: () => temperature[pointer++ & 1] }],
]);

const edges = [];
let serial = "";
const uarts = ["", "", ""]; // Serial1 a Serial3 de la Mega
const marks = {};
const hooks = {
  i2c,
  onPin: (pin, level, at) => pin === PINS.servo && edges.push([at, level]),
  onSerial: (chunk) => (serial += chunk),
  onUart: (port, chunk) => (uarts[port - 1] += chunk),
};

const started = performance.now();
let board;
if (["uno", "nano", "mega"].includes(boardKey)) {
  const { AvrBoard } = await import("./avr.mjs");
  board = new AvrBoard(hooks);
  board.load(fs.readFileSync(args.program), boardKey);
} else {
  const { EspBoard, loadEspEmu } = await import("./esp.mjs");
  const { servo, button, knob, sda, scl } = PINS;
  board = new EspBoard(await loadEspEmu(args.emulator), args.board, { watch: [servo], drive: [button], analog: [knob], sda, scl }, hooks);
  board.load(fs.readFileSync(args.program));
}
board.setPin(PINS.button, 0);
board.setAnalog(PINS.knob, 1650);
const loadMs = performance.now() - started;

const slice = Number(args["slice-ms"]) * 1000;
const total = Number(args.seconds) * 1e6;
const walls = [];
let paused = Number(args["pause-ms"]);
for (let n = 1; n * slice <= total; n++) {
  const from = board.now();
  const t0 = performance.now();
  board.runUntil(n * slice);
  walls.push([from, board.now(), performance.now() - t0]);
  for (const mark of ["cuentas", "fin "]) if (!marks[mark] && serial.includes(mark)) marks[mark] = walls.length;
  if (paused && n * slice >= total / 2) {
    const before = board.now();
    await new Promise((r) => setTimeout(r, paused));
    if (board.now() !== before) throw new Error("El reloj avanzó en pausa.");
    paused = 0;
  }
}

const speed = (part) => {
  const emulated = part.reduce((a, [from, to]) => a + to - from, 0) / 1000;
  return Number((emulated / part.reduce((a, w) => a + w[2], 0)).toFixed(2));
};
const pulses = {};
for (let i = 1; i < edges.length; i++) {
  if (edges[i][1] || !edges[i - 1][1]) continue;
  const width = Math.round((edges[i][0] - edges[i - 1][0]) * 100) / 100;
  pulses[width] = (pulses[width] ?? 0) + 1;
}
const rises = edges.filter((e) => e[1]).map((e) => e[0]);
const sorted = walls.map((w) => w[2]).sort((a, b) => a - b);
const result = {
  board: args.board, platform: `${process.platform}-${process.arch}`, node: process.version,
  load_ms: Math.round(loadMs), emulated_s: board.now() / 1e6, slice_ms: slice / 1000,
  speed: speed(walls), speed_busy: marks["cuentas"] ? speed(walls.slice(marks["cuentas"], (marks["fin "] ?? walls.length + 1) - 1)) : null,
  slice_wall_ms: { p50: sorted[sorted.length >> 1], p95: sorted[Math.floor(sorted.length * 0.95)], max: sorted.at(-1) },
  pulses, period_us: rises.length > 2 ? (rises.at(-1) - rises[1]) / (rises.length - 2) : null,
  screen: String.fromCharCode(...screen), serial, uarts,
  // Huella de cada flanco con su hora, del bus y del texto: igual huella, misma ejecución.
  fingerprint: createHash("sha256").update(JSON.stringify([edges, screen, serial])).digest("hex"),
};
board.close();
process.stdout.write(JSON.stringify(result) + "\n");
