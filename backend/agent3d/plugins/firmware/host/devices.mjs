// Los componentes que contestan en microsegundos, junto al emulador. Lo que ven en la escena lo calcula Agent3D cada 5 ms y
// llega por `sense`; aquí solo se pone en los pines en su momento. Los datos de cada chip vienen de su ficha (`spec`).
//   pins   nombre del pin del componente → pin de la placa (los que no van a la placa no salen)

/** Salidas que solo cambian con lo que ve: digitales (0 o 1) y analógicas (milivoltios). */
class Levels {
  constructor(board, { pins, analog = [] }) {
    Object.assign(this, { board, pins, analog: new Set(analog), last: {} });
  }
  sense(data) {
    for (const [name, value] of Object.entries(data)) {
      const pin = this.pins[name];
      if (!pin || this.last[name] === value) continue;
      this.last[name] = value;
      if (this.analog.has(name)) this.board.setAnalog(pin, value);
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

export const KINDS = { levels: Levels, contact: Contact, ultrasonic: Ultrasonic, onewire: OneWire, imu: Imu, stream: Stream };

/** Los que hay conectados a una placa. */
export class Devices {
  constructor(board, i2c) { Object.assign(this, { board, i2c, all: new Map() }); }

  connect(plan) {
    for (const [, d] of this.all) if (d.address !== undefined) this.i2c.delete(d.address);
    this.all = new Map(Object.entries(plan).map(([id, p]) => [id, new KINDS[p.kind](this.board, p)]));
    for (const [, d] of this.all) if (d.address !== undefined) this.i2c.set(d.address, d);
    this.board.quick = [...this.all.values()].some((d) => d.pin); // Los que contestan a un pulso no pueden enterarse tarde
    this.start();
  }
  start() { for (const [, d] of this.all) d.start(); }
  /** Antes de cada tramo, para los que dependen de cómo tiene el programa sus pines. */
  step() { for (const [, d] of this.all) d.apply?.(); }
  sense(data) { for (const [id, x] of Object.entries(data)) this.all.get(id)?.sense(x); }
  pin(pin, level, at) { for (const [, d] of this.all) d.pin?.(pin, level, at); }
  report() {
    const out = {};
    for (const [id, d] of this.all) if (d.report) out[id] = d.report();
    return out;
  }
}
