/** Avisos del servidor en inglés. El servidor y la IA hablan en español; aquí solo cambia lo que se ve, nunca los datos.
 * La tabla la hace `scripts/avisos.py`; este módulo solo se carga con la interfaz en inglés. */
import table from "./avisos.en.json";

interface Template { pattern: RegExp; order: number[]; english: string; weight: number }
const WORD = /\p{L}{3,}/gu;
const PARTS = /( · |(?<=[.;:])\s+)/;
const SEEN = ["aria-label", "title", "placeholder", "data-tip"];
const LEAVE = "textarea, pre, code, script, style, [contenteditable]";

/** Traduce un texto entero o por frases; null si no hay nada que cambiar. */
export function translator(entries: Record<string, string>): (text: string) => string | null {
  const exact = new Map<string, string>(), byWord = new Map<string, Template[]>(), cache = new Map<string, string | null>();
  for (const [spanish, english] of Object.entries(entries)) {
    if (spanish === english) continue;
    if (!/\{\d\}/.test(spanish)) { exact.set(spanish, english); continue; }
    const bits = spanish.split(/\{(\d+)\}/), literal = bits.filter((_, i) => i % 2 === 0);
    // Se busca por su palabra entera más larga: así cada texto se compara con pocas plantillas.
    const word = literal.flatMap((s, i) => [...s.matchAll(WORD)].filter((m) => (i === 0 || m.index > 0) && (i === literal.length - 1 || m.index + m[0].length < s.length)).map((m) => m[0]))
      .sort((a, b) => b.length - a.length)[0];
    if (!word) continue;
    const entry: Template = {
      pattern: new RegExp(`^${bits.map((s, i) => (i % 2 ? "(.*?)" : s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))).join("")}$`, "s"),
      order: bits.filter((_, i) => i % 2).map(Number), english, weight: literal.join("").length,
    };
    byWord.set(word, [...(byWord.get(word) ?? []), entry]);
  }
  for (const list of byWord.values()) list.sort((a, b) => b.weight - a.weight);

  /** Con `strict` no vale una plantilla cuyo hueco se haya tragado otra frase. */
  const whole = (text: string, strict = false): string | null => {
    const same = exact.get(text);
    if (same !== undefined) return same;
    let best: Template | undefined, found: RegExpExecArray | null = null;
    for (const word of new Set(text.match(WORD))) for (const x of byWord.get(word) ?? []) {
      if (best && x.weight <= best.weight) break;
      const m = x.pattern.exec(text);
      if (m && !(strict && m.slice(1).some((v) => /[.;:]\s/.test(v)))) { best = x; found = m; break; }
    }
    if (!best || !found) return null;
    const values = new Map(best.order.map((n, i) => [n, found[i + 1]!]));
    return best.english.replace(/(\p{L}?)\{(\d+)\}/gu, (_, before: string, n: string) => {
      const value = values.get(Number(n)) ?? "";
      if (before && /^(e?s|e?n)$/.test(value)) return before + (value.endsWith("s") ? "s" : "");  // Plurales: «pieza{s}»
      return before + (/^-?\d+,\d+( \S+)?$/.test(value) ? value.replace(",", ".") : say(value) ?? value);
    });
  };
  const say = (text: string): string | null => {
    if (!/\p{L}{3}/u.test(text)) return null;
    const known = cache.get(text);
    if (known !== undefined) return known;
    const [, before, body, after] = /^(\s*)(.*?)(\s*)$/s.exec(text)!;
    let out = whole(body!, true);
    if (out === null && PARTS.test(body!)) {
      const done = body!.split(PARTS).map((s, i) => (i % 2 ? s : whole(s) ?? s)).join("");
      if (done !== body) out = done;
    }
    out ??= whole(body!);
    const result = out === null ? null : before + out + after;
    if (cache.size > 4000) cache.clear();
    cache.set(text, result);
    return result;
  };
  return say;
}

/** Vigila la página y cambia los avisos según aparecen. Escribe en el mismo nodo: React no lo nota y, si el texto cambia, se traduce otra vez. */
export function watch(root: Node, say: (text: string) => string | null): () => void {
  const text = (n: Text) => {
    if (n.parentElement?.closest(LEAVE)) return;
    const out = say(n.data);
    if (out !== null && out !== n.data) n.data = out;
  };
  const labels = (el: Element) => {
    for (const a of SEEN) {
      const old = el.getAttribute(a), out = old && say(old);
      if (out && out !== old) el.setAttribute(a, out);
    }
  };
  const all = (n: Node) => {
    if (n instanceof Text) return text(n);
    if (!(n instanceof Element)) return;
    labels(n);
    const walk = document.createTreeWalker(n, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    while (walk.nextNode()) if (walk.currentNode instanceof Text) text(walk.currentNode); else labels(walk.currentNode as Element);
  };
  const observer = new MutationObserver((changes) => {
    for (const c of changes) {
      if (c.type === "characterData") text(c.target as Text);
      else if (c.type === "attributes") labels(c.target as Element);
      else c.addedNodes.forEach(all);
    }
  });
  all(root);
  observer.observe(root, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: SEEN });
  return () => observer.disconnect();
}

export const speakEnglish = () => watch(document.documentElement, translator(table));
