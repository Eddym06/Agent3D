// Une el circuito (`solver.mjs`) con las placas emuladas, en el mismo reloj: un ciclo de un Uno es un instante del circuito.
// La placa corre hasta el siguiente suceso del circuito; si antes cambia un pin que va a él, se para ahí y se atiende.
import { Engine, TICK } from "./solver.mjs";

const PER_US = 1e-6 / TICK;
const MODES = { low: 0, high: 1, input: 2, pullup: 3 };

export class Rig {
  /** `pins`: placa → {pin: {part, node}}. `ask`: {volts: [nudos], mean: [piezas], amps: [piezas], look: {volts, amps, mean, watts}}. `old`: de quién se conserva la carga de los condensadores. */
  constructor(seats, order, old) {
    Object.assign(this, { seats, order, base: Math.round((order.at ?? 0) * PER_US) });
    for (const s of seats.values()) { s.onPort = null; s.board.analog = null; }
    this.start(old?.engine);
  }

  restart() { this.base = 0; this.start(null); }

  start(old) {
    const { spec, pins, rails = {} } = this.order;
    const parts = spec.parts.map((e) => { const was = old?.byId.get(e.id); return was && was.k === e.k && (e.k === "C" || e.k === "L") ? { ...e, x0: charge(was) } : e; });
    const logic = spec.logic.map((l) => ({ ...l, out: l.out.map((o) => (typeof o === "string" && o[0] === "@" ? this.#ear(o.slice(1)) : o)) }));
    this.engine = new Engine({ ...spec, parts, logic });
    this.links = [];
    for (const [id, list] of Object.entries(pins)) {
      const seat = this.seats.get(id);
      if (!seat) continue;
      const link = { id, seat, zero: null, dirty: false, pins: Object.entries(list).map(([pin, { part, node }]) => ({ pin, part, node, mode: 2 })) };
      const byName = new Map(link.pins.map((p) => [p.pin, p]));
      seat.onPort = () => { for (const p of link.pins) if (MODES[seat.board.mode(p.pin)] !== p.mode) { link.dirty = seat.board.halt = true; return; } };
      seat.board.analog = (pin) => { const p = byName.get(pin); if (!p) return undefined; const v = this.engine.peek(p.node, Math.max(this.engine.now, link.zero + seat.board.cpu.cycles)), full = seat.board.full ?? 5, rail = rails[id] ? this.engine.volts(rails[id]) : full; return (v * full) / Math.max(rail, 1); }; // El conversor compara con su propia alimentación
      this.links.push(link);
    }
    this.last = this.engine.now;
    this.lastLook = this.engine.now;
  }

  #ear(end) {
    const dot = end.indexOf("."), id = end.slice(0, dot), pin = end.slice(dot + 1);
    return (bit) => this.seats.get(id)?.board.setPin(pin, bit);
  }

  #follow(link, t) {
    link.dirty = false;
    for (const p of link.pins) { const mode = link.zero === null ? 2 : MODES[link.seat.board.mode(p.pin)] ?? 2; if (mode !== p.mode) { p.mode = mode; this.engine.setMode(p.part, mode, t); } }
  }

  /** Corre las placas hasta el ciclo `next`, o hasta que una cambie un pin del circuito. */
  #pump(next) {
    let stop = next;
    for (const link of this.links) {
      if (link.zero === null) continue;
      link.seat.board.step(stop - link.zero);
      if (link.dirty) stop = Math.max(this.engine.now, Math.min(stop, link.seat.board.cpu.cycles + link.zero));
    }
    for (const link of this.links) if (link.dirty) this.#follow(link, stop);
    return stop;
  }

  run({ until, boards = {}, set = [], look = false }) {
    const { engine } = this, { ask } = this.order;
    for (const [what, id, value] of set) engine[what](id, value);
    for (const link of this.links) {
      const order = boards[link.id];
      if (!order) { if (link.zero !== null) { link.zero = null; this.#follow(link, engine.now); } continue; }
      if (order.reset) link.seat.reset();
      if (link.zero === null || order.reset) link.zero = Math.round(order.zero * PER_US) - this.base;
      link.seat.prepare(order);
      this.#follow(link, engine.now);
    }
    // Las placas que no van al circuito corren aparte
    const linked = new Set(this.links.map((l) => l.id));
    for (const [id, order] of Object.entries(boards)) if (!linked.has(id)) { const seat = this.seats.get(id); if (order.reset) seat.reset(); seat.prepare(order); seat.board.runUntil(until - order.zero); }
    const begun = performance.now();
    engine.advance(Math.round(until * PER_US) - this.base, (t) => this.#pump(t));
    const reply = { boards: {}, busy: performance.now() - begun, stats: engine.stats };
    for (const id of Object.keys(boards)) reply.boards[id] = this.seats.get(id).report();
    const seconds = Math.max(engine.now - this.last, 1) * TICK;
    this.last = engine.now;
    reply.volts = ask.volts.map((n) => engine.volts(n));
    reply.mean = ask.mean.map((id) => engine.mean(id, seconds));
    reply.amps = ask.amps.map((id) => engine.amps(id));
    if (look) {
      const span = Math.max(engine.now - this.lastLook, 1) * TICK;
      this.lastLook = engine.now;
      reply.look = { volts: ask.look.volts.map((n) => round(engine.volts(n))), mean: ask.look.mean.map((id) => round(engine.mean(id, span))), amps: ask.look.amps.map((id) => round(engine.amps(id))), watts: ask.look.watts.map((id) => round(engine.watts(id, span))) };
    }
    return reply;
  }
}

const round = (x) => Number(x.toPrecision(5));
const charge = (e) => (e.zone && e.state !== undefined ? e.zone.x[e.state] : e.x ?? 0);
