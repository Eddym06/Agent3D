import {
  BufferGeometry, CatmullRomCurve3, Color, DoubleSide, Float32BufferAttribute, LatheGeometry, Mesh, MeshStandardMaterial,
  SphereGeometry, TubeGeometry, Vector2, Vector3,
} from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { Blades } from "../places/builders/planting";
import { seed } from "./seed";

/** Objetos hechos con código. Perfiles en mm, pivote en el centro de la base. Una sola malla por objeto para el agarre. */
export function made(model: string) {
  const parts: BufferGeometry[] = [], rng = seed(129);
  const tint = (g: BufferGeometry, shade: string) => {
    const flat = g.index ? g.toNonIndexed() : g, color = new Color(shade);
    const count = flat.getAttribute("position").count, colors = new Float32Array(count * 3);
    for (let i = 0; i < count; i += 3) {
      const k = 0.94 + rng() * 0.09;
      for (let j = i; j < i + 3; j++) color.clone().multiplyScalar(k).toArray(colors, j * 3);
    }
    flat.setAttribute("color", new Float32BufferAttribute(colors, 3));
    parts.push(flat);
    if (flat !== g) g.dispose();
  };
  const lathe = (shape: number[][], shade: string) => tint(new LatheGeometry(shape.map(([r, z]) => new Vector2(r, z)), 56).rotateX(Math.PI / 2), shade);
  const tube = (path: number[][], radius: number, shade: string) => tint(new TubeGeometry(new CatmullRomCurve3(path.map((v) => new Vector3(...v))), 24, radius, 10), shade);
  const slat = (x: number, y: number, z: number, w: number, l: number, h: number, shade: string, rake = 0) => {
    tint(new RoundedBoxGeometry(w, l, h, 2, Math.min(4, h / 3)).rotateX(rake).translate(x, y, z), shade);
  };
  switch (model) {
    case "pot":
    case "rosemary":
    case "aloe": {
      lathe([[0, 0], [40, 0], [42, 2], [55, 84], [57, 85], [58, 87], [58, 101], [56, 103], [50, 103], [48, 86], [36, 9], [0, 9]], "#bc603f");
      lathe([[54, 80], [55, 84], [58, 85], [58, 87]], "#9f4d33");
      lathe([[0, 87], [48, 87]], "#463125");
      if (model === "pot") break;
      const blades = new Blades(), herb = model === "rosemary";
      for (let i = 0; i < (herb ? 24 : 42); i++) {
        const angle = i * 2.4, v = i / (herb ? 24 : 42), root = new Vector3(0, 0, 84);
        const end = new Vector3(Math.cos(angle) * 76 * v, Math.sin(angle) * 76 * v, 230 - v * 92 + rng() * 21);
        if (herb) {
          tube([root.toArray(), end.toArray()], 1.1, "#5f5f30");
          for (let j = 0; j < 35; j++) blades.leaf(root.clone().lerp(end, j / 35), angle + j * 2.4, 16, 4, 14, 2, new Color(j > 28 ? "#b8c883" : "#54844b"));
        } else {
          blades.leaf(root, angle, 16 + v * 98, 32, 170 - 158 * v, 20 + v * 14, new Color(i % 2 ? "#438869" : "#7da877"));
        }
      }
      parts.push(blades.geometry().toNonIndexed());
      break;
    }
    case "watering_can": {
      const enamel = "#2b7875", lip = "#abc6ac";
      lathe([[0, 0], [48, 0], [52, 4], [54, 96], [55, 100], [52, 103], [49, 101], [48, 8], [0, 8]], enamel);
      for (const z of [4, 87, 100]) lathe([[52, z - 2], [55, z], [54, z + 2]], lip);
      tube([[-44, 0, 77], [-95, 0, 87], [-99, 0, 32], [-44, 0, 24]], 6, enamel);
      tube([[-42, 0, 91], [-36, 0, 143], [19, 0, 148], [40, 0, 95]], 6, enamel);
      tint(new LatheGeometry([[15, 0], [8, 113], [21, 124], [21, 128], [0, 130]].map(([x, y]) => new Vector2(x, y)), 32).rotateZ(-0.93).translate(40, 0, 19), lip);
      break;
    }
    case "trowel": {
      const positions = [], indices = [];
      for (let i = 0; i <= 28; i++) {
        const u = i / 28;
        for (let j = -7; j <= 7; j++) {
          const v = j / 7;
          positions.push(-116 + 122 * u, 31 * v * Math.sin(Math.PI * u ** 1.6) ** 0.65, 1 + 15 * v * v + 13 * u * u);
          const k = i * 15 + j + 7;
          if (i && j > -7) indices.push(k - 16, k - 1, k, k - 16, k, k - 15);
        }
      }
      const blade = new BufferGeometry();
      blade.setAttribute("position", new Float32BufferAttribute(positions, 3));
      blade.setIndex(indices);
      blade.computeVertexNormals();
      tint(blade, "#9ba8ad");
      tint(new LatheGeometry([[0, -14], [6, -10], [7, 23], [13, 25], [14, 30], [10, 49], [14, 95], [13, 110], [9, 115], [0, 116]].map(([x, y]) => new Vector2(x, y)), 28).rotateZ(-Math.PI / 2).translate(0, 0, 14), "#966442");
      break;
    }
    case "gloves": {
      for (const sign of [-1, 1]) {
        const y = sign * 47;
        tint(new SphereGeometry(1, 30, 20).scale(50, 37.5, 11).translate(-7, y, 11), "#b37f45");
        slat(-54, y, 10, 39, 73, 19, "#4d5b58");
        for (const x of [-67, -63, -45]) slat(x, y, 19.4, 1.7, 70, 1, "#c3aa70");
        for (let i = 0; i < 4; i++) {
          const l = [32, 44, 39, 26][i]!;
          tube([[19, y + sign * (i * 17 - 25), 10], [45, y + sign * (i * 18 - 25), 10], [l + 30, y + sign * (i * 19 - 26), 9 ]], 8, "#c58c51");
          tint(new SphereGeometry(8, 14, 10).translate(l + 30, y + sign * (i * 19 - 26), 9), "#c58c51");
        }
        tube([[-26, y, 14], [-7, y - sign * 31, 24], [22, y - sign * 40, 16]], 10, "#b47732");
        tint(new SphereGeometry(10, 14, 10).translate(22, y - sign * 40, 16), "#b47732");
      }
      break;
    }
    case "chair":
    case "bench": {
      const w = model === "chair" ? 470 : 1360;
      for (const x of [-1, 1]) {
        for (const y of [-1, 1]) slat(x * (w / 2 - 46), y * 181, 210, 46, 46, 420, "#876749");
        slat(x * (w / 2 - 46), 0, 385, 46, 455, 70, "#947150");
        slat(x * (w / 2 - 46), 235, 627, 45, 44, 470, "#876749", -0.14);
      }
      for (let i = 0; i < 6; i++) slat(0, i * 76 - 190, 435, w, 69, 30, i % 2 ? "#af845c" : "#b88c65");
      for (let i = 0; i < 4; i++) slat(0, 190 + i * 14, 503 + i * 99, w, 24, 90, "#ac7e57", -0.14);
      break;
    }
    case "garden_ball": {
      const ball = new SphereGeometry(52, 64, 32).translate(0, 0, 52), p = ball.getAttribute("position");
      const colors: number[] = [];
      // Separa los gajos en la costura, sin interpolar dos tintes a lo ancho de un triángulo.
      for (let i = 0; i < p.count; i++) {
        const stripe = Math.floor((i % 65) / 8) % 4;
        const color = Math.abs(p.getZ(i) - 52) > 49 ? "#ebd5a2" : ["#943529", "#d5d1ad", "#377473", "#dca246"][stripe];
        new Color(color).toArray(colors, i * 3);
      }
      ball.setAttribute("color", new Float32BufferAttribute(colors, 3));
      parts.push(ball.toNonIndexed());
      break;
    }
    default: return null;
  }
  const geometry = mergeGeometries(parts.map((g) => { g.deleteAttribute("uv"); return g; }));
  parts.forEach((g) => g.dispose());
  const material = new MeshStandardMaterial({ vertexColors: true, side: DoubleSide, roughness: 0.69 });
  return new Mesh(geometry, material);
}
