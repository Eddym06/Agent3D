/** Piel de la mano: color, pliegues, uñas y luz que se cuela por debajo. Todo se calcula en el sombreador; no hay texturas. */
import { type Color, DoubleSide, MeshStandardMaterial, ShaderChunk } from "three";

/** `photo` es para la demo, cuyo revelado apaga los colores; con el del visor ese mismo tono saldría anaranjado. */
export const SKIN = { photo: "#c98d6d", photoDark: "#b87c5e", light: "#d0a28a", dark: "#ba8b74" };

const NOISE = `
float handHash(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float handNoise(vec3 x) {
  vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(handHash(i), handHash(i + vec3(1, 0, 0)), f.x), mix(handHash(i + vec3(0, 1, 0)), handHash(i + vec3(1, 1, 0)), f.x), f.y),
    mix(mix(handHash(i + vec3(0, 0, 1)), handHash(i + vec3(1, 0, 1)), f.x), mix(handHash(i + vec3(0, 1, 1)), handHash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
// Surco: 1 en su centro y 0 a \`w\` mm.
float groove(float d, float w) { d /= w; return exp(-d * d * 2.2); }
// Distancia a un arco dado por tres puntos (Bézier muestreada): las líneas de la palma.
float handArc(vec2 p, vec2 a, vec2 b, vec2 c) {
  float best = 1e3;
  vec2 old = a;
  for (int i = 1; i <= 8; i++) {
    float t = float(i) / 8.0; vec2 q = mix(mix(a, b, t), mix(b, c, t), t), e = q - old;
    best = min(best, length(p - old - e * clamp(dot(p - old, e) / dot(e, e), 0.0, 1.0)));
    old = q;
  }
  return best;
}
/** Altura de la piel en mm: pliegues de las articulaciones, líneas de la palma, poro y venas del dorso. */
float skinHeight(vec3 p, vec4 k, out float crease) {
  float back = smoothstep(0.1, 0.6, k.z), front = smoothstep(-0.05, -0.55, k.z), wave = (handNoise(p * 0.55) - 0.5) * 1.5;
  float c = 0.0;
  // Por la palma, dos pliegues limpios en la articulación media y uno en la última.
  c += front * (groove(k.x - 1.1 + wave * 0.5, 0.75) + 0.8 * groove(k.x + 1.5 + wave * 0.4, 0.6) + groove(k.y + wave * 0.5, 0.75));
  // Por el dorso, arrugas cortas y desordenadas que se abren al doblar el dedo.
  float across = 1.0 - smoothstep(0.35, 0.85, abs(k.w));
  c += back * across * (0.75 * groove(k.x + wave * 1.3, 0.65) + 0.6 * groove(k.x - 2.2 + wave * 1.6, 0.55) + 0.6 * groove(k.x + 2.3 - wave * 1.4, 0.55) + 0.4 * groove(k.x - 4.2 + wave, 0.5) + 0.4 * groove(k.x + 4.4 + wave, 0.5));
  c += back * across * (0.55 * groove(k.y + wave, 0.5) + 0.4 * groove(k.y - 1.7 - wave, 0.45) + 0.4 * groove(k.y + 1.8 + wave, 0.45));
  float palm = step(k.x, -60.0) * smoothstep(-4.0, -12.0, p.z);
  c += palm * (groove(handArc(p.xy, vec2(-33.0, 72.0), vec2(-6.0, 62.0), vec2(-9.0, 16.0)), 0.9) + 0.8 * groove(handArc(p.xy, vec2(-34.0, 71.0), vec2(0.0, 62.0), vec2(27.0, 42.0)), 0.8)
    + 0.9 * groove(handArc(p.xy, vec2(36.0, 63.0), vec2(8.0, 62.0), vec2(-12.0, 84.0)), 0.85));
  crease = clamp(c, 0.0, 1.0);
  float pore = handNoise(p * vec3(2.3, 1.9, 2.3)) * 0.6 + handNoise(p * vec3(4.7, 4.1, 4.7)) * 0.4;
  float top = step(k.x, -60.0) * smoothstep(3.0, 9.0, p.z);
  float tendons = top * smoothstep(18.0, 45.0, p.y) * (1.0 - smoothstep(62.0, 78.0, p.y)) * (0.5 + 0.5 * cos(p.x * 0.305 + 1.5)) * 0.5;
  return -0.24 * crease + 0.05 * pore + 0.12 * handNoise(p * 0.45) + tendons;
}`;

/** `whole`: la muñeca sigue bajo una manga en vez de desvanecerse. */
export function skin(whole = false): MeshStandardMaterial {
  const m = new MeshStandardMaterial({ color: SKIN.photo, roughness: 0.52, metalness: 0, transparent: true, depthWrite: false });
  m.onBeforeCompile = (s) => {
    s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nattribute vec4 nail; attribute vec4 fold; varying vec4 vNail; varying vec4 vFold; varying vec3 vRest;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvNail = nail; vFold = fold; vRest = position;");
    s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>\nvarying vec4 vNail; varying vec4 vFold; varying vec3 vRest;\n${NOISE}`)
      .replace("#include <color_fragment>", `#include <color_fragment>
${whole ? "" : "// La muñeca se desvanece: no hay brazo.\ndiffuseColor.a *= smoothstep(-66.0, -14.0, vRest.y);"}
// Uña: un rectángulo de esquinas redondas sobre el dorso de la última falange.
vec2 nailAt = vec2(vNail.x / 0.72, vNail.y / 0.8);
float nailR = 0.62;
vec2 nailQ = abs(nailAt) - vec2(1.0 - nailR);
float nailD = length(max(nailQ, 0.0)) + min(max(nailQ.x, nailQ.y), 0.0) - nailR;
float nailW = max(fwidth(nailD), 0.02);
float nailOn = vNail.w > 0.98 && vNail.z > 0.2 ? 1.0 : 0.0;
float nailIn = nailOn * (1.0 - smoothstep(-nailW, nailW, nailD));
float nailEdge = nailOn * (1.0 - smoothstep(0.03, 0.09 + nailW, abs(nailD + 0.02)));
float crease;
float skinH = skinHeight(vRest, vFold, crease);
float isDigit = 1.0 - step(vFold.x, -60.0), palmar = mix(smoothstep(-2.0, -14.0, vRest.z), smoothstep(0.1, -0.6, vFold.z), isDigit);
// Más sangre en yemas y nudillos; la palma, más clara y rosada; el dorso, algo más tostado y desigual.
float tip = isDigit * smoothstep(6.0, 16.0, vFold.y), joint = isDigit * (exp(-vFold.x * vFold.x / 40.0) + 0.7 * exp(-vFold.y * vFold.y / 24.0)) * (1.0 - palmar);
float patch0 = handNoise(vRest * 0.11) * 0.6 + handNoise(vRest * 0.29) * 0.4;
vec3 tone = diffuseColor.rgb;
tone *= mix(vec3(0.95, 0.93, 0.91), vec3(1.1, 1.04, 1.03), palmar);
tone *= mix(vec3(1.0), vec3(1.07, 0.84, 0.8), clamp(tip * 0.75 + joint * 0.45, 0.0, 1.0));
tone *= 0.93 + 0.14 * patch0;
tone *= mix(vec3(1.0), vec3(0.78, 0.6, 0.55), crease * 0.55);
vec3 nailTone = mix(vec3(0.86, 0.56, 0.47), vec3(0.93, 0.8, 0.7), smoothstep(0.55, 0.8, nailAt.y));
nailTone = mix(nailTone, vec3(0.92, 0.73, 0.65), smoothstep(-0.62, -0.75, nailAt.y));
diffuseColor.rgb = mix(tone, nailTone, nailIn * 0.85) * (1.0 - 0.35 * nailEdge);`)
      .replace("#include <roughnessmap_fragment>", "#include <roughnessmap_fragment>\nroughnessFactor = mix(roughnessFactor + 0.1 * (patch0 - 0.5) + 0.15 * crease, 0.24, nailIn);")
      .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
{ // Relieve de la piel a partir de su altura, sin mapa de normales (Mikkelsen 2010).
  vec3 sx = dFdx(-vViewPosition), sy = dFdy(-vViewPosition), r1 = cross(sy, normal), r2 = cross(normal, sx);
  float h = mix(skinH, 0.0, nailIn) - 0.25 * nailEdge, det = dot(sx, r1) * faceDirection;
  float fine = 1.0 - smoothstep(0.25, 1.1, length(sx));
  normal = normalize(abs(det) * normal - sign(det) * (dFdx(h) * r1 + dFdy(h) * r2) * mix(0.25, 1.0, fine));
}`)
      // La luz entra en la piel y sale un poco más allá, ya roja: el borde de la sombra se tiñe en vez de cortarse.
      .replace("#include <lights_physical_pars_fragment>", SUBSURFACE);
  };
  m.customProgramCacheKey = () => `a3d-skin-${whole}`;
  return m;
}

const SUBSURFACE = ShaderChunk.lights_physical_pars_fragment.replace(
  "reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );",
  "vec3 bleed = vec3( 0.42, 0.13, 0.07 ); vec3 soft = clamp( ( dot( geometryNormal, directLight.direction ) + bleed ) / ( 1.0 + bleed ), 0.0, 1.0 );\n\treflectedLight.directDiffuse += soft * directLight.color * BRDF_Lambert( material.diffuseColor );");

/** Manga de trabajo: loneta con costura. El color dice de quién es la mano: azul, la persona; naranja, la IA. */
export function cloth(color: Color): MeshStandardMaterial {
  const m = new MeshStandardMaterial({ color, roughness: 0.92, metalness: 0, transparent: true, side: DoubleSide });
  m.onBeforeCompile = (s) => {
    s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nvarying vec2 vCloth; varying float vAlong;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvCloth = uv; vAlong = position.y;");
    s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>\nvarying vec2 vCloth; varying float vAlong;\n${NOISE}`)
      .replace("#include <color_fragment>", `#include <color_fragment>
diffuseColor.a *= smoothstep(-480.0, -430.0, vAlong);
float twill = 0.5 + 0.5 * sin((vCloth.x * 1.4 + vCloth.y) * 4.2), wear = handNoise(vec3(vCloth * 0.16, 1.0));
float fineCloth = 1.0 - smoothstep(0.3, 1.0, fwidth(vCloth.y) * 4.2);
diffuseColor.rgb *= 0.86 + 0.2 * wear + 0.16 * (twill - 0.5) * fineCloth;
float stitch = (1.0 - smoothstep(0.25, 0.6, abs(vAlong + 58.0))) * step(0.35, fract(vCloth.x / 3.4));
diffuseColor.rgb = mix(diffuseColor.rgb, diffuseColor.rgb * 1.7 + 0.05, stitch * 0.8);`);
  };
  m.customProgramCacheKey = () => "a3d-cloth";
  return m;
}
