/** Recorrido laminado: lectura del binario A3DG y dibujo con una caja por segmento. */
import { BufferAttribute, Color, DoubleSide, GLSL3, InstancedBufferAttribute, InstancedBufferGeometry, InstancedInterleavedBuffer, InterleavedBufferAttribute, Mesh, ShaderMaterial, Vector3 } from "three";

export interface Toolpath {
  segments: number;
  layers: [z: number, start: number, count: number][];
  types: string[];
  data: Float32Array;
  kinds: Uint8Array;
}

export function decodeToolpath(buffer: ArrayBuffer): Toolpath {
  const view = new DataView(buffer);
  if (buffer.byteLength < 12 || view.getUint32(0, false) !== 0x41334447) throw new Error("Recorrido no válido");
  const size = view.getUint32(8, true);
  const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 12, size)));
  const at = 12 + size;
  return { segments: head.segments, layers: head.layers, types: head.types, data: new Float32Array(buffer, at, head.segments * 8), kinds: new Uint8Array(buffer, at + head.segments * 32, head.segments) };
}

/** Colores por tipo de línea. El naranja queda libre: es el del agente. */
export const COLORS: Record<string, string> = {
  other: "#8a949b", outer_wall: "#e2b93b", inner_wall: "#6fae7a", overhang: "#4b63d1", infill: "#b0453c", solid_infill: "#8f5bb5",
  top: "#d9674f", bottom: "#4f8fb8", bridge: "#5a86d6", support: "#5fb7a8", skirt: "#77838b",
};

const vertexShader = /* glsl */ `
in vec3 corner; in vec4 a; in vec4 b; in float kind;
uniform vec3 palette[11]; uniform int from; uniform int last; uniform float part; uniform vec3 key;
flat out vec3 vColor; out float vLight;
void main() {
  vec3 start = a.xyz, end = vec3(a.w, b.xy); float w = b.z, h = b.w;
  if (gl_InstanceID == last) end = mix(start, end, part);
  vec3 dir = end - start; float len = length(dir); dir = len > 1e-6 ? dir / len : vec3(1., 0., 0.);
  vec3 side = normalize(vec3(-dir.y, dir.x, 1e-6));
  vec3 p = mix(start, end, corner.x) + side * corner.y * w * .5 + vec3(0., 0., (corner.z - 1.) * h * .5);
  vec3 n = normalize(side * corner.y + vec3(0., 0., corner.z));
  vColor = palette[int(kind + .5)];
  vLight = .52 + .48 * max(dot(n, key), 0.) + .12 * n.z;
  gl_Position = gl_InstanceID < from ? vec4(2., 2., 2., 1.) : projectionMatrix * modelViewMatrix * vec4(p, 1.);
}`;
const fragmentShader = /* glsl */ `
flat in vec3 vColor; in float vLight; out vec4 color;
void main() { color = vec4(vColor * vLight, 1.); color = linearToOutputTexel(color); }`;

export function toolpathMesh(path: Toolpath): { mesh: Mesh; show(layer: number, only: boolean): void; /** Los primeros `skip` no se dibujan; el que sigue a `done` va a medias. */ part(skip: number, done: number, part: number): void; dispose(): void } {
  const geometry = new InstancedBufferGeometry();
  // Sección en rombo: cuatro caras laterales bastan para que un cordón parezca redondeado.
  const corners: number[] = [];
  for (const x of [0, 1]) for (const [y, z] of [[1, 0], [0, 1], [-1, 0], [0, -1]]) corners.push(x, y!, z!);
  geometry.setAttribute("corner", new BufferAttribute(new Float32Array(corners), 3));
  const index: number[] = [];
  for (let i = 0; i < 4; i++) { const j = (i + 1) % 4; index.push(i, j, 4 + i, j, 4 + j, 4 + i); }
  geometry.setIndex([...index, 0, 2, 1, 0, 3, 2, 4, 5, 6, 4, 6, 7]);
  const shared = new InstancedInterleavedBuffer(path.data, 8);
  geometry.setAttribute("a", new InterleavedBufferAttribute(shared, 4, 0));
  geometry.setAttribute("b", new InterleavedBufferAttribute(shared, 4, 4));
  geometry.setAttribute("kind", new InstancedBufferAttribute(path.kinds, 1));
  const material = new ShaderMaterial({
    glslVersion: GLSL3, vertexShader, fragmentShader, side: DoubleSide,
    uniforms: { palette: { value: path.types.map((k) => new Color(COLORS[k] ?? COLORS.other)) }, from: { value: 0 }, last: { value: -1 }, part: { value: 1 }, key: { value: new Vector3(0.35, -0.55, 0.76).normalize() } },
  });
  const mesh = new Mesh(geometry, material);
  mesh.frustumCulled = false;
  return {
    mesh,
    show(layer, only) {
      const [, start, count] = path.layers[layer] ?? [0, 0, 0];
      geometry.instanceCount = start + count;
      material.uniforms.from!.value = only ? start : 0;
    },
    part(skip, done, part) {
      geometry.instanceCount = done + (part > 0 ? 1 : 0);
      material.uniforms.from!.value = skip;
      material.uniforms.last!.value = done;
      material.uniforms.part!.value = part;
    },
    dispose() { geometry.dispose(); material.dispose(); },
  };
}
