/** Componentes con modelo propio: `library/TIPO/modelo.glb`, uno por carpeta. Añadir uno no toca este archivo; solo lo que se mueve o se enciende. */
import { CanvasTexture, Group, type Material, Matrix4, Mesh, MeshBasicMaterial, type MeshStandardMaterial, type Object3D, SRGBColorSpace } from "three";
import { loadGltf } from "../../core/gltf";
import { CASTER_LAYER } from "../viewer/ground";
import { drawLcd } from "./lcd";
import { brightness, ledColor, type Model } from "./models";
import type { SolenoidState, BatteryState, BoardState, Circuit, Component, DeviceState, DriverState, LcdState, MotorState, SensorState, ServoState, StepperState, TypeSpec } from "./types";
import { drawDots } from "./screens";

const FILES = import.meta.glob<string>("./library/*/modelo.glb", { query: "?url", import: "default", eager: true });
const url = (type: string) => FILES[`./library/${type}/modelo.glb`];
export const hasModel = (type: string) => Boolean(url(type));

/** Cada archivo se lee una vez; las copias comparten su geometría, así que nadie la libera. */
const loaded = new Map<string, Promise<Group>>();
function load(type: string): Promise<Group> {
  const old = loaded.get(type);
  if (old) return old;
  const now = loadGltf(url(type)!).then(({ scene }) => {
    scene.traverse((o) => {
      if (!(o instanceof Mesh)) return;
      const m = o.material as MeshStandardMaterial;
      if (m.map) m.map.anisotropy = 8;
      o.receiveShadow = true;
      o.castShadow = !m.transparent;
      if (!m.transparent) o.layers.enable(CASTER_LAYER);
    });
    return scene;
  });
  now.catch(() => loaded.delete(type));
  loaded.set(type, now);
  return now;
}

/** La placa tal como la dibuja KiCad: cada pieza es un nodo con su referencia. Viene en metros y con Y hacia arriba. */
export async function boardLook(file: string): Promise<Group> {
  const { scene } = await loadGltf(file);
  scene.userData.base = new Matrix4().makeRotationX(Math.PI / 2).multiply(new Matrix4().makeScale(1000, 1000, 1000));
  scene.matrixAutoUpdate = false;
  scene.matrix.copy(scene.userData.base as Matrix4);
  scene.traverse((o) => {
    if (!(o instanceof Mesh)) return;
    const m = o.material as MeshStandardMaterial, see = !m.transparent, { r, g, b } = m.color;
    if (!see && g > r && g > b) { m.color.multiplyScalar(0.45); m.opacity = 0.9; } // El barniz: sobre la placa clara quedaba pálido
    o.receiveShadow = true;
    o.castShadow = see;
    if (see) o.layers.enable(CASTER_LAYER);
  });
  return scene;
}
/** El nodo del dibujo de KiCad que es cada componente. */
export const drawnNodes = (look: Group, circuit: Circuit) => new Map(Object.values(circuit.board?.components ?? {}).flatMap(({ id, reference }) => { const o = look.getObjectByName(reference); return o ? [[id, o] as const] : []; }));

export function freeLook(look: Group) {
  look.traverse((o) => { if (o instanceof Mesh) { o.geometry.dispose(); (o.material as Material).dispose(); } });
}

/** Piezas que ya salen en el dibujo de KiCad, y cómo se enciende cada LED. */
export function dressBoard(look: Group, circuit: Circuit, catalog: Record<string, TypeSpec>): Map<string, Model> {
  const out = new Map<string, Model>();
  for (const { id, reference } of Object.values(circuit.board?.components ?? {})) {
    const node = look.getObjectByName(reference), c = circuit.components[id], spec = c && catalog[c.type];
    let drawn = false;
    node?.traverse((o) => { if (o instanceof Mesh) drawn = true; });
    if (!node || !drawn || !spec) continue;
    let glow: MeshStandardMaterial[] = [];
    if (spec.device === "led") {
      // La lente es la malla de color más vivo; las patas son grises
      const found: { o: Mesh; vivid: number }[] = [];
      node.traverse((o) => { if (o instanceof Mesh) { const { r, g, b } = (o.material as MeshStandardMaterial).color; found.push({ o, vivid: Math.max(r, g, b) - Math.min(r, g, b) }); } });
      const most = Math.max(...found.map((f) => f.vivid));
      glow = found.filter((f) => f.vivid >= most * 0.95).map(({ o }) => {
        const m = (o.material as MeshStandardMaterial).clone();
        m.emissive.set(ledColor(c, spec));
        m.emissiveIntensity = 0;
        o.material = m;
        return m;
      });
    }
    let last = 0;
    out.set(id, {
      group: new Group(), dispose: () => glow.forEach((m) => m.dispose()),
      update: (state) => {
        const light = brightness(state as DeviceState | null);
        if (light === last) return false;
        last = light;
        for (const m of glow) m.emissiveIntensity = light * 2.5;
        return glow.length > 0;
      },
    });
  }
  return out;
}

/** Hacia dónde mira el positivo de cada pila, de la primera a la última. Las primeras `reversed` están del revés. */
export function cellWays(count: number, config: string, reversed: number): number[] {
  return Array.from({ length: count }, (_, i) => {
    const way = config === "serie" ? (i % 2 ? -1 : 1) : config === "mixto" ? (i < count / 2 ? 1 : -1) : 1;
    return i < reversed ? -way : way;
  });
}

const RINGS = ["#17181a", "#6b3f22", "#c3281f", "#e0701a", "#e3bf22", "#2f8f46", "#2b5fb3", "#7a48a8", "#8b9094", "#eceeea"], GOLD = "#b8912f", SILVER = "#b9bec4";
/** Las tres bandas del valor de una resistencia: dos cifras y cuántos ceros. Menos de 10 Ω usa oro y plata. */
export function ringColors(ohms: number): [string, string, string] | null {
  if (!(ohms >= 0.1)) return null;
  let zeros = Math.floor(Math.log10(ohms) + 1e-9) - 1, digits = Math.round(ohms / 10 ** zeros);
  if (digits >= 100) { digits = 10; zeros += 1; }
  const last = zeros === -1 ? GOLD : zeros === -2 ? SILVER : RINGS[zeros];
  return last ? [RINGS[Math.floor(digits / 10)]!, RINGS[digits % 10]!, last] : null;
}

type Update = (state: unknown) => boolean;
const watch = <T,>(read: (state: unknown) => T, set: (value: T) => void): Update => {
  let last: T | undefined;
  return (state) => { const now = read(state); if (now === last) return false; last = now; set(now); return true; };
};

async function dress(root: Object3D, type: string, spec: TypeSpec, c: Component, wired: Set<string>, own: (m: { dispose(): void }) => void): Promise<Update> {
  const node = (name: string) => root.getObjectByName(name), prop = (key: string) => c.props[key] ?? spec.props[key]?.default;
  const turn = (names: string[], angle: number) => { for (const n of names) { const o = node(n); if (o) o.rotation.z = angle; } };
  /** Una luz es un material con nombre. Se copia: las demás copias del modelo no se encienden con ella. */
  const lamp = (name: string, color: string) => {
    let led: MeshStandardMaterial | null = null;
    root.traverse((o) => {
      if (o instanceof Mesh && (o.material as MeshStandardMaterial).name === name) { led ??= (o.material as MeshStandardMaterial).clone(); o.material = led; }
    });
    if (led) own(led);
    return (on: boolean) => { if (led) { led.emissive.set(on ? color : "#000000"); led.emissiveIntensity = on ? 2 : 0; } };
  };
  const slide = (name: string, mm: number) => {
    const o = node(name), rest = o?.position.z ?? 0;
    return (share: number) => { if (o) o.position.z = rest + share * mm; };
  };
  if (spec.kind === "sensor" && spec.sensor?.device === "ws2812") {
    const lamps: MeshStandardMaterial[] = [];
    for (let i = 0; node(`led_${i}`) || i === 0; i++) {
      let led: MeshStandardMaterial | null = null;
      node(`led_${i}`)?.traverse((o) => { if (o instanceof Mesh) { led ??= (o.material as MeshStandardMaterial).clone(); o.material = led; } });
      if (!led) break;
      own(led);
      lamps.push(led);
    }
    return watch((s) => (s as SensorState | null)?.colors?.join() ?? "", (all) => {
      const colors = all.split(",");
      lamps.forEach((led, i) => { const color = colors[i] || "#000000"; led.emissive.set(color); led.emissiveIntensity = color === "#000000" ? 0 : 1.6; });
    });
  }
  if (spec.kind === "sensor" && spec.sensor?.device === "ssd1306") {
    let mesh: Mesh | null = null;
    node("pantalla")?.traverse((o) => { if (!mesh && o instanceof Mesh) mesh = o; });
    if (!mesh || !(mesh as Mesh).geometry.getAttribute("uv")) return () => false;
    const canvas = document.createElement("canvas");
    canvas.width = 256;
    canvas.height = 128;
    const map = new CanvasTexture(canvas);
    map.colorSpace = SRGBColorSpace;
    const material = new MeshBasicMaterial({ map, toneMapped: false });
    own(map);
    own(material);
    drawDots(canvas, null, 2);
    (mesh as Mesh).material = material as Material;
    let last = "";
    return (state) => {
      const x = state as SensorState | null, now = `${x?.on} ${x?.inverse} ${x?.pixels}`;
      if (now === last) return false;
      last = now;
      drawDots(canvas, x, 2);
      map.needsUpdate = true;
      return true;
    };
  }
  if (spec.kind === "device") {
    /** Pinta un material con nombre solo en esta copia. */
    const tint = (name: string, color: string) => {
      let mine: MeshStandardMaterial | null = null;
      root.traverse((o) => { if (o instanceof Mesh && (o.material as MeshStandardMaterial).name === name) { mine ??= (o.material as MeshStandardMaterial).clone(); o.material = mine; } });
      const done = mine as MeshStandardMaterial | null;
      if (done) { own(done); done.color.set(color); }
      return done;
    };
    if (spec.device === "resistor") ringColors(Number(prop("resistance")))?.forEach((color, i) => tint(`banda_${i + 1}`, color));
    if (spec.device === "switch") {
      const key = node("tecla"), rocker = node("palanca"), closed = Number(prop("closed")) > 0.5;
      if (key && closed) key.position.z -= 0.25;
      if (rocker) rocker.rotation.y = ((closed ? 12 : -12) * Math.PI) / 180;
    }
    if (spec.device === "potentiometer") turn(["eje"], ((150 - 300 * Number(prop("position"))) * Math.PI) / 180);
    if (spec.device === "led") {
      const color = ledColor(c, spec), lens = tint("led_on", color);
      if (!lens) return () => false;
      lens.color.multiplyScalar(0.55); // Apagado se ve teñido, no encendido
      lens.emissive.set(color);
      lens.emissiveIntensity = 0;
      const clear = lens.opacity;
      return watch((s) => brightness(s as DeviceState | null), (light) => { lens.emissiveIntensity = light * 2.5; lens.opacity = clear + (1 - clear) * 0.6 * light; });
    }
    return () => false;
  }
  if (spec.kind === "board") {
    const on = lamp("led_on", "#3dff6a"), l = lamp("led_l", "#ffab2e"), read = [watch((s) => Boolean((s as BoardState | null)?.powered), on), watch((s) => { const b = s as BoardState | null; return b?.pins.D13 === "high" || Boolean(b?.powered && b.pins.PC13 === "low"); }, l)];
    lamp("led_tx", "#ffab2e")(false);
    lamp("led_rx", "#ffab2e")(false);
    return (s) => read.map((f) => f(s)).some(Boolean);
  }
  if (spec.kind === "servo") return watch((s) => (s as ServoState | null)?.angle_deg ?? 90, (deg) => turn(["eje", "brazo"], (deg * Math.PI) / 180));
  // El mando gira con su posición: en sentido horario visto desde arriba, 18° por clic
  if (spec.kind === "sensor" && spec.sensor?.device === "knob") return watch((s) => (s as SensorState | null)?.position ?? Number(prop("position")), (clicks) => turn(["eje"], (-clicks * Math.PI) / 10));
  if (spec.kind === "solenoid") return watch((s) => ((s as SolenoidState | null)?.engaged ? 1 : 0), slide("embolo", spec.solenoid?.stroke_mm ?? 10));
  if (spec.kind === "brushless") return watch((s) => (s as MotorState | null)?.turns ?? 0, (turns) => turn(["rotor"], turns * 2 * Math.PI));
  if (spec.kind === "stepper") return watch((s) => (s as StepperState | null)?.angle_deg ?? 0, (deg) => turn(["eje"], (deg * Math.PI) / 180));
  if (spec.kind === "motor") return watch((s) => (s as MotorState | null)?.turns ?? 0, (turns) => turn(["eje"], (turns % 1) * 2 * Math.PI));
  if (spec.kind === "battery") {
    const count = spec.battery!.count, config = String(prop("config") ?? "unica");
    for (const o of root.children.flatMap((x) => [x, ...x.children])) if (o.name.startsWith("contactos_")) o.visible = o.name === `contactos_${config}`;
    if (!(spec.battery && "alcalina" in spec.battery.cells)) return () => false; // Sus celdas van dibujadas en el modelo
    const cell = await load("cell_aa");
    cellWays(count, config, Number(prop("reversed") ?? 0)).forEach((way, i) => {
      const seat = node(`celda_${i + 1}`), one = cell.clone();
      if (!seat) return;
      seat.updateWorldMatrix(true, false);
      one.position.setFromMatrixPosition(seat.matrixWorld);
      one.rotation.set(0.5 + i * 0.9, 0, way > 0 ? 0 : Math.PI);
      root.add(one);
    });
    return watch((s) => (s as BatteryState | null) === null, () => {});
  }
  if (spec.kind === "driver") {
    const show = (name: string, on: boolean) => { const o = node(name); if (o) o.visible = on; };
    show("puente_5v", Number(prop("regulator")) > 0);
    show("puente_ena", !wired.has("ENA"));
    show("puente_enb", !wired.has("ENB"));
    const led = lamp("led_encendido", "#ff3b30");
    return watch((s) => Boolean((s as DriverState | null)?.powered), led);
  }
  if (spec.kind === "sensor") {
    const read = (s: unknown) => s as SensorState | null, press = node("palanca"), rest = press?.rotation.y ?? 0;
    const works = [watch((s) => Boolean(read(s)?.powered), lamp("led_on", "#3dff6a")), watch((s) => { const x = read(s); return Boolean(x?.powered && (x.detected ?? x.dark)); }, lamp("led_out", "#3dff6a"))];
    if (press) works.push(watch((s) => Boolean(read(s)?.pressed), (down) => { press.rotation.y = rest + (down ? (6 * Math.PI) / 180 : 0); }));
    return (s) => works.map((f) => f(s)).some(Boolean);
  }
  if (spec.kind === "lcd" && spec.lcd) {
    const lcdSpec = spec.lcd, scale = 14, screen = node("pantalla");
    let mesh: Mesh | null = null;
    screen?.traverse((o) => { if (!mesh && o instanceof Mesh) mesh = o; });
    if (!mesh) return () => false;
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(lcdSpec.view[0] * scale);
    canvas.height = Math.round(lcdSpec.view[1] * scale);
    const map = new CanvasTexture(canvas);
    map.colorSpace = SRGBColorSpace;
    map.anisotropy = 8;
    const material = new MeshBasicMaterial({ map, toneMapped: false });
    own(map);
    own(material);
    drawLcd(canvas, null, lcdSpec, scale);
    (mesh as Mesh).material = material as Material;
    (mesh as Mesh).castShadow = false;
    let last = "";
    return (state) => {
      const s = state as LcdState | null;
      const now = JSON.stringify([s?.cells, s?.glyphs, s?.backlight]);
      if (now === last) return false;
      last = now;
      drawLcd(canvas, s, lcdSpec, scale);
      map.needsUpdate = true;
      return true;
    };
  }
  return () => false;
}

/** El modelo llega un momento después: `ready` avisa para volver a dibujar. */
export function libraryModel(type: string, spec: TypeSpec, c: Component, wired: Set<string>, ready: () => void): Model {
  const group = new Group(), trash: { dispose(): void }[] = [];
  let gone = false, update: Update | null = null;
  void load(type).then(async (scene) => {
    const root = scene.clone();
    const next = await dress(root, type, spec, c, wired, (m) => trash.push(m));
    if (gone) return;
    group.add(root);
    update = next;
    ready();
  }).catch((e: unknown) => console.warn(`No se pudo cargar el modelo de ${type}`, e));
  return { group, update: (state) => update?.(state) ?? false, dispose: () => { gone = true; trash.forEach((m) => m.dispose()); } };
}
