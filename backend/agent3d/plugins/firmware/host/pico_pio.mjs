// Las máquinas de estados (PIO) de la Pico, en hora. rp2040js las corre con el reloj del ordenador, sin relación con el del chip, y la
// biblioteca Servo mide con ellas sus pulsos. Aquí cada una va a su ritmo, y las esperas que solo descuentan se saltan de golpe.
const IRQ = 4; // WaitType.IRQ de rp2040js: el aviso de otra máquina, que hay que ir a mirar. Las demás esperas avisan solas

export class PioClock {
  constructor(chip) {
    Object.assign(this, { chip, next: Infinity });
    for (const pio of chip.pio) {
      pio.run = () => {};
      for (const m of pio.machines) m.at = 0;
      for (const name of ["readUint32", "writeUint32"]) {
        const own = pio[name].bind(pio);
        pio[name] = (...args) => { this.sync(); const out = own(...args); this.look(); return out; };
      }
    }
  }

  /** Pone al día las máquinas hasta el instante del chip. */
  sync() {
    if (this.busy) return; // Un pin que mueve una máquina vuelve a entrar aquí
    this.busy = true;
    const now = this.chip.clock.nanos;
    for (const pio of this.chip.pio) {
      if (pio.stopped) { for (const m of pio.machines) m.at = now; continue; }
      for (const m of pio.machines) if (m.enabled) this.#run(pio, m, now); else m.at = now;
    }
    this.busy = false;
  }

  /** Cuándo hará algo la primera: hasta entonces el chip puede seguir solo. */
  look() {
    this.next = Infinity;
    for (const pio of this.chip.pio) {
      if (pio.stopped) continue;
      for (const m of pio.machines) {
        if (!m.enabled) continue;
        const each = this.#each(m), when = m.waiting ? (m.waitType === IRQ ? m.at + 1000 : Infinity) : m.at + Math.max(each, calm(pio, m).cycles * each);
        if (when < this.next) this.next = when;
      }
    }
  }

  #each(m) { return ((m.clockDivInt || 65536) + m.clockDivFrac / 256) * (1e9 / this.chip.clkSys); }

  #run(pio, m, now) {
    const each = this.#each(m);
    while (m.enabled && m.at + each <= now + 1e-6) {
      if (m.waiting) {
        const was = m.cycles;
        m.checkWait();
        if (m.waiting) { m.at = now; return; }
        m.at += Math.max(0, m.cycles - was) * each;
        continue;
      }
      const rest = calm(pio, m), turns = Math.min(rest.turns, Math.floor((now - m.at) / each / rest.cost));
      if (turns > 0) {
        if (rest.name) m[rest.name] = (m[rest.name] - turns) >>> 0;
        m.cycles += turns * rest.cost;
        m.at += turns * rest.cost * each;
        continue;
      }
      const was = m.cycles;
      m.step();
      m.at += Math.max(1, m.cycles - was) * each;
      pio.checkChangedPins();
    }
  }
}

const NONE = { turns: 0, cost: 1, cycles: 0, name: null };

/** Si la máquina está en un bucle que solo descuenta X o Y, cuántas vueltas dará sin que cambie nada más. */
function calm(pio, m) {
  const start = m.pc, x0 = m.x >>> 0, y0 = m.y >>> 0;
  const sides = m.pinCtrl >>> 29, optional = (m.execCtrl >>> 30) & 1, onDir = (m.execCtrl >>> 29) & 1, base = (m.pinCtrl >>> 10) & 31;
  const bottom = (m.execCtrl >>> 7) & 31, top = (m.execCtrl >>> 12) & 31;
  let x = x0, y = y0, pc = start, cost = 0, same = false;
  for (let i = 0; i < 8; i++) {
    const op = pio.instructions[pc], field = (op >>> 8) & 31, extra = field & ((1 << (5 - sides)) - 1);
    const side = field >>> (5 - sides), held = optional ? side & ((1 << (sides - 1)) - 1) : side, wide = sides - optional;
    if (wide > 0 && (!optional || side >>> (sides - 1))) {
      if (onDir) return NONE;
      for (let b = 0; b < wide; b++) if (((held >>> b) & 1) !== ((pio.pinValues >>> ((base + b) & 31)) & 1)) return NONE;
    }
    cost += 1 + extra;
    let go = false;
    if (op >>> 13 === 0) {
      const how = (op >>> 5) & 7;
      if (how === 0) go = true;
      else if (how === 1) go = x === 0;
      else if (how === 2) { go = x !== 0; x = (x - 1) >>> 0; }
      else if (how === 3) go = y === 0;
      else if (how === 4) { go = y !== 0; y = (y - 1) >>> 0; }
      else if (how === 5) { go = x !== y; same ||= !go; }
      else return NONE;
    } else if ((op & 0xe0ff) !== 0xa042 && (op & 0xe0ff) !== 0xa021) return NONE; // Copiar Y en Y o X en X es no hacer nada
    pc = go ? op & 31 : pc === top ? bottom : (pc + 1) & 31;
    if (pc !== start) continue;
    if (x === x0 && y === y0) return { turns: Infinity, cost, cycles: Infinity, name: null };
    const name = y === y0 && x === x0 - 1 ? "x" : x === x0 && y === y0 - 1 ? "y" : null;
    if (!name || same) return NONE;
    const from = name === "x" ? x0 : y0, other = name === "x" ? y0 : x0, turns = (other < from ? from - other : from) - 1;
    return turns > 0 ? { turns, cost, cycles: turns * cost, name } : NONE;
  }
  return NONE;
}
