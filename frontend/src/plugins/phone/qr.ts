/** Código QR de un texto corto (hasta 106 letras sencillas): modo de bytes, corrección L, versiones 1 a 5. Devuelve filas de casillas; true = oscura. */
const DATA = [19, 34, 55, 80, 108], CHECK = [7, 10, 15, 20, 26];
const EXP: number[] = [], LOG: number[] = [];
for (let i = 0, x = 1; i < 255; i++) { EXP[i] = x; LOG[x] = i; x <<= 1; if (x > 255) x ^= 0x11d; }
const mul = (a: number, b: number) => (a && b ? EXP[(LOG[a]! + LOG[b]!) % 255]! : 0);

function check(data: number[], n: number): number[] {
  let poly = [1];
  for (let i = 0; i < n; i++) { const next = new Array<number>(poly.length + 1).fill(0); poly.forEach((c, k) => { next[k]! ^= c; next[k + 1]! ^= mul(c, EXP[i]!); }); poly = next; }
  const rest = [...data, ...new Array<number>(n).fill(0)];
  for (let i = 0; i < data.length; i++) { const f = rest[i]!; if (f) poly.forEach((c, k) => { rest[i + k]! ^= mul(c, f); }); }
  return rest.slice(data.length);
}

const MASKS: ((r: number, c: number) => boolean)[] = [
  (r, c) => (r + c) % 2 === 0, (r) => r % 2 === 0, (_, c) => c % 3 === 0, (r, c) => (r + c) % 3 === 0,
  (r, c) => ((r >> 1) + Math.floor(c / 3)) % 2 === 0, (r, c) => ((r * c) % 2) + ((r * c) % 3) === 0,
  (r, c) => (((r * c) % 2) + ((r * c) % 3)) % 2 === 0, (r, c) => (((r + c) % 2) + ((r * c) % 3)) % 2 === 0,
];

/** Cuánto le costaría a una cámara: tiradas largas, manchas y desequilibrio entre claro y oscuro. */
function cost(m: boolean[][]): number {
  const n = m.length;
  let total = 0, dark = 0;
  for (const at of [(i: number, j: number) => m[i]![j]!, (i: number, j: number) => m[j]![i]!]) for (let i = 0; i < n; i++) for (let j = 1, run = 1; j <= n; j++) {
    if (j < n && at(i, j) === at(i, j - 1)) run++;
    else { if (run >= 5) total += run - 2; run = 1; }
  }
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
    if (m[i]![j]) dark++;
    if (i && j && m[i]![j] === m[i - 1]![j] && m[i]![j] === m[i]![j - 1] && m[i]![j] === m[i - 1]![j - 1]) total += 3;
  }
  return total + 10 * Math.floor(Math.abs((dark / (n * n)) * 100 - 50) / 5);
}

export function qr(text: string): boolean[][] {
  const bytes = [...new TextEncoder().encode(text)], v = DATA.findIndex((d) => bytes.length + 2 <= d);
  if (v < 0) throw new Error("Texto demasiado largo para el código");
  const bits: number[] = [], push = (x: number, n: number) => { for (let i = n - 1; i >= 0; i--) bits.push((x >> i) & 1); };
  push(4, 4); push(bytes.length, 8); bytes.forEach((b) => push(b, 8)); push(0, 4);
  const data: number[] = [];
  for (let i = 0; i < bits.length; i += 8) data.push(parseInt(bits.slice(i, i + 8).join("").padEnd(8, "0"), 2));
  for (let k = 0; data.length < DATA[v]!; k++) data.push(k % 2 ? 0x11 : 0xec);
  const stream = [...data, ...check(data, CHECK[v]!)].flatMap((b) => [7, 6, 5, 4, 3, 2, 1, 0].map((i) => ((b >> i) & 1) === 1));

  const n = 21 + 4 * v, base: (boolean | null)[][] = Array.from({ length: n }, () => new Array<boolean | null>(n).fill(null));
  const block = (r0: number, c0: number, half: number, dark: (d: number) => boolean) => { for (let r = -half; r <= half; r++) for (let c = -half; c <= half; c++) if (base[r0 + r]?.[c0 + c] !== undefined) base[r0 + r]![c0 + c] = dark(Math.max(Math.abs(r), Math.abs(c))); };
  for (const [r, c] of [[3, 3], [3, n - 4], [n - 4, 3]] as const) block(r, c, 4, (d) => d !== 2 && d !== 4);
  if (v) block(n - 7, n - 7, 2, (d) => d !== 1);
  for (let i = 8; i < n - 8; i++) { base[6]![i] = i % 2 === 0; base[i]![6] = i % 2 === 0; }
  const spots = (k: number): [number, number][] => [k < 6 ? [8, k] : k < 8 ? [8, k + 1] : k === 8 ? [7, 8] : [14 - k, 8], k < 7 ? [n - 1 - k, 8] : [8, n - 15 + k]];
  for (let k = 0; k < 15; k++) for (const [r, c] of spots(k)) base[r]![c] = false;
  base[n - 8]![8] = true;

  let best: boolean[][] | null = null, least = Infinity;
  MASKS.forEach((mask, which) => {
    const m = base.map((row) => [...row]);
    let at = 0;
    for (let right = n - 1, up = true; right > 0; right -= 2, up = !up) {
      if (right === 6) right--;
      for (let k = 0; k < n; k++) for (const c of [right, right - 1]) { const r = up ? n - 1 - k : k; if (base[r]![c] === null) m[r]![c] = (stream[at++] ?? false) !== mask(r, c); }
    }
    const info = (1 << 3) | which; // 01 = corrección L
    let rest = info << 10;
    for (let i = 14; i >= 10; i--) if ((rest >> i) & 1) rest ^= 0x537 << (i - 10);
    const format = ((info << 10) | rest) ^ 0x5412;
    for (let k = 0; k < 15; k++) for (const [r, c] of spots(k)) m[r]![c] = ((format >> (14 - k)) & 1) === 1;
    const done = m as boolean[][], c = cost(done);
    if (c < least) { least = c; best = done; }
  });
  return best!;
}
