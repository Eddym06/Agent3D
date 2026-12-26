/** Lo que ven los sensores, dibujado en la escena: el haz del ultrasonidos, el rayo de los de luz y los puntos del LiDAR. */
import { AdditiveBlending, BufferAttribute, BufferGeometry, ConeGeometry, DoubleSide, Group, Line, LineBasicMaterial, LineLoop, Matrix4, Mesh, MeshBasicMaterial, NormalBlending, Points, PointsMaterial, SphereGeometry, Vector3 } from "three";
import type { Vec3 } from "../../core/scene";
import type { SensorSpec, SensorState } from "./types";

const HIT = "#2f9e6e", LOST = "#8a939c", WAVES = 4;
/** Lo que tarda cada onda en recorrer el haz, ida o vuelta. La de verdad tarda milisegundos: se dibuja ralentizada. */
const PERIOD = 900;

/** Marco del sensor: +Z hacia donde mira. Es la misma cuenta que `toward` en `senses.py`. */
export function gaze(spec: SensorSpec): Matrix4 {
  const z = new Vector3(...spec.eye.way).normalize(), x = new Vector3(...(Math.abs(z.y) < 0.9 ? [0, 1, 0] : [1, 0, 0]) as Vec3).cross(z).normalize();
  return new Matrix4().makeBasis(x, z.clone().cross(x), z).setPosition(...spec.eye.at);
}

/** Los puntos de una vuelta, en el marco del sensor. El ángulo crece a la derecha; un 0 es que ahí no vio nada. */
export function cloud(scan: number[]): Float32Array {
  const out: number[] = [];
  scan.forEach((mm, i) => { if (mm > 0) { const a = (i / scan.length) * Math.PI * 2; out.push(0, -Math.sin(a) * mm, Math.cos(a) * mm); } });
  return new Float32Array(out);
}

export interface Sight { group: Group; update: (s: SensorState | null, frame: Matrix4 | null) => boolean; tick: (now: number) => boolean; dispose: () => void }

export function sight(spec: SensorSpec): Sight | null {
  const group = new Group(), own = new Group(), trash: { dispose: () => void }[] = [];
  own.applyMatrix4(gaze(spec));
  group.matrixAutoUpdate = false;
  group.visible = false;
  group.add(own);
  const keep = <T extends { dispose: () => void }>(x: T): T => (trash.push(x), x);
  let last = "";
  const base = (draw: (s: SensorState) => void, tick: Sight["tick"] = () => false): Sight => ({
    group, tick,
    update: (s, frame) => {
      const show = Boolean(s?.powered && frame), key = show ? JSON.stringify([s, frame!.elements.map((v) => Math.round(v * 100))]) : "";
      if (key === last) return false;
      last = key;
      group.visible = show;
      if (show) { group.matrix.copy(frame!); group.matrixWorldNeedsUpdate = true; draw(s!); }
      return true;
    },
    dispose: () => trash.forEach((x) => x.dispose()),
  });
  if (spec.device === "ultrasonic") {
    const half = Math.tan(((spec.half_deg ?? 15) * Math.PI) / 180);
    const skin = keep(new MeshBasicMaterial({ transparent: true, opacity: 0.1, side: DoubleSide, depthWrite: false }));
    const cone = new Mesh(keep(new ConeGeometry(half, 1, 40, 1, true).rotateX(-Math.PI / 2).translate(0, 0, 0.5)), skin);
    const ring = keep(new BufferGeometry().setFromPoints(Array.from({ length: 48 }, (_, i) => new Vector3(Math.cos((i / 24) * Math.PI) * half, Math.sin((i / 24) * Math.PI) * half, 1))));
    const waves = Array.from({ length: WAVES }, () => new LineLoop(ring, keep(new LineBasicMaterial({ transparent: true, depthWrite: false }))));
    own.add(cone, ...waves);
    let reach = 1, back = false;
    return base((s) => {
      back = s.distance_mm != null;
      reach = Math.max(s.distance_mm ?? 600, 20);
      cone.scale.setScalar(reach);
      for (const m of [skin, ...waves.map((w) => w.material)]) m.color.set(back ? HIT : LOST);
    }, (now) => {
      if (!group.visible) return false;
      waves.forEach((w, i) => {
        // Salen, y solo vuelven si la física oyó un eco.
        const at = (now / PERIOD + (i * 2) / WAVES) % 2, home = at > 1;
        w.visible = !home || back;
        w.scale.setScalar(reach * Math.max(home ? 2 - at : at, 0.02));
        w.material.opacity = home ? 0.4 : 0.8;
      });
      return true;
    });
  }
  if (spec.device === "lidar") {
    const dots = keep(new BufferGeometry()), skin = keep(new PointsMaterial({ color: "#d8433b", size: 3, sizeAttenuation: false, depthWrite: false, blending: NormalBlending }));
    const points = new Points(dots, skin);
    points.frustumCulled = false;
    own.add(points);
    return base((s) => { dots.setAttribute("position", new BufferAttribute(cloud(s.scan ?? []), 3)); });
  }
  if (["distance_analog", "distance_switch", "reflect"].includes(spec.device)) {
    const path = keep(new BufferGeometry().setAttribute("position", new BufferAttribute(new Float32Array(6), 3)));
    const ray = new Line(path, keep(new LineBasicMaterial({ color: "#d8433b", transparent: true, opacity: 0.7, blending: AdditiveBlending })));
    const dot = new Mesh(keep(new SphereGeometry(1.4, 12, 8)), keep(new MeshBasicMaterial({ color: "#d8433b" })));
    ray.frustumCulled = false;
    group.add(ray, dot);
    own.removeFromParent();
    return base((s) => {
      ray.visible = dot.visible = Boolean(s.hit);
      if (!s.hit) return;
      dot.position.set(...s.hit).applyMatrix4(group.matrix.clone().invert()); // El punto llega en el mundo
      path.attributes.position!.setXYZ(0, ...spec.eye.at);
      path.attributes.position!.setXYZ(1, ...dot.position.toArray());
      path.attributes.position!.needsUpdate = true;
    });
  }
  return null;
}
