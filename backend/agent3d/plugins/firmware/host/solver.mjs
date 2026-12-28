// Motor rápido de circuitos: reduce la red, la parte en zonas y salta de suceso en suceso. Plan en docs/simulacion-pcb.md.
//
// - Los raíles (masa, 5V, 3V3…) cortan la placa en zonas, que solo se hablan por ellos. Cada zona va a su ritmo y la quieta no se calcula.
// - Dentro de una zona, los nudos que solo tienen resistencias se eliminan de forma exacta; si alguien los mira, se recuperan.
// - Diodos y transistores van por tramos rectos. Con los tramos fijos, la zona es x' = A·x + b y se salta con la solución exacta.
//   Cada combinación de tramos se prepara una vez y se guarda; si solo cambia una pieza se retoca la anterior.
// - Los raíles se resuelven aparte, cada pocos µs o cada ms según se muevan, contando con lo que cada zona tira de ellos.
// Es aproximado: tramos en vez de curvas, y un raíl no cambia entre dos encuentros. El juez es ngspice (tests/electronics/test_fast.py).

export const TICK = 62.5e-9; // s: un ciclo de un Arduino a 16 MHz, y el instante más fino de un suceso
const LEAK = 1e-9; // S a masa en cada nudo
const EPS = 1e-6; // V o A que se perdonan antes de cambiar de tramo
const TOP = 14; // el salto más largo son 2^14 ciclos, 1 ms
const STILL = 1e-7; // V o A por ms: por debajo, la zona está quieta
const TELL = 1e-3; // V que tiene que moverse un raíl para avisar a sus zonas
const ROUGH = 48; // cambios de tramo seguidos, casi uno por ciclo, a partir de los que se dan pasos implícitos
const LEAP = 0.3; // V que puede cambiar un condensador en el ciclo en que algo cambia de tramo
const MAX_TOPOLOGIES = 3000;
const HARD = 2; // Ω: una fuente con menos resistencia que esto hace de su nudo un raíl

// --- Piezas por tramos -----------------------------------------------------------------------------
// Cada una da, por tramo, la corriente que entra por cada borne (lineal en las tensiones: `lin`) y hasta dónde vale (`rules`).
// Una regla se incumple si c·v + c0 < 0, y entonces toca el tramo `to`. Con `and`, tienen que incumplirse las dos.

class Curve {
  constructor(v, i) {
    Object.assign(this, { v, i });
    const slope = (j) => (i[j + 1] - i[j]) / (v[j + 1] - v[j]);
    this.seg = v.length < 2 ? [[0, i[0] ?? 0]] : [slope(0), ...v.slice(1).map((_, j) => slope(j)), slope(v.length - 2)].map((g, k) => { const j = Math.min(Math.max(k - 1, 0), v.length - 1); return [g, i[j] - g * v[j]]; });
  }
  find(x) { let k = 0; while (k < this.v.length && x >= this.v[k]) k++; return Math.min(k, this.seg.length - 1); }
}

class Diode {
  constructor({ v, i }) { this.curve = new Curve(v, i); this.mode = this.curve.find(0); }
  lin(m) { const [g, j] = this.curve.seg[m]; return [[g, -g, j], [-g, g, -j]]; }
  rules(m) { const { v } = this.curve, out = []; if (m > 0) out.push({ c: [1, -1], c0: -v[m - 1], to: m - 1 }); if (m < v.length) out.push({ c: [-1, 1], c0: v[m], to: m + 1 }); return out; }
  next(m, v) { return this.curve.find(v[0] - v[1]); }
}

/** Bipolar y optoacoplador: la corriente de la base manda en la del colector hasta que se satura. Bornes: base, su vuelta, colector, emisor. */
class Bipolar {
  constructor({ v, i, s = 1, beta, vsat, rsat }) { Object.assign(this, { curve: new Curve(v, i), s, beta, vsat, g: 1 / rsat }); this.mode = 3 * this.curve.find(0) + 2; }
  lin(m) {
    const { s, g, vsat, beta } = this, [y, j] = this.curve.seg[Math.floor(m / 3)], base = [y, -y, 0, 0, s * j];
    const c = m % 3 === 0 ? base.map((x) => x * beta) : m % 3 === 1 ? [0, 0, g, -g, -s * g * vsat] : [0, 0, 0, 0, 0];
    return [base, base.map((x) => -x), c, c.map((x) => -x)];
  }
  rules(m) {
    const { s, g, vsat, beta, curve } = this, k = Math.floor(m / 3), r = m % 3, [y, j] = curve.seg[k], out = [];
    if (k > 0) out.push({ c: [s, -s, 0, 0], c0: -curve.v[k - 1], to: m - 3 });
    if (k < curve.v.length) out.push({ c: [-s, s, 0, 0], c0: curve.v[k], to: m + 3 });
    const over = { c: [-s * beta * y, s * beta * y, s * g, -s * g], c0: -g * vsat - beta * j }; // lo que admite la saturación menos lo que pide la base
    if (r === 0) out.push({ ...over, to: m + 1 });
    if (r === 1) out.push({ c: over.c.map((x) => -x), c0: -over.c0, to: m - 1 }, { c: [0, 0, s, -s], c0: -vsat, to: m + 1 });
    if (r === 2) out.push({ c: [0, 0, -s, s], c0: vsat, to: m - 1 });
    return out;
  }
  next(m, v) {
    const { s, g, vsat, beta, curve } = this, vb = s * (v[0] - v[1]), vc = s * (v[2] - v[3]), k = curve.find(vb), want = beta * (curve.seg[k][0] * vb + curve.seg[k][1]), can = g * (vc - vsat);
    return 3 * k + (want <= can ? 0 : can < 0 ? 2 : 1);
  }
}

/** MOSFET: cinco tramos según lo que caiga en él. La parábola de verdad va por dentro de tres rectas, y se aparta un 6 % como mucho.
 *  Bornes: puerta, drenador, surtidor. Su diodo va aparte. */
const BITS = [[0, 1], [0.5, 0.25], [1, 0], [0.5, -0.25], [0, -1]]; // [partes de la conductancia, partes de la corriente tope]
class Mosfet {
  /** `kp`: A/V². La conductancia, abierto, depende de cuánto pasa la puerta del umbral `v[1]`: una por tramo. */
  constructor({ v, i, s = 1, kp }) {
    Object.assign(this, { curve: new Curve(v, i), s });
    this.gon = this.curve.seg.map((_, j) => kp * Math.max((j < 2 ? v[1] : j < v.length ? (v[j - 1] + v[j]) / 2 : v[j - 1]) - v[1], 0.01));
    this.mode = 5 * this.curve.find(0) + 2;
  }
  plane(m) { const [a, b] = BITS[m % 5], [y, j] = this.curve.seg[Math.floor(m / 5)], g = a * this.gon[Math.floor(m / 5)]; return [b * y, g, -g - b * y, b * j]; }
  lin(m) { const d = this.plane(m); d[3] *= this.s; return [[0, 0, 0, 0], d, d.map((x) => -x)]; }
  rules(m) {
    const { s, curve } = this, k = Math.floor(m / 5), r = m % 5, mine = this.plane(m), out = [];
    if (k > 0) out.push({ c: [s, 0, -s], c0: -curve.v[k - 1], to: m - 5 });
    if (k < curve.v.length) out.push({ c: [-s, 0, s], c0: curve.v[k], to: m + 5 });
    const less = (to, sign) => { const o = this.plane(to); out.push({ c: [0, 1, 2].map((q) => sign * s * (o[q] - mine[q])), c0: sign * (o[3] - mine[3]), to }); };
    // Con corriente hacia delante manda la recta más baja; hacia atrás, la más alta
    if (r === 2) { less(m - 1, 1); less(m + 1, -1); } else if (r < 2) { less(m + 1, 1); if (r) less(m - 1, 1); } else { less(m - 1, -1); if (r < 4) less(m + 1, -1); }
    return out;
  }
  next(m, v) {
    const vg = this.s * (v[0] - v[2]), k = this.curve.find(vg), most = this.curve.seg[k][0] * vg + this.curve.seg[k][1], i = this.gon[k] * this.s * (v[1] - v[2]), a = Math.abs(i);
    const r = a <= most / 2 ? 0 : a <= 1.5 * most ? 1 : 2;
    return 5 * k + (i >= 0 ? 2 - r : 2 + r);
  }
}

/** Contacto, pin o salida digital: conductancias que elige quien manda desde fuera. Bornes: salida, alto, bajo. */
class Drive {
  constructor({ modes, m = 0 }) { Object.assign(this, { modes, mode: m }); }
  /** Cada tramo es [hacia el alto, hacia el bajo, V que le faltan para llegar al alto, V que se queda por encima del bajo]. */
  lin(m) { const [h, l = 0, dh = 0, dl = 0] = this.modes[m]; return [[h + l, -h, -l, h * dh - l * dl], [-h, h, 0, -h * dh], [-l, 0, l, l * dl]]; }
  rules() { return []; }
  next(m) { return m; }
}

/** Fuente de corriente mandada por una tensión, con tope: las dos mitades de un operacional. Bornes: +, −, salida, alto, bajo. */
class Gain {
  constructor({ gm, off = 0, max }) { Object.assign(this, { gm, off, max, mode: 1 }); }
  lin(m) {
    const { gm, off, max } = this, i = m === 0 ? [0, 0, 0, 0, 0, -max] : m === 3 ? [0, 0, 0, 0, 0, max] : [gm, -gm, 0, 0, 0, gm * off];
    const none = [0, 0, 0, 0, 0, 0], out = i.map((x) => -x); // sale por la salida lo que entra por el raíl que toque
    return [none, none, out, m >= 2 ? i : none, m >= 2 ? none : i];
  }
  rules(m) {
    const { gm, off, max } = this, up = { c: [gm, -gm, 0, 0, 0], c0: gm * off }, less = { c: [-gm, gm, 0, 0, 0], c0: -gm * off };
    return [[{ ...less, c0: less.c0 - max, to: 1 }], [{ ...up, c0: up.c0 + max, to: 0 }, { ...less, to: 2 }], [{ ...up, to: 1 }, { ...less, c0: less.c0 + max, to: 3 }], [{ ...up, c0: up.c0 - max, to: 2 }]][m];
  }
  next(m, v) { const i = this.gm * (v[0] - v[1] + this.off); return i < -this.max ? 0 : i < 0 ? 1 : i <= this.max ? 2 : 3; }
}

/** Regulador lineal: su tensión, o la que dé la entrada menos la caída, o la corriente tope. Bornes: entrada, salida, masa. */
class Regulator {
  constructor({ volts, drop, r, imax, iq = 0 }) { Object.assign(this, { volts, drop, g: 1 / r, imax, iq, mode: 0 }); }
  plane(k) { const { g } = this; return [[0, 0, 0, 0], [0, -g, g, g * this.volts], [g, -g, 0, -g * this.drop], [0, 0, 0, this.imax]][k]; }
  lin(m) { const i = this.plane(m), q = m ? this.iq : 0, own = [...i]; own[3] += q; return [own, i.map((x) => -x), [0, 0, 0, -q]]; }
  rules(m) {
    const mine = this.plane(m), out = [];
    if (m) { for (let k = 1; k < 4; k++) if (k !== m) { const p = this.plane(k); out.push({ c: [0, 1, 2].map((j) => p[j] - mine[j]), c0: p[3] - mine[3], to: k }); } out.push({ c: mine.slice(0, 3), c0: mine[3], to: 0 }); return out; }
    const [a, b] = [this.plane(1), this.plane(2)].map((p) => ({ c: p.slice(0, 3).map((x) => -x), c0: -p[3] }));
    return [{ ...a, and: b, to: 1 }];
  }
  next(m, v) { const i = [1, 2, 3].map((k) => { const p = this.plane(k); return p[0] * v[0] + p[1] * v[1] + p[2] * v[2] + p[3]; }), k = i.indexOf(Math.min(...i)); return i[k] <= 0 ? 0 : k + 1; }
}

/** Tiristor y triac: se quedan encendidos hasta que la corriente baja de la de mantenimiento. Bornes: ánodo, cátodo, puerta. */
class Latch {
  constructor({ von, ron, ih, vgt, both = false }) { Object.assign(this, { von, g: 1 / ron, ih, vgt, both, mode: 0 }); }
  lin(m) { const { g, von } = this, i = m === 0 ? [LEAK, -LEAK, 0, 0] : [g, -g, 0, m === 1 ? -g * von : g * von]; return [i, i.map((x) => -x), [0, 0, 0, 0]]; }
  rules(m) {
    const { g, von, ih, vgt, both } = this, w = von + ih / g; // al encenderse tiene que pasar la corriente de mantenimiento
    if (m === 1) return [{ c: [g, -g, 0], c0: -g * von - ih, to: 0 }];
    if (m === 2) return [{ c: [-g, g, 0], c0: -g * von - ih, to: 0 }];
    const gate = { c: [0, 1, -1], c0: vgt }, back = { c: [0, -1, 1], c0: vgt }, ahead = { c: [-1, 1, 0], c0: w * 1.02 }, behind = { c: [1, -1, 0], c0: w * 1.02 };
    return [{ ...gate, and: ahead, to: 1 }, ...(both ? [{ ...back, and: ahead, to: 1 }, { ...gate, and: behind, to: 2 }, { ...back, and: behind, to: 2 }] : [])];
  }
  next(m, v, to) { return to; }
}

/** Media rama de un puente para motores: cada transistor conduce en un solo sentido y se queda unos voltios. `mode` = orden (abajo, arriba,
 *  suelta) × 2 + 1 si conduce. Bornes: salida, alto, bajo. Los diodos de rueda libre van aparte. */
class Half {
  constructor({ high, low, dh, dl }) { Object.assign(this, { high, low, dh, dl, mode: 5 }); }
  lin(m) {
    const { high: h, low: l, dh, dl } = this, zero = [0, 0, 0, 0];
    if (m === 1) return [[l, 0, -l, -l * dl], zero, [-l, 0, l, l * dl]];
    if (m === 3) return [[h, -h, 0, h * dh], [-h, h, 0, -h * dh], zero];
    return [zero, zero, zero];
  }
  rules(m) {
    const down = { c: [1, 0, -1], c0: -this.dl }, up = { c: [-1, 1, 0], c0: -this.dh }, no = ({ c, c0 }) => ({ c: c.map((x) => -x), c0: -c0 });
    return m === 1 ? [{ ...down, to: 0 }] : m === 0 ? [{ ...no(down), to: 1 }] : m === 3 ? [{ ...up, to: 2 }] : m === 2 ? [{ ...no(up), to: 3 }] : [];
  }
  next(m, v, to) { return to; }
}

const KINDS = { H: Half, D: Diode, Q: Bipolar, M: Mosfet, P: Drive, G: Gain, V7: Regulator, T: Latch };

// --- Álgebra ---------------------------------------------------------------------------------------

function invert(M, n) {
  const A = Float64Array.from(M), R = new Float64Array(n * n);
  for (let i = 0; i < n; i++) R[i * n + i] = 1;
  for (let p = 0; p < n; p++) {
    let b = p;
    for (let r = p + 1; r < n; r++) if (Math.abs(A[r * n + p]) > Math.abs(A[b * n + p])) b = r;
    if (b !== p) for (let c = 0; c < n; c++) { let t = A[p * n + c]; A[p * n + c] = A[b * n + c]; A[b * n + c] = t; t = R[p * n + c]; R[p * n + c] = R[b * n + c]; R[b * n + c] = t; }
    const q = 1 / A[p * n + p];
    if (!Number.isFinite(q)) throw new Error("Hay un trozo del circuito que no tiene solución: dos fuentes enfrentadas o un nudo suelto.");
    for (let c = 0; c < n; c++) { A[p * n + c] *= q; R[p * n + c] *= q; }
    for (let r = 0; r < n; r++) if (r !== p) { const m = A[r * n + p]; if (m) for (let c = 0; c < n; c++) { A[r * n + c] -= m * A[p * n + c]; R[r * n + c] -= m * R[p * n + c]; } }
  }
  return R;
}

const same = (a, b) => { for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false; return true; };
const times = (A, B, n) => { const C = new Float64Array(n * n); for (let i = 0; i < n; i++) for (let k = 0; k < n; k++) { const a = A[i * n + k]; if (a) for (let j = 0; j < n; j++) C[i * n + j] += a * B[k * n + j]; } return C; };

/** Cuánto cambia el estado en un ciclo: E = e^(A·h) − 1 y S = ∫e^(A·s)ds. Se guarda la diferencia con 1 para no perder lo lento junto a lo rápido. */
function first(A, n, finer = null) {
  let norm = 0;
  for (let r = 0; r < n; r++) { let t = 0; for (let c = 0; c < n; c++) t += Math.abs(A[r * n + c]); norm = Math.max(norm, t * TICK); }
  const cuts = Math.max(0, Math.ceil(Math.log2(norm || 1e-300)) + (finer ? 7 : 4)), h = TICK / 2 ** cuts, S = new Float64Array(n * n);
  let term = new Float64Array(n * n);
  for (let i = 0; i < n; i++) S[i * n + i] = term[i * n + i] = h;
  for (let k = 2; k <= 7; k++) { term = times(term, A, n); for (let i = 0; i < term.length; i++) S[i] += term[i] *= h / k; }
  let level = { E: times(A, S, n), S };
  finer?.unshift(level);
  for (let k = 0; k < cuts; k++) { level = twice(level, n); finer?.unshift(level); }
  return level;
}
function twice({ E, S }, n) {
  const EE = times(E, E, n), ES = times(E, S, n);
  for (let i = 0; i < EE.length; i++) { EE[i] += 2 * E[i]; ES[i] += 2 * S[i]; }
  return { E: EE, S: ES };
}

/** Código a la medida: un salto de una zona de n estados, con sus reglas. En redes pequeñas ahorra los bucles. */
const made = new Map();
function jumper(n) {
  if (!made.has(n)) {
    const row = (M, v, r) => Array.from({ length: n }, (_, c) => `${M}[${r * n + c}]*${v}${c}`).join("+");
    const all = (f) => Array.from({ length: n }, (_, r) => f(r)).join("");
    made.set(n, n <= 16 ? new Function("E", "S", "x", "f", "y", "g", `const ${Array.from({ length: n }, (_, c) => `f${c}=f[${c}]`).join(",")};${all((r) => `y[${r}]=x[${r}]+${row("S", "f", r)};`)}${all((r) => `g[${r}]=f${r}+${row("E", "f", r)};`)}`)
      : (E, S, x, f, y, g) => { for (let r = 0, k = 0; r < n; r++) { let a = 0, b = 0; for (let c = 0; c < n; c++, k++) { a += S[k] * f[c]; b += E[k] * f[c]; } y[r] = x[r] + a; g[r] = f[r] + b; } });
  }
  return made.get(n);
}

// --- Zona ------------------------------------------------------------------------------------------

class Zone {
  // Todos sus campos, desde el principio: si se añaden sobre la marcha, JavaScript los guarda de otra forma y cada acceso cuesta el doble
  nodes = []; stat = []; caps = []; coils = []; waves = []; inputs = []; devs = []; watches = []; rails = []; taps = []; means = []; powers = []; out = new Map(); flips = 0;
  unsettled = 0; quiet = false; rough = 0; echo = false; echoes = 0; olderAt = 0; t = 0; k = 0; cross = Infinity; h = 0; n = 0; p = 0; m = 0; w = 0; all = null; at = null;
  base = null; draw = null; f = null; fixed = null; g = null; given = null; gone = null; idle = null; jump = null; known = null; left = null; levels = null; lines = null;
  modes = null; older = null; pins = null; push = null; rate = null; saved = null; steady = null; still = null; still0 = null; sum = null; sure = null; top = null; twins = null;
  u = null; uAt = null; volt = null; wrong = null; x = null; y = null; amps = null; calm = null;
  constructor(engine, id) { this.engine = engine; this.id = id; }

  /** Cierra la zona: elimina los nudos que solo tienen resistencias y prepara los vectores. */
  close() {
    this.all = this.nodes;
    this.echoes = 0;
    this.rough = 0; // cuánto lleva cambiando de tramo casi a cada ciclo
    const { rails } = this.engine, use = new Set([...this.caps, ...this.coils, ...this.inputs, ...this.devs].flatMap((e) => e.n));
    const over = []; // entre dos raíles, al eliminar el nudo que los unía
    const G = new Map(this.nodes.map((n) => [n, new Map()])), add = (a, b, g) => { if (!G.has(a) && !G.has(b)) over.push([a, b, g]); G.get(a)?.set(b, (G.get(a).get(b) ?? 0) + g); G.get(b)?.set(a, (G.get(b).get(a) ?? 0) + g); };
    for (const e of this.stat) if (e.n[0] !== e.n[1]) add(e.n[0], e.n[1], 1 / e.r);
    for (const n of this.nodes) add(n, 0, LEAK);
    const plain = this.nodes.filter((n) => !use.has(n));
    this.gone = new Map();
    while (plain.length) {
      let k = 0;
      for (let i = 1; i < plain.length; i++) if (G.get(plain[i]).size < G.get(plain[k]).size) k = i;
      const n = plain.splice(k, 1)[0], near = [...G.get(n)], sum = near.reduce((t, [, g]) => t + g, 0);
      this.gone.set(n, near.map(([m, g]) => [m, g / sum]));
      G.delete(n);
      for (const [m] of near) G.get(m)?.delete(n);
      for (let i = 0; i < near.length; i++) for (let j = i + 1; j < near.length; j++) add(near[i][0], near[j][0], (near[i][1] * near[j][1]) / sum);
    }
    this.nodes = [...G.keys()];
    this.at = new Map(this.nodes.map((n, i) => [n, i]));
    this.rails = [...rails].filter((r) => r && (use.has(r) || this.stat.some((e) => e.n.includes(r)) || this.watches.some((q) => q.terms.some(([n]) => n === r))));
    this.uAt = new Map(this.rails.map((r, i) => [r, i]));
    this.inputs.forEach((e, i) => { e.zone = this; e.slot = this.rails.length + i; });
    this.p = this.nodes.length;
    const waves = this.inputs.filter((e) => e.hz);
    this.n = this.caps.length + this.coils.length + 2 * waves.length;
    waves.forEach((e, i) => { e.state = this.caps.length + this.coils.length + 2 * i; });
    this.m = this.rails.length + this.inputs.length + 1; // la última entrada es un 1
    this.w = this.n + this.m;
    this.caps.forEach((e, i) => { e.zone = this; e.state = i; });
    this.coils.forEach((e, i) => { e.zone = this; e.state = this.caps.length + i; });
    // Lo que no cambia nunca: conductancias y ramas con su estado o su fuente en serie.
    this.still = new Float64Array(this.p * this.p);
    this.push = []; // [nudo, columna, corriente que entra por unidad]
    this.draw = this.rails.map(() => []); // corriente que sale de cada raíl: [nudo o null, columna, coeficiente]
    const link = (a, b, g, col = null, sign = 1) => { // corriente de a a b = g·(va − vb − sign·columna)
      for (const [n, o, s] of [[a, b, 1], [b, a, -1]]) {
        const i = this.at.get(n);
        if (i !== undefined) { this.still[i * this.p + i] += g; const j = this.at.get(o); if (j !== undefined) this.still[i * this.p + j] -= g; else if (o) this.push.push([i, this.n + this.uAt.get(o), g]); if (col !== null) this.push.push([i, col, s * sign * g]); }
        else if (n) { const d = this.draw[this.uAt.get(n)]; d.push([n, null, g], [o, null, -g]); if (col !== null) d.push([null, col, -s * sign * g]); }
      }
    };
    for (const [a, near] of G) for (const [b, g] of near) if (!G.has(b) || a < b) link(a, b, g);
    for (const [a, b, g] of over) if (a !== b) link(a, b, g);
    for (const e of this.caps) link(e.n[0], e.n[1], 1 / e.esr, e.state);
    const force = (a, b, col, k = 1) => { for (const [n, s] of [[a, -k], [b, k]]) { const i = this.at.get(n); if (i !== undefined) this.push.push([i, col, s]); else if (n) this.draw[this.uAt.get(n)].push([null, col, -s]); } };
    for (const e of this.coils) { force(e.n[0], e.n[1], e.state, e.keep ?? 1); if (e.pull) link(e.n[0], e.n[1], e.pull); }
    for (const e of this.inputs) {
      if (e.k === "I") force(e.n[0], e.n[1], this.n + e.slot);
      else { link(e.n[0], e.n[1], 1 / e.r, this.n + e.slot); if (e.hz) force(e.n[1], e.n[0], e.state, 1 / e.r); }
    }
    this.x = new Float64Array(this.n);
    this.f = new Float64Array(this.n);
    this.y = new Float64Array(this.n);
    this.g = new Float64Array(this.n);
    this.u = new Float64Array(this.m);
    this.u[this.m - 1] = 1;
    for (const e of [...this.caps, ...this.coils]) this.x[e.state] = e.x0 ?? 0;
    for (const e of this.inputs) { this.u[e.slot] = e.x ?? 0; if (e.hz) { this.x[e.state] = e.amp * Math.sin(e.phase ?? 0); this.x[e.state + 1] = e.amp * Math.cos(e.phase ?? 0); } }
    this.modes = Int16Array.from(this.devs, (d) => d.mode);
    this.taps = [...this.rails.map((_, i) => ({ rail: i })), ...this.means ?? []];
    this.powers ??= [];
    this.sum = new Float64Array(this.taps.length + this.powers.length); // ∫ de cada toma desde el último encuentro, y energía de cada pieza que se calienta
    this.levels = Uint8Array.from(this.watches, () => 0);
    this.known = new Map();
    this.wrong = new Uint8Array(16);
    // Dónde está cada borne: fila de nudo, −1 la masa, −2 − i un raíl
    this.pins = this.devs.map((d) => Int32Array.from(d.n, (n) => (!n ? -1 : this.at.has(n) ? this.at.get(n) : -2 - this.uAt.get(n))));
    this.volt = this.devs.map((d) => new Float64Array(d.n.length));
    // Con memoria propia (tiristores, biestables hechos con transistores) no vale recordar cómo acabó otras veces
    this.sure = !this.devs.some((d) => d instanceof Latch || d instanceof Gain) && this.devs.filter((d) => d instanceof Bipolar || d instanceof Mosfet).length < 2;
    this.jump = this.n ? jumper(this.n) : null;
    this.t = 0;
    this.k = 0;
    this.cross = Infinity;
    this.saved = { x: new Float64Array(this.n), f: new Float64Array(this.n), modes: new Int16Array(this.devs.length), sum: new Float64Array(this.sum.length), t: 0, k: 0 };
  }

  // --- Combinaciones de tramos ---

  /** Fila que da la tensión de un nudo a partir del estado y las entradas. */
  row(top, n, k, into) {
    if (!n || !k) return into;
    const i = this.at.get(n), { w } = this;
    if (i !== undefined) for (let c = 0, q = i * w; c < w; c++, q++) into[c] += k * top.W[q];
    else if (this.uAt.has(n)) into[this.n + this.uAt.get(n)] += k;
    else if (this.gone.has(n)) for (const [m, g] of this.gone.get(n)) this.row(top, m, k * g, into);
    return into;
  }

  /** Corriente que entra en una pieza por uno de sus bornes. */
  into(top, d, pin, k, into) {
    const lin = this.devs[d].lin(top.modes[d])[pin], { n } = this.devs[d];
    n.forEach((node, j) => this.row(top, node, k * lin[j], into));
    into[this.w - 1] += k * lin[n.length];
    return into;
  }

  build(modes) {
    const { p, n, w } = this, top = { modes: Int16Array.from(modes), levels: [] };
    top.Y = this.touch(modes, top) ?? this.fresh(modes);
    const W = (top.W = new Float64Array(p * w)), { Y } = top;
    const pour = (i, col, a) => { for (let r = 0; r < p; r++) W[r * w + col] += Y[r * p + i] * a; };
    for (const [i, col, a] of this.push) pour(i, col, a);
    this.devs.forEach((d, k) => d.lin(modes[k]).forEach((lin, j) => {
      const i = this.at.get(d.n[j]);
      if (i === undefined) return;
      d.n.forEach((o, q) => { if (lin[q] && this.uAt.has(o)) pour(i, n + this.uAt.get(o), -lin[q]); });
      if (lin[d.n.length]) pour(i, w - 1, -lin[d.n.length]);
    }));
    const lay = (lines) => { const M = new Float64Array(lines.length * w); lines.forEach((l, i) => M.set(l, i * w)); return M; }, line = () => new Float64Array(w);
    // Derivadas de cada estado
    top.F = lay([...this.caps.map((e) => { const l = line(), g = 1 / (e.esr * e.c); this.row(top, e.n[0], g, l); this.row(top, e.n[1], -g, l); l[e.state] -= g; return l; }),
      ...this.coils.map((e) => { const l = line(), g = 1 / e.l; this.row(top, e.n[0], g, l); this.row(top, e.n[1], -g, l); l[e.state] -= g * e.r; return l; }),
      ...this.inputs.filter((e) => e.hz).flatMap((e) => { const a = line(), b = line(), q = 2 * Math.PI * e.hz; a[e.state + 1] = q; b[e.state] = -q; return [a, b]; })]);
    top.A = new Float64Array(n * n);
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) top.A[r * n + c] = top.F[r * w + c];
    // Reglas de los tramos, y las que van de dos en dos
    const lines = [], pairs = [];
    top.rules = [];
    this.devs.forEach((d, k) => { for (const rule of d.rules(modes[k])) { const one = ({ c, c0 }) => { const l = line(); c.forEach((x, j) => this.row(top, d.n[j], x, l)); l[w - 1] += c0; return l; }; if (rule.and) pairs.push([lines.length, lines.length + 1]); lines.push(one(rule)); top.rules.push([k, rule.to]); if (rule.and) { lines.push(one(rule.and)); top.rules.push([k, rule.to]); } } });
    const seen = this.watches.map((q) => { const l = line(); for (const [node, c] of q.terms) this.row(top, node, c, l); return l; });
    top.R = lay([...lines, ...seen]);
    top.nr = lines.length;
    top.pairs = pairs;
    top.second = new Uint8Array(lines.length);
    for (const [a] of pairs) top.second[a] = 1; // la regla siguiente va con esta
    top.T = lay(this.taps.map((tap) => {
      const l = line();
      if (tap.rail === undefined) return this.meter(top, tap.e, l);
      for (const [node, col, k] of this.draw[tap.rail]) if (node === null) { if (col !== null) l[col] += k; } else this.row(top, node, k, l);
      this.devs.forEach((d, k) => d.n.forEach((o, j) => { if (o === this.rails[tap.rail]) this.into(top, k, j, 1, l); }));
      return l;
    }));
    return top;
  }

  /** Corriente por una pieza, del primer borne al segundo; en un transistor, la que entra por el drenador o el colector. */
  meter(top, e, l) {
    if (e.dev !== undefined) return this.into(top, e.dev, { M: 1, Q: 2 }[e.k] ?? 0, 1, l);
    if (e.k === "L") { l[e.state] += 1; return l; }
    if (e.k === "I") { l[this.n + e.slot] += 1; return l; }
    const g = 1 / (e.k === "C" ? e.esr : e.r);
    this.row(top, e.n[0], g, l); this.row(top, e.n[1], -g, l);
    if (e.k === "C") l[e.state] -= g;
    if (e.k === "V") { l[this.n + e.slot] -= g; if (e.hz) l[e.state] -= g; }
    return l;
  }

  stamps(d, m, put) { const { n } = this.devs[d], lin = this.devs[d].lin(m); for (let j = 0; j < n.length; j++) { const i = this.at.get(n[j]); if (i !== undefined) for (let q = 0; q < n.length; q++) if (lin[j][q]) { const c = this.at.get(n[q]); if (c !== undefined) put(i, c, lin[j][q]); } } }

  fresh(modes) {
    const { p } = this, M = Float64Array.from(this.still);
    modes.forEach((m, d) => this.stamps(d, m, (i, c, g) => { M[i * p + c] += g; }));
    return invert(M, p);
  }

  /** Si solo ha cambiado una pieza, retoca la inversa anterior en vez de rehacerla. Comprueba que no se ha perdido precisión. */
  touch(modes, top) {
    const old = this.top, { p } = this;
    if (!old || p < 10 || (old.chain ?? 0) > 12) return null;
    let d = -1;
    for (let k = 0; k < modes.length; k++) if (modes[k] !== old.modes[k]) { if (d >= 0) return null; d = k; }
    const cells = new Map(), put = (s) => (i, c, g) => cells.set(i * p + c, (cells.get(i * p + c) ?? 0) + s * g);
    this.stamps(d, modes[d], put(1)); this.stamps(d, old.modes[d], put(-1));
    const rows = [...new Set([...cells.keys()].map((q) => Math.floor(q / p)))], r = rows.length, Y = Float64Array.from(old.Y);
    if (r) {
      const D = new Float64Array(r * p); // filas del cambio, por la inversa anterior
      for (const [q, g] of cells) { const a = rows.indexOf(Math.floor(q / p)), c = q % p; for (let j = 0; j < p; j++) D[a * p + j] += g * old.Y[c * p + j]; }
      const K = new Float64Array(r * r);
      for (let a = 0; a < r; a++) for (let b = 0; b < r; b++) K[a * r + b] = D[a * p + rows[b]] + (a === b ? 1 : 0);
      const Ki = invert(K, r);
      if (Math.max(...Ki.map(Math.abs)) > 1e5) return null; // al quitar una conductancia grande se pierden cifras
      for (let a = 0; a < r; a++) for (let b = 0; b < r; b++) { const k = Ki[a * r + b]; if (k) for (let i = 0; i < p; i++) { const z = old.Y[i * p + rows[a]] * k; if (z) for (let j = 0; j < p; j++) Y[i * p + j] -= z * D[b * p + j]; } }
    }
    top.chain = (old.chain ?? 0) + 1;
    this.engine.stats.touched++;
    return Y;
  }

  pick() {
    if (this.top?.modes && same(this.top.modes, this.modes)) return;
    const key = String.fromCharCode(...this.modes);
    let top = this.known.get(key);
    if (!top) {
      if (this.known.size > MAX_TOPOLOGIES) this.known.clear();
      this.known.set(key, (top = this.build(this.modes)));
      this.engine.stats.built++;
    }
    this.top = top;
  }

  level(k) {
    const { levels, A } = this.top;
    if (!levels.length) levels.push(first(A, this.n));
    while (levels.length <= k) levels.push(twice(levels[levels.length - 1], this.n));
    return levels[k];
  }

  /** ¿Se movería algún condensador más de lo que se puede dar por bueno en un ciclo? */
  leaps() { for (const { state: s } of this.caps) if (Math.abs(this.y[s] - this.x[s]) > LEAP) return true; return false; }

  // --- Estado ---

  dot(M, r, x) { const { n, w, u, m } = this; let t = 0, q = r * w; for (let c = 0; c < n; c++) t += M[q + c] * x[c]; q += n; for (let c = 0; c < m; c++) t += M[q + c] * u[c]; return t; }

  /** Cambió una entrada o un tramo: busca los tramos que cumplen todas sus reglas y recalcula lo que depende de ellos. */
  refresh() {
    this.settle();
    const { n, w, top, u, m, x } = this, rows = top.nr + this.watches.length;
    for (let r = 0; r < n; r++) this.f[r] = this.dot(top.F, r, x);
    if ((this.base?.length ?? -1) < rows) this.base = new Float64Array(rows + 8);
    for (let r = 0; r < rows; r++) { let t = 0; for (let c = 0, q = r * w + n; c < m; c++) t += top.R[q + c] * u[c]; this.base[r] = t; }
    this.k = 0;
    this.quiet = n === 0;
    this.rate = this.idle = this.steady = null;
  }

  settle() {
    this.pick();
    const { stats } = this.engine, from = this.top;
    if (this.sure && from.then) { // La última vez acabó ahí: si allí se cumple todo, no hace falta buscar
      const { top } = this;
      this.top = from.then;
      if (this.worst() < 0) { this.modes.set(this.top.modes); return; }
      this.top = top;
    }
    // Con memoria propia solo vale lo de antes si se parte casi de lo mismo: es lo que pasa en cada pulso de un PWM
    const past = this.sure ? null : from.past?.find((q) => this.like(q));
    if (past) {
      const { top } = this;
      this.top = past.top;
      if (this.worst() < 0) { this.modes.set(this.top.modes); return; }
      this.top = top;
    }
    const learn = () => {
      const { top } = this;
      if (top === from) return;
      from.then = top;
      if (this.sure) return;
      const list = (from.past ??= []);
      if (past) past.top = top, past.x.set(this.x), past.u.set(this.u);
      else { if (list.length > 7) list.shift(); list.push({ top, x: Float64Array.from(this.x), u: Float64Array.from(this.u) }); }
    };
    for (let tries = 0; ; tries++) {
      const { top } = this, who = this.worst();
      if (who < 0) { learn(); return; }
      if (tries === 4 && this.walk(from)) { learn(); return; }
      if (tries > 200) { this.unsettled++; stats.unsettled++; return; }
      stats.flips++;
      let moved = false;
      if (tries < 24) { // Todas a la vez, cada una al tramo que piden sus tensiones; si da vueltas, de una en una
        for (let r = 0; r < top.nr; r++) {
          if (!this.wrong[r]) continue;
          const [d, to] = top.rules[r], pins = this.pins[d], v = this.volt[d];
          for (let q = 0; q < pins.length; q++) { const a = pins[q]; v[q] = a >= 0 ? this.dot(top.W, a, this.x) : a === -1 ? 0 : this.u[-2 - a]; }
          this.modes[d] = this.devs[d].next(top.modes[d], v, to);
          moved ||= this.modes[d] !== top.modes[d];
        }
      }
      if (!moved) { this.modes.set(top.modes); this.modes[top.rules[who][0]] = top.rules[who][1]; }
      this.pick();
    }
  }

  /** Lo que sobra de corriente en cada nudo si estuvieran a las tensiones `V`: cero cuando son las buenas. Devuelve su tamaño. */
  spare(V) {
    const { p, still, devs, given } = this, F = (this.left ??= new Float64Array(p));
    for (let i = 0, q = 0; i < p; i++) { let t = -given[i]; for (let j = 0; j < p; j++, q++) t += still[q] * V[j]; F[i] = t; }
    for (let k = 0; k < devs.length; k++) {
      const d = devs[k], pins = this.pins[k], v = this.near(k, V), mode = this.fixed[k] ? this.modes[k] : d.next(this.modes[k], v, this.modes[k]), lin = this.flat(k, mode), n = v.length;
      for (let j = 0, q = 0; j < n; j++, q += n + 1) if (pins[j] >= 0) { let t = lin[q + n]; for (let c = 0; c < n; c++) t += lin[q + c] * v[c]; F[pins[j]] += t; }
    }
    let t = 0;
    for (let i = 0; i < p; i++) t += F[i] * F[i];
    return Math.sqrt(t);
  }
  /** Las rectas de una pieza en un tramo, seguidas, para no rehacerlas cada vez. */
  flat(k, mode) { const own = (this.lines ??= this.devs.map(() => []))[k]; return (own[mode] ??= Float64Array.from(this.devs[k].lin(mode).flat())); }
  near(k, V) { const pins = this.pins[k], v = this.volt[k]; for (let q = 0; q < pins.length; q++) { const a = pins[q]; v[q] = a >= 0 ? V[a] : a === -1 ? 0 : this.u[-2 - a]; } return v; }
  loyal(d) { return d instanceof Latch || d instanceof Half; }

  /** Cuando cambiar tramos da vueltas: parte de las tensiones de antes y avanza hacia las que piden, solo lo que mejora el balance de corrientes. */
  walk(from) {
    const { p, devs } = this, solved = (top) => Float64Array.from({ length: p }, (_, i) => this.dot(top.W, i, this.x));
    const { n, x, u } = this, given = (this.given ??= new Float64Array(p));
    given.fill(0);
    for (const [i, col, a] of this.push) given[i] += a * (col < n ? x[col] : u[col - n]);
    this.fixed ??= devs.map((d) => this.loyal(d));
    this.modes.set(from.modes);
    let V = solved(from), size = this.spare(V), last = null;
    for (let tries = 0; tries < 150; tries++) {
      devs.forEach((d, k) => { if (!this.loyal(d)) this.modes[k] = d.next(this.modes[k], this.near(k, V), this.modes[k]); });
      this.pick();
      this.engine.stats.flips++;
      if (this.worst() < 0) return true;
      const { top } = this;
      if (top === last) for (let r = 0; r < top.nr; r++) if (this.wrong[r] && this.loyal(devs[top.rules[r][0]])) this.modes[top.rules[r][0]] = top.rules[r][1];
      last = top;
      const to = solved(top);
      let best = null, less = Infinity;
      for (let k = 1; k > 1e-4; k /= 2) {
        const next = V.map((v, i) => v + k * (to[i] - v)), now = this.spare(next);
        if (now < less) { less = now; best = next; }
        if (now < size * (1 - k / 4) || now > 2 * less) break; // ya mejora bastante, o ya se ha pasado de lo mejor
      }
      V = best; size = less;
    }
    return false;
  }

  /** ¿Son estas tensiones y corrientes casi las de aquella vez? */
  like({ x, u }) {
    for (let i = 0; i < x.length; i++) if (Math.abs(x[i] - this.x[i]) > (i < this.caps.length ? 0.05 : 0.02)) return false;
    for (let i = 0; i < u.length; i++) if (Math.abs(u[i] - this.u[i]) > 0.05) return false;
    return true;
  }

  /** La regla que peor se incumple, o -1. Deja marcadas en `wrong` todas las que fallan. */
  worst() {
    const { top, x } = this, { R, nr, second } = top;
    let least = -EPS, who = -1;
    if (this.wrong.length < nr) this.wrong = new Uint8Array(nr + 16);
    for (let r = 0; r < nr; r++) {
      this.wrong[r] = 0;
      let v = this.dot(R, r, x), at = r;
      if (second[r]) { v = Math.max(v, this.dot(R, r + 1, x)); this.wrong[++r] = 0; }
      if (v < -EPS) { this.wrong[at] = 1; if (v < least) { least = v; who = at; } }
    }
    return who;
  }

  /** ¿Se cumplen las reglas con el estado `x`? 0 sí, 1 no, 2 lo que cambia es una entrada digital. */
  check(x) {
    const { n, w, top, base } = this, { R, nr, pairs } = top;
    let code = 0, next = pairs.length ? 0 : -1;
    for (let r = 0; r < nr; r++) {
      let t = base[r];
      for (let c = 0, q = r * w; c < n; c++) t += R[q + c] * x[c];
      if (next >= 0 && next < pairs.length && pairs[next][0] === r) {
        let s = base[r + 1];
        for (let c = 0, q = (r + 1) * w; c < n; c++) s += R[q + c] * x[c];
        t = Math.max(t, s); r++; next++;
      }
      if (t < -EPS) { code = 1; break; }
    }
    for (let i = 0; i < this.watches.length; i++) {
      let t = base[nr + i];
      for (let c = 0, q = (nr + i) * w; c < n; c++) t += R[q + c] * x[c];
      const s = this.watches[i];
      if (this.levels[i] ? t < s.low : t > s.high) return 2 + code;
    }
    return code;
  }

  /** Suma lo que pasa por cada toma durante un salto: exacto hasta el tercer orden. */
  tally(T, x0, f0, x1, f1) {
    const { n, w, u, m, top } = this;
    if (!this.rate) { this.rate = new Float64Array(this.taps.length); for (let r = 0; r < this.rate.length; r++) { let t = 0; for (let c = 0, q = r * w + n; c < m; c++) t += top.T[q + c] * u[c]; this.rate[r] = t; } }
    for (let r = 0; r < this.taps.length; r++) {
      let t = 0;
      if (x0) for (let c = 0, q = r * w; c < n; c++) { const k = top.T[q + c]; if (k) t += k * ((x0[c] + x1[c]) / 2 + (T * (f0[c] - f1[c])) / 12); }
      this.sum[r] += T * (this.rate[r] + t);
    }
    if (this.powers.length) this.warm(T, x0, f0, x1, f1);
  }

  /** Energía de cada pieza en el tramo: tensión por corriente al empezar, a la mitad y al acabar (Simpson). */
  warm(T, x0, f0, x1, f1) {
    const { n, w, u, m, top, powers } = this, base = this.taps.length;
    const calm = f0 === f1; // Nada se mueve: la potencia es la misma hasta que algo cambie
    if (calm && this.steady) { for (let i = 0; i < powers.length; i++) this.sum[base + i] += T * this.steady[i]; return; }
    if (calm) this.steady = new Float64Array(powers.length);
    const P = (top.P ??= (() => {
      const M = new Float64Array(2 * powers.length * w);
      powers.forEach((e, i) => { const l = M.subarray(2 * i * w, (2 * i + 1) * w); this.row(top, e.heat[0], 1, l); this.row(top, e.heat[1], -1, l); this.meter(top, e, M.subarray((2 * i + 1) * w, (2 * i + 2) * w)); });
      return M;
    })());
    if (!this.idle) { this.idle = new Float64Array(2 * powers.length); for (let r = 0; r < this.idle.length; r++) { let t = 0; for (let c = 0, q = r * w + n; c < m; c++) t += P[q + c] * u[c]; this.idle[r] = t; } }
    for (let i = 0; i < powers.length; i++) {
      const v = this.idle[2 * i], a = this.idle[2 * i + 1];
      let v0 = v, v1 = v, vm = v, a0 = a, a1 = a, am = a;
      if (x0) for (let c = 0, q = 2 * i * w; c < n; c++) {
        const k = P[q + c], j = P[q + w + c];
        if (!k && !j) continue;
        const xm = (x0[c] + x1[c]) / 2 + (T * (f0[c] - f1[c])) / 8;
        v0 += k * x0[c]; v1 += k * x1[c]; vm += k * xm; a0 += j * x0[c]; a1 += j * x1[c]; am += j * xm;
      }
      const mean = (v0 * a0 + 4 * vm * am + v1 * a1) / 6;
      this.sum[base + i] += T * mean;
      if (calm) this.steady[i] = mean;
    }
  }

  /** La misma zona para un paso implícito de `h` segundos: cada condensador y cada bobina, ya como estarán al acabar. */
  twin(k) {
    const old = (this.twins ??= [])[k];
    if (old) return old;
    const h = 2 ** k * TICK, t = (this.twins[k] = new Zone(this.engine, this.id));
    Object.assign(t, { nodes: this.all, stat: this.stat, devs: this.devs, watches: this.watches, means: this.means, powers: this.powers, inputs: this.inputs.map((e) => ({ ...e })), h });
    t.caps = this.caps.map((e) => ({ ...e, own: e.esr, esr: e.esr + h / e.c }));
    t.coils = this.coils.map((e) => { const keep = 1 / (1 + (h * e.r) / e.l); return { ...e, keep, pull: (keep * h) / e.l }; });
    t.close();
    t.modes.set(this.modes);
    t.calm = new Float64Array(t.n);
    return t;
  }

  /** Un paso de 2^k ciclos por el método implícito. No ve lo que pasa dentro, pero no se pierde cuando dos piezas se pelean en nanosegundos. */
  soak(k) {
    const t = this.twin(k), { x, u } = this;
    t.u = u;
    t.x.set(x);
    this.devs.forEach((d, i) => { if (d instanceof Drive || this.loyal(d)) t.modes[i] = this.modes[i]; });
    for (const e of this.waves) { const a = 2 * Math.PI * e.hz * t.h, s = x[e.state], c = x[e.state + 1]; t.x[e.state] = s * Math.cos(a) + c * Math.sin(a); t.x[e.state + 1] = c * Math.cos(a) - s * Math.sin(a); }
    t.settle();
    t.rate = t.idle = t.steady = null;
    t.tally(t.h, t.x, t.calm, t.x, t.calm);
    for (let i = 0; i < t.sum.length; i++) this.sum[i] += t.sum[i];
    t.sum.fill(0);
    const across = (e) => t.volts(e.n[0]) - t.volts(e.n[1]);
    for (const e of t.caps) x[e.state] += ((t.h / e.c) * (across(e) - t.x[e.state])) / e.esr;
    for (const e of t.coils) x[e.state] = e.keep * t.x[e.state] + e.pull * across(e);
    for (const e of this.waves) { x[e.state] = t.x[e.state]; x[e.state + 1] = t.x[e.state + 1]; }
    this.modes.set(t.modes);
    this.t += 2 ** k;
    this.engine.stats.soaks++;
    this.refresh();
  }

  /** Avanza hasta `end`, o hasta que cambie una entrada digital (`cross`). */
  run(end) {
    this.cross = Infinity;
    const { stats } = this.engine;
    if (this.watches.length && this.check(this.x) >= 2) { this.cross = this.t; return; }
    if (this.quiet) { if (end > this.t) { const s = this.n ? this.x : null; this.tally((end - this.t) * TICK, s, this.still0 ??= new Float64Array(this.n), s, this.still0); this.t = end; } return; }
    let hunting = false, pace = 0;
    while (this.t < end) {
      if (this.rough > ROUGH) {
        const k = Math.min(3, (this.rough - ROUGH) >> 4, 31 - Math.clz32(end - this.t));
        this.soak(k);
        const { E, S } = this.level(k);
        this.jump(E, S, this.x, this.f, this.y, this.g);
        stats.jumps++;
        this.rough = this.check(this.y) & 1 ? Math.min(this.rough + 1, ROUGH + 63) : this.rough - 16; // ¿ya se deja seguir paso a paso?
        this.k = k;
        if (this.watches.length && this.check(this.x) >= 2) { this.cross = this.t; return; }
        continue;
      }
      let k = Math.min(this.k, 31 - Math.clz32(end - this.t)), code;
      for (; ; k--) {
        const { E, S } = this.level(k);
        this.jump(E, S, this.x, this.f, this.y, this.g);
        stats.jumps++;
        code = this.check(this.y);
        if (!code || !k) break;
        if (!hunting) pace = k;
        hunting = true;
      }
      if (code & 1 && !k) this.rough++;
      else if (k > 1) this.rough = 0;
      if (code & 1 && (this.echo || this.leaps())) { // k = 0
        this.soak(this.echo ? Math.min(this.echoes, 6, 31 - Math.clz32(end - this.t)) : 0);
        this.echo = false;
        this.flips++;
        hunting = false;
        this.k = 0;
        if (this.watches.length && this.check(this.x) >= 2) { this.cross = this.t; return; }
        continue;
      }
      const T = 2 ** k * TICK;
      this.tally(T, this.x, this.f, this.y, this.g);
      [this.x, this.y, this.f, this.g] = [this.y, this.x, this.g, this.f];
      this.t += 2 ** k;
      if (code) {
        hunting = false;
        this.flips++;
        const were = this.top;
        // Una bobina que se queda sin corriente entre diodos se para en cero; pasarse por un ciclo la haría ir y volver sin fin
        if (code & 1) { for (const { state: s } of this.coils) if (this.x[s] * this.y[s] < 0) this.x[s] = 0; this.refresh(); if (!this.quiet) this.k = Math.max(0, pace - 3); this.echo = this.top === this.older && this.t - this.olderAt < 256; if (this.echo) this.echoes++; else if (this.t - this.olderAt > 1024) this.echoes = 0; this.older = were; this.olderAt = this.t; } // El estado no salta: se sigue casi al mismo paso. Si vuelve al tramo que acaba de dejar, el punto bueno está justo en medio: a la próxima, paso implícito, y más largo cuanto más insista
        if (this.watches.length && this.check(this.x) >= 2) { this.cross = this.t; return; }
        continue;
      }
      if (hunting) { this.k = Math.max(k - 1, 0); if (!k) hunting = false; } else this.k = Math.min(k + 1, TOP);
      if (k >= 6 && !this.waves.length) { let most = 0; for (let c = 0; c < this.n; c++) most = Math.max(most, Math.abs(this.f[c])); if (most * 1e-3 < STILL) { this.quiet = true; this.run(end); return; } }
    }
  }

  save() { const s = this.saved; s.x.set(this.x); s.f.set(this.f); s.modes.set(this.modes); s.sum.set(this.sum); s.t = this.t; s.k = this.k; s.quiet = this.quiet; s.top = this.top; }

  /** Vuelve a lo guardado: lo adelantado no vale porque cambió una entrada antes. */
  undo() {
    const s = this.saved, same = this.top === s.top;
    this.x.set(s.x); this.f.set(s.f); this.modes.set(s.modes); this.sum.set(s.sum);
    Object.assign(this, { t: s.t, top: s.top });
    if (!same) this.refresh();
    Object.assign(this, { k: s.k, quiet: s.quiet, cross: Infinity });
  }

  volts(node) { const l = this.row(this.top, node, 1, new Float64Array(this.w)); return this.apply(l); }
  apply(l) { let t = 0; for (let c = 0; c < this.n; c++) t += l[c] * this.x[c]; for (let c = 0; c < this.m; c++) t += l[this.n + c] * this.u[c]; return t; }
}

// --- La placa entera -------------------------------------------------------------------------------

const SOON = 128, LATE = 8192; // ciclos entre dos miradas de un regulador conmutado: 8 µs, o medio milisegundo si nada cambia

export class Engine {
  /** `spec`: {nodes, parts: [{id, k, n: [nudos], …}], rails?, logic?}. El nudo 0 es la masa. `mean` pide la corriente media de una pieza; `heat`: [a, b], su potencia con la tensión entre esos dos nudos. */
  constructor(spec) {
    this.stats = { built: 0, touched: 0, flips: 0, jumps: 0, syncs: 0, soaks: 0, unsettled: 0 };
    this.count = spec.nodes;
    this.parts = spec.parts.map((e) => ({ ...e, n: [...e.n] }));
    this.byId = new Map(this.parts.map((e) => [e.id, e]));
    this.queue = [];
    this.now = 0;
    this.gap = 32;
    this.logic = (spec.logic ?? []).map((l) => ({ ...l, bits: l.in.map(() => 0), last: null, mem: 0 }));
    this.#split(spec.rails ?? []);
    for (const l of this.logic) this.#think(l, 0, true);
    for (const e of this.parts) if (e.pulse) this.#pulse(e);
    for (const c of spec.converters ?? []) { const mine = { ...c, x: 0, sum: 0, pull: 0, draw: 0, on: false, ramp: 0, step: SOON, at: 0 }; this.plan(1, (t) => this.#convert(mine, t)); }
  }

  #pulse(e) {
    const [low, high, delay, width, period] = e.pulse, at = (s) => Math.max(1, Math.round(s / TICK));
    const up = (k) => this.plan(at(delay + k * period), (t) => { this.setInput(e.id, high, t); this.plan(at(delay + k * period + width), (u) => { this.setInput(e.id, low, u); if (period) up(k + 1); }); });
    up(0);
  }

  /** El control de un regulador conmutado, promediado. Mira la salida cada pocos µs y, cuando se calma, cada vez menos. */
  #convert(c, t) {
    const dt = (t - c.at) * TICK, v = (n) => this.peek(n, t), low = v(c.gnd), vin = v(c.vin) - low, out = v(c.drive) - low;
    const awake = c.en < 0 || v(c.en) - low > 1.2 !== c.en_low;
    c.at = t;
    c.on = awake && vin > c.start * (c.on ? 0.9 : 1);
    let x = 0, draw = 0, calm = !c.on;
    this.setMode(c.id, +c.on, t);
    if (c.on) {
      const was = c.ramp, given = Math.max((c.x - out) / c.r, 0);
      if (!was && !c.sum) c.sum = Math.max(out, 0); // Arranca desde donde esté la salida
      c.ramp = Math.min(was + dt / c.soft, 1);
      const miss = c.vref * c.ramp - (v(c.fb) - low);
      const most = c.boost ? (c.amps * vin * c.eff) / Math.max(out, vin) : c.amps;
      x = c.sum + c.ratio * (Math.min(dt / c.tau, 0.4) * miss + c.vref * (c.ramp - was));
      x = Math.max(0, Math.min(x, out + c.r * most, c.boost ? Infinity : 0.98 * vin));
      const power = given * Math.max(out, 0);
      draw = c.pull + 0.5 * (power / (c.eff * vin) - c.pull);
      const e = this.byId.get(c.id);
      e.joules = (e.joules ?? 0) + power * (1 / c.eff - 1) * dt; // Lo que se queda en él, en calor
      calm = c.ramp === 1 && (Math.abs(miss) < 2e-3 * c.vref || Math.abs(x - c.sum) < 1e-5 * (0.01 + x)) && Math.abs(draw - c.pull) < 1e-2 * Math.max(draw, 0.2);
    } else c.ramp = 0;
    c.step = calm ? Math.min(c.step * 2, LATE) : SOON;
    c.pull = draw;
    c.sum = x; // Lo acumulado no se redondea: si no, los pasos pequeños no llegarían nunca
    if (Math.abs(x - c.x) > 1e-4 * (0.1 + x)) this.setInput(`${c.id}:s`, (c.x = x), t);
    if (Math.abs(draw - c.draw) > 1e-3 + 5e-3 * draw) this.setInput(`${c.id}:i`, (c.draw = draw), t);
    this.plan(t + c.step, (u) => this.#convert(c, u));
  }

  #split(asked) {
    const { parts } = this, rails = (this.rails = new Set([0, ...asked])), seen = Array.from({ length: this.count }, () => []);
    for (const e of parts) for (const n of e.n) seen[n].push(e);
    for (let again = true; again; ) { // Un raíl puede hacer raíl a otro: una fuente detrás de otra
      again = false;
      const mark = (n) => { if (!rails.has(n)) { rails.add(n); again = true; } };
      for (const e of parts) {
        if (e.k === "V" && !e.hz && !e.soft && e.r <= HARD && (rails.has(e.n[0]) || rails.has(e.n[1]))) e.n.forEach(mark);
        if (e.k === "V7" && rails.has(e.n[2])) { mark(e.n[0]); mark(e.n[1]); }
      }
      for (let n = 1; n < this.count; n++) if (!rails.has(n) && seen[n].length >= 5 && !seen[n].some((e) => e.hz) && seen[n].reduce((t, e) => t + (e.k === "C" && e.n.some((o) => rails.has(o)) ? e.c : 0), 0) >= 1e-6) mark(n);
    }
    const up = Array.from({ length: this.count }, (_, i) => i), find = (n) => { while (up[n] !== n) n = up[n] = up[up[n]]; return n; };
    const join = (list) => { const own = list.filter((n) => !rails.has(n)); for (const n of own.slice(1)) up[find(n)] = find(own[0]); };
    parts.forEach((e) => join(e.n));
    this.logic.forEach((l) => l.in.forEach((q) => join(q.terms.map(([n]) => n))));
    this.zones = [];
    const home = new Map(), zone = (key) => { if (!home.has(key)) { const z = new Zone(this, home.size); home.set(key, z); this.zones.push(z); } return home.get(key); };
    for (let n = 1; n < this.count; n++) if (!rails.has(n) && (seen[n].length || this.logic.length)) zone(find(n)).nodes.push(n);
    this.where = (n) => home.get(find(n));
    this.order = [...rails].filter(Boolean);
    this.slot = new Map(this.order.map((r, i) => [r, i]));
    this.v = new Float64Array(this.order.length);
    this.between = []; // lo que une raíles con raíles
    this.bulk = [];
    this.feeds = [];
    for (const e of parts) {
      const free = e.n.find((n) => !rails.has(n)), z = free === undefined ? null : zone(find(free));
      if (e.k === "C") e.esr = Math.max(e.esr ?? 0, 1e-3);
      if (e.k === "L") e.r = Math.max(e.r ?? 0, 1e-4);
      if (e.k === "R") { e.r = Math.max(e.r, 1e-3); (z ? z.stat : this.between).push(e); }
      else if (e.k === "C") { if (z) z.caps.push(e); else { e.x = e.x0 ?? 0; this.bulk.push(e); } }
      else if (e.k === "V" && !z && !e.hz) { e.x ??= 0; this.feeds.push(e); }
      else {
        const own = z ?? zone(`raíles ${e.id}`); // Un diodo o un regulador entre raíles es una zona sin nudos
        if (e.k === "L") own.coils.push(e);
        else if (e.k === "V" || e.k === "I") { own.inputs.push(e); if (e.hz) own.waves.push(e); }
        else { const d = new KINDS[e.k](e); d.n = e.n; d.part = e; e.dev = own.devs.length; own.devs.push(d); }
        e.zone = own;
      }
      if (z) e.zone = z;
    }
    for (const l of this.logic) l.in.forEach((q, i) => {
      const n = q.terms.map(([o]) => o).find((o) => !rails.has(o)), z = n === undefined ? zone(`raíles ${l.id}`) : zone(find(n));
      z.watches.push({ terms: q.terms, high: q.high, low: q.low, tell: (level, t) => { l.bits[i] = level; this.#think(l, t); } });
    });
    this.#thin();
    for (const z of this.zones) { z.means = parts.filter((e) => e.mean && e.zone === z).map((e) => ({ e })); z.powers = parts.filter((e) => e.heat && e.zone === z && !e.dropped); z.close(); z.refresh(); }
    for (const z of this.zones) z.means.forEach((tap, i) => { tap.e.tap = z.rails.length + i; });
    this.direct = parts.filter((e) => e.heat && !e.zone && !e.dropped);
    this.talkers = this.zones.filter((z) => z.watches.length);
    this.sizes = { nodes: this.count - 1, rails: this.order.length, zones: this.zones.length, left: this.zones.reduce((t, z) => t + z.p, 0), states: this.zones.reduce((t, z) => t + z.n, 0), widest: this.zones.reduce((t, z) => Math.max(t, z.n), 0) };
    this.#rails(0);
  }

  /** Quita los condensadores tan pequeños que se cargan en menos de un ciclo: no cambian nada que se pueda ver a este ritmo. */
  #thin() {
    for (const z of this.zones) {
      if (!z.caps.length) continue;
      const near = new Map();
      for (const e of z.stat) for (const n of e.n) near.set(n, (near.get(n) ?? 0) + 1 / e.r);
      z.caps = z.caps.filter((e) => { const r = e.n.reduce((t, n) => t + (this.rails.has(n) ? 0 : 1 / (near.get(n) || 1e-12)), e.esr); if (r * e.c > TICK / 2 || e.keep) return true; e.dropped = true; e.k = "R"; e.r = 1e12; return false; });
    }
  }

  // --- Cambios desde fuera ---

  #at(z, t) { if (t < z.t) z.undo(); if (z.t < t) z.run(t); }

  #change(z, t, how) {
    this.#at(z, t);
    how();
    z.refresh();
    this.#look(z);
  }

  #look(z) { z.save(); if (z.watches.length && this.until > z.t) z.run(this.until); }

  /** Cambia el tramo de un pin, un contacto o una salida digital. */
  setMode(id, mode, t = this.now) {
    const e = this.byId.get(id), z = e.zone;
    if (e.k === "H") { if (z.modes[e.dev] >> 1 === mode) return; mode = 2 * mode + 1; }
    if (z.modes[e.dev] === mode) return;
    this.#change(z, t, () => { z.modes[e.dev] = mode; });
  }

  /** Cambia el valor de una fuente. */
  setInput(id, x, t = this.now) {
    const e = this.byId.get(id);
    if (e.x === x) return;
    e.x = x;
    if (e.zone) this.#change(e.zone, t, () => { e.zone.u[e.slot] = x; });
    else { this.moved = true; }
  }

  /** Cambia las conductancias de una pieza `P` (un potenciómetro, un contacto). */
  setDrive(id, modes, t = this.now) {
    const e = this.byId.get(id), z = e.zone;
    this.#change(z, t, () => { z.devs[e.dev].modes = modes; z.known.clear(); z.top = z.twins = z.lines = null; });
  }

  /** Cambia las cifras de un diodo, un transistor o un regulador: se ha calentado. Sigue en el tramo en que estaba. */
  setPart(id, more, t = this.now) {
    const e = this.byId.get(id), z = e.zone;
    if (!z) return;
    this.#change(z, t, () => {
      const old = z.devs[e.dev], now = new KINDS[e.k](Object.assign(e, more)), wide = { D: 1, Q: 3, M: 5 }[e.k], mode = z.modes[e.dev];
      now.n = old.n;
      now.part = e;
      z.devs[e.dev] = now;
      if (wide) z.modes[e.dev] = Math.min(Math.floor(mode / wide), now.curve.v.length) * wide + (mode % wide);
      z.known.clear();
      z.top = z.twins = z.lines = null;
    });
  }

  plan(t, fn) { const q = { t, fn }; let i = this.queue.length; this.queue.push(q); while (i > 0 && this.queue[i - 1].t > t) { this.queue[i] = this.queue[i - 1]; i--; } this.queue[i] = q; }

  // --- Lógica ---

  #think(l, t, start = false) {
    const out = LOGIC[l.kind](l, start);
    out.forEach((bit, i) => { if (bit === undefined || l.last?.[i] === bit) return; const id = l.out[i], wait = Math.max(1, Math.round((bit ? l.rise ?? l.tpd : l.fall ?? l.tpd) / TICK)); if (start) this.#set(id, bit); else { const turn = (l.turn ??= []); turn[i] = (turn[i] ?? 0) + 1; const mine = turn[i]; this.plan(t + wait, (at) => { if (turn[i] === mine || !l.inertial) this.#set(id, bit, at); }); } });
    l.last = out.map((b, i) => b ?? l.last?.[i]);
  }

  #set(id, bit, t) { for (const one of [id].flat()) if (typeof one === "function") one(bit, t); else if (one) { const [name, flip] = one.startsWith("!") ? [one.slice(1), 1] : [one, 0]; this.setMode(name, bit ^ flip, t ?? 0); } }

  // --- Tiempo ---

  /** Avanza hasta el ciclo `end`. `pump(t)` corre las placas y devuelve hasta dónde llegaron: antes de `t` si cambió un pin. */
  advance(end, pump) {
    while (this.now < end) {
      const stop = (this.until = Math.min(end, this.now + this.gap));
      this.moved = false;
      for (const z of this.talkers) this.#look(z);
      for (let turns = 0; ; turns++) {
        let next = stop, who = null;
        for (const z of this.talkers) if (z.cross < next || (z.cross === next && !who)) { next = z.cross; who = z; }
        if (this.queue.length && this.queue[0].t <= next) { next = Math.max(this.queue[0].t, this.now); who = this.queue; }
        if (pump) { const got = pump(next); if (got < next) { this.now = Math.max(this.now, got); if (this.moved) break; continue; } }
        this.now = next;
        if (!who || turns > 200000) break;
        if (who === this.queue) this.queue.shift().fn(next);
        else this.#cross(who);
        if (this.moved) break;
      }
      this.#rails(this.moved ? this.now : stop);
    }
  }

  #cross(z) {
    const { top, x } = z, fired = [];
    z.watches.forEach((q, i) => { const v = z.dot(top.R, top.nr + i, x), level = z.levels[i] ? (v < q.low ? 0 : 1) : v > q.high ? 1 : 0; if (level !== z.levels[i]) { z.levels[i] = level; fired.push([q, level]); } });
    const t = z.t;
    this.#look(z);
    for (const [q, level] of fired) q.tell(level, t);
  }

  /** Encuentro: reúne lo que cada zona ha sacado de los raíles, los resuelve y avisa de los que se han movido. */
  #rails(t) {
    const { order, slot, v } = this, r = order.length, dt = (t - (this.met ?? 0)) * TICK;
    this.stats.syncs++;
    for (const z of this.zones) this.#at(z, t);
    this.met = this.now = t;
    if (!r) { for (const z of this.zones) { this.#collect(z, dt); z.save(); } this.gap = 2 ** TOP; return; }
    const M = (this.M ??= new Float64Array(r * r)), b = (this.b ??= new Float64Array(r));
    const at = (n) => slot.get(n), link = (n, o, g, e = 0) => { const i = at(n), j = at(o); if (i !== undefined) { M[i * r + i] += g; b[i] += g * e; if (j !== undefined) M[i * r + j] -= g; } if (j !== undefined) { M[j * r + j] += g; b[j] -= g * e; if (i !== undefined) M[j * r + i] -= g; } };
    for (const z of this.zones) this.#collect(z, dt);
    const home = v.slice();
    for (let tries = 0; ; tries++) {
      M.fill(0); b.fill(0);
      for (let i = 0; i < r; i++) M[i * r + i] = LEAK;
      for (const e of this.between) link(e.n[0], e.n[1], 1 / e.r);
      for (const e of this.feeds) link(e.n[0], e.n[1], 1 / e.r, e.x);
      for (const e of this.bulk) link(e.n[0], e.n[1], 1 / (e.esr + dt / e.c), e.x);
      for (const z of this.zones) {
        const { w, n, top } = z;
        for (let i = 0; i < z.rails.length; i++) { const a = at(z.rails[i]); let now = z.amps[i]; for (let j = 0; j < z.rails.length; j++) { const y = top.T[i * w + n + j]; if (y) { M[a * r + at(z.rails[j])] += y; now -= y * z.u[j]; } } b[a] -= now; }
      }
      const V = solve(M, b, r);
      let turned = false, most = 0;
      // Si al llegar cada pieza pide otro tramo y vuelta a empezar, se avanza a pasos cada vez más cortos: así acaban de acuerdo
      if (tries === 2) { V.set(home); turned = true; }
      if (tries > 2) { const far = 20 * 0.8 ** (tries - 3); for (let i = 0; i < r; i++) if (Math.abs(V[i] - v[i]) > far) { V[i] = v[i] + Math.sign(V[i] - v[i]) * far; if (far > TELL) turned = true; } }
      for (let i = 0; i < r; i++) { most = Math.max(most, Math.abs(V[i] - v[i])); }
      if (!tries) this.swing = most;
      for (const z of this.zones) {
        let told = false;
        for (let i = 0; i < z.rails.length; i++) if (Math.abs(V[at(z.rails[i])] - z.u[i]) > TELL) told = true;
        if (!told) continue;
        const before = z.top, pace = z.k;
        for (let i = 0; i < z.rails.length; i++) z.u[i] = V[at(z.rails[i])];
        z.refresh();
        if (most < 0.1) z.k = Math.max(0, pace - 2);
        if (z.top !== before) turned = true;
        for (let i = 0; i < z.rails.length; i++) z.amps[i] = z.dot(z.top.T, i, z.x);
      }
      v.set(V);
      if (!turned || tries > 50) { if (tries > 50) this.stats.unsettled++; break; }
    }
    for (const e of this.bulk) { const d = (at(e.n[0]) === undefined ? 0 : v[at(e.n[0])]) - (at(e.n[1]) === undefined ? 0 : v[at(e.n[1])]); e.i = (d - e.x) / (e.esr + dt / e.c); e.x += (dt * e.i) / e.c; }
    for (const e of this.feeds) if (e.mean) e.total = (e.total ?? 0) + dt * this.amps(e.id);
    for (const e of this.direct) e.joules = (e.joules ?? 0) + dt * this.amps(e.id) * (this.volts(e.heat[0]) - this.volts(e.heat[1]));
    for (const z of this.zones) z.save();
    // Al ritmo de los raíles: si se mueven, más a menudo.
    if (this.swing > 20e-3) this.gap = Math.max(32, this.gap / 2);
    else if (this.swing < 3e-3) this.gap = Math.min(2 ** TOP, this.gap * 2);
  }

  #collect(z, dt) {
    z.amps ??= new Float64Array(z.rails.length);
    for (let i = 0; i < z.rails.length; i++) z.amps[i] = dt > 0 ? z.sum[i] / dt : z.dot(z.top.T, i, z.x);
    for (let i = z.rails.length; i < z.taps.length; i++) z.taps[i].total = (z.taps[i].total ?? 0) + z.sum[i];
    z.powers.forEach((e, i) => { e.joules = (e.joules ?? 0) + z.sum[z.taps.length + i]; });
    z.sum.fill(0);
  }

  // --- Medir ---

  volts(node) { if (!node) return 0; if (this.rails.has(node)) return this.v[this.slot.get(node)]; const z = this.where(node); return z?.top ? z.volts(node) : 0; }

  /** Tensión de un nudo en un instante que cae dentro del tramo en marcha. */
  peek(node, t) {
    if (!node || this.rails.has(node)) return this.volts(node);
    const z = this.where(node);
    if (!z?.top) return 0;
    this.#at(z, t);
    const v = z.volts(node);
    this.#look(z);
    return v;
  }

  /** Corriente de ahora por una pieza, del primer borne al segundo. */
  amps(id) {
    const e = this.byId.get(id);
    if (e.dropped) return 0;
    if (!e.zone) { const d = this.volts(e.n[0]) - this.volts(e.n[1]); return e.k === "C" ? e.i ?? 0 : (d - (e.k === "V" ? e.x : 0)) / e.r; }
    return e.zone.apply(e.zone.meter(e.zone.top, e, new Float64Array(e.zone.w)));
  }

  /** Potencia media de una pieza con `heat` desde la última vez que se preguntó. */
  watts(id, seconds) { const e = this.byId.get(id), out = (e.joules ?? 0) / seconds; e.joules = 0; return out; }

  /** Corriente media desde la última vez que se preguntó, para las piezas con `mean`. */
  mean(id, seconds) { const e = this.byId.get(id), tap = e.zone ? e.zone.taps[e.tap] : e, out = (tap.total ?? 0) / seconds; tap.total = 0; return out; }
}

function solve(M, b, n) {
  const A = Float64Array.from(M), x = Float64Array.from(b);
  for (let p = 0; p < n; p++) {
    let k = p;
    for (let r = p + 1; r < n; r++) if (Math.abs(A[r * n + p]) > Math.abs(A[k * n + p])) k = r;
    if (k !== p) { for (let c = p; c < n; c++) [A[p * n + c], A[k * n + c]] = [A[k * n + c], A[p * n + c]]; [x[p], x[k]] = [x[k], x[p]]; }
    for (let r = p + 1; r < n; r++) { const f = A[r * n + p] / A[p * n + p]; if (f) { for (let c = p; c < n; c++) A[r * n + c] -= f * A[p * n + c]; x[r] -= f * x[p]; } }
  }
  for (let r = n - 1; r >= 0; r--) { let t = x[r]; for (let c = r + 1; c < n; c++) t -= A[r * n + c] * x[c]; x[r] = t / A[r * n + r]; }
  return x;
}

// --- Chips digitales: de sus entradas a sus salidas, solo cuando cambia una ---------------------------

const rise = (l, i) => { const was = l.was?.[i] ?? 0; (l.was ??= [])[i] = l.bits[i]; return l.bits[i] && !was; };
const LOGIC = {
  bridge: ({ bits: [on, up, fed] }) => [fed && on ? up : 2],
  // TB6612: las dos entradas iguales frenan o sueltan, y sin PWM frena. Sin STBY, suelto
  bridge_brake: ({ bits: [pwm, up, fed, other, awake] }) => [!fed || !awake || (!up && !other) ? 2 : up && other ? 0 : pwm ? up : 0],
  buf: ({ bits }) => [bits[0]],
  not: ({ bits }) => [bits[0] ^ 1],
  and: ({ bits }) => [+bits.every(Boolean)],
  or: ({ bits }) => [+bits.some(Boolean)],
  nand: ({ bits }) => [+!bits.every(Boolean)],
  nor: ({ bits }) => [+!bits.some(Boolean)],
  xor: ({ bits }) => [bits.reduce((a, b) => a ^ b, 0)],
  dff: (l) => { if (rise(l, 1)) l.mem = l.bits[0]; return [l.mem, l.mem ^ 1]; }, // D, CLK
  hc595: (l) => { // SER, SRCLK, RCLK, OE, MR
    const [ser, , , oe, mr] = l.bits, shift = rise(l, 1), latch = rise(l, 2);
    l.shift ??= 0; l.held ??= 0;
    if (latch) l.held = l.shift;
    if (!mr) l.shift = 0; else if (shift) l.shift = ((l.shift << 1) | ser) & 255;
    return [...Array.from({ length: 8 }, (_, i) => (oe ? 2 : (l.held >> i) & 1)), (l.shift >> 7) & 1];
  },
  timer555: (l) => { const [trig, thr, reset] = l.bits; if (!reset) l.mem = 0; else if (!trig) l.mem = 1; else if (thr) l.mem = 0; return [l.mem, l.mem ^ 1]; }, // TRIG, THR, RESET → OUT, DIS
};
