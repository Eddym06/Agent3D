/** Modelos propios de reserva y geometría de cables. Sin marcas ni piezas de terceros. */
import {
  BoxGeometry, type BufferGeometry, CatmullRomCurve3, Group, type Material, Mesh, MeshStandardMaterial,
  TubeGeometry, Vector3,
} from "three";
import type { TypeSpec } from "./types";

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

/** Sin modelo propio: una caja con sus medidas, para que al menos se vea dónde está. */
function plain(spec: TypeSpec): Model {
  const k = new Kit(), [w, h, d] = spec.size;
  // Sin modelo propio, una caja con sus medidas: sobre el origen, o bajo el eje si es lo que gira
  k.box(mat("#5b6268", 0.7), [w, h, d], [0, 0, spec.kind === "servo" || spec.kind === "motor" ? -d / 2 : d / 2]);
  return k.done();
}

export function build(_type: string, spec: TypeSpec): Model {
  return plain(spec);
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
