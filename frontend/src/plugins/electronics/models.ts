/** Modelos propios de los componentes, hechos con formas simples y medidas del catálogo. Sin marcas ni piezas de terceros. */
import {
  BoxGeometry, type BufferGeometry, CanvasTexture, CatmullRomCurve3, CylinderGeometry, ExtrudeGeometry, Group, type Material, Mesh, MeshBasicMaterial, MeshStandardMaterial, Path, PlaneGeometry, Shape, SRGBColorSpace,
  TubeGeometry, Vector3,
} from "three";
import { drawLcd } from "./lcd";
import type { BoardState, LcdState, ServoState, TypeSpec } from "./types";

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
  rod(m: Material, r: number, h: number, at: [number, number, number], parent?: Group) { const x = this.add(new CylinderGeometry(r, r, h, 28), m, ...at, parent); x.rotation.x = Math.PI / 2; return x; }
  /** Placa con las esquinas redondeadas y sus agujeros de montaje. La cara de abajo queda en z. */
  plate(m: Material, w: number, h: number, r: number, thick: number, z: number, holes: [number, number, number][] = []) {
    const s = new Shape(), x = w / 2, y = h / 2;
    s.moveTo(-x + r, -y).lineTo(x - r, -y).absarc(x - r, -y + r, r, -Math.PI / 2, 0, false).lineTo(x, y - r).absarc(x - r, y - r, r, 0, Math.PI / 2, false)
      .lineTo(-x + r, y).absarc(-x + r, y - r, r, Math.PI / 2, Math.PI, false).lineTo(-x, -y + r).absarc(-x + r, -y + r, r, Math.PI, Math.PI * 1.5, false);
    for (const [hx, hy, hr] of holes) s.holes.push(new Path().absarc(hx, hy, hr, 0, Math.PI * 2, true));
    return this.add(new ExtrudeGeometry(s, { depth: thick, bevelEnabled: false, curveSegments: 12 }), m, 0, 0, z);
  }
  /** Dibujo pegado a una cara que mira a +Z. */
  decal(w: number, h: number, at: [number, number, number], scale: number, paint: (c: CanvasRenderingContext2D) => void, lit = false) {
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(w * scale);
    canvas.height = Math.round(h * scale);
    const c = canvas.getContext("2d");
    if (c) { c.setTransform(scale, 0, 0, scale, 0, 0); paint(c); }
    const map = this.own(new CanvasTexture(canvas));
    map.colorSpace = SRGBColorSpace;
    map.anisotropy = 8;
    const m = lit ? new MeshBasicMaterial({ map, toneMapped: false }) : new MeshStandardMaterial({ map, transparent: true, roughness: 0.6, polygonOffset: true, polygonOffsetFactor: -2 });
    const mesh = this.add(new PlaneGeometry(w, h), m, ...at);
    mesh.castShadow = false;
    return { mesh, map, canvas };
  }
  done(update: Model["update"] = () => false): Model { return { group: this.group, update, dispose: () => this.trash.forEach((x) => x.dispose()) }; }
}

function uno(spec: TypeSpec): Model {
  const k = new Kit(), [w, h] = spec.size, black = mat("#17191b", 0.7), metal = mat("#c4c8cb", 0.32, 0.9), top = 1.6;
  k.plate(mat("#1f5a52", 0.55), w, h, 2, top, 0, [[-20.3, -24.1, 1.6], [-19.1, 24.1, 1.6], [31.8, -19, 1.6], [31.8, 8.9, 1.6]]);
  k.box(metal, [16, 12, 10.8], [-33, 11.4, top + 5.4]);
  k.box(mat("#eceae4"), [0.4, 8, 7.6], [-41.1, 11.4, top + 5.4]);
  k.box(black, [13.5, 9, 10.8], [-29.5, -19, top + 5.4]);
  k.box(black, [35.6, 7.6, 3.6], [12.5, -11, top + 2.6]);
  for (let i = 0; i < 14; i++) for (const side of [-1, 1]) k.box(metal, [0.9, 0.5, 3], [12.5 - 16.5 + i * 2.54, -11 + side * 4, top + 1.4]);
  k.box(metal, [10.6, 4, 3.2], [-12, 2, top + 1.6]);
  k.box(mat("#d9dcde", 0.4), [6, 6, 2.4], [-28, 22, top + 1.2]);
  k.rod(mat("#a63a2c", 0.5), 1.6, 1.4, [-28, 22, top + 3]);
  // Las tiras de pines, cada una con sus agujeros.
  const hole = mat("#050607", 0.9), rows = new Map<number, [number, number][]>();
  for (const p of Object.values(spec.pins)) rows.set(p.at[1], [...(rows.get(p.at[1]) ?? []), [p.at[0], p.at[2]]]);
  for (const [y, pins] of rows) {
    const xs = pins.map((p) => p[0]).sort((a, b) => a - b);
    let from = xs[0]!;
    xs.forEach((x, i) => {
      k.box(hole, [1.1, 1.1, 0.2], [x, y, pins[0]![1]]);
      if (i + 1 < xs.length && xs[i + 1]! - x < 3) return;
      k.box(black, [x - from + 2.5, 2.5, 8.5], [(x + from) / 2, y, pins[0]![1] - 4.25]);
      from = xs[i + 1] ?? x;
    });
  }
  k.decal(w, h, [0, 0, top + 0.03], 16, (c) => {
    c.fillStyle = "#e9efe9";
    c.font = "600 2.1px 'Archivo Variable', sans-serif";
    c.textBaseline = "middle";
    for (const [name, p] of Object.entries(spec.pins)) {
      c.save();
      c.translate(w / 2 + p.at[0], h / 2 - p.at[1]);
      c.rotate(-Math.PI / 2);
      c.textAlign = p.at[1] > 0 ? "right" : "left";
      c.fillText(name.startsWith("GND") ? "GND" : name.replace(/^D/, ""), p.at[1] > 0 ? -2.2 : 2.2, 0);
      c.restore();
    }
    c.font = "600 3px 'Archivo Variable', sans-serif";
    c.textAlign = "left";
    c.fillText("ATmega328P", w / 2 - 4, h / 2 + 4);
    c.font = "600 2px 'Archivo Variable', sans-serif";
    c.fillText("ON", w / 2 + 22.5, h / 2 - 6);
    c.fillText("L", w / 2 - 3.4, h / 2 - 12.5);
  });
  const on = mat("#35563c", 0.4), blink = mat("#6d5a2a", 0.4);
  k.box(on, [2, 1.2, 0.8], [20.5, 6, top + 0.4]);
  k.box(blink, [2, 1.2, 0.8], [-6, 12.5, top + 0.4]);
  let last = "";
  return k.done((state) => {
    const s = state as BoardState | null, now = `${s?.powered ?? false}${s?.pins.D13 === "high"}`;
    if (now === last) return false;
    last = now;
    on.emissive.set(s?.powered ? "#3ddc6a" : "#000000");
    blink.emissive.set(s?.powered && s.pins.D13 === "high" ? "#ffb52e" : "#000000");
    return true;
  });
}

function servo(): Model {
  const k = new Kit(), body = mat("#3f6f9f", 0.38), white = mat("#eceae4", 0.45), dark = mat("#1c1e20", 0.7);
  // Eje en el origen y tapa en z = 0. El cuerpo sigue hacia +X.
  k.box(body, [23, 12.2, 22.5], [5.6, 0, -11.25]);
  k.box(body, [32.4, 12.2, 2.4], [5.6, 0, -5.6]);
  k.rod(body, 5.9, 4, [0, 0, 2]);
  k.rod(body, 2.9, 4, [6.2, 0, 2]);
  for (const x of [-8.3, 19.5]) k.rod(dark, 1.05, 2.6, [x, 0, -5.6]);
  k.box(dark, [2.4, 4.4, 1.6], [-6.6, 0, -19]);
  const horn = new Group();
  k.group.add(horn);
  k.rod(white, 3.4, 3.4, [0, 0, 5.4], horn);
  k.box(white, [14, 4, 1.5], [8, 0, 6.3], horn);
  k.rod(white, 2, 1.5, [15, 0, 6.3], horn);
  k.rod(mat("#8b9094", 0.3, 0.9), 1.4, 0.5, [0, 0, 7.3], horn);
  let last = NaN;
  horn.rotation.z = Math.PI / 2;
  return k.done((state) => {
    const angle = (state as ServoState | null)?.angle_deg ?? 90;
    if (angle === last) return false;
    last = angle;
    horn.rotation.z = (angle * Math.PI) / 180;
    return true;
  });
}

function lcd(spec: TypeSpec): Model {
  const k = new Kit(), [w, h] = spec.size, s = spec.lcd!, frame = mat("#1d2022", 0.45, 0.4), scale = 14;
  k.plate(mat("#2c5e34", 0.55), w, h, 1.5, 1.6, 0, [-1, 1].flatMap((x) => [-1, 1].map((y) => [x * 37.5, y * 15.5, 1.6] as [number, number, number])));
  const [vw, vh] = s.view;
  k.box(frame, [71.3, (26.4 - vh) / 2, 7], [0, vh / 2 + (26.4 - vh) / 4, 5.1]);
  k.box(frame, [71.3, (26.4 - vh) / 2, 7], [0, -vh / 2 - (26.4 - vh) / 4, 5.1]);
  k.box(frame, [(71.3 - vw) / 2, 26.4, 7], [vw / 2 + (71.3 - vw) / 4, 0, 5.1]);
  k.box(frame, [(71.3 - vw) / 2, 26.4, 7], [-vw / 2 - (71.3 - vw) / 4, 0, 5.1]);
  const glass = k.decal(vw, vh, [0, 0, 7.6], scale, () => {}, true);
  drawLcd(glass.canvas, null, s, scale);
  // Adaptador I2C en la espalda, con sus cuatro pines a la izquierda.
  k.box(mat("#23262a", 0.6), [41.5, 19, 1.6], [-17, 6.5, -5]);
  k.box(mat("#121416"), [10, 7.6, 2.4], [-18, 5, -7]);
  k.box(mat("#2f62a8", 0.5), [6.6, 6.6, 4.6], [-4, 5, -8]);
  k.box(mat("#121416"), [2.5, 10.4, 2.5], [-37, 8.75, -5]);
  for (const p of Object.values(spec.pins)) k.box(mat("#d6b866", 0.3, 0.9), [5, 0.64, 0.64], [p.at[0] + 1.4, p.at[1], p.at[2]]);
  let last = "";
  return k.done((state) => {
    const now = JSON.stringify([(state as LcdState | null)?.cells, (state as LcdState | null)?.glyphs, (state as LcdState | null)?.backlight]);
    if (now === last) return false;
    last = now;
    drawLcd(glass.canvas, state as LcdState | null, s, scale);
    glass.map.needsUpdate = true;
    return true;
  });
}

/** Sin modelo propio ni dibujo: una caja con sus medidas, para que al menos se vea dónde está. */
function plain(spec: TypeSpec): Model {
  const k = new Kit(), [w, h, d] = spec.size;
  // Sin modelo propio, una caja con sus medidas: sobre el origen, o bajo el eje si es lo que gira
  k.box(mat("#5b6268", 0.7), [w, h, d], [0, 0, spec.kind === "servo" || spec.kind === "motor" ? -d / 2 : d / 2]);
  return k.done();
}

export function build(type: string, spec: TypeSpec): Model {
  return spec.kind === "board" ? uno(spec) : type === "servo_sg90" ? servo() : spec.kind === "lcd" ? lcd(spec) : plain(spec);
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
