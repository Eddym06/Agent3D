/** Textos. Cada plugin registra los suyos bajo su propio prefijo. Español por defecto. */
export type Locale = "es" | "en";
export type Messages = Record<string, string>;

const table: Record<Locale, Messages> = { es: {}, en: {} };
let locale: Locale = "es";

export function setLocale(next: Locale) {
  locale = next;
  if (typeof document !== "undefined") document.documentElement.lang = next;
}

export function addMessages(messages: Partial<Record<Locale, Messages>>) {
  for (const key of Object.keys(messages) as Locale[]) Object.assign(table[key], messages[key]);
}

/** t("viewer.count", { n: 3 }) con «{n} piezas». Con n = 1 usa la clave «viewer.count.one» si existe. */
export function t(key: string, vars?: Record<string, string | number>): string {
  const pick = (k: string) => table[locale][k] ?? table.es[k];
  const text = (vars?.n === 1 ? pick(`${key}.one`) : undefined) ?? pick(key) ?? key;
  return vars ? text.replace(/\{(\w+)\}/g, (_, k: string) => String(vars[k] ?? `{${k}}`)) : text;
}

/** Con grouping = false sirve para campos editables: lo que se muestra se puede volver a leer. Nunca escribe «-0». */
export function num(value: number, digits = 2, grouping = true): string {
  return new Intl.NumberFormat(locale, { maximumFractionDigits: digits, signDisplay: "negative", ...(grouping ? {} : { useGrouping: false }) }).format(value);
}
