import type { WebGLRenderer } from "three";
import type { DemoData } from "../types";
import type { Workshop } from "./workshop";

export type Build = (data: DemoData, renderer: WebGLRenderer, dark: boolean) => Workshop;

// Cada lugar conserva su tipo de recursos dentro del cierre y los descarga al entrar.
const places = {
  workshop: async () => {
    const { load, build } = await import("./workshop");
    return prepareModule(load, build);
  },
  garden: async () => {
    const { load, build } = await import("./garden");
    return prepareModule(load, build);
  },
} satisfies Record<DemoData["place"], () => Promise<Build>>;

export function prepare(place: DemoData["place"]) {
  return places[place]();
}

async function prepareModule<A>(load: () => Promise<A>, build: (a: A, ...params: Parameters<Build>) => Workshop): Promise<Build> {
  const assets = await load();
  return (data, renderer, dark) => build(assets, data, renderer, dark);
}
