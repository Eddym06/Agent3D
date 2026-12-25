/** Escultura implícita y aparejo de un europeo atigrado y un border collie.
 * X hacia el hocico, Z arriba. Las secciones se funden antes de extraer la piel. */
import {
  Bone, BufferGeometry, CatmullRomCurve3, Color, DoubleSide, Float32BufferAttribute, Group, MathUtils, Mesh, MeshStandardMaterial,
  Object3D, Skeleton, SkinnedMesh, SphereGeometry, TubeGeometry, Uint16BufferAttribute, Vector3,
} from "three";
import { MarchingCubes } from "three/addons/objects/MarchingCubes.js";
import { seed } from "./planting";

const tau = Math.PI * 2;
const { smoothstep, clamp } = MathUtils;
type Point = [number, number, number];
type Joint = { index: number; bone: Bone; home: Vector3 };
type Resource = { dispose(): void };

function coat(x: number, y: number, z: number, dog: boolean) {
  const side = Math.abs(y), face = x > 188 && z > 212;
  const ripple = 7 * Math.sin(z * 0.059 + x * 0.008) + 5 * Math.sin(y * 0.16);
  const shade = 0.89 + 0.075 * Math.sin(y * 2 + z * 0.55) + 0.04 * Math.sin(3 * z - 0.71 * x);
  let pigment: string;
  if (dog) {
    const bib = x > 64 + ripple && x < 157 && z > 85 && z < 314;
    const blaze = face && (side < 5 + Math.max(0, 311 - z) * 0.56 || (x > 258 && z < 308));
    pigment = bib || blaze || z < 43 + ripple || (x < -417 && z > 122) ? "#ede7d8" : "#292c34";
  } else {
    const tab = Math.cos(0.108 * (x + ripple + 0.12 * z) + Math.sin(0.08 * z));
    const white = (z < 31 + ripple * 0.45 && x > -218) || (x > 110 + ripple && z > 120 && z < 267 && side < 57) || (face && (z < 287 || (x > 253 && side < 6 + Math.max(0, 309 - z) * 0.44)));
    const forehead = Math.sin(side * 0.4 + z * 0.075);
    const rings = Math.cos(x * 0.14 + z * 0.06);
    const stripe = x < -209 ? rings : face ? forehead : z < 140 ? Math.sin(0.17 * z + 0.06 * y) : tab;
    pigment = white ? "#f3e6d1" : stripe > 0.58 ? "#743713" : stripe > 0.32 ? "#ac5321" : "#d18745";
  }
  return new Color(pigment).multiplyScalar(shade);
}

function skin(dog: boolean, material: MeshStandardMaterial) {
  const n = 122, grid = new MarchingCubes(n, material, false, false, 95000);
  const step = 5, origin: Point = [-260, -270, -39];
  grid.field.fill(-1000);
  grid.isolation = 0;
  /** Unión suave de secciones elipsoidales. Se recorre sólo el volumen de influencia. */
  function muscle(x: number, y: number, z: number, a: number, b: number, c: number, smoothing = 8) {
    const bound = (v: number, i: number) => clamp(Math.round((v - origin[i]!) / step), 1, n - 2);
    const pad = smoothing + 13;
    const l = bound(x - a - pad, 0), r = bound(x + a + pad, 0);
    const t = bound(y - b - pad, 1), u = bound(y + b + pad, 1);
    const bottom = bound(z - c - pad, 2), top = bound(z + c + pad, 2);
    for (let k = bottom; k <= top; k++) {
      const dz = ((k * step + origin[2] - z) / c) ** 2;
      for (let j = t; j <= u; j++) {
        const yz = dz + ((j * step + origin[1] - y) / b) ** 2;
        for (let i = l; i <= r; i++) {
          const index = i + j * n + k * n * n;
          const distance = (1 - Math.sqrt(yz + ((i * step + origin[0] - x) / a) ** 2)) * Math.min(a, b, c);
          const previous = grid.field[index]!, overlap = Math.max(0, smoothing - Math.abs(distance - previous));
          grid.field[index] = Math.max(previous, distance) + overlap * overlap / (4 * smoothing);
        }
      }
    }
  }
  muscle(-55, 0, 207, 136, 61, 65);
  muscle(62, 0, 205, 107, 69, 80, 26);
  muscle(-130, 0, 206, 77, 71, 72, 19);
  muscle(136, 0, 222, 68, 68, 84, 20);
  muscle(168, 0, 265, 53, 49, 69, 24);
  muscle(203, 0, 305, dog ? 60 : 60, dog ? 51 : 59, 51, 14);
  muscle(221, 0, 287, 46, 51, 41, 10);
  muscle(252, 0, 289, dog ? 51 : 17, dog ? 31 : 20, dog ? 23 : 20, 11);
  muscle(dog ? 267 : 245, 0, dog ? 265 : 264, dog ? 30 : 23, 26, 12, 6);
  for (const k of [-1, 1]) {
    muscle(249, k * 15, 279, 23, 19, 17, 6);
    muscle(125, k * 43, 198, 36, 29, 70, 15);
    muscle(113, k * 43, 141, 26, 22, 43, 12);
    muscle(123, k * 43, 92, 18, 17, 51, 8);
    muscle(129, k * 43, 46, 14, 14, 36);
    muscle(-144, k * 44, 187, 46, 36, 78, 21);
    muscle(-116, k * 44, 141, 36, 27, 47, 10);
    for (let i = 0; i <= 8; i++) muscle(-120 - 7 * i, k * 44, 135 - 7.4 * i, 24 - i, 21 - i, 26 - i, 4);
    muscle(-174, k * 44, 70, 16, 15, 24);
    muscle(-164, k * 44, 44, 14, 13, 37);
    for (const x of [-154, 135]) {
      muscle(x, k * 44, 15, 24, 18, 14, 5);
      for (const toe of [-1, 0, 1]) muscle(x + 16 - Math.abs(toe) * 3, k * 44 + toe * 9, 10, 12, 6, 9, 2.5);
    }
  }
  grid.update();
  const geom = new BufferGeometry(), count = grid.geometry.drawRange.count;
  const positions = grid.geometry.getAttribute("position"), normals = grid.geometry.getAttribute("normal"), colors: number[] = [];
  const indices = grid.geometry.index?.array.subarray(0, count);
  let size = indices ? 0 : count;
  if (indices) {
    for (const value of indices) size = Math.max(size, value + 1);
    geom.setIndex(Array.from(indices));
  }
  geom.setAttribute("position", new Float32BufferAttribute(positions.array.slice(0, 3 * size), 3));
  geom.setAttribute("normal", new Float32BufferAttribute(normals.array.slice(0, 3 * size), 3));
  geom.scale(n * step / 2, n * step / 2, n * step / 2).translate(...origin.map((v) => v + n * step / 2) as Point);
  const pos = geom.getAttribute("position");
  // Mechones cortos a contrapelo de la silueta. Los vértices de raíz y punta se deforman con la piel.
  const normalsAt = geom.getAttribute("normal"), random = seed(94), v = new Vector3(), normal = new Vector3();
  const positionsWithHair = Array.from(pos.array), directions = Array.from(normalsAt.array), triangles = Array.from(geom.index?.array ?? []);
  const flow = new Vector3(), width = new Vector3();
  if (triangles.length) {
    for (let i = 0; i < size; i++) {
      v.fromBufferAttribute(pos, i);
      if (v.z < 33 || (v.x > 231 && v.z > 260)) continue;
      normal.fromBufferAttribute(normalsAt, i).normalize();
      const ruff = (v.x > 90 && v.x < 174 && v.z > 160) || (v.x < -109 && v.z > 120);
      const l = (dog ? (ruff ? 24 : 14) : 8) * (0.46 + random() * 0.79);
      flow.set(v.x > 171 || v.z > 171 ? -1 : 0.18, random() * 0.33 - 0.16, -0.5 - random() * 0.5);
      flow.addScaledVector(normal, -flow.dot(normal)).normalize();
      width.crossVectors(normal, flow).normalize().multiplyScalar(l * 0.13);
      const start = positionsWithHair.length / 3;
      const shade = coat(v.x, v.y, v.z, dog).multiplyScalar(0.67 + random() * 0.68);
      for (const k of [-1, 1, 0]) {
        v.clone().addScaledVector(width, k).addScaledVector(normal, k ? -0.65 : l * 0.29).addScaledVector(flow, k ? 0 : l).toArray(positionsWithHair, positionsWithHair.length);
        normal.toArray(directions, directions.length);
        shade.toArray(colors, colors.length);
      }
      triangles.push(start, start + 1, start + 2);
    }
    geom.setIndex(triangles);
    geom.setAttribute("position", new Float32BufferAttribute(positionsWithHair, 3));
    geom.setAttribute("normal", new Float32BufferAttribute(directions, 3));
  }
  for (let i = 0; i < size; i++) coat(pos.getX(i), pos.getY(i), pos.getZ(i), dog).toArray(colors, i * 3);
  geom.setAttribute("color", new Float32BufferAttribute(colors, 3));
  grid.geometry.dispose();
  return geom;
}

export function pet(dog: boolean, trash: Resource[]) {
  const group = new Group(), bones: Bone[] = [], base = new Bone(), rng = seed(915);
  group.scale.setScalar(dog ? 1.52 : 1);
  const joint = (x: number, y: number, z: number, parent = base): Joint => {
    const bone = new Bone(), home = new Vector3(x, y, z);
    bone.position.copy(home);
    parent.add(bone);
    return { index: bones.push(bone) - 1, bone, home };
  };
  const hips = joint(-142, 0, 205), chest = joint(98, 0, 213), neck = joint(165, 0, 253), head = joint(185, 0, 283, neck.bone);
  head.bone.position.sub(neck.home);
  const legs = [-1, 1].flatMap((sign) => [true, false].map((front) => {
    const x = front ? 125 : -142, y = 44 * sign;
    return { sign, front, upper: joint(x, y, 170), knee: joint(front ? 113 : -116, y, 124), heel: joint(front ? 126 : -171, y, 61), paw: joint(front ? 135 : -154, y, 14) };
  }));
  const fur = new MeshStandardMaterial({ vertexColors: true, roughness: 0.92 });
  const g = skin(dog, fur), pos = g.getAttribute("position"), ids: number[] = [], weights: number[] = [];
  // Fundir la cintura escapular con el lomo evita cortes al echar las ancas atrás.
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), y = pos.getY(i), z = pos.getZ(i);
    const leg = legs.find((l) => l.sign === Math.sign(y || 1) && l.front === (x > 0))!;
    const limb = (1 - smoothstep(z, 122, 229)) * smoothstep(Math.abs(x), 30, 95) * (z < 120 ? 1 : smoothstep(Math.abs(y), 7, 45));
    const toes = 1 - smoothstep(z, 21, 47), ankle = smoothstep(z, 21, 47) - smoothstep(z, 62, 104);
    const knee = smoothstep(z, 62, 104) - smoothstep(z, 119, 172);
    const skull = smoothstep(x + z * 0.38, 250, 293), throat = smoothstep(x + z * 0.38, 215, 250) - skull;
    const ribs = smoothstep(x, -109, 69);
    const entries = [
      [leg.paw, toes * limb], [leg.heel, ankle * limb], [leg.knee, knee * limb], [leg.upper, (1 - toes - knee - ankle) * limb],
      [head, skull * (1 - limb)], [neck, throat * (1 - limb)], [chest, (1 - skull - throat) * ribs * (1 - limb)], [hips, (1 - ribs) * (1 - limb)],
    ] as const;
    const active = entries.filter(([, w]) => w > 0.0001).sort((a, b) => b[1] - a[1]).slice(0, 4);
    const total = active.reduce((sum, [, v]) => sum + v, 0);
    for (let k = 0; k < 4; k++) {
      ids.push(active[k]?.[0].index ?? 0);
      weights.push((active[k]?.[1] ?? 0) / total);
    }
  }
  g.setAttribute("skinIndex", new Uint16BufferAttribute(ids, 4));
  g.setAttribute("skinWeight", new Float32BufferAttribute(weights, 4));
  const body = new SkinnedMesh(g, fur);
  body.add(base);
  group.add(body);
  body.bind(new Skeleton(bones));
  body.frustumCulled = false;
  body.castShadow = body.receiveShadow = true;
  trash.push(g, fur, body.skeleton);
  const face = new Group();
  face.position.copy(head.home).negate();
  head.bone.add(face);

  const materials = new Map<string, MeshStandardMaterial>();
  function attach(parent: Object3D, shape: BufferGeometry, shade: string, gloss = 0.81) {
    let m = materials.get(shade);
    if (!m) {
      m = new MeshStandardMaterial({ color: shade, side: DoubleSide, roughness: gloss });
      materials.set(shade, m);
      trash.push(m);
    }
    const o = new Mesh(shape, m);
    o.castShadow = o.receiveShadow = true;
    parent.add(o);
    trash.push(shape);
    return o;
  }
  const oval = (x: number, y: number, z: number, a: number, b: number, c: number, color: string, gloss = 0.81) => {
    const m = attach(face, new SphereGeometry(1, 24, 16).scale(a, b, c), color, gloss);
    m.position.set(x, y, z);
    return m;
  };
  const line = (path: Point[], width: number, color: string) => attach(face, new TubeGeometry(new CatmullRomCurve3(path.map((p) => new Vector3(...p))), 12, width, 6), color);
  const nose = dog ? 302 : 268, ink = "#241b21", cream = "#f7e9d6";
  oval(nose, 0, 290, dog ? 8 : 4.4, dog ? 15 : 8, dog ? 10 : 5, dog ? ink : "#b66560", 0.34);
  line([[nose, 0, 288], [nose - 1, 0, 279], [nose - 6, 0, 274]], 0.95, ink);
  const eyes: Mesh[] = [], ears: Mesh[] = [];
  for (const side of [-1, 1]) {
    const eye = new Group();
    if (!dog) {
      oval(252, side * 13, 280, 19, 17, 13.7, cream);
      line([[268, 0, 280], [264, 9 * side, 274], [260, 17 * side, 275]], 0.86, "#5b4037");
    } else {
      line([[286, side * 22, 273], [268, side * 27, 273], [247, side * 35, 281]], 1.9, "#301d1d");
    }
    eye.position.set(dog ? 250 : 248, side * 29, 310);
    eye.rotation.z = side * 0.52;
    face.add(eye);
    const pupil = (x: number, y: number, z: number, color: string, at: Point) => {
      const part = attach(eye, new SphereGeometry(1, 28, 20).scale(x, y, z), color, 0.18);
      part.position.set(...at);
      eyes.push(part);
    };
    pupil(7.4, 12, 10.8, ink, [0, 0, 0]);
    pupil(6, 10, 9, dog ? "#976432" : "#8ba76e", [2, 0, -0.4]);
    pupil(4, dog ? 6.4 : 3.8, 8, "#100e12", [5, 0, 0]);
    pupil(1.6, 1.65, 1.8, "#ffffff", [8.2, 2, 4]);
    oval(nose + (dog ? 6 : 3), side * (dog ? 8 : 4.4), 291, 1.4, dog ? 3 : 1.2, 1.6, "#28171a");
    line([[nose - 5, 0, 274], [nose - 13, 13 * side, 272], [dog ? 254 : 245, side * 25, 275]], 1.15, "#462d26");
    const shell = new BufferGeometry(), pts = [], colors: number[] = [], faces = [];
    for (let i = 0; i <= 14; i++) {
      const t = i / 14, radius = (dog ? 32 : 26) * (1 - t ** 1.45) + 1.7;
      for (let j = 0; j < 28; j++) {
        const a = tau * j / 28, inner = Math.cos(a);
        pts.push(10 * inner * (1 - t) - 10 * t - Math.max(0, inner) ** 5 * 16 * (1 - t) ** 0.65 + (dog ? 32 * t ** 4 : 0),
          side * (t * (dog ? 29 : 15) + Math.sin(a) * radius), (dog ? 74 : 63) * t - (dog ? 56 * t ** 4 : 0));
        new Color(inner > 0.55 && i < 13 ? dog ? "#624238" : "#c27e6d" : dog ? "#292328" : "#ae5b2d").toArray(colors, pts.length - 3);
        const at = i * 28 + j, next = i * 28 + (j + 1) % 28;
        if (i) faces.push(at - 28, next - 28, at, at, next - 28, next);
        if (i === 14 && j > 1) faces.push(i * 28, at - 1, at);
      }
    }
    shell.setAttribute("position", new Float32BufferAttribute(pts, 3));
    shell.setAttribute("color", new Float32BufferAttribute(colors, 3));
    shell.setIndex(faces);
    shell.computeVertexNormals();
    const ear = new Mesh(shell, fur);
    ear.position.set(192, 30 * side, 323);
    ear.castShadow = ear.receiveShadow = true;
    face.add(ear);
    trash.push(shell);
    ears.push(ear);
    for (let j = 0; j < (dog ? 4 : 11); j++) {
      const z = 273 + rng() * 14, l = (dog ? 44 : 79) * (0.6 + rng() * 0.55);
      line([[256, 27 * side, z], [265, (32 + l * 0.4) * side, z + rng() * 11 - 4], [239 + rng() * 31, (28 + l) * side, z + rng() * 29 - 24]], dog ? 0.38 : 0.29, cream);
    }
  }
  const tongue = dog ? oval(285, 0, 262, 14, 10, 6, "#b35f68") : null;
  // Cola cónica continua: cada aro gira alrededor del anterior.
  const tail = Array.from({ length: 15 }, () => new Bone());
  const tailG = new BufferGeometry(), tailV = [], tailC: number[] = [], tailF = [], tailJ = [], tailW = [];
  for (const [i, part] of tail.entries()) {
    if (i) {
      tail[i - 1]!.add(part);
      part.position.z = 21;
    } else {
      hips.bone.add(part);
      part.position.set(-47, 0, 20);
    }
    for (let j = 0; j < 18; j++) {
      const a = tau * j / 18, r = i === 14 ? 0.4 : dog ? 16 + 15 * Math.sin(i * 0.28) : 13 - i * 0.47;
      tailV.push(-189 + r * Math.cos(a), r * Math.sin(a), 225 + i * 21);
      const shade = dog ? (i > 10 ? cream : "#232329") : (i % 3 ? "#c27a44" : "#693a27");
      new Color(shade).multiplyScalar(0.7 + rng() * 0.45).toArray(tailC, tailV.length - 3);
      const p = i * 18 + j, q = i * 18 + (j + 1) % 18;
      if (i) tailF.push(p - 18, q - 18, p, p, q - 18, q);
      tailJ.push(i, Math.min(14, i + 1), 0, 0);
      tailW.push(0.7, 0.3, 0, 0);
    }
  }
  tailG.setAttribute("position", new Float32BufferAttribute(tailV, 3));
  tailG.setAttribute("color", new Float32BufferAttribute(tailC, 3));
  tailG.setAttribute("skinIndex", new Uint16BufferAttribute(tailJ, 4));
  tailG.setAttribute("skinWeight", new Float32BufferAttribute(tailW, 4));
  tailG.setIndex(tailF);
  tailG.computeVertexNormals();
  const plume = new SkinnedMesh(tailG, fur);
  group.add(plume);
  body.updateMatrixWorld(true);
  plume.bind(new Skeleton(tail));
  plume.castShadow = true;
  plume.frustumCulled = false;
  trash.push(tailG, plume.skeleton);

  /** Marcha diagonal. La fase se mide en milímetros recorridos para mantener el apoyo. */
  function pose(t: number, stride: number, walking: number, sit: number, looking: number, gesture: number) {
    const breath = Math.sin(t * (dog ? 3.3 : 2.05)), sway = Math.sin(stride * 2) * walking;
    hips.bone.position.z = 205 - sit * 126 + sway * 3;
    hips.bone.rotation.y = -sit * 0.39;
    chest.bone.position.z = 213 + breath * 2.5 - sway * 3 - sit * 12;
    chest.bone.scale.y = 1 + breath * 0.018;
    neck.bone.position.z = 253 + breath * 1.7 - sway * 2 - sit * 6;
    head.bone.rotation.set(0.07 * Math.sin(t * 1.9), 0.08 * Math.sin(t * 1.14) + (dog ? 0 : gesture * 0.57), looking + 0.1 * Math.sin(0.93 * t), "ZYX");
    for (const l of legs) {
      const phase = stride + (l.sign < 0 ? Math.PI : 0) + (l.front ? 0 : Math.PI + 0.43);
      const u = (phase / tau % 1 + 1) % 1;
      const reach = 68 * walking, lift = u < 0.5 ? 0 : Math.sin((u - 0.5) * tau) * 43 * walking;
      const swing = reach * (u < 0.5 ? 1 - 4 * u : -Math.cos(tau * (u - 0.5)));
      const lick = !dog && l.front && l.sign === -1 ? gesture : 0;
      const set = (j: Joint, dx: number, dz: number) => j.bone.position.copy(j.home).add(new Vector3(dx, 0, dz));
      set(l.paw, swing + (l.front ? 21 : 86) * sit + lick * 37, lift + lick * 158);
      set(l.heel, swing * 0.94 + (l.front ? 11 : 32) * sit + lick * 10, lift * 0.7 - (l.front ? 0 : 40) * sit + lick * 114);
      set(l.knee, swing * 0.6 + (l.front ? 1 : 13) * sit - lift * (l.front ? 1 : -1), lift * 0.29 - (l.front ? 3 : 78) * sit + lick * 56);
      set(l.upper, swing * 0.22, (l.front ? -7 : -92) * sit);
    }
    for (const [i, joint] of tail.entries()) {
      joint.rotation.y = i === 0 ? -1.94 - sit * 0.43 : dog ? 0.013 * i : 0.085 + 0.082 * Math.sin(i * 0.37 + t * 1.6);
      joint.rotation.x = i === 0 ? 0.17 * Math.sin(t * 1.5) + sit * 0.6 : 0.025 * Math.cos(i + t) + (dog ? (gesture * 0.113 + 0.015) * Math.sin(t * 9 - i * 0.24) : 0.05);
    }
    const blink = Math.max(0.045, Math.min(1, Math.abs(t % 4.59 - 3.3) * 9));
    for (const eye of eyes) eye.scale.z = blink;
    ears[0]!.rotation.x = Math.max(0, Math.cos(t * 2.6)) ** 19 * 0.23;
    if (tongue) tongue.position.z = 262 - 5 * gesture + 1.8 * breath;
  }
  pose(0, 0, 0, 0, 0, 0);
  return { group, pose };
}
