import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest";
vi.mock("../core/api", () => ({ run: vi.fn(), onEvent: vi.fn() }));
import type { Event } from "../core/contract.gen";
import { addMessages } from "../core/i18n";
import type { Store } from "../core/store";
import { designs, GONE, GROW, LATE, LOGO } from "./arrival";
import { en, es } from "./messages";

const doc = (parts: object) => ({ document: { parts }, session: { mode: "assemble" }, status: "online" }) as unknown as Partial<Store>;
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

/** Cada prueba, una ventana nueva. */
async function open(parts: object | null, presence: object) {
  vi.stubGlobal("fetch", vi.fn(async () => ({ json: async () => presence })));
  vi.stubGlobal("matchMedia", () => ({ matches: true }));
  vi.resetModules();
  const fresh = await import("./arrival"), view = await import("./Entry"), store = await import("../core/store"), i18n = await import("../core/i18n");
  i18n.addMessages({ es, en });
  store.useStore.setState(parts ? doc(parts) : { document: null, status: "connecting" });
  render(<view.Entry />);
  act(() => fresh.startEntry());
  return { ...fresh, store: store.useStore, phase: () => fresh.useEntry.getState().phase, say: (type: string, data: object, actor = "agent") => act(() => fresh.onEntryEvent({ type, data, actor } as unknown as Event)) };
}
// La primera carga tarda (los iconos): se hace aquí, fuera del reloj de las pruebas.
beforeAll(async () => { addMessages({ es, en }); await import("./Entry"); }, 60_000);
beforeEach(() => { vi.useFakeTimers(); sessionStorage.clear(); });
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

it("con una IA y el proyecto vacío espera, enseña lo que dice y se abre con el primer cambio", { timeout: 30_000 }, async () => {
  const w = await open({}, { working: true, text: "" });
  await pass(LOGO - 50);
  expect(w.phase()).toBe("logo");
  await pass(100);
  expect(w.phase()).toBe("wait");
  expect(screen.getByRole("status").textContent).toBe("Preparando el entorno");
  await pass(5000);
  expect(screen.getByRole("status").textContent).toBe("Preparando la idea");
  await w.say("agent.say", { text: "Pensando cómo giran las ruedas" });
  expect(screen.getByRole("status").textContent).toBe("Pensando cómo giran las ruedas");
  await w.say("agent.intent", { kind: "query", command: "project.get_state" });
  await w.say("agent.intent", { kind: "session", command: "view.set" });
  await w.say("agent.intent", { kind: "edit", command: "project.rename" });
  expect(w.phase()).toBe("wait");
  await w.say("agent.intent", { kind: "edit", command: "forge.create" });
  expect(w.phase()).toBe("grow");
  await pass(GROW + 10);
  expect(w.phase()).toBe("off");
  expect(w.useEntry.getState().inside).toBe(true);
});
it("un proyecto con piezas, o sin ninguna IA, solo enseña el logo", async () => {
  for (const [parts, working] of [[{ p: {} }, true], [{}, false]] as const) {
    const w = await open(parts, { working, text: "" });
    await pass(LOGO + 10);
    expect(w.phase()).toBe("fade");
    await pass(1000);
    expect(w.phase()).toBe("off");
    expect(w.useEntry.getState().inside).toBe(false);
    cleanup();
  }
});
it("mientras no llega el proyecto se queda el logo; sin conexión, deja ver el aviso", async () => {
  const w = await open(null, { working: false, text: "" });
  await pass(LOGO * 3);
  expect(w.phase()).toBe("logo");
  act(() => w.store.setState({ status: "offline" }));
  expect(w.phase()).toBe("fade");
});
it("si tarda ofrece entrar, y si la IA se va vuelve la bienvenida", async () => {
  const w = await open({}, { working: true, text: "" });
  await pass(LOGO + LATE + 100);
  expect(screen.getByRole("button", { name: "Entrar al editor" })).toBeTruthy();
  await pass(GONE);
  expect(w.phase()).toBe("off");
  expect(w.useEntry.getState().inside).toBe(false);
  // Vuelve a pedir algo: se la espera otra vez, sin pasar por el logo.
  await w.say("agent.intent", { kind: "query", command: "project.get_state" });
  expect(w.phase()).toBe("wait");
  act(() => w.enter());
  await pass(GROW + 10);
  expect([w.phase(), w.useEntry.getState().inside]).toEqual(["off", true]);
  // Un proyecto nuevo de la persona enseña la bienvenida; uno de la IA, la espera.
  await w.say("project.opened", {}, "human");
  expect([w.phase(), w.useEntry.getState().inside]).toEqual(["off", false]);
  await w.say("project.opened", {}, "agent");
  expect(w.phase()).toBe("wait");
});
it("abrir un proyecto con piezas durante la espera también da paso", async () => {
  const w = await open({}, { working: true, text: "" });
  await pass(LOGO + 100);
  act(() => w.store.setState(doc({ p: {} })));
  expect(w.phase()).toBe("grow");
});
it("solo cuenta lo que cambia el diseño", () => {
  expect(designs({ kind: "edit", command: "parts.move" })).toBe(true);
  expect(designs({ kind: "control", command: "firmware.install_tools" })).toBe(false);
  expect(designs({ kind: "edit", command: "team.join" })).toBe(false);
});
