/** Datos de una demo, tal como los guarda el servidor (backend/agent3d/plugins/scenes/demo.py). */
import type { Camera } from "../../../core/contract.gen";
import type { Vec3 } from "../../../core/scene";

export type PropLook = "wood" | "steel" | "brass" | "rubber" | "plastic";
export interface DemoProp { id: string; name: string; /** box, cylinder, sphere o un modelo de la biblioteca. */ model: string; size: Vec3; look: PropLook; position: Vec3; rotation: Vec3; fixed: boolean }
export interface DemoButton { id: string; text: string; text_back: string; on: string; steps: { do: string }[]; back: { do: string }[] }
export interface DemoReadout { id: string; text: string; kind: "joint" | "speed" | "effort" | "contact" | "pull"; unit: string; digits: number }
export interface DemoActor {
  id: string; model: string; position: Vec3; rotation: number;
  behavior: "wander" | "stay" | "sit"; zone: [number, number, number, number];
}
export interface DemoData {
  actors?: DemoActor[];
  title: string; place: string; table_z: number; center: [number, number]; bench: [number, number]; block: { position: Vec3; size: Vec3 } | null; anchors: string[];
  props: DemoProp[]; buttons: DemoButton[]; readouts: DemoReadout[]; camera: Camera | null; assumptions: string[];
}
export interface DemoItem { id: string; author: string; auto: boolean; data: DemoData }
