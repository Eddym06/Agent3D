/** De una demo guardada a su lugar montado: pide al servidor la hoja y las fichas que usa, descarga lo que falte y devuelve el montador. */
import type { WebGLRenderer } from "three";
import { run } from "../../../core/api";
import type { DemoData } from "../demo/types";
import { fetchLibrary } from "../library";
import type { Scenery } from "./stage";
import type { PlaceKit } from "./types";

/** Materiales que un constructor usa aunque la hoja no los nombre. */
const NEEDS: Record<string, string[]> = { rails: ["teak"], fence: ["weathered_teak", "dark_cedar"] };

export interface Prepared { kit: PlaceKit; build(data: DemoData, renderer: WebGLRenderer, dark: boolean): Scenery }

export async function prepare(demo: string): Promise<Prepared> {
  const [kit, { build }] = await Promise.all([run<PlaceKit>("scenes.places", { demo }, { quiet: true }), import("./stage")]);
  if (!kit) throw new Error("El servidor no ha dado el lugar de la demo.");
  const { sheet } = kit, named = [sheet.wood, sheet.table?.material, sheet.table?.legs, sheet.ground?.material, ...sheet.walls.map((w) => w.material)];
  for (const b of sheet.build) named.push(...(NEEDS[b.kind] ?? []), ...Object.values(b.params).filter((v): v is string => typeof v === "string" && v in kit.materials));
  const lib = await fetchLibrary(kit, named.filter((x): x is string => !!x), [sheet.light.day.sky, sheet.light.night.sky]);
  return { kit, build: (data, renderer, dark) => build(kit, lib, data, renderer, dark) };
}
