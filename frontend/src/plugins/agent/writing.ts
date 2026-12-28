/** Lo que la IA escribe se ve aparecer línea a línea. Lo que ya estaba escrito se enseña de golpe; solo se teclea lo nuevo. */
export interface Line { text: string; fresh: boolean }

/** Marca qué líneas son nuevas respecto a lo que había. */
export function compare(text: string, before: string): Line[] {
  const left = new Map<string, number>();
  for (const l of before.split("\n")) left.set(l, (left.get(l) ?? 0) + 1);
  return text.replace(/\r/g, "").split("\n").map((l) => {
    const n = left.get(l) ?? 0;
    if (n) left.set(l, n - 1);
    return { text: l, fresh: n === 0 && l.trim() !== "" };
  });
}

/** Letras por segundo: lo corto se lee, lo largo no hace esperar. */
export const pace = (letters: number, most = 12) => Math.max(140, letters / most);

/** Cuántas letras nuevas caben ya en cada línea, tras escribir `n`. La primera sin acabar es donde está el cursor. */
export function typed(lines: readonly Line[], n: number): { shown: number[]; at: number } {
  let left = Math.floor(n), at = -1;
  const shown = lines.map((l, i) => {
    if (!l.fresh) return l.text.length;
    const k = Math.min(l.text.length, left);
    left -= k;
    if (k < l.text.length && at < 0) at = i;
    return k;
  });
  return { shown, at: at < 0 ? lines.length - 1 : at };
}
