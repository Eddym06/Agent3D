// STM32F401 y F411 (Black Pill) sobre stm32-emu, en WebAssembly. Se usa su núcleo directamente, sin su envoltorio.
// El emulador lleva la cuenta en ciclos del chip, esperas de la memoria incluidas; `step` recibe instrucciones. Alargar los ciclos
// (`set_clock_ppm`) haría correr más la simulación, pero un programa que mide pulsos, como el de un DHT22, deja de llegar a tiempo.
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const PER_US = 16; // El circuito cuenta en dieciseisavos de µs
const FINE = 24; // Instrucciones de una vez: menos de 1 µs. Dos digitalWrite no caben
const NEAR = 160; // Con los pines vigilados, que paran la cuenta en cada cambio
const HOT = 200; // µs que se vigilan los pines desde el último cambio
const PULSE = 1920; // Ciclos (20 µs) entre avisos a los periféricos, si no hay nada antes: cada uno cuesta como correr 40 instrucciones
const FLASH = 0x08000000;
const PORTS = [0x40020000, 0x40020400, 0x40020800];
const TIMERS = { 1: 0x40010000, 2: 0x40000000, 3: 0x40000400, 4: 0x40000800, 5: 0x40000c00, 9: 0x40014000, 10: 0x40014400, 11: 0x40014800 };
// Qué canal de qué temporizador lleva un pin según su función alternativa (tabla 9 de las hojas de datos del F401 y del F411)
const ROUTES = {
  1: { PA8: [1, 0], PA9: [1, 1], PA10: [1, 2], PA11: [1, 3], PA7: [1, 0, 1], PB13: [1, 0, 1], PB0: [1, 1, 1], PB14: [1, 1, 1], PB1: [1, 2, 1], PB15: [1, 2, 1],
    PA0: [2, 0], PA5: [2, 0], PA15: [2, 0], PA1: [2, 1], PB3: [2, 1], PA2: [2, 2], PB10: [2, 2], PA3: [2, 3] },
  2: { PA6: [3, 0], PB4: [3, 0], PA7: [3, 1], PB5: [3, 1], PB0: [3, 2], PB1: [3, 3], PB6: [4, 0], PB7: [4, 1], PB8: [4, 2], PB9: [4, 3], PA0: [5, 0], PA1: [5, 1], PA2: [5, 2], PA3: [5, 3] },
  3: { PA2: [9, 0], PA3: [9, 1], PB8: [10, 0], PB9: [11, 0] },
};
const USARTS = { PA10: 0x40011000, PA3: 0x40004400, PA12: 0x40011400 };
const BUSES = { I2C1: 0x40005400, I2C2: 0x40005800, I2C3: 0x40005c00 };
const CHIPS = { F401: { name: "stm32f401", mhz: 84, flash: 256, ram: 64 }, F411: { name: "stm32f411", mhz: 96, flash: 512, ram: 128 } }; // MHz: a los que las pone el soporte de Arduino
const ANALOG = ["PA0", "PA1", "PA2", "PA3", "PA4", "PA5", "PA6", "PA7", "PB0", "PB1"];
const NAMES = [["A", 0, 15], ["B", 0, 15], ["C", 13, 15]].flatMap(([l, a, b]) => Array.from({ length: b - a + 1 }, (_, i) => `P${l}${a + i}`)).filter((p) => p !== "PB11"); // La Black Pill no saca PB11
const at = (pin) => [pin.charCodeAt(1) - 65, Number(pin.slice(2))];
const PINS = NAMES.map((pin) => [pin, ...at(pin)]);

export const chipOfStm4 = (board = "") => CHIPS[/^STMicroelectronics:stm32:GenF4:pnum=BLACKPILL_(F401|F411)C[CE]$/.exec(board)?.[1]];

let made = 0;
/** Cada placa necesita su copia del emulador: guarda su estado en variables globales. */
export async function loadStm4Emu(folder) {
  const glue = pathToFileURL(path.join(folder, "stm32_periph_wasm.mjs")), module = new WebAssembly.Module(fs.readFileSync(path.join(folder, "stm32_periph_wasm_bg.wasm")));
  return { fresh: async (chip) => { const emu = await import(`${glue}?placa=${made++}`); emu.initSync({ module }); return { emu, svd: fs.readFileSync(path.join(folder, `${chip.name}.svd`), "utf8") }; } };
}

/** Misma interfaz que AvrBoard. Los pines se llaman PA0, PB6, PC13… */
export class Stm4Board {
  constructor({ emu, svd }, chip, { onPin = () => {}, onSerial = () => {}, onPort = () => {}, i2c = new Map() } = {}) {
    Object.assign(this, { emu, svd, chip, mhz: chip.mhz, onPin, onSerial, onPort, i2c, analog: null, halt: false, quick: false, full: 3.3 });
    this.inputs = new Map();
    this.volts = new Map();
  }

  load(image) { this.image = new Uint8Array(this.chip.flash * 1024).fill(0xff); this.image.set(image); this.fresh = true; this.reset(); }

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
    const { emu, chip } = this, image = this.core && !this.fresh ? (this.image = this.core.mem_read(FLASH, chip.flash * 1024)) : this.image, words = new DataView(image.buffer, image.byteOffset); // Lo que el programa guardó sigue ahí al reiniciar
    this.fresh = false;
    this.buses = [...this.i2c.keys()].sort().join();
    this.core?.free();
    emu.reset_state();
    for (const address of this.i2c.keys()) for (const bus of Object.keys(BUSES)) emu.i2c_register_slave(bus, address);
    emu.init_svd_chip(this.svd, chip.name);
    this.core = new emu.WasmCpu(words.getUint32(0, true), words.getUint32(4, true), chip.flash * 1024, chip.ram * 1024);
    this.core.set_deliver_irqs(true);
    this.core.load_firmware(image, FLASH);
    emu.get_uart_output();
    this.sent = emu.uart_tx_len(USARTS.PA10);
    this.start = Number(emu.instruction_count());
    this.count = 0;
    this.watching = null;
    this.hot = -Infinity;
    this.pwm = new Map();
    this.levels = new Map();
    this.clocks = [];
    this.running = new Map();
    this.ticked = 0;
    this.next = 0;
    this.talk = {};
    this.#ports();
    this.odr = this.gpio.map((g) => g.odr);
    for (const [pin, level] of this.inputs) this.setPin(pin, level);
    for (const [pin, mv] of this.volts) this.setAnalog(pin, mv);
  }

  now() { return this.before + this.count / this.mhz; }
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
    const { emu, core } = this, goal = Math.min(us, this.timers[0]?.at ?? Infinity);
    if (this.buses !== [...this.i2c.keys()].sort().join()) { this.before = this.now(); return this.#boot(); } // Al poner o quitar algo del I2C hay que arrancarla otra vez
    const left = Math.ceil((goal - this.now()) * this.mhz);
    if (left > 0) {
      this.#guard();
      if (core.sleeping()) this.#nap(left);
      else core.step(Math.max(1, Math.min(this.watching !== null ? NEAR : FINE, Math.min(left, Math.max(0, this.next - this.count)) >> 1))); // Una instrucción son unos dos ciclos y medio
      this.count = Number(emu.instruction_count()) - this.start;
      if (core.fault_pc() !== 0xffffffff) throw new Error(`El programa se ha roto en 0x${core.fault_pc().toString(16)}: el emulador no entiende la instrucción 0x${core.fault_op1().toString(16)}.`);
      if (core.debug_halted()) { core.debug_take_trips(); core.debug_run(); }
      const look = this.count >= this.next, found = [];
      this.moved = false;
      if (look) this.#tick();
      if (this.#stirred() || look) this.#ports(found);
      if (look) { this.#clocks(); this.#flash(); this.#says(); }
      this.#edges(found);
      if (this.i2c.size) this.#talks();
      if (emu.is_watchdog_reset_requested()) { emu.tick_peripherals(); this.#says(); this.before = this.now(); this.#boot(); }
    }
    while (this.timers.length && this.timers[0].at <= this.now()) {
      const { at: when, done } = this.timers.shift();
      this.moment = when;
      done();
      this.moment = null;
    }
  }

  /** Avisa a los periféricos del tiempo que ha pasado. El emulador tira cada vez lo que le sobra de una cuenta de temporizador y no
      pasa de 100 por aviso: aquí se lleva la cuenta de verdad y se le corrige, sin saltarse ninguna interrupción pedida. */
  #tick() {
    const { emu, count } = this;
    emu.tick_peripherals();
    const beat = Number(emu.systick_next_delta()); // El reloj de millis() y micros() no puede esperar: micros() daría un salto de 1 ms
    this.next = count + (beat > 0 ? Math.min(beat, PULSE) : PULSE);
    for (const t of this.running.values()) {
      const cnt = emu.periph_read(t.base + 0x24, 4) >>> 0, total = Math.floor(t.from + (count - t.at) / t.each), real = total % t.turn;
      const ours = (cnt - t.last + t.turn) % t.turn <= total - t.total + 1, gap = (real - cnt + t.turn) % t.turn, lost = ours && gap < t.turn - 2 ? gap : 0; // Una cuenta por delante no es una vuelta de retraso
      let ahead = Infinity; // Cuentas que faltan para la próxima interrupción pedida
      if (t.asks & 1) ahead = t.turn - cnt;
      for (let c = 0; c < 4; c++) if (t.asks & (2 << c)) ahead = Math.min(ahead, (t.widths[c] - cnt + t.turn) % t.turn || t.turn);
      let now = cnt;
      if (!ours) [t.from, t.at] = [cnt, count]; // La ha cambiado el programa
      else if (lost) emu.periph_write(t.base + 0x24, 4, (now = lost < ahead ? real : (cnt + ahead - 1) % t.turn));
      if (ahead < Infinity) {
        ahead -= (now - cnt + t.turn) % t.turn;
        const part = !ours || now !== real ? 0 : (count - t.at) % t.each;
        this.next = Math.min(this.next, count + Math.max(1, ahead * t.each - part));
      }
      [t.last, t.total] = [now, ours ? total : cnt];
    }
  }

  /** Vigilar los pines para la cuenta en cada escritura, así que no se escapa ni un pulso corto; pero va más lento. Solo tras un cambio. */
  #guard() {
    const want = this.now() - this.hot < HOT;
    if (want && this.watching === null) this.watching = this.core.debug_set_watchpoint(2, PORTS[0], 0xc00);
    else if (!want && this.watching !== null) { this.core.debug_clear_watchpoint(this.watching); this.watching = null; }
  }

  /** Dormida (WFI): se salta hasta el siguiente aviso del reloj, o hasta donde se pide. */
  #nap(left) {
    const { emu } = this, next = Number(emu.systick_next_delta());
    if (!emu.has_pending_interrupt()) emu.tick_n(Math.max(1, Math.min(left, next < 0 ? 960 : next, 960)));
    if (emu.has_pending_interrupt()) this.core.wake();
  }

  #flash() {
    const { emu } = this, gone = emu.flash_take_erase();
    if (gone.length >= 2) { this.core.flash_fill_erase(gone[0] >>> 0, gone[1] >>> 0); emu.flash_erase_applied(); }
  }

  #stirred() { return PORTS.some((base, k) => this.emu.periph_read(base + 0x14, 4) !== this.gpio[k].odr || this.emu.periph_read(base, 4) !== this.gpio[k].moder); }

  #ports(found = []) {
    const old = this.gpio;
    this.gpio = PORTS.map((base) => { const read = (o) => this.emu.periph_read(base + o, 4); return { moder: read(0), type: read(4), pull: read(0x0c), odr: read(0x14), af: [read(0x20), read(0x24)] }; });
    if (!old) return;
    this.gpio.forEach((g, k) => {
      const was = old[k];
      if (g.moder === was.moder && g.odr === was.odr && g.type === was.type && g.pull === was.pull && g.af[0] === was.af[0] && g.af[1] === was.af[1]) return;
      this.moved = true;
      this.hot = this.now();
      for (let n = 0; n < 16; n++) if (((g.moder >>> (2 * n)) & 3) === 1) found.push([`P${"ABC"[k]}${n}`, (g.odr >>> n) & 1, this.count]);
    });
  }

  /** Los temporizadores en marcha y los pines que mueven solos (PWM). */
  #clocks() {
    const { emu } = this, on = {};
    this.clocks = [];
    for (const [n, base] of Object.entries(TIMERS)) if (emu.periph_read(base, 4) & 1) on[n] = base;
    for (const n of this.running.keys()) if (!on[n]) this.running.delete(n);
    for (const [n, base] of Object.entries(on)) {
      const read = (o) => emu.periph_read(base + o, 4) >>> 0, each = read(0x28) + 1, turn = read(0x2c) + 1, was = this.running.get(n);
      const now = { base, each, turn, asks: read(0x0c) & 31, widths: [0x34, 0x38, 0x3c, 0x40].map(read), from: was?.from, at: was?.at, last: was?.last, total: was?.total };
      if (was?.each !== each || was.turn !== turn) { now.from = now.last = now.total = read(0x24); now.at = this.count; this.next = 0; }
      else if (was.asks !== now.asks || now.widths.some((x, i) => x !== was.widths[i])) this.next = 0;
      this.running.set(n, now);
    }
    if (!this.running.size) return;
    for (const [pin, k, bit] of PINS) {
      const g = this.gpio[k];
      if (((g.moder >>> (2 * bit)) & 3) !== 2) continue;
      const [n, c, twin] = ROUTES[(g.af[bit >> 3] >>> (4 * (bit & 7))) & 15]?.[pin] ?? [], base = on[n];
      if (!base) continue;
      const read = (o) => emu.periph_read(base + o, 4), bits = read(0x20) >> (4 * c);
      if (!(bits & (twin ? 4 : 1)) || (n === 1 && !(read(0x44) & 0x8000))) continue;
      const mode = (read(0x18 + 4 * (c >> 1)) >> (8 * (c & 1) + 4)) & 7;
      if (mode < 6) continue;
      const each = read(0x28) + 1, turn = (read(0x2c) >>> 0) + 1;
      this.clocks.push({ key: `${n}.${c}.${pin}`, pin, base, each, turn: turn * each, high: Math.min(turn, read(0x34 + 4 * c) >>> 0) * each, flip: ((mode === 7) !== Boolean(bits & (twin ? 8 : 2))) !== Boolean(twin && bits & 1) });
    }
  }

  #edges(found) {
    this.#pulses(found);
    found.sort((a, b) => a[2] - b[2]);
    for (const [pin, level, count] of found) {
      if (this.levels.get(pin) === level) continue;
      this.levels.set(pin, level);
      const when = this.before + count / this.mhz;
      if (this.face) this.ahead.push({ at: when, pin, mode: this.#open(pin) ? (level ? "input" : "low") : level ? "high" : "low" });
      this.moment = when;
      this.onPin(pin, level, when);
      this.moment = null;
    }
  }

  #pulses(found) {
    const now = new Map();
    for (const { key, pin, base, each, turn, high, flip } of this.clocks) {
      let p = this.pwm.get(key);
      if (!p || p.turn !== turn) { p = { turn, high, at: this.count - this.emu.periph_read(base + 0x24, 4) * each }; found.push([pin, Number((this.count - p.at < high) !== flip), this.count]); }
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

  /** Lo que ha dicho por el puerto serie principal. */
  #says() {
    const { emu } = this, text = emu.get_uart_output();
    if (text) { // El texto llega junto, sin decir por qué puerto: se separa por lo que ha mandado cada uno
      const sent = emu.uart_tx_len(USARTS.PA10), mine = sent - this.sent;
      this.sent = sent;
      if (mine > 0) this.onSerial(text.length > mine ? text.slice(0, mine) : text, this.now());
    }
  }

  #talks() {
    const { emu } = this;
    for (const [bus, base] of Object.entries(BUSES)) if (emu.periph_read(base, 4) & 1) for (const e of emu.i2c_take_events(bus)) { // Siempre: una lectura no espera. Mirar si está ocupado (SR2) borraría su aviso, como en el chip
      if (e & 0x80000000) {
        if (e & 0x40000000) this.talk[bus] = this.i2c.get((e >> 8) & 0x7f) ?? null;
        else { this.talk[bus]?.stop?.(); this.talk[bus] = null; }
      } else if (e & 0x40000000) {
        const device = this.i2c.get(e & 0x7f);
        if (!device) continue;
        this.talk[bus] = device;
        emu.drain_tap_queues(); // Lo que sobró de la lectura anterior
        emu.i2c_push_rx_addr(bus, e & 0x7f, Uint8Array.from({ length: 32 }, () => device.read())); // No se sabe cuántos pedirá: Wire no pide más de 32
      } else this.talk[bus]?.write(e & 255);
    }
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
    const [port, n] = at(pin);
    if (ANALOG.includes(pin)) this.emu.adc_set_channel_value("ADC1", port ? 8 + n : n, Math.round((Math.min(3300, Math.max(0, millivolts)) * 4095) / 3300));
  }

  #open(pin) { const [k, n] = at(pin); return Boolean((this.gpio[k].type >>> n) & 1); }

  /** Cómo tiene el programa un pin: high, low, pullup o input. */
  mode(pin) { return this.face?.get(pin) ?? (NAMES.includes(pin) ? this.#mode(pin) : "input"); }

  #mode(pin) {
    const [k, n] = at(pin), g = this.gpio[k], kind = (g.moder >>> (2 * n)) & 3, up = ((g.pull >>> (2 * n)) & 3) === 1;
    if (kind === 0 || kind === 3) return kind === 0 && up ? "pullup" : "input";
    const level = kind === 2 ? this.levels.get(pin) ?? 1 : (g.odr >>> n) & 1; // Un pin que lleva un periférico descansa en alto
    return level ? (this.#open(pin) ? (up ? "pullup" : "input") : "high") : "low";
  }

  pins() { return Object.fromEntries(NAMES.map((pin) => [pin, this.#mode(pin)])); }

  /** Texto que llega por el puerto serie principal (PA10). */
  sendSerial(chars) { for (const byte of Buffer.from(chars, "latin1")) this.emu.uart_rx_byte(USARTS.PA10, byte); }

  /** Un byte que otro aparato manda por el puerto serie. False si nadie escucha ahí o la velocidad no casa. */
  hear(pin, byte, baud) {
    const base = USARTS[pin];
    if (!base || (this.emu.periph_read(base + 0x0c, 4) & 0x2004) !== 0x2004) return false;
    const real = (this.mhz * 1e6) / (pin === "PA3" ? 2 : 1) / this.emu.periph_read(base + 8, 4), fits = Math.abs(real / baud - 1) < 0.045;
    this.emu.uart_rx_byte(base, fits ? byte : (byte * 37 + 11) & 255);
    return fits;
  }

  close() { this.core?.free(); this.core = this.emu = null; }
}
