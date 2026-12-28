/** La herramienta trabajando sola: llega por encima, se apoya, hace su trabajo y se aparta. Sin manos. */
import { Matrix4, Vector3 } from "three";
import { helperAt, type ToolMoment, type Work } from "../steps/pace";
import { type Target, workAt } from "./play";
import type { Handle } from "./types";

/** Desde dónde llega, mm. */
const AWAY = 85;
/** Lo que se levanta una llave para volver a encajar, mm. */
const LIFT = 9;
/** Lo que sube el martillo antes de golpear, radianes. */
const WINDUP = 0.55;

const turnX = (y: number, a: number) => new Matrix4().makeTranslation(0, y, 0).multiply(new Matrix4().makeRotationX(a)).multiply(new Matrix4().makeTranslation(0, -y, 0));

/** Un tornillo pequeño se aprieta con uno de precisión: más corto y fino, con la punta de su medida. */
export function sized(tool: string, size: string | null, head: number | undefined): { size: string | null; scale: number } {
  const hex = tool === "screwdriver_phillips" && /^H([\d.]+)$/.exec(size ?? "");
  return hex && head !== undefined && head < 7 ? { size: `H${Number(hex[1]) / FINE}`, scale: FINE } : { size, scale: 1 };
}
const FINE = 0.6;

/** Dónde está la herramienta en el mundo. `carry` es lo que se ha movido la pieza desde su sitio, sin el giro de la rosca. */
export function toolWorld(work: Work, target: Target, m: ToolMoment, handle: Handle | null, carry: Matrix4, scale = 1): Matrix4 {
  const local = new Matrix4().makeTranslation(new Vector3(0, 0, (AWAY / scale) * m.away + (work === "swing" ? LIFT * m.raise : 0)));
  if (work === "swing") local.multiply(new Matrix4().makeRotationZ((m.swing * Math.PI) / 180));
  // El martillo gira por donde se cogería: así la cabeza cae en arco y pega de plano.
  else if (work === "strike") local.multiply(turnX(handle?.to[1] ?? 0, -WINDUP * m.raise));
  else if (work === "apply") local.multiply(new Matrix4().makeTranslation(0, 7 * m.slide, 0));
  return workAt(target, 0, scale, carry).multiply(local);
}

/** Una pinza baja inclinada para dejar ver la pieza, y agarra por los lados: la cara plana queda hacia fuera. */
const LEAN = 0.6;
/** La segunda herramienta: la que sujeta por detrás o la pinza que trae el inserto. null si en ese momento no está. */
export function helperWorld(kind: "hold" | "tweeze", target: Target, u: number, carry: Matrix4, grab = 1.8): { world: Matrix4; opacity: number; open: number } | null {
  const m = helperAt(kind, u);
  if (!m) return null;
  const local = new Matrix4();
  let from = target;
  if (kind === "tweeze") {
    // Baja desde arriba, con una punta a cada lado del inserto.
    const z = new Vector3(...target.axis).normalize(), side = z.clone().cross(new Vector3(0, 0, 1));
    if (side.length() > 0.1) from = { ...target, side: side.toArray() };
    local.makeTranslation(0, 0, -grab).multiply(new Matrix4().makeRotationY(LEAN));
  }
  const at = workAt(from, 0, 1, carry);
  return { world: at.multiply(local).multiply(new Matrix4().makeTranslation(0, 0, AWAY * m.away)), opacity: m.opacity, open: m.open };
}
