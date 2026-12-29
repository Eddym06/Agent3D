import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest";
const { run, runJob } = vi.hoisted(() => ({ run: vi.fn(), runJob: vi.fn() }));
vi.mock("../core/api", () => ({ run, runJob, call: vi.fn(), onEvent: vi.fn(), CommandError: class extends Error { constructor(public error: { code: string }) { super(); } } }));
import type { JobInfo } from "../core/contract.gen";
import { ask, offerBasics, speedText, sumOf, useIsland } from "../core/downloads";
import { addMessages } from "../core/i18n";
import { useStore } from "../core/store";
import { Island, Pill } from "./Island";
import { en, es } from "./messages";

const items = (a: string, b: string) => [{ name: "Compilador", size: 26e6, done: 13e6, state: a }, { name: "Soporte", size: 67e6, done: 0, state: b }];
const job = (extra: object, list = items("downloading", "waiting")) => ({ id: "j1", command: "firmware.install_tools", title: "Descargar", status: "running", actor: "human", created: 0, finished: null, message: "", error: null, download: { items: list, speed: 12.4e6, params: { stm32: true } }, ...extra }) as unknown as JobInfo;
const put = (j: JobInfo) => act(() => useStore.setState({ jobs: { [j.id]: j } }));
const show = () => render(<><Island /><Pill /></>);
const click = (name: RegExp | string) => act(async () => { fireEvent.click(screen.getByRole("button", { name })); });

beforeAll(() => addMessages({ es, en }));
beforeEach(() => { runJob.mockReset().mockResolvedValue({}); run.mockReset(); useStore.setState({ jobs: {} }); useIsland.setState({ ask: null, open: false, closed: [], starting: null }); });
afterEach(cleanup);

it("no baja nada hasta que la persona acepta", async () => {
  const done = vi.fn();
  show();
  act(() => ask({ command: "firmware.install_tools", params: { stm32: true }, title: "Falta el compilador", note: "Ocupa 380 MB.", items: [{ name: "Compilador", mb: 26 }], done }));
  expect(screen.getByRole("dialog").textContent).toMatch(/Falta el compilador.*Compilador26 MB/);
  expect(runJob).not.toHaveBeenCalled();
  await click("Descargar");
  expect(runJob).toHaveBeenCalledWith("firmware.install_tools", { stm32: true }, { confirmed: true, quiet: true });
  expect(done).toHaveBeenCalled();
});

it("se queda a la vista desde que se acepta, aunque el servidor tarde en empezar", async () => {
  runJob.mockReturnValue(new Promise(() => {}));
  show();
  act(() => ask({ command: "x", title: "T", note: "", items: [{ name: "Compilador", mb: 26 }] }));
  await click("Descargar");
  expect(screen.getByRole("dialog").textContent).toMatch(/Descargando.*Compilador26 MBEn espera/);
});

it("al continuar queda una pastilla con el paquete que baja ahora y su velocidad", async () => {
  show();
  put(job({}));
  act(() => useIsland.setState({ open: true }));
  expect(screen.getByRole("dialog").textContent).toMatch(/13 de 26 MB.*12 MB\/s.*En espera/);
  await click("Continuar");
  expect(screen.getByRole("button", { name: /Ver la descarga/ }).textContent).toBe("Compilador12 MB/s");
  put(job({}, items("done", "downloading")));
  expect(screen.getByRole("button", { name: /Ver la descarga/ }).textContent).toBe("Soporte12 MB/s");
  put(job({ status: "done", finished: Date.now() / 1000 + 9 }, items("done", "done")));
  expect(screen.getByRole("button", { name: /Ver la descarga/ }).textContent).toBe("2 paquetesListo");
});

it("si falla el recortado, se abre sola y dice cuánto más pesa el oficial y que se recorta", async () => {
  show();
  put(job({ status: "failed", finished: Date.now() / 1000 + 9, error: { code: "trimmed_unavailable", message: "No", details: { retry_with: { stm32: true, official: true }, mb: 323, usual_mb: 26, disk_mb: 380 } } }, items("failed", "waiting")));
  const text = screen.getByRole("dialog").textContent!;
  expect(text).toContain("pesa mucho más");
  expect(text).toMatch(/Recortado26 MB.*Oficial323 MB.*lo recorta al instalarlo.*380 MB/);
  await click("Bajar el oficial");
  expect(runJob).toHaveBeenCalledWith("firmware.install_tools", { stm32: true, official: true }, expect.anything());
});

it("otro fallo deja reintentar con lo mismo", async () => {
  show();
  put(job({ status: "failed", finished: Date.now() / 1000 + 9, error: { code: "download_failed", message: "No se pudo descargar: Soporte.", hint: "Comprueba la conexión." } }, items("done", "failed")));
  expect(screen.getByRole("alert").textContent).toContain("Comprueba la conexión");
  expect(screen.queryByText("Bajar el oficial")).toBeNull();
  await click("Reintentar");
  expect(runJob).toHaveBeenCalledWith("firmware.install_tools", { stm32: true }, expect.anything());
});

it("cuenta lo bajado y escribe la velocidad", () => {
  expect(sumOf([job({})]).fraction).toBeCloseTo(13 / 93);
  expect([12.4e6, 1.25e6, 850e3, null].map(speedText)).toEqual(["12 MB/s", "1,3 MB/s", "850 KB/s", "Conectando"]);
});

it("la primera vez ofrece lo básico de una vez, y no vuelve a preguntar", async () => {
  localStorage.removeItem("agent3d.basics");
  run.mockResolvedValue({ missing: [{ name: "Emulador de ESP32", mb: 6.1 }, { name: "Gmsh y CalculiX", mb: 59.7 }] });
  show();
  await act(offerBasics);
  expect(screen.getByRole("dialog").textContent).toMatch(/Completa Agent3D.*Emulador de ESP32.*Gmsh y CalculiX60 MB/);
  await click("Descargar");
  expect(runJob).toHaveBeenCalledWith("basics.install", {}, { confirmed: true, quiet: true });
  run.mockClear();
  await act(offerBasics);
  expect(run).not.toHaveBeenCalled();
});

it("sin servidor no cuenta como preguntado", async () => {
  localStorage.removeItem("agent3d.basics");
  run.mockResolvedValue(null);
  await offerBasics();
  expect(localStorage.getItem("agent3d.basics")).toBeNull();
});
