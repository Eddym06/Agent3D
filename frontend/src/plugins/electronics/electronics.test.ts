import { expect, it } from "vitest";
import { Vector3 } from "three";
import { dressed } from "./looks";
import { cellWays, hasModel, ringColors } from "./library";
import { lines, tokens } from "./highlight";
import { glyph } from "./lcd";
import { messages } from "./messages";
import { rooms, wireCurve } from "./models";
import { freeId } from "./state";

it("colorea sin perder ni un carácter", () => {
  const code = '#include <Servo.h>\n/* dos\nlíneas */ int x = 0x1F; // fin\nchar* s = "a\\"b//no";\nvoid loop() { s = \'"\'; }\n';
  expect(tokens(code).map((x) => x.text).join("")).toBe(code);
  const rows = lines(code);
  expect(rows).toHaveLength(code.split("\n").length);
  expect(rows.map((r) => r.map((x) => x.text).join("")).join("\n")).toBe(code);
  const kind = (text: string) => tokens(code).find((x) => x.text.includes(text))!.kind;
  expect([kind("#include"), kind("dos"), kind("0x1F"), kind("fin"), kind("b//no"), kind("loop")]).toEqual(["directive", "comment", "number", "comment", "string", "word"]);
  expect(rows[1]![0]!.kind).toBe("comment");
  expect(rows[2]![0]!.kind).toBe("comment");
});

it("tiene letra para todo el ASCII y usa los dibujos del programa", () => {
  const seen = new Set<string>();
  for (let c = 0x20; c < 0x7e; c++) {
    const g = glyph(c, null);
    expect(g).toHaveLength(8);
    expect(g.every((r) => r >= 0 && r < 32)).toBe(true);
    seen.add(g.join());
  }
  expect(seen.size).toBe(0x7e - 0x20); // Ninguna repetida
  expect(glyph(0x41, null)).toEqual([14, 17, 17, 17, 31, 17, 17, 0]);
  const own = Array.from({ length: 64 }, (_, i) => i % 32);
  expect(glyph(1, own)).toEqual(own.slice(8, 16));
  expect(glyph(9, own)).toEqual(own.slice(8, 16)); // Del 8 al 15 se repiten
});

it("un cable empieza y acaba en sus pines", () => {
  const a = new Vector3(0, 0, 10), b = new Vector3(80, 20, 40), c = wireCurve(a, new Vector3(0, 0, 1), b, new Vector3(-1, 0, 0), 2);
  expect(c.getPoint(0).distanceTo(a)).toBeLessThan(1e-6);
  expect(c.getPoint(1).distanceTo(b)).toBeLessThan(1e-6);
  expect(c.getPoint(0.04).z).toBeGreaterThan(10);
});

it("coloca las pilas según cómo se unen", () => {
  expect(cellWays(4, "serie", 0)).toEqual([1, -1, 1, -1]);
  expect(cellWays(4, "mixto", 0)).toEqual([1, 1, -1, -1]);
  expect(cellWays(2, "paralelo", 1)).toEqual([-1, 1]);
  expect(["servo_mg90s", "cell_aa", "battery_aa_1", "battery_aa_2", "battery_aa_4", "motor_dc_130", "driver_l298n"].filter((x) => !hasModel(x))).toEqual([]);
});

it("no repite identificadores y los textos están en los dos idiomas", () => {
  expect(freeId("servo", {})).toBe("servo");
  expect(freeId("servo", { servo: 1, servo2: 1 })).toBe("servo3");
  expect(Object.keys(messages.en).sort()).toEqual(Object.keys(messages.es).sort());
});

it("una pieza de placa ocupa lo que abarcan sus pads, aunque esté girada", () => {
  const s = Math.SQRT1_2, pad = (x: number, y: number) => ({ cid: "R1", x, y, size: [1, 1] as [number, number] });
  const room = rooms({ components: { R1: { type: "resistor", name: "", part: "pcb", pose: { position: [10, 5, 1.6], quat: [0, 0, s, s] }, props: {}, drives: null } }, wires: {}, programs: {}, board: { piece: "pcb", copper: { pads: [pad(10, 3), pad(10, 7)] } } }).get("R1")!;
  expect(room.center.map((v) => Math.round(v * 100) / 100 + 0)).toEqual([0, 0]);
  expect(room.size[0]).toBeCloseTo(5);
  expect(room.size[1]).toBeCloseTo(1);
});

it("pinta las bandas de una resistencia según su valor", () => {
  const [brown, black, red, orange] = [ringColors(100)![0], ringColors(100)![1], ringColors(220)![0], ringColors(10e3)![2]];
  expect(ringColors(220)).toEqual([red, red, brown]);
  expect(ringColors(1000)).toEqual([brown, black, red]);
  expect(ringColors(10_000)).toEqual([brown, black, orange]);
  expect(ringColors(999)).toEqual(ringColors(1000));
  expect(ringColors(4.7)![2]).toBe("#b8912f"); // Oro: divide entre diez
  expect(ringColors(0)).toBeNull();
});

it("lo que un diseño toma de la biblioteca se viste con su modelo; lo retocado, no", () => {
  const source = "forgedown 1\nassembly \"Carro\" {\n  use mega = biblioteca.arduino_mega\n  use s = biblioteca.servo_sg90\n  use r = biblioteca.rueda diametro 65 mm\n}\n";
  const of = (piece: string, geometry = "g") => ({ source, set: "fa", piece, geometry });
  const doc = { parts: Object.fromEntries(["a", "b", "c", "d"].map((id) => [id, { id, geometry: "g" }])), ext: { forge: { parts: { a: of("mega.cuerpo"), b: of("s.cuerpo"), c: of("s.brazo"), d: of("r.rueda") } } } } as never;
  const known = (type: string) => type !== "rueda";
  expect(dressed(doc, known)).toEqual([{ type: "arduino_mega", body: "a", turning: null }, { type: "servo_sg90", body: "b", turning: "c" }]);
  const cut = { ...(doc as object), parts: { a: { geometry: "otra" } } } as never;
  expect(dressed(cut, known)).toEqual([]);
});
