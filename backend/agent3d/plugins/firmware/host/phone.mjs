// El «móvil» que habla por Bluetooth de baja energía con el programa de una ESP32 emulada: ve sus anuncios, se conecta y lee o
// escribe valores. El emulador pone la radio; aquí van los mensajes del protocolo (ATT), que son los de la especificación Bluetooth.
const [SEEN, JOINED, LEFT, SAYS] = [1, 2, 3, 4];
const WAIT_US = 3_000_000;
const HOW = [[2, "read"], [4, "write"], [8, "write"], [16, "notify"], [32, "notify"]];
const WHY = { 1: "ese valor ya no existe", 2: "no deja leerlo", 3: "no deja escribirlo", 5: "pide emparejarse", 8: "pide permiso", 13: "el tamaño no vale", 15: "pide cifrado" };

const uuidOf = (b) => { // Los de 16 bits son la parte variable de uno largo
  const hex = Buffer.from(b).reverse().toString("hex");
  return hex.length === 4 ? hex : hex.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, "$1-$2-$3-$4-$5");
};

export class Phone {
  constructor(emu, events) { Object.assign(this, { emu, events, name: null, busy: null }); emu.ble_scan(true); }

  /** La placa arranca de nuevo. */
  fresh() {
    this.#done({ error: "La placa se ha reiniciado." });
    Object.assign(this, { name: null, address: null, conn: null, values: null, queue: [] });
    this.emu.ble_scan(true);
  }

  state() { return this.name === null ? {} : { ble: this.name }; }

  /** {id, uuid, write} con `write` en hexadecimal; sin uuid, la lista de lo que ofrece. */
  order(list) { this.queue.push(...list); }

  step(now) {
    const all = Buffer.from(this.emu.ble_event_drain());
    for (let i = 0; i < all.length; ) {
      const size = all.readUInt32LE(i), type = all[i + 4], body = all.subarray(i + 5, i + 4 + size);
      i += 4 + size;
      if (type === SEEN) this.#seen(body);
      else if (type === JOINED) this.#advance({ joined: body[8] === 0 ? body.readUInt16LE(0) : null }, now);
      else if (type === LEFT) { this.conn = this.values = null; this.#done({ error: "El programa ha cortado la conexión." }); }
      else if (type === SAYS && body[2] !== 0x1b && body[2] !== 0x1d) this.#advance({ said: body.subarray(2) }, now); // Los avisos que nadie pidió no contestan a nada
    }
    if (!this.busy && this.queue.length) {
      const order = this.queue.shift();
      this.busy = { id: order.id, work: this.#work(order), until: now + WAIT_US };
      this.#advance(undefined, now);
    } else if (this.busy && now > this.busy.until) this.#done({ error: "El programa no contesta por Bluetooth." });
  }

  #seen(body) {
    this.address = Uint8Array.from(body.subarray(0, 6));
    const first = body[9], parts = [body.subarray(10, 10 + first), body.subarray(11 + first, 11 + first + body[10 + first])];
    this.name = "";
    for (const data of parts) for (let i = 0; i < data.length && data[i]; i += data[i] + 1) if (data[i + 1] === 8 || data[i + 1] === 9) this.name = data.subarray(i + 2, i + 1 + data[i]).toString("utf8");
  }

  #advance(what, now) {
    if (!this.busy) return;
    this.busy.until = now + WAIT_US;
    try {
      const { value, done } = this.busy.work.next(what);
      if (done) this.#done(value);
    } catch (error) { this.#done({ error: error.message }); }
  }

  #done(result) { if (this.busy) this.events.push([this.busy.id, "ble", result]); this.busy = null; }

  /** Un mensaje y su respuesta. `null` si dice que no hay nada; los demás errores se cuentan. */
  *#ask(...bytes) {
    this.emu.ble_att_send(this.conn, Uint8Array.from(bytes));
    const { said } = yield;
    if (said[0] !== 1) return said;
    if (said[4] === 10) return null;
    throw new Error(`El programa contesta que no: ${WHY[said[4]] ?? `error ${said[4]}`}.`);
  }

  *#work({ uuid, write }) {
    if (!this.address) throw new Error("La placa no se anuncia por Bluetooth.");
    if (this.conn === null) {
      this.emu.ble_connect(this.address);
      const { joined } = yield;
      if (joined === null) throw new Error("La placa no acepta la conexión.");
      this.conn = joined;
      yield* this.#ask(2, 0xf7, 0); // Mensajes de hasta 247 bytes
    }
    this.values ??= yield* this.#list();
    if (!uuid) return { values: this.values.map(({ handle, ...v }) => v) };
    const value = this.values.find((v) => v.uuid === uuid);
    if (!value) throw new Error(`No ofrece ningún valor ${uuid}.`);
    const at = [value.handle & 255, value.handle >> 8];
    if (write !== undefined && write !== null) { yield* this.#ask(0x12, ...at, ...Buffer.from(write, "hex")); return { written: write }; }
    const said = yield* this.#ask(0x0a, ...at);
    return { value: said ? said.subarray(1).toString("hex") : "" };
  }

  *#list() {
    const out = [];
    for (let from = 1; from <= 0xffff; ) {
      const said = yield* this.#ask(8, from & 255, from >> 8, 0xff, 0xff, 0x03, 0x28); // Las características que tenga, por orden
      if (!said) break;
      for (let i = 2; i + said[1] <= said.length; i += said[1]) {
        const can = [...new Set(HOW.filter(([bit]) => said[i + 2] & bit).map(([, name]) => name))];
        out.push({ uuid: uuidOf(said.subarray(i + 5, i + said[1])), can, handle: said.readUInt16LE(i + 3) });
        from = said.readUInt16LE(i) + 1;
      }
    }
    return out;
  }
}
