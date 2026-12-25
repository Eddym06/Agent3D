/** Figura de estudio original. Patrones por secciones elípticas, en mm. Frente en +X. */
import {
  Bone, BufferGeometry, CatmullRomCurve3, Color, DoubleSide, Float32BufferAttribute, Group, Mesh, MeshStandardMaterial,
  Object3D, SphereGeometry, TubeGeometry, Vector3,
} from "three";
type Pt = [number, number, number];
type Ring = [height: number, depth: number, width: number, center?: number];
type Resource = { dispose(): void };

export function gardener(trash: Resource[]) {
  const group = new Group(), hips = new Bone(), ribs = new Bone(), head = new Bone();
  hips.position.z = 890;
  ribs.position.z = 146;
  head.position.z = 387;
  group.add(hips);
  hips.add(ribs);
  ribs.add(head);
  const skin = "#ab6343", hair = "#321e1c", linen = "#e7d6ab", blue = "#2c5661", seam = "#628083", boot = "#754334";
  const fabric = new MeshStandardMaterial({ vertexColors: true, roughness: 0.81, side: DoubleSide });
  trash.push(fabric);
  function sew(at: Object3D, g: BufferGeometry, shade: string) {
    const mesh = new Mesh(g, fabric), p = g.getAttribute("position"), colors: number[] = [];
    const dye = new Color(shade);
    for (let i = 0; i < p.count; i++) {
      const fold = Math.sin(p.getZ(i) * 0.24 + p.getY(i) * 0.023);
      const effect = shade === blue || shade === linen ? 0.9 + fold * 0.095 : 1;
      dye.clone().multiplyScalar(effect).toArray(colors, 3 * i);
    }
    g.setAttribute("color", new Float32BufferAttribute(colors, 3));
    mesh.castShadow = mesh.receiveShadow = true;
    trash.push(g);
    at.add(mesh);
    return mesh;
  }
  const form = (parent: Object3D, shade: string, rings: Ring[], x = 0, y = 0) => {
    const g = new BufferGeometry(), vertices = [], triangles = [];
    for (const [i, [z, a, b, center = 0]] of rings.entries()) {
      for (let j = 0; j < 36; j++) {
        const angle = j * Math.PI / 18;
        vertices.push(x + center + Math.cos(angle) * a, y + Math.sin(angle) * b, z);
        const p = i * 36 + j, q = i * 36 + (j + 1) % 36;
        if (i) triangles.push(p - 36, q - 36, p, p, q - 36, q);
      }
    }
    g.setAttribute("position", new Float32BufferAttribute(vertices, 3));
    g.setIndex(triangles);
    g.computeVertexNormals();
    return sew(parent, g, shade);
  };
  const round = (part: Object3D, shade: string, x: number, y: number, z: number, a: number, b: number, c: number) =>
    sew(part, new SphereGeometry(1, 24, 18).scale(a, b, c).translate(x, y, z), shade);
  const curve = (at: Object3D, shade: string, size: number, p: Pt[]) => sew(at, new TubeGeometry(new CatmullRomCurve3(p.map((v) => new Vector3(...v))), 20, size, 8), shade);

  form(hips, blue, [[-116, 10, 110], [-90, 99, 168], [-18, 128, 194], [74, 121, 172], [132, 107, 147]]);
  form(ribs, linen, [[-42, 110, 151], [75, 102, 146], [149, 115, 173, 7], [236, 102, 192], [302, 72, 153], [326, 58, 72]]);
  form(ribs, blue, [[-118, 119, 182], [0, 115, 164], [114, 121, 162, 9], [193, 124, 156, 12], [201, 122, 154, 12]]);
  form(ribs, seam, [[-18, 119, 167], [0, 117, 168]]);
  form(ribs, skin, [[304, 54, 53], [374, 49, 48], [404, 54, 58]]);
  form(head, skin, [[0, 16, 28, 48], [12, 45, 46, 30], [34, 68, 62, 15], [72, 86, 73, 7], [98, 89, 76, 4], [146, 95, 80], [194, 89, 75], [227, 64, 66], [244, 12, 9]]);
  form(head, hair, [[23, 46, 76, -51], [93, 79, 90, -29], [155, 97, 88, -8], [208, 92, 84], [240, 63, 58], [246, 1, 1]]);
  round(head, hair, -108, 0, 113, 70, 80, 77);
  form(head, skin, [[59, 7, 12, 92], [65, 14, 14, 94], [75, 13, 11, 94], [113, 6, 8, 89]]);
  curve(head, "#743531", 3, [[80, -22, 48], [88, 0, 43], [80, 22, 48]]);
  curve(head, "#bf7058", 3.5, [[82, -13, 40], [85, 0, 39], [82, 13, 40]]);
  form(head, "#d9a85b", [[139, 102, 92], [137, 197, 188], [142, 200, 191], [151, 141, 134], [153, 111, 104], [208, 99, 95], [225, 89, 88], [246, 67, 63], [250, 1, 1]]);
  form(head, "#9f4027", [[154, 112, 105], [178, 108, 102]]);
  for (const height of [145, 149, 196, 204]) form(head, "#b48345", [[height, 104, 99], [height + 2, 104, 99]]);
  const limbs = [-1, 1].map((s) => {
    round(head, skin, -1, s * 74, 79, 16, 13, 26);
    round(head, "#efbd66", 1, s * 83, 56, 7, 6, 9);
    round(head, "#f3e4cf", 86, s * 34, 97, 5.3, 12, 6.5);
    round(head, "#351e19", 91, s * 33, 97, 3, 5, 6);
    round(head, "#fffbea", 94, s * 34, 99, 1.6, 1.8, 1.8);
    curve(head, hair, 2.9, [[89, s * 18, 116], [86, s * 34, 120], [78, s * 50, 115]]);
    curve(head, hair, 3.1, [[90, s * 21, 98], [91, s * 33, 103], [86, s * 49, 101]]);
    curve(head, hair, 14, [[68, s * 53, 178], [18, s * 78, 142], [-9, s * 79, 105], [-65, s * 76, 62]]);
    curve(ribs, blue, 21, [[109, s * 92, 171], [90, s * 101, 256], [10, s * 110, 315], [-70, s * 93, 258], [-105, s * 90, 111]]);
    round(ribs, "#e0ab61", 117, s * 92, 189, 7, 13, 13);
    const leg = new Bone(), shin = new Bone(), foot = new Bone(), arm = new Bone(), elbow = new Bone();
    hips.add(leg);
    leg.position.y = s * 97;
    leg.add(shin);
    shin.position.z = -404;
    shin.add(foot);
    foot.position.z = -396;
    form(leg, blue, [[-453, 48, 52], [-416, 69, 67, 6], [-353, 68, 69], [-191, 83, 83], [-99, 107, 89], [14, 99, 92], [47, 71, 66]]);
    form(shin, blue, [[-342, 62, 65], [-315, 68, 70], [-289, 64, 56], [-250, 67, 58], [-134, 79, 68, -7], [-43, 70, 68], [28, 66, 65], [50, 54, 52]]);
    form(shin, seam, [[-358, 70, 70], [-330, 69, 72]]);
    form(foot, boot, [[-78, 129, 60, 40], [-50, 132, 62, 41], [-30, 125, 62, 34], [-9, 72, 57], [96, 64, 61]]);
    form(foot, "#382423", [[-90, 128, 62, 40], [-75, 134, 65, 40], [-68, 128, 65, 40]]);
    for (let i = 0; i < 4; i++) curve(foot, "#d2ac74", 3.1, [[57, -38, i * 12], [74 - i * 2, 0, 7 + i * 12], [54, 37, 12 + i * 12]]);
    ribs.add(arm);
    arm.position.set(0, s * 184, 259);
    arm.rotation.x = s * 0.15;
    arm.add(elbow);
    elbow.position.z = -295;
    form(arm, linen, [[-306, 49, 52], [-237, 56, 63], [-202, 70, 67], [-184, 69, 64], [-168, 60, 61], [-70, 76, 72], [33, 66, 58], [54, 19, 20]]);
    form(arm, "#eadab9", [[-239, 69, 67], [-220, 71, 71], [-191, 69, 68]]);
    form(elbow, skin, [[-265, 29, 22], [-200, 32, 27], [-73, 50, 42], [29, 45, 43], [72, 35, 35]]);
    round(elbow, skin, 0, 0, -284, 42, 25, 60);
    for (let i = 0; i < 4; i++) curve(elbow, skin, 8.3, [[i * 17 - 26, 0, -300], [i * 18 - 26, 0, -351 + i * 4], [i * 18 - 26, -17 * s, -370 + Math.abs(i - 1) * 6]]);
    curve(elbow, skin, 12, [[24, 0, -257], [44, -s * 7, -281], [48, -s * 19, -313]]);
    return { s, leg, shin, foot, arm, elbow };
  });
  curve(ribs, seam, 3.5, [[120, -68, 142], [132, -53, 68], [136, 0, 44], [132, 53, 68], [120, 68, 142]]);
  curve(ribs, "#d0b188", 2, [[120, -68, 142], [133, 0, 143], [120, 68, 142]]);
  function pose(t: number, stride: number, walk: number, _sit: number, look: number, greet: number) {
    // El pie de apoyo determina la altura de la cadera durante la zancada.
    const near = Math.min(1, Math.abs(Math.sin(stride)));
    hips.position.z = 890 - walk * (50 * near ** 2 + 4);
    ribs.rotation.y = 0.021 * Math.sin(2 * t) + 0.08 * walk;
    ribs.rotation.z = 0.078 * walk * Math.sin(stride);
    head.rotation.z = look * 0.78 + 0.07 * Math.sin(t);
    head.rotation.y = 0.15 + 0.08 * Math.sin(t * 1.4);
    for (const { s, leg, shin, foot, arm, elbow } of limbs) {
      const swing = s * Math.sin(stride) * walk, wave = s < 0 ? greet : 0;
      shin.rotation.y = walk * (0.15 + 0.71 * Math.max(0, Math.cos(stride) * s));
      leg.rotation.y = -0.38 * swing - 0.5 * shin.rotation.y;
      foot.rotation.y = -leg.rotation.y - shin.rotation.y;
      arm.rotation.y = 0.34 * swing - 0.08 - 0.74 * wave;
      arm.rotation.x = s * (0.15 + wave * 0.85);
      elbow.rotation.y = -0.2 - wave * 1.87;
      elbow.rotation.x = wave * (0.44 + 0.4 * Math.cos(6 * t));
    }
  }
  return { group, pose };
}
