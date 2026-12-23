// BORRADOR de la E-2, sin probar y sin conectar: ningún archivo lo usa todavía.
// Lo que hay conectado a la placa: componentes, tensiones y corrientes. Corre junto al emulador porque un sensor contesta en
// microsegundos. No conoce ningún componente: cada uno trae su `device.mjs` y se le prestan señales, reloj, I2C y elementos
// eléctricos sencillos (resistencia con fuente en serie y diodo), que se resuelven por nudos cada vez que algo cambia.
// Es corriente continua con tensiones nominales. No es SPICE: ni condensadores ni bobinas, salvo los que imite un componente.

const LEAK = 1e-9; // S a masa en cada nudo: lo que queda suelto acaba en 0 V
const PIN_OHMS = 25; // salida de un pin de la placa
const PULLUP_OHMS = 35_000;
const HIGH = 0.6, LOW = 0.3; // umbrales, en partes de la tensión de trabajo
const MAX_EVENTS = 50; // por componente y tramo

class Node {
  constructor(fixed = null) {
    this.fixed = fixed;
    this.v = fixed ?? 0;
    this.links = [];
    this.ears = [];
    this.pins = []; // pines de la placa unidos aquí
    this.island = null;
  }
}

/** Entre dos nudos: corriente de `a` a `b` = (Va − Vb − volts) / ohms. Un diodo solo conduce hacia `b`. */
class Link {
  constructor(circuit, a, b, { ohms = Infinity, volts = 0, diode = false, part = null, gated = false }) {
    Object.assign(this, { circuit, a, b, volts, diode, part, gated, g: 1 / ohms, on: !diode, i: 0, charge: 0, since: circuit.board.now() });
  }

  get live() {
    return this.on && this.g > 0 && (!this.gated || this.part.powered) ? this.g : 0;
  }

  set({ ohms = 1 / this.g, volts = this.volts }) {
    if (1 / ohms === this.g && volts === this.volts) return;
    this.circuit.tally(this);
    this.g = 1 / ohms;
    this.volts = volts;
    this.circuit.touch(this);
  }

  /** Corriente media (A) desde la última vez que se preguntó. */
  mean() {
    this.circuit.tally(this);
    const now = this.circuit.board.now(), span = now - (this.asked ?? this.since0 ?? 0);
    const out = span > 0 ? this.charge / span : this.i;
    this.charge = 0;
    this.asked = now;
    return out;
  }
}

export class Circuit {
  /** @param board interfaz común de placa: now, at, pinState, setPin, setAnalog, i2c, supply */
  constructor(board) {
    this.board = board;
    this.types = new Map();
    this.clear();
  }

  clear() {
    for (const p of this.parts?.values() ?? []) for (const t of p.timers) t.cancel();
    Object.assign(this, { plan: null, nodes: new Map(), parts: new Map(), drivers: new Map(), dirty: new Set(), busy: false });
  }

  /** Vuelve a montarlo desde el principio, con todo como recién encendido. */
  restart() {
    const plan = this.plan;
    this.clear();
    if (plan) this.connect(plan);
  }

  /** Cambia las conexiones sin reiniciar lo que ya estaba. `plan`: {ground, supplies, pins, bus, parts}. */
  connect(plan) {
    const now = this.board.now();
    this.plan = plan;
    for (const [id, part] of this.parts) {
      const next = plan.parts[id];
      if (next && next.type === part.type && JSON.stringify(next.props) === JSON.stringify(part.props)) continue;
      for (const t of part.timers) t.cancel();
      this.parts.delete(id);
    }
    const before = this.nodes;
    this.nodes = new Map();
    const node = (net) => this.nodes.get(net) ?? this.nodes.set(net, new Node(plan.supplies[net] ?? null)).get(net);
    for (const [net, volts] of Object.entries(plan.supplies)) this.nodes.set(net, new Node(volts));
    this.ground = node(plan.ground);
    this.drivers.clear();
    for (const [pin, net] of Object.entries(plan.pins)) {
      const n = node(net), link = new Link(this, n, this.ground, {});
      n.pins.push(pin);
      n.links.push(link);
      this.drivers.set(pin, link);
      this.#follow(pin, link);
    }
    for (const [id, spec] of Object.entries(plan.parts)) {
      const part = this.parts.get(id) ?? this.#build(id, spec);
      part.wiring = spec.pins;
      part.at = (pin) => {
        if (!(pin in spec.pins)) throw new Error(`${spec.type} no tiene el pin ${pin}`);
        return node(spec.pins[pin].net);
      };
      for (const link of part.links) {
        link.a = part.at(link.from);
        link.b = part.at(link.to);
        link.a.links.push(link);
        link.b.links.push(link);
        link.since = now;
      }
      for (const ear of part.ears) (ear.node = part.at(ear.pin)).ears.push(ear);
    }
    for (const [net, n] of this.nodes) if (n.fixed === null && before.has(net)) n.v = before.get(net).v;
    this.#islands();
    this.#listenBus();
    for (const n of this.nodes.values()) if (n.fixed === null) this.dirty.add(n.island);
    this.settle();
    for (const part of this.parts.values()) this.#checkPower(part);
    this.settle();
  }

  #build(id, spec) {
    const part = { id, type: spec.type, props: spec.props, links: [], ears: [], buses: [], timers: new Set(), powered: false, events: [], last: "" };
    const needs = Object.entries(spec.pins).filter(([, p]) => p.role === "power" && p.min !== undefined);
    const ground = Object.entries(spec.pins).find(([, p]) => p.role === "ground")?.[0];
    part.supply = needs.length && ground ? { plus: needs[0][0], minus: ground, min: needs[0][1].min, max: needs[0][1].max } : null;
    if (!part.supply) part.powered = true;
    this.parts.set(id, part);
    const wire = (from, to, options) => {
      const link = new Link(this, null, null, { ...options, part });
      Object.assign(link, { from, to, since0: this.board.now() });
      part.links.push(link);
      return link;
    };
    if (part.supply) part.load = wire(part.supply.plus, part.supply.minus, { ohms: 5 / ((spec.spec.idle_mA ?? 1) / 1000) });
    const io = {
      now: () => this.board.now(),
      powered: () => part.powered,
      /** Llama a `fn` en ese instante exacto (µs desde el arranque). */
      at: (us, fn) => {
        const timer = this.board.at(us, () => (part.timers.delete(timer), fn(), this.settle()));
        part.timers.add(timer);
        return { cancel: () => (timer.cancel(), part.timers.delete(timer)) };
      },
      /** Avisa de cada flanco de un pin, con su instante. */
      on: (pin, fn) => part.ears.push({ part, pin, fn, level: null }),
      volts: (pin, ref) => part.at(pin).v - (ref ? part.at(ref).v : part.supply ? part.at(part.supply.minus).v : 0),
      /** Resistencia, con una fuente en serie si se da `volts`. */
      link: (a, b, options = {}) => wire(a, b, options),
      diode: (a, b, { volts, ohms }) => wire(a, b, { ohms, volts, diode: true }),
      /** Salida digital del componente. Sin corriente no manda. */
      out: (pin, ohms = 40) => {
        const link = wire(pin, part.supply.minus, { gated: true });
        return {
          high: (volts = part.at(part.supply.plus).v - part.at(part.supply.minus).v) => link.set({ ohms, volts }),
          low: () => link.set({ ohms, volts: 0 }),
          release: () => link.set({ ohms: Infinity }),
        };
      },
      /** Consumo del componente en este momento, mA. */
      load: (mA) => part.load.set({ ohms: 5 / Math.max(mA / 1000, 1e-6) }),
      i2c: (address, handler) => part.buses.push({ address, handler }),
      /** Algo que pasó y que conviene contar a quien lea luego. */
      event: (what) => part.events.length < MAX_EVENTS && part.events.push(what),
      /** Cuánto cambia la corriente de un elemento con la tensión de su fuente, S. */
      slope: (link) => this.#slope(link),
    };
    part.device = this.types.get(spec.type)?.(io, spec.props, spec.spec) ?? {};
    return part;
  }

  // --- Lo que cambia ---------------------------------------------------------------------------

  /** Un pin de la placa cambió de estado. */
  pin(pin) {
    const link = this.drivers.get(pin);
    if (link && this.#follow(pin, link)) this.settle();
  }

  #follow(pin, link) {
    const state = this.board.pinState(pin), top = this.board.volts;
    const [ohms, volts] = state === "high" ? [PIN_OHMS, top] : state === "low" ? [PIN_OHMS, 0] : state === "pullup" ? [PULLUP_OHMS, top] : [Infinity, 0];
    if (1 / ohms === link.g && volts === link.volts) return false;
    link.set({ ohms, volts });
    return true;
  }

  sense(id, data) {
    this.parts.get(id)?.device.sense?.(data);
  }

  touch(link) {
    for (const n of [link.a, link.b]) if (n?.island) this.dirty.add(n.island);
  }

  tally(link) {
    const now = this.board.now();
    link.charge += link.i * (now - link.since);
    link.since = now;
  }

  // --- Resolver --------------------------------------------------------------------------------

  /** Grupos de nudos que se influyen. Los de tensión fija los separan. */
  #islands() {
    for (const start of this.nodes.values()) {
      if (start.island || start.fixed !== null) continue;
      const island = { nodes: [], links: new Set() }, queue = [start];
      start.island = island;
      while (queue.length) {
        const n = queue.pop();
        island.nodes.push(n);
        for (const link of n.links) {
          island.links.add(link);
          for (const m of [link.a, link.b]) if (m.fixed === null && !m.island) ((m.island = island), queue.push(m));
        }
      }
      island.nodes.forEach((n, i) => (n.k = i));
      island.links = [...island.links];
    }
  }

  settle() {
    if (this.busy) return;
    this.busy = true;
    try {
      for (let round = 0; this.dirty.size; round++) {
        if (round > 500) throw new Error("Las conexiones no se estabilizan: puede haber una salida que se contradice a sí misma.");
        const islands = [...this.dirty];
        this.dirty.clear();
        for (const island of islands) this.#solve(island);
        for (const island of islands) this.#tell(island);
      }
    } finally {
      this.busy = false;
    }
  }

  #solve(island) {
    for (const link of island.links) this.tally(link);
    for (let tries = 0; ; tries++) {
      voltages(island);
      // Un diodo que se contradice cambia de estado; de uno en uno, el peor primero, para no dar vueltas.
      let worst = null, by = 1e-9;
      for (const link of island.links) {
        if (!link.diode) continue;
        const excess = link.a.v - link.b.v - link.volts;
        const wrong = link.on ? -excess : excess;
        if (wrong > by) [worst, by] = [link, wrong];
      }
      if (!worst || tries > 60) break;
      worst.on = !worst.on;
    }
    for (const link of island.links) link.i = link.live * (link.a.v - link.b.v - link.volts);
  }

  #slope(link) {
    const island = link.a.island ?? link.b.island;
    if (!island || !link.live) return link.live;
    const { volts } = link, before = island.nodes.map((n) => n.v), step = 1e-3;
    link.volts = volts + step;
    voltages(island);
    const change = link.live * (link.a.v - link.b.v - link.volts) - link.i;
    link.volts = volts;
    island.nodes.forEach((n, i) => (n.v = before[i]));
    return Math.max(0, -change / step);
  }

  #tell(island) {
    const top = this.board.volts;
    for (const n of island.nodes) {
      if (n.pins.length) {
        if (n.links.some((l) => l.live)) {
          const level = n.v > HIGH * top ? 1 : n.v < LOW * top ? 0 : null;
          if (level !== null && level !== n.level) {
            n.level = level;
            for (const pin of n.pins) this.board.setPin(pin, level);
          }
        }
        for (const pin of n.pins) this.board.setAnalog(pin, Math.max(0, n.v) * 1000);
      }
    }
    for (const part of new Set(island.links.map((l) => l.part))) if (part?.supply) this.#checkPower(part);
    for (const n of island.nodes) this.#hear(n);
  }

  #hear(n) {
    for (const ear of n.ears) {
      const { part } = ear, high = part.supply ? part.at(part.supply.plus).v : this.board.volts, low = part.supply ? part.at(part.supply.minus).v : 0;
      if (!part.powered || !n.links.some((l) => l.live)) continue;
      const share = (n.v - low) / Math.max(high - low, 0.1), level = share > HIGH ? 1 : share < LOW ? 0 : ear.level;
      if (level === ear.level) continue;
      const first = ear.level === null;
      ear.level = level;
      if (!first || level) ear.fn(level, this.board.now());
    }
  }

  #checkPower(part) {
    if (!part.supply) return;
    const { plus, minus, min, max } = part.supply, v = part.at(plus).v - part.at(minus).v;
    const on = v >= min - 0.01 && v <= max + 0.01;
    part.feed = v;
    if (on === part.powered) return;
    part.powered = on;
    if (!on) {
      for (const t of part.timers) t.cancel();
      part.timers.clear();
      for (const ear of part.ears) ear.level = null;
    }
    for (const link of part.links) if (link.gated) this.touch(link);
    part.device.power?.(on);
    this.#listenBus();
    if (on) for (const ear of part.ears) this.#hear(ear.node);
  }

  /** Quién contesta en el I2C de la placa: con corriente, y SDA y SCL en su sitio. */
  #listenBus() {
    const { bus } = this.plan, { i2c } = this.board;
    i2c.clear();
    for (const part of this.parts.values()) {
      if (!part.powered || !part.buses.length || !part.wiring) continue;
      const net = (kind) => Object.values(part.wiring).find((p) => p.bus === kind)?.net;
      if (net("sda") !== bus.sda || net("scl") !== bus.scl) continue;
      for (const { address, handler } of part.buses) if (!i2c.has(address)) i2c.set(address, handler);
    }
  }

  // --- Lo que se cuenta ------------------------------------------------------------------------

  /** Estado de cada componente que haya cambiado, y lo que le pasó. */
  report() {
    const out = {};
    for (const [id, part] of this.parts) {
      const state = { powered: part.powered, ...part.device.report?.() };
      if (part.supply && !part.powered) state.volts = Math.round((part.feed ?? 0) * 100) / 100;
      const text = JSON.stringify(state);
      if (text !== part.last) out[id] = { state };
      part.last = text;
      if (part.events.length) (out[id] ??= {}).events = part.events.splice(0);
    }
    return out;
  }
}

/** Tensiones de los nudos de un grupo, por eliminación de Gauss. Casi siempre son uno, dos o tres nudos. */
function voltages({ nodes, links }) {
  const n = nodes.length;
  if (n === 1) {
    let g = LEAK, i = 0;
    const [node] = nodes;
    for (const l of links) {
      const y = l.live;
      if (!y || l.a === l.b) continue;
      g += y;
      i += l.a === node ? y * (l.b.v + l.volts) : y * (l.a.v - l.volts);
    }
    node.v = i / g;
    return;
  }
  const m = Array.from({ length: n }, (_, k) => { const row = new Float64Array(n + 1); row[k] = LEAK; return row; });
  for (const l of links) {
    const y = l.live;
    if (!y || l.a === l.b) continue;
    const { a, b } = l;
    if (a.fixed === null) {
      m[a.k][a.k] += y;
      m[a.k][n] += y * l.volts;
      if (b.fixed === null) m[a.k][b.k] -= y;
      else m[a.k][n] += y * b.v;
    }
    if (b.fixed === null) {
      m[b.k][b.k] += y;
      m[b.k][n] -= y * l.volts;
      if (a.fixed === null) m[b.k][a.k] -= y;
      else m[b.k][n] += y * a.v;
    }
  }
  for (let c = 0; c < n; c++) {
    let p = c;
    for (let r = c + 1; r < n; r++) if (Math.abs(m[r][c]) > Math.abs(m[p][c])) p = r;
    [m[c], m[p]] = [m[p], m[c]];
    for (let r = c + 1; r < n; r++) {
      const f = m[r][c] / m[c][c];
      if (f) for (let k = c; k <= n; k++) m[r][k] -= f * m[c][k];
    }
  }
  for (let r = n - 1; r >= 0; r--) {
    let v = m[r][n];
    for (let k = r + 1; k < n; k++) v -= m[r][k] * nodes[k].v;
    nodes[r].v = v / m[r][r];
  }
}
