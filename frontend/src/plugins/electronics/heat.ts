/** Los colores de la cámara térmica. Del aire a lo más caliente, con una escala que no cambia a cada momento. */
import { Color, DataTexture, DoubleSide, LinearFilter, type Material, Mesh, MeshBasicMaterial, MeshStandardMaterial, type Object3D, PlaneGeometry, SRGBColorSpace } from "three";
import type { BenchState, DeviceState, PlateHeat } from "./types";

export const ROOM = 25;
/** De frío a caliente, cada vez más claro: se entiende también sin distinguir colores. */
export const HEAT = ["#2a1a5e", "#5a167e", "#942c80", "#cf4070", "#f76f5c", "#feae76", "#fcf3b0"] as const;
export const NO_DATA = "#666c71";
/** La placa: sin datos también, más oscura para que las piezas destaquen. */
export const BOARD = "#454b50";
/** Los cables: están, pero no distraen. */
export const QUIET = "#33383d";
const TOPS = [50, 80, 120, 180, 300];

export const tempOf = (s: unknown): number | null => (s as DeviceState | null | undefined)?.temp_C ?? null;

/** Hasta dónde llega la escala. Sube en cuanto hace falta y solo baja si sobra bastante. */
export function topFor(hottest: number, now = TOPS[0]!): number {
  const fits = TOPS.find((x) => x >= hottest) ?? TOPS.at(-1)!;
  return fits >= now || hottest < 0.8 * fits ? fits : now;
}

export function heatColor(temp: number, top: number, into = new Color()): Color {
  const x = Math.min(Math.max((temp - ROOM) / (top - ROOM), 0), 1) * (HEAT.length - 1), i = Math.min(Math.floor(x), HEAT.length - 2);
  return into.set(HEAT[i]!).lerp(new Color(HEAT[i + 1]!), x - i);
}

export interface Hot { id: string; temp: number }
/** Las piezas que se apartan del aire, de la más caliente a la menos. */
export const hottest = (bench: BenchState | null): Hot[] =>
  Object.entries(bench?.components ?? {}).flatMap(([id, s]) => { const temp = "power_mW" in s ? tempOf(s) : null; return temp === null ? [] : [{ id, temp }]; }).sort((a, b) => b.temp - a.temp);

/** Pinta mallas con un color plano y recuerda cómo eran. */
export class Paint {
  private readonly old = new Map<Mesh, Material | Material[]>();
  private readonly made: MeshStandardMaterial[] = [];
  /** `skip`: lo que ya pinta otro. Devuelve con qué cambiar el color. */
  cover(root: Object3D, skip?: Set<Object3D>): (color: Color) => void {
    const m = new MeshStandardMaterial({ roughness: 1, toneMapped: false });
    this.made.push(m);
    const walk = (o: Object3D) => {
      if (skip?.has(o)) return;
      if (o instanceof Mesh && !this.old.has(o)) { this.old.set(o, o.material as Material); o.material = m; }
      o.children.forEach(walk);
    };
    walk(root);
    return (color) => { m.color.copy(color).multiplyScalar(0.3); m.emissive.copy(color).multiplyScalar(0.75); };
  }
  restore() {
    this.old.forEach((m, o) => { o.material = m; });
    this.made.forEach((m) => m.dispose());
    this.old.clear();
    this.made.length = 0;
  }
}

/** mm sobre el barniz y las letras. */
const GAP = 0.12;

/** El calor de la placa, pintado encima y debajo de ella. */
export class PlatePaint {
  readonly mesh: Mesh<PlaneGeometry, MeshBasicMaterial>;
  private readonly texture: DataTexture;
  private last = "";
  constructor(private readonly shape: PlateHeat, thickness: number) {
    const { nx, ny, cell_mm: c, x, y } = shape;
    this.texture = new DataTexture(new Uint8Array(4 * nx * ny), nx, ny);
    this.texture.colorSpace = SRGBColorSpace;
    this.texture.magFilter = this.texture.minFilter = LinearFilter;
    const flat = new PlaneGeometry(nx * c, ny * c).translate(x + (nx * c) / 2, y + (ny * c) / 2, thickness + GAP);
    this.mesh = new Mesh(flat, new MeshBasicMaterial({ map: this.texture, alphaTest: 0.5, toneMapped: false, side: DoubleSide }));
    this.mesh.matrixAutoUpdate = false;
    const under = new Mesh(flat, this.mesh.material);
    under.position.z = -thickness - 2 * GAP;
    this.mesh.add(under);
    this.mesh.raycast = under.raycast = () => {}; // Se sigue pudiendo pulsar la placa
  }
  fits(p: PlateHeat) { return p.nx === this.shape.nx && p.ny === this.shape.ny && p.x === this.shape.x && p.y === this.shape.y; }
  /** ¿Ha cambiado? */
  show(p: PlateHeat, top: number): boolean {
    const key = `${top} ${p.top_C} ${p.cells}`;
    if (key === this.last) return false;
    this.last = key;
    const raw = atob(p.cells), out = this.texture.image.data as Uint8Array, c = new Color();
    const table = Array.from({ length: 256 }, (_, i) => { heatColor(ROOM + (Math.max(i - 1, 0) / 254) * (p.top_C - ROOM), top, c).convertLinearToSRGB(); return [c.r * 255, c.g * 255, c.b * 255]; });
    for (let i = 0; i < raw.length; i++) { const v = raw.charCodeAt(i); out.set(table[v]!, 4 * i); out[4 * i + 3] = v ? 255 : 0; }
    this.texture.needsUpdate = true;
    return true;
  }
  dispose() { this.mesh.removeFromParent(); this.mesh.geometry.dispose(); this.mesh.material.dispose(); this.texture.dispose(); }
}
