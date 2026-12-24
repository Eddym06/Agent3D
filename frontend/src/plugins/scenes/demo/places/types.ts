/** Lo que un lugar de la demo entrega al visor y cómo se carga. Cada lugar vive en `places/<id>/index.ts`. */
import type { Group, Mesh, MeshStandardMaterial, WebGLRenderer } from "three";
import type { Studio } from "../../../viewer/stage";
import type { DemoData, DemoProp } from "../types";

export interface Placed { prop: DemoProp; mesh: Mesh }

/** Un lugar montado: lo que `build` devuelve y lo que `mountDemo` espera. */
export interface Place {
  group: Group;
  props: Map<string, Placed>;
  still: Mesh[];
  /** Calzo bajo el conjunto. */
  block: Mesh | null;
  studio: Omit<Studio, "render" | "outline" | "scale">;
  /** Materiales y geometrías propios del lugar; los modelos compartidos no se liberan aquí. */
  dispose(): void;
}

export interface PlaceModule<A = unknown> {
  /** Recursos del lugar. Se descargan una vez y se reutilizan mientras viva la ventana. */
  load(): Promise<A>;
  build(assets: A, data: DemoData, renderer: WebGLRenderer, dark: boolean): Place;
}

export type { MeshStandardMaterial };
