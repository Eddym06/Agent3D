/** Registro de lugares de la demo: cada uno se carga y se construye solo, por su id (`place`). */
import type { WebGLRenderer } from "three";
import type { DemoData, PlaceId } from "../types";
import type { Place, PlaceModule } from "./types";

type Loader = () => Promise<PlaceModule<unknown>>;

/** Un lugar por id. Se importan bajo demanda: abrir la demo solo descarga los recursos del lugar elegido. */
export const PLACES: Partial<Record<PlaceId, Loader>> = {
  workshop: () => import("./workshop").then((m) => m.default as PlaceModule<unknown>),
};

export const placeIds = () => Object.keys(PLACES) as PlaceId[];

export async function buildPlace(id: PlaceId, data: DemoData, renderer: WebGLRenderer, dark: boolean): Promise<Place> {
  const loader = PLACES[id] as Loader | undefined;
  if (!loader) throw new Error(`Lugar desconocido: ${id}`);
  const module = await loader();
  const assets = await module.load();
  return module.build(assets, data, renderer, dark);
}
