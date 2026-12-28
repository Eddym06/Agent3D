// Los componentes que contestan en microsegundos, junto al emulador. Lo que ven en la escena lo calcula Agent3D cada 5 ms y
// llega por `sense`; aquí solo se pone en los pines en su momento. Los datos de cada chip vienen de su ficha (`spec`).
//   pins   nombre del pin del componente → pin de la placa (los que no van a la placa no salen)

/** Salidas que solo cambian con lo que ve: digitales (0 o 1) y analógicas (milivoltios). */
class Levels {
  constructor(board, { pins, analog = [] }) {
    Object.assign(this, { board, pins, analog: new Set(analog), last: {} });
  }
  /** Un pulsador suelto (`null`) no manda nadie: manda la resistencia interna del pin, que el programa puede poner luego. */
  apply() {
    for (const [name, value] of Object.entries(this.last)) if (value === null) this.release(this.pins[name]);
  }
  release(pin) {
    if (this.board.free) this.board.free(pin);
    else if (this.board.mode(pin) === "pullup") this.board.setPin(pin, 1);
  }
  sense(data) {
    for (const [name, value] of Object.entries(data)) {
      const pin = this.pins[name];
      if (!pin || this.last[name] === value) continue;
      this.last[name] = value;
      if (value === null) this.release(pin);
      else if (this.analog.has(name)) this.board.setAnalog(pin, value);
      else this.board.setPin(pin, value);
    }
  }
  start() { this.last = {}; }
}

/** Un interruptor une su salida con COM al apretarlo. Suelto, manda la resistencia interna del pin, si el programa la puso. */
class Contact {
  constructor(board, { pins, tied }) { Object.assign(this, { board, pins, tied, closed: {} }); }
  start() { this.apply(); }
  sense(data) { this.closed = data; this.apply(); }
  /** El programa puede cambiar el modo del pin en cualquier momento: se mira en cada tramo. */
  apply() {
    for (const [name, pin] of Object.entries(this.pins)) {
      if (this.closed[name] && this.tied !== null) this.board.setPin(pin, this.tied);
      else if (this.board.free) this.board.free(pin);
      else if (this.board.mode(pin) === "pullup") this.board.setPin(pin, 1);
    }
  }
}

/** Ultrasonidos de TRIG y ECHO: pulso de 10 µs, ráfaga, y ECHO alto lo que tarda el sonido en ir y volver. */
class Ultrasonic {
  constructor(board, { pins, spec }) { Object.assign(this, { board, pins, spec, echo: null, fired: 0 }); }
  start() { this.busy = false; this.rose = null; if (this.pins.ECHO) this.board.setPin(this.pins.ECHO, 0); }
  sense({ echo_us }) { this.echo = echo_us; }
  pin(pin, level, at) {
    if (pin !== this.pins.TRIG) return;
    if (level) { this.rose = at; return; }
    const width = this.rose === null ? 0 : at - this.rose;
    this.rose = null;
    if (this.busy || width < this.spec.trigger_us * 0.95) return;
    this.busy = true;
    this.fired++;
    this.board.after(this.spec.wait_us, () => {
      const lasts = this.echo ?? this.spec.timeout_us;
      if (this.pins.ECHO) this.board.setPin(this.pins.ECHO, 1);
      this.board.after(lasts, () => { this.busy = false; if (this.pins.ECHO) this.board.setPin(this.pins.ECHO, 0); });
    });
  }
  report() { return { fired: this.fired }; }
}

/** DHT22 y parecidos: un solo hilo para los dos sentidos. La placa lo baja 1 ms y el sensor contesta 40 bits. */
class OneWire {
  constructor(board, { pins, spec }) { Object.assign(this, { board, pin_: pins.DATA ?? Object.values(pins)[0], spec, bytes: [0, 0, 0, 0, 0], held: null, reads: 0 }); }
  start() {
    this.held = null;
    this.busy = false;
    this.ready = this.board.now();
    if (!this.pin_) return;
    this.board.setPin(this.pin_, 1); // La resistencia del módulo lo mantiene alto.
    const look = () => { this.look(); this.board.after(this.held !== null && this.board.now() - this.held > 700 ? 4 : 50, look); };
    look();
  }
  sense({ raw }) { this.next = raw; }
  look() {
    if (this.busy) return;
    const low = this.board.mode(this.pin_) === "low", now = this.board.now();
    if (low) { this.held ??= now; return; }
    if (this.held === null) return;
    const lasted = now - this.held;
    this.held = null;
    if (lasted < this.spec.start_us || !this.next) return;
    if (now >= this.ready) { this.bytes = [...this.next, this.next.reduce((a, b) => a + b, 0) & 255]; this.ready = now + this.spec.every_ms * 1000; } // Si se le pregunta antes, repite lo último
    this.reads++;
    this.busy = true;
    let at = 25; // Contesta: baja 80 µs, sube 80 µs, y cada bit son 50 µs abajo y 26 o 70 arriba
    const set = (level) => this.board.after(at, () => this.board.setPin(this.pin_, level));
    set(0); at += 80; set(1); at += 80;
    for (const byte of this.bytes) for (let bit = 7; bit >= 0; bit--) { set(0); at += 50; set(1); at += (byte >> bit) & 1 ? 70 : 26; }
    set(0); at += 50; set(1);
    this.board.after(at + 5, () => (this.busy = false));
  }
  report() { return { reads: this.reads }; }
}

/** MPU-6050: acelerómetro y giróscopo por I2C, con sus registros de verdad. Nace dormido, como el real. */
class Imu {
  constructor(board, { address }) { Object.assign(this, { board, address, feel: { accel: [0, 0, 1], gyro: [0, 0, 0], temp: 25 } }); }
  start() { this.regs = new Uint8Array(128); this.regs[0x75] = 0x68; this.regs[0x6b] = 0x40; this.at = 0; this.first = true; this.shot = null; }
  sense(data) { this.feel = data; }
  get awake() { return !(this.regs[0x6b] & 0x40); }
  write(byte) {
    if (this.first) { this.at = byte & 127; this.first = false; return true; }
    if (this.at === 0x6b && byte & 0x80) this.start(); // Reinicio pedido por el programa
    else if (this.at !== 0x75) this.regs[this.at] = byte;
    this.at = (this.at + 1) & 127;
    return true;
  }
  read() {
    const at = this.at;
    this.at = (this.at + 1) & 127;
    if (at === 0x3a) return this.awake ? 1 : 0;
    if (at < 0x3b || at > 0x48) return this.regs[at];
    if (!this.shot) this.shot = this.sample(); // Las 14 cifras de una lectura son del mismo instante
    return this.shot[at - 0x3b];
  }
  stop() { this.first = true; this.shot = null; }
  sample() {
    if (!this.awake) return new Uint8Array(14);
    const per_g = 16384 >> ((this.regs[0x1c] >> 3) & 3), per_dps = 131.072 / (1 << ((this.regs[0x1b] >> 3) & 3));
    const { accel, gyro, temp } = this.feel;
    const words = [...accel.map((x) => x * per_g), (temp - 36.53) * 340, ...gyro.map((x) => x * per_dps)];
    const out = new DataView(new ArrayBuffer(14));
    words.forEach((w, i) => out.setInt16(i * 2, Math.max(-32768, Math.min(32767, Math.round(w)))));
    return new Uint8Array(out.buffer);
  }
}

/** Envía bytes sin parar por el puerto serie de verdad de la placa, cada uno a su hora. Es lo que hace un LiDAR. */
class Stream {
  constructor(board, { pins, spec }) { Object.assign(this, { board, spec, pin_: Object.values(pins)[0], queue: [], sent: 0, lost: 0 }); }
  start() { this.queue = []; this.going = false; }
  sense({ bytes }) {
    if (!bytes) return;
    this.queue.push(...Buffer.from(bytes, "base64"));
    if (this.queue.length > 4096) this.queue.splice(0, this.queue.length - 4096);
    if (!this.going) { this.going = true; this.next(); }
  }
  next() {
    if (!this.queue.length) { this.going = false; return; }
    const heard = this.board.hear(this.pin_, this.queue.shift(), this.spec.baud);
    this.sent++;
    if (!heard) this.lost++;
    this.board.after(1e7 / this.spec.baud, () => this.next()); // 10 bits por byte
  }
  report() { return { sent: this.sent, lost: this.lost }; }
}

/**
 * Encoder en cuadratura: dos salidas desfasadas un cuarto de ciclo. Llega la posición en flancos (`at`) y cuánto tarda en
 * llegar (`us`); cada flanco se pone a su hora. Hacia delante, A cambia antes que B. En reposo, con la posición en una
 * muesca, las dos están altas. `sw` es el pulsador de un mando: al apretarlo une su pin a masa; suelto, no manda nadie.
 */
const PHASES = [[1, 1], [0, 1], [0, 0], [1, 0]];
class Quadrature {
  constructor(board, { pins }) { Object.assign(this, { board, pins, pressed: false }); }
  get keeps() { return true; }
  start() { this.on = false; this.turn = 0; this.n = 0; this.from = this.to = 0; this.t0 = this.lasts = 0; }
  sense({ off, at, us, sw }) {
    this.turn++;
    if (sw !== undefined) this.pressed = sw;
    if (off) {
      this.on = this.pressed = false;
      for (const name of ["A", "B", "CLK", "DT"]) if (this.pins[name]) this.board.setPin(this.pins[name], 0);
      return;
    }
    const fresh = !this.on;
    this.from = fresh ? at : this.where();
    this.to = at;
    this.t0 = this.board.now();
    this.lasts = us ?? Math.abs(at - this.from) * 1000; // Un mando girado a mano: un flanco por milisegundo
    if (fresh) { this.on = true; this.n = Math.floor(at); this.write(); }
    this.apply();
    this.next(this.turn);
  }
  where() {
    const part = this.lasts > 0 ? Math.min((this.board.now() - this.t0) / this.lasts, 1) : 1;
    return this.from + (this.to - this.from) * part;
  }
  write() {
    const [a, b] = PHASES[((this.n % 4) + 4) % 4];
    for (const [name, level] of [["A", a], ["B", b], ["CLK", a], ["DT", b]]) if (this.pins[name]) this.board.setPin(this.pins[name], level);
  }
  apply() {
    const pin = this.pins.SW;
    if (!pin || !this.on) return;
    if (this.pressed) this.board.setPin(pin, 0);
    else if (this.board.free) this.board.free(pin);
    else if (this.board.mode(pin) === "pullup") this.board.setPin(pin, 1);
  }
  next(turn) {
    const now = this.where(), goal = Math.floor(now);
    let wait = 2; // Va retrasado: se pone al día
    if (goal === this.n) {
      if (now === this.to && Math.floor(this.to) === this.n) return;
      const speed = (this.to - this.from) / this.lasts;
      if (!speed) return;
      wait = Math.max((speed > 0 ? this.n + 1 - now : now - this.n) / Math.abs(speed), 0) + 0.5;
    }
    this.board.after(wait, () => {
      if (turn !== this.turn) return;
      const there = Math.floor(this.where());
      if (there !== this.n) { this.n += Math.sign(there - this.n); this.write(); }
      else if (this.where() === this.to) return;
      this.next(turn);
    });
  }
}

/** Teclado matricial: la tecla pulsada une su fila con su columna. Quien esté en bajo arrastra al otro. */
class Keypad {
  constructor(board, { pins }) { Object.assign(this, { board, pins, key: 0 }); }
  get pin() { return this.follow; }
  start() { this.apply(); }
  sense({ key }) { this.key = key; this.apply(); }
  follow() { this.apply(); }
  port() { this.apply(); }
  apply() {
    if (this.busy) return; // Escribir un pin vuelve a llamar aquí
    const row = this.key ? this.pins[`R${Math.floor((this.key - 1) / 4) + 1}`] : null;
    const column = this.key ? this.pins[`C${((this.key - 1) % 4) + 1}`] : null;
    let low = null;
    if (row && column) low = this.board.mode(row) === "low" ? column : this.board.mode(column) === "low" ? row : null;
    this.busy = true;
    for (const pin of Object.values(this.pins)) {
      if (pin === low) this.board.setPin(pin, 0);
      else if (this.board.free) this.board.free(pin);
      else if (this.board.mode(pin) === "pullup") this.board.setPin(pin, 1); // Este emulador no sube solo sus entradas
    }
    this.busy = false;
  }
}

/** Base de los chips I2C de registros: el primer byte escrito elige registro; escribir y leer avanzan. */
class Chip {
  constructor(board, { address }) { Object.assign(this, { board, address, feel: {} }); this.regs = new Uint8Array(256); this.at = 0; this.first = true; }
  get keeps() { return true; } // Lo que el programa configuró sigue ahí aunque se cambie un ajuste
  start() { this.boot?.(); }
  sense(data) { this.feel = data; }
  write(byte) {
    if (this.first) { this.first = false; this.select(byte); return true; }
    this.put(byte);
    return true;
  }
  select(byte) { this.at = byte; }
  put(byte) { this.regs[this.at] = byte; this.at = (this.at + 1) & 255; }
  read() { const value = this.get(this.at); this.at = (this.at + 1) & 255; return value; }
  get(at) { return this.regs[at]; }
  stop() { this.first = true; }
}

// Calibración de ejemplo de la hoja del BMP280: T1..T3 y P1..P9
const BMP_CAL = [27504, 26435, -1000, 36477, -10685, 3024, 2855, 140, -7, 15500, -14600, 6000];
const [T1, T2, T3, P1, P2, P3, P4, P5, P6, P7, P8, P9] = BMP_CAL;
const fine = (adc) => (adc / 16384 - T1 / 1024) * T2 + (adc / 131072 - T1 / 8192) ** 2 * T3;
function pascals(adc, tFine) {
  let a = tFine / 2 - 64000, b = (a * a * P6) / 32768 + a * P5 * 2;
  b = b / 4 + P4 * 65536;
  a = (1 + (((P3 * a * a) / 524288 + P2 * a) / 524288) / 32768) * P1;
  const p = ((1048576 - adc - b / 4096) * 6250) / a;
  return p + ((P9 * p * p) / 2147483648 + (p * P8) / 32768 + P7) / 16;
}
/** La cifra cruda de 20 bits que, pasada por la fórmula, da lo pedido. */
function raw(goal, value, rising) {
  let low = 0, high = 0xfffff;
  while (low < high) {
    const mid = (low + high) >> 1;
    if (value(mid) < goal === rising) low = mid + 1;
    else high = mid;
  }
  return low;
}

class Bmp280 extends Chip {
  boot() {
    this.regs[0xd0] = 0x58;
    BMP_CAL.forEach((v, i) => { this.regs[0x88 + 2 * i] = v & 255; this.regs[0x89 + 2 * i] = (v >> 8) & 255; });
    this.shot = null;
  }
  // Escribir lleva pares registro-dato
  put(byte) { if (this.at === 0xe0 && byte === 0xb6) this.boot(); else this.regs[this.at] = byte; this.first = true; }
  get(at) {
    if (at < 0xf7 || at > 0xfc) return this.regs[at];
    if (!this.shot) {
      const t = raw(this.feel.temp ?? 25, (x) => fine(x) / 5120, true);
      const p = raw((this.feel.hpa ?? 1013.25) * 100, (x) => pascals(x, fine(t)), false);
      this.shot = [p >> 12, (p >> 4) & 255, (p << 4) & 255, t >> 12, (t >> 4) & 255, (t << 4) & 255];
    }
    return this.shot[at - 0xf7];
  }
  stop() { super.stop(); this.shot = null; }
}

const crc8 = (bytes) => bytes.reduce((crc, byte) => { crc ^= byte; for (let i = 0; i < 8; i++) crc = ((crc & 0x80 ? (crc << 1) ^ 0x31 : crc << 1) & 255); return crc; }, 0xff);
const word = (v) => { const b = [(v >> 8) & 255, v & 255]; return [...b, crc8(b)]; };
const clip = (v) => Math.max(0, Math.min(65535, Math.round(v)));

/** SHT31: órdenes de dos bytes y respuestas con CRC. */
class Sht31 extends Chip {
  boot() { this.out = []; this.heater = false; }
  write(byte) {
    if (this.first) { this.first = false; this.high = byte; return true; }
    const order = (this.high << 8) | byte;
    this.out = [];
    if (order === 0xf32d) this.out = word(this.heater ? 0x2000 : 0);
    else if (order === 0x30a2) this.heater = false;
    else if (order === 0x306d) this.heater = true;
    else if (order === 0x3066) this.heater = false;
    else if ([0x24, 0x2c, 0x20, 0x21, 0x22, 0x23, 0x27].includes(this.high) || order === 0xe000) {
      this.out = [...word(clip((((this.feel.temp ?? 22) + 45) * 65535) / 175)), ...word(clip(((this.feel.humidity ?? 45) * 65535) / 100))];
    }
    return true;
  }
  read() { return this.out.length ? this.out.shift() : 0xff; }
}

/** INA219: registros de 16 bits. Lo que mide sale del circuito: la corriente por su resistencia de 0,1 ohmios. */
class Ina219 extends Chip {
  boot() { this.words = [0x399f, 0, 0, 0, 0, 0]; this.pending = []; this.shot = null; }
  select(byte) { this.at = byte % 6; this.pending = []; this.shot = null; this.low = false; }
  put(byte) {
    this.pending.push(byte);
    if (this.pending.length < 2) return;
    const value = (this.pending[0] << 8) | this.pending[1];
    this.pending = [];
    if (this.at === 0 && value & 0x8000) this.boot();
    else if (this.at === 0 || this.at === 5) this.words[this.at] = value;
  }
  value(at) {
    const shunt = Math.max(-32000, Math.min(32000, Math.round(((this.feel.amps ?? 0) * 0.1) / 10e-6))); // 10 µV por paso
    const bus = Math.max(0, Math.round((this.feel.volts ?? 0) / 0.004)); // 4 mV por paso
    const current = Math.trunc((shunt * this.words[5]) / 4096);
    return [this.words[0], shunt & 0xffff, ((bus << 3) | 2) & 0xffff, Math.trunc(Math.abs(current * bus) / 5000) & 0xffff, current & 0xffff, this.words[5]][at];
  }
  read() {
    this.shot ??= this.value(this.at);
    this.low = !this.low;
    return this.low ? (this.shot >> 8) & 255 : this.shot & 255;
  }
  stop() { super.stop(); this.low = false; this.shot = null; }
}

/** TCS34725: cada acceso lleva el bit de orden 0x80 delante del registro. */
class Tcs34725 extends Chip {
  boot() { this.regs.fill(0); this.regs[0x12] = 0x44; this.regs[0x01] = 0xff; }
  select(byte) { if ((byte & 0x60) !== 0x60) this.at = byte & 0x1f; } // 0x66 solo borra la interrupción
  get(at) {
    if (at === 0x13) return (this.regs[0] & 3) === 3 ? 1 : 0;
    if (at < 0x14 || at > 0x1b) return this.regs[at];
    const steps = 256 - this.regs[1], gain = [1, 4, 16, 60][this.regs[0x0f] & 3];
    const clear = (this.regs[0] & 3) === 3 ? Math.min((this.feel.light ?? 300) * gain * steps * 0.05, Math.min(65535, steps * 1024)) : 0;
    const channel = (at - 0x14) >> 1, share = channel ? (this.feel[["red", "green", "blue"][channel - 1]] ?? 255) / 765 : 1;
    const value = clip(clear * share);
    return at & 1 ? value >> 8 : value & 255;
  }
}

const bcd = (v) => ((Math.floor(v / 10) << 4) | (v % 10)), dec = (b) => (b >> 4) * 10 + (b & 15);

/** DS3231: la hora en BCD, contando con el reloj de la placa emulada desde el 1 de enero de 2026 a las 12:00. */
class Ds3231 extends Chip {
  boot() { this.base = Date.UTC(2026, 0, 1, 12); this.since = this.board.now(); this.regs[0x0e] = 0x1c; this.written = null; }
  time() { return new Date(this.base + (this.board.now() - this.since) / 1000); }
  select(byte) { this.at = byte % 0x13; this.shot = null; }
  put(byte) {
    if (this.at < 7) { this.written ??= this.clock(); this.written[this.at] = byte; }
    else if (this.at < 0x11) this.regs[this.at] = byte;
    this.at = (this.at + 1) % 0x13;
  }
  clock() {
    const d = this.time();
    return [bcd(d.getUTCSeconds()), bcd(d.getUTCMinutes()), bcd(d.getUTCHours()), d.getUTCDay() + 1, bcd(d.getUTCDate()), bcd(d.getUTCMonth() + 1), bcd(d.getUTCFullYear() % 100)];
  }
  get(at) {
    if (at < 7) return (this.shot ??= this.clock())[at];
    if (at === 0x11 || at === 0x12) {
      const quarters = Math.round((this.feel.temp ?? 25) * 4);
      return at === 0x11 ? (quarters >> 2) & 255 : (quarters & 3) << 6;
    }
    return this.regs[at];
  }
  stop() {
    super.stop();
    if (this.written) {
      const [s, m, h, , day, month, year] = this.written;
      this.base = Date.UTC(2000 + dec(year), dec(month & 0x7f) - 1, dec(day), dec(h & 0x3f), dec(m), dec(s & 0x7f));
      this.since = this.board.now();
      this.written = null;
    }
    this.shot = null;
  }
}

/** VL53L0X: lo justo para que las librerías lo inicien y midan. ST no publica su mapa de registros. */
class Vl53l0x extends Chip {
  boot() { this.regs.fill(0); this.regs[0xc0] = 0xee; this.regs[0x91] = 0x3c; this.regs[0x92] = 0xac; this.regs[0x50] = 0x06; this.regs[0x70] = 0x04; this.regs.fill(0xff, 0xb0, 0xb6); }
  get(at) {
    if (at === 0x00) return this.regs[0] & ~1; // La medida pedida ya empezó
    if (at === 0x13) return 0x07; // Siempre hay un resultado listo
    if (at === 0x83) return this.regs[0x83] || 0x10;
    const mm = this.feel.mm ?? 8190;
    if (at === 0x1e) return mm >> 8;
    if (at === 0x1f) return mm & 255;
    if (at === 0x14) return mm < 8000 ? 0x58 : 0x20;
    return this.regs[at];
  }
}

// CRC-8 de Dallas/Maxim (polinomio 0x31 reflejado)
const dallas = (bytes) => bytes.reduce((crc, byte) => { crc ^= byte; for (let i = 0; i < 8; i++) crc = crc & 1 ? (crc >> 1) ^ 0x8c : crc >> 1; return crc; }, 0);
const bits = (bytes) => bytes.flatMap((b) => Array.from({ length: 8 }, (_, i) => (b >> i) & 1));

/** DS18B20: un sensor de 1-Wire. El maestro baja la línea y según cuánto la tenga abajo es reinicio, un 1 o un 0. */
class Ds18b20 {
  constructor(board, { pins, number = 1 }) {
    const rom = [0x28, number & 255, (number >> 8) & 255, 0xa3, 0x3d, 0, 0];
    Object.assign(this, { board, line: pins.DQ, rom: [...rom, dallas(rom)], temp: 22 });
  }
  get keeps() { return true; }
  get pin() { return this.port; } // Contesta en microsegundos: la placa no puede enterarse tarde
  start() { this.low = false; this.fell = 0; this.turn = 0; this.scratch = [0x50, 0x05, 0x4b, 0x46, 0x7f, 0xff, 0x0c, 0x10]; this.reset(); if (this.line) this.board.setPin(this.line, 1); }
  reset() { this.plan = this.talk(); this.next = this.plan.next(); }
  sense({ temp }) { this.temp = temp; }
  /** El diálogo: cada `yield` pide un hueco; con un número, se manda ese bit; sin nada, se recibe uno. */
  *talk() {
    const read = function* () { let byte = 0; for (let i = 0; i < 8; i++) byte |= (yield) << i; return byte; };
    const send = function* (bytes) { for (const bit of bits(bytes)) yield bit; };
    const order = yield* read();
    if (order === 0x33) yield* send(this.rom);
    else if (order === 0x55) { for (let i = 0; i < 8; i++) if ((yield* read()) !== this.rom[i]) return; }
    else if (order === 0xf0 || order === 0xec) {
      for (const bit of bits(this.rom)) { yield bit; yield bit ^ 1; if ((yield) !== bit) return; }
      return;
    } else if (order !== 0xcc) return;
    const what = yield* read();
    if (what === 0x44) { // Convertir: la temperatura queda en la memoria con la resolución pedida
      const spare = 3 - ((this.scratch[4] >> 5) & 3), raw = Math.round(this.temp * 16) >> spare << spare;
      this.scratch[0] = raw & 255;
      this.scratch[1] = (raw >> 8) & 255;
    } else if (what === 0xbe) yield* send([...this.scratch, dallas(this.scratch)]);
    else if (what === 0x4e) for (const at of [2, 3, 4]) this.scratch[at] = yield* read();
    else if (what === 0xb4) for (;;) yield 1;
  }
  port() {
    if (!this.line) return;
    const low = this.board.mode(this.line) === "low", now = this.board.now();
    if (low === this.low) return;
    this.low = low;
    if (low) {
      this.fell = now;
      this.sent = this.next.value; // Sin valor: toca recibir
      if (this.sent === 0) this.pull(30);
      return;
    }
    const lasted = now - this.fell;
    if (lasted >= 400) { // Reinicio: contesta que está ahí
      this.reset();
      this.board.after(30, () => { this.board.setPin(this.line, 0); this.board.after(120, () => this.board.setPin(this.line, 1)); });
    } else if (!this.next.done) {
      this.next = this.plan.next(this.sent ?? (lasted < 15 ? 1 : 0));
    }
  }
  pull(us) {
    this.board.setPin(this.line, 0);
    this.board.after(us, () => this.board.setPin(this.line, 1));
  }
}

/** HX711: baja DT cuando tiene un dato y lo entrega a golpes de SCK; los pulsos 25 a 27 eligen la ganancia de la siguiente. */
class Hx711 {
  constructor(board, { pins }) { Object.assign(this, { board, pins, value: 0 }); }
  get keeps() { return true; }
  start() { this.pulses = 0; this.gain = 128; this.turn = 0; if (this.pins.DT) this.board.setPin(this.pins.DT, 1); this.convert(10); }
  sense({ counts }) { this.value = counts; }
  convert(ms) {
    const turn = ++this.turn;
    this.board.after(ms * 1000, () => {
      if (turn !== this.turn || !this.pins.DT) return;
      this.pulses = 0;
      const scaled = this.gain === 128 ? this.value : this.gain === 64 ? this.value / 2 : 0; // El canal B (32) va al aire
      this.word = Math.max(-0x800000, Math.min(0x7fffff, Math.round(scaled))) & 0xffffff;
      this.ready = true;
      this.board.setPin(this.pins.DT, 0);
    });
  }
  pin(pin, level, at) {
    if (pin !== this.pins.SCK || !this.pins.DT) return;
    if (!level) { // Con SCK alto más de 60 µs se apaga; al bajar arranca de nuevo en el canal A a 128
      if (at - this.rose > 60) { this.gain = 128; this.ready = false; this.board.setPin(this.pins.DT, 1); this.convert(400); }
      return;
    }
    this.rose = at;
    if (!this.ready) return;
    this.pulses++;
    if (this.pulses <= 24) this.board.setPin(this.pins.DT, (this.word >> (24 - this.pulses)) & 1);
    else {
      this.gain = [128, 32, 64][this.pulses - 25] ?? 128;
      this.board.setPin(this.pins.DT, 1);
      if (this.pulses === 25) this.convert(100); // 10 medidas por segundo
    }
  }
}

/** SSD1306: guarda los 128×64 puntos que le manda el programa. */
class Ssd1306 extends Chip {
  boot() { this.ram = new Uint8Array(1024); this.on = false; this.inverse = false; this.mode = 2; this.col = 0; this.page = 0; this.cols = [0, 127]; this.pages = [0, 7]; this.control = null; this.order = []; this.fresh = true; }
  // Cada envío empieza por un byte de control: si es orden o dato, y si tras el siguiente viene otro control
  write(byte) {
    if (this.control === null) { this.control = byte; return true; }
    if (this.control & 0x40) this.paint(byte);
    else this.command(byte);
    if (this.control & 0x80) this.control = null;
    return true;
  }
  stop() { this.control = null; }
  command(byte) {
    this.order.push(byte);
    const [op] = this.order, need = op === 0x21 || op === 0x22 || op === 0xa3 ? 3 : [0x20, 0x81, 0x8d, 0xa8, 0xd3, 0xd5, 0xd9, 0xda, 0xdb].includes(op) ? 2 : op === 0x26 || op === 0x27 ? 7 : op === 0x29 || op === 0x2a ? 6 : 1;
    if (this.order.length < need) return;
    const [, a, b] = this.order;
    this.order = [];
    if (op === 0x20) this.mode = a & 3;
    else if (op === 0x21) { this.cols = [a & 127, b & 127]; this.col = this.cols[0]; }
    else if (op === 0x22) { this.pages = [a & 7, b & 7]; this.page = this.pages[0]; }
    else if (op === 0xae || op === 0xaf) this.on = op === 0xaf;
    else if (op === 0xa6 || op === 0xa7) this.inverse = op === 0xa7;
    else if (op <= 0x0f) this.col = (this.col & 0xf0) | op;
    else if (op <= 0x1f) this.col = (this.col & 0x0f) | ((op & 7) << 4);
    else if (op >= 0xb0 && op <= 0xb7) this.page = op & 7;
    else return;
    this.fresh = true;
  }
  paint(byte) {
    this.ram[this.page * 128 + this.col] = byte;
    this.fresh = true;
    if (this.mode === 1) { // Vertical
      if (++this.page > this.pages[1]) { this.page = this.pages[0]; if (++this.col > this.cols[1]) this.col = this.cols[0]; }
    } else if (++this.col > (this.mode === 0 ? this.cols[1] : 127)) {
      this.col = this.mode === 0 ? this.cols[0] : 0;
      if (this.mode === 0 && ++this.page > this.pages[1]) this.page = this.pages[0];
    }
  }
  report() {
    if (!this.fresh) return undefined;
    this.fresh = false;
    return { on: this.on, inverse: this.inverse, pixels: Buffer.from(this.ram).toString("base64") };
  }
}

/** TM1637: dos hilos parecidos al I2C, el bit bajo primero. Guarda los segmentos de cada cifra. */
class Tm1637 {
  constructor(board, { pins }) { Object.assign(this, { board, pins }); }
  get keeps() { return true; }
  get pin() { return this.port; }
  start() { this.clk = this.dio = 1; this.segs = [0, 0, 0, 0, 0, 0]; this.on = false; this.bright = 0; this.count = null; this.fresh = true; this.acking = false; if (this.pins.DIO) this.board.setPin(this.pins.DIO, 1); }
  level(name) { return this.pins[name] && this.board.mode(this.pins[name]) === "low" ? 0 : 1; }
  port() {
    if (!this.pins.CLK || !this.pins.DIO || this.busy) return;
    // El cable es de todos: mientras el chip confirma, está bajo aunque el programa lo suelte
    const clk = this.level("CLK"), dio = this.acking ? 0 : this.level("DIO"), was = { clk: this.clk, dio: this.dio };
    this.clk = clk;
    this.dio = dio;
    if (clk && was.clk && dio !== was.dio) { // Empieza o acaba un envío
      if (!dio) { this.count = 0; this.byte = 0; this.head = true; } else this.count = null;
      return;
    }
    if (this.count === null) return;
    if (clk && !was.clk && this.count < 8) this.byte |= dio << this.count++;
    else if (!clk && was.clk && this.count === 8) {
      if (!this.acking) { this.acking = true; this.drive(0); this.take(this.byte); }
      else { this.acking = false; this.drive(1); this.count = 0; this.byte = 0; }
    }
  }
  drive(value) { this.busy = true; this.board.setPin(this.pins.DIO, value); this.busy = false; }
  take(byte) {
    this.fresh = true;
    if (!this.head) { this.segs[this.at] = byte; if (!this.fixed) this.at = (this.at + 1) % 6; return; }
    this.head = false;
    if ((byte & 0xc0) === 0x40) this.fixed = Boolean(byte & 4);
    else if ((byte & 0xc0) === 0xc0) this.at = byte & 7;
    else if ((byte & 0xc0) === 0x80) { this.on = Boolean(byte & 8); this.bright = byte & 7; }
  }
  report() {
    if (!this.fresh) return undefined;
    this.fresh = false;
    return { on: this.on, bright: this.bright, segs: this.segs.slice(0, 4) };
  }
}

/** WS2812: cada bit es un pulso; largo vale 1. 24 bits por luz, verde-rojo-azul, y una pausa los enseña. */
class Ws2812 {
  constructor(board, { pins, count = 16 }) { Object.assign(this, { board, line: pins.DIN, count }); }
  get keeps() { return true; }
  start() { this.bits = []; this.rose = null; this.last = 0; this.colors = Array(this.count).fill("#000000"); this.fresh = true; }
  pin(pin, level, at) {
    if (pin !== this.line) return;
    if (level) {
      if (at - this.last > 50) this.latch();
      this.rose = at;
    } else if (this.rose !== null) {
      if (this.bits.length < this.count * 24) this.bits.push(at - this.rose > 0.6 ? 1 : 0);
      this.rose = null;
    }
    this.last = at;
  }
  latch() {
    for (let led = 0; led * 24 + 23 < this.bits.length; led++) {
      const byte = (from) => this.bits.slice(led * 24 + from, led * 24 + from + 8).reduce((a, b) => (a << 1) | b, 0);
      const color = "#" + [byte(8), byte(0), byte(16)].map((v) => v.toString(16).padStart(2, "0")).join("");
      if (color !== this.colors[led]) { this.colors[led] = color; this.fresh = true; }
    }
    this.bits = [];
  }
  report() {
    if (this.bits.length && this.board.now() - this.last > 50) this.latch();
    if (!this.fresh) return undefined;
    this.fresh = false;
    return { colors: this.colors };
  }
}

/** Puerto serie de un módulo: oye el pin por el que habla la placa y contesta por el suyo, aunque sea un puerto por software. */
class Uart {
  constructor(board, { pins, spec }) { Object.assign(this, { board, pins: { ...pins, TXD: pins.TXD ?? pins.TX }, baud: spec.baud, queue: [] }); } // Un GPS lo llama TX
  get keeps() { return true; }
  start() { this.queue = []; this.going = false; this.edges = null; this.got = ""; this.fresh = true; }
  get bit() { return 1e6 / this.baud; }
  /** Lo que manda la placa por un pin cualquiera: se apuntan los flancos de un byte y se lee al acabar. */
  pin(pin, level, at) {
    if (pin !== this.pins.RXD) return;
    if (this.edges) { this.edges.push([at, level]); return; }
    if (level) return;
    this.edges = [];
    this.board.after(9.6 * this.bit, () => {
      let byte = 0, value = 0, k = 0;
      for (let i = 0; i < 8; i++) {
        const when = at + (1.5 + i) * this.bit;
        while (k < this.edges.length && this.edges[k][0] <= when) value = this.edges[k++][1];
        byte |= value << i;
      }
      this.edges = null;
      this.hear(String.fromCharCode(byte));
    });
  }
  /** Por el puerto de verdad (D1 en un Uno) la placa no mueve el pin: llega ya entero. */
  serial(chunk) { if (this.pins.RXD === "D1" || this.pins.RXD === "TX0") this.hear(chunk); }
  hear(text) { this.got = (this.got + text).slice(-400); this.fresh = true; }
  say(bytes) {
    if (!this.pins.TXD || !bytes.length) return;
    this.queue.push(...bytes);
    if (this.queue.length > 4096) this.queue.splice(0, this.queue.length - 4096);
    if (!this.going) { this.going = true; this.next(); }
  }
  next() {
    if (!this.queue.length) { this.going = false; return; }
    const byte = this.queue.shift(), line = this.pins.TXD;
    if (line === "D0" || !this.board.mode) this.board.hear(line, byte, this.baud);
    else if (!this.board.hear?.(line, byte, this.baud)) { // Un pin sin puerto serie: bit a bit, que es lo que lee SoftwareSerial
      const frame = [0, ...Array.from({ length: 8 }, (_, i) => (byte >> i) & 1), 1];
      frame.forEach((level, i) => this.board.after(i * this.bit + 1, () => this.board.setPin(line, level)));
    }
    this.board.after(10.5 * this.bit, () => this.next());
  }
  sense({ bytes }) {
    if (this.pins.TXD && !this.going && this.pins.TXD !== "D0") this.board.setPin(this.pins.TXD, 1); // En reposo, alto
    if (bytes) this.say(Buffer.from(bytes, "base64"));
  }
  report() {
    if (!this.fresh) return undefined;
    this.fresh = false;
    return { received: this.got };
  }
}

const crcA = (bytes) => {
  let crc = 0x6363;
  for (let byte of bytes) {
    byte = (byte ^ (crc & 0xff)) & 0xff;
    byte = (byte ^ (byte << 4)) & 0xff;
    crc = ((crc >> 8) ^ (byte << 8) ^ (byte << 3) ^ (byte >> 4)) & 0xffff;
  }
  return [crc & 0xff, crc >> 8];
};

/** MFRC522 por SPI con una tarjeta MIFARE: la encuentra, da su UID y la selecciona. No lee ni escribe sus bloques. */
class Rc522 {
  constructor(board, { pins }) { Object.assign(this, { board, pins, uid: [0xde, 0xad, 0xbe, 0xef], card: false }); this.blank(); }
  /** Una MIFARE Classic de 1K de fábrica: 64 bloques de 16 bytes y las dos claves de cada sector a FF. */
  blank() {
    this.blocks = Array.from({ length: 64 }, (_, n) => (n % 4 === 3 ? [255, 255, 255, 255, 255, 255, 0xff, 0x07, 0x80, 0x69, 255, 255, 255, 255, 255, 255] : new Array(16).fill(0)));
    this.written = new Set();
    this.auth = this.pending = null; // Sector abierto con su clave, y bloque que espera sus datos
  }
  get keeps() { return true; }
  start() { this.reset(); this.halted = false; this.open = null; this.auth = this.pending = null; }
  reset() { this.regs = new Uint8Array(64); this.regs[0x37] = 0x92; this.regs[0x01] = 0x20; this.regs[0x14] = 0x80; this.fifo = []; }
  sense({ card, uid }) {
    if (card && !this.card) { this.halted = false; this.auth = this.pending = null; this.regs[0x08] &= ~0x08; } // Al volver a acercarla empieza de cero
    if (uid.join() !== this.uid.join()) this.blank(); // Otro número es otra tarjeta
    this.card = card;
    this.uid = uid;
  }
  /** Al soltar CS se acaba el envío. */
  port() { if (this.pins.SDA && this.board.mode(this.pins.SDA) !== "low") this.open = null; }
  get pin() { return this.port; }
  wired() {
    const want = this.board.boardKind === "mega" ? ["D51", "D50", "D52"] : ["D11", "D12", "D13"];
    return ["MOSI", "MISO", "SCK"].every((name, i) => this.pins[name] === want[i]);
  }
  spi(byte) {
    if (!this.pins.SDA || this.board.mode(this.pins.SDA) !== "low" || !this.wired()) return undefined;
    if (this.open === null) { this.open = byte; return 0; }
    const reg = (this.open >> 1) & 0x3f;
    if (this.open & 0x80) { // Leer: cada byte que llega pide el siguiente registro
      const value = this.get(reg);
      this.open = byte || this.open;
      return value;
    }
    this.put(reg, byte);
    return 0;
  }
  get(reg) {
    if (reg === 0x09) return this.fifo.shift() ?? 0;
    if (reg === 0x0a) return this.fifo.length;
    return this.regs[reg];
  }
  put(reg, value) {
    const regs = this.regs;
    if (reg === 0x09) { if (this.fifo.length < 64) this.fifo.push(value); return; }
    if (reg === 0x0a) { if (value & 0x80) this.fifo = []; return; }
    if (reg === 0x04 || reg === 0x05) { if (value & 0x80) regs[reg] |= value & 0x7f; else regs[reg] &= ~value; return; }
    regs[reg] = value;
    if (reg === 0x01) {
      const order = value & 0x0f;
      if (order === 0x0f) this.reset();
      else if (order === 0x0e) this.authenticate();
      else if (order === 0x03) { const [low, high] = crcA(this.fifo); this.fifo = []; regs[0x22] = low; regs[0x21] = high; regs[0x05] |= 0x04; }
    } else if (reg === 0x0d && value & 0x80 && (regs[0x01] & 0x0f) === 0x0c) this.send();
  }
  /** Manda lo que hay en la cola a la tarjeta y deja en ella lo que conteste. */
  send() {
    const out = this.fifo, back = this.answer(out, this.regs[0x0d] & 7);
    this.fifo = back ?? [];
    this.regs[0x06] = 0;
    this.regs[0x0c] &= ~7;
    if (back?.length === 1) this.regs[0x0c] |= 4; // El sí y el no de la tarjeta son de 4 bits
    this.regs[0x04] |= back ? 0x30 : 0x01; // Recibido, o se acabó el tiempo
  }
  /** MFAuthent: en la cola van la orden (60 clave A, 61 clave B), el bloque, los 6 bytes de la clave y el número de la tarjeta. */
  authenticate() {
    const [order, block, ...rest] = this.fifo, key = rest.slice(0, 6), uid = rest.slice(6, 10);
    this.fifo = [];
    const trailer = this.blocks[(block | 3) % 64], stored = order === 0x61 ? trailer.slice(10) : trailer.slice(0, 6);
    const good = this.card && !this.halted && block < 64 && (order === 0x60 || order === 0x61) && key.join() === stored.join() && uid.join() === this.uid.slice(-4).join();
    this.auth = good ? block >> 2 : null;
    if (good) { this.regs[0x08] |= 0x08; this.regs[0x04] |= 0x10; this.regs[0x01] &= 0xf0; }
    else this.regs[0x04] |= 0x01;
  }
  /** El bloque `n` como lo ve quien lee: la clave A nunca sale. */
  block(n) {
    if (n === 0) return [...this.uid, this.uid.reduce((a, b) => a ^ b, 0), 0x08, 0x04, 0x00, 0, 0, 0, 0, 0, 0, 0, 0].slice(0, 16);
    return n % 4 === 3 ? [0, 0, 0, 0, 0, 0, ...this.blocks[n].slice(6)] : [...this.blocks[n]];
  }
  report() { return this.written.size ? { written: Object.fromEntries([...this.written].map((n) => [n, this.blocks[n].map((b) => b.toString(16).padStart(2, "0")).join(" ")])) } : {}; }
  answer(out, loose) {
    if (!this.card || !(this.regs[0x14] & 3)) return null; // Sin tarjeta, o con la antena apagada
    const [order, second] = out, check = this.uid.reduce((a, b) => a ^ b, 0);
    if (loose === 7 && (order === 0x26 || order === 0x52)) {
      if (this.halted && order === 0x26) return null;
      this.halted = false;
      return [0x04, 0x00];
    }
    if (this.halted) return null;
    const open = (n) => this.regs[0x08] & 0x08 && n < 64 && this.auth === n >> 2;
    if (this.pending !== null) { // Segunda mitad de una escritura: los 16 bytes y su CRC
      const n = this.pending;
      this.pending = null;
      if (out.length !== 18 || crcA(out.slice(0, 16)).join() !== out.slice(16).join()) return [0x00];
      this.blocks[n] = out.slice(0, 16);
      this.written.add(n);
      return [0x0a];
    }
    if (order === 0x30 && out.length === 4) { // Leer un bloque
      if (!open(second)) return [0x04];
      const data = this.block(second);
      return [...data, ...crcA(data)];
    }
    if (order === 0xa0 && out.length === 4) { // Escribir: primero se dice dónde. El bloque 0 es de fábrica
      if (!open(second) || second === 0) return [0x04];
      this.pending = second;
      return [0x0a];
    }
    if (order === 0x93 && second === 0x20) return [...this.uid, check];
    if (order === 0x93 && second === 0x70 && this.uid.every((b, i) => out[2 + i] === b)) return [0x08, ...crcA([0x08])];
    if (order === 0x50) this.halted = true;
    return null;
  }
}

/** Receptor infrarrojo de 38 kHz: en reposo da un 1; una tecla del mando sale como trama NEC, con la marca en bajo. */
class IrRemote {
  constructor(board, { pins }) { Object.assign(this, { board, pin_: pins.S, last: -1 }); }
  get keeps() { return true; }
  start() { if (this.pin_) this.board.setPin(this.pin_, 1); }
  sense({ key, address }) {
    if (key >= 0 && key !== this.last && this.pin_) this.send(address & 255, key & 255);
    this.last = key;
  }
  send(address, key) {
    let at = 1000;
    const mark = (low, high) => {
      this.board.after(at, () => this.board.setPin(this.pin_, 0));
      this.board.after(at + low, () => this.board.setPin(this.pin_, 1));
      at += low + high;
    };
    mark(9000, 4500);
    for (const byte of [address, address ^ 255, key, key ^ 255]) for (let bit = 0; bit < 8; bit++) mark(560, (byte >> bit) & 1 ? 1690 : 560);
    mark(560, 0);
  }
}

/** PCA9685: 16 salidas PWM de 12 bits por I2C. Cuenta el ancho en µs de las que están encendidas. */
class Pca9685 extends Chip {
  boot() { this.regs.fill(0); this.regs[0x00] = 0x11; this.regs[0xfe] = 0x1e; }
  report() {
    if (this.regs[0x00] & 0x10) return { pwm: {} }; // Dormido: el oscilador está parado
    const period = ((this.regs[0xfe] + 1) * 4096) / 25, pwm = {};
    for (let n = 0; n < 16; n++) {
      const [onL, onH, offL, offH] = this.regs.slice(0x06 + 4 * n, 0x0a + 4 * n);
      if (offH & 0x10) continue;
      const ticks = onH & 0x10 ? 4096 : ((offL | ((offH & 15) << 8)) - (onL | ((onH & 15) << 8)) + 4096) % 4096;
      if (ticks) pwm[n] = Math.round((ticks * period) / 4096 * 10) / 10;
    }
    return { pwm };
  }
}

/** PN532 por I2C, con las tramas de verdad. La tarjeta es la misma MIFARE Classic de 1K que la del RC522. */
class Pn532 {
  constructor(board, { address }) { Object.assign(this, { board, address, tag: new Rc522(board, { pins: {} }), queue: [], got: [], at: 0 }); this.tag.reset(); }
  get keeps() { return true; }
  start() { this.queue = []; this.got = []; this.at = 0; this.tag.auth = null; }
  sense({ card, uid }) { this.tag.sense({ card, uid }); }
  write(byte) { this.got.push(byte); return true; }
  read() {
    const at = this.at++;
    if (at === 0) return this.queue.length ? 1 : 0;
    return this.queue[0]?.[at - 1] ?? 0;
  }
  stop() {
    if (this.at > 1) this.queue.shift();
    this.at = 0;
    const got = this.got, start = got.indexOf(0xff);
    this.got = [];
    if (start < 0 || got[start + 3] !== 0xd4) return;
    const [order, ...data] = got.slice(start + 4, start + 3 + got[start + 1]);
    this.queue = [[0, 0, 255, 0, 255, 0]];
    const back = this.answer(order, data);
    if (!back) return;
    const body = [0xd5, order + 1, ...back], sum = body.reduce((a, b) => a + b, 0);
    this.queue.push([0, 0, 255, body.length, (256 - body.length) & 255, ...body, (256 - (sum & 255)) & 255, 0]);
  }
  answer(order, data) {
    const tag = this.tag;
    if (order === 0x02) return [0x32, 0x01, 0x06, 0x07]; // PN532, firmware 1.6
    if (order === 0x14 || order === 0x32) return [];
    if (order === 0x4a) return tag.card ? [1, 1, 0x00, 0x04, 0x08, tag.uid.length, ...tag.uid] : null; // Sin tarjeta no contesta
    if (order !== 0x40 || !tag.card) return [0x01];
    const [, what, block, ...rest] = data;
    if (what === 0x60 || what === 0x61) {
      const trailer = tag.blocks[(block | 3) % 64], key = what === 0x61 ? trailer.slice(10) : trailer.slice(0, 6);
      tag.auth = block < 64 && rest.slice(0, 6).join() === key.join() && rest.slice(6, 10).join() === tag.uid.join() ? block >> 2 : null;
      return [tag.auth === null ? 0x14 : 0];
    }
    if (block >= 64 || tag.auth !== block >> 2) return [0x14];
    if (what === 0x30) return [0, ...tag.block(block)];
    if (what === 0xa0 && block !== 0 && rest.length >= 16) { tag.blocks[block] = rest.slice(0, 16); tag.written.add(block); return [0]; }
    return [0x01];
  }
  report() { return this.tag.report(); }
}

/** nRF24L01+ por SPI: registros, colas de envío y recepción de 32 bytes, y al otro lado una radio que contesta (`peer`). */
class Nrf24 {
  constructor(board, { pins }) { Object.assign(this, { board, pins, sent: [], text: "", peer: true }); this.reset(); }
  get keeps() { return true; }
  reset() {
    this.regs = Array.from({ length: 32 }, () => [0]);
    for (const [reg, value] of [[0, 8], [1, 0x3f], [2, 3], [3, 3], [4, 3], [5, 2], [6, 0x0e], [0x17, 0x11]]) this.regs[reg] = [value];
    this.open = null; this.data = []; this.inbox = []; this.flags = 0;
  }
  start() { this.open = null; this.data = []; }
  sense({ text, peer }) {
    this.peer = peer;
    if (text !== this.text) {
      this.text = text;
      this.waiting = text || null;
    }
  }
  get listening() { return (this.regs[0][0] & 3) === 3; }
  deliver() {
    if (!this.waiting || !this.listening || this.inbox.length >= 3) return;
    const bytes = [...Buffer.from(this.waiting)].slice(0, 32);
    this.inbox.push([...bytes, ...new Array(32 - bytes.length).fill(0)]);
    this.flags |= 0x40;
    this.waiting = null;
  }
  get status() { return this.flags | (this.inbox.length ? 0x02 : 0x0e); }
  /** Al soltar CSN se acaba la orden. */
  port() {
    if (!this.pins.CSN || this.board.mode(this.pins.CSN) === "low" || this.open === null) return;
    if (this.open === 0xa0 || this.open === 0xb0) {
      if (this.peer) { this.sent.push(Buffer.from(this.data).toString("utf8").replace(/\0+$/, "")); this.sent = this.sent.slice(-16); this.flags |= 0x20; }
      else this.flags |= 0x10; // Nadie contesta: se acaban los reintentos
    } else if (this.open === 0x61 && this.data.length) this.inbox.shift();
    this.open = null;
  }
  get pin() { return this.port; }
  wired() {
    const want = this.board.boardKind === "mega" ? ["D51", "D50", "D52"] : ["D11", "D12", "D13"];
    return ["MOSI", "MISO", "SCK"].every((name, i) => this.pins[name] === want[i]);
  }
  spi(byte) {
    if (!this.pins.CSN || this.board.mode(this.pins.CSN) !== "low" || !this.wired()) return undefined;
    this.deliver();
    if (this.open === null) {
      this.open = byte; this.data = [];
      const status = this.status;
      if (byte === 0xe1) this.flags &= ~0x30;
      if (byte === 0xe2) this.inbox = [];
      return status;
    }
    const at = this.data.length, order = this.open;
    this.data.push(byte);
    if (order < 0x20) { // Leer un registro
      if (order === 0x07) return this.status;
      if (order === 0x17) return (this.inbox.length ? 0 : 1) | (this.inbox.length >= 3 ? 2 : 0) | 0x10;
      return this.regs[order][at] ?? 0;
    }
    if (order < 0x40) {
      const reg = order & 31;
      if (reg === 0x07) this.flags &= ~(byte & 0x70);
      else this.regs[reg][at] = byte;
      return 0;
    }
    if (order === 0x61) return this.inbox[0]?.[at] ?? 0;
    if (order === 0x60) return 32;
    return 0;
  }
  report() { return { sent: this.sent }; }
}

export const KINDS = { ir_remote: IrRemote, pca9685: Pca9685, pn532: Pn532, nrf24: Nrf24, uart: Uart, rc522: Rc522, keypad: Keypad, ds18b20: Ds18b20, hx711: Hx711, ssd1306: Ssd1306, tm1637: Tm1637, ws2812: Ws2812, bmp280: Bmp280, sht31: Sht31, ina219: Ina219, tcs34725: Tcs34725, ds3231: Ds3231, vl53l0x: Vl53l0x, quadrature: Quadrature, levels: Levels, contact: Contact, ultrasonic: Ultrasonic, onewire: OneWire, imu: Imu, stream: Stream };

/** Los que hay conectados a una placa. */
export class Devices {
  constructor(board, i2c) { Object.assign(this, { board, i2c, all: new Map() }); }

  connect(plan) {
    for (const [, d] of this.all) if (d.address !== undefined) this.i2c.delete(d.address);
    // Cambiar un ajuste vuelve a conectarlo todo. El que `keeps` sigue siendo el mismo: un encoder no puede perder su cuenta
    const before = this.all, kept = new Set();
    this.all = new Map(Object.entries(plan).map(([id, p]) => {
      const old = before.get(id), key = JSON.stringify(p);
      if (old?.keeps && old.key === key) { kept.add(old); return [id, old]; }
      return [id, Object.assign(new KINDS[p.kind](this.board, p), { key })];
    }));
    for (const [, d] of this.all) if (d.address !== undefined) this.i2c.set(d.address, d);
    this.board.quick = [...this.all.values()].some((d) => d.pin); // Los que contestan a un pulso no pueden enterarse tarde
    for (const [, d] of this.all) if (!kept.has(d)) d.start();
  }
  start() { for (const [, d] of this.all) d.start(); }
  /** Antes de cada tramo, para los que dependen de cómo tiene el programa sus pines. */
  step() { for (const [, d] of this.all) d.apply?.(); }
  sense(data) { for (const [id, x] of Object.entries(data)) this.all.get(id)?.sense(x); }
  /** El programa ha escrito un puerto: también cuando solo cambia el modo de un pin. */
  port() { for (const [, d] of this.all) d.port?.(); }
  spi(byte) {
    for (const [, d] of this.all) { const back = d.spi?.(byte); if (back !== undefined) return back; }
    return 0;
  }
  serial(chunk) { for (const [, d] of this.all) d.serial?.(chunk); }
  pin(pin, level, at) { for (const [, d] of this.all) d.pin?.(pin, level, at); }
  report() {
    const out = {};
    for (const [id, d] of this.all) { const told = d.report?.(); if (told !== undefined) out[id] = told; }
    return out;
  }
}
