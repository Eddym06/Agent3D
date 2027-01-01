import { act, cleanup, render } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { provideScene, type SceneApi } from "../../core/scene";
import { useStore } from "../../core/store";

vi.mock("../../core/api", () => ({ run: vi.fn(async () => null), call: vi.fn() }));
vi.mock("./Machine", () => ({ Machine: () => null }));
vi.stubGlobal("matchMedia", () => ({ addEventListener: () => {}, removeEventListener: () => {} }));
const inks: string[] = [];
vi.mock("../motion/theme", async (real) => ({ ...(await real<object>()), themedHex: () => { inks.push(document.documentElement.dataset.theme ?? "claro"); return 0; } }));
const { Plate } = await import("./Plate");

afterEach(() => { cleanup(); provideScene(null); delete document.documentElement.dataset.theme; });

function open() {
  const hidden: string[] = [];
  provideScene({ partIds: () => [], setTransientVisibility: (id: string, how: string | null) => { if (how === "hidden") hidden.push(id); }, setTransientPose: () => {}, clearTransientPoses: () => {}, clearTransientVisibility: () => {}, addLayer: () => () => {}, fit: async () => {} } as unknown as SceneApi);
  useStore.setState({ document: { parts: { a: { id: "a", name: "Base", material: "steel" } }, ext: {} } } as never);
  render(<Plate />);
  return hidden;
}

it("aparta también las piezas que el visor aún no ha cargado", () => { expect(open()).toContain("a"); });

it("la cama toma el color del tema nuevo, no el de antes", async () => {
  open();
  await act(async () => {
    useStore.getState().setUi({ theme: "dark" });
    await Promise.resolve();
    document.documentElement.dataset.theme = "dark";  // Lo pone la aplicación, después de los efectos de los paneles
    await new Promise((r) => setTimeout(r, 60));
  });
  expect(inks.at(-1)).toBe("dark");
});
