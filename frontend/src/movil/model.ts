/** El montaje que manda el ordenador: se baja una vez y después solo llega dónde está cada pieza. */
import { Box3, Group, Mesh, type Object3D, Quaternion, Vector3 } from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

interface Now { model: string; name: string; live: boolean; poses: Record<string, [number, number, number, number, number, number, number]> }
const loader = new GLTFLoader();

export class Model {
  /** Su origen es el centro de la base: así se posa donde se pone. */
  readonly root = new Group();
  readonly size = new Vector3();
  name = ""; live = false; key = "";
  private inner: Object3D | null = null;
  private parts = new Map<string, Object3D>();
  private goals = new Map<Object3D, { p: Vector3; q: Quaternion }>();

  constructor(private changed: (what: "model" | "state" | "lost" | "gone") => void) {}

  /** Pregunta para siempre: a menudo si algo se mueve y despacio si no. */
  async follow() {
    for (;;) {
      let wait = 700;
      try {
        const got = await fetch("now", { cache: "no-store" });
        if (got.status === 404) return this.changed("gone");
        if (!got.ok) throw new Error(String(got.status));
        const now = (await got.json()) as Now;
        if (now.model !== this.key) await this.load(now);
        this.name = now.name; this.live = now.live;
        for (const [id, v] of Object.entries(now.poses)) {
          const o = this.parts.get(id);
          if (o) this.goals.set(o, { p: new Vector3(v[0], v[1], v[2]), q: new Quaternion(v[3], v[4], v[5], v[6]) });
        }
        this.changed("state");
        wait = now.live ? 50 : 700;
      } catch { this.changed("lost"); wait = 2000; }
      await new Promise((r) => setTimeout(r, wait));
    }
  }

  private async load(now: Now) {
    const scene = (await loader.loadAsync(`model.glb?v=${now.model}`)).scene;
    const parts = new Map<string, Object3D>();
    scene.traverse((o) => {
      if (now.poses[o.name]) parts.set(o.name, o);
      if (o instanceof Mesh) { o.castShadow = true; o.receiveShadow = true; }
    });
    if (this.inner) { this.inner.removeFromParent(); this.inner.traverse((o) => { if (o instanceof Mesh) o.geometry.dispose(); }); }
    this.inner = scene; this.parts = parts; this.goals.clear(); this.key = now.model;
    for (const [id, o] of parts) { const v = now.poses[id]!; o.position.set(v[0], v[1], v[2]); o.quaternion.set(v[3], v[4], v[5], v[6]); }
    const box = new Box3().setFromObject(scene), mid = box.getCenter(new Vector3());
    box.getSize(this.size);
    scene.position.set(-mid.x, -box.min.y, -mid.z);
    this.root.add(scene);
    this.changed("model");
  }

  /** Lleva cada pieza hacia su sitio sin saltos. */
  step(dt: number) {
    const k = 1 - Math.exp(-dt * 18);
    for (const [o, g] of this.goals) { o.position.lerp(g.p, k); o.quaternion.slerp(g.q, k); }
  }
}
