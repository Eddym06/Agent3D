// ATmega2560 de la Arduino Mega 2560 sobre avr8js 0.21.1, y base del ATmega32U4 de `leonardo.mjs`. El núcleo ya trae los puertos A..L, el contador de
// 22 bits y ELPM; aquí se le dan sus direcciones de la Mega, sus seis temporizadores, sus cuatro USART, el ADC de
// 16 canales, TWI y SPI, y no se toca nada dentro de node_modules.
import fs from "node:fs";
import { createRequire } from "node:module";

const {
  CPU, avrInstruction, AVREEPROM, AVRIOPort, AVRTimer, AVRADC, AVRUSART, AVRTWI, AVRSPI,
  ADCMuxInputType, ADCReference, eepromConfig, spiConfig, twiConfig,
} = createRequire(new URL("../../../../../frontend/package.json", import.meta.url))("avr8js");

/** Tabla de pines comprobada con `variants/mega/pins_arduino.h` del núcleo arduino:avr 1.8.x. */
export const MEGA_PINS = JSON.parse(fs.readFileSync(new URL("./mega_pins.json", import.meta.url), "utf8"));
export const HZ = 16_000_000;
export const PER_US = HZ / 1e6;
export const FLASH_BYTES = 256 * 1024;
const DATA_BYTES = 0x2200; // 512 de registros y E/S + 8 KiB de SRAM (la Mega direcciona hasta 0x21FF)
const STATES = ["low", "high", "input", "pullup"];
const RX_PINS = { D0: 0, D19: 1, D17: 2, D15: 3 };

export const noInts = () => new Array(8).fill(null);
export const extInt = (index, eicr, iscOffset, interrupt) => ({ EICR: eicr, EIMSK: 0x3d, EIFR: 0x3c, index, iscOffset, interrupt });
export const pcint = (pcie, pcmsk, wordAddress) => ({ PCIE: pcie, PCICR: 0x68, PCIFR: 0x3b, PCMSK: pcmsk, pinChangeInterrupt: wordAddress, mask: 0xff, offset: 0 });

const portDInts = noInts();
Object.assign(portDInts, [extInt(0, 0x69, 0, 2), extInt(1, 0x69, 2, 4), extInt(2, 0x69, 4, 6), extInt(3, 0x69, 6, 8)]);
const portEInts = noInts();
portEInts[4] = extInt(4, 0x6a, 0, 10); portEInts[5] = extInt(5, 0x6a, 2, 12);
portEInts[6] = extInt(6, 0x6a, 4, 14); portEInts[7] = extInt(7, 0x6a, 6, 16);

// Direcciones de datos: PIN, DDR y PORT. Los puertos H..L viven en la E/S extendida (0x100..0x10B).
const PORT_CONFIGS = {
  A: { PIN: 0x20, DDR: 0x21, PORT: 0x22, externalInterrupts: noInts() },
  B: { PIN: 0x23, DDR: 0x24, PORT: 0x25, externalInterrupts: noInts(), pinChange: pcint(0, 0x6b, 18) },
  C: { PIN: 0x26, DDR: 0x27, PORT: 0x28, externalInterrupts: noInts() },
  D: { PIN: 0x29, DDR: 0x2a, PORT: 0x2b, externalInterrupts: portDInts },
  E: { PIN: 0x2c, DDR: 0x2d, PORT: 0x2e, externalInterrupts: portEInts },
  F: { PIN: 0x2f, DDR: 0x30, PORT: 0x31, externalInterrupts: noInts() },
  G: { PIN: 0x32, DDR: 0x33, PORT: 0x34, externalInterrupts: noInts() },
  H: { PIN: 0x100, DDR: 0x101, PORT: 0x102, externalInterrupts: noInts() },
  J: { PIN: 0x103, DDR: 0x104, PORT: 0x105, externalInterrupts: noInts(), pinChange: pcint(1, 0x6c, 20) },
  K: { PIN: 0x106, DDR: 0x107, PORT: 0x108, externalInterrupts: noInts(), pinChange: pcint(2, 0x6d, 22) },
  L: { PIN: 0x109, DDR: 0x10a, PORT: 0x10b, externalInterrupts: noInts() },
};

export const DIV_8 = { 0: 0, 1: 1, 2: 8, 3: 64, 4: 256, 5: 1024, 6: 0, 7: 0 };
const DIV_2 = { 0: 0, 1: 1, 2: 8, 3: 32, 4: 64, 5: 128, 6: 256, 7: 1024 };
export const timerBase = { TOV: 1, OCFA: 2, OCFB: 4, OCFC: 0, TOIE: 1, OCIEA: 2, OCIEB: 4, OCIEC: 0 };

// Los números de interrupción de avr8js son la dirección en palabras de la tabla de vectores (vector × 2).
const TIMER_CONFIGS = [
  { bits: 8, dividers: DIV_8, captureInterrupt: 0, compAInterrupt: 42, compBInterrupt: 44, compCInterrupt: 0, ovfInterrupt: 46,
    TIFR: 0x35, OCRA: 0x47, OCRB: 0x48, OCRC: 0, ICR: 0, TCNT: 0x46, TCCRA: 0x44, TCCRB: 0x45, TCCRC: 0, TIMSK: 0x6e,
    compPortA: 0x25, compPinA: 7, compPortB: 0x34, compPinB: 5, compPortC: 0, compPinC: 0, externalClockPort: 0, externalClockPin: 0, ...timerBase },
  { bits: 16, dividers: DIV_8, captureInterrupt: 32, compAInterrupt: 34, compBInterrupt: 36, compCInterrupt: 38, ovfInterrupt: 40,
    TIFR: 0x36, OCRA: 0x88, OCRB: 0x8a, OCRC: 0x8c, ICR: 0x86, TCNT: 0x84, TCCRA: 0x80, TCCRB: 0x81, TCCRC: 0x82, TIMSK: 0x6f,
    compPortA: 0x25, compPinA: 5, compPortB: 0x25, compPinB: 6, compPortC: 0, compPinC: 0, externalClockPort: 0, externalClockPin: 0,
    ...timerBase, OCFC: 8, OCIEC: 8 },
  { bits: 8, dividers: DIV_2, captureInterrupt: 0, compAInterrupt: 26, compBInterrupt: 28, compCInterrupt: 0, ovfInterrupt: 30,
    TIFR: 0x37, OCRA: 0xb3, OCRB: 0xb4, OCRC: 0, ICR: 0, TCNT: 0xb2, TCCRA: 0xb0, TCCRB: 0xb1, TCCRC: 0, TIMSK: 0x70,
    compPortA: 0x25, compPinA: 4, compPortB: 0x102, compPinB: 6, compPortC: 0, compPinC: 0, externalClockPort: 0, externalClockPin: 0, ...timerBase },
  { bits: 16, dividers: DIV_8, captureInterrupt: 62, compAInterrupt: 64, compBInterrupt: 66, compCInterrupt: 68, ovfInterrupt: 70,
    TIFR: 0x38, OCRA: 0x98, OCRB: 0x9a, OCRC: 0x9c, ICR: 0x96, TCNT: 0x94, TCCRA: 0x90, TCCRB: 0x91, TCCRC: 0x92, TIMSK: 0x71,
    compPortA: 0x2e, compPinA: 3, compPortB: 0x2e, compPinB: 4, compPortC: 0x2e, compPinC: 5, externalClockPort: 0, externalClockPin: 0,
    ...timerBase, OCFC: 8, OCIEC: 8 },
  { bits: 16, dividers: DIV_8, captureInterrupt: 82, compAInterrupt: 84, compBInterrupt: 86, compCInterrupt: 88, ovfInterrupt: 90,
    TIFR: 0x39, OCRA: 0xa8, OCRB: 0xaa, OCRC: 0xac, ICR: 0xa6, TCNT: 0xa4, TCCRA: 0xa0, TCCRB: 0xa1, TCCRC: 0xa2, TIMSK: 0x72,
    compPortA: 0x102, compPinA: 3, compPortB: 0x102, compPinB: 4, compPortC: 0x102, compPinC: 5, externalClockPort: 0, externalClockPin: 0,
    ...timerBase, OCFC: 8, OCIEC: 8 },
  { bits: 16, dividers: DIV_8, captureInterrupt: 92, compAInterrupt: 94, compBInterrupt: 96, compCInterrupt: 98, ovfInterrupt: 100,
    TIFR: 0x3a, OCRA: 0x128, OCRB: 0x12a, OCRC: 0x12c, ICR: 0x126, TCNT: 0x124, TCCRA: 0x120, TCCRB: 0x121, TCCRC: 0x122, TIMSK: 0x73,
    compPortA: 0x10b, compPinA: 3, compPortB: 0x10b, compPinB: 4, compPortC: 0x10b, compPinC: 5, externalClockPort: 0, externalClockPin: 0,
    ...timerBase, OCFC: 8, OCIEC: 8 },
];

const USART_CONFIGS = [
  { rxCompleteInterrupt: 50, dataRegisterEmptyInterrupt: 52, txCompleteInterrupt: 54, UCSRA: 0xc0, UCSRB: 0xc1, UCSRC: 0xc2, UBRRL: 0xc4, UBRRH: 0xc5, UDR: 0xc6 },
  { rxCompleteInterrupt: 72, dataRegisterEmptyInterrupt: 74, txCompleteInterrupt: 76, UCSRA: 0xc8, UCSRB: 0xc9, UCSRC: 0xca, UBRRL: 0xcc, UBRRH: 0xcd, UDR: 0xce },
  { rxCompleteInterrupt: 102, dataRegisterEmptyInterrupt: 104, txCompleteInterrupt: 106, UCSRA: 0xd0, UCSRB: 0xd1, UCSRC: 0xd2, UBRRL: 0xd4, UBRRH: 0xd5, UDR: 0xd6 },
  { rxCompleteInterrupt: 108, dataRegisterEmptyInterrupt: 110, txCompleteInterrupt: 112, UCSRA: 0x130, UCSRB: 0x131, UCSRC: 0x132, UBRRL: 0x134, UBRRH: 0x135, UDR: 0x136 },
];

const adcChannels = {};
for (let i = 0; i < 8; i++) adcChannels[i] = { type: ADCMuxInputType.SingleEnded, channel: i };
for (let i = 0; i < 8; i++) adcChannels[0x20 + i] = { type: ADCMuxInputType.SingleEnded, channel: 8 + i };

const MEGA = {
  pins: MEGA_PINS, data: DATA_BYTES, ports: PORT_CONFIGS, timers: TIMER_CONFIGS, usarts: USART_CONFIGS, rx: RX_PINS, usb: 0, twi: 78, spi: 48,
  adc: { interrupt: 58, count: 16, channels: adcChannels, references: [ADCReference.AREF, ADCReference.AVCC, ADCReference.Internal1V1, ADCReference.Internal2V56] },
  analog: Object.fromEntries(Array.from({ length: 16 }, (_, i) => [`A${i}`, i])),
};

export class MegaChip {
  constructor({ onPin = () => {}, onSerial = () => {}, onUart = () => {}, onPort = () => {}, onSpi = () => 0, i2c = new Map(), eeprom } = {}, chip = MEGA) {
    Object.assign(this, { onPin, onSerial, onUart, onPort, onSpi, i2c, eeprom, chip, typed: [] });
    this.analogPins = Object.fromEntries(Object.entries(chip.analog).map(([pin, channel]) => [channel, pin]));
    this.pinInfo = {};
    this.portPins = {};
    for (const letter of Object.keys(chip.ports)) this.portPins[letter] = new Array(8).fill(null);
    for (const [name, info] of Object.entries(chip.pins)) {
      this.pinInfo[name] = info;
      this.portPins[info.port][info.bit] = name;
    }
  }

  /** Arranca desde cero con el programa en flash. */
  load(flashBytes) {
    const bytes = flashBytes.buffer.slice(flashBytes.byteOffset, flashBytes.byteOffset + flashBytes.byteLength);
    const cpu = (this.cpu = new CPU(new Uint16Array(bytes), this.chip.data - 0x100));
    this.ports = {};
    for (const [letter, config] of Object.entries(this.chip.ports)) {
      const port = new AVRIOPort(cpu, config);
      this.ports[letter] = port;
      port.addListener((value, before) => {
        for (let changed = value ^ before, bit = 0; changed; changed >>= 1, bit++)
          if (changed & 1) {
            const name = this.portPins[letter][bit];
            if (name) this.onPin(name, (value >> bit) & 1, this.now());
          }
        this.onPort();
      });
    }
    this.timers = this.chip.timers.map((config) => this.#addTimer(cpu, config));
    this.usarts = this.chip.usarts.map((config) => new AVRUSART(cpu, config, HZ));
    for (const [port, usart] of this.usarts.entries()) {
      // En la Mega el 0 llega al USB; los demás salen por sus pines
      usart.onByteTransmit = (byte) => (port !== this.chip.usb ? this.onUart(this.chip.usb === 0 ? port : port + 1, String.fromCharCode(byte), this.now()) : this.onSerial(String.fromCharCode(byte), this.now()));
      usart.onRxComplete = () => this.#feed();
    }
    this.adc = new AVRADC(cpu, {
      ADMUX: 0x7c, ADCSRA: 0x7a, ADCSRB: 0x7b, ADCL: 0x78, ADCH: 0x79, DIDR0: 0x7e, adcInterrupt: this.chip.adc.interrupt,
      numChannels: this.chip.adc.count, muxInputMask: 0x27, muxChannels: this.chip.adc.channels, adcReferences: this.chip.adc.references,
    });
    this.twi = new AVRTWI(cpu, { ...twiConfig, twiInterrupt: this.chip.twi }, HZ);
    this.twi.eventHandler = this.#bus();
    const spi = (this.spi = new AVRSPI(cpu, { ...spiConfig, spiInterrupt: this.chip.spi }, HZ));
    spi.onByte = (value) => { const back = this.onSpi(value); cpu.addClockEvent(() => spi.completeTransfer(back), spi.transferCycles); };
    if (this.eeprom) new AVREEPROM(cpu, this.eeprom, { ...eepromConfig, eepromReadyInterrupt: 60 });
    this.typed = [];
  }

  #addTimer(cpu, config) {
    const timer = new AVRTimer(cpu, config);
    if (config.OCFC) {
      const tifr = cpu.writeHooks[config.TIFR];
      cpu.writeHooks[config.TIFR] = (value, old, addr, mask) => {
        const answer = tifr?.(value, old, addr, mask);
        cpu.clearInterruptByFlag(timer.OCFC, value);
        return answer ?? true;
      };
      const timsk = cpu.writeHooks[config.TIMSK];
      cpu.writeHooks[config.TIMSK] = (value, old, addr, mask) => {
        const answer = timsk?.(value, old, addr, mask);
        cpu.updateInterruptEnable(timer.OCFC, value);
        return answer;
      };
    }
    return timer;
  }

  now() { return this.cpu.cycles / PER_US; }
  close() {}

  after(us, done) {
    this.cpu.addClockEvent(done, Math.max(1, Math.round(us * PER_US)));
  }

  runUntil(us) {
    this.#feed();
    const end = us * PER_US;
    const { cpu } = this;
    while (cpu.cycles < end) {
      avrInstruction(cpu);
      cpu.tick();
    }
  }

  setPin(pin, level) {
    const info = this.pinInfo[pin];
    if (info) this.ports[info.port].setPin(info.bit, Boolean(level));
  }

  setAnalog(pin, millivolts) {
    const channel = this.chip.analog[pin];
    if (channel !== undefined) this.adc.channelValues[channel] = Math.max(0, millivolts) / 1000;
  }

  mode(pin) {
    const info = this.pinInfo[pin];
    return info ? STATES[this.ports[info.port].pinState(info.bit)] : undefined;
  }

  pins() {
    const out = {};
    for (const [name, info] of Object.entries(this.pinInfo)) out[name] = STATES[this.ports[info.port].pinState(info.bit)];
    return out;
  }

  hear(pin, byte, baud) {
    if (!(pin in this.chip.rx)) return false;
    const usart = this.usarts[this.chip.rx[pin]];
    if (!usart.rxEnable) return false;
    const fits = Math.abs(usart.baudRate / baud - 1) < 0.045;
    usart.writeByte(fits ? byte & 0xff : (byte * 37 + 11) & 0xff, true);
    return fits;
  }

  sendSerial(text) {
    this.typed.push(...Buffer.from(text, "latin1"));
    this.#feed();
  }

  #feed() {
    const usart = this.usarts[0];
    while (usart && this.typed.length && usart.writeByte(this.typed[0])) this.typed.shift();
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
