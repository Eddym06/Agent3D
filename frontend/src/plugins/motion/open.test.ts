import { expect, it, vi } from "vitest";

vi.mock("../../core/api", async (real) => ({ ...(await real<object>()), run: vi.fn(async () => []) }));
import { lastTime } from "./result";
import { openRun, useMotion } from "./state";

/** Una simulación de un segundo sin piezas. */
function saved(id: string): ArrayBuffer {
  const head = JSON.stringify({ id, title: "", times: 2, parts: [], channels: [], summary: { joints: [], contacts: [], warnings: [] } });
  const text = new TextEncoder().encode(head + " ".repeat((4 - (head.length % 4)) % 4)), out = new Uint8Array(12 + text.length + 8), view = new DataView(out.buffer);
  out.set(new TextEncoder().encode("A3DS"));
  view.setUint32(4, 1, true);
  view.setUint32(8, text.length, true);
  out.set(text, 12);
  view.setFloat32(12 + text.length + 4, 1, true);
  return out.buffer;
}

it("la última simulación no quita la que se acaba de pedir", async () => {
  const waiting: Record<string, () => void> = {};
  vi.stubGlobal("fetch", (url: string) => new Promise((done) => {
    const id = url.split("/").pop()!;
    waiting[id] = () => done({ ok: true, arrayBuffer: async () => saved(id) });
  }));
  const last = openRun("ultima", "keep"), asked = openRun("fallo", "keep");
  waiting.fallo!();
  await asked;
  waiting.ultima!();
  await last;
  expect(useMotion.getState().run?.id).toBe("fallo");
  expect(lastTime(useMotion.getState().run!)).toBe(1);
  vi.unstubAllGlobals();
});
