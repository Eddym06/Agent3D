// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const run = vi.hoisted(() => vi.fn(async (_name: string, _params?: unknown): Promise<unknown> => undefined));
vi.mock("../../core/api", async (real) => ({ ...(await real<object>()), run }));
vi.mock("../viewer/state", () => ({ select: vi.fn() }));
import { addMessages, setLocale } from "../../core/i18n";
import { useStore } from "../../core/store";
import { lines, tally } from "./expect";
import { messages } from "./messages";
import { ChecksPanel } from "./Panel";
import { type Row, useChecks } from "./state";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
addMessages(messages);

const document_ = { parts: { dedo: { id: "dedo", name: "Dedo" }, bloque: { id: "bloque", name: "Bloque" } }, joints: { j: { id: "j", name: "Giro", type: "revolute" } }, ext: {} } as never;
const row = {
  id: "rq_1", name: "", why: "", author: "agent", status: "fail", text: "Lo que se desliza «Bloque» respecto a «Dedo»: 2,4 mm.", value: 2, limit: 4, parts: ["bloque", "dedo"], run: "run_1", at: 2.1,
  rule: { kind: "function", repeat: 2, expect: [
    { of: "contact", a: "dedo", b: "bloque", min: 8, max: null, when: "always", start: 0.4, end: 0.85 },
    { of: "slip", a: "bloque", b: "dedo", min: null, max: 1, when: "always", start: 0, end: null },
    { of: "value", joint: "j", min: 40, max: null, when: "sometime", start: 0, end: null },
    { of: "contact", a: "bloque", b: null, min: null, max: 0.1, when: "end", start: 0, end: null }] },
  expect: [
    { status: "pass", text: "", value: 9.81, unit: "N", at: 0.5, lap: 1 }, { status: "fail", text: "", value: 2.4, unit: "mm", at: 2.1, lap: 2 },
    { status: "fail", text: "", value: 30, unit: "deg", at: 2.3, lap: 2 }, { status: "unknown", text: "No se calcula el apriete." }],
} as unknown as Row;

beforeEach(() => { setLocale("es"); run.mockClear(); useStore.setState({ document: document_ }); });
let root: ReturnType<typeof createRoot> | null = null;
afterEach(() => { act(() => root?.unmount()); root = null; document.body.innerHTML = ""; useStore.setState({ document: null }); });

it("cada condición dice qué se pedía, qué salió y cuándo falló", () => {
  expect(lines(row)).toEqual([
    { status: "pass", name: "Apriete, Dedo y Bloque", detail: "8 o más, de 0,4 a 0,85 s", value: "9,81 N" },
    { status: "fail", name: "Bloque resbala en Dedo", detail: "1 como mucho · vuelta 2, a los 2,1 s", value: "2,4 mm" },
    { status: "fail", name: "Giro, posición", detail: "40 o más, en algún momento · lo más cerca, vuelta 2, a los 2,3 s", value: "30°" },
    { status: "unknown", name: "Apriete, Bloque y el suelo", detail: "No se calcula el apriete.", value: "" }]);
  expect(tally(row)).toBe("Fallan 2 de 4 condiciones");
});

it("sin medir dice solo lo que se pide, con su unidad", () => {
  const fresh = lines({ ...row, status: "unknown", expect: undefined, run: undefined, at: undefined });
  expect(fresh.map((x) => x.detail)).toEqual(["8 N o más, de 0,4 a 0,85 s", "1 mm como mucho, todo el tiempo", "40° o más, en algún momento", "0,1 N como mucho, al acabar"]);
  expect(fresh.every((x) => x.status === "unknown" && !x.value)).toBe(true);
});

it("dos piezas que se atraviesan van las primeras", () => {
  expect(lines({ ...row, crossed: { a: "dedo", b: "bloque", at: 0.3 } })[0]).toEqual({ status: "fail", name: "Dedo y Bloque se atraviesan", detail: "a los 0,3 s", value: "" });
});

it("todo tiene texto en los dos idiomas", () => {
  setLocale("en");
  expect(lines(row).some((x) => /checks\.|vuelta|calcula/.test(x.name + x.detail))).toBe(false);
  const keys = (m: Record<string, string>) => Object.keys(m).filter((k) => /^checks\.(expect|watch)/.test(k));
  expect(keys(messages.en)).toEqual(keys(messages.es));
});

it("al abrir un requisito que falla se ven sus condiciones y el botón lleva a ese instante", () => {
  const box = document.body.appendChild(document.createElement("div"));
  useChecks.setState({ rows: [row], loaded: true, focus: null, counts: { pass: 0, fail: 1, unknown: 0 } });
  root = createRoot(box);
  act(() => root!.render(<ChecksPanel />));
  expect(box.querySelector(".checks-expect")).toBeNull();
  act(() => box.querySelector<HTMLButtonElement>(".checks-item")!.click());
  expect(box.querySelectorAll(".checks-expect li")).toHaveLength(4);
  expect(box.textContent).toContain("Fallan 2 de 4 condiciones");
  const go = [...box.querySelectorAll("button")].find((b) => b.textContent === "Ver el fallo, 2,1 s")!;
  act(() => go.click());
  expect(run).toHaveBeenCalledWith("motion.playback", { run: "run_1", action: "seek", time: 2.1 });
});
