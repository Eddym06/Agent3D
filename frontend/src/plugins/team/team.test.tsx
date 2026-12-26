import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { addMessages } from "../../core/i18n";
import { type Store, useStore } from "../../core/store";
import { messages } from "./messages";
import type { Member, Module, Team } from "./state";

const calls: { name: string; params: unknown }[] = [];
vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
  calls.push({ name: String(url).split("/").pop()!, params: JSON.parse(String(init?.body ?? "{}")).params });
  return { headers: { get: () => "application/json" }, json: async () => ({ ok: true, result: {}, command: "", revision: 1 }) };
}));
const { Island } = await import("./Island");
const { ago, cssColor, onTeamEvent, speaker, useTeam } = await import("./state");
addMessages(messages);

const now = Date.now() / 1000;
const member = (name: string, color: number, more: Partial<Member> = {}): Member => ({ name, color, director: color === 0, paused: false, waiting: false, doing: "", modules: [], last: null, called: now, ...more });
const module = (name: string, who: string | null, status: Module["status"], more: Partial<Module> = {}): Module => ({ name, who, status, brief: "", parts: [], note: "", problems: [], ...more });
const crew: Team = { active: true, stopped: false, members: [member("directora", 0, { waiting: true }), member("brazo", 1, { doing: "Dibuja el codo", last: { label: "Cambiar largo", at: now - 5, parts: ["p_1"], names: ["Codo"] } }), member("base", 2, { called: now - 400 })] };

function show(team: Team, modules: Module[] = [], messages_: object[] = []) {
  useStore.setState({ status: "online", document: { parts: {}, ext: { team: { goal: "Un robot", modules: Object.fromEntries(modules.map((m) => [m.name, m])), fits: {}, messages: messages_ } } } as unknown as Store["document"] });
  useTeam.setState({ team, open: false });
  return render(<Island />);
}

beforeEach(() => { calls.length = 0; });
afterEach(cleanup);

it("sin equipo no aparece", () => {
  expect(show({ active: false, stopped: false, members: [] }).container.innerHTML).toBe("");
});

it("cerrada dice quién trabaja y en qué", () => {
  show(crew, [module("Brazo", "brazo", "working")]);
  const pill = screen.getByRole("button");
  expect(pill.textContent).toContain("brazo");
  expect(pill.textContent).toContain("Dibuja el codo");
  expect(pill.getAttribute("aria-label")).toBe("brazo Dibuja el codo. 3 IA en el equipo. 0 de 1 módulos aceptados. Ver el equipo");
  expect(speaker(crew)?.name).toBe("brazo");
});

it("abierta enseña a cada una con su color, su módulo y el motivo de una devolución", () => {
  show(crew, [module("Brazo", "brazo", "returned", { problems: [{ text: "Choca con la base." }, { text: "Otro." }] }), module("Base", "base", "accepted"), module("Pinza", null, "todo")]);
  fireEvent.click(screen.getByRole("button"));
  expect(screen.getByText("Choca con la base.")).toBeTruthy();
  expect(screen.getByText("1 motivo más")).toBeTruthy();
  expect(screen.getByText("1 de 3 módulos aceptados")).toBeTruthy();
  expect(screen.getByText("Sin nadie: Pinza")).toBeTruthy();
  expect(screen.getByText("Espera noticias")).toBeTruthy();
  expect(screen.getByText("Sin señales desde hace 7 min")).toBeTruthy();
  const rows = [...document.querySelectorAll<HTMLElement>(".team-row")].map((r) => r.style.getPropertyValue("--ai"));
  expect(rows).toEqual(["var(--agent)", "var(--ai-1)", "var(--ai-2)"]);
});

it("pausar, guiar, deshacer y parar mandan su orden", async () => {
  show(crew);
  fireEvent.click(screen.getByRole("button"));
  fireEvent.click(screen.getByLabelText("Pausar a brazo"));
  fireEvent.click(screen.getByLabelText("Deshacer lo último de brazo: Cambiar largo"));
  fireEvent.click(screen.getByLabelText("Dar una indicación a brazo"));
  const field = screen.getByLabelText("Qué quieres que haga brazo");
  fireEvent.change(field, { target: { value: " Más corto " } });
  fireEvent.submit(field);
  fireEvent.click(screen.getByText("Parar a todas"));
  await vi.waitFor(() => expect(calls).toHaveLength(4));
  expect(calls).toEqual([
    { name: "team.pause", params: { who: "brazo", on: true } }, { name: "project.undo", params: { of: "brazo" } },
    { name: "team.tell", params: { to: "brazo", text: "Más corto" } }, { name: "team.stop", params: { on: true } }]);
});

it("la persona también acepta o devuelve una entrega", async () => {
  show(crew, [module("Brazo", "brazo", "delivered")]);
  fireEvent.click(screen.getByRole("button"));
  fireEvent.click(screen.getByText("Aceptar"));
  fireEvent.click(screen.getByText("Devolver"));
  const field = screen.getByLabelText("Qué hay que cambiar en Brazo");
  fireEvent.change(field, { target: { value: "Más bajo" } });
  fireEvent.submit(field);
  await vi.waitFor(() => expect(calls.map((c) => c.params)).toEqual([{ module: "Brazo", accept: true }, { module: "Brazo", accept: false, why: "Más bajo" }]));
});

it("una pregunta para la persona se ve y se contesta", async () => {
  show(crew, [], [{ id: "m_1", kind: "ask", from: "brazo", to: "persona", text: "¿Codo a 90°?", part: null, at: now, done: false, reply: "" }]);
  expect(document.querySelector(".team-asked")?.textContent).toBe("1");
  fireEvent.click(screen.getByRole("button"));
  const field = screen.getByLabelText("Tu respuesta a brazo");
  fireEvent.change(field, { target: { value: "Sí" } });
  fireEvent.submit(field);
  await vi.waitFor(() => expect(calls[0]).toEqual({ name: "team.answer", params: { message: "m_1", text: "Sí" } }));
});

it("los colores y los tiempos", () => {
  expect([0, 1, 4].map(cssColor)).toEqual(["var(--agent)", "var(--ai-1)", "var(--ai-4)"]);
  expect(ago(100, 104.4)).toEqual({ key: "team.agoS", n: 4 });
  expect(ago(0, 200)).toEqual({ key: "team.agoMin", n: 3 });
  onTeamEvent({ seq: 1, type: "team.changed", time: 0, actor: "system", by: null, data: { team: crew } });
  expect(useTeam.getState().team.members).toHaveLength(3);
});
