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

/** Cuerpo cilíndrico real de plato de planear (shell mill 45°) con cajeras profundas de viruta talladas delante de cada plaquita. */
function faceMillBody(r: number, h: number, nIns: number): BufferGeometry {
  const around = nIns * 20, up = 16, pos: number[] = [], index: number[] = [];
  const chamH = Math.min(h * 0.34, r * 0.24);
  const topCham = h * 0.14;
  for (let j = 0; j <= up; j++) {
    const t = j / up, z = h * t;
    let baseR = r * 0.96;
    if (z < chamH) baseR = r * (0.78 + 0.18 * (z / Math.max(chamH, 1e-4)));
    else if (z > h - topCham) baseR = r * (0.96 - 0.14 * ((z - (h - topCham)) / Math.max(topCham, 1e-4)));
    const gulletZ = Math.max(0, 1 - Math.max(0, z - h * 0.18) / (h * 0.68));
    for (let i = 0; i <= around; i++) {
      const a = (i / around) * Math.PI * 2;
      const f = ((a * nIns) / (Math.PI * 2)) % 1;
      const pocket = f < 0.42 ? Math.sin((f / 0.42) * Math.PI) ** 0.72 : 0;
      const rad = baseR * (1 - 0.26 * pocket * gulletZ);
      pos.push(Math.cos(a) * rad, Math.sin(a) * rad, z);
    }
  }
  for (let j = 0; j < up; j++) for (let i = 0; i < around; i++) {
    const p = j * (around + 1) + i, q = p + around + 1;
    index.push(p, p + 1, q, p + 1, q + 1, q);
  }
  const cBot = pos.length / 3; pos.push(0, 0, chamH * 0.35);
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
  const shankMat = k.paint("#c4cbd1", 0.18, 0.95);
  const tialn = k.paint("#3a3643", 0.24, 0.88); // Recubrimiento TiAlN carburo oscuro
  const tin = k.paint("#cfa63c", 0.22, 0.90);   // Recubrimiento TiN dorado (brocas, machos, chaflán)
  const zrn = k.paint("#d8dbd7", 0.16, 0.96);   // Carburo pulido / ZrN (esféricas)
  const bodySteel = k.paint("#363c44", 0.34, 0.84);
  const darkBolt = k.paint("#1e2227", 0.40, 0.78);
  const carbide = k.paint("#d8a634", 0.22, 0.88);

  const angle = t.angle > 10 && t.angle < 175 ? t.angle : t.type === "drill" ? 118 : 90;
  const cone = (t.type === "drill" || t.type === "vee") ? r / Math.tan((angle * Math.PI) / 360) : 0;
  const corner = t.type === "ball" ? r : t.type === "bull" ? Math.min(t.corner || r * 0.25, r * 0.85) : 0;
  // El filo es el declarado; solo crece si no da ni para la punta.
  const edge = Math.max(Math.min(Math.max(t.cut_length, cone, corner), t.stickout), 0.1);
  const rod = (radius: number, from: number, mat = shankMat) => {
    const h = Math.max(t.stickout - from, 0.1) + 2;
    return k.mesh(new CylinderGeometry(radius, radius, h, 32).rotateX(Math.PI / 2), mat, 0, 0, from + h / 2);
  };

  // 1. Plato de planear real (shell mill 45°) con cajeras talladas, plaquitas encajadas, tornillos Torx y tornillo central de portaplatos
  if (t.type === "face") {
    const nIns = Math.max(4, Math.min(t.flutes || 5, 8));
    const bodyH = Math.max(edge * 1.15, r * 0.62);
    const insW = r * 0.30, insT = r * 0.10, insH = r * 0.26;
    root.add(
      k.mesh(faceMillBody(r, bodyH, nIns), bodySteel),
      k.mesh(turned([
        [0, bodyH], [r * 0.78, bodyH], [r * 0.78, bodyH + r * 0.14],
        [r * 0.56, bodyH + r * 0.24], [r * 0.46, bodyH + r * 0.32], [0, bodyH + r * 0.32],
      ], 32), darkBolt),
      k.mesh(new CylinderGeometry(r * 0.24, r * 0.22, r * 0.12, 16).rotateX(Math.PI / 2), darkBolt, 0, 0, r * 0.09),
      k.mesh(new CylinderGeometry(r * 0.12, r * 0.12, r * 0.04, 6).rotateX(Math.PI / 2), shankMat, 0, 0, r * 0.04),
      rod(r * 0.44, bodyH + r * 0.26),
    );
    for (let i = 0; i < nIns; i++) {
      const a = ((i + 0.06) / nIns) * Math.PI * 2;
      const gIns = new Group();
      gIns.position.set(Math.cos(a) * r * 0.85, Math.sin(a) * r * 0.85, insH * 0.48);
      gIns.rotation.z = a;
      const plate = k.mesh(box(insW, insT, insH, r * 0.015), carbide, 0, 0, 0);
      plate.rotation.y = 0.32;
      const torx = k.mesh(new CylinderGeometry(r * 0.048, r * 0.048, insT * 1.25, 8), darkBolt, 0, 0, 0);
      gIns.add(plate, torx);
      root.add(gIns);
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
