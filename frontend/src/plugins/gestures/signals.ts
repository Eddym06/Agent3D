/** Lo que cuenta una toma: velocidad de la muñeca, apertura pulgar-índice y giro; y de ahí, una propuesta de fases y etiqueta. */
import { Quaternion, Vector3 } from "three";
import { average } from "./filter";
import { aperture, twistOf } from "./grip";
import { unflat } from "./landmarks";
import type { Frames, HandFrame, Label, Phases, Side, Stats, Tool } from "./types";

export interface Signals {
  t: number[];
  /** mm/s */
  speed: number[];
  /** mm */
  open: number[];
  /** Grados respecto al inicio, alrededor del eje de trabajo; con signo: positivo = en el sentido de trabajo. */
  twist: number[];
  /** Grados avanzados en el sentido de trabajo, sin restar los retornos: lo que habría girado el tornillo. */
  driven: number[];
}

/** Tramos en que sube: índices de cada valle y de su cima. Un cambio menor que `dead` no cuenta como retorno. */
function climbs(v: readonly number[], a: number, b: number, dead: number): [number, number][] {
  const out: [number, number][] = [];
  let low = a, high = a, up = false;
  for (let i = a; i <= b; i++) {
    if (up) { if (v[i]! > v[high]!) high = i; else if (v[i]! < v[high]! - dead) { out.push([low, high]); up = false; low = i; } }
    else if (v[i]! < v[low]!) low = i; else if (v[i]! > v[low]! + dead) { up = true; high = i; }
  }
  if (up) out.push([low, high]);
  return out;
}

/** Giro que acumula un vaivén: suma lo que avanza y no resta lo que vuelve. Los temblores por debajo de `dead` no cuentan. */
export function accumulate(twist: readonly number[], dead = 4): number[] {
  const out = new Array<number>(twist.length).fill(0);
  let total = 0, i = 0;
  for (const [low, high] of climbs(twist, 0, twist.length - 1, dead)) {
    for (; i < low; i++) out[i] = total;
    let top = 0;
    for (; i <= high; i++) { top = Math.max(top, twist[i]! - twist[low]!); out[i] = total + top; }
    total += twist[high]! - twist[low]!;
  }
  for (; i < out.length; i++) out[i] = total;
  return out;
}

export function unwrap(angles: number[]): number[] {
  let turn = 0;
  return angles.map((a, i) => { if (i) { const d = a - angles[i - 1]!; if (d > 180) turn -= 360; else if (d < -180) turn += 360; } return a + turn; });
}

/** Eje alrededor del que más gira la mano en la toma, en los ejes de la propia mano: así se mide el giro aunque no haya herramienta. */
function mainAxis(q: Quaternion[]): Vector3 {
  const m = [0, 0, 0, 0, 0, 0];
  for (let i = 1; i < q.length; i++) {
    const d = q[i - 1]!.clone().invert().multiply(q[i]!);
    if (d.w < 0) d.set(-d.x, -d.y, -d.z, -d.w);
    m[0]! += d.x * d.x; m[1]! += d.y * d.y; m[2]! += d.z * d.z; m[3]! += d.x * d.y; m[4]! += d.x * d.z; m[5]! += d.y * d.z;
  }
  let v = new Vector3(0.3, 0.9, 0.3);
  for (let i = 0; i < 40; i++) v = new Vector3(m[0]! * v.x + m[3]! * v.y + m[4]! * v.z, m[3]! * v.x + m[1]! * v.y + m[5]! * v.z, m[4]! * v.x + m[5]! * v.y + m[2]! * v.z).normalize();
  if (!Number.isFinite(v.x) || v.lengthSq() < 0.5) return new Vector3(0, 1, 0);
  return v.y < 0 ? v.negate() : v;
}

/** `axis`: eje de trabajo hacia fuera de la pieza, en los ejes de la mano (el de la herramienta). Sin él se busca el del propio movimiento. */
export function signals(f: Frames, side: Side, axis?: Vector3 | null, direction: "cw" | "ccw" = "cw"): Signals {
  const rows = f.hands[side] ?? [], t = f.t, n = rows.length;
  const pos = rows.map((h) => new Vector3(...h.pos)), q = rows.map((h) => new Quaternion(...h.quat));
  const raw = pos.map((p, i) => { const a = Math.max(0, i - 1), b = Math.min(n - 1, i + 1); return b > a ? pos[b]!.distanceTo(pos[a]!) / Math.max(t[b]! - t[a]!, 1e-3) : 0; });
  const around = axis ?? mainAxis(q), toZ = new Quaternion().setFromUnitVectors(around.clone().normalize(), new Vector3(0, 0, 1)), start = q[0]?.clone().invert() ?? new Quaternion();
  const angle = unwrap(q.map((x) => (twistOf(toZ.clone().multiply(start.clone().multiply(x)).multiply(toZ.clone().invert())).twist * 180) / Math.PI));
  let twist = angle.map((x) => (direction === "cw" ? -x : x));
  if (!axis) { // Sin herramienta no se sabe qué lado es «fuera»: se toma como avance el sentido que más acumula.
    const other = twist.map((x) => -x);
    if ((accumulate(other).at(-1) ?? 0) > (accumulate(twist).at(-1) ?? 0) * 1.02) twist = other;
  }
  return { t, speed: average(raw, t, 0.08), open: average(rows.map((h) => aperture(unflat(h.posture))), t, 0.05), twist, driven: accumulate(twist) };
}

/** Vaivenes: tramos en que avanza al menos `least` grados entre dos retornos. */
export const strokes = (twist: readonly number[], a: number, b: number, least = 12): { from: number; to: number; deg: number }[] =>
  climbs(twist, a, b, least * 0.6).map(([from, to]) => {
    const deg = twist[to]! - twist[from]!, slack = deg * 0.05;
    // El rato quieto antes de arrancar y después de llegar no es vaivén.
    let i = to, j = from;
    while (i > from && twist[i - 1]! > twist[from]! + slack) i--;
    while (j < to && twist[j + 1]! < twist[to]! - slack) j++;
    return { from: Math.max(i - 1, from), to: Math.min(j + 1, to), deg };
  }).filter((s) => s.deg >= least);

const at = (t: readonly number[], x: number) => { let i = 0; while (i < t.length - 1 && t[i + 1]! <= x) i++; return i; };
export const indexAt = at;

/** Reparte la toma en fases. La confianza dice si se puede proponer sin más o hay que mirarlo. */
export function proposePhases(s: Signals, trim: [number, number], tool: Tool | undefined): Phases {
  const a = at(s.t, trim[0]), b = at(s.t, trim[1]), span = trim[1] - trim[0];
  const top = Math.max(...s.speed.slice(a, b + 1), 1), calm = Math.max(top * 0.28, 45);
  const spins = strokes(s.twist, a, b), many = spins.length >= 2 || (spins[0]?.deg ?? 0) > 60;
  let from: number, to: number, sure: number;
  if (many) {
    // Si hay vaivenes, actuar va del primero al último.
    from = spins[0]!.from; to = spins.at(-1)!.to; sure = Math.min(0.95, 0.55 + 0.12 * spins.length);
  } else {
    // Si no, el rato tranquilo más largo después de llegar.
    let run: [number, number] = [a, a], start = -1;
    for (let i = a; i <= b + 1; i++) {
      if (i <= b && s.speed[i]! < calm) { if (start < 0) start = i; } else if (start >= 0) { if (s.t[i - 1]! - s.t[start]! > s.t[run[1]]! - s.t[run[0]]!) run = [start, i - 1]; start = -1; }
    }
    [from, to] = run;
    const moved = top > 120, share = (s.t[to]! - s.t[from]!) / span;
    sure = moved && share > 0.15 && share < 0.85 ? 0.7 : 0.3;
    if (s.t[to]! - s.t[from]! < 0.15) { from = at(s.t, trim[0] + span * 0.35); to = at(s.t, trim[0] + span * 0.65); sure = 0.1; }
  }
  // Agarrar empieza cuando la mano va llegando o empieza a cerrarse; soltar, lo contrario.
  let grasp = from, back = to;
  while (grasp > a && s.speed[grasp - 1]! < calm && s.t[from]! - s.t[grasp - 1]! < 0.6) grasp--;
  while (back < b && s.speed[back + 1]! < calm && s.t[back + 1]! - s.t[to]! < 0.6) back++;
  const least = Math.min(0.12, span * 0.05), act = Math.max(s.t[from]!, trim[0] + least * 2), release = Math.max(s.t[to]!, act + 0.05);
  const lo = (x: number) => Math.min(Math.max(x, trim[0]), act), hi = (x: number) => Math.max(Math.min(x, trim[1]), release);
  if (tool?.motion === "strike" && !many) sure = Math.min(sure, 0.4);
  return { grasp: lo(Math.min(s.t[grasp]!, act - least)), act, release: Math.min(release, trim[1]), back: hi(Math.max(s.t[back]!, release + least)), source: "auto", confidence: Math.round(sure * 100) / 100 };
}

/** Etiqueta probable y cuánto fiarse. Por debajo de 0,6 no se propone. */
export function proposeLabel(s: Signals, p: Phases, tool: Tool | undefined): { label: Label; confidence: number } | null {
  const a = at(s.t, p.act), b = at(s.t, p.release), spins = strokes(s.twist, a, b), deg = spins.reduce((x, y) => x + y.deg, 0), kinds = tool?.labels ?? [];
  const top = Math.max(...s.speed.slice(a, b + 1), 0);
  let label: Label, sure: number;
  if (spins.length >= 2 && deg > 60) { label = kinds.includes("screw") || !tool || tool.id === "none" ? "screw" : "tighten"; sure = Math.min(0.95, 0.55 + 0.1 * spins.length); }
  else if (tool && kinds.length === 1) { label = kinds[0]!; sure = 0.9; }
  else if (tool?.motion === "strike") { label = "strike"; sure = 0.85; }
  else if (tool?.motion === "power") { label = "screw"; sure = 0.6; }
  else if (s.t[b]! - s.t[a]! > 1.5 && top < 40) { label = "hold"; sure = 0.6; }
  else return null;
  if (tool && tool.id !== "none" && !kinds.includes(label)) return null;
  return sure >= 0.6 ? { label, confidence: Math.round(sure * 100) / 100 } : null;
}

export function measure(s: Signals, p: Phases, rows: HandFrame[], delay: number | null): Stats {
  const a = at(s.t, p.act), b = at(s.t, p.release), spins = strokes(s.twist, a, b), n = spins.length;
  const gone = rows.filter((h) => h.conf <= 0).length, fingers = rows.length * 5;
  const mid = (v: number[]) => [...v].sort((x, y) => x - y)[v.length >> 1] ?? 0, r = (v: number, k = 10) => Math.round(v * k) / k;
  return {
    twist_deg: r(s.driven[b]! - s.driven[a]!), drive_deg: r(mid(spins.map((x) => x.deg))), cycles: n,
    // De un arranque al siguiente: cuenta también el retorno.
    cycle_s: r(n > 1 ? (s.t[spins[n - 1]!.from]! - s.t[spins[0]!.from]!) / (n - 1) : n ? s.t[spins[0]!.to]! - s.t[spins[0]!.from]! : 0, 1000),
    lost: r(gone / Math.max(rows.length, 1), 1000), guessed: r(rows.reduce((x, h) => x + h.seen.filter((v) => v < 0.5).length, 0) / Math.max(fingers, 1), 1000), delay_ms: delay === null ? null : r(delay),
  };
}
