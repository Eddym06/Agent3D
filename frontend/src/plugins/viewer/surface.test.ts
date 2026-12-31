import { ShaderChunk } from "three";
import { expect, it } from "vitest";
import { REFLECTED } from "./surface";

it("el espejo encuentra dónde lee three la luz reflejada", () => {
  expect(ShaderChunk.envmap_physical_pars_fragment.split(REFLECTED)).toHaveLength(2);
});
