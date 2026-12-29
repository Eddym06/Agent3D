// Arduino Uno, Nano, Mega y Leonardo sobre avr8js: el núcleo y los periféricos del 328P son suyos; la Mega y la Leonardo tienen los suyos en mega.mjs y leonardo.mjs.
import { createRequire } from "node:module";
import { LeonardoChip } from "./leonardo.mjs";
import { MegaChip } from "./mega.mjs";

export { MEGA_PINS } from "./mega.mjs";

// Es dependencia de `frontend/`, que ya hay que instalar: así no hace falta otra carpeta de paquetes.
const {
  AVRADC, AVRClock, AVREEPROM, AVRIOPort, PinState, AVRSPI, AVRTimer, AVRTWI, AVRUSART, AVRWatchdog, CPU, EEPROMMemoryBackend,
  adcConfig, avrInstruction, clockConfig, eepromConfig, portBConfig, portCConfig, portDConfig, spiConfig, timer0Config,
  timer1Config, timer2Config, twiConfig, usart0Config, watchdogConfig,
} = createRequire(new URL("../../../../../frontend/package.json", import.meta.url))("avr8js");

const HZ = 16_000_000;
const PER_US = HZ / 1e6;
const FLASH_BYTES = 32 * 1024;
const MEGA_FLASH_BYTES = 256 * 1024;
const STATES = { [PinState.Low]: "low", [PinState.High]: "high", [PinState.Input]: "input", [PinState.InputPullUp]: "pullup" };

const boardKind = (board = "uno") => {
  const name = String(board).toLowerCase();
  if (name.includes("mega")) return "mega";
  if (name.includes("leonardo")) return "leonardo";
  if (name.includes("nano")) return "nano";
  return "uno";
};

/** Intel HEX a memoria de programa. Rechaza líneas con la suma mal y direcciones fuera del chip. */
export function parseHex(text, bytes = FLASH_BYTES, board = "uno") {
  if (typeof bytes === "string") { board = bytes; bytes = boardKind(board) === "mega" ? MEGA_FLASH_BYTES : FLASH_BYTES; }
  const flash = new Uint8Array(bytes).fill(0xff);
  const kind = boardKind(board);
  const max = kind === "mega" ? "Mega 2560" : kind === "nano" ? "Nano" : kind === "leonardo" ? "Leonardo" : "Uno";
  let base = 0;
  for (const line of text.split(/\r?\n/)) {
    if (!line) continue;
    const dataBytes = line[0] === ":" ? Uint8Array.from(line.slice(1).match(/../g) ?? [], (h) => parseInt(h, 16)) : [];
    if (dataBytes.length < 5 || dataBytes.length !== dataBytes[0] + 5 || dataBytes.reduce((a, b) => a + b, 0) & 0xff) throw new Error("El archivo HEX está dañado.");
    const [size, high, low, type] = dataBytes;
    const data = dataBytes.subarray(4, 4 + size);
    if (type === 1) return flash;
    if (type === 2) base = ((data[0] << 8) | data[1]) << 4;
    else if (type === 4) base = ((data[0] << 8) | data[1]) << 16;
    else if (type === 0) {
      const at = base + ((high << 8) | low);
      if (at + size > bytes) throw new Error(`El programa no cabe en un Arduino ${max}.`);
      flash.set(data, at);
    }
  }
  throw new Error("El archivo HEX está incompleto.");
}

/** Interfaz común de placa. Los tiempos van en microsegundos desde el arranque y los pines con el nombre impreso. */
export class AvrBoard {
  /** @param {{onPin, onSerial, i2c: Map<number, {write(byte): boolean, read(): number, stop?(): void}>, board?: string}} hooks */
  constructor({ onPin = () => {}, onSerial = () => {}, onUart = () => {}, onPort = () => {}, onSpi = () => 0, i2c = new Map(), board = "uno" } = {}) {
    Object.assign(this, { onPin, onSerial, onUart, onPort, onSpi, analog: null, halt: false, i2c, boardKind: boardKind(board), requestedBoard: board });
    this.inputs = new Map();
    this.volts = new Map();
    this.eeprom = new EEPROMMemoryBackend(boardKind(board) === "mega" ? 4096 : 1024);
  }

  load(hex, board = this.requestedBoard) {
    this.boardKind = boardKind(board);
    this.requestedBoard = board;
    if (this.boardKind === "mega" && this.eeprom.memory.length < 4096) this.eeprom = new EEPROMMemoryBackend(4096);
    this.flash = parseHex(hex.toString("latin1"), this.boardKind === "mega" ? MEGA_FLASH_BYTES : FLASH_BYTES, board);
    this.reset();
  }

  reset() {
    const Chip = { mega: MegaChip, leonardo: LeonardoChip }[this.boardKind];
    this.mega = null;
    if (Chip) {
      this.mega = new Chip({
        onPin: (pin, level, at) => this.onPin(pin, level, at),
        onSerial: (chunk, at) => this.onSerial(chunk, at),
        onUart: (port, chunk, at) => this.onUart(port, chunk, at),
        onPort: () => this.onPort(),
        onSpi: (byte) => this.onSpi(byte),
        i2c: this.i2c,
        eeprom: this.eeprom,
      });
      this.mega.load(this.flash);
      this.cpu = this.mega.cpu;
      this.#probe(this.mega.adc);
      for (const [pin, level] of this.inputs) this.mega.setPin(pin, level);
      for (const [pin, mv] of this.volts) this.mega.setAnalog(pin, mv);
      return;
    }
    const cpu = (this.cpu = new CPU(new Uint16Array(this.flash.buffer.slice(0))));
    this.ports = { B: new AVRIOPort(cpu, portBConfig), C: new AVRIOPort(cpu, portCConfig), D: new AVRIOPort(cpu, portDConfig) };
    for (const config of [timer0Config, timer1Config, timer2Config]) new AVRTimer(cpu, config);
    const clock = new AVRClock(cpu, HZ, clockConfig);
    new AVRWatchdog(cpu, watchdogConfig, clock);
    new AVREEPROM(cpu, this.eeprom, eepromConfig);
    const spi = new AVRSPI(cpu, spiConfig, HZ);
    spi.onByte = (value) => { const back = this.onSpi(value); cpu.addClockEvent(() => spi.completeTransfer(back), spi.transferCycles); };
    this.adc = new AVRADC(cpu, adcConfig);
    this.#probe(this.adc);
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
        this.onPort();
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
    if (this.mega) return this.mega.runUntil(us);
    const { cpu } = this;
    this.#feed(); // Lo escrito antes de que el programa abriera el puerto espera aquí.
    const end = us * PER_US;
    while (cpu.cycles < end) {
      avrInstruction(cpu);
      cpu.tick();
    }
  }

  /** Corre hasta ese ciclo o hasta que alguien pida parar (`halt`). Devuelve el ciclo en que se quedó. */
  step(end) {
    const { cpu } = this;
    this.halt = false;
    while (cpu.cycles < end && !this.halt) {
      avrInstruction(cpu);
      cpu.tick();
    }
    return cpu.cycles;
  }

  /** Con un circuito alrededor, cada lectura analógica mira la tensión de ese instante (`analog`, en voltios). */
  #probe(adc) {
    const read = adc.onADCRead;
    adc.onADCRead = (input) => {
      const volts = input.channel === undefined ? undefined : this.analog?.(this.mega ? this.mega.analogPins[input.channel] : `A${input.channel}`);
      if (volts !== undefined) adc.channelValues[input.channel] = Math.max(0, volts);
      read(input);
    };
  }

  setPin(pin, level) {
    this.inputs.set(pin, level);
    if (this.mega) return this.mega.setPin(pin, level);
    const [port, bit] = this.#at(pin);
    port.setPin(bit, Boolean(level));
  }

  setAnalog(pin, millivolts) {
    this.volts.set(pin, millivolts);
    if (this.mega) return this.mega.setAnalog(pin, millivolts);
    this.adc.channelValues[Number(pin.slice(1))] = millivolts / 1000;
  }

  /** Hace algo dentro de unos microsegundos, con la precisión de una instrucción. */
  after(us, done) {
    if (this.mega) return this.mega.after(us, done);
    this.cpu.addClockEvent(done, Math.max(1, Math.round(us * PER_US)));
  }

  /** Cómo tiene el programa un pin: high, low, pullup o input. */
  mode(pin) {
    if (this.mega) return this.mega.mode(pin);
    const [port, bit] = this.#at(pin);
    return STATES[port.pinState(bit)];
  }

  /** Un byte que otro aparato manda por el puerto serie. False si nadie escucha ahí o la velocidad no casa. */
  hear(pin, byte, baud) {
    if (this.mega) return this.mega.hear(pin, byte, baud);
    if (pin !== "D0" || !this.usart.rxEnable) return false;
    const fits = Math.abs(this.usart.baudRate / baud - 1) < 0.045; // Un ATmega a 230400 va un 3,5 % lento y aun así entiende
    this.usart.writeByte(fits ? byte : (byte * 37 + 11) & 255, true);
    return fits;
  }

  /** Texto que llega por serie, al ritmo de la velocidad que haya puesto el programa. */
  sendSerial(text) {
    if (this.mega) return this.mega.sendSerial(text);
    this.typed.push(...Buffer.from(text, "latin1"));
    this.#feed();
  }

  #feed() {
    while (this.typed.length && this.usart.writeByte(this.typed[0])) this.typed.shift();
  }

  /** Cómo está cada pin: high, low, pullup o input. */
  pins() {
    if (this.mega) return this.mega.pins();
    const out = {};
    for (const [letter, count] of [["D", 8], ["B", 6], ["C", 6]])
      for (let bit = 0; bit < count; bit++) out[pinName(letter, bit)] = STATES[this.ports[letter].pinState(bit)];
    return out;
  }

  close() { this.mega?.close(); }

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
