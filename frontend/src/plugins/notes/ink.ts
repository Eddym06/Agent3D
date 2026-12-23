/** Trazos a mano: puntos en fracciones de la vista, para que valgan con cualquier tamaño de ventana. */
import type { Stroke } from "../../core/contract.gen";

export type Point = [number, number];

/** Quita los puntos que no cambian la forma (Douglas-Peucker). `tolerance` en píxeles. */
export function simplify(p: Point[], tolerance: number): Point[] {
  if (p.length < 3) return p;
  const keep = new Uint8Array(p.length), stack: [number, number][] = [[0, p.length - 1]];
  keep[0] = keep[p.length - 1] = 1;
  while (stack.length) {
    const [a, b] = stack.pop()!, [ax, ay] = p[a]!, dx = p[b]![0] - ax, dy = p[b]![1] - ay, l = dx * dx + dy * dy;
    let worst = tolerance, at = -1;
    for (let i = a + 1; i < b; i++) {
      const x = p[i]![0] - ax, y = p[i]![1] - ay, k = l ? Math.min(Math.max((x * dx + y * dy) / l, 0), 1) : 0, d = Math.hypot(x - dx * k, y - dy * k);
      if (d > worst) { worst = d; at = i; }
    }
    if (at > 0) { keep[at] = 1; stack.push([a, at], [at, b]); }
  }
  return p.filter((_, i) => keep[i]);
}

/** De píxeles del visor a fracciones de una vista de esa proporción. */
export function toView(p: Point[], w: number, h: number): Point[] {
  const r = (v: number) => Math.round(v * 1e4) / 1e4;
  return p.map(([x, y]) => [r(x / w), r(y / h)]);
}

/** Dónde cae un punto de la vista guardada en un visor de otra proporción: el alto manda y se centra, igual que la cámara. */
export const place = ([x, y]: readonly number[], aspect: number, w: number, h: number): Point => [w / 2 + (x! - 0.5) * aspect * h, y! * h];

/** Curva suave que pasa por los puntos medios. */
export function path(points: Point[]): string {
  const f = (v: number) => v.toFixed(1), [first, ...rest] = points;
  if (!first) return "";
  if (!rest.length) return `M${f(first[0])} ${f(first[1])}h0.01`;
  if (rest.length === 1) return `M${f(first[0])} ${f(first[1])}L${f(rest[0]![0])} ${f(rest[0]![1])}`;
  let d = `M${f(first[0])} ${f(first[1])}`;
  for (let i = 1; i < points.length - 1; i++) {
    const [x, y] = points[i]!, [nx, ny] = points[i + 1]!, end = i === points.length - 2;
    d += `Q${f(x)} ${f(y)} ${f(end ? nx : (x + nx) / 2)} ${f(end ? ny : (y + ny) / 2)}`;
  }
  return d;
}

export interface Curve { d: string; color: string; width: number }
/** Las figuras de la IA (flechas, recuadros) tienen pocos puntos y esquinas: no se redondean. */
export function curves(strokes: Stroke[], aspect: number, w: number, h: number): Curve[] {
  return strokes.map((s) => {
    const p = s.points.map((q) => place(q, aspect, w, h));
    const d = p.length <= 5 && p.length > 1 ? `M${p.map((q) => q.map((v) => v.toFixed(1)).join(" ")).join("L")}` : path(p);
    return { d, color: s.color ?? "#2f78d4", width: Math.max(((s.width ?? 3) * aspect * h) / 1000, 1.5) };
  });
}
