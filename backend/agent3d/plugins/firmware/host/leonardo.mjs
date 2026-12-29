// ATmega32U4 de la Arduino Leonardo sobre avr8js: los puertos, temporizadores 0, 1 y 3, USART1, ADC, TWI y SPI son los suyos con otras
// direcciones. El temporizador 4 (PWM de D6 y D13) y el USB, que es por donde habla `Serial`, están escritos aquí.
import fs from "node:fs";
import { createRequire } from "node:module";
import { DIV_8, HZ, MegaChip, extInt, noInts, pcint, timerBase } from "./mega.mjs";

const { ADCMuxInputType, ADCReference } = createRequire(new URL("../../../../../frontend/package.json", import.meta.url))("avr8js");

/** Tabla de pines comprobada con `variants/leonardo/pins_arduino.h` del núcleo arduino:avr 1.8.x. */
export const LEONARDO_PINS = JSON.parse(fs.readFileSync(new URL("./leonardo_pins.json", import.meta.url), "utf8"));
const MS = HZ / 1000;

const portD = noInts(), portE = noInts();
Object.assign(portD, [extInt(0, 0x69, 0, 2), extInt(1, 0x69, 2, 4), extInt(2, 0x69, 4, 6), extInt(3, 0x69, 6, 8)]);
portE[6] = extInt(6, 0x6a, 4, 14);

const wide = { bits: 16, dividers: DIV_8, externalClockPort: 0, externalClockPin: 0, ...timerBase, OCFC: 8, OCIEC: 8 };
const LEONARDO = {
  pins: LEONARDO_PINS, data: 0xb00, usb: -1, twi: 72, spi: 48, rx: { D0: 0 },
  ports: {
    B: { PIN: 0x23, DDR: 0x24, PORT: 0x25, externalInterrupts: noInts(), pinChange: pcint(0, 0x6b, 18) },
    C: { PIN: 0x26, DDR: 0x27, PORT: 0x28, externalInterrupts: noInts() },
    D: { PIN: 0x29, DDR: 0x2a, PORT: 0x2b, externalInterrupts: portD },
    E: { PIN: 0x2c, DDR: 0x2d, PORT: 0x2e, externalInterrupts: portE },
    F: { PIN: 0x2f, DDR: 0x30, PORT: 0x31, externalInterrupts: noInts() },
  },
  timers: [
    { bits: 8, dividers: DIV_8, captureInterrupt: 0, compAInterrupt: 42, compBInterrupt: 44, compCInterrupt: 0, ovfInterrupt: 46,
      TIFR: 0x35, OCRA: 0x47, OCRB: 0x48, OCRC: 0, ICR: 0, TCNT: 0x46, TCCRA: 0x44, TCCRB: 0x45, TCCRC: 0, TIMSK: 0x6e,
      compPortA: 0x25, compPinA: 7, compPortB: 0x2b, compPinB: 0, compPortC: 0, compPinC: 0, externalClockPort: 0, externalClockPin: 0, ...timerBase },
    { ...wide, captureInterrupt: 32, compAInterrupt: 34, compBInterrupt: 36, compCInterrupt: 38, ovfInterrupt: 40,
      TIFR: 0x36, OCRA: 0x88, OCRB: 0x8a, OCRC: 0x8c, ICR: 0x86, TCNT: 0x84, TCCRA: 0x80, TCCRB: 0x81, TCCRC: 0x82, TIMSK: 0x6f,
      compPortA: 0x25, compPinA: 5, compPortB: 0x25, compPinB: 6, compPortC: 0x25, compPinC: 7 },
    { ...wide, captureInterrupt: 62, compAInterrupt: 64, compBInterrupt: 66, compCInterrupt: 68, ovfInterrupt: 70,
      TIFR: 0x38, OCRA: 0x98, OCRB: 0x9a, OCRC: 0x9c, ICR: 0x96, TCNT: 0x94, TCCRA: 0x90, TCCRB: 0x91, TCCRC: 0x92, TIMSK: 0x71,
      compPortA: 0x28, compPinA: 6, compPortB: 0, compPinB: 0, compPortC: 0, compPinC: 0 },
  ],
  usarts: [{ rxCompleteInterrupt: 50, dataRegisterEmptyInterrupt: 52, txCompleteInterrupt: 54, UCSRA: 0xc8, UCSRB: 0xc9, UCSRC: 0xca, UBRRL: 0xcc, UBRRH: 0xcd, UDR: 0xce }],
  adc: {
    interrupt: 58, count: 14, references: [ADCReference.AREF, ADCReference.AVCC, ADCReference.Reserved, ADCReference.Internal2V56],
    channels: Object.fromEntries([0, 1, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13].map((n) => [n < 8 ? n : 0x20 + n - 8, { type: ADCMuxInputType.SingleEnded, channel: n }])),
  },
  analog: Object.fromEntries(Object.entries(LEONARDO_PINS).filter(([, p]) => p.adc !== undefined).map(([name, p]) => [name, p.adc])),
};

export class LeonardoChip extends MegaChip {
  constructor(hooks) { super(hooks, LEONARDO); }

  load(flash) {
    super.load(flash);
    this.usb = new Usb(this.cpu, (text) => this.onSerial(text, this.now()));
    this.timer4 = new Timer4(this.cpu, this.ports);
    // El sexto bit del canal analógico está aquí en el 5 de ADCSRB; avr8js lo busca en el 3, como en la Mega
    this.cpu.writeHooks[0x7b] = (value) => { this.cpu.data[0x7b] = (value & ~8) | ((value >> 2) & 8); return true; };
  }

  /** `Serial` va por el USB; el puerto de D0 y D1 es `Serial1`. */
  sendSerial(text) { this.usb?.typed.push(...Buffer.from(text, "latin1")); }
}

const [PLLCSR, UDCON, UDINT, UDIEN, UDFNUML, UEINTX, UENUM, UERST, UECFG0X, UEIENX, UEDATX, UEBCLX, UEBCHX, UEINT] = [0x49, 0xe0, 0xe1, 0xe2, 0xe4, 0xe8, 0xe9, 0xea, 0xec, 0xf0, 0xf1, 0xf2, 0xf3, 0xf4];
const [TXINI, RXOUTI, RXSTPI, RWAL, FIFOCON] = [1, 4, 8, 32, 128];
const [SOFI, EORSTI] = [4, 8];
const BULK = 64;
// Lo que pide un ordenador al enchufarla y abrir el puerto: configuración 1, 115200 8N1 y «hay alguien escuchando»
const OPENING = [
  { ask: [0x00, 9, 1, 0, 0, 0, 0, 0] },
  { ask: [0x21, 0x20, 0, 0, 0, 0, 7, 0], data: [0x00, 0xc2, 0x01, 0x00, 0, 0, 8] },
  { ask: [0x21, 0x22, 3, 0, 0, 0, 0, 0] },
];

/** El USB con un ordenador al otro lado que abre su puerto serie. Teclado y ratón no tienen a nadie que los lea. */
class Usb {
  constructor(cpu, say) {
    Object.assign(this, { cpu, say, typed: [], frame: 0, at: 0, live: false, setup: false, out: null });
    this.ends = Array.from({ length: 7 }, () => ({ kind: 0, asks: 0, fifo: [] }));
    this.general = { address: 20, enableRegister: UDIEN, enableMask: 0xff, flagRegister: UDINT, flagMask: 0xff, constant: true };
    this.endpoint = { address: 22, enableRegister: UEIENX, enableMask: RXSTPI, flagRegister: UEINTX, flagMask: RXSTPI, constant: true };
    const { readHooks, writeHooks, data } = cpu;
    data[UDCON] = 1; // Sin enchufar
    readHooks[PLLCSR] = () => (data[PLLCSR] & ~1) | (data[PLLCSR] & 2 ? 1 : 0);
    writeHooks[UDCON] = (value) => { data[UDCON] = value; if (!(value & 1) && !this.live) this.#plug(); return true; };
    writeHooks[UDINT] = (value) => { data[UDINT] &= value; this.#ask(); return true; };
    writeHooks[UDIEN] = (value) => { data[UDIEN] = value; this.#ask(); return true; };
    readHooks[UECFG0X] = () => this.end.kind;
    writeHooks[UECFG0X] = (value) => { this.end.kind = value; return true; };
    readHooks[UEIENX] = () => this.end.asks;
    writeHooks[UEIENX] = (value) => { this.end.asks = value; this.#ask(); return true; };
    writeHooks[UERST] = (value) => { this.ends.forEach((e, n) => { if ((value >> n) & 1) e.fifo = []; }); return false; };
    readHooks[UEINTX] = () => this.#flags();
    writeHooks[UEINTX] = (value) => { this.#clear(value); return true; };
    readHooks[UEBCLX] = () => { this.#fill(); return this.end.fifo.length; };
    readHooks[UEBCHX] = () => 0;
    readHooks[UEINT] = () => (this.setup ? 1 : 0);
    readHooks[UEDATX] = () => this.end.fifo.shift() ?? 0;
    writeHooks[UEDATX] = (value) => { if (this.end.fifo.length < BULK) this.end.fifo.push(value); return true; };
  }

  get number() { return this.cpu.data[UENUM] & 7; }
  get end() { return this.ends[this.number] ?? this.ends[0]; }
  get control() { return this.number === 0; }
  get sends() { return Boolean(this.end.kind & 1); }

  #plug() {
    this.live = true;
    this.cpu.addClockEvent(() => { this.cpu.data[UDINT] |= EORSTI; this.#ask(); this.#frames(); }, 2 * MS);
  }

  /** Cada milisegundo el ordenador avisa. Tras unos cuantos, abre el puerto paso a paso. */
  #frames() {
    this.cpu.addClockEvent(() => {
      const { data } = this.cpu;
      this.frame = (this.frame + 1) & 0x7ff;
      data[UDFNUML] = this.frame & 255;
      data[UDFNUML + 1] = this.frame >> 8;
      data[UDINT] |= SOFI;
      if (this.frame % 4 === 0 && this.at < OPENING.length && !this.setup) {
        const { ask, data: more } = OPENING[this.at++];
        this.ends[0].fifo = [...ask];
        this.out = more ?? null;
        this.setup = true;
      }
      this.#ask();
      this.#frames();
    }, MS);
  }

  #ask() {
    const { cpu } = this;
    for (const [line, on] of [[this.general, cpu.data[UDINT] & cpu.data[UDIEN]], [this.endpoint, this.setup && this.ends[0].asks & RXSTPI]])
      if (on) cpu.queueInterrupt(line); else cpu.clearInterrupt(line, false);
  }

  /** Lo que escribe la persona entra de 64 en 64 bytes, cuando el programa ha vaciado lo anterior. */
  #fill() {
    if (!this.control && !this.sends && this.end.kind >> 6 === 2 && !this.end.fifo.length && this.typed.length) this.end.fifo = this.typed.splice(0, BULK);
  }

  #flags() {
    if (this.control) return (this.setup ? RXSTPI : TXINI) | (!this.setup && this.out ? RXOUTI : 0);
    this.#fill();
    const count = this.end.fifo.length;
    if (this.sends) return count < BULK ? TXINI | RWAL | FIFOCON : FIFOCON;
    return count ? RXOUTI | RWAL | FIFOCON : 0;
  }

  #clear(value) {
    if (this.control) {
      if (!(value & RXSTPI) && this.setup) { this.setup = false; this.end.fifo = this.out ? [...this.out] : []; this.#ask(); }
      else if (!(value & RXOUTI) && this.out) { this.out = null; this.end.fifo = []; }
      else if (!(value & TXINI) && !this.out) this.end.fifo = [];
      return;
    }
    if (value & FIFOCON) return;
    if (this.sends && this.end.kind >> 6 === 2 && this.end.fifo.length) this.say(Buffer.from(this.end.fifo).toString("latin1"));
    if (this.sends || !this.end.fifo.length) this.end.fifo = [];
  }
}

const [TCNT4, TC4H, TCCR4A, TCCR4B, TCCR4C, TCCR4D, TIFR4, TIMSK4] = [0xbe, 0xbf, 0xc0, 0xc1, 0xc2, 0xc3, 0x39, 0x72];
const [CLEAR, SET, NONE] = [3, 2, 0];

/** El temporizador 4: PWM de D13 (A), D10 (B) y D6 (D), y su aviso de vuelta. Sin complementarias, tiempo muerto ni comparación por aviso. */
class Timer4 {
  constructor(cpu, ports) {
    Object.assign(this, { cpu, begun: 0, turn: 0 });
    this.outs = [
      { port: ports.C, bit: 7, ocr: 0xcf, reg: TCCR4A, shift: 6 },
      { port: ports.B, bit: 6, ocr: 0xd0, reg: TCCR4A, shift: 4 },
      { port: ports.D, bit: 7, ocr: 0xd2, reg: TCCR4C, shift: 2 },
    ].map((o) => ({ ...o, on: false, fall: () => o.port.timerOverridePin(o.bit, CLEAR), rise: () => o.port.timerOverridePin(o.bit, SET) }));
    cpu.data[0xd1] = 255;
    this.overflow = { address: 82, enableRegister: TIMSK4, enableMask: 4, flagRegister: TIFR4, flagMask: 4 };
    for (const reg of [TCCR4A, TCCR4C, TCCR4D]) cpu.writeHooks[reg] = (value) => { cpu.data[reg] = value; this.#shape(); return true; };
    cpu.writeHooks[TCCR4B] = (value) => { const before = cpu.data[TCCR4B] & 15; cpu.data[TCCR4B] = value; if ((value & 15) !== before) this.#start(); return true; };
    cpu.writeHooks[TIMSK4] = (value) => { cpu.data[TIMSK4] = value; cpu.updateInterruptEnable(this.overflow, value); return true; };
    cpu.writeHooks[TIFR4] = (value) => { cpu.clearInterruptByFlag(this.overflow, value); return true; };
    cpu.readHooks[TCNT4] = () => { const now = this.#count(); cpu.data[TC4H] = now >> 8; return now & 255; };
    for (const o of this.outs) cpu.writeHooks[o.ocr] = (value) => { o.width = (cpu.data[TC4H] << 8) | value; cpu.data[o.ocr] = value; return true; };
    cpu.writeHooks[0xd1] = (value) => { this.top = (cpu.data[TC4H] << 8) | value; cpu.data[0xd1] = value; return true; };
    this.top = 255;
    this.again = () => this.#lap();
  }

  get tick() { const n = this.cpu.data[TCCR4B] & 15; return n ? 1 << (n - 1) : 0; }
  get both() { return Boolean(this.cpu.data[TCCR4D] & 1); } // Sube y baja

  #count() {
    if (!this.tick) return 0;
    const n = Math.floor((this.cpu.cycles - this.begun) / this.tick);
    return this.both && n > this.top ? Math.max(0, 2 * this.top - n) : Math.min(n, this.top);
  }

  #start() {
    this.cpu.clearClockEvent(this.again);
    for (const o of this.outs) { this.cpu.clearClockEvent(o.fall); this.cpu.clearClockEvent(o.rise); }
    if (this.tick) this.#lap(true);
  }

  #shape() {
    for (const o of this.outs) {
      const on = ((this.cpu.data[o.reg] >> o.shift) & 3) === 2;
      if (on === o.on) continue;
      o.on = on;
      if (!on) { this.cpu.clearClockEvent(o.fall); this.cpu.clearClockEvent(o.rise); }
      o.port.timerOverridePin(o.bit, on ? CLEAR : NONE);
    }
  }

  #lap(first = false) {
    const { cpu, tick, top, both } = this;
    this.begun = cpu.cycles;
    if (!first) cpu.setInterruptFlag(this.overflow);
    const turn = Math.max(8, (both ? 2 * top : top + 1) * tick);
    for (const o of this.outs) {
      if (!o.on) continue;
      const width = o.width ?? 0;
      if (width <= 0) { o.fall(); continue; }
      o.rise();
      if (width >= top) continue;
      cpu.addClockEvent(o.fall, width * tick);
      if (both) cpu.addClockEvent(o.rise, (2 * top - width) * tick);
    }
    cpu.addClockEvent(this.again, turn);
  }
}
