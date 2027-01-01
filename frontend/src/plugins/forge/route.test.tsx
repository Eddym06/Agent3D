import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { BoxGeometry, Object3D, PerspectiveCamera, Vector3 } from "three";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { addMessages } from "../../core/i18n";
import { provideScene, type SceneApi, type Vec3 } from "../../core/scene";
import { type Store, useStore } from "../../core/store";
import { messages } from "./messages";
import { at as along, curve } from "../cables/path";
import { follow, middles, planeOf, type Route, spread, varies } from "./route";

/** Una línea suave por esos puntos, como la que manda el servidor. */
function sketch(points: Vec3[], r: Pick<Route, "closed" | "bend">): Vec3[] {
  const ring = r.closed && points.length > 2;
  if (r.bend !== null) return ring ? [...points, points[0]!] : points;
  // Cerrada: se le da una vuelta de más por cada lado y se usa la del medio.
  const n = points.length, c = curve(ring ? [...points, ...points, ...points, points[0]!] : points);
  if (!c) return points;
  const from = ring ? n : 0, to = ring ? 2 * n : c.h.length, out: Vec3[] = [];
  for (let k = from; k < to; k++) for (let i = 0; i < 16; i++) out.push(along(c, k, i / 16).p);
  out.push(along(c, to - 1, 1).p);
  return out;
}

const calls: { name: string; params: Record<string, unknown> }[] = [];
let fails: string | null = null;
vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
  const name = String(url).split("/").pop()!, params = JSON.parse(String(init?.body ?? "{}")).params;
  calls.push({ name, params });
  const { routes: _r, ...read } = design(), res = name === "forge.read" ? read : name === "forge.routes" ? { routes: [bar()] } : name === "forge.glimpse" ? { mesh: "", size: [1, 1, 1], volume_mm3: 1, params: [], warnings: [], change: { edits: [{ old: "a", new: JSON.stringify(params.route) }] }, routes: [{ ...bar(), length_mm: 99 }] } : {};
  const bad = name === "forge.glimpse" && fails;
  return { headers: { get: () => "application/json" }, json: async () => (bad ? { ok: false, error: { code: "forge_failed", message: bad, hint: "Sepáralos." } } : { ok: true, result: res, command: name, revision: 1 }) };
}));
vi.mock("../viewer/mesh", () => ({ decodeMesh: () => ({ surface: new BoxGeometry(), edges: new BoxGeometry(), faces: [] }) }));
const { Handles } = await import("./Handles"), { RouteCard } = await import("./RouteCard"), { useForge, rest } = await import("./state");
addMessages(messages);

const kinds = { round: ["d"], tube: ["d", "wall"], flat: ["wide", "thick"], oval: ["wide", "thick"], square: ["wide"], rect: ["wide", "thick"], hex: ["wide"], dshape: ["wide", "high"], channel: ["wide", "high", "wall"], angle: ["wide", "high", "wall"], rope: ["d"] } as Route["kinds"];
const at: Vec3[] = [[-40, 0, 0], [0, 0, 20], [40, 0, 0]];
const bar = (more: Partial<Route> = {}): Route => ({ step: "s", kind: "round", drawing: null, kinds, sizes: { d: { value: [6], fixed: false } }, closed: false, edge: false, bend: null, length: null, hang: false,
  points: at.map((p) => ({ at: p, kind: "point", fixed: false })), line: sketch(at, { closed: false, bend: null }), length_mm: 91, min_radius_mm: 50, locked: null, bend_fixed: false, length_fixed: false, ...more });
const design = (route = bar()) => ({ part: "a", name: "Barra", source: "", in_sync: true, steps: [{ name: "s", op: "add", line: 1, text: "", route: {} }], size: [1, 1, 1], volume_mm3: 1, params: [], warnings: [], routes: [route] });

const camera = new PerspectiveCamera(50, 1, 1, 1000);
let under: { part: string; face: string } | null = null;
function open(route = bar(), sets = true) {
  camera.position.set(0, -200, 0);
  camera.up.set(0, 0, 1);
  camera.lookAt(0, 0, 0);
  camera.updateMatrixWorld();
  const node = new Object3D(), other = new Object3D(), canvas = document.createElement("canvas");
  canvas.getBoundingClientRect = () => ({ left: 0, top: 0, width: 400, height: 400 }) as DOMRect;
  provideScene({
    three: { camera, canvas }, partObject: (id: string) => (id === "a" ? node : id === "b" ? other : undefined), camera: () => ({ position: [0, -200, 0], target: [0, 0, 0] }),
    project: (p: Vec3) => { const v = new Vector3(...p).project(camera); return { x: (v.x + 1) * 200, y: (1 - v.y) * 200, visible: true }; }, pick: () => under && { ...under, point: [30, 0, 5], normal: [0, 0, 1] },
  } as unknown as SceneApi);
  other.position.set(20, 0, 0);
  const one = { source: "x", geometry: "g", ...(sets ? { set: "f" } : {}) };
  useStore.setState({ status: "online", document: { parts: { a: { name: "Barra", geometry: "g" }, b: { name: "Bomba", geometry: "h" } }, ext: { forge: { parts: { a: one, ...(sets ? { b: one } : {}) }, sets: {} } } }, session: { mode: "assemble", selection: { parts: ["a"], faces: [] } } } as unknown as Store["document"] & object as never);
  useForge.setState({ design: design(route) as never, step: null, point: null });
}
/** Dónde cae en la pantalla un punto de la pieza. */
const px = (p: Vec3) => { const v = new Vector3(...p).project(camera); return { clientX: (v.x + 1) * 200, clientY: (1 - v.y) * 200, pointerId: 1, button: 0 }; };
const sent = (name: string) => calls.filter((c) => c.name === name).map((c) => c.params);
const quiet = () => act(async () => { await new Promise((r) => setTimeout(r, 80)); });

beforeEach(() => {
  calls.length = 0; under = null; fails = null;
  const held = new Set<number>();
  Object.assign(HTMLElement.prototype, { hidePopover: () => {}, showPopover: () => {}, setPointerCapture: (i: number) => held.add(i), hasPointerCapture: (i: number) => held.has(i), releasePointerCapture: (i: number) => held.delete(i) });
});
afterEach(() => { cleanup(); act(() => rest()); provideScene(null); });

describe("cuentas del recorrido", () => {
  it("pone el + a medio camino, también al cerrar", () => {
    const line = sketch(at, { closed: false, bend: null }), mid = middles(bar());
    expect(mid).toHaveLength(2);
    expect(mid[0]![0]).toBeCloseTo(-mid[1]![0], 1);
    expect(line[0]).toEqual(at[0]);
    expect(line.at(-1)![0]).toBeCloseTo(40);
    const ring: Vec3[] = [[0, 0, 0], [40, 0, 0], [40, 40, 0], [0, 40, 0]], loop = sketch(ring, { closed: true, bend: null });
    expect(loop[0]!.map((v) => Math.round(v))).toEqual(loop.at(-1)!.map((v) => Math.round(v)));
    expect(middles(bar({ closed: true, points: ring.map((p) => ({ at: p, kind: "point" as const, fixed: false })), line: loop }))).toHaveLength(4);
  });
  it("al arrastrar, la línea va con sus puntos y conserva cómo sale de cada cara", () => {
    // Sale recta hacia arriba, como de una boca: una curva solo por los puntos no lo sabría.
    const line: Vec3[] = [[0, 0, 0], [0, 0, 20], [20, 0, 40], [40, 0, 20], [40, 0, 0]], from: Vec3[] = [line[0]!, line[2]!, line[4]!];
    expect(follow({ line, closed: false }, from, from)).toEqual(line);
    const moved = follow({ line, closed: false }, from, [from[0]!, [20, 0, 60], from[2]!]);
    expect([moved[0], moved[2], moved[4]]).toEqual([[0, 0, 0], [20, 0, 60], [40, 0, 0]]);
    expect(moved[1]![0]).toBe(0);
    const ring: Vec3[] = [[0, 0, 0], [40, 0, 0], [40, 40, 0], [0, 40, 0], [0, 0, 0]], turned = follow({ line: ring, closed: true }, ring.slice(0, 4), [[-5, 0, 0], ...ring.slice(1, 4)]);
    expect([turned[0], turned[3], turned[4]]).toEqual([[-5, 0, 0], [0, 40, 0], [-5, 0, 0]]);
  });
  it("sabe si está en un plano", () => {
    expect(planeOf(at)!.map(Math.abs)).toEqual([0, 1, 0]);
    expect(planeOf([...at, [10, 9, 3]])).toBeNull();
    expect(planeOf([[0, 0, 0], [1, 0, 0]])).toBeNull();
  });
  it("abre cada medida en dos y la vuelve a juntar", () => {
    expect(spread(bar(), true)).toEqual({ d: [6, 6] });
    const two = bar({ sizes: { d: { value: [6, 9], fixed: false } } });
    expect([varies(two), spread(two, false)]).toEqual([true, { d: 9 }]);
  });
});

describe("puntos en el visor", () => {
  it("arrastra un punto, enseña la prueba y lo guarda con forge.edit al soltar", async () => {
    open();
    render(<Handles />);
    const dot = screen.getByRole("button", { name: "Punto 2 de 3" });
    fireEvent.pointerDown(dot, px([0, 0, 20]));
    fireEvent.pointerMove(dot, px([5, 0, 30]));
    fireEvent.pointerMove(dot, px([10, 0, 35]));
    await quiet();
    const tried = sent("forge.glimpse").at(-1)!.route as { points: { keep: number; at?: Vec3 }[] };
    expect(tried.points[0]).toEqual({ keep: 0 });
    expect(tried.points[1]!.keep).toBe(1);
    [10, 0, 35].forEach((v, i) => expect(tried.points[1]!.at![i]).toBeCloseTo(v, 0));
    expect(sent("forge.edit")).toHaveLength(0);
    fireEvent.pointerUp(dot, px([10, 0, 35]));
    await quiet();
    expect(sent("forge.edit")).toEqual([{ part: "a", edits: [{ old: "a", new: JSON.stringify(tried) }] }]);
    expect(useForge.getState().bending).toBeNull();
  });
  it("un toque solo elige; Supr quita y con dos puntos no deja", async () => {
    open();
    const { unmount } = render(<Handles />);
    const dot = screen.getByRole("button", { name: "Punto 2 de 3" });
    fireEvent.pointerDown(dot, px([0, 0, 20]));
    fireEvent.pointerUp(dot, px([0, 0, 20]));
    fireEvent.click(dot);
    expect([useForge.getState().point, calls.length]).toEqual([1, 0]);
    fireEvent.keyDown(dot, { key: "Delete" });
    await quiet();
    expect(sent("forge.glimpse")[0]!.route).toEqual({ step: "s", points: [{ keep: 0 }, { keep: 2 }] });
    unmount();
    calls.length = 0;
    open(bar({ points: bar().points.slice(0, 2) }));
    render(<Handles />);
    fireEvent.keyDown(screen.getByRole("button", { name: "Punto 1 de 2" }), { key: "Delete" });
    await quiet();
    expect(calls).toHaveLength(0);
  });
  it("arrastrar desde un + añade el punto ahí", async () => {
    open();
    render(<Handles />);
    const plus = screen.getByRole("button", { name: "Añadir un punto después del 1" }), mid = middles(bar())[0]!;
    fireEvent.pointerDown(plus, px(mid));
    fireEvent.pointerMove(plus, px([mid[0], 0, mid[2] + 10]));
    fireEvent.pointerUp(plus, px([mid[0], 0, mid[2] + 10]));
    await quiet();
    const points = (sent("forge.glimpse").at(-1)!.route as { points: { keep?: number; at?: Vec3 }[] }).points;
    expect(points.map((p) => p.keep)).toEqual([0, undefined, 1, 2]);
    expect(points[1]!.at![2]).toBeCloseTo(mid[2] + 10, 0);
    expect(sent("forge.edit")).toHaveLength(1);
  });
  it("un extremo se engancha a la cara de otra pieza del conjunto, y solo a esas", async () => {
    open();
    render(<Handles />);
    const end = screen.getByRole("button", { name: "Punto 3 de 3" });
    under = { part: "b", face: "f1" };
    fireEvent.pointerDown(end, px([40, 0, 0]));
    fireEvent.pointerMove(end, px([50, 0, 10]));
    expect(screen.getByRole("button", { name: "Enganchar a Bomba" })).toBeTruthy();
    fireEvent.pointerUp(end, px([50, 0, 10]));
    await quiet();
    expect((sent("forge.glimpse").at(-1)!.route as { points: object[] }).points[2]).toEqual({ part: "b", face: "f1", at: [10, 0, 5] });
    cleanup();
    act(() => rest());
    calls.length = 0;
    open(bar(), false);
    render(<Handles />);
    const alone = screen.getByRole("button", { name: "Punto 3 de 3" });
    fireEvent.pointerDown(alone, px([40, 0, 0]));
    fireEvent.pointerMove(alone, px([50, 0, 10]));
    fireEvent.pointerUp(alone, px([50, 0, 10]));
    await quiet();
    expect((sent("forge.glimpse").at(-1)!.route as { points: { keep: number }[] }).points[2]!.keep).toBe(2);
  });
  it("si la cara no vale, lo dice junto al punto y no se queda en otra por la que pasó", async () => {
    open();
    render(<Handles />);
    const end = screen.getByRole("button", { name: "Punto 3 de 3" });
    fireEvent.pointerDown(end, px([40, 0, 0]));
    under = { part: "b", face: "f1" };
    fireEvent.pointerMove(end, px([50, 0, 10]));
    await quiet();
    fails = "Esa cara no tiene un nombre propio en el diseño.";
    under = { part: "b", face: "f2" };
    fireEvent.pointerMove(end, px([52, 0, 12]));
    await quiet();
    expect(screen.getByText(fails)).toBeTruthy();
    fireEvent.pointerUp(end, px([52, 0, 12]));
    await quiet();
    expect(sent("forge.edit")).toHaveLength(0);
    expect(screen.getByText(fails)).toBeTruthy();
  });
  it("si no cabe, dice por qué y no guarda nada", async () => {
    open();
    fails = "La curva es muy cerrada.";
    render(<Handles />);
    const dot = screen.getByRole("button", { name: "Punto 2 de 3" });
    fireEvent.pointerDown(dot, px([0, 0, 20]));
    fireEvent.pointerMove(dot, px([5, 0, 30]));
    fireEvent.pointerUp(dot, px([5, 0, 30]));
    await quiet();
    expect(sent("forge.edit")).toHaveLength(0);
    expect(useForge.getState()).toMatchObject({ bending: null, error: { message: "La curva es muy cerrada." } });
  });
  it("lo que rodea poleas o no está elegido no se arrastra", () => {
    open(bar({ locked: "around", points: at.map((p) => ({ at: p, kind: "around" as const, fixed: true, piece: "b", part: "b", where: "rueda" })) }));
    render(<Handles />);
    expect(screen.queryByRole("button", { name: /Añadir/ })).toBeNull();
    expect((screen.getAllByRole("button")[0] as HTMLButtonElement).disabled).toBe(true);
    cleanup();
    act(() => useStore.setState({ session: { mode: "assemble", selection: { parts: [], faces: [] } } } as never));
    expect(render(<Handles />).container.innerHTML).toBe("");
  });
});

describe("panel del recorrido", () => {
  const card = (route = bar()) => { open(route); return render(<RouteCard d={design(route) as never} />); };
  it("cambia perfil, medidas y opciones, cada cosa en un paso", async () => {
    card();
    expect(screen.getAllByRole("radio")).toHaveLength(6);
    fireEvent.click(screen.getByText("Más perfiles"));
    expect(screen.getAllByRole("radio")).toHaveLength(11);
    fireEvent.click(screen.getByRole("radio", { name: "Cinta" }));
    await quiet();
    fireEvent.click(screen.getByLabelText("Curva suave"));
    await quiet();
    fireEvent.click(screen.getByLabelText("Largo fijo"));
    await quiet();
    const d = screen.getByLabelText("Diámetro");
    fireEvent.change(d, { target: { value: "8,5" } });
    fireEvent.keyDown(d, { key: "Enter" });
    await quiet();
    fireEvent.click(screen.getByText("Cambiar a lo largo"));
    await quiet();
    expect(sent("forge.glimpse").map((x) => x.route)).toEqual([{ step: "s", kind: "flat" }, { step: "s", smooth: false }, { step: "s", length: 91 }, { step: "s", sizes: { d: 8.5 } }, { step: "s", sizes: { d: [6, 6] } }]);
    expect(sent("forge.edit")).toHaveLength(5);
  });
  it("el punto elegido se escribe con cifras y un extremo enganchado se suelta", async () => {
    const tied = bar({ points: bar().points.map((p, i) => (i ? p : { ...p, kind: "on" as const, fixed: true, piece: "b", part: "b", where: "boca", loose: [-30, 0, 5] as Vec3 })) });
    card(tied);
    act(() => useForge.setState({ point: 1 }));
    const z = screen.getByLabelText("Z, Punto 2 de 3");
    fireEvent.change(z, { target: { value: "25" } });
    fireEvent.keyDown(z, { key: "Enter" });
    await quiet();
    expect((sent("forge.glimpse")[0]!.route as Route).points[1]).toEqual({ keep: 1, at: [0, 0, 25] });
    fireEvent.click(screen.getByText("Soltar un extremo"));
    fireEvent.click(screen.getByText("Soltar de Bomba · boca"));
    await quiet();
    expect((sent("forge.glimpse").at(-1)!.route as Route).points[0]).toEqual({ at: [-30, 0, 5] });
  });
  it("lo que sale de una fórmula se lee y no se toca", () => {
    card(bar({ kind: "flat", locked: "formula", sizes: { wide: { value: [10, 14], fixed: true }, thick: { value: [2], fixed: false } } }));
    expect(screen.queryByLabelText("Ancho al empezar")).toBeNull();
    expect(screen.getByText("Ancho al empezar")).toBeTruthy();
    expect(screen.getByLabelText("Grosor")).toBeTruthy();
    expect(screen.queryByLabelText("Curva suave")).toBeNull();
    expect(screen.getByText(/sale de una fórmula: cambia sus medidas/)).toBeTruthy();
  });
});
