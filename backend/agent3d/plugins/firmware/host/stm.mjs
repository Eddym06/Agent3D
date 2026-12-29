// STM32F103 (Blue Pill) sobre STM32-Bluepill-emu, en WebAssembly. Se usa su núcleo directamente: el envoltorio que trae escribe en
// una dirección fija de la memoria del programa para arreglar una demo suya, y eso estropearía cualquier otro.
// Cuenta instrucciones: una instrucción es un ciclo de 72 MHz. Un programa de verdad va algo más lento; los tiempos de reloj no cambian.
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const MHZ = 72;
const PER_US = 16; // El circuito cuenta en dieciseisavos de µs
const SLICE = 720; // Instrucciones de una vez, como mucho: lo que tarda en enterarse de una interrupción de fuera (10 µs)
const FINE = 144; // Con alguien que contesta a pulsos o un circuito
const LEAST = 16;
const [FLASH, FLASH_BYTES, RAM_BYTES] = [0x08000000, 128 * 1024, 20 * 1024]; // El C8 dice 64 kB; el compilador no deja pasarse
const [FLASHER, PAGE] = [0x40022000, 1024];
const [RCC, MAPR] = [0x40021018, 0x40010004];
const PORT = 0x40010800;
const TIMERS = { 1: 0x40012c00, 2: 0x40000000, 3: 0x40000400, 4: 0x40000800 };
const USARTS = { PA10: 0x40013800, PA3: 0x40004400, PB11: 0x40004800 };
const I2CS = { 1: 0x40005400, 2: 0x40005800 };
const [I2C_START, I2C_WRITE, I2C_READ, I2C_STOP, UART] = [2, 3, 4, 5, 6];
const LONG = { 1: (e, i) => 6 + e[i + 2] + e[i + 3], 2: 4, 3: 3, 4: 2, 5: 2, 6: 3, 7: 2, 8: 3, 9: 2, 10: 3, 11: 2, 12: 2, 13: 2, 14: 12, 15: 12, 16: 4, 17: 6, 18: (e, i) => 3 + e[i + 2], 19: 3, 20: (e, i) => 5 + e[i + 4], 21: 4, 22: 3 };
export const ANALOG = ["PA0", "PA1", "PA2", "PA3", "PA4", "PA5", "PA6", "PA7", "PB0", "PB1"];
const NAMES = [["A", 0, 15], ["B", 0, 15], ["C", 13, 15]].flatMap(([l, a, b]) => Array.from({ length: b - a + 1 }, (_, i) => `P${l}${a + i}`));
const at = (pin) => [pin.charCodeAt(1) - 65, Number(pin.slice(2))];

let made = 0;
/** Cada placa necesita su copia del emulador: guarda su estado en variables globales. */
export async function loadStmEmu(folder) {
  const glue = pathToFileURL(path.join(folder, "stm32_bluepill_wasm.mjs")), module = new WebAssembly.Module(fs.readFileSync(path.join(folder, "stm32_bluepill_wasm_bg.wasm")));
  return { fresh: async () => { const emu = await import(`${glue}?placa=${made++}`); emu.initSync({ module }); return emu; } };
}

export const isStm = (board = "") => board.startsWith("STMicroelectronics:stm32:");

/** Misma interfaz que AvrBoard. Los pines se llaman PA0, PB6, PC13… */
export class StmBoard {
  constructor(emu, { onPin = () => {}, onSerial = () => {}, onPort = () => {}, i2c = new Map() } = {}) {
    Object.assign(this, { emu, onPin, onSerial, onPort, i2c, analog: null, halt: false, quick: false, full: 3.3 });
    this.inputs = new Map();
    this.volts = new Map();
  }

  load(image) { this.image = new Uint8Array(FLASH_BYTES).fill(0xff); this.image.set(image); this.started = false; this.reset(); }

  reset() {
    this.before = 0;
    this.timers = [];
    this.moment = null;
    this.shown = 0;
    this.ahead = [];
    this.face = null;
    this.#boot();
  }

  #boot() {
    const { emu } = this;
    if (this.started) this.image = emu.rustcpu_mem_read(FLASH, FLASH_BYTES); // Lo que el programa guardó sigue ahí al reiniciar
    this.started = true;
    const { image } = this, words = new DataView(image.buffer, image.byteOffset);
    this.buses = [...this.i2c.keys()].sort().join();
    emu.reset_ext_devices();
    // Una memoria en cada dirección para que alguien conteste que está; lo que dice lo pone el componente
    for (const address of this.i2c.keys()) for (const bus of ["I2C1", "I2C2"]) emu.add_i2c_eeprom(bus, address, new Uint8Array(1));
    emu.init();
    emu.rustcpu_init(words.getUint32(0, true), words.getUint32(4, true), FLASH_BYTES, RAM_BYTES);
    emu.rustcpu_load(image, FLASH);
    emu.periph_write(RCC, 4, 1);
    this.#undebug();
    this.#flasher();
    emu.periph_write(RCC, 4, 0);
    emu.adc_set_rc_tau(0);
    emu.get_uart_output();
    this.start = Number(emu.instruction_count_now());
    this.count = 0;
    emu.rustcpu_write_tap(true); // Qué registros toca el programa: lo demás no hay que volver a leerlo
    this.#ports();
    this.#clocks();
    this.pwm = new Map();
    this.levels = new Map();
    this.talk = [null, null, null];
    this.reading = new Set();
    for (const [pin, level] of this.inputs) this.setPin(pin, level);
    for (const [pin, mv] of this.volts) this.setAnalog(pin, mv);
  }

  now() { return this.before + this.count / MHZ; }
  get cpu() { return { cycles: Math.round(this.shown * PER_US) }; }

  runUntil(us) {
    this.face = null;
    while (this.now() < us) this.#slice(us);
  }

  /** Corre hasta ese ciclo o hasta que alguien pida parar (`halt`), enseñando cada cambio de pin a su hora. */
  step(end) {
    const to = end / PER_US;
    this.halt = false;
    if (!this.face) { this.face = new Map(NAMES.map((n) => [n, this.#mode(n)])); this.ahead = []; this.shown = this.now(); this.onPort(); }
    while (this.shown < to && !this.halt) {
      const next = this.ahead[0], until = this.now();
      if (next && next.at <= Math.min(to, until)) {
        this.ahead.shift();
        this.shown = Math.max(this.shown, next.at);
        if (this.face.get(next.pin) !== next.mode) { this.face.set(next.pin, next.mode); this.onPort(); }
      } else if (until >= to) this.shown = to;
      else { this.shown = Math.max(this.shown, until); this.#probe(); this.#slice(to); this.#settle(); }
    }
    return this.cpu.cycles;
  }

  #probe() {
    for (const pin of ANALOG) {
      const volts = this.face.get(pin) === "input" ? this.analog?.(pin) : undefined;
      if (volts !== undefined) this.setAnalog(pin, volts * 1000);
    }
  }

  #settle() {
    if (!this.moved) return;
    const last = new Map(this.face);
    for (const e of this.ahead) last.set(e.pin, e.mode);
    for (const pin of NAMES) { const mode = this.#mode(pin); if (last.get(pin) !== mode) this.ahead.push({ at: this.now(), pin, mode }); }
    this.ahead.sort((a, b) => a.at - b.at);
  }

  #slice(us) {
    const { emu } = this, goal = Math.min(us, this.timers[0]?.at ?? Infinity);
    if (this.buses !== [...this.i2c.keys()].sort().join()) { this.before = this.now(); this.#boot(); } // Al poner o quitar algo del I2C hay que arrancarla otra vez
    const left = Math.ceil((goal - this.now()) * MHZ);
    if (left > 0) {
      emu.rustcpu_dma_pump();
      const done = emu.rustcpu_run(Math.max(1, Math.min(left, this.#calm(this.quick || this.face ? FINE : SLICE))));
      const fault = emu.rustcpu_fault();
      if (fault.length) throw new Error(`El programa se ha roto en 0x${(fault[0] >>> 0).toString(16)}: el emulador no entiende la instrucción 0x${(fault[1] >>> 0).toString(16)}.`);
      const status = emu.process_batch(done);
      emu.rustcpu_dma_pump();
      if (status & 0x40000000 && !(status & 0x20000000)) emu.rustcpu_dispatch();
      if (emu.rustcpu_fault().length) throw new Error("El programa se ha roto dentro de una interrupción.");
      this.count = Number(emu.instruction_count_now()) - this.start;
      const writes = emu.rustcpu_take_writes();
      if (this.wipe !== null) { emu.rustcpu_mem_write_raw(this.wipe, new Uint8Array(PAGE).fill(0xff)); this.wipe = null; }
      let ports = false, clocks = false, again = false;
      for (let i = 0; i < writes.length; i += 3) {
        const where = writes[i] >>> 0;
        if (where >= 0x40010000 && where < 0x40011400) ports = true;
        else if (where < 0x40000c00 || (where >= 0x40012c00 && where < 0x40013000)) clocks = true;
        if (where === MAPR) this.#undebug();
        if (where === 0xe000ed0c) again = Boolean(writes[i + 2] & 4); // NVIC_SystemReset()
      }
      if (ports) this.#ports();
      if (ports || clocks) this.#clocks();
      this.moved = ports;
      this.#edges();
      this.#events();
      if (again || emu.is_watchdog_reset_requested()) { this.before = this.now(); this.#boot(); }
    }
    while (this.timers.length && this.timers[0].at <= this.now()) {
      const { at: when, done } = this.timers.shift();
      this.moment = when;
      done();
      this.moment = null;
    }
  }

  /** El controlador de la memoria flash (EEPROM.write). El del emulador se queda siempre ocupado y cuelga el programa.
      Borra, pero lo que se escribe se pierde: el emulador no deja ver las escrituras en su memoria flash. Aquí borrar dura hasta el final del tramo:
      desde dentro de una consulta no se puede tocar su memoria. */
  #flasher() {
    const regs = { 0: 0x32, 0x10: 0x80, 0x1c: 0x03fffffc, 0x20: 0xffffffff };
    this.wipe = null;
    this.emu.register_js_peripheral(FLASHER, 0x24, (at) => (at === FLASHER + 0x0c ? Number(this.wipe !== null) : regs[at - FLASHER] ?? 0), (at, value) => {
      const reg = at - FLASHER;
      if (reg === 4) { if (value >>> 0 === 0xcdef89ab) regs[0x10] &= ~0x80; } else if (reg !== 0x0c && reg < 0x1c) regs[reg] = value;
      if (reg === 0x10 && (value & 0x42) === 0x42) this.wipe = regs[0x14] & ~(PAGE - 1);
    });
  }

  /** PA15, PB3 y PB4, libres del depurador. El emulador no deja configurarlos antes de soltarlos y toma por «depurador puesto» el 111
      que escribe Arduino al mover otras cosas; en el chip, lo primero vale y lo segundo no cambia nada. */
  #undebug() {
    const was = this.emu.periph_read(MAPR, 4), mode = (was >>> 24) & 7;
    if (mode !== 2 && mode !== 4) this.emu.periph_write(MAPR, 4, (was & ~0x07000000) | 0x02000000);
  }

  #ports() {
    const read = (at) => this.emu.periph_read(at, 4);
    this.gpio = [0, 1, 2].map((p) => [read(PORT + 0x400 * p), read(PORT + 0x400 * p + 4), read(PORT + 0x400 * p + 0x0c)]);
  }

  /** Los temporizadores en marcha: qué interrupciones piden y qué pines mueven. */
  #clocks() {
    const { emu } = this;
    this.clocks = [];
    for (const [n, base] of Object.entries(TIMERS)) {
      const read = (at) => emu.periph_read(base + at, 4);
      if (!(read(0) & 1)) continue;
      const each = read(0x28) + 1, turn = read(0x2c) + 1, out = n !== "1" || read(0x44) & 0x8000 ? read(0x20) : 0;
      const widths = [0x34, 0x38, 0x3c, 0x40].map(read), pulses = [];
      for (let c = 0; c < 4; c++) {
        const mode = (out >> (4 * c)) & 1 ? (read(0x18 + 4 * (c >> 1)) >> (8 * (c & 1) + 4)) & 7 : 0, code = mode >= 6 ? emu.tim_chan_pin(Number(n), c) : -1;
        if (code < 0 || code >> 4 > 2) continue;
        const pin = `P${"ABC"[code >> 4]}${code & 15}`, x = this.#nibble(pin);
        if (x & 3 && x & 8) pulses.push({ key: `${n}.${c}`, pin, base, each, turn: turn * each, high: Math.min(turn, widths[c]) * each, flip: (mode === 7) !== Boolean((out >> (4 * c + 1)) & 1) });
      }
      this.clocks.push({ base, asks: read(0x0c) & 31, each, turn, widths, pulses });
    }
  }

  /** Cuánto puede correr sin pasarse de la siguiente interrupción de un temporizador: la biblioteca Servo mide así sus pulsos. */
  #calm(most) {
    const { emu } = this;
    let out = most;
    for (const { base, asks, each, turn, widths } of this.clocks) {
      if (!asks) continue;
      const count = emu.periph_read(base + 0x24, 4);
      if (asks & 1) out = Math.min(out, (turn - count) * each);
      for (let c = 0; c < 4; c++) if (asks & (2 << c)) out = Math.min(out, ((((widths[c] - count) % turn) + turn) % turn || turn) * each);
    }
    return Math.max(LEAST, out);
  }

  /** Cambios de los pines: los que escribe el programa y los que hacen solos los temporizadores (PWM), que el emulador no cuenta. */
  #edges() {
    const { emu } = this, found = [], low = Number(BigInt.asUintN(32, emu.instruction_count_now()));
    const events = emu.gpio_take_pin_events();
    for (let i = 0; i < events.length; i += 4) if (events[i] < 3) found.push([`P${"ABC"[events[i]]}${events[i + 1]}`, events[i + 2], this.count + ((events[i + 3] - low) | 0)]);
    this.#pulses(found);
    found.sort((a, b) => a[2] - b[2]);
    for (const [pin, level, count] of found) {
      if (this.levels.get(pin) === level) continue;
      this.levels.set(pin, level);
      const when = this.before + count / MHZ;
      if (this.face) this.ahead.push({ at: when, pin, mode: this.#shape(pin) === "pp" ? (level ? "high" : "low") : level ? "input" : "low" });
      this.moment = when;
      this.onPin(pin, level, when);
      this.moment = null;
    }
  }

  #pulses(found) {
    const now = new Map();
    for (const { pulses } of this.clocks) for (const { key, pin, base, each, turn, high, flip } of pulses) {
      let p = this.pwm.get(key);
      if (!p || p.turn !== turn || p.pin !== pin) { p = { pin, turn, high, at: this.count - this.emu.periph_read(base + 0x24, 4) * each }; found.push([pin, Number((this.count - p.at < high) !== flip), this.count]); }
      now.set(key, p);
      for (;;) { // Cada vuelta usa el ancho que tenía al empezar, como el chip
        if (!p.fell && p.at + p.high <= this.count) { p.fell = true; if (p.high < turn) found.push([pin, Number(flip), p.at + p.high]); }
        if (p.at + turn > this.count) break;
        p.at += turn;
        p.high = high;
        p.fell = false;
        if (high > 0) found.push([pin, Number(!flip), p.at]);
      }
    }
    this.pwm = now;
  }

  #events() {
    const { emu } = this, e = emu.drain_events();
    let text = "";
    for (let i = 0; i < e.length; ) {
      const type = e[i], ch = e[i + 1], long = LONG[type];
      if (type === UART && ch === 1) text += String.fromCharCode(e[i + 2]);
      else if (type === I2C_START) {
        const device = (this.talk[ch] = this.i2c.get(e[i + 2]) ?? null);
        emu.i2c_clear_rx(ch);
        this.reading.delete(ch);
        if (device && e[i + 3]) emu.i2c_inject_rx(ch, Uint8Array.from({ length: 32 }, () => device.read())); // No se sabe cuántos pedirá: Wire no pide más de 32
      } else if (type === I2C_WRITE) this.talk[ch]?.write(e[i + 2]);
      else if (type === I2C_READ) this.reading.add(ch);
      else if (type === I2C_STOP) { this.talk[ch]?.stop?.(); this.talk[ch] = null; }
      if (!long) break;
      i += typeof long === "function" ? long(e, i) : long;
    }
    if (text) this.onSerial(text, this.now());
    for (const ch of this.reading) if (this.talk[ch]) this.#tail(I2CS[ch]); else if (this.#rest(ch)) this.reading.delete(ch);
  }

  /** Tras leer, el emulador deja el bus como ocupado. Otra parada con todo ya leído lo suelta. */
  #rest(ch) {
    const { emu } = this, base = I2CS[ch];
    if (emu.periph_read(base + 0x14, 4) & 3) return false;
    emu.periph_write(base, 4, emu.periph_read(base, 4) | 0x200);
    emu.i2c_clear_rx(ch); // Lo que sobra haría contestar a direcciones donde no hay nadie
    return true;
  }

  /** Los tres últimos bytes de una lectura los espera el programa con otro aviso (BTF). El emulador solo lo da si le quedan tres por
      entregar, y aquí siempre hay de más: se le da apagando otra vez el aviso normal, que es lo que hace el programa al llegar ahí. */
  #tail(base) {
    const { emu } = this, asks = emu.periph_read(base + 4, 4);
    if ((asks & 0x600) !== 0x200 || (emu.periph_read(base + 0x14, 4) & 0x44) !== 0x40) return;
    emu.periph_write(base + 4, 4, asks | 0x400);
    emu.periph_write(base + 4, 4, asks);
  }

  after(us, done) {
    const when = (this.moment ?? this.now()) + us;
    let i = this.timers.length;
    while (i && this.timers[i - 1].at > when) i--;
    this.timers.splice(i, 0, { at: when, done });
  }

  setPin(pin, level) { this.inputs.set(pin, level); this.emu.gpio_set_input(...at(pin), Boolean(level)); }

  setAnalog(pin, millivolts) {
    this.volts.set(pin, millivolts);
    if (ANALOG.includes(pin)) this.emu.gpio_set_analog(...at(pin), Math.round((Math.min(3300, Math.max(0, millivolts)) * 4095) / 3300));
  }

  #nibble(pin) { const [port, n] = at(pin); return (this.gpio[port][n >> 3] >>> (4 * (n & 7))) & 15; }

  #shape(pin) { const x = this.#nibble(pin); return !(x & 3) ? "in" : x & 4 ? "od" : "pp"; }

  /** Cómo tiene el programa un pin: high, low, pullup o input. */
  mode(pin) { return this.face?.get(pin) ?? (NAMES.includes(pin) ? this.#mode(pin) : "input"); }

  #mode(pin) {
    const x = this.#nibble(pin), [port, n] = at(pin), out = (this.gpio[port][2] >>> n) & 1;
    if (!(x & 3)) return x >> 2 === 2 && out ? "pullup" : "input";
    const level = x & 8 ? this.levels.get(pin) ?? 1 : out; // Un pin que lleva un periférico descansa en alto
    return level ? (x & 4 ? "input" : "high") : "low";
  }

  pins() { return Object.fromEntries(NAMES.map((pin) => [pin, this.#mode(pin)])); }

  /** Texto que llega por el puerto serie principal (PA10). */
  sendSerial(chars) { for (const byte of Buffer.from(chars, "latin1")) this.emu.uart_rx_byte(USARTS.PA10, byte); }

  /** Un byte que otro aparato manda por el puerto serie. False si nadie escucha ahí o la velocidad no casa. */
  hear(pin, byte, baud) {
    const base = USARTS[pin];
    if (!base || (this.emu.periph_read(base + 0x0c, 4) & 0x2004) !== 0x2004) return false;
    const [, , slow, fast] = this.emu.rcc_clocks_hz(), real = (pin === "PA10" ? fast : slow) / this.emu.periph_read(base + 8, 4);
    const fits = Math.abs(real / baud - 1) < 0.045;
    this.emu.uart_rx_byte(base, fits ? byte : (byte * 37 + 11) & 255);
    return fits;
  }

  close() { this.emu = null; }
}
