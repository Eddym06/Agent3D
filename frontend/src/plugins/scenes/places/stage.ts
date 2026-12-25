/** El montador: levanta un lugar a partir de su hoja y su biblioteca. Aquí no se nombra ningún lugar ni ningún objeto; si uno necesita algo especial, le falta un constructor o un modelo. */
import {
  ACESFilmicToneMapping, AmbientLight, BackSide, Box3, CanvasTexture, CylinderGeometry, Euler, ExtrudeGeometry, Group, Mesh, MeshBasicMaterial, MeshStandardMaterial, Path, PlaneGeometry, PMREMGenerator, PointLight, Shape,
  SphereGeometry, Vector3, type WebGLRenderer,
} from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import type { Studio } from "../../viewer/stage";
import type { DemoData } from "../demo/types";
import { cast } from "../library/actors/cast";
import type { Library } from "../library";
import { seed } from "../library/seed";
import { grain, planks } from "../library/wood";
import { builders, type Site, slab } from "./builders";
import { furnish, type Placed } from "./props";
import type { PlaceKit } from "./types";

const RAD = Math.PI / 180;
export interface Scenery {
  update?(dt: number, target?: Vector3): void; group: Group; props: Map<string, Placed>; /** Calzo bajo el conjunto. */ block: Mesh | null;
  studio: Omit<Studio, "render" | "outline" | "scale">; dispose(): void;
}

export function build(kit: PlaceKit, lib: Library, d: DemoData, renderer: WebGLRenderer, dark: boolean): Scenery {
  const { sheet } = kit, table = kit.on === "table" ? sheet.table : null, surface = table ?? sheet.ground!, group = new Group(), trash: { dispose(): void }[] = [];
  const own = <T extends { dispose(): void }>(x: T) => { trash.push(x); return x; };
  const [cx, cy] = d.center, [w, t] = d.bench, z = d.table_z, front = cy - t * 0.38, back = front + t, top = table?.height ?? 0, floor = z - top;
  // Lo que crece la superficie con un diseño grande: el decorado se abre con ella.
  // Lo de la pared no baja cuando el diseño va al suelo.
  const eye = floor + (sheet.table?.height ?? 0);
  const s = Math.max(w / surface.size[0], 1), wallY = back + (sheet.walls[0]?.gap ?? 0);

  const glow = dark ? sheet.light.night : sheet.light.day;
  const yard = new Group();
  yard.position.set(cx, cy, floor);
  group.add(yard);
  const site: Site = {
    group: yard, width: w, depth: t, back: back - cy, top, wall: wallY - cy, spread: s, own, trash, dark, sun: new Vector3(...glow.key.toward).normalize(), material: (id) => lib.material(id),
    room: { half: Math.max(sheet.ground?.half ?? 0, w / 2 + (sheet.ground?.side ?? 0)), back: Math.max(sheet.ground?.back ?? 0, t * 0.62 + (sheet.ground?.behind ?? 0)) },
  };

  if (table) {
    const { hole } = table, tile = lib.tile(table.material ?? sheet.wood);
    const one = table.top === "slab", shape = one && hole ? own(pierced(w, t, table.thick, [hole[0] * s, t / 2 + hole[1], hole[2], hole[3]], tile)) : one ? grain(new RoundedBoxGeometry(w, t, table.thick, 4, Math.min(4, table.thick / 4)).translate(0, 0, -table.thick / 2), new Vector3(w, t, table.thick), 5, 1 / tile) : planks(w, t, table.thick);
    const slabTop = new Mesh(own(shape), lib.material(table.material ?? sheet.wood));
    slabTop.position.set(cx, front + t / 2, z);
    slabTop.receiveShadow = true;
    slabTop.castShadow = table.height !== null;
    group.add(slabTop);
    if (table.dapple) group.add(leaves(w, t, slabTop.position, own));
    if (table.legs && table.height) for (const x of [-w / 2 + 110, w / 2 - 110]) for (const y of [front + 99 - cy, back - 106 - cy]) slab(site, x, y, 0, 72, 72, table.height - table.thick, lib.material(table.legs));
  }
  /** Plano con baldosas de su tamaño real. Los materiales de madera se pintan por vértice en las cajas; en un plano, no. */
  const plane = (id: string, width: number, height: number) => {
    const g = own(new PlaneGeometry(width, height)), uv = g.getAttribute("uv"), tile = lib.tile(id);
    for (let i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * (width / tile), uv.getY(i) * (height / tile));
    let m = lib.material(id);
    if (m.vertexColors) { m = own(m.clone()); m.vertexColors = false; }
    const o = new Mesh(g, m);
    o.receiveShadow = true;
    group.add(o);
    return o;
  };
  if (sheet.ground?.material) plane(sheet.ground.material, 34000, 34000).position.set(cx, cy, floor - 0.5);
  for (const x of sheet.walls) {
    const o = plane(x.material, x.size[0], x.size[1]);
    o.geometry.rotateX(Math.PI / 2);
    o.position.set(cx, back + x.gap, eye + x.center);
  }
  for (const b of sheet.build) builders[b.kind]?.(site, b.params);
  decorate(kit, lib, group, own, { cx, cy, z, eye, floor, back, wallY, s, wider: Math.max(0, (w - surface.size[0]) / 2) });

  const { props, block } = furnish(lib, sheet.wood, d, group, trash);

  if (sheet.light.fill) group.add(new AmbientLight(...sheet.light.fill));
  for (const l of sheet.light.lamps) {
    const bulb = new PointLight(l.color, dark ? l.night : l.day, l.reach * s, 2);
    bulb.position.set(cx + l.at[0] * s, back + l.at[1], z + l.at[2]);
    group.add(bulb);
  }
  const map = lib.sky(glow.sky), pmrem = new PMREMGenerator(renderer), env = own(pmrem.fromEquirectangular(map));
  pmrem.dispose();
  if (sheet.light.backdrop) {
    const dome = new Mesh(own(new SphereGeometry(15000, 48, 24)), own(new MeshBasicMaterial({ map, side: BackSide, depthWrite: false })));
    dome.rotation.x = Math.PI / 2;
    dome.renderOrder = -10;
    yard.add(dome);
  }

  const half = sheet.shade.half === null ? w / 2 : sheet.shade.half * s;
  const region = new Box3(new Vector3(cx - half, table ? front : cy - t / 2, table?.height ? floor : floor - 20), new Vector3(cx + half, wallY, z + (table ? sheet.shade.height : w)));
  if (table) for (const [x, y, h] of sheet.shade.points) region.expandByPoint(new Vector3(cx + x, cy + y, z + h));
  const { view } = sheet;
  return {
    group, props, block, update: cast(group, d, kit.on === "table", trash),
    studio: {
      environment: env.texture, intensity: glow.intensity, turn: new Euler(Math.PI / 2, 0, 0), exposure: glow.exposure, toneMapping: ACESFilmicToneMapping,
      key: { from: glow.key.toward, color: glow.key.color, power: glow.key.power, blur: glow.key.blur },
      region, reach: { tilt: view.tilt, turn: view.turn, distance: [view.distance[0], view.distance[1] * s] },
    },
    dispose() { trash.forEach((x) => x.dispose()); group.clear(); },
  };
}

/** Encimera de una pieza con un hueco y los cantos matados. Cara de arriba en Z = 0. */
function pierced(w: number, t: number, thick: number, [x, y, a, b]: [number, number, number, number], tile: number) {
  const r = 30, c = 3, u = a / 2 - c, v = b / 2 - c, out = new Shape().moveTo(c - w / 2, c - t / 2).lineTo(w / 2 - c, c - t / 2).lineTo(w / 2 - c, t / 2 - c).lineTo(c - w / 2, t / 2 - c).closePath();
  const cut = new Path().moveTo(x - u + r, y - v).lineTo(x + u - r, y - v).absarc(x + u - r, y - v + r, r, -Math.PI / 2, 0, false).lineTo(x + u, y + v - r).absarc(x + u - r, y + v - r, r, 0, Math.PI / 2, false);
  out.holes.push(cut.lineTo(x - u + r, y + v).absarc(x - u + r, y + v - r, r, Math.PI / 2, Math.PI, false).lineTo(x - u, y - v + r).absarc(x - u + r, y - v + r, r, Math.PI, Math.PI * 1.5, false));
  const g = new ExtrudeGeometry(out, { depth: thick - 2 * c, bevelSize: c, bevelThickness: c, bevelSegments: 3, curveSegments: 8 }).translate(0, 0, c - thick), at = g.getAttribute("position"), n = g.getAttribute("normal"), uv = g.getAttribute("uv");
  for (let i = 0; i < at.count; i++) uv.setXY(i, (Math.abs(n.getX(i)) > 0.7 ? at.getY(i) : at.getX(i)) / tile, (Math.abs(n.getZ(i)) > 0.7 ? at.getY(i) : at.getZ(i)) / tile);
  return g;
}

interface Spot { cx: number; cy: number; z: number; eye: number; floor: number; back: number; wallY: number; s: number; wider: number }

/** Muebles y objetos fijos: en la mesa, en el suelo, colgados o encima de otro. */
function decorate(kit: PlaceKit, lib: Library, group: Group, own: <T extends { dispose(): void }>(x: T) => T, at: Spot) {
  const done = new Map<string, Mesh>(), items = kit.sheet.decor, byId = new Map(items.map((i) => [i.id, i]));
  let peg: MeshStandardMaterial | null = null;
  const put = (id: string): Mesh | null => {
    const ready = done.get(id), i = byId.get(id);
    if (ready || !i) return ready ?? null;
    const o = lib.model(i.model), [x, y, h] = i.at;
    if (!o) return null;
    done.set(id, o);
    o.rotation.set(i.turn[0] * RAD, i.turn[1] * RAD, i.turn[2] * RAD, "ZYX");
    o.scale.setScalar(i.scale);
    o.castShadow = o.receiveShadow = true;
    const line = i.edge === "back" ? at.back : at.cy;
    if (i.on === "table") o.position.set(at.cx + x * at.s, line + y, at.z + h);
    else if (i.on === "floor") o.position.set(at.cx + x + Math.sign(x) * at.wider, line + y, at.floor + h);
    else if (i.on === "wall") {
      // Colgada del borde de arriba y casi rozando el listón, cada una de su clavija.
      o.updateMatrixWorld(true);
      const b = new Box3().setFromObject(o), c = b.getCenter(new Vector3()), px = at.cx + x * at.s;
      o.position.set(px - c.x, at.wallY - 22 - h - b.max.y, at.eye + y - b.max.z);
      peg ??= own(new MeshStandardMaterial({ color: "#3b2c22", roughness: 0.6 }));
      const stick = new Mesh(own(new CylinderGeometry(3.6, 3.6, 34, 14)), peg);
      stick.position.set(px, at.wallY - 34, at.eye + y - 4);
      stick.castShadow = stick.receiveShadow = true;
      group.add(stick);
    } else {
      const under = put(i.on), below = byId.get(i.on), base = below && lib.card(below.model);
      if (!under || !below) return null;
      o.position.set(x, y, 0).applyAxisAngle(new Vector3(0, 0, 1), below.turn[2] * RAD).add(under.position);
      o.position.z = under.position.z + (base?.top ?? base?.size[2] ?? 0) * below.scale + h;
    }
    group.add(o);
    return o;
  };
  for (const i of items) put(i.id);
}

/** Sombra de hojas: el volumen de sombras se concentra sobre la pieza, así que en el resto de la mesa se dibuja. */
function leaves(w: number, t: number, at: Vector3, own: <T extends { dispose(): void }>(x: T) => T) {
  const mask = document.createElement("canvas"), random = seed(658);
  mask.width = mask.height = 512;
  const ink = mask.getContext("2d")!;
  for (let i = 0; i < 77; i++) {
    const a = random() * 512, b = random() * 512;
    if (Math.hypot(a - 256, b - 256) < 136) continue;
    for (let j = 0; j < 19; j++) {
      ink.beginPath();
      ink.ellipse(a + random() * 56 - 28, b + random() * 58 - 29, 3 + random() * 9, 2 + random() * 5, random() * 3, 0, Math.PI * 2);
      ink.fill();
    }
  }
  const o = new Mesh(own(new PlaneGeometry(w, t)), own(new MeshBasicMaterial({ color: 0x273547, map: own(new CanvasTexture(mask)), transparent: true, opacity: 0.21, depthWrite: false })));
  o.position.copy(at);
  o.position.z += 0.15;
  return o;
}
