/** Entornos: fondo, luces y reflejos. Todo se genera aquí; no hay imágenes de terceros. */
import {
  BackSide, BoxGeometry, Color, Mesh, MeshBasicMaterial, PMREMGenerator, Scene, SphereGeometry, type Texture, Vector3, type WebGLRenderer,
} from "three";

export const ENVIRONMENTS = ["studio", "granite", "workshop", "blueprint", "night"] as const;
export type EnvironmentId = (typeof ENVIRONMENTS)[number];

/** Panel luminoso: dirección desde la pieza, tamaño aparente, color e intensidad. */
interface Panel { at: [number, number, number]; size: [number, number]; color: string; power: number }
interface Backdrop {
  /** Color del fondo arriba, en el centro y abajo. */
  top: string; middle: string; bottom: string;
  /** Líneas de la cuadrícula y su intensidad. */
  ink: string; grid: number;
  /** Aristas de las piezas. */
  edge: string; edgeAlpha: number;
  /** Superficie de la mesa: color y presencia (0 = no se ve). */
  table?: string; tableAlpha?: number;
  shadow: number;
}
export interface Environment {
  dome: [sky: string, floor: string]; ambient: number; panels: Panel[];
  key: { from: [number, number, number]; color: string; power: number };
  rim: { from: [number, number, number]; color: string; power: number };
  reflections: number; exposure: number; speckle?: boolean;
  light: Backdrop; dark: Backdrop;
}

export const environments: Record<EnvironmentId, Environment> = {
  // Fotografía de producto: caja de luz grande arriba y dos tiras laterales.
  studio: {
    dome: ["#dfe5ea", "#8d9499"], ambient: 0.55, reflections: 0.9, exposure: 1,
    panels: [
      { at: [0.1, -0.2, 1], size: [1.5, 1.1], color: "#ffffff", power: 7 },
      { at: [-1, -0.35, 0.35], size: [0.35, 1.3], color: "#f1f6ff", power: 6 },
      { at: [0.9, 0.75, 0.3], size: [0.3, 1.2], color: "#fff6ea", power: 4 },
      { at: [0.35, -1, 0.15], size: [0.9, 0.12], color: "#ffffff", power: 2.5 },
    ],
    key: { from: [0.55, -0.7, 1.25], color: "#fffaf3", power: 1.9 },
    rim: { from: [-0.9, 0.7, 0.5], color: "#dce8ff", power: 0.7 },
    light: { top: "#eef1f3", middle: "#e6eaec", bottom: "#d3d9dc", ink: "#5c6a73", grid: 0.42, edge: "#0d1215", edgeAlpha: 0.5, shadow: 0.5 },
    dark: { top: "#1b2024", middle: "#22282c", bottom: "#121618", ink: "#8fa0ab", grid: 0.34, edge: "#050708", edgeAlpha: 0.62, shadow: 0.85 },
  },
  // Mesa de metrología: granito moteado, luz cenital amplia y suave.
  granite: {
    dome: ["#d4dadd", "#4b5257"], ambient: 0.5, reflections: 0.85, exposure: 1, speckle: true,
    panels: [
      { at: [0, 0, 1], size: [2.2, 2.2], color: "#fbfdff", power: 4.5 },
      { at: [-1, 0.2, 0.3], size: [0.25, 0.9], color: "#ffffff", power: 4 },
      { at: [1, -0.4, 0.25], size: [0.25, 0.9], color: "#ffffff", power: 3 },
    ],
    key: { from: [0.25, -0.35, 1.3], color: "#ffffff", power: 1.6 },
    rim: { from: [-0.8, 0.8, 0.4], color: "#e6eef5", power: 0.6 },
    light: { top: "#e9ecee", middle: "#dfe3e5", bottom: "#c9cfd2", ink: "#e9eef0", grid: 0.16, edge: "#0b0f11", edgeAlpha: 0.55, table: "#626b70", tableAlpha: 0.94, shadow: 0.8 },
    dark: { top: "#15191c", middle: "#1b2023", bottom: "#0f1214", ink: "#aeb9bf", grid: 0.14, edge: "#040506", edgeAlpha: 0.65, table: "#2a3034", tableAlpha: 0.95, shadow: 0.95 },
  },
  // Taller al atardecer: ventana cálida a un lado, relleno frío al otro.
  workshop: {
    dome: ["#e8d9c3", "#6d5a47"], ambient: 0.5, reflections: 0.95, exposure: 1,
    panels: [
      { at: [1, -0.35, 0.45], size: [0.8, 0.9], color: "#ffd9a3", power: 9 },
      { at: [1, -0.75, 0.45], size: [0.12, 0.9], color: "#ffcf8f", power: 7 },
      { at: [-1, 0.3, 0.5], size: [0.5, 0.9], color: "#bcd2ea", power: 3 },
      { at: [0, 0.1, 1], size: [0.35, 1.5], color: "#fff1dc", power: 5 },
    ],
    key: { from: [1.05, -0.55, 0.85], color: "#ffdcae", power: 2.3 },
    rim: { from: [-0.9, 0.6, 0.55], color: "#b9d0ee", power: 0.8 },
    light: { top: "#f3ede4", middle: "#eae1d5", bottom: "#d5c8b7", ink: "#7a6750", grid: 0.36, edge: "#1c130a", edgeAlpha: 0.5, shadow: 0.55 },
    dark: { top: "#1f1914", middle: "#2a221b", bottom: "#14100c", ink: "#b59f86", grid: 0.3, edge: "#070402", edgeAlpha: 0.6, shadow: 0.9 },
  },
  // Plano técnico: luz plana, aristas claras y cuadrícula protagonista.
  blueprint: {
    dome: ["#e9f1fa", "#a9bdd2"], ambient: 0.95, reflections: 0.6, exposure: 1,
    panels: [
      { at: [0, 0, 1], size: [2, 2], color: "#ffffff", power: 3 },
      { at: [0, -1, 0.3], size: [1.6, 0.6], color: "#ffffff", power: 2 },
    ],
    key: { from: [0.4, -0.8, 1.1], color: "#ffffff", power: 1.1 },
    rim: { from: [-0.8, 0.7, 0.6], color: "#d5e6fb", power: 0.5 },
    light: { top: "#e3ecf6", middle: "#dbe6f2", bottom: "#cbd9e8", ink: "#2d66a3", grid: 0.72, edge: "#123a63", edgeAlpha: 0.85, shadow: 0.28 },
    dark: { top: "#0f2c49", middle: "#12345a", bottom: "#0a2038", ink: "#9cc5f0", grid: 0.6, edge: "#04101c", edgeAlpha: 0.8, shadow: 0.6 },
  },
  // Escaparate nocturno: casi todo es contraluz.
  night: {
    dome: ["#39434d", "#0c0f12"], ambient: 0.32, reflections: 1.15, exposure: 1.05,
    panels: [
      { at: [-1, 0.6, 0.35], size: [0.22, 1.6], color: "#a9c9ff", power: 16 },
      { at: [1, 0.55, 0.4], size: [0.22, 1.6], color: "#ffe2c2", power: 13 },
      { at: [0, -0.3, 1], size: [0.9, 0.25], color: "#ffffff", power: 8 },
    ],
    key: { from: [0.35, -0.5, 1.3], color: "#f2f6ff", power: 1.35 },
    rim: { from: [-0.9, 0.8, 0.5], color: "#a8c8ff", power: 1.9 },
    light: { top: "#46505a", middle: "#39424b", bottom: "#262d34", ink: "#b8c6d2", grid: 0.3, edge: "#05080a", edgeAlpha: 0.6, shadow: 0.8 },
    dark: { top: "#0b0e11", middle: "#13181d", bottom: "#060809", ink: "#74838f", grid: 0.3, edge: "#000000", edgeAlpha: 0.6, shadow: 1 },
  },
};

export const environment = (id: string): Environment => environments[id as EnvironmentId] ?? environments.studio;

/** Mapa de reflejos: una habitación de paneles emisivos, en los mismos ejes que la escena (Z arriba). */
export function buildReflections(renderer: WebGLRenderer, env: Environment): { texture: Texture; dispose: () => void } {
  const room = new Scene();
  const geometry = new SphereGeometry(10, 32, 16).rotateX(Math.PI / 2);
  const dome = new Mesh(geometry, new MeshBasicMaterial({ side: BackSide, vertexColors: false }));
  // La cúpula se pinta con un degradado de cielo a suelo para que las caras inferiores no queden negras.
  dome.material.onBeforeCompile = (s) => {
    s.uniforms.sky = { value: new Color(env.dome[0]).multiplyScalar(env.ambient) };
    s.uniforms.earth = { value: new Color(env.dome[1]).multiplyScalar(env.ambient) };
    s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nvarying float vUp;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvUp = normalize(position).z;");
    s.fragmentShader = s.fragmentShader.replace("#include <common>", "#include <common>\nvarying float vUp;\nuniform vec3 sky;\nuniform vec3 earth;")
      .replace("#include <color_fragment>", "diffuseColor.rgb = mix(earth, sky, smoothstep(-0.35, 0.55, vUp));");
  };
  room.add(dome);
  const box = new BoxGeometry(1, 1, 0.02);
  for (const p of env.panels) {
    const mesh = new Mesh(box, new MeshBasicMaterial({ color: new Color(p.color).multiplyScalar(p.power) }));
    mesh.up.set(0, 0, 1);
    mesh.position.copy(new Vector3(...p.at).normalize().multiplyScalar(6));
    mesh.scale.set(p.size[0] * 5, p.size[1] * 5, 1);
    mesh.lookAt(0, 0, 0);
    room.add(mesh);
  }
  const pmrem = new PMREMGenerator(renderer);
  const target = pmrem.fromScene(room, 0.02, 0.1, 50);
  pmrem.dispose();
  geometry.dispose();
  box.dispose();
  room.traverse((o) => { if (o instanceof Mesh) (o.material as MeshBasicMaterial).dispose(); });
  return { texture: target.texture, dispose: () => target.dispose() };
}
