/** Las condiciones de una prueba de función, en palabras y con su cifra. Lo pedido está en el requisito; lo medido, en su respuesta. */
import { num, t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { DOFS } from "../motion/kinematics";
import type { Row, Status } from "./state";

export interface Expect {
  of: "value" | "velocity" | "force" | "torque" | "motor" | "contact" | "slip" | "turn" | "rise";
  when: "always" | "sometime" | "end";
  joint?: string | null; a?: string | null; b?: string | null; min?: number | null; max?: number | null; start?: number | null; end?: number | null;
}
export interface Result { status: Status; text: string; value?: number; unit?: string; at?: number; lap?: number }
export interface Line { status: Status; name: string; detail: string; value: string }

const figure = (v: number) => num(v, Math.abs(v) < 1 ? 3 : 2);
export const seconds = (v: number) => num(v, 2);
/** El servidor escribe «deg» y «N*m». */
const pretty = (unit: string) => unit.replace("deg", "°").replace("*", "·");
const withUnit = (v: string, unit: string) => (unit ? `${v}${unit.startsWith("°") ? "" : " "}${unit}` : v);

function unitOf(e: Expect): string {
  const joint = e.joint ? useStore.getState().document?.joints[e.joint] : undefined, turns = joint ? DOFS[joint.type].startsWith("r") : false;
  switch (e.of) {
    case "contact": case "force": return "N";
    case "torque": return "N·m";
    case "slip": case "rise": return "mm";
    case "turn": return "°";
    default: return !joint ? "" : e.of === "motor" ? (turns ? "N·m" : "N") : (turns ? "°" : "mm") + (e.of === "velocity" ? "/s" : "");
  }
}

function nameOf(e: Expect): string {
  const doc = useStore.getState().document, part = (id?: string | null) => (id && doc?.parts[id]?.name) || "?";
  if (e.joint) return t(`checks.expect.${e.of}`, { a: doc?.joints[e.joint]?.name ?? "?" });
  return t(`checks.expect.${e.of}${e.b || e.of === "rise" ? "" : ".alone"}`, { a: part(e.a), b: part(e.b) });
}

function bound(e: Expect, unit: string): string {
  const low = e.min != null ? figure(e.min) : null, high = e.max != null ? figure(e.max) : null;
  if (low !== null && high !== null) return t("checks.expect.between", { a: low, b: withUnit(high, unit) });
  return low !== null ? t("checks.expect.least", { a: withUnit(low, unit) }) : t("checks.expect.most", { a: withUnit(high ?? "?", unit) });
}

function span(e: Expect): string {
  const from = e.start ?? 0;
  if (e.when === "end") return e.end != null ? t("checks.expect.at", { a: seconds(e.end) }) : t("checks.expect.end");
  const part = e.end != null ? t("checks.expect.range", { a: seconds(from), b: seconds(e.end) }) : from ? t("checks.expect.since", { a: seconds(from) }) : "";
  return e.when === "always" ? part || t("checks.expect.always") : [t("checks.expect.sometime"), part].filter(Boolean).join(", ");
}

/** Cuándo falló: el instante de la simulación entera, que es el que lleva la franja de tiempo. */
function moment(at: number, lap: number, laps: boolean): string {
  return t(laps ? "checks.expect.lap" : "checks.expect.at", { a: seconds(at), k: lap });
}

function detail(e: Expect, got: Result | undefined, laps: boolean): string {
  if (got?.status === "unknown") { const own = t("checks.say.unknown"); return own === "checks.say.unknown" ? got.text : own; }
  const asked = bound(e, got ? "" : unitOf(e));
  if (got?.status !== "fail" || got.at === undefined) return `${asked}, ${span(e)}`;
  const when = moment(got.at, got.lap ?? 1, laps);
  if (e.when === "always") return `${asked} · ${when}`;
  return `${asked}, ${span(e)}${e.when === "sometime" ? ` · ${t("checks.expect.nearest", { a: when })}` : laps ? ` · ${when}` : ""}`;
}

/** Una línea por condición. Sin medir o desfasada, dice lo que se pide y nada más. */
export function lines(row: Row): Line[] {
  const laps = Number(row.rule.repeat) > 1, doc = useStore.getState().document;
  const out = ((row.rule.expect ?? []) as Expect[]).map((e, i): Line => {
    const got = row.expect?.[i];
    return { status: got?.status ?? "unknown", name: nameOf(e), detail: detail(e, got, laps), value: got?.value === undefined ? "" : withUnit(figure(got.value), pretty(got.unit ?? "")) };
  });
  const hit = row.crossed;
  if (hit) out.unshift({ status: "fail", name: t("checks.expect.crossed", { a: doc?.parts[hit.a]?.name ?? "?", b: doc?.parts[hit.b]?.name ?? "?" }), detail: t("checks.expect.at", { a: seconds(hit.at) }), value: "" });
  return out;
}

/** Con las condiciones a la vista, repetirlas encima sobra: basta con cuántas fallan. Vacío si no falla ninguna o solo había una. */
export function tally(row: Row): string {
  const every = row.expect ?? [], bad = every.filter((e) => e.status === "fail").length;
  return bad && every.length > 1 ? t("checks.expect.tally", { n: bad, k: every.length }) : "";
}
