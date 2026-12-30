/** Tapa del corte de los componentes que se ven con su modelo decorativo. El modelo es una cáscara, a veces con adornos sueltos dentro:
 *  aquí se cuenta con la plantilla qué puntos del plano caen dentro del componente y se pintan rellenos y rayados, como una pieza maciza. */
import { AlwaysStencilFunc, BackSide, BufferAttribute, BufferGeometry, Color, DecrementWrapStencilOp, DoubleSide, FrontSide, Group, IncrementWrapStencilOp, type IUniform, type Material, Matrix4, Mesh, MeshBasicMaterial, NotEqualStencilFunc, type Object3D, type Plane, PlaneGeometry, type Side, Sphere, type StencilOp, type Vector2, Vector3, ZeroStencilOp } from "three";
import { HATCHED, hatched, type SharedUniforms } from "./surface";

const UP = new Vector3(0, 0, 1);

/** Los trozos de una malla como sólidos, con sus caras hacia fuera, en triángulos sueltos. Muchas carcasas y cables vienen abiertos por los extremos:
 *  cada boca se cierra con un abanico hacia su centro. Una pegatina plana queda sin volumen y no rellena nada. */
export function solids(geometry: BufferGeometry, matrix: Matrix4): number[] {
  const at = geometry.getAttribute("position"), index = geometry.index, count = index?.count ?? at.count;
  geometry.computeBoundingBox();
  const step = Math.max(geometry.boundingBox!.min.distanceTo(geometry.boundingBox!.max) * 2e-5, 1e-9);
  const ids = new Map<string, number>(), spot = new Int32Array(at.count).fill(-1), points: Vector3[] = [], up: number[] = [];
  const weld = (v: number) => {
    if (spot[v]! >= 0) return spot[v]!;
    const key = `${Math.round(at.getX(v) / step)},${Math.round(at.getY(v) / step)},${Math.round(at.getZ(v) / step)}`;
    let id = ids.get(key);
    if (id === undefined) { id = ids.size; ids.set(key, id); up.push(id); points.push(new Vector3().fromBufferAttribute(at, v).applyMatrix4(matrix)); }
    return (spot[v] = id);
  };
  const root = (of: number[], x: number): number => { while (of[x] !== x) { of[x] = of[of[x]!]!; x = of[x]!; } return x; };
  const faces: [number, number, number][] = [], edges = new Map<number, number>(), BIG = 2 ** 26;
  for (let i = 0; i + 2 < count; i += 3) {
    const [a, b, c] = [0, 1, 2].map((k) => weld(index ? index.getX(i + k) : i + k)) as [number, number, number];
    if (a === b || b === c || a === c) continue;
    faces.push([a, b, c]);
    up[root(up, a)] = root(up, b); up[root(up, b)] = root(up, c);
    // Cada arista se recorre tantas veces en un sentido como en el otro si el trozo está cerrado.
    for (const [p, q] of [[a, b], [b, c], [c, a]] as const) { const key = Math.min(p, q) * BIG + Math.max(p, q); edges.set(key, (edges.get(key) ?? 0) + (p < q ? 1 : -1)); }
  }
  const rims = [...edges].filter(([, n]) => n).map(([key, n]) => [Math.floor(key / BIG), key % BIG, n] as const);
  const mouth = up.map((_, i) => i), middle = new Map<number, { sum: Vector3; n: number }>(), shells = new Map<number, Vector3[]>();
  for (const [p, q] of rims) mouth[root(mouth, p)] = root(mouth, q);
  for (const [p, q] of rims) { const id = root(mouth, p), m = middle.get(id) ?? { sum: new Vector3(), n: 0 }; m.sum.add(points[p]!).add(points[q]!); m.n += 2; middle.set(id, m); }
  for (const m of middle.values()) m.sum.divideScalar(m.n);
  const shell = (v: number) => { const id = root(up, v); return shells.get(id) ?? shells.set(id, []).get(id)!; };
  for (const [a, b, c] of faces) shell(a).push(points[a]!, points[b]!, points[c]!);
  for (const [p, q, n] of rims) for (let k = 0; k < Math.abs(n); k++) shell(p).push(points[n > 0 ? q : p]!, points[n > 0 ? p : q]!, middle.get(root(mouth, p))!.sum);
  const out: number[] = [], t = new Vector3();
  for (const s of shells.values()) {
    let volume = 0;
    for (let i = 0; i < s.length; i += 3) volume += s[i]!.dot(t.crossVectors(s[i + 1]!, s[i + 2]!));
    for (let i = 0; i < s.length; i += 3) for (const v of volume < 0 ? [s[i]!, s[i + 2]!, s[i + 1]!] : [s[i]!, s[i + 1]!, s[i + 2]!]) out.push(v.x, v.y, v.z);
  }
  return out;
}

/** Lo que cuenta como macizo: la forma de cálculo y cada trozo del modelo, todo respecto a la pieza. */
export function filling(solid: BufferGeometry, look: Object3D): BufferGeometry {
  const points = solids(solid, new Matrix4()), inverse = new Matrix4(), matrix = new Matrix4();
  look.updateWorldMatrix(true, true);
  if (look.parent) inverse.copy(look.parent.matrixWorld).invert();
  look.traverse((o) => {
    if (o instanceof Mesh && o.visible) for (const x of solids(o.geometry as BufferGeometry, matrix.multiplyMatrices(inverse, o.matrixWorld))) points.push(x);
  });
  return new BufferGeometry().setAttribute("position", new BufferAttribute(new Float32Array(points), 3));
}

/** Sube la cuenta en las caras traseras y la baja en las delanteras: lo que queda distinto de cero está dentro. */
function counter(side: Side, op: StencilOp, cut: Plane) {
  const m = new MeshBasicMaterial({ side, clippingPlanes: [cut], colorWrite: false, depthWrite: false, depthTest: false });
  m.stencilWrite = true; m.stencilFunc = AlwaysStencilFunc; m.stencilFail = m.stencilZFail = m.stencilZPass = op;
  return m;
}

export interface Capped { group: Object3D; solid: BufferGeometry; look: Object3D; color: Color; hatch: Vector2 }
interface Cap { of: Capped; look: Object3D; inside: BufferGeometry; count: Mesh[]; face: Mesh<PlaneGeometry, MeshBasicMaterial> }

export class Caps {
  readonly group = new Group();
  private caps = new Map<string, Cap>();
  private back: Material;
  private front: Material;
  private square = new PlaneGeometry(2, 2);
  private ball = new Sphere();

  constructor(private uniforms: SharedUniforms, private cut: Plane) {
    this.back = counter(BackSide, IncrementWrapStencilOp, cut);
    this.front = counter(FrontSide, DecrementWrapStencilOp, cut);
  }

  /** Deja la tapa de los componentes dados donde pasa ahora el plano. Sin ninguno, no dibuja nada. */
  show(list: ReadonlyMap<string, Capped>) {
    for (const [id, c] of this.caps) { const now = list.get(id); if (now?.look !== c.look || now.solid !== c.of.solid) this.drop(id); }
    let n = 0;
    for (const [id, of] of list) {
      const cap = this.caps.get(id) ?? this.make(id, of);
      const s = this.ball.copy(cap.inside.boundingSphere!).applyMatrix4(of.group.matrixWorld), away = this.cut.distanceToPoint(s.center), seen = Math.abs(away) < s.radius;
      for (const m of [...cap.count, cap.face]) m.visible = seen;
      if (!seen) continue;
      for (const m of cap.count) { m.matrixWorld.copy(of.group.matrixWorld); m.renderOrder = 0.1 + n * 1e-3; }
      cap.face.renderOrder = 0.1 + n++ * 1e-3 + 5e-4; // Cada uno cuenta, pinta y deja la plantilla a cero para el siguiente
      cap.face.position.copy(s.center).addScaledVector(this.cut.normal, -away);
      cap.face.quaternion.setFromUnitVectors(UP, this.cut.normal);
      cap.face.scale.setScalar(s.radius);
      cap.face.updateMatrixWorld();
      cap.face.material.color.copy(of.color);
    }
  }

  private make(id: string, of: Capped): Cap {
    const inside = filling(of.solid, of.look);
    inside.computeBoundingSphere();
    const count = [this.back, this.front].map((m) => new Mesh(inside, m));
    const paint = new MeshBasicMaterial({ side: DoubleSide });
    paint.stencilWrite = true; paint.stencilFunc = NotEqualStencilFunc; paint.stencilRef = 0;
    paint.stencilFail = paint.stencilZFail = paint.stencilZPass = ZeroStencilOp;
    const direction: IUniform<Vector2> = { value: of.hatch };
    paint.onBeforeCompile = (shader) => {
      Object.assign(shader.uniforms, { uHatch: this.uniforms.uHatch, uHatchDir: direction });
      shader.fragmentShader = shader.fragmentShader
        .replace("#include <common>", `#include <common>\nuniform float uHatch; uniform vec2 uHatchDir;\n${HATCHED}`)
        .replace("#include <opaque_fragment>", `outgoingLight = ${hatched};\n#include <opaque_fragment>`);
    };
    const cap: Cap = { of, look: of.look, inside, count, face: new Mesh(this.square, paint) };
    for (const m of count) m.matrixAutoUpdate = m.matrixWorldAutoUpdate = false; // Van donde la pieza
    for (const m of [...count, cap.face]) { m.frustumCulled = false; this.group.add(m); }
    this.caps.set(id, cap);
    return cap;
  }

  private drop(id: string) {
    const c = this.caps.get(id)!;
    this.group.remove(...c.count, c.face);
    c.inside.dispose(); c.face.material.dispose();
    this.caps.delete(id);
  }

  dispose() {
    for (const id of [...this.caps.keys()]) this.drop(id);
    for (const x of [this.back, this.front, this.square]) x.dispose();
  }
}
