// ESP32 sobre esp-emu, el emulador de Espressif en WebAssembly. Se habla con él por su bus de cosimulación:
// tramas [largo del tema u16][tema][mensaje protobuf], según proto/esp_cosim.proto de su repositorio.
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { Radio } from "./radio.mjs";

const HEARTBEAT_US = 1000;
const SLICE_US = 100; // Lo más que corre de una vez con un circuito o un sensor que contesta: ese es el retraso como mucho
const PER_US = 16; // El circuito cuenta en dieciseisavos de µs, los ciclos de un Uno
const TOP_MV = 3300;
const NAME = "agent3d";
const text = new TextDecoder();
export const CHIPS = JSON.parse(fs.readFileSync(new URL("./esp_chips.json", import.meta.url), "utf8"));

/** Carga el emulador una vez por proceso. `folder` es la carpeta que prepara `firmware/tools.py`. */
export async function loadEspEmu(folder) {
  const at = (file) => path.join(folder, file);
  const emulator = await import(pathToFileURL(at("esp_emu.mjs")));
  const { default: proto } = await import(pathToFileURL(at("esp_cosim_pb.mjs")));
  emulator.initSync({ module: fs.readFileSync(at("esp_emu_bg.wasm")) });
  return { WasmEmulator: emulator.WasmEmulator, Message: proto.esp_cosim.v1.EmulatorMessage };
}

/** El procesador de una placa por su nombre de Arduino, o null si no es un ESP32 de los que se ejecutan. */
export function chipOf(board = "") {
  if (!board.startsWith("esp32")) return null;
  const last = board.split(":")[2] ?? board;
  return ["esp32s3", "esp32c3", "esp32p4"].find((chip) => last.startsWith(chip)) ?? "esp32";
}

/** Con Bluetooth, detrás de la imagen va la lista de funciones (`firmware/symbols.py`). */
function split(image) {
  if (image.subarray(-8).toString("latin1") !== "A3DSYMS1") return { program: image };
  const end = image.length - 12, start = end - image.readUInt32LE(end);
  return { program: image.subarray(0, start), symbols: image.subarray(start, end) };
}

const gpio = (pin) => Number(pin.replace("GPIO", ""));
const mask = (pins) => {
  const bits = pins.reduce((a, p) => a | (1n << BigInt(p)), 0n);
  return { low: Number(BigInt.asIntN(32, bits)), high: Number(BigInt.asIntN(32, bits >> 32n)), unsigned: true };
};
const bit = (low, high, pin) => ((pin < 32 ? low >>> pin : high >>> (pin - 32)) & 1) === 1;

// Dónde guarda cada chip lo que el emulador no cuenta: las resistencias internas de cada pin y por dónde salen sus puertos serie.
// De io_mux_reg.h, rtc_io_reg.h, gpio_reg.h, gpio_sig_map.h y uart_reg.h de ESP-IDF.
const MUX = { 36: 0x04, 39: 0x10, 34: 0x14, 35: 0x18, 32: 0x1c, 33: 0x20, 25: 0x24, 26: 0x28, 27: 0x2c, 14: 0x30, 12: 0x34, 13: 0x38, 15: 0x3c, 2: 0x40, 0: 0x44, 4: 0x48, 16: 0x4c, 17: 0x50, 5: 0x6c, 18: 0x70, 19: 0x74, 21: 0x7c, 22: 0x80, 3: 0x84, 1: 0x88, 23: 0x8c };
const RTC = { 25: [0x84, 27], 26: [0x88, 27], 33: [0x8c, 27], 32: [0x8c, 22], 4: [0x94, 27], 0: [0x98, 27], 2: [0x9c, 27], 15: [0xa0, 27], 13: [0xa4, 27], 12: [0xa8, 27], 14: [0xac, 27], 27: [0xb0, 27] };
const pull = {
  esp32: (n) => (RTC[n] ? [0x3ff48400 + RTC[n][0], RTC[n][1]] : [0x3ff49000 + MUX[n], 8]),
  esp32s3: (n) => [0x60009004 + 4 * n, 8],
  esp32c3: (n) => [0x60009004 + 4 * n, 8],
  esp32p4: (n) => [0x500e1004 + 4 * n, 8],
};
const SERIAL = {
  esp32: { rx: 0x3ff44130, tx: 0x3ff44530, ports: [[17, 0x3ff50000]] }, // Sin Serial2 en ninguno: esp-emu 1.6.0 pierde lo que le llega,
  esp32s3: { rx: 0x60004154, tx: 0x60004554, ports: [[15, 0x60010000, 17]] }, // GPIO17 es la salida propia de Serial1: no pasa por la matriz,
  esp32c3: { rx: 0x60004154, tx: 0x60004554, ports: [[9, 0x60010000]] },
  esp32p4: { rx: 0x500e0158, tx: 0x500e0558, ports: [[13, 0x500cb000]] },
};

/** Misma interfaz que AvrBoard. Los pines se llaman GPIO0, GPIO1… Cada cosa enchufada es un aparato en el bus del emulador. */
export class EspBoard {
  constructor(lib, { onPin = () => {}, onSerial = () => {}, onPort = () => {}, i2c = new Map() } = {}) {
    Object.assign(this, { lib, onPin, onSerial, onPort, i2c, analog: null, halt: false, quick: false });
    this.inputs = new Map();
    this.volts = new Map();
  }

  load(image, board = "esp32") {
    this.emu?.free();
    this.chip = chipOf(board);
    this.info = CHIPS[this.chip];
    this.names = this.info.pins.map((n) => `GPIO${n}`);
    this.known = new Set(this.info.pins);
    const emu = (this.emu = new this.lib.WasmEmulator(this.chip));
    emu.load_default_rom();
    const { program, symbols } = split(image);
    emu.load_firmware(program);
    if (symbols) emu.load_app_elf(symbols);
    emu.cosim_attach(HEARTBEAT_US);
    this.radio = new Radio(emu);
    this.plugs = new Map(); // nombre del aparato → si el emulador lo aceptó
    this.sent = new Map();
    this.levels = 0xffffffffffffffffn;
    this.#fresh();
    if (!this.#plug(NAME, [{ gpio: { watchPins: mask(this.info.pins) } }])) throw new Error("El emulador no aceptó las conexiones.");
    this.#restore();
  }

  /** Quitar y dar corriente: el reloj vuelve a cero y lo guardado en la memoria flash sigue ahí. */
  reset() {
    this.emu.restart();
    this.radio.fresh();
    this.#fresh();
    this.#pump();
  }

  #fresh() {
    this.before = 0; // Lo emulado antes del último reinicio que pidió el programa: el reloj del chip vuelve a cero y el nuestro no.
    this.timers = [];
    this.moment = null;
    this.shown = 0; // Hasta dónde ha visto el circuito. El emulador va por delante y lo que pasó espera en `ahead`.
    this.ahead = [];
    this.face = null;
    this.dirty = true;
  }

  #restore() {
    for (const [pin, level] of this.inputs) this.setPin(pin, level);
    for (const [pin, mv] of this.volts) this.setAnalog(pin, mv);
  }

  now() { return this.before + this.emu.emulated_us(); }

  /** Lo que mira el circuito: cuánto lleva corrido esta placa para él. */
  get cpu() { return { cycles: Math.round(this.shown * PER_US) }; }

  runUntil(us) {
    this.face = null;
    while (this.now() < us) this.#slice(us);
  }

  /** Corre hasta ese ciclo o hasta que alguien pida parar (`halt`), enseñando cada cambio de pin a su hora. */
  step(end) {
    const to = end / PER_US;
    this.halt = false;
    if (!this.face) { this.face = this.#modes(); this.ahead = []; this.shown = this.now(); this.onPort(); }
    while (this.shown < to && !this.halt) {
      const next = this.ahead[0], until = this.now();
      if (next && next.at <= to) {
        this.ahead.shift();
        this.shown = Math.max(this.shown, next.at);
        if (this.face.get(next.pin) !== next.mode) { this.face.set(next.pin, next.mode); this.onPort(); }
      } else if (next || until >= to) this.shown = to;
      else { this.shown = Math.max(this.shown, until); this.#probe(); this.#slice(to); this.#settle(); }
    }
    return this.cpu.cycles;
  }

  /** Antes de cada trozo, la tensión del circuito en los pines que miden. */
  #probe() {
    for (const n of this.info.analog) {
      const pin = `GPIO${n}`, volts = this.face.get(pin) === "input" ? this.analog?.(pin) : undefined;
      if (volts !== undefined) this.setAnalog(pin, volts * 1000);
    }
  }

  /** Los modos de verdad al acabar el trozo: soltar un pin o ponerlo de salida no siempre cambia su nivel. */
  #settle() {
    const last = new Map(this.face), at = this.now(), real = this.#modes();
    this.ahead = this.ahead.filter((e) => real.get(e.pin) === "high" || real.get(e.pin) === "low" || last.get(e.pin) === "high" || last.get(e.pin) === "low");
    for (const e of this.ahead) last.set(e.pin, e.mode);
    for (const [pin, mode] of real) if (last.get(pin) !== mode) this.ahead.push({ at, pin, mode });
  }

  #slice(us) {
    const { emu } = this, begun = this.now(), end = Math.min(us, begun + (this.quick || this.face ? SLICE_US : Infinity), this.timers[0]?.at ?? Infinity);
    this.#devices();
    let stuck = 0;
    for (let left = end - this.now(); left > 0; left = end - this.now()) {
      const out = emu.run_until(Math.max(1, Math.ceil(left * emu.cycles_per_us())) << Math.min(stuck, 10)); // Un paso menor que el del reloj del chip no lo mueve: se pide más
      this.dirty = true;
      if (out) this.onSerial(out, this.now());
      const answered = this.#pump();
      if (emu.faulted()) throw new Error(emu.fault_report());
      if (emu.needs_restart()) { const was = this.now(); emu.restart(); this.radio.fresh(); this.before = was; this.#pump(); }
      // Se para antes de tiempo cuando espera a un aparato del bus. Si nadie avanza ni contesta, es un fallo nuestro.
      stuck = end - this.now() < left || answered ? 0 : stuck + 1;
      if (stuck > 100) throw new Error(`El emulador no avanza: ${emu.cosim_awaited() || "sin motivo"}`);
    }
    this.radio.step(emu.emulated_us());
    while (this.timers.length && this.timers[0].at <= this.now()) {
      const { at, done } = this.timers.shift();
      this.moment = at;
      done();
      this.moment = null;
    }
  }

  /** Hace algo dentro de unos microsegundos, contados desde lo que lo provocó. */
  after(us, done) {
    const at = (this.moment ?? this.now()) + us;
    let i = this.timers.length;
    while (i && this.timers[i - 1].at > at) i--;
    this.timers.splice(i, 0, { at, done });
  }

  setPin(pin, level) {
    this.inputs.set(pin, level);
    const n = gpio(pin), name = `pin${n}`;
    if (!this.known.has(n) || !this.#plug(name, [{ gpio: { drivePins: mask([n]) } }]) || this.sent.get(name) === Boolean(level)) return;
    this.sent.set(name, Boolean(level));
    this.#send(name, { gpioDrive: { pin: n, level: Boolean(level) } });
    this.#pump();
  }

  /** Suelta un pin que movía `setPin`: queda lo que haga la resistencia interna, si el programa la puso. */
  free(pin) { if (this.inputs.delete(pin)) this.#unplug(`pin${gpio(pin)}`); }

  /** Un pin que no mide se queda como está: es un error de montaje, y ya lo dice el aviso. */
  setAnalog(pin, millivolts) {
    this.volts.set(pin, millivolts);
    const n = gpio(pin), name = `adc${n}`, mv = Math.round(Math.min(TOP_MV, Math.max(0, millivolts)));
    if (!this.info.analog.includes(n) || this.sent.get(name) === mv || !this.#plug(name, [{ analog: { pin: n } }])) return;
    this.sent.set(name, mv);
    this.#send(name, { analogDrive: { pin: n, millivolts: mv } });
    this.#pump();
  }

  /** Cómo tiene el programa un pin: high, low, pullup o input. */
  mode(pin) {
    if (this.face) return this.face.get(pin) ?? "input";
    return this.known.has(gpio(pin)) ? this.#mode(gpio(pin)) : "input";
  }

  pins() { return Object.fromEntries(this.#modes()); }

  #modes() { return new Map(this.names.map((name, i) => [name, this.#mode(this.info.pins[i])])); }

  #mode(n) {
    if (this.dirty) { this.state = this.emu.gpio_state(); this.dirty = false; }
    if (bit(this.state[2], this.state[3], n)) return (this.levels >> BigInt(n)) & 1n ? "high" : "low";
    const [address, at] = pull[this.chip](n);
    return (this.#word(address) >>> at) & 1 ? "pullup" : "input";
  }

  #word(address) {
    const b = this.emu.read_memory(address, 4);
    return (b[0] | (b[1] << 8) | (b[2] << 16) | (b[3] << 24)) >>> 0;
  }

  /** Conexiones que abre, alimenta o cierra Agent3D con el programa: {open: [[id, puerto]], send: [[id, base64]], close: [id], ble: [orden]}. */
  network(order) { this.radio.order(order); this.radio.ble.order(order.ble ?? []); }

  /** Texto que llega por el puerto serie del USB. */
  sendSerial(chars) { this.emu.uart_input(Buffer.from(chars, "latin1")); }

  /** Un byte que otro aparato manda por el puerto serie. False si nadie escucha ahí o la velocidad no casa. */
  hear(pin, byte, baud) {
    const n = gpio(pin);
    if (n === this.info.console) { this.emu.uart_input(Uint8Array.of(byte)); return true; }
    const port = this.#port(n);
    if (!port) return false;
    const name = `serie${n}-${port.tx}`;
    if (!this.#plug(name, [{ uart: { txPin: port.tx, rxPin: n } }])) return false;
    const fits = Math.abs(port.baud / baud - 1) < 0.045;
    this.#send(name, { uartRx: { data: Uint8Array.of(fits ? byte : (byte * 37 + 11) & 255) } });
    return fits;
  }

  /** Qué puerto serie escucha en un pin, por cuál contesta y a qué velocidad, según lo que haya escrito el programa en el chip. */
  #port(n) {
    const map = SERIAL[this.chip], listens = this.chip === "esp32c3" ? 64 : 128;
    const found = map.ports.findIndex(([signal]) => { const x = this.#word(map.rx + 4 * signal); return x & listens && (x & (listens - 1) & 63) === n; });
    if (found < 0) return null;
    const tx = this.info.pins.find((p) => (this.#word(map.tx + 4 * p) & 511) === map.ports[found][0]) ?? map.ports[found][2];
    if (tx === undefined) return null;
    const base = map.ports[found][1], div = this.#word(base + 0x14), parts = (div & (this.chip === "esp32" ? 0xfffff : 0xfff)) + ((div >>> 20) & 15) / 16;
    if (!parts) return null;
    if (this.chip === "esp32") return { tx, baud: ((this.#word(base + 0x20) >>> 27) & 1 ? 80e6 : 1e6) / parts };
    if (this.chip === "esp32p4") return { tx, baud: [40e6, 17.5e6, 80e6][(this.#word(0x500e606c) >>> 24) & 3] / ((this.#word(0x500e6070) & 255) + 1) / parts };
    const clock = this.#word(base + 0x78);
    return { tx, baud: [0, 80e6, 17.5e6, 40e6][(clock >>> 20) & 3] / (((clock >>> 12) & 255) + 1) / parts };
  }

  close() { this.emu?.free(); this.emu = null; }

  /** Las pantallas y sensores del I2C se pueden poner y quitar en marcha. */
  #devices() {
    const { sda: sdaPin, scl: sclPin } = this.info;
    for (const addr of this.i2c.keys()) this.#plug(`i2c${addr}`, [{ i2c: { addr, sdaPin, sclPin } }]);
    for (const name of this.plugs.keys()) if (name.startsWith("i2c") && !this.i2c.has(Number(name.slice(3)))) this.#unplug(name);
  }

  #plug(name, claims) {
    if (!this.plugs.has(name)) {
      this.plugs.set(name, false);
      this.#send(name, { register: { protoVersion: 1, name, claims } });
      this.#pump();
    }
    return this.plugs.get(name);
  }

  #unplug(name) {
    if (this.plugs.get(name)) this.emu.cosim_unplug(name);
    this.plugs.delete(name);
    this.sent.delete(name);
  }

  #send(name, message) { this.emu.cosim_push_inbound(name, this.lib.Message.encode(message).finish()); }

  /** Entrega lo pendiente en los dos sentidos. Dice si se contestó algo. */
  #pump() {
    let answered = false;
    for (;;) {
      this.emu.cosim_service();
      let replies = 0;
      for (let frame; (frame = this.emu.cosim_take_outbound())?.length; ) {
        const start = 2 + (frame[0] | (frame[1] << 8));
        const topic = text.decode(frame.subarray(2, start));
        if (topic === "SIM/CLOCK") continue;
        replies += this.#receive(topic.slice(1), this.lib.Message.decode(frame.subarray(start)));
      }
      if (!replies) return answered;
      answered = true;
    }
  }

  #receive(from, message) {
    const { gpioLevel, registerAck, chipReset, busRequest } = message;
    if (registerAck) {
      this.plugs.set(from, Boolean(registerAck.accepted));
      if (from === NAME) this.levels = wide(registerAck.pinLevels);
    } else if (chipReset) this.levels = wide(chipReset.pinLevels);
    else if (gpioLevel) {
      const n = gpioLevel.pin, level = Number(gpioLevel.level), one = 1n << BigInt(n);
      if (!this.known.has(n)) return 0;
      this.levels = level ? this.levels | one : this.levels & ~one;
      const at = this.before + Number(message.simTimeNs) / 1000, pin = `GPIO${n}`;
      if (this.face) this.ahead.push({ at, pin, mode: level ? "high" : "low" });
      this.moment = at;
      this.onPin(pin, level, at);
      this.moment = null;
    } else if (busRequest?.i2c) {
      const { addr, write, readLen } = busRequest.i2c;
      const device = this.i2c.get(addr);
      let ack = Boolean(device);
      for (const byte of write) ack &&= device.write(byte);
      const data = ack ? Uint8Array.from({ length: readLen }, () => device.read()) : new Uint8Array();
      device?.stop?.();
      this.#send(from, { busReply: { correlationId: busRequest.correlationId, ack, data, op: 1 } });
      return 1;
    }
    return 0;
  }
}

const wide = (x) => (typeof x === "object" && x ? (BigInt(x.high >>> 0) << 32n) | BigInt(x.low >>> 0) : BigInt(x ?? 0));
