/** La sesión de las gafas. Se mira y se mueve el modelo con las manos; no cambia el proyecto. */
import { BufferGeometry, Group, Line, LineBasicMaterial, Mesh, MeshBasicMaterial, SphereGeometry, Vector3 } from "three";
import { create } from "zustand";
import { getScene } from "../../core/scene";
import { drag, type Seat, seat } from "./place";

export const useVr = create<{ ready: boolean; on: boolean; failed: boolean }>(() => ({ ready: false, on: false, failed: false }));

export async function look() {
  const xr = (navigator as { xr?: XRSystem }).xr;
  useVr.setState({ ready: !!(await xr?.isSessionSupported("immersive-vr").catch(() => false)) });
}

export async function enter() {
  const scene = getScene(), xr = (navigator as { xr?: XRSystem }).xr;
  if (!scene || !xr || useVr.getState().on) return;
  let session: XRSession;
  try { session = await xr.requestSession("immersive-vr", { optionalFeatures: ["local-floor", "hand-tracking"] }); } catch { useVr.setState({ failed: true }); return; }
  const view = scene.camera(), heading = new Vector3(...view.target).sub(new Vector3(...view.position)).setZ(0);
  let place: Seat = seat(scene.worldBox(), heading.lengthSq() > 1e-6 ? heading.normalize() : new Vector3(0, 1, 0));
  const rig = new Group(), put = () => { rig.position.copy(place.position); rig.quaternion.copy(place.quaternion); rig.scale.setScalar(place.scale); };
  put();
  const held = new Map<number, Vector3>(), start = { seat: place, was: new Map<number, Vector3>() }, trash: { dispose(): void }[] = [];
  const hold = () => { start.seat = place; start.was = new Map([...held].map(([i, v]) => [i, v.clone()])); };
  const { renderer } = scene.three, line = new BufferGeometry().setFromPoints([new Vector3(), new Vector3(0, 0, -0.35)]), ink = new LineBasicMaterial({ color: "#7fb0ff" }), ball = new SphereGeometry(0.012, 16, 12), skin = new MeshBasicMaterial({ color: "#7fb0ff" });
  trash.push(line, ink, ball, skin);
  const hands = [0, 1].map((i) => {
    const h = renderer.xr.getController(i), grab = () => { held.set(i, h.position); hold(); }, free = () => { held.delete(i); hold(); };
    h.add(new Line(line, ink), new Mesh(ball, skin));
    h.addEventListener("selectstart", grab); h.addEventListener("selectend", free); h.addEventListener("disconnected", free);
    rig.add(h);
    return () => { h.removeEventListener("selectstart", grab); h.removeEventListener("selectend", free); h.removeEventListener("disconnected", free); h.clear(); };
  });
  const leave = await scene.presentXr(session, rig, () => {
    if (!held.size) return;
    const keys = [...held.keys()].filter((k) => start.was.has(k));
    place = drag(start.seat, keys.map((k) => start.was.get(k)!), keys.map((k) => held.get(k)!));
    put();
  }).catch((e: unknown) => { console.warn(e); return null; });
  const end = () => { hands.forEach((f) => f()); trash.forEach((x) => x.dispose()); leave?.(); useVr.setState({ on: false }); };
  if (!leave) { end(); void session.end().catch(() => {}); useVr.setState({ failed: true }); return; }
  session.addEventListener("end", end, { once: true });
  useVr.setState({ on: true, failed: false });
}
