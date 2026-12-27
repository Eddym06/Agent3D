/** Página del móvil: girar el modelo en pantalla y verlo sobre la mesa con la cámara. Solo mira; no cambia el proyecto. */
import { ACESFilmicToneMapping, CircleGeometry, DirectionalLight, Matrix4, Mesh, MeshBasicMaterial, PCFShadowMap, PerspectiveCamera, PlaneGeometry, PMREMGenerator, RingGeometry, Scene, ShadowMaterial, Vector3, WebGLRenderer } from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { addMessages, num, setLocale, t } from "../core/i18n";
import { facing, firstScale, pinch, type Spot } from "./hold";
import { Model } from "./model";
import "./movil.css";
import { words } from "./words";

addMessages(words);
setLocale(navigator.language.startsWith("en") ? "en" : "es");

const ui = document.getElementById("ui")!, canvas = document.getElementById("view") as HTMLCanvasElement;
const renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.toneMapping = ACESFilmicToneMapping;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = PCFShadowMap;
const scene = new Scene(), camera = new PerspectiveCamera(40, 1, 0.005, 60), orbit = new OrbitControls(camera, canvas);
scene.environment = new PMREMGenerator(renderer).fromScene(new RoomEnvironment(), 0.04).texture;
scene.environmentIntensity = 0.5;
const sun = new DirectionalLight("#fff", 1.3), floor = new Mesh(new PlaneGeometry(1, 1).rotateX(-Math.PI / 2), new ShadowMaterial({ opacity: 0.35 }));
sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); sun.shadow.normalBias = 0.002; floor.receiveShadow = true;
const ring = new Mesh(new RingGeometry(0.045, 0.055, 48).rotateX(-Math.PI / 2), new MeshBasicMaterial({ color: "#7fb0ff" }));
ring.add(new Mesh(new CircleGeometry(0.008, 24).rotateX(-Math.PI / 2), ring.material));
ring.visible = false;
const model = new Model((what) => {
  if (what === "model") arrived();
  state = what === "lost" || what === "gone" ? what : "ok";
  paint();
});
model.root.add(floor, sun, sun.target);
scene.add(model.root, ring);

let state: "wait" | "ok" | "lost" | "gone" = "wait", kind: "ios" | "ar" | "secure" | "none" | "desk" = "desk", failed = false;
let session: XRSession | null = null, spot: Spot | null = null, last = 0, first = true;

/** La luz, la sombra y la cámara se ajustan al tamaño de lo que llegó. */
function arrived() {
  const r = Math.max(model.size.length() / 2, 0.005), h = model.size.y;
  sun.position.set(r * 1.2, h + r * 2.5, r * 1.6); sun.target.position.set(0, h / 2, 0);
  Object.assign(sun.shadow.camera, { left: -r * 1.6, right: r * 1.6, top: r * 1.6, bottom: -r * 1.6, near: r * 0.2, far: r * 7 });
  sun.shadow.camera.updateProjectionMatrix();
  floor.scale.setScalar(r * 8);
  if (!first || session) return;
  first = false;
  orbit.target.set(0, h / 2, 0); orbit.enableDamping = true;
  camera.position.set(0.8, 0.6, 1).normalize().multiplyScalar(r * 4.2).add(orbit.target);
  camera.near = r / 100; camera.far = r * 40; camera.updateProjectionMatrix();
}

function el<K extends keyof HTMLElementTagNameMap>(tag: K, cls: string, text = "", act?: () => void) {
  const e = document.createElement(tag);
  e.className = cls; e.textContent = text;
  if (act) e.addEventListener("click", act);
  return e;
}

let drawn = "";
/** Rehace los botones solo si cambia algo: durante la física en vivo esto se llama veinte veces por segundo. */
function paint() {
  const now = JSON.stringify([state, kind, failed, !!session, !!spot, spot?.scale, ring.visible, model.key, model.live, model.name]);
  if (now === drawn) return;
  drawn = now;
  const top = el("header", "top"), foot = el("footer", "foot");
  if (session) {
    top.append(el("p", "hint", spot ? t("m.help") : t("m.scan")), el("button", "quiet", t("m.exit"), () => void session?.end()));
    if (!spot) { const b = el("button", "main", t("m.put"), place); b.disabled = !ring.visible; foot.append(b); }
    else {
      const real = el("button", "quiet", spot.scale === 1 ? t("m.real") : t("m.scale", { n: num(spot.scale * 100, 0) }), () => { spot!.scale = 1; seat(); paint(); });
      real.setAttribute("aria-pressed", String(spot.scale === 1));
      foot.append(el("button", "quiet", t("m.again"), () => { spot = null; model.root.visible = false; paint(); }), real);
    }
  } else {
    const box = el("div", "title");
    box.append(el("h1", "", model.name || "Agent3D"));
    if (model.key) box.append(el("p", "", t("m.size", { x: num(model.size.x * 1000, 0), y: num(model.size.z * 1000, 0), z: num(model.size.y * 1000, 0) })));
    top.append(box);
    if (state === "gone") foot.append(el("p", "note", t("m.gone")));
    else if (!model.key) foot.append(el("p", "note", state === "lost" ? t("m.lost") : t("m.loading")));
    else if (kind === "ios") {
      const a = el("a", "main"), img = el("img", "");
      a.rel = "ar";
      a.href = `model.usdz?v=${model.key}${model.size.length() > 3 ? "" : "#allowsContentScaling=0"}`;
      img.alt = t("m.see"); img.src = label(t("m.see"));
      a.append(img); // Safari solo abre la cámara si dentro del enlace hay una imagen, y nada más
      foot.append(a);
    } else if (kind === "ar") foot.append(el("button", "main", t("m.see"), () => void enter()));
    else if (kind === "secure") {
      const a = el("a", "main", t("m.secure"));
      a.href = location.href.replace(/^http:/, "https:");
      foot.append(el("p", "note", t("m.secureWhy")), a);
    } else if (kind === "none") {
      const a = el("a", "quiet", t("m.google"));
      a.href = `intent://arvr.google.com/scene-viewer/1.1?mode=ar_preferred&file=${encodeURIComponent(new URL("model.glb", location.href.replace(/^https:/, "http:")).href)}#Intent;scheme=https;package=com.google.android.googlequicksearchbox;action=android.intent.action.VIEW;end;`;
      foot.append(el("p", "note", t("m.noAr")), a);
    } else foot.append(el("p", "note", t("m.desk")));
    if (failed) foot.prepend(el("p", "note", t("m.failed")));
  }
  if (model.live) top.append(el("span", "live", t("m.live")));
  if (state === "lost" && model.key) foot.prepend(el("p", "note", t("m.lost")));
  ui.replaceChildren(top, foot);
}

/** El texto del botón como imagen, para el enlace del iPhone. */
function label(text: string) {
  const c = document.createElement("canvas"), g = c.getContext("2d")!, font = "600 48px system-ui, sans-serif";
  g.font = font; c.width = Math.ceil(g.measureText(text).width); c.height = 66;
  g.font = font; g.fillStyle = "#0c1117"; g.textBaseline = "middle"; g.fillText(text, 0, 34);
  return c.toDataURL();
}

function seat() {
  if (!spot) return;
  model.root.position.set(spot.x, spot.y, spot.z);
  model.root.rotation.set(0, spot.yaw, 0);
  model.root.scale.setScalar(spot.scale);
  model.root.visible = true;
}

function place() {
  if (!ring.visible || spot) return;
  const at = ring.position, eye = new Vector3().setFromMatrixPosition(renderer.xr.getCamera().matrixWorld);
  spot = { x: at.x, y: at.y, z: at.z, yaw: facing(at, eye), scale: firstScale(Math.max(...model.size.toArray())) };
  ring.visible = false;
  seat(); paint();
}

async function enter() {
  const xr = (navigator as { xr?: XRSystem }).xr;
  if (!xr || session) return;
  failed = false;
  let open: XRSession;
  try {
    open = await xr.requestSession("immersive-ar", { requiredFeatures: ["hit-test"], optionalFeatures: ["dom-overlay"], domOverlay: { root: ui } } as XRSessionInit);
  } catch { failed = true; paint(); return; }
  session = open; spot = null; model.root.visible = false;
  document.body.dataset.ar = "on";
  let looking: XRHitTestSource | undefined, touching: XRTransientInputHitTestSource | undefined, grip: { x: number; z: number } | null = null, two: { spot: Spot; was: [Touch, Touch] } | null = null;
  const pair = (e: TouchEvent) => [e.touches[0]!, e.touches[1]!] as [Touch, Touch], xy = (p: [Touch, Touch]) => p.map((q) => ({ x: q.clientX, y: q.clientY })) as [{ x: number; y: number }, { x: number; y: number }];
  const down = (e: TouchEvent) => { grip = null; two = spot && e.touches.length === 2 ? { spot: { ...spot }, was: pair(e) } : null; };
  const move = (e: TouchEvent) => { if (!two || !spot || e.touches.length !== 2) return; const n = pinch(two.spot, xy(two.was), xy(pair(e))); spot = { ...spot, scale: n.scale, yaw: n.yaw }; seat(); paint(); };
  const up = (e: TouchEvent) => { grip = null; if (e.touches.length < 2) two = null; };
  // Tocar un botón no es tocar la mesa
  const button = (e: Event) => { if ((e.target as Element).closest("button")) e.preventDefault(); };
  ui.addEventListener("touchstart", down); ui.addEventListener("touchmove", move); ui.addEventListener("touchend", up); ui.addEventListener("touchcancel", up); ui.addEventListener("beforexrselect", button);
  open.addEventListener("select", place);
  open.addEventListener("end", () => {
    looking?.cancel(); touching?.cancel();
    ui.removeEventListener("touchstart", down); ui.removeEventListener("touchmove", move); ui.removeEventListener("touchend", up); ui.removeEventListener("touchcancel", up); ui.removeEventListener("beforexrselect", button);
    session = null; spot = null; ring.visible = false; delete document.body.dataset.ar;
    renderer.xr.enabled = false; orbit.enabled = true;
    model.root.position.set(0, 0, 0); model.root.rotation.set(0, 0, 0); model.root.scale.setScalar(1); model.root.visible = true;
    fit(); paint();
  }, { once: true });
  try {
    renderer.xr.enabled = true; orbit.enabled = false;
    renderer.xr.setReferenceSpaceType("local");
    await renderer.xr.setSession(open);
    looking = await open.requestHitTestSource!({ space: await open.requestReferenceSpace("viewer") });
    touching = await open.requestHitTestSourceForTransientInput?.({ profile: "generic-touchscreen" });
  } catch (e) { console.warn(e); failed = true; void open.end(); return; }
  paint();
  each = (frame) => {
    const space = renderer.xr.getReferenceSpace();
    if (!frame || !space) return;
    if (!spot) {
      const pose = looking && frame.getHitTestResults(looking)[0]?.getPose(space), m = pose && new Matrix4().fromArray(pose.transform.matrix);
      // Solo superficies planas: en una pared la pieza no se apoya
      ring.visible = !!m && m.elements[5]! > 0.9;
      if (ring.visible) ring.position.setFromMatrixPosition(m!);
      paint();
    } else if (!two && touching) {
      const hit = frame.getHitTestResultsForTransientInput(touching)[0]?.results.map((r) => r.getPose(space)).find((p) => p && new Matrix4().fromArray(p.transform.matrix).elements[5]! > 0.9)?.transform.position;
      if (!hit) return;
      grip ??= { x: spot.x - hit.x, z: spot.z - hit.z }; // Se arrastra desde donde se tocó, sin saltar al dedo
      spot.x = hit.x + grip.x; spot.z = hit.z + grip.z; spot.y = hit.y;
      seat();
    }
  };
}
let each: ((frame?: XRFrame) => void) | null = null;

function fit() {
  if (renderer.xr.isPresenting) return;
  renderer.setSize(innerWidth, innerHeight);
  camera.aspect = innerWidth / innerHeight; camera.fov = camera.aspect < 1 ? 52 : 40; camera.updateProjectionMatrix();
}
addEventListener("resize", fit);
renderer.setAnimationLoop((time: number, frame?: XRFrame) => {
  const dt = Math.min((time - (last || time)) / 1000, 0.1);
  last = time;
  model.step(dt);
  if (session) each?.(frame); else orbit.update();
  renderer.render(scene, camera);
});

async function which(): Promise<typeof kind> {
  if (document.createElement("a").relList.supports?.("ar")) return "ios";
  const xr = (navigator as { xr?: XRSystem }).xr;
  if (await xr?.isSessionSupported("immersive-ar").catch(() => false)) return "ar";
  if (!/Android/i.test(navigator.userAgent)) return "desk";
  return isSecureContext ? "none" : "secure";
}
fit(); paint();
void which().then((k) => { kind = k; paint(); });
void model.follow();
