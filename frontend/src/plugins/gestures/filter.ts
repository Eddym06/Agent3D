/** Quitar el temblor sin arrastrar el movimiento: filtro One Euro (Casiez, Roussel y Vogel, 2012), escrito a partir de su fórmula. */

const alpha = (cutoff: number, dt: number) => { const r = 2 * Math.PI * cutoff * dt; return r / (r + 1); };

/** Quieto filtra mucho; al moverse deprisa, casi nada. `min` en Hz; `beta`, Hz por unidad y segundo. */
export class OneEuro {
  private x: number[] | null = null;
  private dx: number[] = [];
  private last = 0;
  constructor(private min: number, private beta: number, private slow = 1) {}

  /** `t` en segundos. Tras un hueco largo empieza de cero en vez de cruzar la pantalla. */
  push(v: readonly number[], t: number, gap = 0.35): number[] {
    const dt = t - this.last;
    if (!this.x || dt > gap || dt <= 0) {
      if (!this.x || dt > gap) { this.x = [...v]; this.dx = v.map(() => 0); this.last = t; }
      return [...this.x];
    }
    this.last = t;
    const d = alpha(this.slow, dt);
    this.x = this.x.map((old, i) => {
      this.dx[i] = this.dx[i]! + d * ((v[i]! - old) / dt - this.dx[i]!);
      return old + alpha(this.min + this.beta * Math.abs(this.dx[i]!), dt) * (v[i]! - old);
    });
    return [...this.x];
  }
  reset() { this.x = null; }
}

/** Con la toma ya entera no hace falta ir con retraso: pasa el filtro adelante y atrás y promedia. */
export function smoothBoth(rows: readonly (readonly number[])[], t: readonly number[], min: number, beta: number): number[][] {
  const go = new OneEuro(min, beta), back = new OneEuro(min, beta), n = rows.length, end = t[n - 1] ?? 0;
  const a = rows.map((r, i) => go.push(r, t[i]! + 1, Infinity)), b: number[][] = new Array(n);
  for (let i = n - 1; i >= 0; i--) b[i] = back.push(rows[i]!, end - t[i]! + 1, Infinity);
  return a.map((r, i) => r.map((x, k) => (x + b[i]![k]!) / 2));
}

/** Media móvil centrada en el tiempo, para las gráficas y las fases. */
export function average(v: readonly number[], t: readonly number[], half: number): number[] {
  let a = 0, b = 0, sum = 0;
  return v.map((_, i) => {
    while (b < v.length && t[b]! <= t[i]! + half) sum += v[b++]!;
    while (t[a]! < t[i]! - half) sum -= v[a++]!;
    return sum / (b - a);
  });
}
