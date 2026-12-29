// Raspberry Pi Pico (RP2040) sobre rp2040js, el emulador de Wokwi. Ejecuta un solo núcleo: un programa con `setup1()` no corre entero.
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { PioClock } from "./pico_pio.mjs";

const PER_US = 16; // El circuito cuenta en dieciseisavos de µs
const FLASH = 0x10000000;
const WATCHDOG = 0x40058;
const NAMES = Array.from({ length: 29 }, (_, i) => `GP${i}`);
const ANALOG = { GP26: 0, GP27: 1, GP28: 2 };
const RX = { GP1: 0, GP13: 0, GP17: 0, GP5: 1, GP9: 1, GP21: 1 };
const [LOW, HIGH, , PULL_UP, PULL_DOWN] = [0, 1, 2, 3, 4];
const MODES = ["low", "high", "input", "pullup", "input", "input"];
const FUNCTION_UART = 2;
const TX_EMPTY = 1 << 4;

const at = (pin) => (/^GP([0-9]|1[0-9]|2[0-8])$/.test(pin) ? Number(pin.slice(2)) : -1);

export const isPico = (board = "") => board.startsWith("rp2040:");

/** El emulador y la memoria de arranque del chip, que Raspberry Pi publica con licencia BSD. */
export async function loadPicoEmu(folder) {
  const lib = await import(pathToFileURL(path.join(folder, "esm/index.js")));
  const words = fs.readFileSync(path.join(folder, "bootrom.ts"), "utf8").match(/0x[0-9a-f]+(?=[,\s])/gi);
  return { ...lib, rom: Uint32Array.from(words, Number) };
}

/** Misma interfaz que AvrBoard. Los pines se llaman GP0 a GP28; el LED de la placa es GP25. */
export class PicoBoard {
  constructor(lib, { onPin = () => {}, onSerial = () => {}, onUart = () => {}, onPort = () => {}, i2c = new Map() } = {}) {
    Object.assign(this, { lib, onPin, onSerial, onUart, onPort, i2c, analog: null, halt: false, full: 3.3 });
    this.inputs = new Map();
    this.volts = new Map();
  }

  load(image) { this.image = Uint8Array.from(image); this.reset(); }

  reset() { this.before = 0; this.#boot(); }

  #boot() {
    const { RP2040, USBCDC } = this.lib;
    const chip = (this.chip = new RP2040());
    chip.logger = { debug() {}, info() {}, warn() {}, error() {} };
    chip.loadBootrom(this.lib.rom);
    if (this.image.length > chip.flash.length) throw new Error("El programa no cabe en una Raspberry Pi Pico.");
    chip.flash.set(this.image);
    chip.core.PC = FLASH;
    this.clock = chip.clock;
    const pio = (this.pio = new PioClock(chip));
    chip.addClockListener(() => { pio.sync(); pio.look(); });
    this.again = false;
    const dog = chip.peripherals[WATCHDOG];
    if (dog) dog.onWatchdogTrigger = () => { this.again = true; dog.timer.enable = false; }; // Sin pararlo, vuelve a saltar en el mismo instante para siempre
    this.serial = new USBCDC(chip.usbCtrl);
    this.serial.onSerialData = (bytes) => this.onSerial(Buffer.from(bytes).toString("latin1"), this.now());
    this.typed = [];
    chip.uart.forEach((uart, i) => { uart.onByte = (byte) => this.onUart(i + 1, String.fromCharCode(byte), this.now()); });
    chip.adc.onADCRead = (channel) => {
      const volts = this.analog?.(`GP${26 + channel}`);
      if (volts !== undefined) chip.adc.channelValues[channel] = counts(volts * 1000);
      chip.adc.currentChannel = channel;
      chip.adc.sampleAlarm.schedule(chip.adc.sampleTime * 1000);
    };
    chip.i2c.forEach((bus) => this.#bus(bus));
    this.probes = new Map();
    chip.gpio.forEach((pin, i) => {
      if (i >= NAMES.length) return;
      pin.padValue = 0x56; // Como sale el chip de fábrica: con la lectura encendida. El emulador la deja apagada
      this.#follow(i);
      pin.addListener((state, old) => {
        this.#follow(i);
        this.#probe(i);
        const level = this.#level(state), was = this.#level(old);
        if (level !== was) this.onPin(NAMES[i], level, this.now());
        this.onPort();
      });
    });
    for (const [pin, mv] of this.volts) this.setAnalog(pin, mv);
  }

  now() { return this.before + this.clock.nanos / 1000; }
  get cpu() { return { cycles: Math.round(this.now() * PER_US) }; }

  runUntil(us) { this.halt = false; this.#run(us, false); }

  /** Corre hasta ese ciclo o hasta que alguien pida parar (`halt`). Devuelve el ciclo en que se quedó. */
  step(end) { this.halt = false; this.#run(end / PER_US, true); return this.cpu.cycles; }

  #run(us, stops) {
    this.#feed();
    for (;;) {
      const { chip, clock, pio } = this, { core } = chip, end = (us - this.before) * 1000;
      while (clock.nanos < end && !this.again && !(stops && this.halt)) {
        if (core.waiting) clock.tick(Math.max(0, Math.min(end, pio.next, clock.nextAlarm?.nanos ?? end) - clock.nanos));
        else clock.tick((core.executeInstruction() * 1e9) / chip.clkSys);
        if (clock.nanos >= pio.next) { pio.sync(); pio.look(); }
      }
      if (!this.again) return;
      this.before = this.now();
      this.#boot();
    }
  }

  /** Lo que se ve en el pin: una salida se lee a sí misma, y una entrada sin nadie detrás sigue a su resistencia. */
  #follow(i) {
    const pin = this.chip.gpio[i], state = pin.value, given = this.inputs.get(NAMES[i]);
    const level = this.probes?.get(i)?.pull ? 0 : state === LOW ? 0 : state === HIGH ? 1 : given ?? (state === PULL_UP ? 1 : 0);
    if (Boolean(level) === pin.rawInputValue) return;
    this.pio.sync();
    pin.setInputValue(Boolean(level));
    this.pio.look();
  }

  #level(state) { return state === HIGH || state === PULL_UP ? 1 : 0; }

  /** Para saber si hay alguien en una dirección, `Wire` no usa el periférico: mueve los dos pines a mano. Aquí se le contesta. */
  #probe(i) {
    const sda = i & ~1, scl = sda + 1;
    if (scl >= NAMES.length || !this.i2c.size) return;
    const { gpio } = this.chip, a = gpio[sda].value, c = gpio[scl].value;
    let p = this.probes.get(sda);
    if (a === HIGH || c === HIGH || a === PULL_DOWN || c === PULL_DOWN) { this.probes.delete(sda); return; }
    const data = a === LOW ? 0 : 1, beat = c === LOW ? 0 : 1;
    if (!p) this.probes.set(sda, (p = { data: 1, beat: 1, bits: -1, byte: 0, pull: false }));
    if (beat && p.beat && data !== p.data) { p.bits = data ? -1 : 0; p.byte = 0; }
    else if (beat && !p.beat && p.bits >= 0 && p.bits < 8) { p.byte = (p.byte << 1) | data; p.bits++; }
    else if (!beat && p.beat && p.bits === 8) {
      if (p.pull) { p.pull = false; p.bits = -1; }
      else if (this.i2c.has(p.byte >> 1)) p.pull = true;
      else p.bits = -1;
      this.#follow(sda);
    }
    p.data = data;
    p.beat = beat;
  }

  /** Cada byte tarda lo que dura en el cable: 9 pulsos de reloj. */
  #bus(bus) {
    const after = (bits, done) => this.after((bits * (bus.sclLowPeriod + bus.sclHighPeriod) * 1e6) / this.chip.clkSys, done);
    let device = null;
    const empty = (done, ack) => { done(); if (!ack) bus.setInterrupts(TX_EMPTY); }; // Si nadie contesta, el chip vacía su cola y lo dice; el emulador se lo calla
    const release = () => { device?.stop?.(); device = null; };
    bus.onStart = () => { release(); after(1, () => bus.completeStart()); };
    bus.onConnect = (address) => { device = this.i2c.get(address) ?? null; const found = device !== null; after(9, () => empty(() => bus.completeConnect(found), found)); };
    bus.onWriteByte = (byte) => { const ack = device?.write(byte) ?? false; after(9, () => empty(() => bus.completeWrite(ack), ack)); };
    bus.onReadByte = () => { const byte = device?.read() ?? 0xff; after(9, () => bus.completeRead(byte)); };
    bus.onStop = () => { release(); after(1, () => bus.completeStop()); };
  }

  after(us, done) { this.clock.createAlarm(done).schedule(Math.max(0, us * 1000)); }

  setPin(pin, level) {
    this.inputs.set(pin, level ? 1 : 0);
    if (at(pin) >= 0) this.#follow(at(pin));
  }

  /** Nadie mueve ya ese pin desde fuera. */
  free(pin) {
    this.inputs.delete(pin);
    if (at(pin) >= 0) this.#follow(at(pin));
  }

  setAnalog(pin, millivolts) {
    this.volts.set(pin, millivolts);
    if (pin in ANALOG) this.chip.adc.channelValues[ANALOG[pin]] = counts(millivolts);
  }

  /** Cómo tiene el programa un pin: high, low, pullup o input. */
  mode(pin) { return at(pin) < 0 ? "input" : MODES[this.chip.gpio[at(pin)].value]; }

  pins() { return Object.fromEntries(NAMES.map((pin) => [pin, this.mode(pin)])); }

  /** Texto que llega por el USB. */
  sendSerial(text) { this.typed.push(...Buffer.from(text, "latin1")); this.#feed(); }

  #feed() { while (this.typed.length && !this.serial.txFIFO.full) this.serial.sendSerialByte(this.typed.shift()); }

  /** Un byte que otro aparato manda por el puerto serie. False si nadie escucha ahí o la velocidad no casa. */
  hear(pin, byte, baud) {
    const uart = this.chip.uart[RX[pin]];
    if (!uart?.rxEnabled || this.chip.gpio[at(pin)].functionSelect !== FUNCTION_UART) return false;
    const fits = Math.abs(uart.baudRate / baud - 1) < 0.045;
    uart.feedByte(fits ? byte : (byte * 37 + 11) & 255);
    return fits;
  }

  close() { this.chip = null; }
}

const counts = (millivolts) => Math.round((Math.min(3300, Math.max(0, millivolts)) * 4095) / 3300);
