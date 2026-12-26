// Arduino Uno sobre avr8js: el núcleo y los periféricos son suyos; aquí se les pone reloj, pines, I2C y serie.
import { createRequire } from "node:module";

// Es dependencia de `frontend/`, que ya hay que instalar: así no hace falta otra carpeta de paquetes.
const {
  AVRADC, AVRClock, AVREEPROM, AVRIOPort, PinState, AVRSPI, AVRTimer, AVRTWI, AVRUSART, AVRWatchdog, CPU, EEPROMMemoryBackend,
  adcConfig, avrInstruction, clockConfig, eepromConfig, portBConfig, portCConfig, portDConfig, spiConfig, timer0Config,
  timer1Config, timer2Config, twiConfig, usart0Config, watchdogConfig,
} = createRequire(new URL("../../../../../frontend/package.json", import.meta.url))("avr8js");

const HZ = 16_000_000;
const PER_US = HZ / 1e6;
const FLASH_BYTES = 32 * 1024;
const STATES = { [PinState.Low]: "low", [PinState.High]: "high", [PinState.Input]: "input", [PinState.InputPullUp]: "pullup" };

/** Intel HEX a memoria de programa. Rechaza líneas con la suma mal y direcciones fuera del chip. */
export function parseHex(text) {
  const flash = new Uint8Array(FLASH_BYTES).fill(0xff);
  let base = 0;
  for (const line of text.split(/\r?\n/)) {
    if (!line) continue;
    const bytes = line[0] === ":" ? Uint8Array.from(line.slice(1).match(/../g) ?? [], (h) => parseInt(h, 16)) : [];
    if (bytes.length < 5 || bytes.length !== bytes[0] + 5 || bytes.reduce((a, b) => a + b, 0) & 0xff) throw new Error("El archivo HEX está dañado.");
    const [size, high, low, type] = bytes;
    const data = bytes.subarray(4, 4 + size);
    if (type === 1) return flash;
    if (type === 2) base = ((data[0] << 8) | data[1]) << 4;
    else if (type === 4) base = ((data[0] << 8) | data[1]) << 16;
    else if (type === 0) {
      const at = base + ((high << 8) | low);
      if (at + size > FLASH_BYTES) throw new Error("El programa no cabe en un Arduino Uno.");
      flash.set(data, at);
    }
  }
  throw new Error("El archivo HEX está incompleto.");
}

/** Interfaz común de placa. Los tiempos van en microsegundos desde el arranque y los pines con el nombre impreso. */
export class AvrBoard {
  /** @param {{onPin, onSerial, i2c: Map<number, {write(byte): boolean, read(): number, stop?(): void}>}} hooks */
  constructor({ onPin = () => {}, onSerial = () => {}, i2c = new Map() } = {}) {
    Object.assign(this, { onPin, onSerial, i2c });
    this.inputs = new Map();
    this.volts = new Map();
    this.eeprom = new EEPROMMemoryBackend(1024);
  }

  load(hex) {
    this.flash = parseHex(hex.toString("latin1"));
    this.reset();
  }

  reset() {
    const cpu = (this.cpu = new CPU(new Uint16Array(this.flash.buffer.slice(0))));
    this.ports = { B: new AVRIOPort(cpu, portBConfig), C: new AVRIOPort(cpu, portCConfig), D: new AVRIOPort(cpu, portDConfig) };
    for (const config of [timer0Config, timer1Config, timer2Config]) new AVRTimer(cpu, config);
    const clock = new AVRClock(cpu, HZ, clockConfig);
    new AVRWatchdog(cpu, watchdogConfig, clock);
    new AVREEPROM(cpu, this.eeprom, eepromConfig);
    new AVRSPI(cpu, spiConfig, HZ);
    this.adc = new AVRADC(cpu, adcConfig);
    this.usart = new AVRUSART(cpu, usart0Config, HZ);
    this.usart.onByteTransmit = (byte) => this.onSerial(String.fromCharCode(byte), this.now());
    this.usart.onRxComplete = () => this.#feed();
    this.typed = [];
    this.twi = new AVRTWI(cpu, twiConfig, HZ);
    this.twi.eventHandler = this.#bus();
    for (const [letter, port] of Object.entries(this.ports)) {
      port.addListener((value, before) => {
        for (let changed = value ^ before, bit = 0; changed; changed >>= 1, bit++)
          if (changed & 1) this.onPin(pinName(letter, bit), (value >> bit) & 1, this.now());
      });
    }
    for (const [pin, level] of this.inputs) this.setPin(pin, level);
    for (const [pin, mv] of this.volts) this.setAnalog(pin, mv);
  }

  now() {
    return this.cpu.cycles / PER_US;
  }

  /** Corre hasta ese instante. Puede pasarse lo que dure la última instrucción, y el siguiente tramo lo descuenta. */
  runUntil(us) {
    const { cpu } = this;
    this.#feed(); // Lo escrito antes de que el programa abriera el puerto espera aquí.
    const end = us * PER_US;
    while (cpu.cycles < end) {
      avrInstruction(cpu);
      cpu.tick();
    }
  }

  setPin(pin, level) {
    this.inputs.set(pin, level);
    const [port, bit] = this.#at(pin);
    port.setPin(bit, Boolean(level));
  }

  setAnalog(pin, millivolts) {
    this.volts.set(pin, millivolts);
    this.adc.channelValues[Number(pin.slice(1))] = millivolts / 1000;
  }

  /** Hace algo dentro de unos microsegundos, con la precisión de una instrucción. */
  after(us, done) {
    this.cpu.addClockEvent(done, Math.max(1, Math.round(us * PER_US)));
  }

  /** Cómo tiene el programa un pin: high, low, pullup o input. */
  mode(pin) {
    const [port, bit] = this.#at(pin);
    return STATES[port.pinState(bit)];
  }

  /** Un byte que otro aparato manda por el puerto serie. False si nadie escucha ahí o la velocidad no casa. */
  hear(pin, byte, baud) {
    if (pin !== "D0" || !this.usart.rxEnable) return false;
    const fits = Math.abs(this.usart.baudRate / baud - 1) < 0.045; // Un ATmega a 230400 va un 3,5 % lento y aun así entiende
    this.usart.writeByte(fits ? byte : (byte * 37 + 11) & 255, true);
    return fits;
  }

  /** Texto que llega por serie, al ritmo de la velocidad que haya puesto el programa. */
  sendSerial(text) {
    this.typed.push(...Buffer.from(text, "latin1"));
    this.#feed();
  }

  #feed() {
    while (this.typed.length && this.usart.writeByte(this.typed[0])) this.typed.shift();
  }

  /** Cómo está cada pin: high, low, pullup o input. */
  pins() {
    const out = {};
    for (const [letter, count] of [["D", 8], ["B", 6], ["C", 6]])
      for (let bit = 0; bit < count; bit++) out[pinName(letter, bit)] = STATES[this.ports[letter].pinState(bit)];
    return out;
  }

  close() {}

  #at(pin) {
    const n = Number(pin.slice(1));
    if (pin[0] === "A") return [this.ports.C, n];
    return n < 8 ? [this.ports.D, n] : [this.ports.B, n - 8];
  }

  /** avr8js contesta al bus en el acto. Aquí cada byte tarda lo que dura en el cable: 9 pulsos de reloj. */
  #bus() {
    const { cpu, twi } = this;
    const after = (bits, done) => cpu.addClockEvent(done, Math.round((bits * HZ) / twi.sclFrequency));
    let device = null;
    const release = () => {
      device?.stop?.();
      device = null;
    };
    return {
      start: () => (release(), after(1, () => twi.completeStart())),
      stop: () => (release(), after(1, () => twi.completeStop())),
      connectToSlave: (address) => {
        device = this.i2c.get(address) ?? null;
        const found = device !== null;
        after(9, () => twi.completeConnect(found));
      },
      writeByte: (byte) => {
        const ack = device?.write(byte) ?? false;
        after(9, () => twi.completeWrite(ack));
      },
      readByte: () => {
        const byte = device?.read() ?? 0xff;
        after(9, () => twi.completeRead(byte));
      },
    };
  }
}

const pinName = (letter, bit) => (letter === "C" ? `A${bit}` : `D${letter === "D" ? bit : bit + 8}`);
