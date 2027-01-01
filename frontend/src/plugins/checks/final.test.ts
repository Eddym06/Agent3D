import { expect, it, vi } from "vitest";

const run = vi.hoisted(() => vi.fn(async (_name: string, _params?: unknown) => ({ checks: [], counts: {}, final: { answer: "unknown", sections: [], stale: true } })));
vi.mock("../../core/api", async (real) => ({ ...(await real<object>()), run }));
import { openSection, refresh, useChecks, waive } from "./state";

const part = { id: "print", name: "Impresión", status: "fail" as const, text: "", notes: [] };

it("la respuesta llega con los requisitos y no se pierde que está desfasada", async () => {
  await refresh();
  expect(useChecks.getState().final).toMatchObject({ answer: "unknown", stale: true });
});

it("quitar un apartado va por su comando y vuelve a leer la respuesta", async () => {
  run.mockClear();
  await waive("strength", "Es un adorno");
  expect(run.mock.calls.map((c) => c[0])).toEqual(["checks.not_needed", "checks.list"]);
  expect(run.mock.calls[0]![1]).toEqual({ section: "strength", why: "Es un adorno" });
});

it("un apartado se abre y se cierra", () => {
  openSection(part);
  expect(useChecks.getState().section).toBe("print");
  openSection(part);
  expect(useChecks.getState().section).toBeNull();
});
