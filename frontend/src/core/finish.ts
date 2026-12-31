/** Acabado de una pieza: cómo se ve, sin tocar su material. La tabla sale del servidor con `agent3d contracts`. */
import type { Material, Part } from "./contract.gen";
import table from "./finishes.json";

export interface PartLook { color: string; roughness: number; metalness: number; /** 1 = opaca. */ opacity: number }
const FINISHES: Record<string, { roughness: number; metalness: number | null; opacity: number }> = table;

/** Cómo se dibuja una pieza. `shine` rebaja el brillo de los metales; no toca el que pide un acabado. */
export function lookOf(part: Pick<Part, "color" | "finish">, material: Pick<Material, "color" | "roughness" | "metalness"> | undefined, shine = 1): PartLook {
  const own = part.finish ? FINISHES[part.finish] : undefined, metal = (material?.metalness ?? 0) * shine;
  return {
    color: part.color ?? material?.color ?? "#9aa3ab", roughness: own?.roughness ?? material?.roughness ?? 0.5,
    metalness: own?.metalness ?? metal, opacity: own?.opacity ?? 1,
  };
}
