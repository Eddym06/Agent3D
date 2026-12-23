/** Colores para leer código de Arduino. No es un analizador: reconoce comentarios, textos, números, directivas y palabras del lenguaje. */
export type Token = { text: string; kind: "" | "comment" | "string" | "number" | "directive" | "word" };

const WORDS = new Set(("bool boolean break byte case char class const constexpr continue default delay delete do double else enum explicit extern false float for goto if inline int int8_t " +
  "int16_t int32_t int64_t long loop namespace new nullptr operator override private protected public return setup short signed sizeof static String struct switch template this true typedef " +
  "uint8_t uint16_t uint32_t uint64_t union unsigned using virtual void volatile while word HIGH LOW INPUT OUTPUT INPUT_PULLUP").split(" "));
const PATTERN = /(\/\/.*|\/\*[^]*?(?:\*\/|(?![^])))|("(?:\\.|[^"\\\n])*"?|'(?:\\.|[^'\\\n])*'?)|(^[ \t]*#[^\n/]*)|(\b(?:0[xXbB][\da-fA-F]+|\d[\d.]*)[uUlLfF]*\b)|([A-Za-z_]\w*)/gm;

export function tokens(code: string): Token[] {
  const out: Token[] = [];
  const add = (text: string, kind: Token["kind"]) => { if (text) out.push({ text, kind }); };
  let at = 0;
  for (const m of code.matchAll(PATTERN)) {
    add(code.slice(at, m.index), "");
    add(m[0], m[1] ? "comment" : m[2] ? "string" : m[3] ? "directive" : m[4] ? "number" : WORDS.has(m[5]!) ? "word" : "");
    at = m.index + m[0].length;
  }
  add(code.slice(at), "");
  return out;
}

/** Los mismos trozos, repartidos en líneas. */
export function lines(code: string): Token[][] {
  const out: Token[][] = [[]];
  for (const tk of tokens(code)) tk.text.split("\n").forEach((text, i) => {
    if (i) out.push([]);
    if (text) out.at(-1)!.push({ text, kind: tk.kind });
  });
  return out;
}
