/** Siembra determinista. Cada parterre se sube como una malla, incluidas las flores. */
import {
  BufferGeometry, Color, CylinderGeometry, DoubleSide, Float32BufferAttribute, Group, Matrix4, Mesh,
  MeshStandardMaterial, Quaternion, Vector3,
} from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

export function seed(value: number) {
  return () => {
    value = (Math.imul(1664525, value) + 1013904223) >>> 0;
    return value / 4294967296;
  };
}

const up = new Vector3(0, 0, 1);
const tau = 2 * Math.PI;

/** Nervadura central, borde levantado y extremos con distinta incidencia de luz. */
export class Blades {
  private vertices: number[] = [];
  private tones: number[] = [];
  private indices: number[] = [];

  leaf(origin: Vector3, angle: number, length: number, width: number, rise: number, bend: number, color: Color) {
    const a = this.vertices.length / 3, x = Math.cos(angle), y = Math.sin(angle);
    const v = (p: number, w: number, z: number, k: number) => {
      this.vertices.push(origin.x + x * length * p - y * width * w, origin.y + y * length * p + x * width * w, origin.z + rise * p + z);
      this.tones.push(color.r * k, color.g * k, color.b * k);
    };
    v(0, 0, 0, 0.37);
    v(0.42, -0.5, bend, 0.88);
    v(0.5, 0, bend + width * 0.13, 1.1);
    v(0.42, 0.5, bend, 0.76);
    v(1, 0, 0, 1.16);
    this.indices.push(a, a + 1, a + 2, a, a + 2, a + 3, a + 1, a + 4, a + 2, a + 2, a + 4, a + 3);
  }

  grass(x: number, y: number, z: number, h: number, a: number, color: Color) {
    const i = this.vertices.length / 3, u = Math.cos(a), v = Math.sin(a), w = 1.7;
    this.vertices.push(x - u * w, y - v * w, z, x + u * w, y + v * w, z, x + 6 - h * v * 0.46, y + h * u * 0.46, z + h);
    this.tones.push(color.r * 0.33, color.g * 0.33, color.b * 0.33, color.r, color.g, color.b, color.r * 1.5, color.g * 1.6, color.b);
    this.indices.push(i, i + 1, i + 2);
  }

  geometry() {
    const g = new BufferGeometry();
    g.setAttribute("position", new Float32BufferAttribute(this.vertices, 3));
    g.setAttribute("color", new Float32BufferAttribute(this.tones, 3));
    g.setIndex(this.indices);
    g.computeVertexNormals();
    return g;
  }
}

function branch(start: Vector3, end: Vector3, base: number, tip: number) {
  const axis = end.clone().sub(start);
  const g = new CylinderGeometry(tip, base, axis.length() + base * 0.3, 9);
  g.applyMatrix4(new Matrix4().makeRotationFromQuaternion(new Quaternion().setFromUnitVectors(new Vector3(0, 1, 0), axis.normalize())));
  return g.translate(...start.clone().lerp(end, 0.5).toArray());
}

export function planting(yard: Group, back: number, fence: number, wood: MeshStandardMaterial, trash: { dispose(): void }[]) {
  const random = seed(823), leaves = new Blades(), turf = new Blades(), stems: BufferGeometry[] = [];
  const tint = (color: string, k: number) => new Color(color).multiplyScalar(k);
  const plant = (x: number, y: number, z: number, h: number, r: number, count: number, color: string) => {
    for (let i = 0; i < count; i++) {
      const a = random() * tau, u = random() ** 0.5, b = random() * tau;
      const p = new Vector3(x + r * u * Math.cos(a), y + r * u * Math.sin(a), z + h * (0.15 + 0.85 * (1 - u * u) + random() * 0.16));
      const size = 98 + random() * 135;
      leaves.leaf(p, b, size, size * (0.25 + random() * 0.4), size * (random() - 0.45), size * 0.25, tint(color, (1.2 - u * 0.72) * (0.48 + random() * 0.9)));
    }
  };
  // Los extremos se curvan hacia la luz. Los tallos y las hojas no necesitan objetos individuales.
  const flower = (x: number, y: number, h: number, shade: string) => {
    const foot = new Vector3(x, y, -12), top = new Vector3(x + random() * 145 - 72, y, h);
    stems.push(branch(foot, top, 3.2, 2));
    for (let j = 1; j < 7; j++) leaves.leaf(foot.clone().lerp(top, j / 8), j * 2.4, 100 - j * 7, 31, 38, 18, tint("#629036", 0.55 + j * 0.09));
    const r = 29 + random() * 26;
    for (let j = 0; j < 13; j++) {
      const a = tau * j / 13;
      leaves.leaf(top, a, r, r * 0.5, 6 + Math.sin(a) * r * 0.55, 6, tint(shade, 0.7 + random() * 0.6));
    }
    for (let j = 0; j < 6; j++) leaves.leaf(top.clone().addScaledVector(up, 4), j, r * 0.32, r * 0.4, 5, 3, tint("#ffb331", 1.3));
  };

  const tx = -890, ty = back + 1120;
  let last = new Vector3(tx, ty, -35);
  for (let i = 1; i <= 5; i++) {
    const fork = new Vector3(tx + 210 * Math.sin(i * 0.81), ty + 57 * i, 350 * i);
    stems.push(branch(last, fork, 184 - i * 17, 170 - i * 17));
    if (i >= 2) {
      for (let j = 0; j < 3; j++) {
        const a = i * 1.61 + j * 2.09;
        const elbow = fork.clone().add(new Vector3(420 * Math.cos(a), 400 * Math.sin(a), 430));
        stems.push(branch(fork, elbow, 85 - i * 8, 36));
        for (let k = 0; k < 3; k++) {
          const b = a + (k - 1) * 0.75;
          const tip = elbow.clone().add(new Vector3(790 * Math.cos(b), 810 * Math.sin(b), 370 + random() * 430));
          stems.push(branch(elbow, tip, 38, 12));
          plant(tip.x, tip.y, tip.z - 320, 660, 740, 420, "#639339");
        }
      }
    }
    last = fork;
  }
  for (let i = -12; i <= 12; i++) {
    const x = i * 570;
    plant(x, fence + 820, 0, 940 + random() * 1100, 870, 630, i % 2 ? "#477546" : "#617944");
    plant(x, fence - 430, -20, 400 + random() * 280, 480, 350, i % 3 ? "#446924" : "#84a032");
  }
  // Hiedra a ambos lados de los travesaños.
  for (let j = 0; j < 14; j++) {
    const x = random() * 10000 - 5500;
    const limit = 22 + Math.floor(random() * 24), wave = 0.12 + random() * 0.18;
    let p = new Vector3(x, fence - 102, 0);
    for (let i = 1; i <= limit; i++) {
      const n = new Vector3(x + 180 * Math.sin(i * wave) + 4 * i, fence - 104, Math.min(1080, i * 25));
      stems.push(branch(p, n, 5, 5));
      for (const side of [-1, 1]) leaves.leaf(n, -1.57 + side * (0.35 + random()), 98, 84, random() * 138 - 62, 22, tint("#548530", 0.5 + random()));
      p = n;
    }
  }
  for (let i = 0; i < 24; i++) {
    const x = -2800 + random() * 5500, y = back + 660 + random() * 950;
    if (x < -1500 || x > 760) plant(x, y, 0, 420 + random() * 475, 350, 250, "#819744");
  }
  const petals = ["#fff8de", "#ff9875", "#fffcea", "#ffa92b", "#f05f51", "#be93ec"];
  for (let i = 0; i < 48; i++) {
    const x = random() * 11200 - 6300, y = fence - 1120 + random() * 410, hue = petals[i % petals.length]!;
    for (let j = 0; j < 11; j++) flower(x + random() * 350, y + random() * 170, 260 + random() * 520, hue);
  }
  for (let i = 0; i < 54000; i++) {
    const x = random() * 11000 - 5500, y = back + random() ** 1.55 * (fence - back);
    turf.grass(x, y, -15, 25 + random() * 75, random() * tau, tint("#89a538", random() * 0.9 + 0.48));
  }
  const bark = mergeGeometries(stems);
  stems.forEach((v) => v.dispose());
  const trunk = new Mesh(bark, wood);
  trunk.castShadow = trunk.receiveShadow = true;
  yard.add(trunk);
  const surface = new MeshStandardMaterial({ vertexColors: true, side: DoubleSide, roughness: 0.87 });
  const canopy = new Mesh(leaves.geometry(), surface), grass = new Mesh(turf.geometry(), surface);
  grass.receiveShadow = canopy.receiveShadow = canopy.castShadow = true;
  yard.add(canopy, grass);
  trash.push(bark, surface, canopy.geometry, grass.geometry);
}
