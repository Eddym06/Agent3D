// node ver-componente.mjs <carpeta/modelo.glb>: lee ficha.json, comprueba nodos, pines, marcas, luces, medidas y choques de lo que se mueve, y escribe vistas.jpg y detalle.jpg.
// Usa el Chrome del sistema; en otro sitio, CHROME=/ruta/al/chrome. En un contenedor sin GPU dibuja por software.
import { createServer } from "node:http";
import { existsSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { spawn } from "node:child_process";
import { dirname, join, normalize, resolve } from "node:path";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";

const root = dirname(fileURLToPath(import.meta.url)), glb = resolve(process.argv[2] ?? ""), out = dirname(glb);
for (const f of [glb, join(out, "ficha.json")]) if (!existsSync(f)) { console.error("No existe " + f); process.exit(1); }
const card = JSON.parse(readFileSync(join(out, "ficha.json"), "utf8"));
const chrome = [process.env.CHROME, "C:/Program Files/Google/Chrome/Application/chrome.exe", "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"].find((p) => p && existsSync(p));
if (!chrome) { console.error("No encuentro Chrome: define CHROME con su ruta"); process.exit(1); }

async function inspect(C) {
  const send = (path, body) => fetch(path, { method: "POST", body }), bad = [], info = {};
  try {
    const T = await import("three"), { GLTFLoader } = await import("three/addons/loaders/GLTFLoader.js"), { RoomEnvironment } = await import("three/addons/environments/RoomEnvironment.js"), { MeshBVH } = await import("bvh");
    T.Object3D.DEFAULT_UP.set(0, 0, 1);
    const g = (await new GLTFLoader().loadAsync("/m.glb")).scene, V = (a) => new T.Vector3(...a), at = (n) => n.getWorldPosition(new T.Vector3());
    g.updateMatrixWorld(true);
    const meshes = [];
    g.traverse((o) => { if (o.isMesh) { meshes.push(o); o.castShadow = !o.material.transparent; o.receiveShadow = true; } });
    const materials = new Map(meshes.map((m) => [m.material.uuid, m.material]));
    info.triangulos = meshes.reduce((n, m) => n + (m.geometry.index?.count ?? m.geometry.attributes.position.count) / 3, 0);
    info.mallas = meshes.length;
    if (info.triangulos > C.maximos.triangulos) bad.push("Más de " + C.maximos.triangulos + " triángulos");
    if (info.mallas > C.maximos.mallas) bad.push("Más de " + C.maximos.mallas + " mallas");
    for (const [name, n] of Object.entries(C.nodos)) {
      const o = g.getObjectByName(name);
      if (!o) bad.push("Falta el nodo " + name);
      else if (at(o).distanceTo(V(n.en)) > 0.02) bad.push(name + " debe estar en " + n.en);
    }
    // Un pin es un nodo vacío «pin_NOMBRE» en su punta, con metal de verdad debajo.
    const box = new T.Box3().setFromObject(g, true), p = new T.Vector3();
    info.caja = [box.min.toArray(), box.max.toArray()].map((q) => q.map((x) => +x.toFixed(2)));
    const near = (spot) => { let d = Infinity; for (const m of meshes) { const a = m.geometry.attributes.position; for (let i = 0; i < a.count; i++) d = Math.min(d, p.fromBufferAttribute(a, i).applyMatrix4(m.matrixWorld).distanceTo(spot)); } return d; };
    for (const [name, x] of Object.entries(C.pines ?? {})) {
      const o = g.getObjectByName(T.PropertyBinding.sanitizeNodeName("pin_" + name)); // Three.js quita los puntos al cargar
      if (!o) { bad.push("Falta el nodo vacío pin_" + name); continue; }
      if (at(o).distanceTo(V(x.en)) > 0.02) bad.push("pin_" + name + " debe estar en " + x.en);
      const d = near(V(x.en));
      if (d > 0.6) bad.push("El metal del pin " + name + " queda a " + d.toFixed(2) + " mm de su punta");
    }
    for (const [name, x] of Object.entries(C.marcas ?? {})) { const o = g.getObjectByName(name); if (!o) bad.push("Falta la marca " + name); else if (at(o).distanceTo(V(x.en)) > 0.02) bad.push(name + " debe estar en " + x.en); }
    for (const name of C.luces ?? []) if (![...materials.values()].some((m) => m.name === name)) bad.push("Ningún material se llama " + name);
    for (const [axis, lo, hi] of C.limites ?? []) { if (lo !== null && box.min[axis] < lo - 0.02) bad.push("Pasa de " + axis + "=" + lo + " (llega a " + box.min[axis].toFixed(2) + ")"); if (hi !== null && box.max[axis] > hi + 0.02) bad.push("Pasa de " + axis + "=" + hi + " (llega a " + box.max[axis].toFixed(2) + ")"); }
    // Lo que se mueve: {nodo, gira|corre: eje, de, a}. Se recorre entero buscando choques con lo demás.
    const under = (o) => { const l = []; o.traverse((m) => m.isMesh && l.push(m)); return l; }, tree = (m) => (m.geometry.boundsTree ??= new MeshBVH(m.geometry));
    const pose = (k) => { for (const m of C.mueve ?? []) { const o = g.getObjectByName(m.nodo), v = m.de + (m.a - m.de) * k, axis = V(m.gira ?? m.corre); if (m.gira) o.quaternion.setFromAxisAngle(axis, (v * Math.PI) / 180); else o.position.copy(V(C.nodos[m.nodo].en)).addScaledVector(axis, v); } g.updateMatrixWorld(true); };
    if (!bad.length) for (const m of C.mueve ?? []) {
      const mine = under(g.getObjectByName(m.nodo)), rest = meshes.filter((x) => !mine.includes(x));
      for (let i = 0, hit = false; i <= 24 && !hit; i++) { pose(i / 24); hit = mine.some((A) => rest.some((B) => tree(A).intersectsGeometry(B.geometry, A.matrixWorld.clone().invert().multiply(B.matrixWorld)))); if (hit) bad.push(m.nodo + " choca al " + Math.round((i / 24) * 100) + " % de su recorrido"); }
    }
    pose(0.35);
    const W = 900, H = 760, r = new T.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true }), s = new T.Scene(), pm = new T.PMREMGenerator(r);
    r.setSize(W, H); r.toneMapping = T.ACESFilmicToneMapping; r.shadowMap.enabled = true; r.shadowMap.type = T.PCFSoftShadowMap;
    s.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture; s.environmentIntensity = 0.55; s.add(g);
    const mid = box.getCenter(new T.Vector3()), R = box.getSize(new T.Vector3()).length() / 2, sun = new T.DirectionalLight(0xffffff, 2.2);
    sun.position.copy(mid).add(new T.Vector3(-0.45, -0.7, 1).multiplyScalar(R * 6)); sun.target.position.copy(mid); sun.castShadow = true; sun.shadow.mapSize.set(4096, 4096);
    Object.assign(sun.shadow.camera, { left: -2.5 * R, right: 2.5 * R, top: 2.5 * R, bottom: -2.5 * R, near: R, far: R * 14 }); sun.shadow.normalBias = R * 0.002; s.add(sun, sun.target);
    const floor = new T.Mesh(new T.PlaneGeometry(R * 60, R * 60), new T.MeshStandardMaterial({ roughness: 1 })); floor.position.z = box.min.z - 0.02; floor.receiveShadow = true; s.add(floor);
    const lit = (on) => { for (const m of materials.values()) if ((C.luces ?? []).includes(m.name)) { m.userData.off ??= m.emissive.clone(); m.emissive.copy(on ? m.color : m.userData.off); m.emissiveIntensity = on ? 1.6 : 1; } };
    const shot = ([from, far, dark, target, on]) => {
      const c = new T.PerspectiveCamera(26, W / H, R * 0.02, R * 80), look = target ? V(target) : mid; lit(on);
      c.position.copy(look).add(V(from).normalize().multiplyScalar(R * far)); if (Math.abs(V(from).normalize().z) > 0.99) c.up.set(0, 1, 0); c.lookAt(look);
      floor.visible = from[2] > -0.1; s.background = new T.Color(dark ? 0x171a1d : 0xe9ecef); floor.material.color.set(dark ? 0x1d2124 : 0xdfe3e6); r.render(s, c); return r.domElement;
    };
    const sheet = (cols, list) => { const c = document.createElement("canvas"); c.width = W * cols; c.height = H * Math.ceil(list.length / cols); const x = c.getContext("2d"); list.forEach((v, i) => x.drawImage(shot(v), (i % cols) * W, Math.floor(i / cols) * H)); return c.toDataURL("image/jpeg", 0.92); };
    const pins = Object.values(C.pines ?? {}), pin = pins.length ? pins.reduce((a, x) => a.map((v, i) => v + x.en[i] / pins.length), [0, 0, 0]) : null;
    await send("/vistas", sheet(3, [[[-0.7, -1.2, 1], 5.2], [[0, 0, 1], 5.2], [[1, 0.6, 0.7], 5.2], [[0.8, -1.1, 0.9], 5.2, true, null, true], [[0, -1, 0.12], 5.2, true], [[-0.5, -0.6, -1], 5.2]]));
    await send("/detalle", sheet(2, [[[-0.6, -0.9, 0.9], 2.6, false, null, true], [[0.6, -1, 0.7], 2.2, true, pin], [[0.5, 0.6, -1], 2.8], [[0, -0.3, 1], 14]]));
  } catch (e) { bad.push("Error: " + (e.stack || e)); }
  await send("/fin", JSON.stringify({ fallos: bad, info }));
}

const maps = { three: "three/build/three.module.js", "three/addons/": "three/examples/jsm/", "three/examples/jsm/": "three/examples/jsm/", "three-mesh-bvh": "three-mesh-bvh/src/index.js", bvh: "three-mesh-bvh/src/index.js" };
const page = `<!doctype html><script type="importmap">${JSON.stringify({ imports: Object.fromEntries(Object.entries(maps).map(([k, v]) => [k, "/node_modules/" + v])) })}</script><script type="module">(${inspect})(${JSON.stringify(card)})</script>`;
const user = mkdtempSync(join(tmpdir(), "ver-"));
let proc;
const end = (code) => { proc?.kill(); server.close(); setTimeout(() => { try { rmSync(user, { recursive: true, force: true, maxRetries: 5 }); } catch { /* Chrome tarda en soltarla */ } process.exit(code); }, 600); };
const server = createServer((q, a) => {
  if (q.method === "POST") {
    let b = "";
    q.on("data", (d) => (b += d));
    q.on("end", () => {
      a.end();
      if (q.url !== "/fin") return writeFileSync(join(out, q.url === "/vistas" ? "vistas.jpg" : "detalle.jpg"), Buffer.from(b.split(",")[1], "base64"));
      const r = JSON.parse(b);
      r.info.kB = Math.round(statSync(glb).size / 1024);
      if (r.info.kB > card.maximos.kB) r.fallos.push("Pesa más de " + card.maximos.kB + " kB");
      console.log(JSON.stringify(r));
      console.log(r.fallos.length ? "NO CUMPLE" : "CUMPLE");
      end(r.fallos.length ? 1 : 0);
    });
    return;
  }
  if (q.url === "/") { a.setHeader("content-type", "text/html; charset=utf-8"); return a.end(page); }
  if (q.url === "/m.glb") return a.end(readFileSync(glb));
  const f = normalize(join(root, decodeURIComponent(q.url.split("?")[0])));
  if (!f.startsWith(join(root, "node_modules")) || !existsSync(f)) { a.statusCode = 404; return a.end(); }
  a.setHeader("content-type", "text/javascript");
  a.end(readFileSync(f));
}).listen(0, "127.0.0.1", () => {
  const box = process.platform === "linux" ? ["--no-sandbox", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] : [];
  proc = spawn(chrome, ["--headless=new", ...box, "--user-data-dir=" + user, "--no-first-run", `http://127.0.0.1:${server.address().port}/`], { stdio: "ignore" });
});
setTimeout(() => { console.error("Tardó más de 120 s"); end(2); }, 120000);
