import type { WebGLRenderer } from "three";
import type { DemoData } from "../types";
import type { Workshop } from "./workshop";

export type Build = (data: DemoData, renderer: WebGLRenderer, dark: boolean) => Workshop;

// Cada lugar conserva su tipo de recursos dentro del cierre y los descarga al entrar.
const places = {
  workshop: () => import("./workshop"),
} satisfies Record<DemoData["place"], unknown>;

export async function prepare(place: DemoData["place"]): Promise<Build> {
  const { load, build } = await places[place]();
  const assets = await load();
  return (data, renderer, dark) => build(assets, data, renderer, dark);
}
