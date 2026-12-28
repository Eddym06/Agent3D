/** Desde dónde se ve el punto donde trabaja la herramienta, sin nada delante. */
import { type Object3D, Raycaster, Vector3 } from "three";

const Z = new Vector3(0, 0, 1);

/** Direcciones de mirada, de la que menos mueve la vista a la que más. Las que miran por detrás de la pieza se quedan fuera. */
export function candidates(now: Vector3, axis: Vector3): Vector3[] {
  const flat = Math.atan2(now.y, now.x), out = [now.clone()];
  for (const tall of [0.42, 0.75, 1.1, -0.35]) for (let k = 0; k < 12; k++) {
    const a = flat + (k * Math.PI) / 6;
    out.push(new Vector3(Math.cos(a) * Math.cos(tall), Math.sin(a) * Math.cos(tall), Math.sin(tall)));
  }
  // De canto o por delante de la cabeza; nunca desde el otro lado del tornillo.
  const cost = (d: Vector3) => d.angleTo(now) + 1.4 * Math.max(0, 0.15 - d.dot(axis)) + (d.dot(axis) > 0.93 ? 0.5 : 0);
  return out.filter((d) => d.dot(axis) > -0.25).sort((a, b) => cost(a) - cost(b));
}

/** La primera dirección sin nada entre el punto y la cámara; si todas están tapadas, la que llega más lejos. */
export function clearView(now: Vector3, point: Vector3, axis: Vector3, solids: Object3D[], far: number): Vector3 {
  const ray = new Raycaster(), from = point.clone().addScaledVector(axis, 1.5);
  let best = now, most = -1;
  for (const d of candidates(now, axis)) {
    // Tres rayos juntos: por una rendija no se ve nada.
    const side = d.clone().cross(Z).normalize(), free = Math.min(...[0, 3, -3].map((s) => {
      ray.set(from.clone().addScaledVector(side, s), d);
      ray.near = s ? 4 : 0.5; ray.far = far;
      return ray.intersectObjects(solids, true)[0]?.distance ?? far;
    }));
    if (free >= far) return d;
    if (free > most) { most = free; best = d; }
  }
  return best;
}
