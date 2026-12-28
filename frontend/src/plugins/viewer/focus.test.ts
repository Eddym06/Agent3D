import { describe, expect, it, vi } from "vitest";
vi.mock("../../core/api", () => ({ run: vi.fn(), call: vi.fn(), CommandError: class extends Error {} }));
import type { Store } from "../../core/store";
import { focused } from "./state";

const at = (mode: string, parts: string[]) => ({ session: { mode, selection: { parts, faces: [] } }, document: { parts: { a: { visible: true }, b: { visible: false } } } }) as unknown as Store;
const free = { solid: false, onFace: null, probe: null };

describe("pieza elegida en Modelo", () => {
  it("deja las demás transparentes", () => { expect(focused(at("assemble", ["a"]), free)).toEqual(["a"]); });
  it("sin nada elegido, o solo algo oculto, se ven todas", () => {
    expect(focused(at("assemble", []), free)).toBeNull();
    expect(focused(at("assemble", ["b"]), free)).toBeNull();
  });
  it("en otros bancos o con una herramienta en marcha no cambia nada", () => {
    expect(focused(at("steps", ["a"]), free)).toBeNull();
    expect(focused(at("assemble", ["a"]), { ...free, solid: true })).toBeNull();
  });
});
