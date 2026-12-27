// El Wi-Fi de una ESP32 emulada: una red inventada que solo existe aquí dentro. `esp-emu` hace de punto de acceso y de router (su NAT);
// las conexiones que abre Agent3D entran por ahí, y a todo lo que el programa quiera abrir hacia fuera se le dice que no.
import fs from "node:fs";
import { Phone } from "./phone.mjs";

export const WIFI = JSON.parse(fs.readFileSync(new URL("./wifi.json", import.meta.url), "utf8"));
const EVERY_US = 1000, PROBE_US = 300_000, MAX_REFUSED = 8;
const [OPEN, DATA, CLOSE, UDP] = [1, 2, 3, 4];

export class Radio {
  constructor(emu) {
    this.emu = emu;
    this.flows = new Map(); // conexión del emulador → la nuestra
    this.back = new Map();
    this.refused = new Set();
    this.events = [];
    this.ble = new Phone(emu, this.events);
    this.fresh();
    emu.set_wifi_config(WIFI.ssid, WIFI.password);
    emu.net_enable(true);
  }

  /** La placa arranca de nuevo: sus conexiones se han perdido. */
  fresh() {
    this.online = false;
    this.told = "";
    this.probes = new Set();
    this.seen = this.probed = 0;
    for (const mine of this.flows.values()) this.events.push([mine, "end", ""]);
    this.flows.clear();
    this.back.clear();
    this.ble.fresh();
  }

  order({ open = [], send = [], close = [] }) {
    for (const [mine, port] of open) {
      try {
        const id = this.emu.net_tcp_connect(port);
        this.emu.net_tcp_opened(id, true); // Sin esto el emulador se guarda lo que contesta el programa
        this.flows.set(id, mine);
        this.back.set(mine, id);
      } catch { this.events.push([mine, "end", ""]); }
    }
    for (const [mine, data] of send) if (this.back.has(mine)) this.emu.net_tcp_send(this.back.get(mine), Buffer.from(data, "base64"));
    for (const mine of close) if (this.back.has(mine)) { const id = this.back.get(mine); this.emu.net_tcp_close(id, true); this.#forget(id); }
  }

  /** De vez en cuando, lo que ha pasado en la red. `now` en µs. */
  step(now) {
    if (now - this.seen < EVERY_US) return;
    this.seen = now;
    this.ble.step(now);
    if (!this.online && now - this.probed > PROBE_US) {
      this.probed = now;
      // Llamar a un puerto donde no hay nadie: en cuanto el programa tiene dirección, su red contesta que no
      try { const id = this.emu.net_tcp_connect(WIFI.probe); this.emu.net_tcp_opened(id, true); this.probes.add(id); } catch { /* aún no se ha unido */ }
    }
    const all = Buffer.from(this.emu.net_event_drain());
    for (let i = 0; i < all.length; ) {
      const size = all.readUInt32LE(i), type = all[i + 4], body = all.subarray(i + 5, i + 4 + size);
      i += 4 + size;
      if (type === OPEN) { this.#no(body.subarray(4, 8), body.readUInt16LE(8)); this.emu.net_tcp_opened(body.readUInt32LE(0), false); }
      else if (type === UDP) this.#no(body.subarray(2, 6), body.readUInt16LE(6));
      else if (type === DATA) { const mine = this.flows.get(body.readUInt32LE(0)); if (mine !== undefined) this.events.push([mine, "data", body.subarray(4).toString("base64")]); }
      else if (type === CLOSE) {
        const id = body.readUInt32LE(0), mine = this.flows.get(id);
        if (this.probes.delete(id)) this.online = true;
        if (mine !== undefined) { this.events.push([mine, "end", ""]); this.#forget(id); }
      }
    }
  }

  #no(ip, port) { if (this.refused.size < MAX_REFUSED && port !== 67) this.refused.add(`${ip.join(".")}:${port}`); }

  #forget(id) { this.back.delete(this.flows.get(id)); this.flows.delete(id); }

  /** Lo nuevo desde la última vez, o nada. */
  report() {
    const state = { online: this.online, refused: [...this.refused], ...this.ble.state() }, text = JSON.stringify(state);
    if (text === this.told && !this.events.length) return undefined;
    this.told = text;
    return { ...state, events: this.events.splice(0) };
  }
}
