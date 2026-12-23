/** Esqueleto de la mano: medidas, topes de cada articulación y postura → matrices de los huesos.
 *
 * Es una mano derecha de adulto en mm: muñeca en el origen, dedos hacia +Y, palma hacia −Z y pulgar hacia −X. La izquierda es su reflejo.
 * Todas las medidas y formas son propias, a partir de proporciones humanas corrientes.
 */
import { Matrix4, Vector3 } from "three";

export type FingerName = "index" | "middle" | "ring" | "pinky";
export type Digit = "thumb" | FingerName;
export const FINGERS: FingerName[] = ["index", "middle", "ring", "pinky"];
export const DIGITS: Digit[] = ["thumb", ...FINGERS];

interface Chain { base: [number, number, number]; /** Longitud de cada falange, de dentro afuera. */ bones: [number, number, number]; /** Radio en cada nudillo y en la yema. */ radii: [number, number, number, number] }
export const CHAINS: Record<Digit, Chain> = {
  thumb: { base: [-19, 21, -9], bones: [44, 33, 25], radii: [13.5, 10.8, 10, 8.8] },
  index: { base: [-26, 91, 0], bones: [43, 25, 19], radii: [10.2, 9, 8.1, 7.3] },
  middle: { base: [-5, 95, 1.5], bones: [47, 29, 20], radii: [10.4, 9.2, 8.3, 7.5] },
  ring: { base: [15, 90, 0.5], bones: [43, 27, 20], radii: [9.9, 8.7, 7.9, 7.1] },
  pinky: { base: [32.5, 80, -2.5], bones: [34, 20, 18], radii: [8.8, 7.6, 6.9, 6.2] },
};

/** Grados. En los dedos: separación, nudillo y falange media (la última la sigue). En el pulgar: cierre, separación y giro de la base, y sus dos falanges. */
export type Posture = Record<FingerName, [number, number, number]> & { thumb: [number, number, number, number, number] };
export const LIMITS: { [D in Digit]: [number, number][] } = {
  thumb: [[-28, 48], [-32, 38], [-40, 48], [-8, 58], [-14, 72]],
  index: [[-18, 22], [-12, 88], [2, 104]],
  middle: [[-14, 16], [-12, 90], [2, 106]],
  ring: [[-16, 10], [-12, 92], [2, 108]],
  pinky: [[-26, 10], [-12, 94], [2, 104]],
};
/** La última falange no se dobla sola: acompaña a la media. */
const FOLLOW = 0.62;

/** Postura en la que se modela la malla: a medio cerrar, para que deformarla en ambos sentidos cueste lo mismo. */
export const REST: Posture = { thumb: [2, 2, -6, 12, 14], index: [9, 20, 30], middle: [1, 20, 32], ring: [-8, 20, 32], pinky: [-18, 20, 30] };

const RAD = Math.PI / 180;
/** Base del pulgar: +Y a lo largo del metacarpiano y −Z hacia donde mira la yema. */
const THUMB = (() => {
  const y = new Vector3(-0.5, 0.7, -0.51).normalize(), pad = new Vector3(0.68, 0.6, -0.16);
  const z = pad.addScaledVector(y, -pad.dot(y)).normalize().negate();
  return new Matrix4().makeBasis(y.clone().cross(z), y, z);
})();

export const BONES = 16;
/** Hueso de una falange: 0 es la palma. */
export const boneOf = (d: Digit, segment: 0 | 1 | 2) => 1 + DIGITS.indexOf(d) * 3 + segment;

const turn = new Matrix4(), step = new Matrix4();

/** Matrices de los 16 huesos en el espacio de la mano. El origen de cada uno es su articulación y +Y va hacia la siguiente. */
export function pose(p: Posture, out: Matrix4[] = Array.from({ length: BONES }, () => new Matrix4())): Matrix4[] {
  out[0]!.identity();
  for (const d of DIGITS) {
    const c = CHAINS[d], q = p[d], m = out[boneOf(d, 0)]!;
    m.makeTranslation(...c.base);
    const bends = d === "thumb" ? [q[0], q[3]!, q[4]!] : [q[1], q[2], q[2] * FOLLOW];
    if (d === "thumb") m.multiply(THUMB).multiply(turn.makeRotationZ(-q[1] * RAD)).multiply(turn.makeRotationY(-q[2] * RAD));
    else m.multiply(turn.makeRotationZ(q[0] * RAD));
    for (let i = 0; i < 3; i++) {
      const bone = out[boneOf(d, i as 0 | 1 | 2)]!;
      if (i) bone.copy(out[boneOf(d, (i - 1) as 0 | 1)]!).multiply(step.makeTranslation(0, c.bones[i - 1]!, 0));
      bone.multiply(turn.makeRotationX(-bends[i]! * RAD));
    }
  }
  return out;
}

/** Yema: una bola de radio `radius` dentro de la última falange, y hacia dónde aprieta. `edge` la acerca a la punta (0 = centro de la yema, 1 = punta). */
export function pad(bones: Matrix4[], d: Digit, edge = 0): { center: Vector3; radius: number; push: Vector3; along: Vector3 } {
  const c = CHAINS[d], m = bones[boneOf(d, 2)]!, a = edge * 1.25;
  const push = new Vector3(0, Math.sin(a), -Math.cos(a)), center = new Vector3(0, c.bones[2] * (0.6 + 0.14 * edge), -c.radii[3] * 0.24);
  return { center: center.applyMatrix4(m), radius: c.radii[2] * 0.35 + c.radii[3] * 0.65, push: push.transformDirection(m), along: new Vector3(0, 1, 0).transformDirection(m) };
}
