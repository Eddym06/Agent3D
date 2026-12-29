/** Página del móvil: girar el modelo, verlo sobre la mesa con la cámara, separarlo, armarlo paso a paso y seguir lo que hace la IA. Solo mira; no cambia el proyecto. */
import { ACESFilmicToneMapping, CircleGeometry, DirectionalLight, Matrix4, Mesh, MeshBasicMaterial, type MeshStandardMaterial, PCFShadowMap, PerspectiveCamera, PlaneGeometry, PMREMGenerator, Raycaster, RingGeometry, Scene, ShadowMaterial, Vector2, Vector3, WebGLRenderer } from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { addMessages, num, setLocale, t } from "../core/i18n";
import { apart, during, seconds } from "./build";
import { facing, firstScale, pinch, type Spot } from "./hold";
import { deviceOf } from "./device";
import { Model } from "./model";
import { moved } from "./move";
import { buildSheet, el, pieceSheet, processSheet } from "./sheets";
import "./movil.css";
import { words } from "./words";
import { mark, swap } from "../ui/brand/mark";

addMessages(words);
setLocale(navigator.language.startsWith("en") ? "en" : "es");

/** El logo, mientras no hay modelo: se mueve si está llegando. */
const logo = document.createElement("div");
logo.className = "logo";
const drawing = (pose?: Parameters<typeof mark>[0]) => { logo.innerHTML = `<svg viewBox="-2.2 -3.4 4.4 5.5" aria-hidden="true">${mark(pose)}</svg>`; };
drawing();
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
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
  if (what === "model") { lit = null; chosen = null; turned.clear(); arrived(); hint(); }
  if (what === "dressed") { if (chosen) choose(chosen); return; }
  if (model.live) turned.clear();
  if (build.step >= (model.plan?.steps.length ?? 0)) build.step = -1;
  state = what === "lost" || what === "gone" ? what : "ok";
  paint();
});
model.root.add(floor, sun, sun.target);
scene.add(model.root, ring);

type Tab = "demo" | "build" | "process";
let state: "wait" | "ok" | "lost" | "gone" = "wait", kind: "ios" | "ar" | "secure" | "none" | "desk" = "desk", failed = false;
let tab: Tab = "demo", chosen: string | null = null, lit: { mesh: Mesh; was: MeshStandardMaterial; now: MeshStandardMaterial }[] | null = null;
/** Armar: `step` = -1 si no se está en ningún paso. `goal` y `open`: cuánto se quiere separar y cuánto lo está ya. */
const build = { step: -1, phase: 1, playing: false, rest: 0, goal: 0, open: 0 };
/** Juntas que la persona ha movido aquí, con su valor. */
const turned = new Map<string, number>();
const move = { at: (j: string) => turned.get(j), to: (j: string, v: number) => { turned.set(j, v); Object.assign(build, { step: -1, playing: false, goal: 0, open: 0 }); } };
/** El mensaje junto al botón AR, un momento; y si ya lo pulsó en un móvil que aún no puede. */
let hinting = false, asked = false;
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
  // Que quepa también a lo ancho, que en el móvil es el lado corto
  const half = Math.atan(Math.tan((camera.fov * Math.PI) / 360) * Math.min(camera.aspect, 1));
  camera.position.set(0.8, 0.6, 1).normalize().multiplyScalar((r * 1.08) / Math.sin(half)).add(orbit.target);
  camera.near = r / 100; camera.far = r * 40; camera.updateProjectionMatrix();
}

function hint() {
  hinting = true;
  setTimeout(() => { hinting = false; paint(); }, 6500);
}

function go(step: number, playing = false) {
  turned.clear();
  Object.assign(build, { step: Math.min(Math.max(step, 0), model.plan!.steps.length - 1), phase: 0, rest: 0, playing, goal: 0, open: 0 });
  paint();
}
function spread(goal: number) {
  const was = build.step;
  if (goal) turned.clear();
  Object.assign(build, { step: -1, playing: false, goal });
  if (was >= 0) paint();
}

/** Separa o arma según toque. Devuelve lo que se enseña, o nada si las piezas están donde en el ordenador. */
function assemble(dt: number) {
  const plan = model.plan;
  if (!plan) return null;
  if (build.step >= 0) {
    build.phase = Math.min(build.phase + dt / seconds(plan.steps[build.step]!), 1);
    if (build.playing && build.phase === 1 && (build.rest += dt) > 0.6) { if (build.step + 1 < plan.steps.length) go(build.step + 1, true); else { build.playing = false; paint(); } }
    return during(plan, build.step, build.phase);
  }
  build.open += (build.goal - build.open) * (1 - Math.exp(-dt * 7));
  if (Math.abs(build.goal - build.open) < 0.002) build.open = build.goal;
  return build.open > 0 ? apart(plan, build.open) : turned.size ? moved(plan.joints, plan.parts, model.now, turned) : null;
}

function choose(id: string | null) {
  for (const l of lit ?? []) { if (l.mesh.material === l.now) l.mesh.material = l.was; l.now.dispose(); }
  const found: NonNullable<typeof lit> = [];
  chosen = id;
  model.object(id ?? "")?.traverse((o) => {
    if (!(o instanceof Mesh) || !(o.material as MeshStandardMaterial).isMeshStandardMaterial) return;
    const was = o.material as MeshStandardMaterial, now = was.clone();
    now.emissive.set("#2f6fd0"); now.emissiveIntensity = 0.55;
    o.material = now; found.push({ mesh: o, was, now });
  });
  lit = found;
  paint();
}
const under = (ray: Raycaster) => ray.intersectObject(model.root, true).map((h) => model.partOf(h.object)).find((id) => id && !model.show?.hidden.has(id)) ?? null;
let pressed = { x: 0, y: 0 };
canvas.addEventListener("pointerdown", (e) => { pressed = { x: e.clientX, y: e.clientY }; });
canvas.addEventListener("pointerup", (e) => {
  if (session || Math.hypot(e.clientX - pressed.x, e.clientY - pressed.y) > 8) return;
  const ray = new Raycaster();
  ray.setFromCamera(new Vector2((e.clientX / innerWidth) * 2 - 1, 1 - (e.clientY / innerHeight) * 2), camera);
  const hit = under(ray);
  if (hit) tab = "demo";
  choose(hit);
});

let drawn = "";
/** Rehace los botones solo si cambia algo: durante la física en vivo esto se llama veinte veces por segundo. */
function paint() {
  const now = JSON.stringify([hinting, asked, state, kind, failed, !!session, !!spot, spot?.scale, ring.visible, model.key, model.live, model.name, tab, chosen, build.step, build.playing, build.goal > 0, !!model.plan, tab === "process" && !session ? [model.process.log, model.process.running, Math.floor(model.process.live_s ?? -1), Math.floor(model.process.now / 20)] : 0]);
  if (now === drawn) return;
  drawn = now;
  const top = el("header", "top"), foot = el("footer", "foot");
  if (session) {
    top.append(el("p", "hint", spot ? t("m.help") : t("m.scan")), el("button", "quiet", t("m.exit"), () => void session?.end()));
    if (spot && chosen) foot.append(pieceSheet(model, chosen, move));
    if (!spot) { const b = el("button", "main", t("m.put"), place); b.disabled = !ring.visible; foot.append(b); }
    else {
      const real = el("button", "quiet", spot.scale === 1 ? t("m.real") : t("m.scale", { n: num(spot.scale * 100, 0) }), () => { spot!.scale = 1; seat(); paint(); });
      real.setAttribute("aria-pressed", String(spot.scale === 1));
      const plan = model.plan, step = plan?.steps[build.step];
      if (step) foot.append(el("p", "note", `${t("m.step", { n: String(build.step + 1), of: plan!.steps.length })}: ${step.title}`));
      if (plan && Object.keys(plan.parts).length > 1) {
        const open = el("button", "quiet", t("m.apart"), () => { spread(build.goal ? 0 : 1); paint(); });
        open.setAttribute("aria-pressed", String(build.goal > 0));
        foot.append(open);
        if (plan.steps.length) foot.append(el("button", "quiet", t(step ? "m.next" : "m.start"), () => go(build.step + 1 < plan.steps.length ? build.step + 1 : 0)));
      }
      foot.append(el("button", "quiet", t("m.again"), () => { spot = null; model.root.visible = false; paint(); }), real);
    }
  } else {
    if (model.key && state !== "gone" && tab === "demo") top.append(surface());
    const box = el("div", "title");
    box.append(el("h1", "", model.name || "Agent3D"));
    if (model.key) box.append(el("p", "", t("m.size", { x: num(model.size.x * 1000, 0), y: num(model.size.z * 1000, 0), z: num(model.size.y * 1000, 0) })));
    if (!model.key || state === "gone") top.append(logo);
    top.append(box);
    if (model.key && state !== "gone") {
      if (tab === "demo") foot.append(pieceSheet(model, chosen, move));
      else if (tab === "build") foot.append(buildSheet(model, build, { go, spread, play: () => { if (build.playing) { build.playing = false; paint(); } else go(build.step + 1 < model.plan!.steps.length && build.step >= 0 ? build.step : 0, true); } }));
      else foot.append(processSheet(model.process));
    }
    if (state === "gone") foot.append(el("p", "note", t("m.gone")));
    else if (!model.key) foot.append(el("p", "note", state === "lost" ? t("m.lost") : t("m.loading")));
    else if (asked && tab === "demo" && kind === "secure") {
      const a = el("a", "main", t("m.secure"));
      a.href = location.href.replace(/^http:/, "https:");
      foot.append(el("p", "note", t("m.secureWhy")), a);
    } else if (asked && tab === "demo" && kind === "none") {
      const a = el("a", "quiet", t("m.google"));
      a.href = `intent://arvr.google.com/scene-viewer/1.1?mode=ar_preferred&file=${encodeURIComponent(new URL("whole.glb", location.href.replace(/^https:/, "http:")).href)}#Intent;scheme=https;package=com.google.android.googlequicksearchbox;action=android.intent.action.VIEW;end;`;
      foot.append(el("p", "note", t("m.noAr")), a);
    } else if (asked && tab === "demo" && kind === "desk") foot.append(el("p", "note", t("m.desk")));
    if (failed) foot.prepend(el("p", "note", t("m.failed")));
    if (model.key && state !== "gone") {
      const nav = el("nav", "tabs");
      for (const id of ["demo", "build", "process"] as const) {
        const b = el("button", "tab", t(`m.tab.${id}`), () => { tab = id; if (id !== "build") spread(0); paint(); });
        b.setAttribute("aria-current", String(tab === id));
        if (id === "process" && model.process.running.length) b.dataset.busy = "";
        nav.append(b);
      }
      foot.append(nav);
    }
  }
  if (model.live) top.append(el("span", "live", t("m.live")));
  if (state === "lost" && model.key) foot.prepend(el("p", "note", t("m.lost")));
  const kept = ui.querySelector(".log")?.scrollTop ?? 0;
  ui.replaceChildren(top, foot);
  const log = ui.querySelector(".log");
  if (log) log.scrollTop = kept;
  fit();
}

/** El botón AR, arriba en el centro: abre la cámara. Cada móvil la abre a su manera. */
function surface() {
  const box = el("div", "ar"), says = el("span", "", t("m.surface"));
  if (hinting) box.dataset.hint = "";
  if (kind === "ios") {
    const a = el("a", "ar-go"), img = el("img", "");
    a.rel = "ar";
    a.href = `model.usdz?v=${model.key}${model.size.length() > 3 ? "" : "#allowsContentScaling=0"}`;
    img.alt = t("m.surface"); img.src = label("AR");
    a.append(img); // Safari solo abre la cámara si dentro del enlace hay una imagen, y nada más
    box.append(a, says);
  } else {
    const b = el("button", "ar-go", "AR", () => { if (kind === "ar") void enter(); else { asked = !asked; paint(); } });
    b.setAttribute("aria-label", `AR. ${t("m.surface")}`);
    box.append(b, says);
  }
  return box;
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
  // Tocar una hoja, un botón o una barra no mueve la pieza
  let onPanel = false, start: Spot | null = null;
  const down = (e: TouchEvent) => { grip = null; onPanel = !!(e.target as Element).closest("button, a, .sheet"); start = spot && { ...spot }; two = spot && e.touches.length === 2 ? { spot: { ...spot }, was: pair(e) } : null; };
  const move = (e: TouchEvent) => { if (!two || !spot || e.touches.length !== 2) return; const n = pinch(two.spot, xy(two.was), xy(pair(e))); spot = { ...spot, scale: n.scale, yaw: n.yaw }; seat(); paint(); };
  const up = (e: TouchEvent) => { grip = null; if (e.touches.length < 2) two = null; };
  // Tocar un botón no es tocar la mesa
  const button = (e: Event) => { if ((e.target as Element).closest("button, .sheet")) e.preventDefault(); };
  /** Un toque sin arrastrar elige la pieza que hay debajo. */
  const tap = (e: XRInputSourceEvent) => {
    if (!spot) { place(); return; }
    if (!start || Math.hypot(spot.x - start.x, spot.z - start.z) > 0.015 || spot.scale !== start.scale) return;
    const space = renderer.xr.getReferenceSpace(), pose = space && e.frame.getPose(e.inputSource.targetRaySpace, space);
    if (!pose) return;
    const m = new Matrix4().fromArray(pose.transform.matrix), ray = new Raycaster(new Vector3().setFromMatrixPosition(m), new Vector3(0, 0, -1).transformDirection(m));
    choose(under(ray));
  };
  ui.addEventListener("touchstart", down); ui.addEventListener("touchmove", move); ui.addEventListener("touchend", up); ui.addEventListener("touchcancel", up); ui.addEventListener("beforexrselect", button);
  open.addEventListener("select", tap);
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
    } else if (!two && !onPanel && touching) {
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
  const now = renderer.getSize(new Vector2());
  if (now.x !== innerWidth || now.y !== innerHeight) renderer.setSize(innerWidth, innerHeight);
  camera.aspect = innerWidth / innerHeight; camera.fov = camera.aspect < 1 ? 52 : 40;
  // Los botones tapan la parte de abajo: el modelo se centra en lo que queda libre
  camera.setViewOffset(innerWidth, innerHeight, 0, ((ui.querySelector(".foot")?.clientHeight ?? 0) - (ui.querySelector(".top")?.clientHeight ?? 0)) / 2, innerWidth, innerHeight);
}
addEventListener("resize", fit);
renderer.setAnimationLoop((time: number, frame?: XRFrame) => {
  if (state !== "lost" && state !== "gone" && logo.isConnected && !still) drawing(swap((time % 2800) / 2800));
  const dt = Math.min((time - (last || time)) / 1000, 0.1);
  last = time;
  model.show = assemble(dt);
  model.step(dt);
  if (session) each?.(frame); else orbit.update();
  renderer.render(scene, camera);
});

async function which(): Promise<typeof kind> {
  const device = deviceOf({ quickLook: !!document.createElement("a").relList.supports?.("ar"), agent: navigator.userAgent, platform: navigator.platform, touches: navigator.maxTouchPoints, coarse: matchMedia("(any-pointer: coarse)").matches });
  if (device === "ios") return "ios";
  const xr = (navigator as { xr?: XRSystem }).xr;
  if (await xr?.isSessionSupported("immersive-ar").catch(() => false)) return "ar";
  if (device === "desk") return "desk";
  return isSecureContext ? "none" : "secure";
}
fit(); paint();
void which().then((k) => { kind = k; paint(); });
void model.follow();
