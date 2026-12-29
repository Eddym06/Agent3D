// Las placas emuladas al servicio de Agent3D: una orden JSON por línea en la entrada, una respuesta por línea en la salida.
//   load     {program, board, id}          programa en base64 y placa (arduino:avr:uno por defecto); arranca desde cero.
//                                          Un ESP32, un STM32 y una Pico necesitan la carpeta de su emulador: --esp=…, --stm=…, --stm4=… (F401 y F411) y --pico=…
//   run      {until, watch, i2c, serial, devices, sense, net}   corre hasta ese instante (µs) y cuenta lo que pasó
//   reset                                  botón de reinicio
// Con un circuito, varias placas comparten reloj con él y se le habla así:
//   circuit  {spec, pins, ask, keep}       lo que calcula `solver.mjs`, qué pines van a él y qué hay que contar en cada tramo
//   run      {until, boards: {id: {…}}, set, look}   `until` es el tiempo de la simulación; `set`, cambios antes de empezar
// Se cierra cuando se cierra la entrada: si Agent3D desaparece, esto también.
import readline from "node:readline";

for (const name of ["fetch", "WebSocket", "EventSource"]) delete globalThis[name];
const answer = (data) => process.stdout.write(JSON.stringify(data) + "\n");
console.log = console.error;

const MAX_EVENTS = 5000; // por tramo: un programa que mueva pines sin parar no puede llenar la memoria
const { AvrBoard } = await import("./avr.mjs");
const { EspBoard, chipOf, loadEspEmu } = await import("./esp.mjs");
const { StmBoard, isStm, loadStmEmu } = await import("./stm.mjs");
const { Stm4Board, chipOfStm4, loadStm4Emu } = await import("./stm4.mjs");
const { PicoBoard, isPico, loadPicoEmu } = await import("./pico.mjs");
const { Devices } = await import("./devices.mjs");
const { Rig } = await import("./rig.mjs");

/** Una placa con lo que tiene al lado y lo que ha pasado en ella desde la última respuesta. */
class Seat {
  constructor() {
    this.watch = new Set();
    this.i2c = new Map();
    this.screens = new Set(); // direcciones de `i2c` que son pantallas: las demás las pone cada componente
    this.lastPins = "";
    this.fresh();
    this.hooks = {
      i2c: this.i2c,
      onPin: (pin, level, at) => { if (this.watch.has(pin)) this.note(this.out.edges, [pin, level, at]); this.devices.pin(pin, level, at); },
      onSerial: (chunk) => { this.out.serial += chunk; this.devices.serial(chunk); },
      onSpi: (byte) => this.devices.spi(byte),
      onPort: () => { this.devices.port(); this.onPort?.(); },
    };
    this.use(new AvrBoard(this.hooks));
  }

  use(board) { this.board = board; this.devices = new Devices(board, this.i2c); }

  async load(program, board) {
    if (chipOf(board)) this.use(new EspBoard(espressif, this.hooks));
    else if (chipOfStm4(board)) this.use(new Stm4Board(await blackpill.fresh(chipOfStm4(board)), chipOfStm4(board), this.hooks));
    else if (isStm(board)) this.use(new StmBoard(await bluepill.fresh(), this.hooks));
    else if (isPico(board)) this.use(new PicoBoard(raspberry, this.hooks));
    this.board.load(program, board);
  }

  fresh() { this.out = { edges: [], i2c: [], serial: "", lost: false }; }
  note(list, item) { if (list.length < MAX_EVENTS) list.push(item); else this.out.lost = true; }

  /** Un PCF8574 siempre contesta y, al leerlo, devuelve lo último que se le escribió. Qué significa lo decide Agent3D. */
  expander(address) {
    let last = 0xff;
    return { write: (byte) => (this.note(this.out.i2c, [address, this.board.now(), (last = byte)]), true), read: () => last };
  }

  reset() { this.board.reset(); this.devices.start(); this.fresh(); this.lastPins = ""; }

  prepare(order) {
    const { screens, i2c, devices } = this;
    if (order.watch) this.watch = new Set(order.watch);
    if (order.i2c) {
      for (const old of screens) if (!order.i2c.includes(old)) (screens.delete(old), i2c.delete(old));
      for (const address of order.i2c) if (!screens.has(address)) (screens.add(address), i2c.set(address, this.expander(address)));
    }
    if (order.devices) devices.connect(order.devices);
    if (order.sense) devices.sense(order.sense);
    devices.step();
    if (order.serial) this.board.sendSerial(order.serial);
    if (order.net) this.board.network?.(order.net);
  }

  report() {
    const pins = this.board.pins(), text = JSON.stringify(pins), reply = { t: this.board.now(), ...this.out, devices: this.devices.report() };
    if (text !== this.lastPins) reply.pins = pins;
    this.lastPins = text;
    const net = this.board.radio?.report();
    if (net) reply.net = net;
    this.fresh();
    return reply;
  }
}

const folder = (name) => process.argv.find((a) => a.startsWith(`--${name}=`))?.slice(name.length + 3);
const espressif = folder("esp") ? await loadEspEmu(folder("esp")) : null;
const bluepill = folder("stm") ? await loadStmEmu(folder("stm")) : null;
const blackpill = folder("stm4") ? await loadStm4Emu(folder("stm4")) : null;
const raspberry = folder("pico") ? await loadPicoEmu(folder("pico")) : null;
const seats = new Map();
const seat = (id = "") => seats.get(id) ?? seats.set(id, new Seat()).get(id);
let rig = null;

const orders = {
  load: async ({ program, board, id }) => (await seat(id).load(Buffer.from(program, "base64"), board), {}),
  reset: ({ id }) => { if (rig && id === undefined) { for (const s of seats.values()) s.reset(); rig.restart(); } else seat(id).reset(); return {}; },
  circuit: (order) => { rig = new Rig(seats, order, order.keep ? rig : null); return { sizes: rig.engine.sizes }; },
  run: (order) => {
    if (rig) return rig.run(order);
    const s = seat();
    s.prepare(order);
    s.board.runUntil(order.until);
    return s.report();
  },
};

answer({ ready: true });
for await (const line of readline.createInterface({ input: process.stdin })) {
  try {
    const order = JSON.parse(line);
    answer(await orders[order.op](order));
  } catch (error) {
    answer({ error: String(error?.message ?? error) });
  }
}
