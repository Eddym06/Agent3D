/** La fresadora con la herramienta de verdad: su diámetro, su punta y lo que sobresale del portaherramientas. */
import { BufferAttribute, type BufferGeometry, CylinderGeometry, Group, type Object3D, Vector3 } from "three";
import { box, type Kit, laserRig, shade, turned } from "../making/machines";
import { JAW, laserFit, laserModel, loadModel, millScale, millUrl, REST } from "../making/models";
import type { Shape } from "./state";

export interface CncRig {
  root: Group; bed: number; scale: number; span: Vector3;
  /** Lo que la mesa ha movido la pieza, si se mueve. */ offset?: Vector3;
  /** De dónde sale el refrigerante, en el mundo. */ nozzles?: Vector3[];
  /** Desde dónde se ve el cambio de herramienta. */ changing?: { target: [number, number, number]; position: [number, number, number] };
  /** Quita puertas y frente. */ open?(inside: boolean): void;
  move(at: Vector3, number: number, spin: number, on: boolean, swap: { i: number; u: number } | null): void;
}

/** Genera una geometría helicoidal realista con perfil de punta configurable: plana, esférica (ball), tórica (bull), broca (drill), chaflán (vee) o macho roscado (tap). Radio unitario, punta en z=0. */
function flutedProfile(
  h: number,
  flutes: number,
  turns: number,
  core: number,
  radiusAt: (z: number) => number,
  threadPitch = 0,
): BufferGeometry {
  const around = Math.max(flutes * 14, 24), up = threadPitch > 0 ? 64 : 44, pos: number[] = [], index: number[] = [];
  for (let j = 0; j <= up; j++) {
    const z = (h * j) / up;
    const outer = Math.max(radiusAt(z), 0.004);
    const thread = threadPitch > 0 && z > h * 0.12 ? 1 - 0.13 * Math.sin((z / threadPitch) * Math.PI) ** 2 : 1;
    // Suaviza las hélices justo en el extremo de punta muy aguda para evitar artefactos
    const fluteDepth = (1 - core) * Math.min(1, outer / 0.35);
    for (let i = 0; i <= around; i++) {
      const a = (i / around) * Math.PI * 2;
      const f = ((a * flutes) / (Math.PI * 2)) % 1;
      const dip = f < 0.58 ? Math.sin((f / 0.58) * Math.PI) ** 0.78 : 0;
      const r = outer * (1 - fluteDepth * dip) * (dip < 0.15 ? thread : 1);
      const spin = a + (z / Math.max(h, 1e-4)) * turns * Math.PI * 2;
      pos.push(Math.cos(spin) * r, Math.sin(spin) * r, z);
    }
  }
  for (let j = 0; j < up; j++) for (let i = 0; i < around; i++) {
    const p = j * (around + 1) + i, q = p + around + 1;
    index.push(p, p + 1, q, p + 1, q + 1, q);
  }
  const cBot = pos.length / 3; pos.push(0, 0, 0);
  for (let i = 0; i < around; i++) index.push(cBot, i + 1, i);
  const cTop = pos.length / 3, topRow = up * (around + 1); pos.push(0, 0, h);
  for (let i = 0; i < around; i++) index.push(cTop, topRow + i, topRow + i + 1);
  const g = new CylinderGeometry();
  g.deleteAttribute("normal"); g.deleteAttribute("uv"); g.clearGroups();
  g.setAttribute("position", new BufferAttribute(new Float32Array(pos), 3));
  g.setIndex(index);
  g.computeVertexNormals();
  return g;
}

/** Con la punta en el origen y el eje hacia arriba. Cubre fresa plana, esférica, tórica, plato de planear, broca helicoidal, chaflán/V y macho de roscar. */
export function toolModel(k: Kit, t: Shape): Group {
  const root = new Group(), r = t.diameter / 2;
  const shankMat = k.paint("#c0c7cd", 0.2, 0.94);
  const tialn = k.paint("#3c3844", 0.26, 0.86); // Recubrimiento TiAlN carburo oscuro
  const tin = k.paint("#cca43d", 0.25, 0.88);   // Recubrimiento TiN dorado (brocas, machos, chaflán)
  const zrn = k.paint("#d6d9d5", 0.18, 0.95);   // Carburo pulido / ZrN (esféricas)
  const darkBody = k.paint("#272b30", 0.42, 0.78);
  const carbide = k.paint("#d4a438", 0.28, 0.86);

  const angle = t.angle > 10 && t.angle < 175 ? t.angle : t.type === "drill" ? 118 : 90;
  const cone = (t.type === "drill" || t.type === "vee") ? r / Math.tan((angle * Math.PI) / 360) : 0;
  const corner = t.type === "ball" ? r : t.type === "bull" ? Math.min(t.corner || r * 0.25, r * 0.85) : 0;
  // El filo es el declarado; solo crece si no da ni para la punta.
  const edge = Math.max(Math.min(Math.max(t.cut_length, cone, corner), t.stickout), 0.1);
  const rod = (radius: number, from: number, mat = shankMat) => {
    const h = Math.max(t.stickout - from, 0.1) + 2;
    return k.mesh(new CylinderGeometry(radius, radius, h, 32).rotateX(Math.PI / 2), mat, 0, 0, from + h / 2);
  };

  // 1. Plato de planear con plaquitas intercambiables y tornillos Torx
  if (t.type === "face") {
    const bodyH = Math.max(edge * 1.35, r * 0.55);
    root.add(
      k.mesh(turned([
        [0, r * 0.14], [r * 0.24, r * 0.14], [r * 0.28, r * 0.05], [r * 0.76, r * 0.05],
        [r * 0.95, r * 0.1], [r * 0.98, bodyH * 0.42], [r * 0.88, bodyH * 0.78],
        [r * 0.56, bodyH], [r * 0.46, bodyH * 1.12], [0, bodyH * 1.12],
      ], 40), darkBody),
      // Tornillo central de amarre del plato
      k.mesh(new CylinderGeometry(r * 0.2, r * 0.2, r * 0.08, 12).rotateX(Math.PI / 2), shankMat, 0, 0, r * 0.11),
      rod(r * 0.44, bodyH),
    );
    const nIns = Math.max(4, Math.min(t.flutes || 5, 10));
    for (let i = 0; i < nIns; i++) {
      const a = (i / nIns) * Math.PI * 2;
      const ins = k.mesh(box(r * 0.24, r * 0.11, r * 0.26, r * 0.015), carbide, Math.cos(a) * r * 0.88, Math.sin(a) * r * 0.88, r * 0.13);
      ins.rotation.z = a + 0.18;
      ins.rotation.x = 0.12;
      const scr = k.mesh(new CylinderGeometry(r * 0.042, r * 0.042, r * 0.13, 8), darkBody, Math.cos(a + 0.06) * r * 0.84, Math.sin(a + 0.06) * r * 0.84, r * 0.14);
      scr.rotation.z = a;
      root.add(ins, scr);
    }
    return root;
  }

  // 2. Broca helicoidal (twist drill), macho de roscar (tap), chaflán/V (vee), esférica (ball), tórica (bull) y plana (flat)
  const flutes = t.type === "drill" ? 2 : t.type === "tap" ? 3 : Math.max(2, Math.min(t.flutes || 4, 6));
  let radiusAt: (z: number) => number;
  let core = 0.60;
  let turns = edge / (r * 6.8);
  let cutMat = tialn;
  let threadPitch = 0;

  if (t.type === "drill") {
    core = 0.50;
    turns = edge / (r * 5.2);
    cutMat = tin;
    radiusAt = (z) => (z < cone ? Math.max(0.08, z / Math.max(cone, 1e-4)) : 1);
  } else if (t.type === "vee") {
    core = 0.58;
    turns = edge / (r * 14);
    cutMat = tin;
    radiusAt = (z) => (z < cone ? Math.max(0.03, z / Math.max(cone, 1e-4)) : 1);
  } else if (t.type === "ball") {
    core = 0.62;
    turns = edge / (r * 6.5);
    cutMat = zrn;
    radiusAt = (z) => (z < r ? Math.sqrt(Math.max(0.002, 1 - (1 - z / r) ** 2)) : 1);
  } else if (t.type === "bull") {
    core = 0.62;
    turns = edge / (r * 6.5);
    cutMat = tialn;
    const rc = corner / r;
    radiusAt = (z) => (z < corner ? (1 - rc) + rc * Math.sqrt(Math.max(0, 1 - (1 - z / corner) ** 2)) : 1);
  } else if (t.type === "tap") {
    core = 0.66;
    turns = edge / (r * 9.5);
    cutMat = tin;
    threadPitch = Math.max(0.6, Math.min(r * 0.36, 2.0));
    const lead = Math.min(edge * 0.28, r * 1.6);
    radiusAt = (z) => (z < lead ? 0.68 + 0.32 * (z / Math.max(lead, 1e-4)) : 1);
  } else {
    // Fresa plana de carburo
    core = 0.58;
    turns = edge / (r * 6.2);
    cutMat = tialn;
    radiusAt = () => 1;
  }

  const cutGeo = flutedProfile(edge, flutes, turns, core, radiusAt, threadPitch);
  const cutMesh = k.mesh(cutGeo, cutMat);
  cutMesh.scale.set(r, r, 1);
  root.add(cutMesh);

  // Cuello rebajado en machos/fresas largas + mango rectificado
  if (t.stickout > edge + r * 0.8) {
    const neckH = Math.min(r * 0.7, (t.stickout - edge) * 0.35);
    const neckR = t.type === "tap" ? r * 0.78 : r * 0.94;
    root.add(k.mesh(new CylinderGeometry(r * 0.995, neckR, neckH, 24).rotateX(Math.PI / 2), shankMat, 0, 0, edge + neckH / 2));
    root.add(rod(r * 0.995, edge + neckH));
  } else {
    root.add(rod(r * 0.995, edge));
  }
  return root;
}

export async function millFor(k: Kit, stock: [number, number, number], grip: number, shapes: Shape[]) {
  const scene = await loadModel(k, millUrl), f = millScale(stock, Math.max(0, ...shapes.map((t) => t.stickout))), bed = REST * f, root = new Group(), part = (name: string) => scene.getObjectByName(name) as Object3D;
  const gantry = part("gantry"), saddle = part("saddle"), spindle = part("spindle"), holder = part("holder"), jaw = part("jaw"), other = jaw.clone();
  other.rotation.z = Math.PI;
  scene.add(other);
  scene.scale.setScalar(f);
  const down = REST + Math.min(0, grip / f - JAW), half = stock[1] / 2 / f;
  jaw.position.set(0, half, down); other.position.set(0, -half, down);
  jaw.visible = other.visible = grip > 0;
  const tools = new Map(shapes.map((t) => [t.number, { model: toolModel(k, t), reach: t.stickout }]));
  root.add(scene, shade(k, 860 * f, 740 * f), ...[...tools.values()].map((t) => t.model));
  return {
    root, bed, scale: f, span: new Vector3(840 * f, 740 * f, 640 * f),
    /** Punta en el mundo, herramienta puesta y giro acumulado. */
    move(at: Vector3, number: number, spin: number) {
      const now = tools.get(number), y = at.y / f, reach = now?.reach ?? 40, up = (at.z + reach) / f;
      gantry.position.y = saddle.position.y = y;
      saddle.position.x = at.x / f;
      spindle.position.set(at.x / f, y, up); holder.position.copy(spindle.position);
      holder.rotation.z = -spin;
      for (const [n, t] of tools) t.model.visible = n === number;
      if (now) { now.model.position.copy(at); now.model.rotation.z = -spin; }
    },
  };
}

/** El láser, con el haz encendido solo donde lo enciende el programa. */
export async function laserFor(k: Kit, stock: [number, number, number]) {
  const rig = await laserModel(k, ...stock).catch(() => laserRig(k, stock[0], stock[1]));
  return { root: rig.root, bed: rig.bed, scale: laserFit(...stock), span: rig.span, move(at: Vector3, _number: number, _spin: number, on: boolean) { rig.tool(at, 0, 0, on); } };
}
