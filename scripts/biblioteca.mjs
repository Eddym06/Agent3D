// Reduce una malla con el simplificador que trae three.js. Lo llama scripts/biblioteca.py: node biblioteca.mjs posiciones índices máximo salida
import { readFileSync, writeFileSync } from "node:fs";
import { MeshoptSimplifier } from "../frontend/node_modules/three/examples/jsm/libs/meshopt_simplifier.module.js";

const [at, tri, most, out] = process.argv.slice(2);
const read = (path, Kind) => { const b = readFileSync(path); return new Kind(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength)); };
const points = read(at, Float32Array), faces = read(tri, Uint32Array), target = Math.floor(Number(most)) * 3;
await MeshoptSimplifier.ready;
// Primero con cuidado de los bordes y las costuras. Una planta son miles de hojas sueltas: ahí hay que poder quitar hojas enteras.
let [kept, error] = MeshoptSimplifier.simplify(faces, points, 3, target, 0.05);
if (kept.length > target * 1.15) [kept, error] = MeshoptSimplifier.simplify(faces, points, 3, target, 0.2, ["Prune"]);
if (kept.length > target * 1.15) [kept, error] = MeshoptSimplifier.simplifySloppy(faces, points, 3, null, target, 1);
writeFileSync(out, Buffer.from(kept.buffer, kept.byteOffset, kept.byteLength));
console.log(error.toFixed(4));
