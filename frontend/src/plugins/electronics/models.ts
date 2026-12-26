/** Modelos propios de reserva y geometría de cables. Sin marcas ni piezas de terceros. */
import {
  BoxGeometry, type BufferGeometry, CatmullRomCurve3, Group, type Material, Mesh, MeshStandardMaterial, Quaternion, SphereGeometry,
  TubeGeometry, Vector3,
} from "three";
import type { Vec3 } from "../../core/scene";
import type { Circuit, Component, DeviceState, TypeSpec } from "./types";

export interface Model { group: Group; update: (state: unknown) => boolean; dispose: () => void }

const mat = (color: string, roughness = 0.6, metalness = 0) => new MeshStandardMaterial({ color, roughness, metalness });

class Kit {
  group = new Group();
  private trash: { dispose(): void }[] = [];
  own<T extends { dispose(): void }>(x: T): T { this.trash.push(x); return x; }
  add(g: BufferGeometry, m: Material, x: number, y: number, z: number, parent: Group = this.group): Mesh {
    const mesh = new Mesh(this.own(g), this.own(m));
    mesh.position.set(x, y, z);
    mesh.castShadow = mesh.receiveShadow = true;
    parent.add(mesh);
    return mesh;
  }
  box(m: Material, size: [number, number, number], at: [number, number, number], parent?: Group) { return this.add(new BoxGeometry(...size), m, ...at, parent); }
  done(update: Model["update"] = () => false): Model { return { group: this.group, update, dispose: () => this.trash.forEach((x) => x.dispose()) }; }
}

export interface Room { center: [number, number]; size: Vec3 }
/** Lo que ocupa cada pieza de una placa, visto desde ella: la caja que abarca sus pads, y un alto que le pega. */
export function rooms(circuit: Circuit): Map<string, Room> {
  const boxes = new Map<string, [number, number, number, number]>(), out = new Map<string, Room>();
  for (const { cid, x, y, size } of circuit.board?.copper?.pads ?? []) {
    const c = cid ? circuit.components[cid] : undefined;
    if (!c?.pose || c.part !== circuit.board!.piece) continue;
    const at = new Vector3(x - c.pose.position![0], y - c.pose.position![1], 0).applyQuaternion(new Quaternion(...c.pose.quat!).invert()), r = Math.min(...size) / 2;
    const b = boxes.get(cid!) ?? [Infinity, Infinity, -Infinity, -Infinity];
    boxes.set(cid!, [Math.min(b[0], at.x - r), Math.min(b[1], at.y - r), Math.max(b[2], at.x + r), Math.max(b[3], at.y + r)]);
  }
  for (const [cid, [x0, y0, x1, y1]] of boxes) {
    const w = x1 - x0, h = y1 - y0;
    out.set(cid, { center: [(x0 + x1) / 2, (y0 + y1) / 2], size: [w, h, Math.min(0.3 + 0.5 * Math.min(w, h), 6)] });
  }
  return out;
}

/** Sin modelo propio: una caja con sus medidas, para que al menos se vea dónde está. */
function plain(spec: TypeSpec, room?: Room): Model {
  const k = new Kit(), [w, h, d] = room?.size ?? spec.size, [x, y] = room?.center ?? [0, 0];
  // Sin modelo propio, una caja con sus medidas: sobre el origen, o bajo el eje si es lo que gira
  k.box(mat("#5b6268", 0.7), [w, h, d], [x, y, spec.kind === "servo" || spec.kind === "motor" ? -d / 2 : d / 2]);
  return k.done();
}

export const LED_COLORS: Record<string, string> = { red: "#ff3b30", green: "#3dff6a", blue: "#3f7bff", white: "#f4f7ff", yellow: "#ffd23b" };
export const ledColor = (c: Component, spec: TypeSpec) => LED_COLORS[String(c.props.color ?? spec.props.color?.default)] ?? LED_COLORS.red!;

/** Cuánto se ve brillar. El ojo no ve la corriente en línea recta: con un décimo aún parece bien encendido. */
export const brightness = (s: DeviceState | null) => Math.round(Math.sqrt(s?.light ?? 0) * 20) / 20;

/** Un LED: su bombilla brilla según la corriente. */
function led(spec: TypeSpec, color: string, room?: Room): Model {
  const k = new Kit(), glow = mat(color, 0.35), [w, h] = room?.size ?? spec.size, [x, y] = room?.center ?? [0, 0], r = Math.min(Math.max(w, h) / 2, 2.5);
  k.add(new SphereGeometry(r, 20, 12), glow, x, y, r / 2);
  glow.color.multiplyScalar(0.25); // Apagado se ve oscuro
  glow.emissive.set(color);
  glow.emissiveIntensity = 0;
  let last = 0;
  return k.done((state) => {
    const light = brightness(state as DeviceState | null);
    if (light === last) return false;
    last = light;
    glow.emissiveIntensity = light * 2.5;
    return true;
  });
}

export function build(spec: TypeSpec, c: Component, room?: Room): Model {
  return spec.device === "led" ? led(spec, ledColor(c, spec), room) : plain(spec, room);
}

// --- Cables -----------------------------------------------------------------------------------

export const WIRE_COLORS: Record<string, string> = {
  red: "#c2362f", black: "#2a2d30", orange: "#d9822b", yellow: "#d8b52a", blue: "#3a6fb5", green: "#3f8f4d", white: "#e4e6e3", brown: "#7a4f32", purple: "#7d55a8", gray: "#8a9196",
};
export const wireColor = (name: string) => WIRE_COLORS[name] ?? (/^#[\da-f]{6}$/i.test(name) ? name : WIRE_COLORS.gray!);

/** Un cable que sale recto de cada pin y cae un poco por su peso. Es una ilustración: no mide lo que mediría el de verdad. */
export function wireCurve(a: Vector3, outA: Vector3, b: Vector3, outB: Vector3, lane: number): CatmullRomCurve3 {
  const far = a.distanceTo(b), reach = Math.min(Math.max(far * 0.18, 7), 26) + lane * 1.8;
  const p = a.clone().addScaledVector(outA, reach), q = b.clone().addScaledVector(outB, reach);
  const mid = p.clone().add(q).multiplyScalar(0.5);
  mid.z = Math.max(mid.z - far * 0.06, Math.min(a.z, b.z) - 4) + lane * 1.2;
  return new CatmullRomCurve3([a, a.clone().addScaledVector(outA, 4), p, mid, q, b.clone().addScaledVector(outB, 4), b], false, "centripetal");
}
export const wireGeometry = (c: CatmullRomCurve3) => new TubeGeometry(c, 48, 0.65, 8);
