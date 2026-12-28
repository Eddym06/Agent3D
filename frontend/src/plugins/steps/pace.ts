/** El ritmo de un paso con herramienta: la pieza se pone en su sitio, la herramienta llega sola, trabaja a tirones con pausas y se aparta.
 *
 * Solo cambia cómo se ve. Por dónde va la pieza lo sigue diciendo path.ts, que es lo que comprueba el servidor. */
import type { Step } from "../../core/contract.gen";
import { APPROACH, reach, windows } from "./path";
import { autoTool, INSERT, metric } from "./tool";

export type Work = "spin" | "swing" | "power" | "strike" | "carry" | "apply" | "melt";
const WORKS: Record<string, Work> = {
  screwdriver_phillips: "spin", screwdriver_slotted: "spin", screwdriver_torx: "spin", hex_key: "swing", torx_key: "swing", combination_wrench: "swing", adjustable_wrench: "swing", ratchet: "swing", torque_wrench: "swing",
  electric_screwdriver: "power", drill: "power", hammer: "strike", mallet: "strike", pliers: "carry", needle_nose: "carry", tweezers: "carry", soldering_iron: "apply", cutter: "apply", caliper: "apply",
};
export const workOf = (tool: string): Work => WORKS[tool] ?? "apply";
/** Lo mismo, sabiendo qué se pone: con un inserto, el soldador no suelda, empuja. */
export const workFor = (tool: string, step: Pick<Step, "tool">, names: readonly string[]): Work => (tool === "soldering_iron" && (/insert/i.test(step.tool ?? "") || names.every((n) => INSERT.test(n))) ? "melt" : workOf(tool));
/** Largo habitual de un inserto según su rosca, mm. */
const DEEP: Record<string, number> = { 2: 4, 2.5: 5.7, 3: 5.7, 4: 8.1, 5: 9.5, 6: 12.7, 8: 12.7 };
const turning = (w: Work) => w === "spin" || w === "swing" || w === "power";

/** Lo que dura cada pieza, como poco: menos no da tiempo a ver las pausas. s */
export const LEAST: Record<Work, number> = { spin: 3.8, swing: 4.4, power: 3.2, strike: 3.4, carry: 2.8, apply: 3.2, melt: 5.6 };
/** Lo que gira una llave en cada tirón, grados: el hexágono vuelve a encajar igual. */
export const SWING = 60;

const clamp = (x: number) => Math.min(Math.max(x, 0), 1);
const ease = (a: number, b: number, x: number) => { const k = clamp((x - a) / (b - a)); return k * k * (3 - 2 * k); };

/** Momentos del paso, de 0 a 1: pieza en su sitio, llega la herramienta, empieza y acaba el trabajo, se va. */
const BEATS: Record<Work, { set: number; come: number; seat: number; from: number; to: number; go: number }> = {
  spin: { set: 0.2, come: 0.24, seat: 0.4, from: 0.44, to: 0.87, go: 0.9 }, swing: { set: 0.17, come: 0.21, seat: 0.35, from: 0.38, to: 0.88, go: 0.91 }, power: { set: 0.24, come: 0.28, seat: 0.46, from: 0.52, to: 0.84, go: 0.89 },
  strike: { set: 0.24, come: 0.28, seat: 0.42, from: 0.45, to: 0.87, go: 0.9 }, carry: { set: 0, come: 0, seat: 0.14, from: 0.2, to: 0.76, go: 0.88 }, apply: { set: 0.32, come: 0.36, seat: 0.5, from: 0.53, to: 0.87, go: 0.9 },
  melt: { set: 0.24, come: 0.38, seat: 0.5, from: 0.54, to: 0.84, go: 0.91 },
};
/** Tirones, y qué parte de cada uno avanza; el resto es la pausa o la vuelta. */
const BURSTS: Record<Work, [number, number]> = { spin: [4, 0.7], swing: [5, 0.58], power: [1, 1], strike: [3, 0.14], carry: [1, 1], apply: [1, 1], melt: [1, 1] };

export interface Pace { work: Work; /** Trozo final del recorrido que entra a golpes, 0–1. */ gap: number }

/** El ritmo de un paso, o null si no lleva herramienta: entonces la pieza va seguida. */
export function paceOf(step: Step, names: readonly string[]): Pace | null {
  const tool = autoTool(step, names);
  if (!tool) return null;
  // El inserto se presenta en la boca con la punta dentro; lo demás lo mete el soldador.
  const work = workFor(tool.id, step, names), last = work === "melt" ? 0.8 * (DEEP[String(metric(names[0] ?? "") ?? 3)] ?? 5.7) : 6;
  return { work, gap: Math.min(work === "melt" ? 0.6 : 0.3, last / Math.max(reach(step), 1e-6)) };
}
/** Segundos que dura el paso entero a velocidad normal, con lo que tarda la herramienta. */
export function seconds(step: Step): number {
  const pace = paceOf(step, step.parts), each = Math.max(step.duration ?? 1.2, pace ? LEAST[pace.work] : 0);
  return each * (new Set(windows(step).map((w) => w[1])).size || 1);
}

/** Dónde va la pieza de su recorrido (0–1) cuando el paso va por `u`. */
export function travel({ work, gap }: Pace, u: number): number {
  const b = BEATS[work], [n, part] = BURSTS[work];
  if (work === "carry") return ease(b.from, b.to, u);
  const start = turning(work) ? APPROACH : work === "strike" || work === "melt" ? 1 - gap : 1;
  if (u < b.from) return start * ease(0, b.set, u);
  const x = clamp((u - b.from) / (b.to - b.from)) * n, i = Math.min(Math.floor(x), n - 1), f = x - i;
  // El martillo empuja al final de cada golpe; lo demás, al principio de cada tirón.
  const k = work === "strike" ? ease(1 - part, 1, f) : work === "power" ? f : work === "melt" ? ease(0, 1, f) : ease(0, part, f);
  return start + ((1 - start) * (i + k)) / n;
}

/** Lo contrario: a qué momento del paso corresponde un punto del recorrido. Sirve para saltar a un choque. */
export function momentOf(p: Pace, at: number): number {
  let lo = 0, hi = 1;
  for (let i = 0; i < 30; i++) { const m = (lo + hi) / 2; if (travel(p, m) < at) lo = m; else hi = m; }
  return hi;
}

/** Vueltas que se enseñan. Las de verdad serían un borrón; con llave, justo las que da la llave. */
export function shownTurns(work: Work, turns: number): number {
  if (work === "power") return turns;
  const most = work === "swing" ? (BURSTS.swing[0] * SWING) / 360 : BURSTS.spin[0] * 1.25;
  return Math.sign(turns) * (work === "swing" ? most : Math.min(Math.abs(turns), most));
}

export interface ToolMoment { /** 1 = lejos, 0 = apoyada. */ away: number; /** Grados de la llave alrededor del eje; negativo aprieta. */ swing: number; /** 0–1, levantada para volver o para golpear. */ raise: number; /** 0–1, boca abierta. */ open: number; /** −1 a 1, a lo largo de su filo. */ slide: number; opacity: number }

/** Qué hace la herramienta en ese momento, o null si no está. */
export function toolAt(work: Work, u: number): ToolMoment | null {
  const b = BEATS[work], [n, part] = BURSTS[work], out = u > b.go;
  if (u < b.come || u >= 1) return null;
  const k = clamp((u - b.come) / (b.seat - b.come));
  // Llega, se para un instante encima y se apoya.
  const away = out ? ease(b.go, 1, u) : k < 0.7 ? 1 - 0.88 * ease(0, 0.7, k) : 0.12 * (1 - ease(0.8, 1, k));
  const m: ToolMoment = { away, swing: SWING / 2, raise: 0, open: 0, slide: 0, opacity: ease(0, 0.35, k) * (1 - ease(b.go + (1 - b.go) * 0.45, 1, u)) };
  const x = clamp((u - b.from) / (b.to - b.from)) * n, i = Math.min(Math.floor(x), n - 1), f = x - i, busy = u >= b.from && u <= b.to;
  if (work === "swing") {
    const last = i === n - 1, back = last ? 0 : ease(part + 0.06, 0.96, f);
    m.swing = SWING * (0.5 - ease(0, part, f) + back);
    m.raise = busy && !last && f > part ? Math.sin(Math.PI * clamp((f - part) / (1 - part))) : 0;
  } else if (work === "strike") m.raise = busy ? (f < 1 - part ? ease(0, 0.55, f) : 1 - ((f - 1 + part) / part) ** 2) : 0;
  else if (work === "carry") m.open = 1 - ease(b.come + (b.seat - b.come) * 0.75, b.from - 0.01, u) + ease(b.to + 0.04, b.go, u);
  else if (work === "apply") m.slide = busy ? Math.sin(2 * Math.PI * f) * (1 - Math.abs(2 * f - 1) ** 6) : 0;
  return m;
}

/** La segunda herramienta. Sujetando: llega antes que la que aprieta y se va después. Con pinzas: trae el inserto, lo suelta en la boca y se aparta para dejar sitio al soldador. */
export function helperAt(kind: "hold" | "tweeze", u: number): { away: number; opacity: number; open: number } | null {
  if (u >= 1) return null;
  if (kind === "tweeze") {
    const b = BEATS.melt;
    if (u > b.come) return null;
    return { away: ease(b.set + 0.05, b.come, u), opacity: ease(0, 0.04, u) * (1 - ease(b.set + 0.09, b.come, u)), open: ease(b.set + 0.01, b.set + 0.05, u) };
  }
  return { away: Math.max(1 - ease(0.04, 0.2, u), ease(0.94, 1, u)), opacity: ease(0.04, 0.12, u) * (1 - ease(0.95, 1, u)), open: 0 };
}
